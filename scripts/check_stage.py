"""The checker between pipeline stages (see pipeline/stages.json).

After a stage has run, this script decides whether its output may be used by the next
stage, and records the decision in a handoff file, pipeline/runs/<week>/<stage>.json.

  python scripts/check_stage.py start                 begin a run: clean tree, in step with
                                                      origin/main, valid starting data
  python scripts/check_stage.py plan                  write the work list, record the skips of
                                                      stages with nothing to do, print counts
  python scripts/check_stage.py gate <stage>          scope + format + work-list checks
  python scripts/check_stage.py review <stage> passed|failed [notes]
                                                      record the reviewer's verdict
  python scripts/check_stage.py skip <stage> <reason> record that a stage had nothing to do
  python scripts/check_stage.py note <stage> <text>   keep a short note for the owner
  python scripts/check_stage.py can-start <stage>     have the stages it needs passed?
  python scripts/check_stage.py summary               the state of every stage in this run
  python scripts/check_stage.py fresh                 was the data fetched today (UTC)?
  Add --week 2026-W47 to act on a run other than the current week's.
  Add --discipline race-walking to work on another discipline (default road running).
  Each discipline has its own folder (its "root"); the paths in pipeline/stages.json
  are relative to it, and its run records are kept in <root>/pipeline/runs/.

How a stage's work is judged:
  scope   - it changed only files it is allowed to change (pipeline/stages.json)
  format  - those files pass the stage's checks in scripts/validate.py, which also
            reject markup, non-web links and malformed values
  work    - every item of the stage's work list was handled (written, or recorded as
            searched); a stage that leaves items is recorded "incomplete" (n of m handled)
  review  - for research stages, a read-only reviewer has also passed the content; the
            gate writes the stage's changes as a diff for it (.cache/runs/<week>/<stage>.diff)

Work that passes is staged in git (`git add`): the index is the set of accepted files.
Work that fails is discarded: changed files are restored from the index, new files the
stage created are removed. When only some of a stage's files fail the format checks,
only those are discarded (listed as "rejected") and the rest go on; a scope problem, a
reviewer's "failed" or a problem not tied to one of its files still discards everything. Nothing here commits or pushes; the publish stage does that.
Exit codes: 0 passed / may start, 1 failed, 2 usage or run problem.
"""
import datetime
import json
import os
import re
import subprocess
import sys

import validate
import wa

ROOT = wa.ROOT
RUNS = wa.RUNS_REL
DIFFS = os.path.join(wa.CACHE, "runs")
DONE = ("passed", "skipped")
MAX_DIFF_BYTES = 400000


def out(text):
    sys.stdout.buffer.write((text + "\n").encode("utf-8", "replace"))


def git(*args):
    res = subprocess.run(["git"] + list(args), cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if res.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), res.stderr.decode("utf-8", "replace").strip()))
    return res.stdout.decode("utf-8", "replace")


def lines(text):
    return [x for x in text.split("\0") if x]


def contracts():
    with open(os.path.join(ROOT, "pipeline", "stages.json"), encoding="utf-8") as f:
        return json.load(f)


def current_week():
    iso = wa.today_date().isocalendar()
    return "%04d-W%02d" % (iso[0], iso[1])


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def record_path(week, stage):
    return os.path.join(ROOT, RUNS, week, stage + ".json")


def read_record(week, stage):
    path = record_path(week, stage)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_record(week, stage, record):
    path = record_path(week, stage)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    record = dict(record, stage=stage, week=week, time=now_utc())
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
        f.write("\n")


def disabled(cfg):
    """Stages this discipline does not use: prize money when its settings switch it off
    ("prize_money"), any listed in pipeline/stages.json under 'disciplines', and the stages
    paused for every discipline ('paused')."""
    skip = set(((cfg.get("disciplines") or {}).get(wa.DISCIPLINE) or {}).get("skip") or [])
    skip.update(paused(cfg))
    if not wa.prize_on():
        skip.add("prize-money")
    return skip


def paused(cfg):
    """Stages paused for every discipline: {stage: reason} ('paused' in pipeline/stages.json)."""
    return dict((k, v) for k, v in (cfg.get("paused") or {}).items() if not k.startswith("_"))


def matches(path, patterns):
    """'data/reports/*.json' style patterns, relative to the discipline's folder;
    '*' does not cross a folder boundary."""
    for pat in patterns:
        pat = wa.droot_path(pat)
        rx = "^" + "[^/]*".join(re.escape(part) for part in pat.split("*")) + "$"
        if re.match(rx, path):
            return True
    return False


def pending_changes():
    """Files changed or created since the last accepted state (the git index).
    The run's own handoff records are not part of any stage's work."""
    changed = lines(git("diff", "--name-only", "-z")) + lines(git("ls-files", "--others", "--exclude-standard", "-z"))
    return sorted(set(p for p in changed if not p.startswith(RUNS + "/")))


def discard(paths):
    """Undo a failed stage: restore changed files from the index, remove files it created."""
    tracked = set(lines(git("ls-files", "-z", "--"))) if paths else set()
    restored, removed = [], []
    for p in paths:
        if p in tracked:
            git("checkout", "--", p)
            restored.append(p)
        else:
            full = os.path.join(ROOT, p)
            if os.path.isfile(full):
                os.remove(full)
                removed.append(p)
    return restored, removed


def shrunk_calendars(paths):
    """A fetched calendar that lost more than a fifth of its races is a bad download,
    not news: refuse it and keep the stored one."""
    problems = []
    for p in paths:
        if not re.match("^" + re.escape(wa.droot_path("data/calendar/")) + r"\d{4}\.json$", p):
            continue
        try:
            before = len(json.loads(git("show", ":" + p)).get("races", []))
        except (RuntimeError, ValueError):
            continue  # a new season's calendar: nothing to compare with
        with open(os.path.join(ROOT, p), encoding="utf-8") as f:
            after = len(json.load(f).get("races", []))
        if before and after < 0.8 * before:
            problems.append("%s shrank from %d to %d races" % (p, before, after))
    return problems


def unmet(cfg, week, stage):
    """Stages this one needs that have not passed in this run."""
    problems = []
    for dep in cfg["stages"][stage].get("needs", []):
        rec = read_record(week, dep)
        if not rec or rec.get("status") not in DONE:
            problems.append("%s (%s)" % (dep, rec.get("status") if rec else "not run"))
    return problems


def in_step_with_origin():
    """None when HEAD is origin/main (or the project has no online repository), else
    why not. A run that starts behind or beside origin/main would fail to push at the end."""
    if not git("remote").strip():
        return None
    try:
        git("fetch", "-q", "origin", "main")
    except RuntimeError as e:
        return "could not reach origin to compare: %s" % e
    head, remote = git("rev-parse", "HEAD").strip(), git("rev-parse", "FETCH_HEAD").strip()
    if head == remote:
        return None
    behind = git("rev-list", "--count", "HEAD..FETCH_HEAD").strip()
    ahead = git("rev-list", "--count", "FETCH_HEAD..HEAD").strip()
    if ahead == "0":
        # only behind (GitHub Actions has committed since): catch up, nothing is lost
        git("merge", "-q", "--ff-only", "FETCH_HEAD")
        out("Brought up to date with origin/main (%s new commit(s))." % behind)
        return None
    return "this copy is %s commit(s) behind and %s ahead of origin/main" % (behind, ahead)


def cmd_start(cfg, week):
    dirty = pending_changes() + lines(git("diff", "--cached", "--name-only", "-z"))
    if dirty:
        out("Cannot start: the working tree has uncommitted changes:\n  " + "\n  ".join(sorted(set(dirty))[:20]))
        out("Commit or discard them first, so the checker can tell which stage changed what.")
        return 2
    apart = in_step_with_origin()
    if apart:
        out("Cannot start: %s. A person has to push or reconcile the local commits first." % apart)
        return 2
    problems = validate.check()
    if problems:
        out("Cannot start: the committed data already fails its checks, so every stage would be discarded:\n  "
            + "\n  ".join(problems[:20]))
        return 2
    folder = os.path.join(ROOT, RUNS, week)
    old = [f for f in os.listdir(folder) if f.endswith(".json")] if os.path.isdir(folder) else []
    if old:
        # a second run in the same week starts from nothing: earlier records are moved aside
        aside = os.path.join(folder, "previous-" + datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M"))
        os.makedirs(aside, exist_ok=True)
        for f in old:
            os.replace(os.path.join(folder, f), os.path.join(aside, f))
        out("Records of an earlier run this week moved to %s" % os.path.relpath(aside, ROOT).replace("\\", "/"))
    os.makedirs(folder, exist_ok=True)
    out("Run %s started for %s. Stages: %s" % (week, wa.DISCIPLINE, ", ".join(cfg["order"])))
    out("Discipline folder (root): %s" % (wa.DROOT_REL + "/" if wa.DROOT_REL else "the repository root"))
    for stage in cfg["order"]:
        if stage in disabled(cfg):
            why = paused(cfg).get(stage)
            write_record(week, stage, {"status": "skipped", "problems": [], "files": [],
                                       "note": "paused: %s" % why if why else "not used for %s" % wa.DISCIPLINE})
            out("  %s is %s: recorded as skipped." % (stage, "paused (%s)" % why if why else
                                                      "not used for %s" % wa.DISCIPLINE))
    return 0


def worklist_path(week):
    return os.path.join(ROOT, RUNS, week, "worklist.json")


def read_worklist(week):
    try:
        with open(worklist_path(week), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def work_items(spec, worklist):
    """(part, item) pairs the stage was asked to handle."""
    items = []
    for ref in spec.get("work") or []:
        section, part = ref.split(".", 1)
        for it in ((worklist or {}).get(section) or {}).get(part) or []:
            items.append((part, it))
    return items


def item_id(it):
    if it.get("athleteId") is not None:
        return str(it["athleteId"])
    return str(it.get("id") if it.get("id") is not None else it.get("url"))


def was_handled(stage, part, it, inside, since):
    """Did the stage do something about this work item? Written, or recorded as searched."""
    i = item_id(it)
    if stage == "reports":
        searched = ((wa.load_json(os.path.join(wa.DATA, "reports_searched.json")) or {}).get("races") or {}).get(i) or {}
        return wa.droot_path("data/reports/%s.json" % i) in inside or (
            searched.get("scope") == "press" and (searched.get("checked") or "") >= since)
    if stage == "prize-money":
        prize = wa.load_json(os.path.join(wa.DCONFIG, "prize_money.json")) or {}
        e = (prize.get("races") or {}).get(i) or (prize.get("searched") or {}).get(i) or {}
        return wa.droot_path("config/prize_money.json") in inside and (e.get("checked") or "") >= since
    if stage == "entries":
        return wa.droot_path("data/entries/%s.json" % i) in inside
    if stage == "team":
        return wa.droot_path("data/team/%s.json" % i) in inside
    if stage == "press":
        doc = wa.load_json(os.path.join(wa.DATA, "press_translations.json")) or {}
        return i in (doc.get("titles") or {}) or i in (doc.get("skipped") or {})
    if stage == "integrity":
        doc = wa.load_json(os.path.join(wa.DATA, "integrity", "cases.json")) or {}
        cases = [c for c in doc.get("cases") or [] if str(c.get("athleteId")) == i]
        if part == "new":
            return any(c.get("decisionDate") == it.get("date") for c in cases) or any(
                str(r.get("athleteId")) == i and r.get("decisionDate") == it.get("date") for r in doc.get("notSame") or [])
        case = next((c for c in cases if c.get("decisionDate") == it.get("date")), None) if part == "changed" else \
            (cases[-1] if cases else None)
        if case is None:
            return False
        if part == "changed":
            return case.get("status") == it.get("status") or (case.get("checked") or "") >= since
        if part == "appealed":
            return bool(case.get("appeal")) or (case.get("checked") or "") >= since
        if part == "appeal_decided":
            return bool((case.get("appeal") or {}).get("decided")) or (case.get("checked") or "") >= since
    return True


def completeness(cfg, week, stage, inside):
    """(handled, total, unhandled ids) against the run's work list, or None without one."""
    spec = cfg["stages"][stage]
    if not spec.get("work"):
        return None
    worklist = read_worklist(week)
    if worklist is None:
        return None
    since = worklist.get("today") or wa.today()
    items = work_items(spec, worklist)
    missing = ["%s %s" % (part, item_id(it)) for part, it in items if not was_handled(stage, part, it, inside, since)]
    return len(items) - len(missing), len(items), missing


def write_diff(week, stage, paths):
    """The stage's changes against the accepted state, for the reviewer: it reads this
    instead of whole files. Kept in the local cache, never committed."""
    parts = []
    tracked = set(lines(git("ls-files", "-z", "--"))) if paths else set()
    for p in paths:
        if p in tracked:
            parts.append(git("diff", "--", p))
        else:
            try:
                with open(os.path.join(ROOT, p), encoding="utf-8") as f:
                    body = f.read()
            except (OSError, UnicodeDecodeError):
                body = ""
            parts.append("new file %s\n%s" % (p, "".join("+" + ln for ln in body.splitlines(True))))
    text = "\n".join(parts)
    if len(text.encode("utf-8")) > MAX_DIFF_BYTES:
        text = text[:MAX_DIFF_BYTES // 2] + "\n[... diff cut here: read the files themselves for the rest]\n"
    path = os.path.join(DIFFS, week, stage + ".diff")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return os.path.relpath(path, ROOT).replace("\\", "/")


def cmd_plan(cfg, week):
    """Write the work list and decide, by counting, which stages have nothing to do."""
    import status
    worklist = status.work_list()
    os.makedirs(os.path.dirname(worklist_path(week)), exist_ok=True)
    with open(worklist_path(week), "w", encoding="utf-8", newline="\n") as f:
        json.dump(worklist, f, ensure_ascii=False, indent=1)
        f.write("\n")
    out("Work list written to %s" % os.path.relpath(worklist_path(week), ROOT).replace("\\", "/"))
    for stage in cfg["order"]:
        spec = cfg["stages"][stage]
        rec = read_record(week, stage)
        if stage == "newsletter":
            exists = os.path.exists(os.path.join(wa.NEWSLETTERS, week + ".md"))
            if exists and not rec and not pending_changes():
                write_record(week, stage, {"status": "skipped", "problems": [], "files": [], "note": "already written"})
            out("  %-12s %s" % (stage, "already written" if exists else "to write"))
            continue
        if not spec.get("work"):
            continue
        n = len(work_items(spec, worklist))
        extra = ""
        if stage == "integrity":
            reported = len((worklist.get("integrity") or {}).get("reported") or [])
            n += reported
            extra = " (%d reported in the news)" % reported if reported else ""
        if n and rec and rec.get("status") == "skipped" and rec.get("note") == "nothing to do":
            os.remove(record_path(week, stage))  # work has appeared since the first plan
            rec = None
        if n == 0 and not rec and not pending_changes():
            write_record(week, stage, {"status": "skipped", "problems": [], "files": [], "note": "nothing to do"})
            out("  %-12s skipped - nothing to do" % stage)
        else:
            out("  %-12s %d item(s)%s%s" % (stage, n, extra, "" if not rec else "  [already %s]" % rec.get("status")))
    cal = worklist.get("calendar") or {}
    for c in cal.get("changes") or []:
        out("  calendar: %s %s %s (%s)" % (c.get("change"), c.get("id"), c.get("name"), c.get("detail")))
    for season, levels in (cal.get("unknown_levels") or {}).items():
        out("  calendar: %s label levels not followed: %s" % (season, ", ".join(sorted(levels))))
    for r in cal.get("distance_unknown") or []:
        out("  calendar: distance not recognised: %s %s" % (r.get("id"), r.get("name")))
    for w in (worklist.get("health") or {}).get("warnings") or []:
        out("  health: " + w)
    for w in worklist.get("checks_for_owner") or []:
        # a national championship whose distances a person has to check (national_watch)
        out("  CHECK for the owner: %s %s %s: %s %s" % (w.get("date"), w.get("id"), w.get("name"), w.get("check"), w.get("link")))
    return 0


def cmd_note(cfg, week, stage, text):
    rec = read_record(week, stage) or {"status": "not run", "problems": [], "files": []}
    notes = (rec.get("notes") or []) + [plain(text)]
    rec = dict((k, v) for k, v in rec.items() if k not in ("stage", "week", "time"))
    rec["notes"] = notes[-10:]
    write_record(week, stage, rec)
    out("Note kept for %s." % stage)
    return 0


def cmd_can_start(cfg, week, stage):
    if stage in disabled(cfg):
        why = paused(cfg).get(stage)
        out("%s is %s (recorded as skipped); go on." % (stage, "paused: %s" % why if why else
                                                        "not used for %s" % wa.DISCIPLINE))
        return 1
    missing = unmet(cfg, week, stage)
    if missing:
        out("%s cannot start; it needs: %s" % (stage, ", ".join(missing)))
        return 1
    usable = {}
    for dep in cfg["stages"][stage].get("needs", []) + cfg["stages"][stage].get("uses", []):
        rec = read_record(week, dep)
        usable[dep] = rec.get("status") if rec else "not run"
    out("%s may start. Earlier stages: %s" % (stage, json.dumps(usable)))
    return 0


def cmd_gate(cfg, week, stage):
    spec = cfg["stages"][stage]
    missing = unmet(cfg, week, stage)
    if missing:
        write_record(week, stage, {"status": "failed", "problems": ["needs: " + ", ".join(missing)], "files": []})
        out("%s FAILED: it needs %s" % (stage, ", ".join(missing)))
        return 1
    changed = pending_changes()
    inside = [p for p in changed if matches(p, spec["paths"])]
    outside = [p for p in changed if not matches(p, spec["paths"])]
    problems = ["changed a file outside its scope: " + p for p in outside]
    problems += validate.check(spec["checks"])
    problems += shrunk_calendars(inside)
    # A format problem confined to some of the stage's files costs only those files.
    # Anything else (scope, a shrunk calendar, a problem not tied to one of its files,
    # every file bad) still discards the whole stage.
    rejected, rejected_problems = [], []
    if problems and not outside and not shrunk_calendars(inside):
        bad = sorted(p for p in inside if any(e.startswith(p + ":") for e in problems))
        if bad and len(bad) < len(inside) and all(any(e.startswith(p + ":") for p in bad) for e in problems):
            discard(bad)
            inside = [p for p in inside if p not in bad]
            if not validate.check(spec["checks"]):
                rejected, rejected_problems, problems = bad, problems, []
    if problems:
        restored, removed = discard(pending_changes())
        write_record(week, stage, {"status": "failed", "problems": problems, "files": [],
                                   "discarded": sorted(set(restored + removed + rejected))})
        out("%s FAILED the gate (%d problem(s)); its changes were discarded:\n  %s" % (stage, len(problems), "\n  ".join(problems[:40])))
        return 1
    partial = {"rejected": rejected, "problems": rejected_problems} if rejected else {"problems": []}
    if stage == "prize-money" and validate.LAST_WARNINGS:
        # the label rules (scripts/prize_rules.py): a reason to re-check a source, never to
        # change an amount to fit; they do not fail the gate
        partial["warnings"] = len(validate.LAST_WARNINGS)
        out("%d prize-money warning(s) against the label rules (not errors):\n  %s"
            % (len(validate.LAST_WARNINGS), "\n  ".join(validate.LAST_WARNINGS[:30])))
    done = completeness(cfg, week, stage, inside)
    if done:
        partial["handled"] = "%d/%d" % done[:2]
        if done[2]:
            partial["unhandled"] = done[2]
            out("%s is INCOMPLETE: %d of %d work-list item(s) handled; not handled: %s"
                % (stage, done[0], done[1], ", ".join(done[2][:20])))
    if rejected:
        out("%s: %d file(s) failed the format checks and were discarded; the rest go on:\n  %s"
            % (stage, len(rejected), "\n  ".join(rejected_problems[:40])))
    if spec.get("review") and inside:
        diff = write_diff(week, stage, inside)
        write_record(week, stage, dict(partial, status="awaiting-review", files=inside, diff=diff))
        out("%s passed the gate; %d file(s) await %sreview (diff: %s):\n  %s"
            % (stage, len(inside), "strict " if spec["review"] == "strict" else "", diff, "\n  ".join(inside)))
        return 0
    if inside:
        git("add", "--", *inside)
    write_record(week, stage, dict(partial, status="passed", files=inside,
                                   note="nothing changed" if not inside else None))
    out("%s PASSED (%d file(s) accepted)." % (stage, len(inside)))
    return 0


def plain(text):
    """Notes come from a model that has read untrusted text: keep plain words only."""
    return re.sub(r"[^\w .,;:()'/-]", "", text or "")[:300]


def cmd_review(cfg, week, stage, verdict, notes):
    notes = plain(notes)
    rec = read_record(week, stage)
    if not rec or rec.get("status") != "awaiting-review":
        out("%s is not awaiting review (status: %s)." % (stage, rec.get("status") if rec else "not run"))
        return 2
    spec = cfg["stages"][stage]
    changed = pending_changes()
    # nothing may have changed between the gate and the verdict
    drift = sorted(set(changed) ^ set(rec["files"]))
    problems = validate.check(spec["checks"])
    if drift:
        problems.append("files changed after the gate: " + ", ".join(drift))
    rejected = rec.get("rejected") or []
    if verdict == "passed" and not problems:
        git("add", "--", *rec["files"])
        record = {"status": "passed", "problems": rec.get("problems") or [], "files": rec["files"], "review": notes or "passed"}
        for k in ("rejected", "handled", "unhandled", "notes"):
            if rec.get(k):
                record[k] = rec[k]
        write_record(week, stage, record)
        out("%s PASSED review (%d file(s) accepted%s)." % (stage, len(rec["files"]),
                                                          ", %d rejected at the gate" % len(rejected) if rejected else ""))
        return 0
    restored, removed = discard(changed)
    if verdict != "passed":
        problems.append("reviewer: " + (notes or "failed, no notes given"))
    write_record(week, stage, {"status": "failed", "problems": problems + (rec.get("problems") or []), "files": [],
                               "discarded": sorted(set(restored + removed + rejected)), "review": notes})
    out("%s FAILED review; its changes were discarded:\n  %s" % (stage, "\n  ".join(problems)))
    return 1


def cmd_fresh(cfg, week):
    """For runs that rely on GitHub Actions having fetched the data: the current season's
    calendar must carry today's date. If not, record the fetch stage as failed."""
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    path = wa.calendar_path(today[:4])
    try:
        with open(path, encoding="utf-8") as f:
            updated = json.load(f).get("updated")
    except (OSError, ValueError):
        updated = None
    if updated == today:
        out("The data was fetched today (%s)." % today)
        aiu = (wa.load_json(os.path.join(wa.DATA, "integrity", "aiu.json")) or {}).get("fetched")
        if (aiu or "") < (wa.today_date() - datetime.timedelta(days=8)).isoformat():
            out("WARNING: the AIU decision tables were last fetched %s; the integrity fetch is failing." % aiu)
        return 0
    problem = "data not fetched today: calendar updated %s, today is %s (UTC)" % (updated, today)
    write_record(week, "fetch", {"status": "failed", "problems": [problem], "files": []})
    out("fetch FAILED: " + problem)
    return 1


def cmd_skip(cfg, week, stage, reason):
    reason = plain(reason)
    if pending_changes():
        out("Cannot record a skip: there are unchecked changes. Run the gate instead.")
        return 2
    write_record(week, stage, {"status": "skipped", "problems": [], "files": [], "note": reason})
    out("%s skipped: %s" % (stage, reason))
    return 0


def cmd_summary(cfg, week):
    out("Run %s (%s)" % (week, wa.DISCIPLINE))
    worst = 0
    for stage in cfg["order"]:
        rec = read_record(week, stage)
        status = rec.get("status") if rec else "not run"
        extra = ""
        if rec and rec.get("files"):
            extra = "  %d file(s)" % len(rec["files"])
        if rec and rec.get("rejected"):
            extra += "  %d file(s) rejected" % len(rec["rejected"])
        if rec and rec.get("handled"):
            extra += "  handled %s" % rec["handled"]
        if rec and rec.get("unhandled"):
            status += " (INCOMPLETE)"
        if rec and rec.get("note"):
            extra += "  (%s)" % rec["note"]
        out("  %-12s %s%s" % (stage, status, extra))
        for p in (rec or {}).get("problems", [])[:10]:
            out("      - " + p)
        for n in (rec or {}).get("notes", []):
            out("      note: " + n)
        if status == "failed":
            worst = 1
    for w in ((read_worklist(week) or {}).get("health") or {}).get("warnings") or []:
        out("  health: " + w)
    return worst


def main():
    args = sys.argv[1:]
    week = current_week()
    if "--week" in args:
        i = args.index("--week")
        week = args[i + 1]
        del args[i:i + 2]
    if not re.match(r"^\d{4}-W\d{2}$", week):
        out("Week must look like 2026-W47.")
        return 2
    cfg = contracts()
    command = args[0] if args else ""
    stage = args[1] if len(args) > 1 else None
    if command in ("gate", "review", "skip", "can-start", "note") and stage not in cfg["stages"]:
        out("Unknown stage %r. Stages: %s" % (stage, ", ".join(cfg["order"])))
        return 2
    try:
        if command == "start":
            return cmd_start(cfg, week)
        if command == "summary":
            return cmd_summary(cfg, week)
        if command == "plan":
            return cmd_plan(cfg, week)
        if command == "note" and len(args) > 2:
            return cmd_note(cfg, week, stage, " ".join(args[2:]))
        if command == "fresh":
            return cmd_fresh(cfg, week)
        if command == "can-start":
            return cmd_can_start(cfg, week, stage)
        if command == "gate":
            return cmd_gate(cfg, week, stage)
        if command == "skip" and len(args) > 2:
            return cmd_skip(cfg, week, stage, " ".join(args[2:]))
        if command == "review" and len(args) > 2 and args[2] in ("passed", "failed"):
            return cmd_review(cfg, week, stage, args[2], " ".join(args[3:]))
    except RuntimeError as e:
        out(str(e))
        return 2
    out(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
