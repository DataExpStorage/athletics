"""The publish stage of the weekly pipeline: one fixed sequence, no judgement.

  python scripts/publish.py <week> [--discipline race-walking] [previews]

1. the publish gate (python scripts/check_stage.py gate publish): every check again, and
   no file may have changed that no checker accepted;
2. the dashboard data is rebuilt (build_index.py);
3. the accepted files (staged in git by the checkers) and the run's records are
   committed as "Weekly update <week>", or "Weekly update <week> - no newsletter" when
   the newsletter stage did not pass: the research of the week is never held back by it;
4. the commit is put on top of origin/main (GitHub Actions commits there during the run)
   and pushed. A conflict is never resolved here: the rebase is aborted and the commit
   stays local for a person to look at.

Prints the run summary at the end. Exit codes: 0 published (or nothing to publish),
1 a step failed (its message is printed), 2 usage.
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wa  # noqa: E402 - reads --discipline and passes it on to the scripts started here

ROOT = os.path.dirname(HERE)
RUNS = wa.RUNS_REL  # pipeline/runs, or RaceWalking/pipeline/runs
NAME = "github-actions[bot]"  # used only when git has no identity configured (the cloud run has one)
EMAIL = "41898282+github-actions[bot]@users.noreply.github.com"


def say(text):
    sys.stdout.buffer.write((text + "\n").encode("utf-8", "replace"))
    sys.stdout.flush()


def run(*cmd):
    res = subprocess.run(list(cmd), cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return res.returncode, res.stdout.decode("utf-8", "replace").strip()


def git(*args):
    return run("git", *args)


def py(script, *args):
    return run(sys.executable, os.path.join(HERE, script), *args)


def main():
    if len(sys.argv) < 2 or not re.match(r"^\d{4}-W\d{2}$", sys.argv[1]):
        say(__doc__)
        return 2
    week = sys.argv[1]
    code, text = py("check_stage.py", "gate", "publish", "--week", week)
    say(text)
    if code:
        return 1
    code, text = py("build_index.py")
    say(text.splitlines()[-1] if text else "")
    if code:
        say("The dashboard data could not be built; nothing was committed.\n" + text[-2000:])
        return 1
    _, summary = py("check_stage.py", "summary", "--week", week)
    code, staged = git("diff", "--cached", "--name-only")
    if not staged.strip():
        say(summary)
        say("Nothing was accepted in this run: nothing to publish.")
        return 0
    git("add", "--", RUNS + "/" + week)
    rec_path = os.path.join(ROOT, RUNS, week, "newsletter.json")
    try:
        with open(rec_path, encoding="utf-8") as f:
            newsletter = json.load(f).get("status")
    except (OSError, ValueError):
        newsletter = None
    label = "" if wa.DISCIPLINE == "road-running" else " (%s)" % wa.DISCIPLINE
    kind = "Previews update" if "previews" in sys.argv[2:] else "Weekly update"  # the midweek preview run
    message = "%s%s %s" % (kind, label, week) + ("" if newsletter in ("passed", "skipped") else " - no newsletter")
    _, who = git("config", "user.email")
    ident = [] if who.strip() else ["-c", "user.name=" + NAME, "-c", "user.email=" + EMAIL]
    code, text = git(*(ident + ["commit", "-q", "-m", message]))
    if code:
        say("The commit failed: " + text)
        return 1
    files = len(staged.split())
    _, remotes = git("remote")
    if not remotes.strip():
        say(summary)
        say("Committed locally (%d files), not pushed: the project has no online repository." % files)
        return 0
    code, text = git("pull", "--rebase", "-q", "origin", "main")
    if code:
        git("rebase", "--abort")
        say(summary)
        say("NOT PUSHED: the commit could not be put on top of origin/main (%s). It stays local; a person has to "
            "reconcile it." % text[-500:])
        return 1
    code, text = git("push", "origin", "HEAD:main")
    say(summary)
    if code:
        say("NOT PUSHED: the push was refused (%s). Nothing was forced." % text[-500:])
        return 1
    say("Published: %s, %d files, pushed to origin/main." % (message, files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
