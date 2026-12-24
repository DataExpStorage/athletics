"""Fetch one small batch of athlete profiles, check it, commit it, and log how it went.

Meant to be run on a schedule (twice a day). It only touches the discipline's data/athletes/.

  python scripts/profile_batch.py          run one batch
  python scripts/profile_batch.py --log    show the log of past batches
  add --discipline race-walking for another discipline (default road running); each
  discipline has its own profiles folder and its own log

A batch is skipped when the project has other uncommitted work (for example a weekly
pipeline run in progress), so the two never mix. The log is .cache/profile_batches.log
(.cache/<discipline>/profile_batches.log for disciplines other than road running).
"""
import datetime
import os
import shutil
import subprocess
import sys

import build_index
import fetch_athletes
import validate
import wa

LOG = os.path.join(wa.CACHE, "profile_batches.log")
ATHLETES = wa.rel(os.path.join(wa.DATA, "athletes"))  # git path: data/athletes or RaceWalking/data/athletes


def find_git():
    """Scheduled tasks may not have git on their path; look in the usual install places."""
    found = shutil.which("git")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", ""),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        candidate = os.path.join(base, "Git", "cmd", "git.exe")
        if base and os.path.exists(candidate):
            return candidate
    return "git"


GIT = find_git()


def git(*args):
    res = subprocess.run([GIT] + list(args), cwd=wa.ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return res.returncode, res.stdout.decode("utf-8", "replace").strip()


def log(text):
    os.makedirs(wa.CACHE, exist_ok=True)
    line = "%s  %s" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), text)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line)


def main():
    if "--log" in sys.argv:
        if os.path.exists(LOG):
            with open(LOG, encoding="utf-8") as f:
                sys.stdout.write(f.read())
        else:
            print("No batches have run yet.")
        return 0
    try:
        code, dirty = git("status", "--porcelain")
    except OSError as e:
        log("skipped: git not found (%s)" % e)
        return 1
    if code != 0:
        log("skipped: not a git repository")
        return 1
    if dirty:
        log("skipped: the project has uncommitted changes (a weekly run in progress?)")
        return 0
    try:
        stats = fetch_athletes.main()
    except Exception as e:  # network down, page layout changed, ...
        git("checkout", "--", ATHLETES)
        log("failed: %s" % e)
        return 1
    problems = validate.check(["fetched"])
    if problems:
        # never keep a batch that does not pass the checks
        git("checkout", "--", ATHLETES)
        git("clean", "-fq", "--", ATHLETES)
        log("discarded: %d problem(s), first: %s" % (len(problems), problems[0]))
        return 1
    note = "fetched %d, waiting %d, wanted %d%s%s" % (
        stats["fetched"], stats["waiting"], stats["wanted"],
        ", failed %d" % stats["failed"] if stats["failed"] else "",
        ", REFUSED by World Athletics" if stats["refused"] else "")
    if stats["fetched"]:
        git("add", "--", ATHLETES)
        label = "" if wa.DISCIPLINE == "road-running" else " (%s)" % wa.DISCIPLINE
        code, _ = git("commit", "-q", "-m", "Athlete profiles%s: batch of %d" % (label, stats["fetched"]))
        if code != 0:
            log("fetched but could not commit: " + note)
            return 1
    log(note)
    if stats["fetched"] and os.environ.get("GITHUB_ACTIONS") != "true":
        # a local run rebuilds the dashboard data; in GitHub Actions the deploy run does
        build_index.main()
    if stats["refused"] and not stats["fetched"]:
        # the site refused at once (rate limit or bot check): fail the job so it shows
        log("failed: World Athletics refused the requests; nothing fetched")
        return 1
    if stats["failed"] and not stats["fetched"]:
        # every profile tried failed: likely a page layout change; fail the job so it shows
        log("failed: no profile could be read (layout change?)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
