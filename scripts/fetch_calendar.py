"""Season calendars of priority races -> data/calendar/<season>.json

Two sources, chosen by 'calendar' in the discipline settings:

  label-road-races (road running): the World Athletics label road races page. It serves a
    single season (its latest). Each run stores that season if it is active (see
    wa.active_seasons); calendars already stored for other seasons are kept as they are.
  calendar-search (race walking): the World Athletics calendar search, which takes any
    date range and filter. Each active season is read with the queries listed in
    'calendar_queries' (a series such as the Race Walking Tour, and championships by
    ranking category), so every active season is refreshed on every run.
"""
import os
import re
import unicodedata

import wa

LABEL_PAGE = "/competitions/world-athletics-label-road-races"
SEARCH_PAGE = "/competition/calendar-results?startDate=%d-01-01&endDate=%d-12-31&%s&offset=%d"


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


def save_season(cfg, season, cal):
    events = [e for e in cal["results"] if str(e.get("startDate", "")).startswith(str(season))]
    overrides = cfg.get("distance_overrides", {})

    all_tiers = {}
    races = []
    for e in events:
        tier = e.get("competitionSubgroup")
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
            "country": e.get("countryCode") or e.get("country"),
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

    if len(races) < 20:
        # early in the publication cycle the list can be short; store it, but say so
        print("Season %s: only %d priority races listed so far" % (season, len(races)))
    races.sort(key=lambda r: (r["startDate"], r["name"]))
    wa.save_json(wa.calendar_path(season), {
        "season": season,
        "updated": wa.today(),
        "source": wa.BASE + LABEL_PAGE,
        "labelRaceCounts": all_tiers,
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


def search(season, query):
    """Every event the calendar search lists for one season and one query string."""
    events, offset = [], 0
    if not re.match(r"^[A-Za-z0-9=&_-]{1,200}$", query):
        raise RuntimeError("Bad calendar query in the settings: %r" % query)
    while True:
        found = wa.page_props(wa.fetch(SEARCH_PAGE % (season, season, query, offset)))["initialEvents"]
        events += found.get("results") or []
        offset += 100
        if offset >= (found.get("hits") or 0) or not found.get("results") or offset > 1000:
            return events


def championship_class(cfg, event):
    """'global' or 'area' for a championship (by World Athletics ranking category)."""
    return "global" if event.get("rankingCategory") in cfg.get("global_categories", ["OW", "GW"]) else "area"


def save_search_season(cfg, season):
    """calendar-search: tour races by their subgroup (Gold/Silver/Bronze), championships by
    ranking category; a race in both is a championship unless it is a tour race only."""
    found = {}
    for q in cfg["calendar_queries"]:
        for e in search(season, q["query"]):
            try:
                e["id"] = int(e["id"])  # the id becomes a file name and a link: numbers only
            except (KeyError, TypeError, ValueError):
                continue
            if not str(e.get("startDate", "")).startswith(str(season)):
                continue
            if "Race Walking" not in (e.get("disciplines") or "") and q.get("needs_discipline", True):
                continue
            found.setdefault(e["id"], {"event": e, "kinds": set()})["kinds"].add(q["kind"])
    tour_counts = {}
    races = []
    for rid, item in found.items():
        e, kinds = item["event"], item["kinds"]
        group = e.get("competitionGroup") or ""
        sub = e.get("competitionSubgroup")
        if "tour" in kinds and sub:
            tour_counts[sub] = tour_counts.get(sub, 0) + 1
        area_champ = any(k in group for k in cfg.get("championship_groups", []))
        # an area championship held as a tour meeting (e.g. the Asian Race Walking Championships)
        named = bool(cfg.get("championship_name") and re.search(cfg["championship_name"], e.get("name") or "", re.I))
        if named or ("championship" in kinds and ("tour" not in kinds or area_champ or e.get("rankingCategory") in ("OW", "GW"))):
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
            "country": e.get("countryCode") or e.get("country"),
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
            try:
                e["id"] = int(e["id"])
            except (KeyError, TypeError, ValueError):
                continue
            if e["id"] in have or not str(e.get("startDate", "")).startswith(str(season)):
                continue
            if "Race Walking" not in (e.get("disciplines") or "") or not (e.get("venue") or "").rstrip().endswith("(%s)" % rule["country"]):
                continue
            have.add(e["id"])
            races.append({
                "id": e["id"],
                "name": e["name"],
                "venue": e.get("venue"),
                "country": e.get("countryCode") or e.get("country") or rule["country"],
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
            try:
                e["id"] = int(e["id"])
            except (KeyError, TypeError, ValueError):
                continue
            if e["id"] in have or not str(e.get("startDate", "")).startswith(str(season)):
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
    races.sort(key=lambda r: (r["startDate"], r["name"]))
    wa.save_json(wa.calendar_path(season), {
        "season": season,
        "updated": wa.today(),
        "source": wa.BASE + "/competition/calendar-results",
        "labelRaceCounts": tour_counts,
        "races": races,
        "watch": watch,
    })
    summary = {}
    for r in races:
        summary[r["tier"]] = summary.get(r["tier"], 0) + 1
    print("Season %s: %d races saved %s; series meetings %s" % (season, len(races), summary, tour_counts))


def main():
    cfg = wa.config()
    seasons = wa.active_seasons(cfg)
    settings = "config/disciplines/%s.json" % wa.DISCIPLINE
    if not seasons:
        print("No active season in %s ('seasons'). Add the new season there." % settings)
        return
    if cfg.get("calendar") == "calendar-search":
        for season in seasons:
            save_search_season(cfg, season)
        return
    # The page serves one season only (the site's own season switch needs a browser),
    # so each run stores the season the site is currently showing.
    cal = wa.page_props(wa.fetch(LABEL_PAGE))["calendarEvents"]
    served = int((cal.get("parameters") or {}).get("season") or 0)
    published = [int(s["id"]) for s in ((cal.get("options") or {}).get("seasons") or [])]
    if served in seasons:
        save_season(cfg, served, cal)
    else:
        print("The site is showing season %s, which is not an active season in %s." % (served, settings))
    for season in seasons:
        if season == served:
            continue
        add_extras(cfg, season)
        if season not in published:
            print("Season %s: label calendar not published by World Athletics yet." % season)
        elif os.path.exists(wa.calendar_path(season)):
            print("Season %s: site now shows %s; keeping the stored calendar." % (season, served))
        else:
            print("Season %s: published, but the site is showing %s. Add its races by hand "
                  "(extra_races in %s) until the site switches." % (season, served, settings))


if __name__ == "__main__":
    main()
