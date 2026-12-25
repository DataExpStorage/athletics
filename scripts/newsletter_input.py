"""Gather everything the weekly newsletter may use into one file, so the writer reads one
prepared input instead of searching the data folders.

  python scripts/newsletter_input.py <week>

Builds the dashboard data first (scripts/build_index.py), so results come with the
integrity decisions already applied: an annulled line is marked `dq` (struck through on
the site) and the athletes behind it have moved up. Then writes
pipeline/runs/<week>/newsletter_input.json with:
- `stages`: the status of this week's research stages, with any rejected files;
- `results`: races of the last 7 days, top 5 per event, prize money where known, and the
  race report's summary;
- `next`: races of the next 10 days, with the announced fields;
- `entry_changes`: entry events dated in the last 7 days (new names, withdrawals);
- `news`: this week's news items;
- `integrity`: cases recorded or updated in the last 7 days, with the results they annul;
- `already_written`: whether newsletters/<week>.md exists.
Exit 0, or 1 if the dashboard data could not be built.
"""
import datetime
import json
import os
import sys

import build_index
import wa

TOP = 5


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    week = sys.argv[1]
    try:
        build_index.main()
    except SystemExit as e:
        if e.code:
            print("The dashboard data could not be built; no newsletter input written.")
            return 1
    site = wa.load_json(os.path.join(wa.SITE_DATA, "site.json")) or {}
    today = wa.today_date()
    since = (today - datetime.timedelta(days=7)).isoformat()
    until = (today + datetime.timedelta(days=10)).isoformat()
    reports = site.get("reports") or {}
    entries = site.get("entries") or {}
    races = site.get("races") or []

    def head(r):
        return dict((k, r.get(k)) for k in ("id", "name", "venue", "startDate", "tier", "major", "distance", "notInCalendar")
                    if r.get(k) is not None)

    results = []
    for r in races:
        # by the last day: a meeting over several days has its results only after it ends
        if not r.get("events") or not (since <= (r.get("endDate") or r["startDate"]) < today.isoformat()):
            continue
        item = dict(head(r), source=r.get("source"), events=[])
        for ev in r["events"]:
            rows = [dict((k, x.get(k)) for k in ("place", "mark", "name", "nat", "id", "dq", "prizeUsd", "records")
                         if x.get(k) not in (None, "")) for x in ev["results"]]
            item["events"].append({"event": ev["event"], "gender": ev["gender"], "finishers": ev.get("finishers"),
                                   "top": [x for x in rows if not x.get("dq")][:TOP],
                                   "annulled": [x for x in rows if x.get("dq")]})
        rep = reports.get(str(r["id"]))
        if rep and rep.get("reliability") != "unconfirmed":  # those never reach the newsletter
            item["report"] = dict((k, rep.get(k)) for k in ("title", "publisher", "reliability", "source", "weather", "story", "performances", "dnf")
                                  if rep.get(k))
        if r.get("prize"):
            item["prize"] = r["prize"]
        results.append(item)
    upcoming = []
    for r in races:
        if r.get("events") or not (today.isoformat() <= r["startDate"] <= until):
            continue
        e = entries.get(str(r["id"])) or {}
        tiers = wa.config().get("entries_tiers")  # None: every tier's field is researched
        if tiers is not None and r.get("tier") not in tiers:
            upcoming.append(dict(head(r), fieldResearched=False))
            continue
        upcoming.append(dict(head(r), field=[dict((k, x.get(k)) for k in ("name", "nat", "gender", "pb", "status")
                                                   if x.get(k)) for x in e.get("entries") or []]))
    changes = []
    folder = os.path.join(wa.DATA, "entries")
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        doc = wa.load_json(os.path.join(folder, name)) or {}
        for e in doc.get("entries") or []:
            for h in e.get("history") or []:
                if since <= (h.get("date") or "") <= today.isoformat():
                    changes.append({"raceId": doc.get("raceId"), "name": e.get("name"), "type": h.get("type"),
                                    "date": h.get("date"), "reason": h.get("reason"), "source": h.get("source"),
                                    "reliability": h.get("reliability")})
    cases = [c for c in site.get("integrity") or []
             if (c.get("recorded") or "") >= since or (c.get("updated") or "") >= since]
    stages = {}
    for stage in ("news", "integrity", "reports", "prize-money", "entries", "team"):
        rec = wa.load_json(os.path.join(wa.ROOT, wa.RUNS_REL, week, stage + ".json")) or {}
        stages[stage] = dict((k, rec.get(k)) for k in ("status", "rejected", "unhandled") if rec.get(k)) or {"status": "not run"}
    # the Monday browser run's report: races whose results it could not obtain
    browser = wa.load_json(os.path.join(wa.DATA, "browser_fetch", week + ".json")) or {}
    obtained = ("new", "updated", "unchanged", "held without followed events")
    missing = [dict((k, x.get(k)) for k in ("id", "name", "endDate", "tier", "status"))
               for x in (browser.get("results") or {}).get("races") or [] if x.get("status") not in obtained]
    out = {
        "week": week, "today": today.isoformat(), "window": {"results_from": since, "next_until": until},
        "results_missing": missing if browser else None,
        "already_written": os.path.exists(os.path.join(wa.NEWSLETTERS, week + ".md")),
        "stages": stages, "results": results, "next": upcoming, "entry_changes": changes,
        "news": (wa.load_json(os.path.join(wa.DATA, "news", week + ".json")) or {}).get("items") or [],
        "integrity": cases,
    }
    path = os.path.join(wa.ROOT, wa.RUNS_REL, week, "newsletter_input.json")
    wa.save_json(path, out)
    print("Newsletter input written to %s: %d race(s) with results, %d coming up, %d entry change(s), "
          "%d news item(s), %d integrity case(s)." % (os.path.relpath(path, wa.ROOT).replace("\\", "/"), len(results),
                                                       len(upcoming), len(changes), len(out["news"]), len(cases)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
