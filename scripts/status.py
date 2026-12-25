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
from fetch_integrity import match as aiu_match, our_athletes, tokens as name_tokens
from fetch_rates import needed as rates_needed

ENTRY_WINDOW_DAYS = 42      # entries are tracked from six weeks before a race
RECENT_DAYS = 7
NEXT_DAYS = 10
BACKLOG_PER_RUN = 5         # older gaps handed to a stage in one run
TEAM_NEW_PER_RUN = 15
TEAM_VERIFY_PER_RUN = 5
PRIZE_UPCOMING_PER_RUN = 8  # races of the next six weeks whose prize table may be out already
PRIZE_RETRY_DAYS = 28       # a race whose prize table was searched for and not found waits this long
REPORT_ARTICLE_DAYS = 10    # press items up to this long after a race are offered as its report
REPORT_RETRY_DAYS = 28      # likewise a race whose report was searched for and not found
ENTRIES_SOON_DAYS = 14      # upcoming races this close are checked for entries every week...
ENTRIES_RECHECK_DAYS = 14   # ...further ones only when their file was last checked this long ago
ENTRIES_UPCOMING_PER_RUN = 8
PRESS_TRANSLATE_PER_RUN = 40  # press titles translated in one run (Japanese, Swahili, Amharic)
AIU_MAX_AGE_DAYS = 8        # the AIU tables are fetched weekly; older means the fetch is failing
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
        case = next((c for c in cases if (str(c.get("athleteId")), c.get("decisionDate")) == (m["athleteId"], row["date"])), None)
        if case is None:
            continue  # recorded as a different person with the same name (notSame)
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
    prize_cfg = wa.load_json(os.path.join(wa.DCONFIG, "prize_money.json"), {"races": {}})
    prize = prize_cfg.get("races") or {}
    searched = prize_cfg.get("searched") or {}
    today = wa.today()
    retry_from = (wa.today_date() - datetime.timedelta(days=PRIZE_RETRY_DAYS)).isoformat()
    report_retry_from = (wa.today_date() - datetime.timedelta(days=REPORT_RETRY_DAYS)).isoformat()
    report_searched = (wa.load_json(os.path.join(wa.DATA, "reports_searched.json")) or {}).get("races") or {}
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
                         # no prize table to look for, or searched for recently without success
                         prize_waits=rid in searched and (searched[rid].get("checked") or "") >= retry_from,
                         prize_searched=(searched.get(rid) or {}).get("checked"),
                         has_report=os.path.exists(os.path.join(wa.DATA, "reports", rid + ".json")),
                         # searches made before 22 Dec 2026 looked at World Athletics only (no
                         # "scope"): they do not hold a race back from a search of the press
                         report_waits=(report_searched.get(rid) or {}).get("scope") == "press"
                         and (report_searched[rid].get("checked") or "") >= report_retry_from,
                         entries_checked=(wa.load_json(os.path.join(wa.DATA, "entries", rid + ".json")) or {}).get("checked"),
                         has_entries=os.path.exists(os.path.join(wa.DATA, "entries", rid + ".json")),
                         has_field=field_tracked(rid)))
    return rows


def field_tracked(rid):
    """True once the race's entry file has been researched for the whole field: it holds an
    announced athlete, or says it was searched (`searched`), not only a stray withdrawal."""
    doc = wa.load_json(os.path.join(wa.DATA, "entries", rid + ".json"))
    return bool(doc) and (bool(doc.get("searched")) or any(
        h.get("type") in ("announced", "confirmed") for e in doc.get("entries", []) for h in e.get("history", [])))


def announced_not_finished(rid):
    """Athletes the entry file lists as running (announced or confirmed, not withdrawn)
    who are not among the race's stored finishers: candidates for a late withdrawal,
    a DNS or a DNF that the entries stage should look into."""
    doc = wa.load_json(os.path.join(wa.DATA, "entries", rid + ".json")) or {}
    res = wa.load_json(os.path.join(wa.DATA, "results", rid + ".json")) or {}
    ids = set(str(x.get("athleteId")) for e in res.get("events", []) for x in e.get("results", []))
    names = set(str(x.get("name", "")).lower() for e in res.get("events", []) for x in e.get("results", []))
    out = []
    for e in doc.get("entries", []):
        last = (e.get("history") or [{}])[-1].get("type")
        if last == "withdrawn":
            continue
        if (e.get("athleteId") is not None and str(e["athleteId"]) in ids) or str(e.get("name", "")).lower() in names:
            continue
        out.append({"name": e.get("name"), "gender": e.get("gender"), "athleteId": e.get("athleteId")})
    return out


def health(rows):
    """How old the fetched data is, and gaps a script can see: for the run's report."""
    today = wa.today_date()

    def age(iso):
        try:
            return (today - datetime.date.fromisoformat(str(iso)[:10])).days
        except ValueError:
            return None
    aiu = wa.load_json(os.path.join(wa.DATA, "integrity", "aiu.json")) or {}
    out = {"aiu_fetched": aiu.get("fetched"), "aiu_age_days": age(aiu.get("fetched")),
           "calendar_updated": dict((str(season), cal.get("updated")) for season, cal in wa.calendars()),
           "last_profile_fetched": None, "past_races_without_results": [], "prize_without_rate": [],
           "toplists_updated": {},
           "warnings": []}
    for f in glob.glob(os.path.join(wa.DATA, "toplists", "*", "*.json")):
        t = wa.load_json(f) or {}
        season = str(t.get("season"))
        out["toplists_updated"][season] = min(out["toplists_updated"].get(season) or "9999", t.get("updated") or "")
    fetched = [((wa.load_json(f) or {}).get("fetched") or "") for f in glob.glob(os.path.join(wa.DATA, "athletes", "*.json"))]
    out["last_profile_fetched"] = max(fetched) if fetched else None
    out["past_races_without_results"] = [brief(r) for r in rows
                                         if not r["run"] and not r["upcoming"] and not r.get("notInCalendar")]
    prize = wa.load_json(os.path.join(wa.DCONFIG, "prize_money.json"), {"races": {}})
    rates = (wa.load_json(os.path.join(wa.DATA, "exchange_rates.json")) or {}).get("rates") or {}
    out["prize_without_rate"] = ["%s %s" % p for p in sorted(rates_needed(prize, wa.all_races(), today.isoformat()))
                                 if p[1] not in rates.get(p[0], {})]
    w = out["warnings"]
    if out["aiu_age_days"] is None or out["aiu_age_days"] > AIU_MAX_AGE_DAYS:
        w.append("AIU decision tables last fetched %s: the integrity fetch is failing" % out["aiu_fetched"])
    for season, updated in out["calendar_updated"].items():
        a = age(updated)
        if a is None or a > AIU_MAX_AGE_DAYS:
            w.append("calendar %s last updated %s" % (season, updated))
    a = age(out["last_profile_fetched"]) if out["last_profile_fetched"] else None
    if a is None or a > 3:
        w.append("no athlete profile fetched since %s: the profile batches are failing" % out["last_profile_fetched"])
    for season in wa.active_seasons():
        updated = out["toplists_updated"].get(str(season))
        a = age(updated) if updated else None
        if season <= today.year and today.isoformat() >= "%d-03-01" % season and (a is None or a > AIU_MAX_AGE_DAYS):
            w.append("season %d top lists last updated %s: the top-list fetch is failing" % (season, updated))
    if out["past_races_without_results"]:
        w.append("%d past race(s) without results" % len(out["past_races_without_results"]))
    if out["prize_without_rate"]:
        w.append("%d prize table(s) without an exchange rate: left out of USD totals" % len(out["prize_without_rate"]))
    for r in rows:
        res = wa.load_json(os.path.join(wa.DATA, "results", r["rid"] + ".json")) or {}
        if res.get("missingDays"):
            w.append("results of %s (%s) lack day(s) %s: the results fetch reads them again each run"
                     % (r["name"], r["rid"], ", ".join(res["missingDays"])))
    return out


def press_items():
    """The items of the press index and of every weekly press review, once each, with the
    index's (fresher) tags. Reviews keep the items the index drops after 21 days."""
    items = {}
    for path in sorted(glob.glob(os.path.join(wa.DATA, "press", "*.json"))) + [os.path.join(wa.DATA, "press_index.json")]:
        for i in (wa.load_json(path) or {}).get("items") or []:
            items[i["url"]] = i
    return list(items.values())


def press_grades():
    reg = wa.load_json(os.path.join(wa.DCONFIG, "press_sources.json")) or {}
    return dict((s["id"], (s.get("name"), s.get("grade"))) for s in reg.get("sources") or [])


def press_articles(r, items, grades, after):
    """Press items tagged with the race: possible reports (after) or previews from before it
    starts. The research stages open these before searching the web. Possible reports count
    from the day before the start: a feed dates its items in its own time zone, so a report
    of a morning race in Asia can carry the day before."""
    try:
        end = datetime.date.fromisoformat(r["endDate"])
        since = (datetime.date.fromisoformat(r["startDate"]) - datetime.timedelta(days=1)).isoformat()
    except ValueError:
        return []
    until = (end + datetime.timedelta(days=REPORT_ARTICLE_DAYS)).isoformat()
    rank = {"official": 0, "reported": 1, "unconfirmed": 2}
    out = []
    for i in items:
        date = i.get("date") or ""
        if r["id"] not in (i.get("races") or []) or not (since <= date <= until if after else date < r["startDate"]):
            continue
        name, grade = grades.get(i.get("source"), (i.get("source"), None))
        out.append({"title": i.get("title"), "publisher": name, "grade": grade, "language": i.get("language"),
                    "date": date, "url": i["url"]})
    # the best grade first; reports nearest the race first, previews newest first
    out.sort(key=lambda a: a["date"], reverse=not after)
    out.sort(key=lambda a: rank.get(a["grade"], 3))
    if after:
        # earlier ones only fill the places left: during a meeting of several days, and last
        # the day before, when most items are previews
        out.sort(key=lambda a: 0 if a["date"] >= r["endDate"] else 1 if a["date"] >= r["startDate"] else 2)
    return out[:8]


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
                        "check": w["check"], "link": wa.BASE + "/en/competitions/calendar-results/results/%s" % w["id"]})
    return out


def press_work():
    """Press items in a language the register asks to translate (config/press_sources.json
    'translate') whose title has no English translation yet (data/press_translations.json).
    A title the stage has skipped, with its reason, is not offered again."""
    reg = wa.load_json(os.path.join(wa.DCONFIG, "press_sources.json")) or {}
    langs = set(reg.get("translate") or [])
    if not langs:
        return {"to_translate": []}
    stored = wa.load_json(os.path.join(wa.DATA, "press_translations.json")) or {}
    done = set(stored.get("titles") or {}) | set(stored.get("skipped") or {})
    items = (wa.load_json(os.path.join(wa.DATA, "press_index.json")) or {}).get("items") or []
    todo = [{"url": i["url"], "language": i.get("language"), "source": i.get("source"), "title": i.get("title")}
            for i in items if i.get("language") in langs and i.get("url") not in done]
    return {"to_translate": todo[:PRESS_TRANSLATE_PER_RUN],
            "waiting": max(0, len(todo) - PRESS_TRANSLATE_PER_RUN)}


def work_list():
    """What each research stage should look at in this run: this week's items first,
    then a few from the backlog (most important and most recent first)."""
    today = wa.today_date()
    day = lambda n: (today + datetime.timedelta(days=n)).isoformat()  # noqa: E731
    rows = race_rows()
    # by the last day: a meeting over several days has its results only after it ends
    recent = [r for r in rows if r["followed"] and r["endDate"] >= day(-RECENT_DAYS)]

    def backlog(flag, skip=None, only=lambda r: True, item=brief):
        older = [r for r in rows if r["followed"] and not r[flag] and not (skip and r[skip])
                 and r["endDate"] < day(-RECENT_DAYS) and only(r)]
        older.sort(key=lambda r: (priority(r), -int(r["startDate"].replace("-", ""))))
        return [item(r) for r in older[:BACKLOG_PER_RUN]]

    press, grades = press_items(), press_grades()

    def with_reports(r):
        return dict(brief(r), articles=press_articles(r, press, grades, after=True))
    profiles = sorted(os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(wa.DATA, "athletes", "*.json")))
    no_team, unverified, to_research = [], [], []
    for aid in profiles:
        team = wa.load_json(os.path.join(wa.DATA, "team", aid + ".json"))
        prof = wa.load_json(os.path.join(wa.DATA, "athletes", aid + ".json")) or {}
        name = ("%s %s" % (prof.get("givenName") or "", prof.get("familyName") or "")).strip()
        if not team:
            no_team.append({"athleteId": aid, "name": name, "country": prof.get("country")})
        else:
            items = [team.get(k) for k in ("coach", "shoe", "agency", "manager") if isinstance(team.get(k), dict)]
            if any(i.get("verified") is False and i.get("needsResearch") for i in items):
                # the verifier opened the source and it did not state the fact: research again
                to_research.append({"athleteId": aid, "name": name, "checked": team.get("checked")})
            elif any(i.get("verified") is False for i in items):
                unverified.append({"athleteId": aid, "name": name, "checked": team.get("checked")})
    unverified.sort(key=lambda t: t.get("checked") or "")
    to_research.sort(key=lambda t: t.get("checked") or "")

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

    prize_on = wa.prize_on()
    return {
        "discipline": wa.DISCIPLINE,
        # every path a stage reads or writes is relative to this folder ("" = repository root)
        "root": wa.DROOT_REL + "/" if wa.DROOT_REL else "",
        "today": today.isoformat(),
        "week": "%04d-W%02d" % today.isocalendar()[:2],
        "seasons": [s for s, _ in wa.calendars()],
        "races_last_7_days": [brief(r) for r in recent],
        "races_next_10_days": [brief(r) for r in rows if r["upcoming"] and r["startDate"] <= day(NEXT_DAYS)],
        "reports": {"this_week": [with_reports(r) for r in recent
                                  if not r["has_report"] and not r["report_waits"]],
                    "backlog": backlog("has_report", "report_waits", item=with_reports)},
        "prize-money": {"this_week": [brief(r) for r in recent if not r["has_prize"] and not r["prize_waits"]] if prize_on else [],
                        # organisers often publish the table before race day
                        "upcoming": [brief(r) for r in sorted(
                            (r for r in rows if r["upcoming"] and r["startDate"] <= day(ENTRY_WINDOW_DAYS)
                             and not r["has_prize"] and not r["prize_waits"]),
                            key=lambda r: r["startDate"])][:PRIZE_UPCOMING_PER_RUN] if prize_on else [],
                        "backlog": backlog("has_prize", "prize_waits") if prize_on else []},
        "entries": {
            # races close to race day every week; the rest of the six-week window only when
            # their file has not been checked for two weeks
            "upcoming": [dict(brief(r), has_file=r["has_entries"],
                              articles=press_articles(r, press, grades, after=False)) for r in sorted(
                (r for r in rows if r["upcoming"] and r["startDate"] <= day(ENTRY_WINDOW_DAYS) and researched(r)
                 and (r["startDate"] <= day(ENTRIES_SOON_DAYS) or not r["has_entries"]
                      or (r["entries_checked"] or "") < day(-ENTRIES_RECHECK_DAYS))),
                key=lambda r: r["startDate"])][:ENTRIES_UPCOMING_PER_RUN],
            "just_run": [dict(brief(r), announced_not_finished=announced_not_finished(r["rid"]))
                         for r in recent if r["has_entries"]],
            # races already run whose announced field was never researched
            "backlog": backlog("has_field", only=researched),
            # upcoming races in tiers whose fields are not researched (entries_tiers): listed only
            "not_researched": [brief(r) for r in rows
                               if r["upcoming"] and r["startDate"] <= day(ENTRY_WINDOW_DAYS) and not researched(r)],
        },
        # requests for a person (national_watch): listed events to check by hand
        "checks_for_owner": checks_for_owner(),
        "team": {"new_profiles": no_team[:TEAM_NEW_PER_RUN], "to_verify": unverified[:TEAM_VERIFY_PER_RUN],
                 "to_research": to_research[:TEAM_VERIFY_PER_RUN],
                 "waiting": max(0, len(no_team) - TEAM_NEW_PER_RUN)},
        "calendar": calendar,
        "integrity": integrity_work(),
        "press": press_work(),
        "health": health(rows),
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
        if r["run"] and not r["has_prize"] and wa.prize_on():
            missing.append("prize money" + (" (not found %s)" % r["prize_searched"] if r["prize_searched"] else ""))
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
