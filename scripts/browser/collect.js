// Collects one round of World Athletics answers in the owner's Chrome, for
// scripts/browser_fetch.py (see .claude/skills/athletics-browser-fetch/SKILL.md).
//
// Run by the agent with the javascript tool in a tab on https://www.worldathletics.org,
// after replacing __ROUND__ with the round object that `browser_fetch.py next` prints:
//   {"discipline": ..., "round": n, "file": "wa-bundle-....json", "requests": [...]}
// Each request is {"key", "method", "url", "action", "body"}. They are made one at a
// time, a few seconds apart, as same-origin requests of this tab (the same requests
// the site's own pages make). It stops at the first refusal: the bot-check page or an
// answer other than 200 (a 404 is kept as an answer: the scripts know what it means).
// It never clicks, never solves a challenge and never retries.
//
// The run goes on in the background; window.__athleticsCollect shows its progress.
// At the end the answers are saved as one download (round.file) for
// `browser_fetch.py import`.
(() => {
  const round = __ROUND__;
  const GAP_MS = 5000;
  const ORIGIN = "https://www.worldathletics.org";
  const state = { state: "running", done: 0, total: round.requests.length, stopped: null, file: round.file };
  window.__athleticsCollect = state;
  if (location.origin !== ORIGIN) {
    state.state = "error";
    state.stopped = "the tab is not on " + ORIGIN;
    return state;
  }
  const isChallenge = (text) => /<title>\s*Challenge Validation\s*<\/title>/i.test(text.slice(0, 4000));
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  (async () => {
    const answers = [];
    for (const req of round.requests) {
      if (!req.url.startsWith(ORIGIN + "/")) {
        state.stopped = "not a World Athletics address: " + req.url;
        break;
      }
      if (answers.length) await sleep(GAP_MS);
      let status = 0, text = "";
      try {
        const options = { method: req.method, credentials: "same-origin" };
        if (req.method === "POST") {
          options.headers = {
            "Accept": "text/x-component",
            "Content-Type": "text/plain;charset=UTF-8",
            "Next-Action": req.action,
          };
          options.body = req.body;
        }
        const resp = await fetch(req.url, options);
        status = resp.status;
        text = await resp.text();
      } catch (e) {
        state.stopped = "request failed: " + req.url + " (" + e + ")";
        break;
      }
      if (status === 200 && isChallenge(text)) {
        state.stopped = "bot check (Challenge Validation page) for " + req.url;
        answers.push({ key: req.key, method: req.method, url: req.url, action: req.action, body: req.body, status, text });
        break;
      }
      if (status !== 200 && status !== 404) {
        state.stopped = "status " + status + " for " + req.url;
        break;
      }
      answers.push({ key: req.key, method: req.method, url: req.url, action: req.action, body: req.body, status, text });
      state.done = answers.length;
    }
    const bundle = {
      discipline: round.discipline, round: round.round, created: new Date().toISOString(),
      stopped: state.stopped, answers,
    };
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(bundle)], { type: "application/json" }));
    link.download = round.file;
    document.body.appendChild(link);
    link.click();
    link.remove();
    state.state = "saved";
  })().catch((e) => { state.state = "error"; state.stopped = String(e); });
  return state;
})();
