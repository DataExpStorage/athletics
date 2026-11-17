"""Results of priority races already run -> data/results/{id}.json

A race is fetched until results are found; after that the stored file is kept.
A race that was held without any of the events the discipline follows (e.g. a race
walking meeting with 5000 m walks only) is stored with no events and the names of the
events it did hold ("notFollowed"), so it is not asked for again.
Run with --force to refetch everything.
"""
import os
import re
import sys

import wa

RESULTS_PAGE = "/competition/calendar-results/results/%s"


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


def parse_events(props, top_n, cfg=None, skipped=None):
    """skipped: a list that collects the names of events with results that are not followed."""
    cfg = cfg or {}
    skip_titles = cfg.get("exclude_titles")
    out = []
    data = props.get("calendarEventsResults") or {}
    for title in data.get("eventTitles") or []:
        if skip_titles and re.search(skip_titles, title.get("eventTitle") or "", re.I):
            continue  # e.g. U20 races and open events at a race walking meeting
        for ev in title.get("events") or []:
            if ev.get("isRelay"):
                continue
            code = event_code(cfg, ev.get("event"))
            if code is None:
                family = cfg.get("event_family")  # e.g. only race walks are worth naming
                if skipped is not None and any(r.get("results") for r in ev.get("races") or [])                         and (not family or re.search(family, ev.get("event") or "", re.I)):
                    skipped.append(ev.get("event"))
                continue
            # the final is the last race listed; road races have one race only
            races = [r for r in (ev.get("races") or []) if r.get("results")]
            if not races:
                continue
            race = races[-1]
            rows = []
            for r in race["results"]:
                comp = r.get("competitor") or {}
                rows.append({
                    "place": (r.get("place") or "").rstrip("."),
                    "mark": r.get("mark"),
                    "name": comp.get("name"),
                    "nat": r.get("nationality"),
                    "athleteId": wa.athlete_id(comp.get("urlSlug")),
                    "slug": comp.get("urlSlug"),
                    "birthDate": comp.get("birthDate"),
                    "records": r.get("records") or "",
                    "remark": r.get("remark") or "",
                })
            out.append({
                "event": ev.get("event"),
                "eventId": ev.get("eventId"),
                "gender": ev.get("gender"),
                "distance": code,
                "results": rows,
            })
    return out


def fetch_race(race, top_n, max_age_hours=0, skipped=None):
    """max_age_hours > 0 re-reads the page from the local cache when it is that fresh."""
    merged = {}
    order = []
    props = wa.page_props(wa.fetch(RESULTS_PAGE % race["id"], max_age_hours=max_age_hours))
    days = ((props.get("calendarEventsResults") or {}).get("options") or {}).get("days") or []
    pages = [props]
    for d in days[1:]:  # multi-day championships
        pages.append(wa.page_props(wa.fetch((RESULTS_PAGE % race["id"]) + "?day=%s" % d.get("day"), max_age_hours=max_age_hours)))
    cfg = wa.config()
    for i, p in enumerate(pages):
        for ev in parse_events(p, top_n, cfg, skipped):
            key = (ev["eventId"], ev["gender"])
            if key not in merged:
                merged[key] = dict(ev, _pages=set([i]), _groups=1)
                order.append(key)
            elif i not in merged[key]["_pages"]:
                continue  # same event repeated on another day's page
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
        ev.pop("_pages")
        ev["finishers"] = len([r for r in rows if wa.mark_seconds(r["mark"]) is not None])
        ev["results"] = rows[:top_n]
        events.append(ev)
    return events


def main():
    force = "--force" in sys.argv
    cfg = wa.config()
    today = wa.today()
    got = missing = kept = 0
    for race in wa.all_races():
        if race["startDate"] > today:
            continue
        path = os.path.join(wa.DATA, "results", "%s.json" % race["id"])
        if os.path.exists(path) and not force:
            kept += 1
            continue
        skipped = []
        try:
            events = fetch_race(race, cfg["results_top_n"], skipped=skipped)
        except wa.Refused:
            raise
        except Exception as e:
            print("  ! %s: %s" % (race["name"].encode("ascii", "replace").decode(), e))
            events = []
        if not events and skipped:
            other = sorted(set(re.sub(r"^(Men's|Women's|Mixed) ", "", s or "") for s in skipped))
            wa.save_json(path, {
                "id": race["id"],
                "fetched": today,
                "source": wa.BASE + RESULTS_PAGE % race["id"],
                "events": [],
                "notFollowed": other,
            })
            print("  held without followed events: %s %s (%s)" % (
                race["startDate"], race["name"].encode("ascii", "replace").decode(), ", ".join(other)))
            got += 1
            continue
        if not events:
            missing += 1
            print("  no results yet:", race["startDate"], race["name"].encode("ascii", "replace").decode())
            continue
        wa.save_json(path, {
            "id": race["id"],
            "fetched": today,
            "source": wa.BASE + RESULTS_PAGE % race["id"],
            "events": events,
        })
        got += 1
    print("Results: %d new, %d already stored, %d without results" % (got, kept, missing))


if __name__ == "__main__":
    main()
