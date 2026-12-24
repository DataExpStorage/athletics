"""The weekly World Athletics fetch, read in the owner's Chrome (one discipline per run).

Since 22 Dec 2026 World Athletics shows a bot check ("Challenge Validation") to every
automated request. The calendar, race results and top lists are therefore read in the
owner's own Chrome by the agent (skill athletics-browser-fetch), a few requests a week,
a few seconds apart, and imported here. The fetch scripts themselves are unchanged: run
with ATHLETICS_WA_SOURCE=browser, scripts/wa.py answers their requests from the
imported store and notes the requests it does not have yet (wanted.json).

  python scripts/browser_fetch.py start  --discipline D   begin this week's run
  python scripts/browser_fetch.py next   --discipline D   the next round of requests
  python scripts/browser_fetch.py import --discipline D   import the round's download
  python scripts/browser_fetch.py finish --discipline D   fetch from the store, check,
                                                         report, commit and push
  python scripts/browser_fetch.py finish --dry-run ...    the same without commit/push
  python scripts/browser_fetch.py report --discipline D   show this week's report again

A round: `next` runs the World Athletics fetches (fetch_all.py --wa-only) against the
store, puts the data folder back as it was, and prints the requests still missing as one
line "ROUND {...}" (also in .cache[/<discipline>]/browser/round.json), or "COMPLETE", or
"STOP <reason>". scripts/browser/collect.js makes the round's requests in a World
Athletics tab and saves the answers as one download (wa-bundle-*.json in Downloads, or
ATHLETICS_DOWNLOADS); `import` checks the file and stores the answers.

Caps from the discipline settings: browser_max_requests and browser_max_rounds. When a cap
is reached or the site refuses, collection stops and `finish` keeps what is complete; the
report lists what is missing and why. The report is committed as
<discipline data>/browser_fetch/<week>.json.
"""
import datetime
import json
import os
import shutil
import subprocess
import sys

os.environ["ATHLETICS_WA_SOURCE"] = "browser"  # before wa is imported: never the network

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wa  # noqa: E402 - takes --discipline out of the arguments

BDIR = wa.browser_dir()
STATE = os.path.join(BDIR, "state.json")
STORE = os.path.join(BDIR, "store")
WANTED = os.path.join(BDIR, "wanted.json")
ROUND = os.path.join(BDIR, "round.json")
BUNDLES = os.path.join(BDIR, "bundles")
DOWNLOADS = os.environ.get("ATHLETICS_DOWNLOADS") or os.path.join(os.path.expanduser("~"), "Downloads")
DATA_REL = wa.rel(wa.DATA)  # git path of the discipline's data folder
REPORTS = os.path.join(wa.DATA, "browser_fetch")
MAX_TEXT = 20 * 1024 * 1024     # one answer
MAX_BUNDLE = 120 * 1024 * 1024  # one download
OBTAINED = ("new", "updated", "unchanged", "held without followed events")
IDENTITY = ["-c", "user.name=DataExpStorage",
            "-c", "user.email=357785198+DataExpStorage@users.noreply.github.com"]
CO_AUTHOR = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"


def out(text):
    sys.stdout.buffer.write((text + "\n").encode("utf-8", "replace"))
    sys.stdout.flush()


def week():
    return "%04d-W%02d" % wa.today_date().isocalendar()[:2]


def caps():
    cfg = wa.config()
    return int(cfg.get("browser_max_requests", 60)), int(cfg.get("browser_max_rounds", 8))


def git(*args):
    res = subprocess.run([shutil.which("git") or "git"] + list(args), cwd=wa.ROOT,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return res.returncode, (res.stdout + res.stderr).decode("utf-8", "replace").strip()


def restore_data():
    git("checkout", "--", DATA_REL)
    git("clean", "-fdq", "--", DATA_REL)


def load_state():
    st = wa.load_json(STATE)
    if not st or st.get("week") != week() or st.get("discipline") != wa.DISCIPLINE:
        sys.exit("No browser run started this week for %s: run `browser_fetch.py start --discipline %s` first."
                 % (wa.DISCIPLINE, wa.DISCIPLINE))
    return st


def run_fetch():
    """fetch_all.py --wa-only against the store; returns (exit code, output lines)."""
    env = dict(os.environ, ATHLETICS_WA_SOURCE="browser", PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, "-u", os.path.join(HERE, "fetch_all.py"), "--wa-only",
                           "--discipline", wa.DISCIPLINE], cwd=wa.ROOT, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode, proc.stdout.decode("utf-8", "replace").splitlines()


# ---------------------------------------------------------------- commands

def cmd_start():
    code, dirty = git("status", "--porcelain")
    if code != 0:
        sys.exit("Not a git repository? %s" % dirty)
    if dirty:
        sys.exit("The project has uncommitted changes; commit or discard them first:\n" + dirty)
    code, msg = git("pull", "--ff-only", "-q", "origin", "main")
    if code != 0:
        sys.exit("Could not update from GitHub: %s" % msg)
    shutil.rmtree(BDIR, ignore_errors=True)
    os.makedirs(STORE)
    max_requests, max_rounds = caps()
    wa.save_json(STATE, {"discipline": wa.DISCIPLINE, "week": week(), "started": now(),
                         "maxRequests": max_requests, "maxRounds": max_rounds,
                         "requested": 0, "round": 0, "pending": [], "rounds": [], "stopped": None})
    out("Started the %s browser run for %s (caps: %d requests, %d rounds)."
        % (wa.DISCIPLINE, week(), max_requests, max_rounds))


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cmd_next():
    st = load_state()
    if st["pending"]:
        sys.exit("Round %d has not been imported yet: run `browser_fetch.py import --discipline %s`."
                 % (st["round"], wa.DISCIPLINE))
    if st.get("stopped"):
        out("STOP %s" % st["stopped"])
        return
    if os.path.exists(WANTED):
        os.remove(WANTED)
    run_fetch()
    restore_data()
    wanted = wa.load_json(WANTED, [])
    if not wanted:
        st["complete"] = True
        wa.save_json(STATE, st)
        out("COMPLETE: every request the fetches need has been collected (%d requests in %d rounds)."
            % (st["requested"], st["round"]))
        return
    budget = st["maxRequests"] - st["requested"]
    if budget <= 0 or st["round"] >= st["maxRounds"]:
        st["stopped"] = "cap reached (%d of %d requests, %d of %d rounds); %d request(s) not made" % (
            st["requested"], st["maxRequests"], st["round"], st["maxRounds"], len(wanted))
        st["notRequested"] = [w["url"] for w in wanted]
        wa.save_json(STATE, st)
        out("STOP %s" % st["stopped"])
        return
    requests = wanted[:budget]
    st["round"] += 1
    st["requested"] += len(requests)
    st["pending"] = [r["key"] for r in requests]
    name = "wa-bundle-%s-r%d-%s.json" % (wa.DISCIPLINE, st["round"],
                                         datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    st["file"] = name
    st["rounds"].append({"round": st["round"], "requested": len(requests), "answered": 0, "stopped": None})
    if len(requests) < len(wanted):
        st["notRequested"] = [w["url"] for w in wanted[budget:]]
    wa.save_json(STATE, st)
    round_obj = {"discipline": wa.DISCIPLINE, "round": st["round"], "file": name, "requests": requests}
    wa.save_json(ROUND, round_obj)
    out("Round %d: %d request(s)%s; about %d seconds in the browser."
        % (st["round"], len(requests),
           " (%d more wanted than the cap allows)" % (len(wanted) - len(requests)) if len(requests) < len(wanted) else "",
           5 * len(requests)))
    out("ROUND " + json.dumps(round_obj, ensure_ascii=False))


def cmd_import():
    st = load_state()
    if not st["pending"]:
        sys.exit("No round is waiting to be imported.")
    path = os.path.join(DOWNLOADS, st["file"])
    if not os.path.exists(path):
        sys.exit("The download %s is not in %s (yet)." % (st["file"], DOWNLOADS))
    if os.path.getsize(path) > MAX_BUNDLE:
        sys.exit("The download %s is larger than %d MB: not imported." % (st["file"], MAX_BUNDLE // 2 ** 20))
    with open(path, encoding="utf-8") as f:
        bundle = json.load(f)
    if bundle.get("discipline") != wa.DISCIPLINE or bundle.get("round") != st["round"]:
        sys.exit("The download is for %s round %s, not %s round %s: not imported."
                 % (bundle.get("discipline"), bundle.get("round"), wa.DISCIPLINE, st["round"]))
    pending = set(st["pending"])
    stored = 0
    problems = []
    stopped = bundle.get("stopped")
    for a in bundle.get("answers") or []:
        key = a.get("key")
        text = a.get("text")
        if key not in pending:
            problems.append("an answer that was not asked for (%s)" % str(a.get("url"))[:120])
            continue
        if wa.request_key(a.get("method"), a.get("url"), a.get("action"), a.get("body")) != key \
                or not str(a.get("url", "")).startswith(wa.BASE + "/"):
            problems.append("an answer that does not match its request (%s)" % str(a.get("url"))[:120])
            continue
        if not isinstance(text, str) or len(text) > MAX_TEXT or not isinstance(a.get("status"), int):
            problems.append("an answer without text or status, or too large (%s)" % a["url"][:120])
            continue
        if wa.is_challenge(text):
            stopped = stopped or "bot check (Challenge Validation page) for %s" % a["url"]
            continue
        wa.save_json(os.path.join(STORE, key + ".json"),
                     {"method": a["method"], "url": a["url"], "action": a.get("action"), "status": a["status"],
                      "collected": bundle.get("created"), "text": text})
        pending.discard(key)
        stored += 1
    os.makedirs(BUNDLES, exist_ok=True)
    shutil.move(path, os.path.join(BUNDLES, st["file"]))
    st["rounds"][-1]["answered"] = stored
    st["rounds"][-1]["stopped"] = stopped
    st["pending"] = []
    if stopped:
        st["stopped"] = "World Athletics refused or the browser stopped: %s" % stopped
    if problems:
        st["stopped"] = st.get("stopped") or "the download had %d answer(s) that were not imported" % len(problems)
    wa.save_json(STATE, st)
    out("Imported round %d: %d of %d answer(s) stored.%s" % (st["round"], stored, st["rounds"][-1]["requested"],
                                                           " Stopped: %s" % stopped if stopped else ""))
    for p in problems:
        out("  ! not imported: %s" % p)


def summary_step(summary, script):
    for e in (summary or {}).get("steps", []):
        if e.get("script") == script:
            return e
    return None


def cmd_finish(dry_run):
    st = load_state()
    if st["pending"]:
        sys.exit("Round %d has not been imported yet." % st["round"])
    for name in ("results_status.json", "toplists_status.json", "fetch_summary.json"):
        if os.path.exists(os.path.join(wa.CACHE, name)):
            os.remove(os.path.join(wa.CACHE, name))
    if os.path.exists(WANTED):
        os.remove(WANTED)
    code, lines = run_fetch()
    for ln in lines:
        if ln.startswith(("== Fetch summary", "  fetch_", "  update_", "      ", "Core fetch")):
            out(ln)
    committed, note = True, ""
    if code != 0:
        committed, note = False, "a core fetch failed (see the calendar and results lines); the data was not changed"
    else:
        v = subprocess.run([sys.executable, os.path.join(HERE, "validate.py"), "--discipline", wa.DISCIPLINE],
                           cwd=wa.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        if v.returncode != 0:
            committed = False
            note = "the downloaded data failed the project's checks; the data was not changed: " + \
                v.stdout.decode("utf-8", "replace").strip().splitlines()[-1][:300]
    if not committed:
        restore_data()
    report = build_report(st, committed, note)
    wa.save_json(os.path.join(REPORTS, "%s.json" % week()), report)
    show(report)
    if dry_run:
        out("\nDry run: nothing committed. The changes are left in %s; put them back with\n"
            "  git checkout -- %s && git clean -fdq -- %s" % (DATA_REL, DATA_REL, DATA_REL))
        return 0
    git("add", "--", DATA_REL)
    label = "" if wa.DISCIPLINE == "road-running" else ", %s" % wa.DISCIPLINE
    message = "Weekly data update%s (World Athletics via browser)\n\n%s" % (label, CO_AUTHOR)
    code, msg = git(*(IDENTITY + ["commit", "-q", "-m", message]))
    if code != 0:
        out("Could not commit: %s" % msg)
        return 1
    code, msg = git("pull", "--rebase", "-q", "origin", "main")
    if code != 0:
        git("rebase", "--abort")
        out("Could not put the commit on top of GitHub's main (conflict); it is committed here but not pushed: %s" % msg)
        return 1
    code, msg = git("push", "-q", "origin", "HEAD:main")
    if code != 0:
        out("Committed but not pushed: %s" % msg)
        return 1
    out("\nCommitted and pushed; the dashboard is rebuilt by the deploy run on GitHub.")
    return 0 if committed else 1


# ---------------------------------------------------------------- report

def build_report(st, committed, note):
    summary = wa.load_json(os.path.join(wa.CACHE, "fetch_summary.json")) or {}
    cal_step = summary_step(summary, "fetch_calendar.py")
    today = wa.today()
    changes = 0
    for _, cal in wa.calendars():
        changes += len([c for c in (cal or {}).get("changes") or [] if c.get("date") == today])
    calendar_updated = any(((wa.load_json(wa.calendar_path(s)) or {}).get("updated") == today)
                           for s in wa.active_seasons())
    races = (wa.load_json(os.path.join(wa.CACHE, "results_status.json")) or {}).get("races")
    if races is None:
        # the results were not read (the calendar was not collected): every race due is missing
        import fetch_results
        races = [{"id": r["id"], "name": r["name"], "endDate": r.get("endDate", r["startDate"]),
                  "tier": r.get("tier", ""), "status": "not collected",
                  "detail": "the results were not read because the calendar was not collected"}
                 for r, _, _ in fetch_results.races_to_read()]
    if not committed:
        races = [dict(r, detail=(r.get("detail") or "") + " (not saved: " + note.split(";")[0] + ")")
                 if r["status"] in OBTAINED else r for r in races]
    lists = (wa.load_json(os.path.join(wa.CACHE, "toplists_status.json")) or {}).get("lists") or []
    obtained = [r for r in races if r["status"] in OBTAINED]
    return {
        "week": week(),
        "discipline": wa.DISCIPLINE,
        "date": today,
        "committed": committed,
        "note": note,
        "requests": {"made": st["requested"], "cap": st["maxRequests"], "rounds": st["round"],
                     "roundCap": st["maxRounds"], "stopped": st.get("stopped"),
                     "notRequested": len(st.get("notRequested") or [])},
        "calendar": {"status": "updated" if calendar_updated and committed else "not updated",
                     "changes": changes if committed else 0,
                     "summary": (cal_step or {}).get("summary") or (cal_step or {}).get("last_lines", [])[-1:]},
        "results": {"due": len(races), "obtained": len(obtained) if committed else 0,
                    "races": [{"id": r["id"], "name": r["name"], "endDate": r["endDate"], "tier": r["tier"],
                               "status": r["status"], "detail": r.get("detail") or ""} for r in races]},
        "toplists": lists,
    }


def show(r):
    out("\n== Browser run report: %s, %s" % (r["discipline"], r["week"]))
    rq = r["requests"]
    out("Requests: %d of %d, rounds %d of %d%s" % (
        rq["made"], rq["cap"], rq["rounds"], rq["roundCap"], "; stopped: %s" % rq["stopped"] if rq["stopped"] else ""))
    c = r["calendar"]
    out("Calendar: %s, %d change(s) today" % (c["status"], c["changes"]))
    res = r["results"]
    out("Results: %d priority race(s) due this week, results for %d" % (res["due"], res["obtained"]))
    for race in res["races"]:
        mark = "ok " if race["status"] in OBTAINED and r["committed"] else "-- "
        out("  %s%s %s (%s): %s%s" % (mark, race["endDate"], race["name"], race["tier"], race["status"],
                                     " - " + race["detail"][:160] if race["detail"] else ""))
    lists = r["toplists"]
    if lists:
        done = [x for x in lists if x["status"] in ("updated", "unchanged")]
        out("Top lists: %d of %d read" % (len(done), len(lists)))
        for x in lists:
            out("  %s %s %s: %s%s" % (x["season"], x["distance"], x["gender"], x["status"],
                                     " - " + x["detail"][:120] if x.get("detail") else ""))
    else:
        out("Top lists: not read")
    out("Data: %s" % ("checked and kept" if r["committed"] else "not kept - " + r["note"]))


def cmd_report():
    r = wa.load_json(os.path.join(REPORTS, "%s.json" % week()))
    if not r:
        sys.exit("No report for %s yet." % week())
    show(r)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    command = args[0] if args else ""
    if command == "start":
        return cmd_start()
    if command == "next":
        return cmd_next()
    if command == "import":
        return cmd_import()
    if command == "finish":
        return cmd_finish("--dry-run" in sys.argv)
    if command == "report":
        return cmd_report()
    out(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
