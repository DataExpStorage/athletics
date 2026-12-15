"""Show what has been gathered for each priority race, and what is still missing.

Usage: python scripts/status.py            every race
       python scripts/status.py --missing  only races with something missing
       python scripts/status.py --json [--out FILE]
                                           the work list for the pipeline stages
"""
import datetime
import glob
import json
import os
import sys

import wa
from fetch_integrity import match as aiu_match, our_athletes, tokens as name_tokens

ENTRY_WINDOW_DAYS = 42      # entries are tracked from six weeks before a race
RECENT_DAYS = 7
NEXT_DAYS = 10
BACKLOG_PER_RUN = 5         # older gaps handed to a stage in one run
TEAM_NEW_PER_RUN = 15
TEAM_VERIFY_PER_RUN = 5
PRIZE_UPCOMING_PER_RUN = 8  # races of the next six weeks whose prize table may be out already
PRIZE_RETRY_DAYS = 28       # a race whose prize table was searched for and not found waits this long
DOPING_WORDS = ("ban", "doping", "suspen", "annul", "disqualif", "aiu", "integrity", "epo", "anti-doping")


def integrity_work():
    """Decisions to record or update (stage integrity). The fetch stage stores the AIU
    tables in data/integrity/aiu.json; the cases already recorded are in
    data/integrity/cases.json."""
    aiu = wa.load_json(os.path.join(wa.DATA, "integrity", "aiu.json")) or {}
    doc = wa.load_json(os.path.join(wa.DATA, "integrity", "cases.json")) or {}
    cases = doc.get("cases") or []
    known = set((str(c.get("athleteId")), c.get("decisionDate")) for c in cases)
    # matches the stage found to be a different person (same name)
    known |= set((str(r.get("athleteId")), r.get("decisionDate")) for r in doc.get("notSame") or [])
    tracked = set(str(c.get("athleteId")) for c in cases)
    people = our_athletes()
    out = {"new": [], "changed": [], "appealed": [], "appeal_decided": [], "reported": []}
    for m in aiu.get("matches") or []:
        if m["table"] != "firstInstance":
            continue
        row = aiu["firstInstance"][m["index"]]
        item = dict(row, athleteId=m["athleteId"], name=m["name"], decisionText=m.get("decisionText", []))
        if (m["athleteId"], row["date"]) not in known:
            out["new"].append(item)
            continue
        case = next(c for c in cases if (str(c.get("athleteId")), c.get("decisionDate")) == (m["athleteId"], row["date"]))
        if row.get("status") != case.get("status") and not (case.get("appeal") or {}).get("decided"):
            out["changed"].append(dict(item, recordedStatus=case.get("status")))

    def case_of(row, fields):
        for f in fields:
            p = aiu_match(row.get(f), row.get("nat"), people)
            if p and p[0] in tracked:
                return next(c for c in reversed(cases) if str(c.get("athleteId")) == p[0])
        return None

    for row in aiu.get("pendingAppeals") or []:
        case = case_of(row, ("appellant", "respondent"))
        if case and not case.get("final") and not case.get("appeal"):
            out["appealed"].append(dict(row, athleteId=case["athleteId"], name=case["name"]))
    for row in aiu.get("appealDecisions") or []:
        case = case_of(row, ("appellant", "respondent"))
        if case and row.get("date", "") >= case.get("decisionDate", "") and not (case.get("appeal") or {}).get("decided"):
            out["appeal_decided"].append(dict(row, athleteId=case["athleteId"], name=case["name"]))
    # bans reported in the week's news before the AIU tables list them: the stage looks
    # for the AIU's own publication; nothing changes until one is found
    matched = set(m["athleteId"] for m in aiu.get("matches") or [])
    for path in sorted(glob.glob(os.path.join(wa.DATA, "news", "*.json")))[-8:]:
        for it in (wa.load_json(path) or {}).get("items") or []:
            text = ("%s %s" % (it.get("headline"), it.get("summary"))).lower()
            if not any(w in text for w in DOPING_WORDS):
                continue
            for name in it.get("athletes") or []:
                t = name_tokens(name)
                hits = [p for p in people if len(t) >= 2 and (p[3] == t or t <= p[3])]
                if len(hits) == 1 and hits[0][0] not in matched and hits[0][0] not in tracked \
                        and hits[0][3] & name_tokens(it.get("headline")):
                    out["reported"].append({"athleteId": hits[0][0], "name": hits[0][1], "nat": hits[0][2],
                                            "headline": it.get("headline"), "date": it.get("date"),
                                            "source": it.get("source"), "races": it.get("races") or []})
    return out


def race_rows():
    prize_cfg = wa.load_json(os.path.join(wa.ROOT, "config", "prize_money.json"), {"races": {}})
    prize = prize_cfg.get("races") or {}
    searched = prize_cfg.get("searched") or {}
    today = wa.today()
    retry_from = (datetime.date.today() - datetime.timedelta(days=PRIZE_RETRY_DAYS)).isoformat()
    rows = []
    for r in wa.all_races():
        rid = str(r["id"])
        run = os.path.exists(os.path.join(wa.DATA, "results", rid + ".json"))
        rows.append(dict(r, rid=rid, run=run,
                         upcoming=not run and r["endDate"] >= today,
                         has_prize=rid in prize,
                         # no prize table to look for, or searched for recently without success
                         prize_waits=rid in searched and (searched[rid].get("checked") or "") >= retry_from,
                         prize_searched=(searched.get(rid) or {}).get("checked"),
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


def work_list():
    """What each research stage should look at in this run: this week's items first,
    then a few from the backlog (most important and most recent first)."""
    today = datetime.date.today()
    day = lambda n: (today + datetime.timedelta(days=n)).isoformat()  # noqa: E731
    rows = race_rows()
    recent = [r for r in rows if r["run"] and r["startDate"] >= day(-RECENT_DAYS)]

    def backlog(flag, skip=None):
        older = [r for r in rows if r["run"] and not r[flag] and not (skip and r[skip])
                 and r["startDate"] < day(-RECENT_DAYS)]
        older.sort(key=lambda r: (0 if r.get("major") else 1 if r["tier"] in ("Platinum", "Championship") else 2,
                                  -int(r["startDate"].replace("-", ""))))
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

    # calendar changes since the last weekly run, for the owner (the calendar grows and
    # changes during a season); fetch_calendar.py records them
    cfg = wa.config()
    known = set(cfg["tiers"]) | set(cfg.get("label_levels_known", []))
    calendar = {"changes": [], "unknown_levels": {}, "distance_unknown": []}
    for season, cal in wa.calendars():
        calendar["changes"] += [dict((k, c.get(k)) for k in ("date", "season", "change", "id", "name", "detail"))
                                for c in cal.get("changes") or [] if c.get("date", "") >= day(-RECENT_DAYS)]
        levels = dict((k, n) for k, n in (cal.get("labelRaceCounts") or {}).items() if k not in known)
        if levels:
            calendar["unknown_levels"][str(season)] = levels
        calendar["distance_unknown"] += [{"id": r["id"], "name": r["name"], "startDate": r["startDate"]}
                                         for r in cal.get("races") or [] if r.get("distance") == "other"]

    return {
        "today": today.isoformat(),
        "week": "%04d-W%02d" % today.isocalendar()[:2],
        "seasons": [s for s, _ in wa.calendars()],
        "races_last_7_days": [brief(r) for r in recent],
        "races_next_10_days": [brief(r) for r in rows if r["upcoming"] and r["startDate"] <= day(NEXT_DAYS)],
        "reports": {"this_week": [brief(r) for r in recent if not r["has_report"]], "backlog": backlog("has_report")},
        "prize-money": {"this_week": [brief(r) for r in recent if not r["has_prize"] and not r["prize_waits"]],
                        # organisers often publish the table before race day
                        "upcoming": [brief(r) for r in sorted(
                            (r for r in rows if r["upcoming"] and r["startDate"] <= day(ENTRY_WINDOW_DAYS)
                             and not r["has_prize"] and not r["prize_waits"]),
                            key=lambda r: r["startDate"])][:PRIZE_UPCOMING_PER_RUN],
                        "backlog": backlog("has_prize", "prize_waits")},
        "entries": {
            "upcoming": [dict(brief(r), has_file=r["has_entries"]) for r in rows
                         if r["upcoming"] and r["startDate"] <= day(ENTRY_WINDOW_DAYS)],
            "just_run": [brief(r) for r in recent if r["has_entries"]],
            # races already run whose announced field was never researched
            "backlog": backlog("has_field"),
        },
        "team": {"new_profiles": no_team[:TEAM_NEW_PER_RUN], "to_verify": unverified[:TEAM_VERIFY_PER_RUN],
                 "waiting": max(0, len(no_team) - TEAM_NEW_PER_RUN)},
        "calendar": calendar,
        "integrity": integrity_work(),
    }


def main():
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
        if r["run"] and not r["has_prize"]:
            missing.append("prize money" + (" (not found %s)" % r["prize_searched"] if r["prize_searched"] else ""))
        if r["run"] and not r["has_report"]:
            missing.append("race report")
        if (r["upcoming"] and not r["has_entries"]) or (r["run"] and not r["has_field"]):
            missing.append("entries")
        if not r["run"] and not r["upcoming"]:
            missing.append("results")
        if only_missing and not missing:
            continue
        tier = r["tier"] + (" (Major)" if r.get("major") else "")
        lines.append("%s  %-8s %-16s %-14s %-44s %s" % (
            r["startDate"], r["rid"], tier, r["distance"], r["name"][:44],
            "missing: " + ", ".join(missing) if missing else "complete"))
    text = "\n".join(lines) + "\n\nRaces run: %d (prize money %d, race report %d, entries %d). Upcoming: %d (entries %d).\n" % (
        totals["run"], totals["prize"], totals["report"], totals["past_entries"], totals["upcoming"], totals["entries"])
    sys.stdout.buffer.write(text.encode("utf-8", "replace"))


if __name__ == "__main__":
    main()
