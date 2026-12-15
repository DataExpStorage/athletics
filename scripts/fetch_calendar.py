"""Season calendars of priority road races -> data/calendar/<season>.json

Every active season (see wa.active_seasons) is read from the calendar that the World
Athletics label road races page uses (/en/api/odm-calendar/<circuit>), which serves any
season on request and gives each race its label level. A season the site does not list
yet keeps its stored calendar.

A download that does not add up is refused (the run stops and the stored calendar
stays): the race count must match the totals the calendar itself gives, every race must
have a label level, and a season may not lose more than a fifth of its races.
"""
import collections
import datetime
import os
import unicodedata

import wa

LABEL_PAGE = "/en/competitions/world-athletics-label-road-races"
CIRCUIT = 3775  # competition group "World Athletics Label Road Races"
SERIE = "world-athletics-label-road-races"
CALENDAR_API = "/en/api/odm-calendar/%d?season=%d&competitionSerieSlug=%s"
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
    """The extra_label_races entry this label race matches, if any."""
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
            tier = "Extra"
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
    prize = wa.load_json(os.path.join(wa.ROOT, "config", "prize_money.json")) or {}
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
            save_season(cfg, season, events)
        else:
            add_extras(cfg, season)
            print("Season %s: no label races in the World Athletics calendar yet; keeping the stored calendar." % season)


if __name__ == "__main__":
    main()
