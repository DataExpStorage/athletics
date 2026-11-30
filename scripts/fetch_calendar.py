"""Season calendars of priority road races -> data/calendar/<season>.json

The World Athletics label page serves a single season. Each run stores that season if it
is active (see wa.active_seasons). Every other active season is read from the World
Athletics calendar search, filtered to the label road races (SEARCH_LABELS), which lists
any season with the same label levels; a season the search does not list yet keeps its
stored calendar.
"""
import re
import unicodedata

import wa

LABEL_PAGE = "/competitions/world-athletics-label-road-races"
SEARCH_PAGE = "/competition/calendar-results?startDate=%d-01-01&endDate=%d-12-31&competitionGroupId=%d&offset=%d"
SEARCH_LABELS = 3775  # calendar search group "World Athletics Label Road Races"


def search_labels(season):
    """The season's label road races from the calendar search (same fields as the label
    page, except the country code, which save_season takes from the venue)."""
    events, offset = [], 0
    while True:
        found = wa.page_props(wa.fetch(SEARCH_PAGE % (season, season, SEARCH_LABELS, offset)))["initialEvents"]
        events += found.get("results") or []
        offset += 100
        if offset >= (found.get("hits") or 0) or not found.get("results") or offset > 1000:
            return events


def venue_country(venue):
    m = re.search(r"\(([A-Z]{3})\)\s*$", venue or "")
    return m.group(1) if m else None


def is_major(cfg, name, tier, distance):
    if tier != "Platinum" or distance != "marathon":
        return False
    low = name.lower()
    return any(key.lower() in low for key in cfg["majors"])


def plain(text):
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()


def match_extra(cfg, event):
    """The extra_label_races entry this label race matches, if any."""
    name, venue = plain(event.get("name")), plain(event.get("venue"))
    for x in cfg.get("extra_label_races", []):
        if x["city"] in venue and all(k in name for k in x["include"]) and not any(k in name for k in x.get("exclude", [])):
            return x
    return None


def save_season(cfg, season, cal, source=LABEL_PAGE):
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
            tier = "Extra"
        distance = (extra or {}).get("distance") or overrides.get(str(e["id"])) or wa.distance_from_name(e["name"])
        races.append({
            "id": e["id"],
            "name": e["name"],
            "venue": e.get("venue"),
            "country": e.get("countryCode") or e.get("country") or venue_country(e.get("venue")),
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
        "source": wa.BASE + source,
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
    cal = wa.load_json(wa.calendar_path(season)) or {"season": season, "source": "config/disciplines/road-running.json", "labelRaceCounts": {}, "races": []}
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


def main():
    cfg = wa.config()
    seasons = wa.active_seasons(cfg)
    if not seasons:
        print("No active season in config/disciplines/road-running.json ('seasons'). Add the new season there.")
        return
    # The page serves one season only (the site's own season switch needs a browser),
    # so each run stores the season the site is currently showing.
    cal = wa.page_props(wa.fetch(LABEL_PAGE))["calendarEvents"]
    served = int((cal.get("parameters") or {}).get("season") or 0)
    if served in seasons:
        save_season(cfg, served, cal)
    else:
        print("The site is showing season %s, which is not an active season in config/disciplines/road-running.json." % served)
    # Any other active season (the next one before the page switches, the last one after
    # it): the calendar search lists the label road races of every season.
    for season in seasons:
        if season == served:
            continue
        events = search_labels(season)
        if events:
            print("Season %s: the label page shows %s; read from the calendar search." % (season, served))
            save_season(cfg, season, {"results": events},
                        source="/competition/calendar-results?competitionGroupId=%d" % SEARCH_LABELS)
        else:
            add_extras(cfg, season)
            print("Season %s: no label races in the calendar search yet; keeping the stored calendar." % season)


if __name__ == "__main__":
    main()
