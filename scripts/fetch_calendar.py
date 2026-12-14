"""Season calendars of priority road races -> data/calendar/<season>.json

Every active season (see wa.active_seasons) is read from the calendar that the World
Athletics label road races page uses (/en/api/odm-calendar/<circuit>), which serves any
season on request and gives each race its label level. A season the site does not list
yet keeps its stored calendar.
"""
import re
import unicodedata

import wa

LABEL_PAGE = "/en/competitions/world-athletics-label-road-races"
CIRCUIT = 3775  # competition group "World Athletics Label Road Races"
SERIE = "world-athletics-label-road-races"
CALENDAR_API = "/en/api/odm-calendar/%d?season=%d&competitionSerieSlug=%s"


def tier_of(item):
    """The label level ('Platinum', 'Gold', 'Elite', 'Label', ...) of a calendar item."""
    for group in item.get("competitionGroups") or []:
        if group.get("competitionGroupId") == CIRCUIT:
            for sub in group.get("competitionSubGroups") or []:
                if sub.get("label"):
                    return sub["label"]
    return None


def season_events(season):
    """The season's label road races, in the fields save_season reads."""
    data = wa.fetch_json(CALENDAR_API % (CIRCUIT, season, SERIE))
    served = str((data.get("requestParameters") or {}).get("season") or "")
    if served != str(season):
        raise RuntimeError("Asked the calendar for season %s, got %r" % (season, served))
    events = []
    for it in data.get("items") or []:
        venue = it.get("venue") or {}
        events.append({
            "id": it.get("id"),
            "name": it.get("name"),
            "venue": venue.get("displayName"),
            "countryCode": venue.get("countryCode"),
            "startDate": it.get("ISOStartDate"),
            "endDate": it.get("ISOEndDate"),
            "competitionSubgroup": tier_of(it),
        })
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
    for season in seasons:
        events = season_events(season)
        if events:
            save_season(cfg, season, {"results": events})
        else:
            add_extras(cfg, season)
            print("Season %s: no label races in the World Athletics calendar yet; keeping the stored calendar." % season)


if __name__ == "__main__":
    main()
