"""Season calendars of priority races -> data/calendar/<season>.json

Two sources, chosen by 'calendar' in the discipline settings:

  label-road-races (road running, the default): every active season (see
    wa.active_seasons) is read from the calendar that the World Athletics label road races
    page uses (/en/api/odm-calendar/<circuit>), which serves any season on request and
    gives each race its label level. A season the site does not list yet keeps its
    stored calendar.
  calendar-search (race walking): the calendar search of the World Athletics calendar
    page (/en/api/competitions), which takes a date range and filters. Each active season
    is read with the queries listed in 'calendar_queries' (the Race Walking Tour, and
    championships by ranking category); the Tour's levels (Gold, Silver, Bronze) come from
    the Tour's own calendar (/en/api/odm-calendar/<tour group>).

A download that does not add up is refused (the run stops and the stored calendar
stays): the race count must match the totals the calendar itself gives, every race must
have a label level, and a season may not lose more than a fifth of its races.
"""
import collections
import datetime
import os
import re
import sys
import unicodedata

import wa

LABEL_PAGE = "/en/competitions/world-athletics-label-road-races"
CIRCUIT = 3775  # competition group "World Athletics Label Road Races"
SERIE = "world-athletics-label-road-races"
CALENDAR_API = "/en/api/odm-calendar/%d?season=%d&competitionSerieSlug=%s"
SEARCH_API = "/en/api/competitions?toggle=all&today=%s&top=%d&skip=%d&from=%d-01-01&to=%d-12-31&%s"
SEARCH_PAGE_SIZE = 100
SEARCH_MAX = 1000  # a query listing more than this is not what the settings meant
MAX_SHRINK = 0.8  # a season keeping less than this share of its stored races is refused
CHANGES_KEPT_DAYS = 90  # change records older than this are dropped from the calendar file


class BadCalendar(RuntimeError):
    """The calendar download does not add up: nothing is saved."""


def tier_of(item):
    """The label level ('Platinum', 'Gold', 'Elite', 'Label', ...) of a calendar item."""
    for group in item.get("competitionGroups") or []:
        if group.get("competitionGroupId") == CIRCUIT:
            for sub in group.get("competitionSubGroups") or []:
                if sub.get("label"):
                    return sub["label"]
    return None


def season_events(season):
    """The season's label road races, checked against the calendar's own totals."""
    data = wa.fetch_json(CALENDAR_API % (CIRCUIT, season, SERIE))
    served = str((data.get("requestParameters") or {}).get("season") or "")
    if served != str(season):
        raise BadCalendar("Asked the calendar for season %s, got %r" % (season, served))
    items = data.get("items")
    groups = data.get("competitionSubGroups")
    if not isinstance(items, list) or not isinstance(groups, list):
        raise BadCalendar("Season %s: the calendar has no items or level totals (layout changed?)" % season)
    events = []
    for it in items:
        venue = it.get("venue") or {}
        events.append({
            "id": it.get("id"),
            "name": it.get("name"),
            "venue": venue.get("displayName"),
            "country": venue.get("countryCode"),
            "startDate": it.get("ISOStartDate"),
            "endDate": it.get("ISOEndDate"),
            "tier": tier_of(it),
        })
    # the calendar gives its totals: all races (the entry without a label) and per level
    total = [g.get("count") for g in groups if not g.get("label")]
    per_level = dict((g["label"], g.get("count") or 0) for g in groups if g.get("label"))
    counted = collections.Counter(e["tier"] for e in events)
    if None in counted:
        raise BadCalendar("Season %s: %d race(s) without a label level (layout changed?)" % (season, counted[None]))
    if total and total[0] != len(events):
        raise BadCalendar("Season %s: the calendar says %s races but lists %d" % (season, total[0], len(events)))
    wrong = ["%s %d/%d" % (k, counted.get(k, 0), n) for k, n in per_level.items() if counted.get(k, 0) != n]
    if wrong:
        raise BadCalendar("Season %s: races per level do not match the calendar's totals (%s)" % (season, ", ".join(wrong)))
    return events


def is_major(cfg, name, tier, distance):
    if tier != "Platinum" or distance != "marathon":
        return False
    low = name.lower()
    return any(key.lower() in low for key in cfg["majors"])


def plain(text):
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()


def match_extra(cfg, event):
    """The extra_label_races entry this label race matches, if any. The entry's 'tier'
    (default 'Extra') replaces the label tier; the label is kept as 'label'."""
    name, venue = plain(event.get("name")), plain(event.get("venue"))
    for x in cfg.get("extra_label_races", []):
        if x["city"] in venue and all(k in name for k in x["include"]) and not any(k in name for k in x.get("exclude", [])):
            return x
    return None


def save_season(cfg, season, events, source=LABEL_PAGE):
    events = [e for e in events if str(e.get("startDate", "")).startswith(str(season))]
    overrides = cfg.get("distance_overrides", {})

    all_tiers = {}
    races = []
    for e in events:
        tier = e.get("tier")
        try:
            e["id"] = int(e["id"])  # the id becomes a file name and a link: numbers only
        except (KeyError, TypeError, ValueError):
            continue
        all_tiers[tier] = all_tiers.get(tier, 0) + 1
        extra = None
        if tier not in cfg["tiers"]:
            extra = match_extra(cfg, e)
            if not extra:
                continue
            tier = extra.get("tier", "Extra")
        distance = (extra or {}).get("distance") or overrides.get(str(e["id"])) or wa.distance_from_name(e["name"])
        races.append({
            "id": e["id"],
            "name": e["name"],
            "venue": e.get("venue"),
            "country": e.get("country"),
            "startDate": e["startDate"],
            "endDate": e.get("endDate") or e["startDate"],
            "tier": tier,
            "major": is_major(cfg, e["name"], tier, distance),
            "distance": distance,
        })
    for extra in cfg.get("extra_races", []):
        if str(extra.get("startDate", "")).startswith(str(season)):
            race = dict(extra)
            race.setdefault("major", False)
            races.append(race)

    stored = wa.load_json(wa.calendar_path(season)) or {}
    before, after = sum((stored.get("labelRaceCounts") or {}).values()), sum(all_tiers.values())
    if before and after < MAX_SHRINK * before:
        raise BadCalendar("Season %s: %d label races now, %d stored - refused, the stored calendar is kept"
                          % (season, after, before))
    # More races, and new levels, are expected during a season: they are saved. What
    # changed is recorded in the file ("changes") so the weekly run can report it.
    for level in unknown_levels(cfg, all_tiers):
        # a label level World Athletics did not use before (e.g. "Elite Platinum"): not
        # followed unless config "tiers" lists it; said on every run until it is settled
        print("  ! Season %s: new label level %r (%d races), not followed - add it to 'tiers' (to follow) "
              "or 'label_levels_known' (to ignore)" % (season, level, all_tiers[level]))
    changes = compare(season, stored.get("races") or [], races)
    for c in changes:
        print("  * %s %s: %s - %s" % (c["change"], c["id"], c["name"].encode("ascii", "replace").decode(), c["detail"]))
    for r in races:
        if r["distance"] == "other":
            print("  ! %s %s: distance not recognised from the name - add it to 'distance_overrides'"
                  % (r["id"], r["name"].encode("ascii", "replace").decode()))
    keep_since = (wa.today_date() - datetime.timedelta(days=CHANGES_KEPT_DAYS)).isoformat()
    history = [c for c in stored.get("changes") or [] if c.get("date", "") >= keep_since] + changes
    if len(races) < 20:
        # early in the publication cycle the list can be short; store it, but say so
        print("Season %s: only %d priority races listed so far" % (season, len(races)))
    races.sort(key=lambda r: (r["startDate"], r["name"]))
    wa.save_json(wa.calendar_path(season), {
        "season": season,
        "updated": wa.today(),
        "source": wa.BASE + source,
        "labelRaceCounts": all_tiers,
        "changes": history,
        "races": races,
    })

    summary = {}
    for r in races:
        key = (r["tier"], r["distance"])
        summary[key] = summary.get(key, 0) + 1
    print("Season %s: label races %s" % (season, all_tiers))
    for key in sorted(summary):
        print("  %-12s %-14s %d" % (key[0], key[1], summary[key]))
    print("  priority races saved: %d, Majors: %d" % (len(races), len([r for r in races if r["major"]])))
    return True


def unknown_levels(cfg, counts):
    """Label levels in the calendar that the settings neither follow nor know."""
    known = set(cfg["tiers"]) | set(cfg.get("label_levels_known", []))
    return sorted(level for level in counts if level not in known)


def referenced_races():
    """Race ids that researched files point at (entries, reports, prize money, integrity
    cases, news). A race that leaves the calendar keeps its line while any of these refer
    to it; otherwise every file that names it would fail the project's link checks."""
    ids = set()
    for folder in ("entries", "reports"):
        for name in os.listdir(os.path.join(wa.DATA, folder)) if os.path.isdir(os.path.join(wa.DATA, folder)) else []:
            if name.endswith(".json"):
                ids.add(name[:-5])
    prize = wa.load_json(os.path.join(wa.DCONFIG, "prize_money.json")) or {}
    for section in ("races", "searched"):
        ids |= set(str(k) for k in prize.get(section) or {})
    ids |= set(str(k) for k in (wa.load_json(os.path.join(wa.DATA, "reports_searched.json")) or {}).get("races") or {})
    for case in (wa.load_json(os.path.join(wa.DATA, "integrity", "cases.json")) or {}).get("cases") or []:
        ids |= set(str(r.get("raceId")) for r in case.get("restored") or [])
    news = os.path.join(wa.DATA, "news")
    for name in os.listdir(news) if os.path.isdir(news) else []:
        for it in (wa.load_json(os.path.join(news, name)) or {}).get("items") or []:
            ids |= set(str(x) for x in it.get("races") or [])
    return ids


def compare(season, old_races, races):
    """What changed since the stored calendar, as change records. Changes `races` in one
    case: a race that left the calendar but already has stored results, or that researched
    files refer to, is kept (marked notInCalendar), so a re-labelled or withdrawn race does
    not take its results, entries or reports with it."""
    today = wa.today()
    if not old_races:
        return []  # a first download: nothing to compare with
    old = dict((r["id"], r) for r in old_races)
    new_ids = set(r["id"] for r in races)
    out = []

    def note(change, r, detail):
        out.append({"date": today, "season": season, "change": change, "id": r["id"],
                    "name": r["name"], "tier": r.get("tier"), "startDate": r.get("startDate"), "detail": detail})

    for r in races:
        o = old.get(r["id"])
        if not o:
            note("added", r, "%s %s on %s" % (r["tier"], r["distance"], r["startDate"]))
            continue
        diffs = ["%s %s -> %s" % (k, o.get(k), r.get(k)) for k in ("tier", "startDate", "endDate", "distance", "name")
                 if o.get(k) != r.get(k)]
        if diffs:
            note("changed", r, "; ".join(diffs))
    referenced = None
    for rid, o in old.items():
        if rid in new_ids:
            continue
        if referenced is None:
            referenced = referenced_races()
        has_results = os.path.exists(os.path.join(wa.DATA, "results", "%s.json" % rid))
        if has_results or str(rid) in referenced:
            races.append(dict(o, notInCalendar=o.get("notInCalendar") or today))
            if not o.get("notInCalendar"):
                note("kept", o, "no longer among the followed races in the WA calendar; kept because %s"
                     % ("its results are stored" if has_results else "researched files refer to it"))
        else:
            note("removed", o, "no longer among the followed races in the WA calendar (cancelled, or label changed)")
    return out


def add_extras(cfg, season):
    """Put hand-listed races (extra_races) into a season the site is not serving."""
    extras = [dict(e) for e in cfg.get("extra_races", []) if str(e.get("startDate", "")).startswith(str(season))]
    if not extras:
        return
    cal = wa.load_json(wa.calendar_path(season)) or {"season": season, "source": "config/disciplines/%s.json" % wa.DISCIPLINE, "labelRaceCounts": {}, "races": []}
    have = set(r["id"] for r in cal["races"])
    added = [e for e in extras if e["id"] not in have]
    if not added:
        return
    for e in added:
        e.setdefault("major", False)
        cal["races"].append(e)
    cal["races"].sort(key=lambda r: (r["startDate"], r["name"]))
    cal["updated"] = wa.today()
    wa.save_json(wa.calendar_path(season), cal)
    print("Season %s: added %d hand-listed race(s)." % (season, len(added)))


# --- calendar-search (race walking) ------------------------------------------------

def search(season, query):
    """Every competition the calendar search lists for one season and one query string,
    in the shape the rest of this file uses. Refused when the pages do not add up to the
    total the search itself gives."""
    if not re.match(r"^[A-Za-z0-9=&_-]{1,200}$", query):
        raise RuntimeError("Bad calendar query in the settings: %r" % query)
    docs, skip, count = [], 0, None
    while True:
        data = wa.fetch_json(SEARCH_API % (wa.today(), SEARCH_PAGE_SIZE, skip, season, season, query))
        page = data.get("documents")
        if not isinstance(page, list) or not isinstance(data.get("count"), int):
            raise BadCalendar("Season %s, %s: the calendar search has no documents or count (layout changed?)" % (season, query))
        count = data["count"]
        docs += page
        skip += SEARCH_PAGE_SIZE
        if skip >= count or not page or skip >= SEARCH_MAX:
            break
    if len(docs) != min(count, SEARCH_MAX):
        raise BadCalendar("Season %s, %s: the calendar search says %d competitions but lists %d" % (season, query, count, len(docs)))
    events = []
    for d in docs:
        venue = d.get("Venue") or {}
        events.append({
            "id": d.get("Id"),
            "name": d.get("Name"),
            "venue": venue.get("DisplayName"),
            "countryCode": venue.get("CountryCode"),
            "startDate": d.get("ISOStartDate"),
            "endDate": d.get("ISOEndDate"),
            "rankingCategory": (d.get("RankingCategory") or {}).get("Label"),
            "competitionGroup": "; ".join(g.get("Name") or "" for g in d.get("CompetitionGroups") or []),
            "groupIds": [g.get("Id") for g in d.get("CompetitionGroups") or []],
            "disciplines": ", ".join(c.get("Label") or "" for c in d.get("CompetitionDisciplineCategories") or []),
        })
    return events


def tour_levels(cfg, season):
    """Race id -> Tour level ('Gold', 'Silver', 'Bronze') from the Tour's own calendar,
    checked against the level totals it gives."""
    group = cfg.get("tour_group")
    if not group:
        return {}
    data = wa.fetch_json("/en/api/odm-calendar/%d?season=%d" % (group, season))
    items, groups = data.get("items"), data.get("competitionSubGroups")
    if str((data.get("requestParameters") or {}).get("season") or "") != str(season):
        return {}  # the Tour has not published this season yet
    if not isinstance(items, list) or not isinstance(groups, list):
        raise BadCalendar("Season %s: the Tour calendar has no items or level totals (layout changed?)" % season)
    levels = {}
    for it in items:
        for g in it.get("competitionGroups") or []:
            if g.get("competitionGroupId") == group:
                for sub in g.get("competitionSubGroups") or []:
                    if sub.get("label"):
                        levels[int(it["id"])] = sub["label"]
    counted = collections.Counter(levels.values())
    wrong = ["%s %d/%d" % (g["label"], counted.get(g["label"], 0), g.get("count") or 0)
             for g in groups if g.get("label") and counted.get(g["label"], 0) != (g.get("count") or 0)]
    if wrong:
        raise BadCalendar("Season %s: Tour meetings per level do not match the Tour calendar's totals (%s)" % (season, ", ".join(wrong)))
    return levels


def championship_class(cfg, event):
    """'global' or 'area' for a championship (by World Athletics ranking category)."""
    return "global" if event.get("rankingCategory") in cfg.get("global_categories", ["OW", "GW"]) else "area"


def int_id(e):
    try:
        e["id"] = int(e["id"])  # the id becomes a file name and a link: numbers only
        return True
    except (KeyError, TypeError, ValueError):
        return False


def save_search_season(cfg, season):
    """calendar-search: tour races by their level (Gold/Silver/Bronze), championships by
    ranking category; a race in both is a championship unless it is a tour race only."""
    levels = tour_levels(cfg, season)
    found = {}
    for q in cfg["calendar_queries"]:
        for e in search(season, q["query"]):
            if not int_id(e) or not str(e.get("startDate") or "").startswith(str(season)):
                continue
            if "Race Walking" not in (e.get("disciplines") or "") and q.get("needs_discipline", True):
                continue
            found.setdefault(e["id"], {"event": e, "kinds": set()})["kinds"].add(q["kind"])
    tour_counts, not_followed, no_level = {}, {}, 0
    races = []
    for rid, item in found.items():
        e, kinds = item["event"], item["kinds"]
        group = e.get("competitionGroup") or ""
        sub = levels.get(rid)
        if "tour" in kinds and sub:
            tour_counts[sub] = tour_counts.get(sub, 0) + 1
            if sub not in cfg["tiers"]:
                not_followed[sub] = not_followed.get(sub, 0) + 1
        elif "tour" in kinds:
            no_level += 1
        area_champ = any(k in group for k in cfg.get("championship_groups", []))
        # an area championship held as a tour meeting (e.g. the Asian Race Walking Championships)
        named = bool(cfg.get("championship_name") and re.search(cfg["championship_name"], e.get("name") or "", re.I))
        if named or ("championship" in kinds and ("tour" not in kinds or area_champ or championship_class(cfg, e) == "global")):
            tier, champ = "Championship", championship_class(cfg, e)
        elif "tour" in kinds and sub in cfg["tiers"]:
            tier, champ = sub, None
        else:
            continue
        extra = match_extra(cfg, e) if tier not in ("Championship", "Gold") else None
        if extra:
            tier = extra.get("tier", "Extra")
        race = {
            "id": e["id"],
            "name": e["name"],
            "venue": e.get("venue"),
            "country": e.get("countryCode"),
            "startDate": e["startDate"],
            "endDate": e.get("endDate") or e["startDate"],
            "tier": tier,
            "major": False,
            "distance": (extra or {}).get("distance") or "multi",
        }
        if champ:
            race["championship"] = champ
        if extra and sub:
            race["label"] = sub
        races.append(race)
    # national championships, found by calendar group and country (national_championships)
    have = set(r["id"] for r in races)
    for rule in cfg.get("national_championships", []):
        for e in search(season, "competitionGroupId=%d" % rule["group"]):
            if not int_id(e) or e["id"] in have or not str(e.get("startDate") or "").startswith(str(season)):
                continue
            if "Race Walking" not in (e.get("disciplines") or "") or not (e.get("venue") or "").rstrip().endswith("(%s)" % rule["country"]):
                continue
            have.add(e["id"])
            races.append({
                "id": e["id"],
                "name": e["name"],
                "venue": e.get("venue"),
                "country": e.get("countryCode") or rule["country"],
                "startDate": e["startDate"],
                "endDate": e.get("endDate") or e["startDate"],
                "tier": rule.get("tier", "National"),
                "major": False,
                "distance": "multi",
            })
    # national championships not followed yet but to be checked by a person (national_watch)
    watch = []
    for rule in cfg.get("national_watch", []):
        if season < rule.get("from_season", 0):
            continue
        for e in search(season, "competitionGroupId=%d" % rule["group"]):
            if not int_id(e) or e["id"] in have or not str(e.get("startDate") or "").startswith(str(season)):
                continue
            if not (e.get("venue") or "").rstrip().endswith("(%s)" % rule["country"]):
                continue
            if rule.get("match") and not re.search(rule["match"], e.get("name") or "", re.I):
                continue
            watch.append({"id": e["id"], "name": e["name"], "venue": e.get("venue"),
                          "startDate": e["startDate"], "check": rule["check"]})
            print("CHECK for the owner: %s %s (%s): %s" % (e["startDate"], e["name"], e["id"], rule["check"]))
    for extra in cfg.get("extra_races", []):
        if str(extra.get("startDate", "")).startswith(str(season)) and extra["id"] not in have:
            race = dict(extra)
            race.setdefault("major", False)
            races.append(race)

    stored = wa.load_json(wa.calendar_path(season)) or {}
    before = len([r for r in stored.get("races") or [] if not r.get("notInCalendar")])
    if before and len(races) < MAX_SHRINK * before:
        raise BadCalendar("Season %s: %d races now, %d stored - refused, the stored calendar is kept"
                          % (season, len(races), before))
    changes = compare(season, stored.get("races") or [], races)
    for c in changes:
        print("  * %s %s: %s - %s" % (c["change"], c["id"], c["name"].encode("ascii", "replace").decode(), c["detail"]))
    keep_since = (wa.today_date() - datetime.timedelta(days=CHANGES_KEPT_DAYS)).isoformat()
    history = [c for c in stored.get("changes") or [] if c.get("date", "") >= keep_since] + changes
    races.sort(key=lambda r: (r["startDate"], r["name"]))
    wa.save_json(wa.calendar_path(season), {
        "season": season,
        "updated": wa.today(),
        "source": wa.BASE + "/en/competitions/calendar-results",
        "labelRaceCounts": tour_counts,
        "changes": history,
        "races": races,
        "watch": watch,
    })
    summary = {}
    for r in races:
        summary[r["tier"]] = summary.get(r["tier"], 0) + 1
    print("Season %s: %d races saved %s; series meetings %s" % (season, len(races), summary, tour_counts))
    for level, n in sorted(not_followed.items()):
        # followed only when config "tiers" lists the level; said on every run until settled
        print("  ! Season %s: Tour level %r (%d meetings) is not followed - add it to 'tiers' to follow it"
              % (season, level, n))
    if no_level:
        print("WARNING: Season %s: %d Tour meeting(s) found by the search have no level in the Tour's own "
              "calendar%s; they are not in the calendar" % (
                  season, no_level, " (the Tour has not published this season)" if not levels else ""))


def main():
    cfg = wa.config()
    seasons = wa.active_seasons(cfg)
    if not seasons:
        print("No active season in config/disciplines/%s.json ('seasons'). Add the new season there." % wa.DISCIPLINE)
        return
    if cfg.get("calendar") == "calendar-search":
        for season in seasons:
            save_search_season(cfg, season)
        return
    for season in seasons:
        events = season_events(season)
        if events:
            save_season(cfg, season, events)
        else:
            add_extras(cfg, season)
            print("Season %s: no label races in the World Athletics calendar yet; keeping the stored calendar." % season)


if __name__ == "__main__":
    try:
        main()
    except wa.NeedBrowser as e:  # browser mode: the calendar has not been collected yet
        sys.exit("Calendar: %s" % e)
