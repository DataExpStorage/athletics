"""Check the hand-written and agent-written files before they are built, published or sent.

These files (config/prize_money.json, config/agencies.json, data/entries, data/reports,
data/team, data/news, data/integrity/cases.json, newsletters; all inside the
discipline's folder) are written from web research, so their content is treated as
untrusted: the dashboard must never receive markup, non-web links or
malformed values from them.

The files the fetch scripts store from World Athletics are checked by the same rules.

Researched files are also compared with the last commit (git HEAD): their histories
are append-only, so an entry's events, an integrity case and a prize table may be added
to but never removed or rewritten.

Usage: python scripts/validate.py              run every check
       python scripts/validate.py reports team run only the named checks
       add --discipline race-walking to check another discipline (default road running)
Exits 1 and lists every problem if any is found. Warnings (prize tables against the
World Athletics label rules, see scripts/prize_rules.py) are listed but never fail a run.
"""
import datetime
import glob
import json
import os
import re
import subprocess
import sys

import prize_rules
import wa

ROOT = wa.ROOT
DATA = wa.DATA
WA_URL = re.compile(r"^https?://([a-z0-9-]+\.)?worldathletics\.org/")
RELIABILITY = ("official", "reported", "unconfirmed")
CONFIDENCE = ("high", "medium", "low")
MAX_PLACE_USD = 500000    # a place prize above this is a typo or a wrong currency
PRIZE_OUTCOMES = ("not found", "conflicting", "currency not listed")
EVENT_TYPES = ("announced", "confirmed", "withdrawn")
# AIU statuses: a decision is final when no appeal can still change it
FINAL_STATUSES = ("Final AIU decision", "Final DT decision", "Case Resolution Agreement", "Final CAS decision",
                  "Final CAS Appeal Decision")
OPEN_STATUSES = ("AIU decision appealable", "DT decision appealable", "Under appeal", "Under CAS Appeal",
                 "Pending before CAS")
DECISION_URL = re.compile(r"^https://((www\.)?athleticsintegrity\.org|athleticsintegrity\.sharepoint\.com|(www\.)?tas-cas\.org)/")
MAX_TEXT = 2000
MAX_NEWSLETTER_BYTES = 20000
MAX_NEWSLETTER_WORDS = 500  # the writer's limit is 450; a little slack for how words are counted
NEWSLETTER_HEADINGS = ("## Top results", "## News and stories", "## What's next")
MAX_TEAM_VALUE = 80         # a coach, shoe brand or agency is a name, not a sentence
NEWS_MAX_AGE_DAYS = 7       # a week's news item is at most this much older than the file's check

URL = re.compile(r"^https?://[^\s<>\"']+$")
DIGITS = re.compile(r"^\d{1,12}$")
DATE = re.compile(r"^\d{4}(-\d{2}){0,2}$")
MARKUP = re.compile(r"<\s*[A-Za-z/!]")


class Checker(object):
    def __init__(self):
        self.errors = []
        self.warnings = []
        self.where = ""

    def fail(self, message):
        self.errors.append("%s: %s" % (self.where, message))

    def warn(self, message):
        self.warnings.append("%s: %s" % (self.where, message))

    def text(self, value, label, required=False, allow_none=True):
        if value is None:
            if required or not allow_none:
                self.fail("%s is missing" % label)
            return
        if not isinstance(value, str):
            self.fail("%s must be text, not %s" % (label, type(value).__name__))
        elif required and not value.strip():
            self.fail("%s is empty" % label)

    def url(self, value, label, required=False):
        if value is None:
            if required:
                self.fail("%s is missing" % label)
            return
        if not isinstance(value, str) or not URL.match(value):
            self.fail("%s is not a plain http(s) link: %r" % (label, value))

    def choice(self, value, options, label, required=True):
        if value is None and not required:
            return
        if value not in options:
            self.fail("%s must be one of %s, not %r" % (label, ", ".join(options), value))

    def digits(self, value, label):
        if not isinstance(value, (str, int)) or isinstance(value, bool) or not DIGITS.match(str(value)):
            self.fail("%s must be a number: %r" % (label, value))

    def date(self, value, label, required=True):
        if value is None and not required:
            return
        if not isinstance(value, str) or not DATE.match(value):
            self.fail("%s must look like 2026-11-13 (or 2026-11, or 2026): %r" % (label, value))

    def no_markup(self, obj, path=""):
        """No HTML anywhere, no oversized strings, no unexpected value types."""
        if isinstance(obj, dict):
            for k, v in obj.items():
                if not isinstance(k, str) or MARKUP.search(k):
                    self.fail("bad key %r" % (k,))
                self.no_markup(v, "%s.%s" % (path, k))
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                self.no_markup(v, "%s[%d]" % (path, i))
        elif isinstance(obj, str):
            if MARKUP.search(obj):
                self.fail("%s contains HTML markup" % path)
            if len(obj) > MAX_TEXT:
                self.fail("%s is longer than %d characters" % (path, MAX_TEXT))
        elif obj is not None and not isinstance(obj, (int, float, bool)):
            self.fail("%s has an unexpected value type" % path)


def load(c, path):
    c.where = wa.rel(path)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (ValueError, OSError) as e:
        c.fail("cannot be read as JSON (%s)" % e)
        return None
    c.no_markup(data)
    return data


def head_json(rel):
    """The file as committed at git HEAD, or None (new file, no git, not readable)."""
    try:
        res = subprocess.run(["git", "show", "HEAD:" + rel], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError:
        return None
    if res.returncode != 0:
        return None
    try:
        return json.loads(res.stdout.decode("utf-8"))
    except ValueError:
        return None


def today():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def check_prize_money(c):
    path = os.path.join(wa.DCONFIG, "prize_money.json")
    data = load(c, path) if os.path.exists(path) else None
    if not isinstance(data, dict):
        return
    if "usd_rates" in data:
        c.fail("usd_rates is no longer used: amounts are converted at the race-date rate (data/exchange_rates.json)")
    # currencies the rate source knows, and the latest rate of each, for a rough size check
    fx = {}
    try:
        with open(os.path.join(DATA, "exchange_rates.json"), encoding="utf-8") as f:
            fx = json.load(f)
    except (ValueError, OSError):
        pass
    known = set(fx.get("currencies") or []) if isinstance(fx, dict) else set()
    latest = {"USD": 1.0}
    for date in sorted((fx.get("rates") or {}) if isinstance(fx, dict) else {}):
        for cur, rate in (fx["rates"][date] or {}).items():
            if isinstance(rate, (int, float)) and not isinstance(rate, bool) and rate > 0:
                latest[cur] = rate
    for rid, entry in (data.get("races") or {}).items():
        label = "race %s" % rid
        c.digits(rid, "race id")
        if not isinstance(entry, dict):
            c.fail("%s is not an object" % label)
            continue
        cur = entry.get("currency")
        if not isinstance(cur, str) or not re.match(r"^[A-Z]{3}$", cur):
            c.fail("%s: currency must be a three-letter code: %r" % (label, cur))
        elif known and cur not in known and cur != "USD":
            c.fail("%s: currency %s is not one the exchange-rate source lists" % (label, cur))
        # one table for the race, or (a championship) one per event distance
        by_event = entry.get("places_by_event")
        if ("places" in entry) == (by_event is not None):
            c.fail("%s: give either places or places_by_event" % label)
        groups = []
        if by_event is not None:
            if not isinstance(by_event, dict) or not by_event:
                c.fail("%s: places_by_event must map event distances to prize tables" % label)
            else:
                for dist, places in by_event.items():
                    if not re.match(r"^[a-z0-9-]{2,20}$", str(dist)):
                        c.fail("%s: %r is not an event distance such as half-marathon" % (label, dist))
                    groups.append(places)
        else:
            groups.append(entry.get("places"))
        tables = []
        for places in groups:
            if isinstance(places, dict) and not set(places) <= set(("W", "M")):
                c.fail("%s: places may only be split into W and M" % label)
            tables += list(places.values()) if isinstance(places, dict) else [places]
        # a place prize above two million US dollars is a typo or a wrong currency (checked
        # once a rate for the currency is stored)
        rate = latest.get(cur, 0.0)
        for table in tables:
            if not isinstance(table, list) or not table or not all(
                    isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x * rate <= MAX_PLACE_USD for x in table):
                c.fail("%s: places must be a list of amounts (each at most USD %d)" % (label, MAX_PLACE_USD))
            elif any(table[i] < table[i + 1] for i in range(len(table) - 1)):
                c.fail("%s: a place prize is higher than the one above it: %r" % (label, table))
        for b in entry.get("awarded_bonuses") or []:
            if not isinstance(b, dict) or b.get("gender") not in ("W", "M") or not isinstance(b.get("place"), int) \
                    or not isinstance(b.get("amount"), (int, float)) or isinstance(b.get("amount"), bool):
                c.fail("%s: an awarded bonus needs gender (W/M), place and amount" % label)
        if "places_complete" in entry and not isinstance(entry["places_complete"], bool):
            c.fail("%s: places_complete must be true or false" % label)
        c.choice(entry.get("confidence"), CONFIDENCE, "%s confidence" % label)
        c.date(entry.get("checked"), "%s checked" % label)
        sources = entry.get("sources")
        if not isinstance(sources, list) or not sources:
            c.fail("%s: at least one source is needed" % label)
        for s in sources if isinstance(sources, list) else []:
            c.url(s, "%s source" % label, required=True)
    # the label rules (minimum prize money, equal prizes): warnings only
    races = calendar_races()
    try:
        mins = prize_rules.minimums()
    except Exception:  # noqa: BLE001 - settings missing: no rule warnings
        mins = {}
    for rid, entry in (data.get("races") or {}).items():
        race = races.get(str(rid))
        if race and isinstance(entry, dict) and isinstance(race.get("startDate"), str):
            try:
                for w in prize_rules.warnings(entry, race, mins, fx.get("rates") or {}):
                    c.warn("race %s (%s, %s %s): %s" % (rid, entry.get("name"), race.get("tier"), race["startDate"][:4], w))
            except (TypeError, ValueError, KeyError):
                pass  # a malformed table is already an error above
    # races searched for without a usable prize table: what was tried, so the search is
    # not repeated every week (scripts/status.py waits before handing the race out again)
    searched = data.get("searched") or {}
    if not isinstance(searched, dict):
        c.fail("searched must be an object keyed by race id")
        searched = {}
    for rid, entry in searched.items():
        label = "searched race %s" % rid
        c.digits(rid, "race id")
        if not isinstance(entry, dict):
            c.fail("%s is not an object" % label)
            continue
        if rid in (data.get("races") or {}):
            c.fail("%s also has a prize table under races: remove it from searched" % label)
        c.text(entry.get("name"), "%s name" % label, required=True)
        c.date(entry.get("checked"), "%s checked" % label)
        c.choice(entry.get("outcome"), PRIZE_OUTCOMES, "%s outcome" % label)
        c.text(entry.get("note"), "%s note" % label, required=True)
        tried = entry.get("sources_tried")
        if not isinstance(tried, list) or not tried:
            c.fail("%s: list at least one page that was checked in sources_tried" % label)
        for s in tried if isinstance(tried, list) else []:
            c.url(s, "%s sources_tried" % label, required=True)
    # append-only: a prize table, once recorded, is corrected but never removed
    before = head_json(wa.droot_path("config/prize_money.json"))
    if isinstance(before, dict):
        c.where = wa.droot_path("config/prize_money.json")
        for rid in (before.get("races") or {}):
            if rid not in (data.get("races") or {}):
                c.fail("race %s had a prize table at the last commit; it may be corrected but not removed" % rid)


def check_agencies(c):
    path = os.path.join(wa.DCONFIG, "agencies.json")
    data = load(c, path) if os.path.exists(path) else None
    if not isinstance(data, dict):
        return
    for site, name in (data.get("by_website") or {}).items():
        if not re.match(r"^[a-z0-9.-]+\.[a-z]{2,}$", str(site)):
            c.fail("by_website key %r is not a plain domain name" % (site,))
        c.text(name, "agency for %s" % site, required=True)
    for rep, m in (data.get("by_representative") or {}).items():
        if not isinstance(m, dict):
            c.fail("by_representative %r is not an object" % (rep,))
            continue
        c.text(m.get("agency"), "agency for %s" % rep, required=True)
        c.choice(m.get("reliability"), RELIABILITY, "reliability for %s" % rep)
        c.url(m.get("source"), "source for %s" % rep, required=True)


def numbered_files(c, folder):
    """JSON files of a data folder whose names must be '<number>.json'."""
    out = []
    for path in sorted(glob.glob(os.path.join(DATA, folder, "*"))):
        name = os.path.basename(path)
        c.where = wa.rel(path)
        if not re.match(r"^\d{1,12}\.json$", name):
            c.fail("unexpected file name")
            continue
        data = load(c, path)
        if isinstance(data, dict):
            out.append((name[:-5], data))
        elif data is not None:
            c.fail("must be a JSON object")
    return out


def entry_key(e):
    return str(e.get("athleteId")) if e.get("athleteId") is not None else "%s/%s" % (e.get("name"), e.get("gender"))


def check_entries(c):
    now = today()
    for rid, data in numbered_files(c, "entries"):
        c.where = wa.droot_path("data/entries/%s.json" % rid)  # numbered_files leaves it at the last file
        before = head_json(wa.droot_path("data/entries/%s.json") % rid)
        if isinstance(before, dict) and isinstance(data.get("entries"), list):
            # the history is append-only: every committed event must still be there, unchanged
            now_by = dict((entry_key(e), e) for e in data["entries"] if isinstance(e, dict))
            for old in before.get("entries") or []:
                if not isinstance(old, dict):
                    continue
                new = now_by.get(entry_key(old))
                if new is None:
                    c.fail("entry %r was in the last commit and has been removed (history is append-only)" % (old.get("name"),))
                    continue
                # an event's note may be added to later; what it records may not change
                bare = lambda h: dict((k, v) for k, v in h.items() if k != "note") if isinstance(h, dict) else h  # noqa: E731
                kept = [bare(x) for x in new.get("history") or []]
                for h in old.get("history") or []:
                    if bare(h) not in kept:
                        c.fail("entry %r: a committed %s event of %s was removed or changed (history is append-only)"
                               % (old.get("name"), h.get("type") if isinstance(h, dict) else "?",
                                  h.get("date") if isinstance(h, dict) else "?"))
        if str(data.get("raceId")) != rid:
            c.fail("raceId does not match the file name")
        c.date(data.get("checked"), "checked")
        c.date(data.get("searched"), "searched", required=False)
        entries = data.get("entries")
        if not isinstance(entries, list):
            c.fail("entries must be a list")
            continue
        for e in entries:
            if not isinstance(e, dict):
                c.fail("an entry is not an object")
                continue
            who = "entry %r" % (e.get("name"),)
            c.text(e.get("name"), "%s name" % who, required=True)
            c.choice(e.get("gender"), ("W", "M"), "%s gender" % who)
            if e.get("athleteId") is not None:
                c.digits(e["athleteId"], "%s athleteId" % who)
            history = e.get("history")
            if not isinstance(history, list) or not history:
                c.fail("%s needs a history with at least one event" % who)
                continue
            for h in history:
                if not isinstance(h, dict):
                    c.fail("%s has a history event that is not an object" % who)
                    continue
                c.choice(h.get("type"), EVENT_TYPES, "%s event type" % who)
                c.choice(h.get("reliability"), RELIABILITY, "%s reliability" % who)
                c.date(h.get("date"), "%s event date" % who)
                if isinstance(h.get("date"), str) and h["date"] > now:
                    c.fail("%s has an event dated in the future (%s)" % (who, h["date"]))
                c.url(h.get("source"), "%s source" % who, required=True)
                if h.get("type") == "withdrawn":
                    c.text(h.get("reason"), "%s withdrawal reason" % who, required=True)


def check_reports(c):
    for rid, data in numbered_files(c, "reports"):
        c.where = wa.droot_path("data/reports/%s.json" % rid)  # numbered_files leaves it at the last file
        if str(data.get("raceId")) != rid:
            c.fail("raceId does not match the file name")
        c.text(data.get("title"), "title", required=True)
        c.url(data.get("source"), "source", required=True)
        c.date(data.get("published"), "published")
        c.date(data.get("written"), "written")
        # a report from anywhere but World Athletics says whose it is and how reliable
        elsewhere = not WA_URL.match(str(data.get("source")))
        c.text(data.get("publisher"), "publisher", required=elsewhere)
        if elsewhere or data.get("reliability") is not None:
            c.choice(data.get("reliability"), RELIABILITY, "reliability")
        others = data.get("other_sources", [])
        if not isinstance(others, list):
            c.fail("other_sources must be a list of web addresses")
            others = []
        for u in others:
            c.url(u, "other_sources", required=True)
        # an athlete the report says did not finish cannot be among the stored finishers
        try:
            with open(os.path.join(DATA, "results", rid + ".json"), encoding="utf-8") as f:
                res = json.load(f)
            finishers = set((str(x.get("name", "")).lower(), str(x.get("athleteId")))
                            for e in res.get("events", []) for x in e.get("results", []))
        except (OSError, ValueError, AttributeError):
            finishers = set()
        names = set(n for n, _ in finishers)
        ids = set(i for _, i in finishers)
        for p in data.get("dnf") or []:
            if isinstance(p, dict) and (str(p.get("name", "")).lower() in names
                                        or (p.get("athleteId") is not None and str(p["athleteId"]) in ids)):
                c.fail("dnf %r is among the race's finishers in data/results/%s.json" % (p.get("name"), rid))
        c.text(data.get("weather"), "weather")
        story = data.get("story") or {}
        if not isinstance(story, dict) or not set(story) <= set(("W", "M")):
            c.fail("story may only have W and M")
        for key in ("performances", "dnf"):
            items = data.get(key, [])
            if not isinstance(items, list):
                c.fail("%s must be a list" % key)
                continue
            for p in items:
                if not isinstance(p, dict):
                    c.fail("%s has an item that is not an object" % key)
                    continue
                c.text(p.get("name"), "%s name" % key, required=True)
                c.choice(p.get("gender"), ("W", "M"), "%s gender for %r" % (key, p.get("name")))
                c.text(p.get("note"), "%s note for %r" % (key, p.get("name")), required=True)
                if p.get("athleteId") is not None:
                    c.digits(p["athleteId"], "%s athleteId" % key)
    # races searched for without finding a report (scripts/status.py
    # waits before handing them out again)
    path = os.path.join(DATA, "reports_searched.json")
    if os.path.exists(path):
        data = load(c, path)
        races = data.get("races") if isinstance(data, dict) else None
        if not isinstance(races, dict):
            c.fail("races must be an object keyed by race id")
            races = {}
        for rid, entry in races.items():
            label = "race %s" % rid
            c.digits(rid, "race id")
            if not isinstance(entry, dict):
                c.fail("%s is not an object" % label)
                continue
            if os.path.exists(os.path.join(DATA, "reports", "%s.json" % rid)):
                # harmless (the report counts), and a failure here would throw away good
                # reports when the gate has put back an older version of this file
                c.warn("%s has a report in data/reports: its entry here is out of date" % label)
            c.text(entry.get("name"), "%s name" % label, required=True)
            c.date(entry.get("checked"), "%s checked" % label)
            c.text(entry.get("note"), "%s note" % label, required=True)
            if entry.get("scope") not in (None, "press"):  # none: World Athletics only (before 22 Dec 2026)
                c.fail("%s: scope may only be 'press'" % label)
            if entry.get("scope") is None and str(entry.get("checked")) >= "2026-12-22":
                c.fail("%s: scope is missing (it must be 'press')" % label)
            tried = entry.get("sources_tried")
            if not isinstance(tried, list) or not tried:
                c.fail("%s: list at least one page that was checked in sources_tried" % label)
            for s in tried if isinstance(tried, list) else []:
                c.url(s, "%s sources_tried" % label, required=True)


def check_team(c):
    for aid, data in numbered_files(c, "team"):
        c.where = wa.droot_path("data/team/%s.json" % aid)  # numbered_files leaves it at the last file
        if str(data.get("athleteId")) != aid:
            c.fail("athleteId does not match the file name")
        c.date(data.get("checked"), "checked", required=False)
        for role in ("coach", "shoe", "manager", "agency"):
            item = data.get(role)
            if item is None:
                continue
            if not isinstance(item, dict):
                c.fail("%s must be an object" % role)
                continue
            c.text(item.get("value"), "%s value" % role)
            v = item.get("value")
            if isinstance(v, str) and (len(v) > MAX_TEAM_VALUE or re.search(r"[.!?]\s+\S", v)):
                c.fail("%s value must be a name, not a sentence: %r" % (role, v[:60]))
            c.url(item.get("source"), "%s source" % role, required=bool(item.get("value")))
            if item.get("value") or item.get("reliability") is not None:
                c.choice(item.get("reliability"), RELIABILITY, "%s reliability" % role)
            if "verified" in item and not isinstance(item["verified"], bool):
                c.fail("%s verified must be true or false" % role)
            if "needsResearch" in item and not isinstance(item["needsResearch"], bool):
                c.fail("%s needsResearch must be true or false" % role)


def data_sources():
    """Every web address the researched data cites: a newsletter may link only to these."""
    found = set()

    def walk(o):
        if isinstance(o, dict):
            o = list(o.values())
        if isinstance(o, list):
            for v in o:
                if isinstance(v, str):
                    if v.startswith("http"):
                        found.add(v)
                else:
                    walk(v)
    paths = [os.path.join(wa.DCONFIG, "prize_money.json"), os.path.join(DATA, "integrity", "cases.json")]
    for folder in ("news", "reports", "entries", "team"):
        paths += glob.glob(os.path.join(DATA, folder, "*.json"))
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                walk(json.load(f))
        except (OSError, ValueError):
            pass
    return found


def check_newsletters(c):
    sources = data_sources()
    for path in sorted(glob.glob(os.path.join(wa.NEWSLETTERS, "*"))):
        name = os.path.basename(path)
        c.where = wa.rel(path)
        if not re.match(r"^\d{4}-W\d{2}\.md$", name):
            c.fail("unexpected file name (expected e.g. 2026-W47.md)")
            continue
        if os.path.getsize(path) > MAX_NEWSLETTER_BYTES:
            c.fail("larger than %d bytes" % MAX_NEWSLETTER_BYTES)
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except (ValueError, OSError) as e:
            c.fail("cannot be read as UTF-8 text (%s)" % e)
            continue
        if MARKUP.search(text):
            c.fail("contains HTML markup")
        for target in re.findall(r"\]\(([^)]*)\)", text):
            if not URL.match(target):
                c.fail("link target is not a plain http(s) link: %r" % target)
            elif target not in sources:
                c.fail("links to %s, which is not a source in the project's data" % target)
        words = len(re.findall(r"[\w'’-]+", re.sub(r"\]\([^)]*\)", "]", text)))
        if words > MAX_NEWSLETTER_WORDS:
            c.fail("%d words; the limit is 450" % words)
        title = wa.config().get("newsletter_title") or "Road running weekly"
        if not text.startswith("# %s:" % title):
            c.fail("must start with the title line '# %s: <dates>'" % title)
        for h in NEWSLETTER_HEADINGS:
            if h not in text.splitlines():
                c.fail("the heading %r is missing" % h)


def check_news(c):
    """data/news/<ISO week>.json: the week's news items, each with a source."""
    for path in sorted(glob.glob(os.path.join(DATA, "news", "*"))):
        name = os.path.basename(path)
        c.where = wa.rel(path)
        if not re.match(r"^\d{4}-W\d{2}\.json$", name):
            c.fail("unexpected file name (expected e.g. 2026-W47.json)")
            continue
        data = load(c, path)
        if not isinstance(data, dict):
            continue
        if data.get("week") != name[:-5]:
            c.fail("week does not match the file name")
        c.date(data.get("checked"), "checked")
        items = data.get("items")
        if not isinstance(items, list):
            c.fail("items must be a list")
            continue
        if len(items) > 30:
            c.fail("more than 30 items")
        for it in items:
            if not isinstance(it, dict):
                c.fail("an item is not an object")
                continue
            what = "item %r" % (it.get("headline"),)
            c.text(it.get("headline"), "headline", required=True)
            c.text(it.get("summary"), "%s summary" % what, required=True)
            c.date(it.get("date"), "%s date" % what)
            d, ck = it.get("date"), data.get("checked")
            if isinstance(d, str) and isinstance(ck, str) and len(d) == 10 and len(ck) == 10:
                try:
                    age = (datetime.date.fromisoformat(ck) - datetime.date.fromisoformat(d)).days
                except ValueError:
                    age = 0
                if age > NEWS_MAX_AGE_DAYS or age < 0:
                    c.fail("%s is dated %s, not within the %d days before the file's check (%s)"
                           % (what, d, NEWS_MAX_AGE_DAYS, ck))
            c.choice(it.get("reliability"), RELIABILITY, "%s reliability" % what)
            c.url(it.get("source"), "%s source" % what, required=True)
            for key in ("athletes", "races"):
                if it.get(key) is not None and not isinstance(it[key], list):
                    c.fail("%s %s must be a list" % (what, key))


# ---------------------------------------------------------------- fetched data
def json_files(c, *parts):
    out = []
    for path in sorted(glob.glob(os.path.join(DATA, *parts))):
        data = load(c, path)
        if isinstance(data, dict):
            out.append((path, data))
        elif data is not None:
            c.fail("must be a JSON object")
    return out


def check_fetched(c):
    """What the fetch scripts store from World Athletics: also untrusted, so the same
    rules apply (no markup, numeric ids, expected shape)."""
    path = os.path.join(DATA, "exchange_rates.json")
    if os.path.exists(path):
        c.where = wa.droot_path("data/exchange_rates.json")
        fx = load(c, path)
        if isinstance(fx, dict):
            for date, table in (fx.get("rates") or {}).items():
                c.date(date, "rate date")
                for cur, rate in (table or {}).items() if isinstance(table, dict) else []:
                    if not re.match(r"^[A-Z]{3}$", str(cur)) or not isinstance(rate, (int, float)) \
                            or isinstance(rate, bool) or not 0 < rate < 100000:
                        c.fail("%s: %r is not a currency code with a positive rate" % (date, cur))
    path = os.path.join(DATA, "reports_index.json")
    if os.path.exists(path):
        c.where = wa.droot_path("data/reports_index.json")
        idx = load(c, path)
        for a in (idx.get("articles") or []) if isinstance(idx, dict) else []:
            if not isinstance(a, dict) or not re.match(r"^[A-Za-z0-9._-]{1,150}$", str(a.get("slug"))):
                c.fail("an article has no plain slug")
                continue
            c.text(a.get("title"), "article %s title" % a["slug"])
            c.date(a.get("date"), "article %s date" % a["slug"], required=False)
            if not str(a.get("url", "")).startswith("https://worldathletics.org/") and \
                    not str(a.get("url", "")).startswith("https://www.worldathletics.org/"):
                c.fail("article %s: url is not a World Athletics page" % a["slug"])
    check_press(c)
    check_browser_reports(c)
    path = os.path.join(DATA, "integrity", "aiu.json")
    if os.path.exists(path):
        aiu = load(c, path)
        if isinstance(aiu, dict):
            c.date(aiu.get("fetched"), "fetched")
            tables = {"firstInstance": ("respondent", "nat", "outcome", "status"),
                      "pendingAppeals": ("appellant", "respondent", "nat", "status"),
                      "appealDecisions": ("appellant", "respondent", "nat", "outcome"),
                      "news": ("title",)}
            for table, fields in tables.items():
                rows = aiu.get(table)
                if not isinstance(rows, list):
                    c.fail("%s must be a list" % table)
                    continue
                for row in rows:
                    if not isinstance(row, dict):
                        c.fail("%s: a row is not an object" % table)
                        continue
                    c.date(row.get("date"), "%s date" % table)
                    for f in fields:
                        c.text(row.get(f), "%s %s" % (table, f))
                    for u in row.get("links") or []:
                        c.url(u, "%s link" % table)
                    if row.get("link") is not None:
                        c.url(row["link"], "%s link" % table)
            for m in aiu.get("matches") or []:
                if not isinstance(m, dict) or m.get("table") not in tables or not isinstance(m.get("index"), int):
                    c.fail("a match does not name a table row")
                    continue
                c.digits(m.get("athleteId"), "match athleteId")
                for name in m.get("decisionText") or []:
                    if not re.match(r"^[A-Za-z0-9._-]{1,200}\.txt$", str(name)):
                        c.fail("decision text name is not a plain file name: %r" % (name,))
    path = os.path.join(DATA, "integrity", "decision_files.json")
    if os.path.exists(path):
        names = load(c, path)
        for u, n in (names or {}).items() if isinstance(names, dict) else []:
            c.url(u, "decision link")
            if not re.match(r"^[A-Za-z0-9._-]{1,200}\.txt$", str(n)):
                c.fail("decision text name is not a plain file name: %r" % (n,))
    for path in sorted(glob.glob(os.path.join(DATA, "integrity", "decisions", "*"))):
        c.where = wa.droot_path("data/integrity/decisions/") + os.path.basename(path)
        if not re.match(r"^[A-Za-z0-9._-]{1,200}\.txt$", os.path.basename(path)):
            c.fail("unexpected file name")
        elif os.path.getsize(path) > 3000000:
            c.fail("larger than 3 MB")
    for path, cal in json_files(c, "calendar", "*.json"):
        name = os.path.basename(path)
        if not re.match(r"^\d{4}\.json$", name) or str(cal.get("season")) != name[:-5]:
            c.fail("season does not match the file name")
        races = cal.get("races")
        if not isinstance(races, list):
            c.fail("races must be a list")
            continue
        seen = set()
        for r in races:
            if not isinstance(r, dict) or not isinstance(r.get("id"), int) or isinstance(r.get("id"), bool):
                c.fail("a race has no numeric id")
                continue
            if r["id"] in seen:
                c.fail("race %s is listed twice" % r["id"])
            seen.add(r["id"])
            c.text(r.get("name"), "race %s name" % r["id"], required=True)
            c.date(r.get("startDate"), "race %s startDate" % r["id"])
            c.date(r.get("endDate"), "race %s endDate" % r["id"])
            if not str(r.get("startDate", "")).startswith(name[:4]):
                c.fail("race %s starts outside the season (%s)" % (r["id"], r.get("startDate")))
            if str(r.get("endDate", "")) < str(r.get("startDate", "")):
                c.fail("race %s ends before it starts" % r["id"])
            c.text(r.get("tier"), "race %s tier" % r["id"], required=True)
            if not isinstance(r.get("distance"), str) or not re.match(r"^[a-z0-9-]{1,20}$", r["distance"]):
                c.fail("race %s distance is not a plain code: %r" % (r["id"], r.get("distance")))
        for w in cal.get("watch") or []:
            if not isinstance(w, dict) or not isinstance(w.get("id"), int) or isinstance(w.get("id"), bool):
                c.fail("a watched event has no numeric id")
                continue
            c.text(w.get("name"), "watched event %s name" % w["id"], required=True)
            c.date(w.get("startDate"), "watched event %s startDate" % w["id"])
            c.text(w.get("check"), "watched event %s check" % w["id"], required=True)
    for path, res in json_files(c, "results", "*.json"):
        if not re.match(r"^\d{1,12}\.json$", os.path.basename(path)) or str(res.get("id")) != os.path.basename(path)[:-5]:
            c.fail("id does not match the file name")
        c.url(res.get("source"), "source", required=True)
        md = res.get("missingDays")
        if md is not None and (not isinstance(md, list) or not md):
            c.fail("missingDays must be a non-empty list of the days not read yet")
        for d in md if isinstance(md, list) else []:
            c.text(d, "missing day")
        for ev in res.get("events") or []:
            if not isinstance(ev, dict) or ev.get("gender") not in ("W", "M", "X"):
                c.fail("an event has no valid gender")
                continue
            seen = set()
            for row in ev.get("results") or []:
                if row.get("athleteId") is not None:
                    c.digits(row["athleteId"], "athleteId of %r" % (row.get("name"),))
                # one athlete, one row: a repeat means two lists of the same race were merged
                who = row.get("athleteId") or (row.get("name"), row.get("mark"))
                if who in seen:
                    c.fail("%s lists %r twice" % (ev.get("event"), row.get("name")))
                seen.add(who)
    for path, top in json_files(c, "toplists", "*", "*.json"):
        c.url(top.get("source"), "source", required=True)
        if top.get("action") is not None and not re.match(r"^[0-9a-f]{40,48}$", str(top["action"])):
            c.fail("action is not a server action id")
        for e in top.get("excluded") or []:
            if not isinstance(e, dict) or not isinstance(e.get("results"), int):
                c.fail("excluded must list venue_date and a number of results")
        for row in top.get("rows") or []:
            if row.get("athleteId") is not None:
                c.digits(row["athleteId"], "athleteId of %r" % (row.get("name"),))
    for path, prof in json_files(c, "athletes", "*.json"):
        name = os.path.basename(path)
        if not re.match(r"^[1-9]\d{0,11}\.json$", name) or str(prof.get("id")) != name[:-5]:
            c.fail("id does not match the file name, or has a leading zero")
        c.url(prof.get("source"), "source", required=True)
        rep = prof.get("representative")
        if rep is not None:
            # privacy: only the name, country and business website of a representative are kept
            if not isinstance(rep, dict) or not set(rep) <= set(("name", "country", "website")):
                c.fail("representative holds more than name, country and website")
        if re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", json.dumps(prof)):
            c.fail("contains an e-mail address")


PRESS_ACCESS = ("feed", "page", "blocked")
PRESS_KINDS = ("specialist", "national", "federation", "organiser", "agency")
PRESS_MATCH = ("names", "running", "all")
LANGUAGE = re.compile(r"^[a-z]{2}$")
ISO_WEEK = re.compile(r"^\d{4}-W\d{2}$")


BROWSER_RACE_STATUS = ("new", "updated", "unchanged", "held without followed events", "no results yet",
                       "not collected", "could not be read", "incomplete", "refused")
BROWSER_LIST_STATUS = ("updated", "unchanged", "too early", "not read", "not collected", "refused")


def check_browser_reports(c):
    """The weekly report of the browser run (scripts/browser_fetch.py):
    data/browser_fetch/<ISO week>.json. Plain text and known values only."""
    folder = os.path.join(DATA, "browser_fetch")
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        path = os.path.join(folder, name)
        if not re.match(r"^\d{4}-W\d{2}\.json$", name):
            c.where = wa.rel(path)
            c.fail("not a weekly report name (YYYY-Www.json)")
            continue
        r = load(c, path)
        if not isinstance(r, dict):
            c.fail("is not a report object")
            continue
        if r.get("week") != name[:-5] or r.get("discipline") != wa.DISCIPLINE:
            c.fail("week or discipline does not match the file")
        c.date(r.get("date"), "date")
        if not isinstance(r.get("committed"), bool):
            c.fail("committed must be true or false")
        c.text(r.get("note"), "note")
        rq = r.get("requests") if isinstance(r.get("requests"), dict) else {}
        for k in ("made", "cap", "rounds", "roundCap", "notRequested"):
            if not isinstance(rq.get(k), int) or isinstance(rq.get(k), bool) or rq.get(k) < 0:
                c.fail("requests.%s must be a whole number" % k)
        c.text(rq.get("stopped"), "requests.stopped")
        cal = r.get("calendar") if isinstance(r.get("calendar"), dict) else {}
        c.choice(cal.get("status"), ("updated", "not updated"), "calendar.status")
        res = r.get("results") if isinstance(r.get("results"), dict) else {}
        races = res.get("races") if isinstance(res.get("races"), list) else []
        if not isinstance(res.get("races"), list):
            c.fail("results.races must be a list")
        for race in races:
            if not isinstance(race, dict):
                c.fail("a race entry is not an object")
                continue
            c.digits(race.get("id"), "race id")
            c.text(race.get("name"), "race %s name" % race.get("id"), required=True)
            c.date(race.get("endDate"), "race %s endDate" % race.get("id"))
            c.choice(race.get("status"), BROWSER_RACE_STATUS, "race %s status" % race.get("id"))
            c.text(race.get("detail"), "race %s detail" % race.get("id"))
        for x in r.get("toplists") if isinstance(r.get("toplists"), list) else []:
            if not isinstance(x, dict):
                c.fail("a top-list entry is not an object")
                continue
            c.choice(x.get("status"), BROWSER_LIST_STATUS, "top list %s %s status" % (x.get("distance"), x.get("gender")))


def check_press(c):
    """The press register (config/press_sources.json, edited by hand) and the press index
    the press reader writes from it (data/press_index.json: untrusted feed text)."""
    reg_path = os.path.join(wa.DCONFIG, "press_sources.json")
    ids = set()
    if os.path.exists(reg_path):
        c.where = wa.rel(reg_path)
        reg = load(c, reg_path)
        sources = reg.get("sources") if isinstance(reg, dict) else None
        if not isinstance(sources, list) or not sources:
            c.fail("sources must be a non-empty list")
            sources = []
        for s in sources:
            if not isinstance(s, dict) or not re.match(r"^[a-z0-9_]{2,40}$", str(s.get("id"))):
                c.fail("a source has no plain id (lower case, digits, _)")
                continue
            if s["id"] in ids:
                c.fail("source %s is listed twice" % s["id"])
            ids.add(s["id"])
            c.text(s.get("name"), "source %s name" % s["id"], required=True)
            if s.get("access") not in PRESS_ACCESS:
                c.fail("source %s: access must be one of %s" % (s["id"], ", ".join(PRESS_ACCESS)))
            if s.get("kind") not in PRESS_KINDS:
                c.fail("source %s: kind must be one of %s" % (s["id"], ", ".join(PRESS_KINDS)))
            if s.get("grade") not in RELIABILITY:
                c.fail("source %s: grade must be one of %s" % (s["id"], ", ".join(RELIABILITY)))
            if not LANGUAGE.match(str(s.get("language"))):
                c.fail("source %s: language must be a two-letter code" % s["id"])
            c.url(s.get("url"), "source %s url" % s["id"], required=True)
            if s.get("access") == "feed":
                c.url(s.get("feed"), "source %s feed" % s["id"], required=True)
                if s.get("match") not in PRESS_MATCH:
                    c.fail("source %s: match must be one of %s" % (s["id"], ", ".join(PRESS_MATCH)))
        for lang, words in ((reg.get("keywords") or {}) if isinstance(reg, dict) else {}).items():
            if not LANGUAGE.match(lang) or not isinstance(words, list) or not all(isinstance(w, str) and w for w in words):
                c.fail("keywords: %r must be a two-letter language with a list of words" % lang)
        aliases = reg.get("race_aliases", {}) if isinstance(reg, dict) else {}
        if not isinstance(aliases, dict) or not all(
                isinstance(v, list) and v and all(isinstance(x, str) and x.strip() for x in v) for v in aliases.values()):
            c.fail("race_aliases must be an object: city -> list of its other names")
        generic = reg.get("generic_names", []) if isinstance(reg, dict) else []
        if not isinstance(generic, list) or not all(isinstance(x, str) and x.strip() for x in generic):
            c.fail("generic_names must be a list of race names")
        ordinary = reg.get("word_cities", {}) if isinstance(reg, dict) else {}
        if not isinstance(ordinary, dict) or not all(
                isinstance(v, list) and v and all(LANGUAGE.match(str(x)) for x in v) for v in ordinary.values()):
            c.fail("word_cities must be an object: city -> list of two-letter languages")
        translate = reg.get("translate", []) if isinstance(reg, dict) else []
        if not isinstance(translate, list) or not all(LANGUAGE.match(str(x)) for x in translate):
            c.fail("translate must be a list of two-letter languages")
    known_urls = set()
    path = os.path.join(DATA, "press_index.json")
    if os.path.exists(path):
        c.where = wa.droot_path("data/press_index.json")
        known_urls |= check_press_items(c, load(c, path), ids)
    for path in sorted(glob.glob(os.path.join(DATA, "press", "*.json"))):
        c.where = wa.rel(path)
        name = os.path.basename(path)[:-5]
        if not ISO_WEEK.match(name):
            c.fail("a press review file is named by its ISO week, like 2026-W52.json")
        snap = load(c, path)
        if isinstance(snap, dict) and snap.get("week") != name:
            c.fail("week %r does not match the file name" % snap.get("week"))
        # past reviews are kept for good: a source since removed from the register is fine
        known_urls |= check_press_items(c, snap, set())
    path = os.path.join(DATA, "press_translations.json")
    if os.path.exists(path):
        c.where = wa.droot_path("data/press_translations.json")
        tr = load(c, path)
        titles = tr.get("titles") if isinstance(tr, dict) else None
        if not isinstance(titles, dict):
            c.fail("titles must be an object: item url -> translation")
            titles = {}
        for url, t in titles.items():
            label = "translation of %s" % url[:80]
            if not URL.match(url):
                c.fail("%s: the key must be a plain http(s) url" % label)
            elif url not in known_urls:
                c.fail("%s: no press item has this url" % label)
            if not isinstance(t, dict):
                c.fail("%s must be an object" % label)
                continue
            c.text(t.get("en"), label + " (en)", required=True)
            en = t.get("en") if isinstance(t.get("en"), str) else ""
            if MARKUP.search(en):
                c.fail("%s: contains HTML markup" % label)
            if len(en) > 300:
                c.fail("%s: longer than 300 characters" % label)
            if not LANGUAGE.match(str(t.get("language"))):
                c.fail("%s: language must be a two-letter code" % label)
            c.date(t.get("translated"), label + " date")
        skipped = tr.get("skipped", {}) if isinstance(tr, dict) else {}
        if not isinstance(skipped, dict):
            c.fail("skipped must be an object: item url -> reason")
            skipped = {}
        for url, why in skipped.items():
            if url not in known_urls:
                c.fail("skipped %s: no press item has this url" % url[:80])
            c.text(why, "reason for skipping %s" % url[:80], required=True)
            if isinstance(why, str) and (MARKUP.search(why) or len(why) > 300):
                c.fail("reason for skipping %s: markup or longer than 300 characters" % url[:80])


def check_press_items(c, idx, ids):
    """The items of the press index or of a weekly press review; returns their urls."""
    urls = set()
    for item in (idx.get("items") or []) if isinstance(idx, dict) else []:
        if not isinstance(item, dict) or not URL.match(str(item.get("url"))):
            c.fail("an item has no plain http(s) url")
            continue
        urls.add(item["url"])
        label = "item %s" % item["url"][:80]
        if ids and item.get("source") not in ids:
            c.fail("%s: source %r is not in the register" % (label, item.get("source")))
        c.text(item.get("title"), label + " title", required=True)
        c.text(item.get("summary"), label + " summary")
        if MARKUP.search((item.get("title") or "") + " " + (item.get("summary") or "")):
            c.fail("%s: contains HTML markup" % label)
        c.date(item.get("date"), label + " date")
        for a in item.get("athletes") or []:
            c.digits(str((a or {}).get("id")), label + " athlete id")
        for r in item.get("races") or []:
            if not isinstance(r, int) or isinstance(r, bool):
                c.fail("%s: race ids must be numbers" % label)
        c.date(item.get("firstSeen"), label + " firstSeen", required=False)
    return urls


def check_links(c):
    """Researched files must point at races and athletes that exist in the fetched data."""
    race_ids, athlete_ids = set(), set()
    for path in glob.glob(os.path.join(DATA, "calendar", "*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                race_ids.update(str(r.get("id")) for r in json.load(f).get("races", []) if isinstance(r, dict))
        except (ValueError, OSError):
            pass
    for path in glob.glob(os.path.join(DATA, "athletes", "*.json")):
        athlete_ids.add(os.path.basename(path)[:-5])
    for folder in ("reports", "entries"):
        for path in glob.glob(os.path.join(DATA, folder, "*.json")):
            if os.path.basename(path)[:-5] not in race_ids:
                c.where = wa.rel(path)
                c.fail("no race with this id in any calendar")
    path = os.path.join(wa.DCONFIG, "prize_money.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                prize = json.load(f)
        except (ValueError, OSError):
            prize = {}
        c.where = wa.droot_path("config/prize_money.json")
        for section in ("races", "searched"):
            for rid in (prize.get(section) or {}) if isinstance(prize, dict) else {}:
                if str(rid) not in race_ids:
                    c.fail("%s: race %s is not in any calendar" % (section, rid))
    path = os.path.join(DATA, "reports_searched.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                searched = json.load(f).get("races") or {}
        except (ValueError, OSError, AttributeError):
            searched = {}
        c.where = wa.droot_path("data/reports_searched.json")
        for rid in searched:
            if str(rid) not in race_ids:
                c.fail("race %s is not in any calendar" % rid)
    for path in glob.glob(os.path.join(DATA, "news", "*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                items = json.load(f).get("items") or []
        except (ValueError, OSError, AttributeError):
            items = []
        c.where = wa.droot_path("data/news/") + os.path.basename(path)
        for it in items:
            for rid in (it.get("races") or []) if isinstance(it, dict) else []:
                if str(rid) not in race_ids:
                    c.fail("item %r: race %s is not in any calendar" % (it.get("headline"), rid))
    for path in glob.glob(os.path.join(DATA, "team", "*.json")):
        if os.path.basename(path)[:-5] not in athlete_ids:
            c.where = wa.rel(path)
            c.fail("no athlete profile with this id")


def check_focus(c):
    """data/focus/<season>.json: the yearly lists of athletes in focus. A closed list
    must never change again."""
    import subprocess
    for path in sorted(glob.glob(os.path.join(DATA, "focus", "*"))):
        name = os.path.basename(path)
        c.where = wa.rel(path)
        if not re.match(r"^\d{4}\.json$", name):
            c.fail("unexpected file name (expected e.g. 2026.json)")
            continue
        doc = load(c, path)
        if not isinstance(doc, dict):
            continue
        if str(doc.get("season")) != name[:-5]:
            c.fail("season does not match the file name")
        if not isinstance(doc.get("closed"), bool):
            c.fail("closed must be true or false")
        athletes = doc.get("athletes")
        if not isinstance(athletes, dict):
            c.fail("athletes must be an object")
            continue
        for aid, e in athletes.items():
            if not re.match(r"^[1-9]\d{0,11}$", aid):
                c.fail("athlete id %r is not a number without leading zero" % aid)
            if not isinstance(e, dict) or not isinstance(e.get("reasons"), list) or not e["reasons"]:
                c.fail("athlete %s has no reasons" % aid)
                continue
            for r in e["reasons"] + (e.get("finalReasons") or []):
                if not isinstance(r, dict) or r.get("kind") not in ("race", "toplist"):
                    c.fail("athlete %s has a reason of unknown kind" % aid)
                elif r["kind"] == "race" and not isinstance(r.get("raceId"), int):
                    c.fail("athlete %s has a race reason without a race id" % aid)
        if doc.get("closed"):
            final = doc.get("final")
            if not isinstance(final, list) or not set(final) <= set(athletes):
                c.fail("a closed list needs a final list drawn from its athletes")
            rel = wa.rel(path)
            try:
                old = subprocess.run(["git", "show", "HEAD:" + rel], cwd=ROOT, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE)
            except OSError:
                continue  # no git here: cannot compare
            if old.returncode == 0:
                try:
                    before = json.loads(old.stdout.decode("utf-8"))
                except ValueError:
                    before = None
                if isinstance(before, dict) and before.get("closed") and before != doc:
                    c.fail("this list was closed and must not change")


# ---------------------------------------------------------------- integrity decisions
def calendar_races():
    out = {}
    for path in glob.glob(os.path.join(DATA, "calendar", "*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                for r in json.load(f).get("races", []):
                    if isinstance(r, dict):
                        out[str(r.get("id"))] = r
        except (ValueError, OSError):
            pass
    return out


def check_integrity(c):
    """data/integrity/cases.json: doping and integrity decisions that annul results we hold.
    A result is never deleted: the build strikes it through. A line that World Athletics
    has already removed may be restored here, but only with a dated source."""
    path = os.path.join(DATA, "integrity", "cases.json")
    if not os.path.exists(path):
        return
    data = load(c, path)
    if not isinstance(data, dict):
        return
    cases = data.get("cases")
    if not isinstance(cases, list):
        c.fail("cases must be a list")
        return
    races = calendar_races()
    before = head_json(wa.droot_path("data/integrity/cases.json"))
    if isinstance(before, dict):
        # a case is never deleted, and its history is only added to
        now_by = dict(((str(x.get("athleteId")), x.get("decisionDate")), x) for x in cases if isinstance(x, dict))
        for old in before.get("cases") or []:
            if not isinstance(old, dict):
                continue
            new = now_by.get((str(old.get("athleteId")), old.get("decisionDate")))
            if new is None:
                c.fail("case %r of %s was in the last commit and has been removed" % (old.get("name"), old.get("decisionDate")))
            elif (new.get("history") or [])[:len(old.get("history") or [])] != (old.get("history") or []):
                c.fail("case %r: its committed history was changed (history is append-only)" % (old.get("name"),))
    for r in data.get("notSame") or []:
        if not isinstance(r, dict):
            c.fail("notSame: an entry is not an object")
            continue
        c.digits(r.get("athleteId"), "notSame athleteId")
        c.text(r.get("name"), "notSame name", required=True)
        c.date(r.get("decisionDate"), "notSame decisionDate")
        c.text(r.get("reason"), "notSame reason", required=True)
        c.date(r.get("checked"), "notSame checked")
    seen = set()
    for case in cases:
        if not isinstance(case, dict):
            c.fail("a case is not an object")
            continue
        what = "case %r" % (case.get("name"),)
        c.digits(case.get("athleteId"), "%s athleteId" % what)
        c.text(case.get("name"), "%s name" % what, required=True)
        c.text(case.get("nat"), "%s nat" % what, required=True)
        c.choice(case.get("body"), ("AIU", "CAS", "national"), "%s body" % what)
        key = (str(case.get("athleteId")), case.get("decisionDate"))
        if key in seen:
            c.fail("%s is listed twice" % what)
        seen.add(key)
        for f in ("decisionDate", "recorded", "updated", "checked"):
            c.date(case.get(f), "%s %s" % (what, f))
        status = case.get("status")
        c.choice(status, FINAL_STATUSES + OPEN_STATUSES, "%s status" % what)
        if not isinstance(case.get("final"), bool):
            c.fail("%s final must be true or false" % what)
        elif case["final"] != (status in FINAL_STATUSES):
            c.fail("%s final (%s) does not agree with status %r" % (what, case["final"], status))
        c.text(case.get("violation"), "%s violation" % what, required=True)
        c.text(case.get("summary"), "%s summary" % what, required=True)
        for f in ("decision", "press"):
            u = case.get(f)
            c.url(u, "%s %s" % (what, f), required=(f == "decision"))
            if isinstance(u, str) and not DECISION_URL.match(u):
                c.fail("%s %s must be on athleticsintegrity.org (or its SharePoint) or tas-cas.org" % (what, f))
        ban = case.get("ban")
        if not isinstance(ban, dict):
            c.fail("%s ban must be an object" % what)
        else:
            c.date(ban.get("from"), "%s ban from" % what)
            c.date(ban.get("until"), "%s ban until" % what, required=False)
            y = ban.get("years")
            if y is not None and (not isinstance(y, (int, float)) or isinstance(y, bool) or not 0 <= y <= 99):
                c.fail("%s ban years must be a number of years (99 for life)" % what)
            if y is None and ban.get("until") is None:
                c.fail("%s ban needs years or until" % what)
        dq = case.get("dq")
        if not isinstance(dq, dict):
            c.fail("%s dq must be an object" % what)
            dq = {}
        else:
            c.date(dq.get("from"), "%s dq from" % what)
            c.date(dq.get("until"), "%s dq until" % what, required=False)
            if dq.get("until") and str(dq["until"]) < str(dq.get("from")):
                c.fail("%s dq ends before it starts" % what)
        if case.get("lifted") is not None and not isinstance(case["lifted"], bool):
            c.fail("%s lifted must be true or false" % what)
        appeal = case.get("appeal")
        if appeal is not None:
            if not isinstance(appeal, dict):
                c.fail("%s appeal must be an object or null" % what)
            else:
                c.date(appeal.get("filed"), "%s appeal filed" % what, required=False)
                c.text(appeal.get("appellant"), "%s appeal appellant" % what, required=True)
                c.text(appeal.get("status"), "%s appeal status" % what, required=True)
                c.date(appeal.get("decided"), "%s appeal decided" % what, required=False)
                c.text(appeal.get("outcome"), "%s appeal outcome" % what)
                c.url(appeal.get("link"), "%s appeal link" % what)
                if appeal.get("decided") and not appeal.get("outcome"):
                    c.fail("%s a decided appeal needs its outcome" % what)
        for h in case.get("history") or []:
            if not isinstance(h, dict):
                c.fail("%s history entry is not an object" % what)
                continue
            c.date(h.get("date"), "%s history date" % what)
            c.text(h.get("change"), "%s history change" % what, required=True)
            c.url(h.get("link"), "%s history link" % what)
        for r in case.get("restored") or []:
            if not isinstance(r, dict):
                c.fail("%s restored line is not an object" % what)
                continue
            rid = str(r.get("raceId"))
            race = races.get(rid)
            if race is None:
                c.fail("%s restored race %s is not in any calendar" % (what, rid))
                continue
            c.text(r.get("event"), "%s restored event" % what, required=True)
            c.digits(r.get("place"), "%s restored place" % what)
            c.text(r.get("mark"), "%s restored mark" % what, required=True)
            c.url(r.get("source"), "%s restored source (a restored line must name its source)" % what, required=True)
            start = str(race.get("startDate", ""))
            if dq.get("from") and (start < str(dq["from"]) or (dq.get("until") and start > str(dq["until"]))):
                c.fail("%s restored race %s (%s) is outside the dq period" % (what, rid, start))
            res_path = os.path.join(DATA, "results", rid + ".json")
            if os.path.exists(res_path):
                try:
                    with open(res_path, encoding="utf-8") as f:
                        res = json.load(f)
                except (ValueError, OSError):
                    res = {}
                events = [e for e in res.get("events", []) if e.get("event") == r.get("event")]
                if not events:
                    c.fail("%s restored event %r is not in race %s" % (what, r.get("event"), rid))
                for e in events:
                    if any(str(x.get("athleteId")) == str(case.get("athleteId")) for x in e.get("results", [])):
                        c.fail("%s is still in race %s %s: strike it, do not restore it" % (what, rid, r.get("event")))


CHECKS = {
    "prize_money": check_prize_money,
    "agencies": check_agencies,
    "entries": check_entries,
    "reports": check_reports,
    "team": check_team,
    "news": check_news,
    "newsletters": check_newsletters,
    "fetched": check_fetched,
    "press": check_press,         # also part of "fetched"; on its own for the press stage
    "links": check_links,
    "focus": check_focus,
    "integrity": check_integrity,
}
ORDER = ("fetched", "focus", "integrity", "prize_money", "agencies", "entries", "reports", "team", "news", "newsletters",
         "links")


LAST_WARNINGS = []  # the warnings of the latest check() run


def check(kinds=None):
    """Run the named checks (all of them by default) and return the list of problems.
    Warnings, which never fail a check, are left in LAST_WARNINGS."""
    c = Checker()
    for kind in (kinds or ORDER):
        CHECKS[kind](c)
    LAST_WARNINGS[:] = c.warnings
    return c.errors


def main():
    kinds = [a for a in sys.argv[1:] if not a.startswith("-")]
    unknown = [k for k in kinds if k not in CHECKS]
    if unknown:
        sys.exit("Unknown check: %s (available: %s)" % (", ".join(unknown), ", ".join(ORDER)))
    errors = check(kinds or None)
    if LAST_WARNINGS:
        sys.stdout.buffer.write(("Warnings (%d), not errors:\n  " % len(LAST_WARNINGS) + "\n  ".join(LAST_WARNINGS) + "\n").encode("utf-8", "replace"))
    if errors:
        sys.stdout.buffer.write(("Validation failed (%d):\n  " % len(errors) + "\n  ".join(errors) + "\n").encode("utf-8", "replace"))
        sys.exit(1)
    print("Valid: %s." % (", ".join(kinds) if kinds else "all checks passed"))


if __name__ == "__main__":
    main()
