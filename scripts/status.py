"""Show what has been gathered for each priority race, and what is still missing.

Usage: python scripts/status.py            every race
       python scripts/status.py --missing  only races with something missing
       python scripts/status.py --json [--out FILE]
                                           the work list for the pipeline stages
       python scripts/status.py --previews the races a midweek preview run should
                                           research now (preview_run in the settings)
Add --discipline race-walking for another discipline (default road running).
"""
import datetime
import glob
import json
import os
import sys

import wa

ENTRY_WINDOW_DAYS = 42      # entries are tracked from six weeks before a race
RECENT_DAYS = 7
NEXT_DAYS = 10
BACKLOG_PER_RUN = 5         # older gaps handed to a stage in one run
TEAM_NEW_PER_RUN = 15
TEAM_VERIFY_PER_RUN = 5


def race_rows():
    prize = wa.load_json(os.path.join(wa.DCONFIG, "prize_money.json"), {"races": {}})["races"]
    today = wa.today()
    rows = []
    for r in wa.all_races():
        rid = str(r["id"])
        res = wa.load_json(os.path.join(wa.DATA, "results", rid + ".json"))
        run = res is not None
        rows.append(dict(r, rid=rid, run=run,
                         # held, but without any event the discipline follows: nothing to research
                         followed=bool(res and res.get("events")),
                         upcoming=not run and r["endDate"] >= today,
                         has_prize=rid in prize,
                         has_report=os.path.exists(os.path.join(wa.DATA, "reports", rid + ".json")),
                         has_entries=os.path.exists(os.path.join(wa.DATA, "entries", rid + ".json")),
                         has_field=field_tracked(rid)))
    return rows


def field_tracked(rid):
    """True once the race's entry file has been researched for the whole field: it holds an
    announced athlete, or says it was searched (`searched`), not only a stray withdrawal."""
    doc = wa.load_json(os.path.join(wa.DATA, "entries", rid + ".json"))
    return bool(doc) and (bool(doc.get("searched")) or any(
        h.get("type") in ("announced", "confirmed") for e in doc.get("entries", []) for h in e.get("history", [])))


def brief(r):
    return {"id": r["id"], "name": r["name"], "date": r["startDate"], "tier": r["tier"],
            "major": bool(r.get("major")), "distance": r["distance"], "venue": r.get("venue")}


def priority(r):
    """Backlog order: Marathon Majors first, then the tier groups in research_priority
    (discipline settings), then everything else."""
    if r.get("major"):
        return 0
    groups = wa.config().get("research_priority") or [["Platinum", "Championship"]]
    for i, tiers in enumerate(groups):
        if r["tier"] in tiers:
            return i + 1
    return len(groups) + 1


def entries_tiers():
    """Tiers whose announced fields the entries stage researches (entries_tiers in the
    settings; every tier when it is not set)."""
    return wa.config().get("entries_tiers")


def researched(r):
    tiers = entries_tiers()
    return tiers is None or r["tier"] in tiers


def previews():
    """Races in a researched tier that start in the next 1 to preview_run.days_ahead days:
    their World Athletics previews come out about three days before, after the Monday run."""
    spec = wa.config().get("preview_run")
    today = datetime.date.fromisoformat(wa.today())
    out = {"discipline": wa.DISCIPLINE, "today": today.isoformat(),
           "week": "%04d-W%02d" % today.isocalendar()[:2], "races": []}
    if not spec:
        out["note"] = "no preview run is set up for this discipline (preview_run)"
        return out
    last = (today + datetime.timedelta(days=spec["days_ahead"])).isoformat()
    out["races"] = [brief(r) for r in race_rows()
                    if r["upcoming"] and researched(r) and today.isoformat() < r["startDate"] <= last]
    return out


def checks_for_owner():
    """Events the calendar refresh found for a national_watch rule: a person decides."""
    out = []
    for season, cal in wa.calendars():
        for w in cal.get("watch") or []:
            out.append({"id": w["id"], "name": w["name"], "date": w["startDate"], "venue": w.get("venue"),
                        "check": w["check"], "link": wa.BASE + "/competition/calendar-results/results/%s" % w["id"]})
    return out


def work_list():
    """What each research stage should look at in this run: this week's items first,
    then a few from the backlog (most important and most recent first)."""
    today = datetime.date.today()
    day = lambda n: (today + datetime.timedelta(days=n)).isoformat()  # noqa: E731
    rows = race_rows()
    recent = [r for r in rows if r["followed"] and r["startDate"] >= day(-RECENT_DAYS)]

    def backlog(flag, only=lambda r: True):
        older = [r for r in rows if r["followed"] and not r[flag] and r["startDate"] < day(-RECENT_DAYS) and only(r)]
        older.sort(key=lambda r: (priority(r), -int(r["startDate"].replace("-", ""))))
        return [brief(r) for r in older[:BACKLOG_PER_RUN]]

    profiles = sorted(os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(wa.DATA, "athletes", "*.json")))
    no_team, unverified = [], []
    for aid in profiles:
        team = wa.load_json(os.path.join(wa.DATA, "team", aid + ".json"))
        prof = wa.load_json(os.path.join(wa.DATA, "athletes", aid + ".json")) or {}
        name = ("%s %s" % (prof.get("givenName") or "", prof.get("familyName") or "")).strip()
        if not team:
            no_team.append({"athleteId": aid, "name": name, "country": prof.get("country")})
        elif any(isinstance(team.get(k), dict) and team[k].get("verified") is False for k in ("coach", "shoe", "agency", "manager")):
            unverified.append({"athleteId": aid, "name": name, "checked": team.get("checked")})
    unverified.sort(key=lambda t: t.get("checked") or "")

    prize_on = wa.config().get("prize_money", True)
    return {
        "discipline": wa.DISCIPLINE,
        # every path a stage reads or writes is relative to this folder ("" = repository root)
        "root": wa.DROOT_REL + "/" if wa.DROOT_REL else "",
        "today": today.isoformat(),
        "week": "%04d-W%02d" % today.isocalendar()[:2],
        "seasons": [s for s, _ in wa.calendars()],
        "races_last_7_days": [brief(r) for r in recent],
        "races_next_10_days": [brief(r) for r in rows if r["upcoming"] and r["startDate"] <= day(NEXT_DAYS)],
        "reports": {"this_week": [brief(r) for r in recent if not r["has_report"]], "backlog": backlog("has_report")},
        "prize-money": {"this_week": [brief(r) for r in recent if not r["has_prize"]] if prize_on else [],
                        "backlog": backlog("has_prize") if prize_on else []},
        "entries": {
            "upcoming": [dict(brief(r), has_file=r["has_entries"]) for r in rows
                         if r["upcoming"] and r["startDate"] <= day(ENTRY_WINDOW_DAYS) and researched(r)],
            "just_run": [brief(r) for r in recent if r["has_entries"]],
            # races already run whose announced field was never researched
            "backlog": backlog("has_field", researched),
            # upcoming races in tiers whose fields are not researched (entries_tiers): listed only
            "not_researched": [brief(r) for r in rows
                               if r["upcoming"] and r["startDate"] <= day(ENTRY_WINDOW_DAYS) and not researched(r)],
        },
        # requests for a person (national_watch): listed events to check by hand
        "checks_for_owner": checks_for_owner(),
        "team": {"new_profiles": no_team[:TEAM_NEW_PER_RUN], "to_verify": unverified[:TEAM_VERIFY_PER_RUN],
                 "waiting": max(0, len(no_team) - TEAM_NEW_PER_RUN)},
    }


def main():
    if "--previews" in sys.argv:
        sys.stdout.buffer.write((json.dumps(previews(), ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
        return
    if "--json" in sys.argv:
        text = json.dumps(work_list(), ensure_ascii=False, indent=1) + "\n"
        if "--out" in sys.argv:
            path = sys.argv[sys.argv.index("--out") + 1]
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            print("Work list written to %s" % path)
        else:
            sys.stdout.buffer.write(text.encode("utf-8"))
        return
    only_missing = "--missing" in sys.argv
    totals = {"run": 0, "prize": 0, "report": 0, "upcoming": 0, "entries": 0, "past_entries": 0}
    lines = []
    for r in race_rows():
        totals["run"] += r["run"]
        totals["upcoming"] += r["upcoming"]
        totals["prize"] += r["run"] and r["has_prize"]
        totals["report"] += r["run"] and r["has_report"]
        totals["entries"] += r["upcoming"] and r["has_entries"]
        totals["past_entries"] += r["run"] and r["has_field"]
        missing = []
        if r["run"] and not r["followed"]:
            lines.append("%s  %-8s %-16s %-14s %-44s %s" % (r["startDate"], r["rid"], r["tier"], r["distance"], r["name"][:44],
                                                            "held without followed events"))
            continue
        if r["run"] and not r["has_prize"] and wa.config().get("prize_money", True):
            missing.append("prize money")
        if r["run"] and not r["has_report"]:
            missing.append("race report")
        if researched(r) and ((r["upcoming"] and not r["has_entries"]) or (r["run"] and r["followed"] and not r["has_field"])):
            missing.append("entries")
        if not r["run"] and not r["upcoming"]:
            missing.append("results")
        if only_missing and not missing:
            continue
        tier = r["tier"] + (" (Major)" if r.get("major") else "")
        lines.append("%s  %-8s %-16s %-14s %-44s %s" % (
            r["startDate"], r["rid"], tier, r["distance"], r["name"][:44],
            "missing: " + ", ".join(missing) if missing else "complete"))
    for w in checks_for_owner():
        lines.append("CHECK  %s  %s  %s: %s" % (w["date"], w["id"], w["name"][:44], w["check"]))
    text = "\n".join(lines) + "\n\nRaces run: %d (prize money %d, race report %d, entries %d). Upcoming: %d (entries %d).\n" % (
        totals["run"], totals["prize"], totals["report"], totals["past_entries"], totals["upcoming"], totals["entries"])
    sys.stdout.buffer.write(text.encode("utf-8", "replace"))


if __name__ == "__main__":
    main()
