"""Season top lists (best mark per athlete, top 100) -> data/toplists/{season}/{distance}-{gender}.json

Since the World Athletics redesign of 2026-12-14 the top-lists page
(/en/stats/top-lists) loads each list in the browser through a Next.js server action,
getTopListsData. This script calls that action the same way, with the filters of the
old lists: season, senior, world, electronic timing, all results.

Three things the old pages did for us are done here:
- The action's id changes whenever the site is redeployed. The id used last is kept in
  each list file ("action"); when the site answers 404 to it, the current id is read
  again from the page's own scripts (createServerReference("<id>", ..., "getTopListsData")).
- The action returns marks from courses that are not record-eligible (Boston, downhill
  10 km races, ...), which the old lists left out and which carry no flag. They are
  recognised from our athlete profiles, whose bests World Athletics flags `notLegal`:
  an event+venue flagged there is left out (where the same venue also has legal marks,
  only around the flagged dates, in any year), and from `toplist_source.not_legal` in the settings for
  courses no profile flags. Checked against the stored 2025 lists: identical.
- Best mark per athlete: all results are read page by page (100 a page) and each
  athlete's first (best) remaining mark kept, until 100 athletes.

A list with fewer than 10 rows ("toplist_min_rows") is not saved: before 1 March of its
season it is skipped quietly, later it counts as a problem and the stored list is kept;
a list that would shrink below the stored one is refused. Each saved list records what
was left out ("excluded"), so the weekly summary shows the filter at work.

Usage: python scripts/fetch_toplists.py           this season's lists (and last season's once)
       python scripts/fetch_toplists.py --season 2025
"""
import datetime
import glob
import json
import os
import sys

import wa

TOP = 100
PAGE_SIZE = 100
MAX_PAGES = 10
SAME_RACE_DAYS = 10  # a race held again within this many days of the same date is the same race
# what happened to each list this run, for the browser run's report (not committed)
STATUS_FILE = os.path.join(wa.CACHE, "toplists_status.json")
STATUS = []


def note(season, distance, gender, state, detail=""):
    STATUS.append({"season": season, "distance": distance, "gender": gender, "status": state, "detail": detail})


def stored_action():
    """The action id the newest stored list was fetched with, if any."""
    best = (None, "")
    for f in glob.glob(os.path.join(wa.DATA, "toplists", "*", "*.json")):
        t = wa.load_json(f) or {}
        if t.get("action") and (t.get("updated") or "") > best[1]:
            best = (t["action"], t.get("updated") or "")
    return best[0]


def discover_action(src):
    """Read the current id of the top-lists server action from the page's scripts."""
    found = wa.find_action(src["page"], src["action"])
    if not found:
        raise RuntimeError("%s not found in the scripts of the top-lists page (site changed?)" % src["action"])
    print("Top lists: server action %s is now %s (found in %s)" % (src["action"], found[0], found[1]))
    return found[0]


class Lists(object):
    def __init__(self, src):
        self.src = src
        self.action = stored_action()
        self.rediscovered = False

    def call(self, discipline_id, season, page):
        args = [{"mode": "season", "season": str(season), "disciplineId": str(discipline_id), "areaScope": "world",
                 "regionCode": "", "ageCategory": "senior", "timing": "automatic", "windReading": "regular",
                 "bestResultsOnly": False, "limitByCountry": "all", "page": page, "pageSize": PAGE_SIZE,
                 "startDate": "", "endDate": ""}]
        if not self.action:
            self.action, self.rediscovered = discover_action(self.src), True
        try:
            return wa.post_action(self.src["page"], self.action, args)
        except wa.ActionGone:
            if self.rediscovered:
                raise
            self.action, self.rediscovered = discover_action(self.src), True
            return wa.post_action(self.src["page"], self.action, args)


def iso(text):
    try:
        return datetime.datetime.strptime(str(text).title(), "%d %b %Y").date().isoformat()
    except ValueError:
        return None


def days_apart_in_year(d, other):
    """Days between two dates' positions in the year (any year): 1 Mar 2026 and 2 Mar 2025 -> 1."""
    o = datetime.date.fromisoformat(other)
    gap = abs(d.timetuple().tm_yday - o.timetuple().tm_yday)
    return min(gap, 365 - gap)


def not_legal_rule(src):
    """(event, venue) -> excluded?  Built from the profiles' notLegal flags and the settings."""
    flagged, legal, flagged_on = set(), set(), set()
    for f in glob.glob(os.path.join(wa.DATA, "athletes", "*.json")):
        p = wa.load_json(f) or {}
        for key in ("personalBests", "seasonBests"):
            for x in p.get(key) or []:
                if not isinstance(x, dict) or not x.get("venue"):
                    continue
                k = (x.get("discipline"), x["venue"])
                if x.get("notLegal"):
                    flagged.add(k)
                    flagged_on.add(k + (iso(x.get("date")),))
                else:
                    legal.add(k)
    manual = set((n.get("discipline"), n.get("venue")) for n in src.get("not_legal") or [])

    def excluded(discipline, venue, date):
        k = (discipline, venue)
        if k in manual:
            return True
        if k in flagged and k in legal:
            # one venue with legal and not legal courses (Rome: Roma-Ostia in March, a legal
            # half in the autumn): a race comes back at the same time of year, so a mark
            # within SAME_RACE_DAYS of a flagged date, in any year, is the flagged race
            try:
                d = datetime.date.fromisoformat(date)
            except ValueError:
                return False
            return any(kd[:2] == k and kd[2] and days_apart_in_year(d, kd[2]) <= SAME_RACE_DAYS for kd in flagged_on)
        return k in flagged
    return excluded


def birth(a):
    d = a.get("ISOBirthDate") or ""
    if not d:
        return ""
    if a.get("birthDateValidity") == "Y":
        return d[:4]
    try:
        return datetime.date(*map(int, d[:10].split("-"))).strftime("%d %b %Y").upper()
    except ValueError:
        return d


def build_list(lists, did, discipline, season, excluded):
    rows, seen, left_out, read = [], set(), {}, 0
    for page in range(1, MAX_PAGES + 1):
        data = lists.call(did, season, page)
        results = ((data or {}).get("data") or {}).get("results")
        if results is None:
            raise RuntimeError("the action returned no results list (site changed?)")
        read += len(results)
        for r in results:
            a = r.get("athlete") or {}
            date = str(r.get("ISODate") or "")[:10]
            venue = wa.clean(r.get("venue") or "")
            if excluded(discipline, venue, date):
                key = "%s %s" % (venue, date)
                left_out[key] = left_out.get(key, 0) + 1
                continue
            aid = str(a.get("id") or "")
            if not aid or aid in seen:
                continue
            seen.add(aid)
            mark = wa.clean(r.get("result") or "")
            rows.append({
                "rank": "", "mark": mark, "seconds": wa.mark_seconds(mark), "name": wa.clean(a.get("name") or ""),
                "athleteId": aid, "birthDate": birth(a), "nat": wa.clean(a.get("nationalityCode") or ""),
                "pos": wa.clean(str(r.get("placement") or "")) + wa.clean(str(r.get("race") or "")),
                "venue": venue, "date": date,
                "score": "" if r.get("resultScore") is None else str(r["resultScore"]),
            })
            if len(rows) >= TOP:
                break
        pages = ((data or {}).get("pagination") or {}).get("totalPages") or 0
        if len(rows) >= TOP or len(results) < PAGE_SIZE or page >= pages:
            break
    # standard competition ranking: equal marks share a rank, the next rank skips
    for i, row in enumerate(rows):
        row["rank"] = rows[i - 1]["rank"] if i and row["mark"] == rows[i - 1]["mark"] else str(i + 1)
    return rows, left_out, read, page


def fetch_season(cfg, lists, season, excluded):
    src = cfg["toplist_source"]
    early = wa.today() < "%d-03-01" % season
    saved = problems = 0
    for distance in cfg["toplists"]:
        ev = src["events"][distance]
        for gender in ("women", "men"):
            path = os.path.join(wa.DATA, "toplists", str(season), "%s-%s.json" % (distance, gender))
            try:
                rows, left_out, read, pages = build_list(lists, ev[gender], ev["discipline"], season, excluded)
            except wa.Refused as e:
                note(season, distance, gender, "refused", str(e))
                raise
            except Exception as e:  # noqa: BLE001 - one list failing does not stop the others
                print("  ! %s %s %s: %s - stored list kept" % (season, distance, gender, e))
                note(season, distance, gender,
                     "not collected" if isinstance(e, wa.NeedBrowser) else "not read", str(e))
                problems += 1
                continue
            old = (wa.load_json(path) or {}).get("rows") or []
            if len(rows) < cfg.get("toplist_min_rows", 10):
                if early:
                    print("%s %-14s %-6s only %d rows so far - skipped" % (season, distance, gender, len(rows)))
                    note(season, distance, gender, "too early", "%d rows so far" % len(rows))
                else:
                    print("  ! %s %s %s: only %d rows - stored list kept" % (season, distance, gender, len(rows)))
                    note(season, distance, gender, "not read", "only %d rows; stored list kept" % len(rows))
                    problems += 1
                continue
            if len(rows) < len(old):
                print("  ! %s %s %s: %d rows, fewer than the %d stored - stored list kept"
                      % (season, distance, gender, len(rows), len(old)))
                note(season, distance, gender, "not read", "%d rows, fewer than the %d stored; stored list kept"
                     % (len(rows), len(old)))
                problems += 1
                continue
            changed = [(r["athleteId"], r["mark"]) for r in rows] != [(r["athleteId"], r["mark"]) for r in old]
            wa.save_json(path, {
                "distance": distance, "gender": gender, "season": season, "updated": wa.today(),
                "source": wa.BASE + src["page"], "action": lists.action,
                "excluded": [{"venue_date": k, "results": n} for k, n in sorted(left_out.items())],
                "rows": rows,
            })
            saved += 1
            note(season, distance, gender, "updated" if changed else "unchanged", "%d rows" % len(rows))
            lead = rows[0]
            print("%s %-14s %-6s %3d rows (%d read, %d page(s), %d not-legal left out)%s, leader %s %s" % (
                season, distance, gender, len(rows), read, pages, sum(left_out.values()),
                "" if changed else " unchanged", lead["mark"], lead["name"].encode("ascii", "replace").decode()))
    return saved, problems


def main():
    cfg = wa.config()
    if "--season" in sys.argv:
        seasons = [int(sys.argv[sys.argv.index("--season") + 1])]
    else:
        this_year = int(wa.today()[:4])
        seasons = [s for s in wa.active_seasons(cfg) if s <= this_year]  # a season has no list before it starts
    lists = Lists(cfg["toplist_source"])
    excluded = not_legal_rule(cfg["toplist_source"])
    saved = problems = 0
    for season in seasons:
        s, p = fetch_season(cfg, lists, season, excluded)
        saved, problems = saved + s, problems + p
        # the previous season's lists set this season's inclusion thresholds; fetch once
        prev = season - 1
        stored = glob.glob(os.path.join(wa.DATA, "toplists", str(prev), "*.json"))
        if "--season" not in sys.argv and prev not in seasons and len(stored) < 2 * len(cfg["toplists"]):
            print("Fetching the %d lists once, for the %d thresholds" % (prev, season))
            s, p = fetch_season(cfg, lists, prev, excluded)
            saved, problems = saved + s, problems + p
    wa.save_json(STATUS_FILE, {"date": wa.today(), "lists": STATUS})
    print("Top lists: %d saved, %d kept because of a problem (seasons %s)%s." % (
        saved, problems, ", ".join(map(str, seasons)), "; server action id re-read" if lists.rediscovered else ""))
    if problems and not saved:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
