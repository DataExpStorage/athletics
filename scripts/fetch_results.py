"""Results of priority races already run -> data/results/{id}.json

A race is fetched until results are found; after that the stored file is kept.
Run with --force to refetch everything.
"""
import datetime
import os
import re
import sys

import wa

RESULTS_PAGE = "/en/competitions/calendar-results/results/%s"
RECHECK_DAYS = 7  # stored results are read again for this many days after the race
GENDER = {"m": "M", "w": "W", "x": "X"}


def athlete_slug(url):
    """'https://www.worldathletics.org/en/athletes/sammy-kitwara-14208598/' -> 'sammy-kitwara-14208598'"""
    m = re.search(r"/athletes/([^/?#]+)/?$", url or "")
    return m.group(1) if m else None


def birth_date(iso, year):
    """'1986-11-26' -> '26 NOV 1986' as before the redesign. When only the year is known
    the site now gives 1 January of it ('2003-01-01'), where it used to show '2003'."""
    if not iso:
        return year or None
    if iso.endswith("-01-01"):
        return iso[:4]
    return wa.wa_date(iso)


def parse_events(view):
    """The events of one results page (its 'initialView' data) in the stored format."""
    genders = dict((str(o.get("value")), o.get("genderCode")) for o in view.get("disciplineOptions") or [])
    out = []
    for group in view.get("groups") or []:
        for disc in group.get("disciplines") or []:
            # the final is the last race listed; road races have one race only
            races = [r for r in disc.get("races") or [] if r.get("rows")
                     and not (r.get("context") or {}).get("isRelay")]
            if not races:
                continue
            race = races[-1]
            rows = []
            for r in race["rows"]:
                ath = r.get("athlete") or {}
                result = r.get("result") or ""
                rows.append({
                    "place": (r.get("rank") or "").rstrip("."),
                    "mark": result,
                    "name": " ".join(x for x in (ath.get("firstName"), ath.get("lastName")) if x),
                    "nat": ath.get("nationalityCode"),
                    "athleteId": wa.athlete_id(ath.get("url")) or (str(ath["id"]) if ath.get("id") else None),
                    "slug": athlete_slug(ath.get("url")),
                    "birthDate": birth_date(ath.get("ISOBirthDate"), r.get("birthDate")),
                    "records": ", ".join(str(x.get("value") if isinstance(x, dict) else x) for x in r.get("records") or []),
                    "remark": "",
                })
            name = race.get("disciplineName") or ""
            out.append({
                "event": name,
                "eventId": int(disc["id"]) if str(disc.get("id", "")).isdigit() else disc.get("id"),
                "gender": GENDER.get(genders.get(str(disc.get("id"))) or "", None),
                "distance": wa.distance_from_name(name),
                "results": rows,
            })
    return out


def fetch_race(race, top_n, max_age_hours=0):
    """max_age_hours > 0 re-reads the page from the local cache when it is that fresh."""
    merged = {}
    order = []
    view = wa.rsc_find(wa.fetch(RESULTS_PAGE % race["id"], max_age_hours=max_age_hours), "initialView")
    if not isinstance(view, dict):
        raise RuntimeError("no results view on the page (layout changed?)")
    days = view.get("dayOptions") or []
    race["_days"] = len(days)
    if len(days) > 1:
        # Since the December 2026 redesign the page serves its first day only; the other
        # days are loaded by the browser. Multi-day championships need a hand check.
        print("  ! %s: %d days, only the first day's results are read" % (
            race["name"].encode("ascii", "replace").decode(), len(days)))
    for ev in parse_events(view):
        key = (ev["eventId"], ev["gender"])
        if key not in merged:
            merged[key] = dict(ev, _groups=1)
            order.append(key)
        else:
            # some races list the elite field and a second field separately
            merged[key]["results"] = merged[key]["results"] + ev["results"]
            merged[key]["_groups"] += 1
    events = []
    for key in order:
        ev = merged[key]
        rows = ev["results"]
        if ev.pop("_groups") > 1:
            # The separate lists can be different fields (Chicago: elite + a second field)
            # or the same finishers listed again under a sub-classification (Sydney: the
            # national championship inside the race). So: one row per athlete, then rank.
            timed, seen = [], set()
            for r in rows:
                if wa.mark_seconds(r["mark"]) is None:
                    continue
                who = r["athleteId"] or ("name", r["name"], r["mark"])
                if who in seen:
                    continue
                seen.add(who)
                timed.append(r)
            timed.sort(key=lambda r: wa.mark_seconds(r["mark"]))
            for n, r in enumerate(timed):
                r["place"] = str(n + 1)
            rows = timed
        ev["finishers"] = len([r for r in rows if wa.mark_seconds(r["mark"]) is not None])
        ev["results"] = rows[:top_n]
        events.append(ev)
    return events


def main():
    force = "--force" in sys.argv
    cfg = wa.config()
    today = wa.today()
    got = missing = kept = errors = incomplete = 0
    recheck_from = (wa.today_date() - datetime.timedelta(days=RECHECK_DAYS)).isoformat()
    for race in wa.all_races():
        if race.get("endDate", race["startDate"]) >= today:
            continue  # results are read the day after the race ends, never on race day
        path = os.path.join(wa.DATA, "results", "%s.json" % race["id"])
        stored = os.path.exists(path)
        # stored results are read again during the week after the race: late finishers,
        # corrected times and disqualifications reach the results page in those days
        if stored and not force and race.get("endDate", race["startDate"]) < recheck_from:
            kept += 1
            continue
        try:
            events = fetch_race(race, cfg["results_top_n"])
        except wa.Refused:
            raise
        except Exception as e:
            print("  ! %s: %s" % (race["name"].encode("ascii", "replace").decode(), e))
            errors += 1
            continue
        if (race.get("_days", 1) > 1 and events and race.get("distance") != "multi"
                and not any(ev["distance"] == race.get("distance") for ev in events)):
            # A multi-day race whose own distance is not on the first day's page (e.g. a
            # marathon with a 5 km the day before): saving it would store the race without
            # its main result for good, since stored races are not fetched again.
            print("  ! %s: the %s is not on the first day's page - not saved, read by hand"
                  % (race["name"].encode("ascii", "replace").decode(), race.get("distance")))
            incomplete += 1
            continue
        old = wa.load_json(path) if race.get("_days", 1) > 1 else None
        if old:
            # only the first day was read: keep the stored events of the other days
            have = set((e["eventId"], e["gender"]) for e in events)
            events = events + [e for e in old["events"] if (e["eventId"], e["gender"]) not in have]
        if not events:
            if stored:
                kept += 1  # a re-read that found nothing keeps what is stored
                continue
            missing += 1
            print("  no results yet:", race["startDate"], race["name"].encode("ascii", "replace").decode())
            continue
        if stored and (wa.load_json(path) or {}).get("events") == events:
            kept += 1  # re-read, unchanged
            continue
        wa.save_json(path, {
            "id": race["id"],
            "fetched": today,
            "source": wa.BASE + RESULTS_PAGE % race["id"],
            "events": events,
        })
        got += 1
    print("Results: %d new or updated, %d already stored, %d without results%s%s" % (
        got, kept, missing,
        ", %d incomplete (multi-day, not saved)" % incomplete if incomplete else "",
        ", %d could not be read" % errors if errors else ""))
    if errors and not got and not missing:
        # every results page that was tried failed: most likely a layout change
        sys.exit("No results page could be read - stopping so that nothing is committed.")


if __name__ == "__main__":
    main()
