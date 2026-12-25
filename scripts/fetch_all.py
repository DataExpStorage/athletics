"""Run every fetch script in its fixed order, and say plainly what went wrong.

Used by GitHub Actions (update.yml), by the pipeline's fetch stage and by hand. Athlete
profiles are not fetched here: the twice-daily profile batches (profiles.yml) do that.

  python scripts/fetch_all.py           fetch everything
  python scripts/fetch_all.py --build   ... then rebuild the dashboard data
  python scripts/fetch_all.py --no-wa   only the fetches that do not use World Athletics
                                        (press feeds, exchange rates, AIU tables)
  python scripts/fetch_all.py --wa-only only the World Athletics fetches (calendar, results,
                                        top lists) and the focus lists built from them
  add --discipline race-walking for another discipline (default road running)

Each script runs on its own; its output is shown as it comes. Afterwards one summary
lists each script's result line, failures and refusals, and is saved to
.cache[/<discipline>]/fetch_summary.json. In GitHub Actions every failure also becomes a warning on the
run's page, so a failing optional fetch no longer passes unnoticed.

Exit codes: 0 all core fetches worked (optional ones may have failed: see the warnings),
1 a core fetch failed - nothing should be committed. The core fetches are the calendar,
the results and the focus lists; a calendar refused as a bad download is a core failure.

Since 22 Dec 2026 World Athletics shows a bot check to automated requests. The weekly
GitHub run uses --no-wa (the data from other sites); the World Athletics part is read in
the owner's Chrome on Monday by scripts/browser_fetch.py, which runs --wa-only with
ATHLETICS_WA_SOURCE=browser (see scripts/wa.py). The index of World Athletics race reports
(fetch_reports.py) is no longer fetched: the reports stage is paused.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wa  # noqa: E402 - reads --discipline; the scripts started here work on the same

ROOT = os.path.dirname(HERE)
NO_WA = "--no-wa" in sys.argv
WA_ONLY = "--wa-only" in sys.argv
if NO_WA and WA_ONLY:
    sys.exit("--no-wa and --wa-only exclude each other")
SUMMARY = os.path.join(wa.CACHE, "fetch_summary_no_wa.json" if NO_WA else "fetch_summary.json")
ACTIONS = os.environ.get("GITHUB_ACTIONS") == "true"

# (script, arguments, core?, what it brings in, World Athletics data?)
STEPS = (
    ("fetch_calendar.py", [], True, "World Athletics calendar", True),
    ("fetch_results.py", [], True, "race results", True),
    ("fetch_toplists.py", [], False, "season top lists", True),
    ("update_focus.py", [], True, "lists of athletes in focus", True),
    ("fetch_press.py", [], False, "press index (news feeds)", False),
    ("fetch_rates.py", [], False, "exchange rates", False),
    ("fetch_integrity.py", [], False, "AIU decision tables", False),
)
SUMMARY_PREFIXES = ("Season ", "Results:", "Top lists:", "Focus ", "Profiles kept", "Report index:", "Press index:", "Race coverage:",
                    "Exchange rates:", "AIU:", "WARNING:", "Could not read", "The first-instance")


def annotate(kind, text):
    if ACTIONS:
        print("::%s::%s" % (kind, text.replace("\n", " ")), flush=True)


def run(script, args):
    # UTF-8 output whatever the console: on Windows a piped child would print in the
    # system code page and stop at the first athlete name it cannot encode
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen([sys.executable, "-u", os.path.join(HERE, script)] + args, cwd=ROOT,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    lines = []
    for raw in proc.stdout:
        line = raw.decode("utf-8", "replace").rstrip()
        lines.append(line)
        sys.stdout.buffer.write((line + "\n").encode("utf-8", "replace"))
        sys.stdout.flush()
    return proc.wait(), lines


def main():
    build = "--build" in sys.argv
    results, core_failed = [], []
    for script, args, core, what, from_wa in STEPS:
        if (NO_WA and from_wa) or (WA_ONLY and not from_wa):
            continue
        print("== %s %s" % (script, " ".join(args)), flush=True)
        code, lines = run(script, args)
        text = "\n".join(lines)
        refused = "declined the request" in text or "REFUSED" in text
        summary = [ln.strip() for ln in lines if ln.strip().startswith(SUMMARY_PREFIXES)]
        warnings = [ln.strip() for ln in lines if ln.strip().startswith(("WARNING:", "  !", "! ")) or ln.startswith("  ! ")]
        entry = {"script": script, "what": what, "exit": code, "refused": refused,
                 "summary": summary[-6:], "warnings": warnings[:20], "core": core}
        if code != 0:
            entry["last_lines"] = lines[-5:]
            (core_failed if core else []).append(script)
            annotate("error" if core else "warning", "%s failed (%s): %s" % (what, script, " | ".join(lines[-2:])))
        elif refused:
            annotate("warning", "World Athletics refused requests during %s" % script)
        for w in warnings[:5]:
            annotate("warning", "%s: %s" % (script, w))
        results.append(entry)
        if code != 0 and core and script == "fetch_calendar.py":
            print("The calendar fetch failed: the other fetches depend on it and are not run.", flush=True)
            break
    os.makedirs(os.path.dirname(SUMMARY), exist_ok=True)
    with open(SUMMARY, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"steps": results, "core_failed": core_failed, "no_wa": NO_WA, "wa_only": WA_ONLY}, f, ensure_ascii=False, indent=1)
    print("\n== Fetch summary (%s%s)" % (wa.DISCIPLINE, ", World Athletics not used" if NO_WA else
                                         ", World Athletics only" if WA_ONLY else ""))
    for e in results:
        state = "FAILED" if e["exit"] else ("refused" if e["refused"] else "ok")
        print("  %-20s %-7s %s" % (e["script"], state, (e["summary"] or [""])[-1]))
        for w in e["warnings"][:5]:
            print("      %s" % w.strip())
    if core_failed:
        print("Core fetch failed (%s): do not commit this download." % ", ".join(core_failed))
        return 1
    if build:
        code, _ = run("build_index.py", [])
        return code
    return 0


if __name__ == "__main__":
    sys.exit(main())
