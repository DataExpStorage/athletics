"""Merge a discipline's data/ and newsletters/ into the files the site loads.

Output: site/data/<discipline>/site.json, site/data/<discipline>/athletes/{id}.json,
and site/data/disciplines.json (the disciplines built so far, for the site's switch).
Add --discipline race-walking to build another discipline (default road running).
"""
import datetime
import glob
import os
import re
import shutil
import sys
import unicodedata

import prize_rules
import update_focus
import validate
import wa

SITE_DATA = wa.SITE_DATA


def add_prize_money(race, entry, rates):
    """Attach place prizes and reported bonuses (in US dollars too) to a race's result rows.
    Other currencies are converted at the rate of the race date (data/exchange_rates.json,
    filled by fetch_rates.py); without one, amounts are shown in their own currency only."""
    rate = 1.0 if entry["currency"] == "USD" else (rates.get(race["startDate"]) or {}).get(entry["currency"])
    race["prize"] = {
        "currency": entry["currency"],
        "usdRate": rate,
        "rateDate": race["startDate"] if rate and entry["currency"] != "USD" else None,
        "placesNote": entry.get("places_note"),
        "bonusRules": entry.get("bonus_rules"),
        "confidence": entry.get("confidence"),
        "checked": entry.get("checked"),
        "sources": entry.get("sources", []),
        "first": None,
        "winners": [],  # per event (a championship has several): {"event", "W", "M"}
    }
    by_event = entry.get("places_by_event")

    def table(distance, gender):
        places = by_event.get(distance, []) if by_event else entry["places"]
        return places.get(gender, []) if isinstance(places, dict) else places

    for key in (sorted(by_event) if by_event else [None]):
        w, m = table(key, "W"), table(key, "M")
        race["prize"]["winners"].append({"event": key, "W": w[0] if w else None, "M": m[0] if m else None})
    race["prize"]["first"] = max([x for p in race["prize"]["winners"] for x in (p["W"], p["M"]) if x] or [None]) \
        if any(p["W"] or p["M"] for p in race["prize"]["winners"]) else None
    for ev in race.get("events", []):
        places = table(ev.get("distance"), ev["gender"])
        for r in ev["results"]:
            if not r["place"].isdigit():
                continue
            # places count after disqualifications; bonuses were recorded against the
            # place the athlete crossed the line in
            n = int(r["place"])
            line = int(r.get("origPlace", r["place"]))
            amount = places[n - 1] if n <= len(places) else 0
            bonus, notes = 0, []
            for b in entry.get("awarded_bonuses", []):
                if b["gender"] == ev["gender"] and b["place"] == line and b.get("event", ev.get("distance")) == ev.get("distance"):
                    bonus += b["amount"]
                    notes.append(b.get("note", "Bonus"))
            if "dq" in r:  # annulled: the prize goes to the athletes moved up, shown here as forfeited
                race["prize"]["reallocated"] = True
                if amount or bonus:
                    r["forfeited"] = amount + bonus
                    if rate:
                        r["forfeitedUsd"] = int(round((amount + bonus) * rate))
                continue
            if amount or bonus:
                r["prize"] = amount
                if bonus:
                    r["bonus"] = bonus
                    r["bonusNote"] = "; ".join(notes)
                if rate:
                    r["usd"] = int(round((amount + bonus) * rate))


def add_projected_to_results(race):
    """Each finisher's projected prize in US dollars (projUsd, with its basis): the projected
    place prize plus any recorded bonus. The dashboard's "projected" switch adds these up
    instead of the recorded amounts. Rows beyond the projection keep their recorded amount."""
    proj = race.get("prizeProjected") or {}
    rate = (race.get("prize") or {}).get("usdRate")
    for ev in race.get("events") or []:
        table = proj.get(ev["gender"]) or []
        for r in ev["results"]:
            if "dq" in r or not r["place"].isdigit():
                continue
            n = int(r["place"])
            if n <= len(table):
                usd = table[n - 1]["usd"] + (int(round(r.get("bonus", 0) * rate)) if rate else 0)
                if usd:
                    r["projUsd"], r["projBasis"] = usd, table[n - 1]["basis"]


def load_cases():
    """Doping and integrity decisions (data/integrity/cases.json, checked by validate.py)."""
    return (wa.load_json(os.path.join(wa.DATA, "integrity", "cases.json")) or {}).get("cases") or []


def ban_end(case):
    """Last day of the ban, or None for a life ban or one without an end."""
    ban = case.get("ban") or {}
    if ban.get("until"):
        return ban["until"]
    years = ban.get("years")
    if not ban.get("from") or years is None or years >= 99:
        return None
    y, m, d = (int(x) for x in ban["from"].split("-"))
    months = m - 1 + int(round((years - int(years)) * 12))
    y, m = y + int(years) + months // 12, months % 12 + 1
    end = datetime.date(y, m, min(d, 28 if m == 2 else 30 if m in (4, 6, 9, 11) else 31))
    return (end - datetime.timedelta(days=1)).isoformat()


def dq_end(case):
    """Last day of the annulment. A decision that disqualifies results "on and since" a date
    gives no end; results while banned are void too, so it runs to the end of the ban
    (none for a life ban), and races after the ban stand."""
    dq, ban = case.get("dq") or {}, case.get("ban") or {}
    return dq.get("until") or ban_end(case)


def in_dq(case, date):
    dq = case.get("dq") or {}
    end = case.get("dqEnd")
    return not case.get("lifted") and bool(dq.get("from") and date) and date >= dq["from"] and (not end or date <= end)


def apply_integrity(race, cases):
    """Annulled results stay on their line, marked "dq" (the index of their case). A line
    World Athletics has already removed is put back from the case's "restored" list; where
    World Athletics still lists the athlete, the athletes behind move up one place and keep
    their place on the day as "origPlace"."""
    for i, case in enumerate(cases):
        if not in_dq(case, race["startDate"]):
            continue
        aid = str(case["athleteId"])
        for ev in race["events"]:
            rows = ev["results"]
            hit = [r for r in rows if str(r["id"]) == aid]
            for r in hit:
                r["dq"] = i
            for line in case.get("restored") or []:
                if str(line["raceId"]) != str(race["id"]) or line["event"] != ev["event"] or hit:
                    continue
                place = int(line["place"])
                pos = next((k for k, r in enumerate(rows) if r["place"].isdigit() and int(r["place"]) >= place), len(rows))
                rows.insert(pos, {"place": str(place), "mark": line["mark"], "name": case["name"], "nat": case["nat"],
                                  "id": aid, "born": (line.get("birthDate") or "")[-4:], "records": "", "dq": i,
                                  "restored": line["source"]})
    for ev in race["events"]:
        gone = 0
        for r in ev["results"]:
            if "dq" in r:
                gone += "restored" not in r and r["place"].isdigit()
            elif gone and r["place"].isdigit():
                r["origPlace"] = r["place"]
                r["place"] = str(int(r["place"]) - gone)


RELIABILITY_ORDER = {"official": 0, "reported": 1, "unconfirmed": 2}


def name_tokens(name):
    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    return frozenset(re.findall(r"[a-z]+", text))


def build_name_index():
    """(gender, name tokens) -> athlete id, for every athlete seen in results and top lists."""
    index = {}

    def add(gender, name, aid):
        if aid and name:
            index.setdefault(gender, {})[name_tokens(name)] = aid

    for f in glob.glob(os.path.join(wa.DATA, "results", "*.json")):
        for ev in wa.load_json(f)["events"]:
            for r in ev["results"]:
                add(ev["gender"], r["name"], r["athleteId"])
    for f in glob.glob(os.path.join(wa.DATA, "toplists", "*", "*.json")):
        t = wa.load_json(f)
        for r in t["rows"]:
            add("W" if t["gender"] == "women" else "M", r["name"], r["athleteId"])
    return index


def find_athlete(index, gender, name):
    """Exact name match, else a unique athlete whose name contains all the given words."""
    people = index.get(gender, {})
    tokens = name_tokens(name)
    if tokens in people:
        return people[tokens]
    hits = set(aid for t, aid in people.items() if len(tokens) >= 2 and tokens <= t)
    return hits.pop() if len(hits) == 1 else None


def build_entries(index):
    """data/entries/*.json -> per race: current status of every announced athlete, with history."""
    out = {}
    for f in sorted(glob.glob(os.path.join(wa.DATA, "entries", "*.json"))):
        d = wa.load_json(f)
        entries = []
        for e in d.get("entries", []):
            history = sorted(e.get("history", []), key=lambda h: h.get("date", ""))
            if not history:
                continue
            last = history[-1]
            withdrawn = last["type"] == "withdrawn"
            # evidence for the current status: for a starter, every event since the last withdrawal
            start = max([i for i, h in enumerate(history) if h["type"] == "withdrawn"] or [-1])
            evidence = [last] if withdrawn else history[start + 1:]
            reliability = min((h.get("reliability", "unconfirmed") for h in evidence),
                              key=lambda r: RELIABILITY_ORDER.get(r, 9))
            entries.append({
                "name": e["name"], "nat": e.get("nat"), "gender": e.get("gender"), "pb": e.get("pb"),
                "id": e.get("athleteId") or find_athlete(index, e.get("gender"), e["name"]),
                "status": "withdrawn" if withdrawn else "announced",
                "reliability": reliability,
                "firstDate": history[0].get("date"),
                "lastDate": last.get("date"),
                "reason": last.get("reason") if withdrawn else None,
                "history": history,
            })
        out[str(d["raceId"])] = {"checked": d.get("checked"), "note": d.get("note"), "entries": entries}
    return out


def build_reports(index):
    """data/reports/*.json -> per race: summary of the race report, athletes matched to ids."""
    out = {}
    for f in sorted(glob.glob(os.path.join(wa.DATA, "reports", "*.json"))):
        d = wa.load_json(f)
        # reports written before 22 Dec 2026 all summarise World Athletics' own
        d.setdefault("publisher", "World Athletics")
        d.setdefault("reliability", "official")
        for key in ("performances", "dnf"):
            for p in d.get(key, []):
                p["id"] = p.get("athleteId") or find_athlete(index, p.get("gender"), p["name"])
        out[str(d["raceId"])] = d
    return out


def website_domain(url):
    text = (url or "").lower().strip()
    text = re.sub(r"^https?://", "", text)
    text = re.sub(r"^www\.", "", text)
    return text.split("/")[0]


OLD_SITE = "https://worldathletics.org/"  # addresses stored before the redesign of 2026-12-14


def profile_link(aid, source):
    """A World Athletics profile address that still opens (old ones are refused)."""
    return source if source and not source.startswith(OLD_SITE) else wa.BASE + "/en/athletes/%s" % aid


def human_date(iso):
    try:
        return datetime.datetime.strptime(iso, "%Y-%m-%d").strftime("%d %b %Y").lstrip("0")
    except (TypeError, ValueError):
        return None


def build_team():
    """Per athlete with a profile: coach, manager, agency and shoe sponsor.

    The manager is the representative World Athletics listed on the profile. Since the
    redesign of 2026-12-14 WA no longer shows it, so the last one read is shown as
    reported, with its date. The agency comes from the representative's website or from
    config/agencies.json. Coach and shoe sponsor are researched
    (data/team/<athleteId>.json), which can also override the other two.
    """
    agencies = wa.load_json(os.path.join(wa.DCONFIG, "agencies.json"), {})
    by_site = agencies.get("by_website", {})
    by_rep = dict((k.lower(), v) for k, v in agencies.get("by_representative", {}).items())
    out = {}
    for f in glob.glob(os.path.join(wa.DATA, "athletes", "*.json")):
        prof = wa.load_json(f)
        aid = os.path.splitext(os.path.basename(f))[0]
        team = wa.load_json(os.path.join(wa.DATA, "team", aid + ".json")) or {}
        entry = {"checked": team.get("checked")}
        rep = prof.get("representative")
        if rep:
            source = prof.get("source") or ""
            # profiles read before the redesign carry the old address and their date is the
            # date the representative was read
            as_of = prof.get("representativeAsOf") or (prof.get("fetched") if source.startswith(OLD_SITE) else None)
            when = "on %s" % human_date(as_of) if human_date(as_of) else "before 14 Dec 2026"
            link = profile_link(aid, source)
            entry["manager"] = {"value": rep["name"], "reliability": "reported", "verified": False,
                                "source": link, "note": "Representative last listed by World Athletics %s%s; "
                                "World Athletics no longer shows representatives." % (
                                    when, " (%s)" % rep["country"] if rep.get("country") else "")}
            domain = website_domain(rep.get("website"))
            if domain and domain in by_site:
                entry["agency"] = {"value": by_site[domain], "reliability": "reported", "verified": False,
                                   "source": link,
                                   "note": "From the website World Athletics listed for the representative %s (%s)." % (when, domain)}
            elif rep["name"].lower() in by_rep:
                m = by_rep[rep["name"].lower()]
                entry["agency"] = {"value": m["agency"], "reliability": m.get("reliability", "unconfirmed"),
                                   "verified": False, "source": m.get("source"), "note": m.get("note")}
        for key in ("coach", "shoe", "manager", "agency"):
            if team.get(key):
                entry[key] = team[key]
        if team.get("manager_note"):
            entry["managerNote"] = team["manager_note"]
        out[aid] = entry
    return out


def build_focus():
    """Per athlete, the seasons they are in focus for: [{season, final, reasons}]."""
    out = {}
    for f in sorted(glob.glob(os.path.join(wa.DATA, "focus", "*.json"))):
        doc = wa.load_json(f)
        for aid, e in doc["athletes"].items():
            out.setdefault(aid, []).append({
                "season": doc["season"],
                "final": e.get("final") if doc.get("closed") else None,
                "reasons": e.get("finalReasons") if doc.get("closed") and e.get("final") else e["reasons"],
            })
    return out


def build_press(races):
    """site/data/<discipline>/press/<week>.json from each weekly press review
    (data/press/<week>.json), with the English titles of data/press_translations.json and
    the register's details of each source. Returns the weeks, newest first."""
    out_dir = os.path.join(SITE_DATA, "press")
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    reg = wa.load_json(os.path.join(wa.DCONFIG, "press_sources.json")) or {}
    snapshots = sorted(glob.glob(os.path.join(wa.DATA, "press", "*.json")), reverse=True)
    if not reg or not snapshots:
        return []
    os.makedirs(out_dir)
    titles = (wa.load_json(os.path.join(wa.DATA, "press_translations.json")) or {}).get("titles") or {}
    race_by_id = dict((str(r["id"]), r) for r in races)
    weeks = []
    for path in snapshots:
        snap = wa.load_json(path) or {}
        week = os.path.splitext(os.path.basename(path))[0]
        status = snap.get("sources") or {}
        sources = []
        for src in reg.get("sources") or []:
            row = dict((k, src.get(k)) for k in ("id", "name", "country", "language", "access", "match", "url"))
            row.update(dict((k, (status.get(src["id"]) or {}).get(k)) for k in ("status", "listed", "new", "newest")))
            sources.append(row)
        items, tagged_races = [], {}
        for it in snap.get("items") or []:
            item = dict((k, it.get(k)) for k in ("source", "language", "title", "url", "date", "athletes", "races"))
            en = (titles.get(it.get("url")) or {}).get("en")
            if en:
                item["titleEn"] = en
            items.append(item)
            for rid in it.get("races") or []:
                r = race_by_id.get(str(rid))
                if r:
                    tagged_races[str(rid)] = {"name": r["name"], "date": r["startDate"]}
        wa.save_json(os.path.join(out_dir, week + ".json"), {
            "week": week, "updated": snap.get("updated"), "keep_from": snap.get("keep_from"),
            "sources": sources, "races": tagged_races, "items": items,
        })
        weeks.append(week)
    return weeks


def write_discipline_list():
    """site/data/disciplines.json: every discipline whose site data has been built."""
    base = os.path.dirname(SITE_DATA)
    # site data from before the disciplines had their own folders
    if os.path.exists(os.path.join(base, "site.json")):
        os.remove(os.path.join(base, "site.json"))
    if os.path.isdir(os.path.join(base, "athletes")):
        shutil.rmtree(os.path.join(base, "athletes"))
    out = []
    for name in wa.discipline_names():
        if os.path.exists(os.path.join(base, name, "site.json")):
            display = wa.settings_of(name).get("display") or {}
            out.append({"id": name, "title": display.get("title") or name})
    wa.save_json(os.path.join(base, "disciplines.json"), out)


def main():
    # researched files are untrusted input: nothing is built from them unless they pass
    errors = validate.check()
    if errors:
        sys.stdout.buffer.write(("Not building: researched files failed validation (%d):\n  " % len(errors)
                                 + "\n  ".join(errors) + "\n").encode("utf-8", "replace"))
        sys.exit(1)
    cfg = wa.config()
    prize_cfg = wa.load_json(os.path.join(wa.DCONFIG, "prize_money.json"), {"races": {}})
    rates = wa.load_json(os.path.join(wa.DATA, "exchange_rates.json"), {}).get("rates") or {}
    cases = load_cases()
    for case in cases:
        case["dqEnd"] = dq_end(case)
        case["banEnd"] = ban_end(case)
    races = []
    for race in wa.all_races():
        race = dict(race)
        res = wa.load_json(os.path.join(wa.DATA, "results", "%s.json" % race["id"]))
        if res:
            race["source"] = res["source"] if not res["source"].startswith(OLD_SITE) else \
                wa.BASE + "/en/competitions/calendar-results/results/%s" % race["id"]
            if res.get("notFollowed"):
                race["notFollowed"] = res["notFollowed"]
            race["events"] = [{
                "event": ev["event"],
                "gender": ev["gender"],
                "distance": ev["distance"],
                "finishers": ev["finishers"],
                "results": [{
                    "place": r["place"], "mark": r["mark"], "name": r["name"], "nat": r["nat"],
                    "id": r["athleteId"], "born": (r.get("birthDate") or "")[-4:], "records": r["records"],
                } for r in ev["results"]],
            } for ev in res["events"]]
            apply_integrity(race, cases)
        entry = prize_cfg["races"].get(str(race["id"]))
        searched = (prize_cfg.get("searched") or {}).get(str(race["id"]))
        if entry:
            add_prize_money(race, entry, rates)
        elif searched:  # researched without a usable table: say so instead of "not researched"
            race["prizeSearched"] = {"checked": searched.get("checked"), "outcome": searched.get("outcome"),
                                     "note": searched.get("note"), "sources": searched.get("sources_tried", [])}
        races.append(race)
    # projected prize money of label races: recorded places, the previous edition, or the
    # label rules' minimums for the gaps (scripts/prize_rules.py)
    mins = prize_rules.minimums()
    if mins:
        for race in races:
            if race.get("tier") not in prize_rules.LABEL_TIERS:
                continue
            entry = prize_cfg["races"].get(str(race["id"]))
            if entry and "places" not in entry:
                continue  # a championship's per-event tables are not projected
            prev = prize_rules.previous_edition(race, races)
            prev_entry = prize_cfg["races"].get(str(prev["id"])) if prev else None
            if prev_entry and "places" not in prev_entry:
                prev_entry = None
            race["prizeProjected"] = prize_rules.project(race, entry, prev, prev_entry, mins, rates)
            add_projected_to_results(race)

    toplists = {}
    shown = set(season for season, _ in wa.calendars())
    for f in sorted(glob.glob(os.path.join(wa.DATA, "toplists", "*", "*.json"))):
        t = wa.load_json(f)
        if t["season"] not in shown:
            continue  # e.g. last season's lists, kept only for the focus thresholds
        toplists.setdefault(str(t["season"]), {})["%s-%s" % (t["distance"], t["gender"])] = {
            # the old filtered top list addresses now open the site's default list
            "source": t["source"] if not t["source"].startswith(OLD_SITE) else wa.BASE + "/en/stats/top-lists",
            "rows": [{
                "rank": r["rank"], "mark": r["mark"], "name": r["name"], "nat": r["nat"], "id": r["athleteId"],
                "born": r["birthDate"][-4:], "pos": r["pos"], "venue": r["venue"], "date": r["date"],
            } for r in t["rows"]],
        }
        for r in toplists[str(t["season"])]["%s-%s" % (t["distance"], t["gender"])]["rows"]:
            for i, case in enumerate(cases):
                if str(r["id"]) == str(case["athleteId"]) and in_dq(case, r["date"]):
                    r["dq"] = i

    out_athletes = os.path.join(SITE_DATA, "athletes")
    if os.path.isdir(out_athletes):
        shutil.rmtree(out_athletes)
    os.makedirs(out_athletes)
    athlete_ids = []
    for f in glob.glob(os.path.join(wa.DATA, "athletes", "*.json")):
        aid = os.path.splitext(os.path.basename(f))[0]
        prof = wa.load_json(f)
        prof["source"] = profile_link(aid, prof.get("source"))
        wa.save_json(os.path.join(out_athletes, os.path.basename(f)), prof)
        athlete_ids.append(aid)

    newsletters = []
    for f in sorted(glob.glob(os.path.join(wa.NEWSLETTERS, "*.md")), reverse=True):
        with open(f, encoding="utf-8") as fh:
            text = fh.read()
        m = re.search(r"^#\s+(.+)$", text, re.M)
        newsletters.append({
            "id": os.path.splitext(os.path.basename(f))[0],
            "title": m.group(1).strip() if m else os.path.basename(f),
            "text": text,
        })

    wa.save_json(os.path.join(SITE_DATA, "site.json"), {
        "discipline": wa.DISCIPLINE,
        "display": cfg.get("display") or {},
        "prizeMoney": wa.prize_on(),
        # tiers whose announced fields are researched (null: every tier)
        "entriesTiers": cfg.get("entries_tiers"),
        "seasons": [season for season, _ in wa.calendars()],
        "updated": wa.today(),
        "labelRaceCounts": dict((str(season), cal.get("labelRaceCounts")) for season, cal in wa.calendars()),
        "races": races,
        "toplists": toplists,
        "entries": build_entries(build_name_index()),
        "reports": build_reports(build_name_index()),
        "team": build_team(),
        "athleteIds": sorted(athlete_ids),
        # profiles of athletes outside the current rule: kept, but no longer refreshed
        "frozenProfiles": sorted(set(athlete_ids) - set(update_focus.kept_up_to_date())),
        "focus": build_focus(),
        "newsletters": newsletters,
        # weekly press reviews (site/data/<discipline>/press/<week>.json), newest first
        "pressWeeks": build_press(races),
        # result rows and top-list rows marked "dq" point into this list
        "integrity": cases,
    })
    write_discipline_list()
    print("Site data (%s): %d races (%d with results), %d top lists, %d athletes, %d newsletters" % (
        wa.DISCIPLINE, len(races), len([r for r in races if r.get("events")]), sum(len(v) for v in toplists.values()), len(athlete_ids), len(newsletters)))


if __name__ == "__main__":
    main()
