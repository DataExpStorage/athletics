"""Results of priority races already run -> data/results/{id}.json

A race is fetched until results are found; after that the stored file is kept.
A race that was held without any of the events the discipline follows (e.g. a race
walking meeting with 5000 m walks only) is stored with no events and the names of the
events it did hold ("notFollowed"), so it is not asked for again.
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
DAY_ACTION = "getCompetitionResultsView"  # loads one day of a results page in the browser
_day_action = {}


def day_action(page):
    """The current id of the server action that serves the other days of a results page,
    read from the page's own scripts once per run."""
    if "id" not in _day_action:
        found = wa.find_action(page, DAY_ACTION, max_age_hours=12)
        _day_action["id"] = found[0] if found else None
    return _day_action["id"]


def other_day(race_id, page, day):
    """One later day of a multi-day results page, through the site's server action; the
    action id is read again once if the site no longer knows it."""
    for attempt in (0, 1):
        action = day_action(page)
        if not action:
            raise RuntimeError("%s not found in the results page's scripts (site changed?)" % DAY_ACTION)
        try:
            return wa.post_action(page, action, [str(race_id), int(day)])
        except wa.ActionGone:
            if attempt:
                raise
            _day_action.pop("id", None)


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


def event_code(cfg, name):
    """The discipline's code for an event name ('events' in the settings), or None when
    the event is not followed. Without 'events', every event is kept and its distance is
    guessed from the name (road running)."""
    events = cfg.get("events")
    if not events:
        return wa.distance_from_name(name or "")
    for e in events:
        if re.search(e["match"], name or "", re.I) and not (e.get("not") and re.search(e["not"], name or "", re.I)):
            return e["code"]
    return None


def parse_events(view, cfg=None, skipped=None):
    """The events of one results page (its 'initialView' data) in the stored format.
    skipped: a list that collects the names of events with results that are not followed."""
    cfg = cfg or {}
    skip_titles = cfg.get("exclude_titles")
    family = cfg.get("event_family")  # e.g. only race walks are worth naming as not followed
    genders = dict((str(o.get("value")), o.get("genderCode")) for o in view.get("disciplineOptions") or [])
    out = []
    for group in view.get("groups") or []:
        if skip_titles and re.search(skip_titles, group.get("heading") or "", re.I):
            continue  # e.g. U20 races and masters events at a race walking meeting
        for disc in group.get("disciplines") or []:
            # the final is the last race listed; road races have one race only
            races = [r for r in disc.get("races") or [] if r.get("rows")
                     and not (r.get("context") or {}).get("isRelay")]
            if not races:
                continue
            race = races[-1]
            code = event_code(cfg, race.get("disciplineName"))
            if code is None:
                if skipped is not None and (not family or re.search(family, race.get("disciplineName") or "", re.I)):
                    skipped.append(race.get("disciplineName"))
                continue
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
                "distance": code,
                "results": rows,
            })
    return out


def fetch_race(race, top_n, max_age_hours=0, skipped=None):
    """max_age_hours > 0 re-reads the page from the local cache when it is that fresh."""
    merged = {}
    order = []
    page = RESULTS_PAGE % race["id"]
    view = wa.rsc_find(wa.fetch(page, max_age_hours=max_age_hours), "initialView")
    if not isinstance(view, dict):
        raise RuntimeError("no results view on the page (layout changed?)")
    days = view.get("dayOptions") or []
    race["_days"] = len(days)
    views = [view]
    if len(days) > 1:
        # Since the December 2026 redesign the page serves its first day only; the browser
        # loads the other days through a server action, which is called the same way here.
        # If that fails, only the first day is read: main() keeps stored other days, marks
        # the file "missingDays" and reads it again on every run until all days are in.
        try:
            for d in days[1:]:
                other = other_day(race["id"], page, d.get("value"))
                if not isinstance(other, dict) or not isinstance(other.get("groups"), list):
                    raise RuntimeError("day %s: no results view in the answer" % d.get("value"))
                views.append(other)
            race["_days"] = 1  # every day was read
        except wa.Refused:
            raise
        except Exception as e:  # noqa: BLE001 - the first day is still worth keeping
            views = [view]
            race["_missingDays"] = [str(d.get("label") or d.get("value")) for d in days[1:]]
            print("  ! %s: %d days, only the first day's results are read (%s)" % (
                race["name"].encode("ascii", "replace").decode(), len(days), e))
    cfg = wa.config()
    for ev in [ev for v in views for ev in parse_events(v, cfg, skipped)]:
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


STATUS_FILE = os.path.join(wa.CACHE, "results_status.json")


def races_to_read(force=False):
    """The races whose results page is read this run: [(race, results path, stored?)].
    Races that ended before today, without stored results, or re-read in the week after
    the race, or still missing days of a multi-day meeting."""
    today = wa.today()
    recheck_from = (wa.today_date() - datetime.timedelta(days=RECHECK_DAYS)).isoformat()
    out = []
    for race in wa.all_races():
        if race.get("endDate", race["startDate"]) >= today:
            continue  # results are read the day after the race ends, never on race day
        path = os.path.join(wa.DATA, "results", "%s.json" % race["id"])
        stored = os.path.exists(path)
        # stored results are read again during the week after the race: late finishers,
        # corrected times and disqualifications reach the results page in those days
        if stored and not force and race.get("endDate", race["startDate"]) < recheck_from \
                and not (wa.load_json(path) or {}).get("missingDays"):
            continue
        out.append((race, path, stored))
    return out


def main():
    force = "--force" in sys.argv
    cfg = wa.config()
    today = wa.today()
    got = missing = kept = errors = incomplete = partial = not_collected = 0
    # what happened to each race read this run, for the browser run's report
    # (scripts/browser_fetch.py); not committed
    status = []

    def note(race, state, detail=""):
        status.append({"id": race["id"], "name": race["name"], "startDate": race["startDate"],
                       "endDate": race.get("endDate", race["startDate"]), "tier": race.get("tier", ""),
                       "status": state, "detail": detail})
    todo = races_to_read(force)
    # stored results of races that are not read again
    kept = len([r for r in wa.all_races() if r.get("endDate", r["startDate"]) < today
                and os.path.exists(os.path.join(wa.DATA, "results", "%s.json" % r["id"]))]) \
        - len([t for t in todo if t[2]])
    for race, path, stored in todo:
        skipped = []
        try:
            events = fetch_race(race, cfg["results_top_n"], skipped=skipped)
        except wa.Refused as e:
            note(race, "refused", str(e))
            save_status(status)
            raise
        except wa.NeedBrowser as e:
            # browser mode: the page has not been collected in the browser (yet)
            print("  - %s: %s" % (race["name"].encode("ascii", "replace").decode(), e))
            note(race, "not collected", str(e))
            not_collected += 1
            continue
        except Exception as e:
            print("  ! %s: %s" % (race["name"].encode("ascii", "replace").decode(), e))
            note(race, "could not be read", str(e))
            errors += 1
            continue
        if (race.get("_days", 1) > 1 and events and race.get("distance") != "multi"
                and not any(ev["distance"] == race.get("distance") for ev in events)):
            # A multi-day race whose own distance is not on the first day's page (e.g. a
            # marathon with a 5 km the day before): saving it would store the race without
            # its main result for good, since stored races are not fetched again.
            print("  ! %s: the %s is not on the first day's page - not saved, read by hand"
                  % (race["name"].encode("ascii", "replace").decode(), race.get("distance")))
            note(race, "incomplete", "the %s is not on the first day's page" % race.get("distance"))
            incomplete += 1
            continue
        old = wa.load_json(path) if race.get("_days", 1) > 1 else None
        if old:
            # only the first day was read: keep the stored events of the other days
            have = set((e["eventId"], e["gender"]) for e in events)
            events = events + [e for e in old["events"] if (e["eventId"], e["gender"]) not in have]
        # still missing: only the first day was read, and no complete earlier read covers the rest
        missing_days = race.get("_missingDays") if race.get("_days", 1) > 1 and (
            not old or old.get("missingDays")) else None
        if not events and skipped and not stored and race.get("_days", 1) == 1:
            other = sorted(set(re.sub(r"^(Men's|Women's|Mixed) ", "", x or "") for x in skipped))
            wa.save_json(path, {
                "id": race["id"],
                "fetched": today,
                "source": wa.BASE + RESULTS_PAGE % race["id"],
                "events": [],
                "notFollowed": other,
            })
            print("  held without followed events: %s %s (%s)" % (
                race["startDate"], race["name"].encode("ascii", "replace").decode(), ", ".join(other)))
            if race.get("tier") in ("Championship", "Gold"):
                # stored for good: if World Athletics renamed a followed event, every meeting
                # would end up here, so the important ones are shown for a check by hand
                print("  ! %s %s is stored as held without followed events: check that no followed "
                      "event was renamed ('events' in the settings)" % (race.get("tier"), race["id"]))
            note(race, "held without followed events", ", ".join(other))
            got += 1
            continue
        if not events:
            if stored:
                note(race, "unchanged", "re-read found nothing; stored results kept")
                kept += 1  # a re-read that found nothing keeps what is stored
                continue
            note(race, "no results yet")
            missing += 1
            print("  no results yet:", race["startDate"], race["name"].encode("ascii", "replace").decode())
            continue
        if missing_days:
            partial += 1
        before = (wa.load_json(path) or {}) if stored else {}
        if stored and before.get("events") == events and before.get("missingDays") == missing_days:
            note(race, "unchanged")
            kept += 1  # re-read, unchanged
            continue
        record = {
            "id": race["id"],
            "fetched": today,
            "source": wa.BASE + RESULTS_PAGE % race["id"],
            "events": events,
        }
        if missing_days:
            record["missingDays"] = missing_days  # read again on every run until they are in
        wa.save_json(path, record)
        note(race, "updated" if stored else "new",
             "first day only; missing: %s" % ", ".join(missing_days) if missing_days else "")
        got += 1
    save_status(status)
    print("Results: %d new or updated, %d already stored, %d without results%s%s%s%s" % (
        got, kept, missing,
        ", %d not collected in the browser" % not_collected if not_collected else "",
        ", %d incomplete (multi-day, not saved)" % incomplete if incomplete else "",
        ", %d with the first day only (read again next run)" % partial if partial else "",
        ", %d could not be read" % errors if errors else ""))
    if partial:
        print("WARNING: %d multi-day meeting(s) saved with the first day only; the other days are "
              "read again on every run (\"missingDays\" in the results file)." % partial)
    if errors and not got and not missing:
        # every results page that was tried failed: most likely a layout change
        sys.exit("No results page could be read - stopping so that nothing is committed.")


def save_status(status):
    wa.save_json(STATUS_FILE, {"date": wa.today(), "races": status})


if __name__ == "__main__":
    main()
