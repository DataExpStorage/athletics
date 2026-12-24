"""Shared helpers for reading data from the World Athletics website.

Everything that knows how the WA pages are built lives here, so a change on
their side needs fixing in one place only. Standard library only.
"""
import datetime
import hashlib
import html as htmllib
import http.cookiejar
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://www.worldathletics.org"
DAPI = "https://dapi.worldathletics.org/v2/content/en-gb"  # the site's content API (articles)
USER_AGENT = "Mozilla/5.0 (compatible; personal-athletics-tracker)"
MIN_INTERVAL = 1.0  # seconds between requests

_last_request = [0.0]
# The site sets cookies while redirecting; without them some requests loop between redirects.
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


class Refused(RuntimeError):
    """The site asked us to stop (rate limit or bot check)."""


# Since 22 Dec 2026 the site may answer an automated request with status 200 and a small
# "Challenge Validation" page (a bot check a browser has to solve) instead of the page.
# That is a refusal, like a 403 or 429: it is never cached, retried or worked around.
CHALLENGE_RE = re.compile(r"<title>\s*Challenge Validation\s*</title>", re.I)


def is_challenge(text):
    """Whether a WA answer is the site's bot-check page rather than the page asked for."""
    return bool(CHALLENGE_RE.search(text[:4000]))


def challenge_refusal(url):
    return Refused("World Athletics declined the request with a bot check (Challenge Validation page) for %s" % url)


# Browser mode (ATHLETICS_WA_SOURCE=browser, set by scripts/browser_fetch.py): since the bot
# check, World Athletics pages are read in the owner's Chrome by scripts/browser/collect.js
# and imported into a local store. In this mode fetch() and post_action() never use the
# network: they answer from the store, and a request not in it is noted in wanted.json
# for the next browser round and raises NeedBrowser.
WA_SOURCE = os.environ.get("ATHLETICS_WA_SOURCE", "web")


class NeedBrowser(RuntimeError):
    """Browser mode: this request has not been collected in the browser (yet)."""


def request_key(method, url, action=None, body=None):
    """The store's key of one request (collect.js returns it with the answer)."""
    return hashlib.sha1(json.dumps([method, url, action, body]).encode("utf-8")).hexdigest()


def browser_dir():
    return os.path.join(CACHE, "browser")


def _browser_answer(method, url, action=None, body=None):
    """(status, text) of a request collected in the browser, or NeedBrowser."""
    key = request_key(method, url, action, body)
    path = os.path.join(browser_dir(), "store", key + ".json")
    answer = load_json(path)
    if answer is not None:
        if is_challenge(answer.get("text") or ""):
            raise challenge_refusal(url)
        return answer.get("status"), answer.get("text") or ""
    wanted_file = os.path.join(browser_dir(), "wanted.json")
    wanted = load_json(wanted_file, [])
    if key not in [w["key"] for w in wanted]:
        wanted.append({"key": key, "method": method, "url": url, "action": action, "body": body})
        save_json(wanted_file, wanted)
    raise NeedBrowser("not collected in the browser yet: %s %s" % (method, url))


def _browser_fetch(url, cache_file):
    status, text = _browser_answer("GET", url)
    if status == 404:
        raise RuntimeError("Could not fetch %s: page not found (404)" % url)
    if status != 200 or not text.strip():
        raise Refused("World Athletics declined the request (status %s) for %s" % (status, url))
    with open(cache_file, "w", encoding="utf-8") as f:  # e.g. page scripts, kept for 30 days
        f.write(text)
    return text


def fetch(path, max_age_hours=0):
    """Return the text of a WA page. Uses the on-disk cache when fresh enough."""
    url = path if path.startswith("http") else BASE + path
    os.makedirs(CACHE, exist_ok=True)
    cache_file = os.path.join(CACHE, hashlib.sha1(url.encode()).hexdigest() + ".html")
    if max_age_hours and os.path.exists(cache_file):
        age = (time.time() - os.path.getmtime(cache_file)) / 3600.0
        if age < max_age_hours:
            with open(cache_file, encoding="utf-8") as f:
                text = f.read()
            if not is_challenge(text):  # a check page cached by an older version is not used
                return text
    if WA_SOURCE == "browser":
        return _browser_fetch(url, cache_file)
    last_error = None
    for attempt in range(4):
        wait = MIN_INTERVAL - (time.time() - _last_request[0])
        if wait > 0:
            time.sleep(wait)
        _last_request[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with _opener.open(req, timeout=60) as resp:
                status = resp.getcode()
                text = resp.read().decode("utf-8", errors="replace")
            if status != 200 or not text.strip():
                # The site answers 202 with an empty page when it wants automated
                # requests to stop. Respect that: no retry, the caller ends the run.
                raise Refused("World Athletics declined the request (status %s) for %s" % (status, url))
            if is_challenge(text):
                raise challenge_refusal(url)
            with open(cache_file, "w", encoding="utf-8") as f:
                f.write(text)
            return text
        except Refused:
            raise
        except urllib.error.HTTPError as e:
            last_error = e
            if e.code in (403, 429):
                raise Refused("World Athletics declined the request (status %s) for %s" % (e.code, url))
            if e.code == 404:
                break
        except Exception as e:  # network hiccup: retry
            last_error = e
        time.sleep(3 * (attempt + 1))
    raise RuntimeError("Could not fetch %s: %s" % (url, last_error))


class ActionGone(RuntimeError):
    """A Next.js server action id the site no longer knows (it answers 404 after a deploy)."""


def post_action(path, action_id, args):
    """Call one of the site's Next.js server actions (the way its pages load filtered data
    in the browser) and return the action's result: the JSON on the stream's "1:" line.
    Same politeness and refusal rules as fetch(); never cached."""
    url = path if path.startswith("http") else BASE + path
    if WA_SOURCE == "browser":
        status, text = _browser_answer("POST", url, action_id, json.dumps(args))
        if status == 404:
            raise ActionGone("server action %s is unknown to the site (redeployed?)" % action_id)
        if status != 200 or not text.strip():
            raise Refused("World Athletics declined the request (status %s) for %s" % (status, url))
        for line in text.splitlines():
            if line.startswith("1:"):
                return json.loads(line[2:])
        raise RuntimeError("the action's answer has no result line (site changed?)")
    body = json.dumps(args).encode("utf-8")
    last_error = None
    for attempt in range(4):
        wait = MIN_INTERVAL - (time.time() - _last_request[0])
        if wait > 0:
            time.sleep(wait)
        _last_request[0] = time.time()
        try:
            req = urllib.request.Request(url, data=body, headers={
                "User-Agent": USER_AGENT, "Accept": "text/x-component",
                "Content-Type": "text/plain;charset=UTF-8", "Next-Action": action_id})
            with _opener.open(req, timeout=60) as resp:
                status = resp.getcode()
                text = resp.read().decode("utf-8", errors="replace")
            if status != 200 or not text.strip():
                raise Refused("World Athletics declined the request (status %s) for %s" % (status, url))
            if is_challenge(text):
                raise challenge_refusal(url)
            for line in text.splitlines():
                if line.startswith("1:"):
                    return json.loads(line[2:])
            raise RuntimeError("the action's answer has no result line (site changed?)")
        except Refused:
            raise
        except urllib.error.HTTPError as e:
            last_error = e
            if e.code in (403, 429):
                raise Refused("World Athletics declined the request (status %s) for %s" % (e.code, url))
            if e.code == 404:
                raise ActionGone("server action %s is unknown to the site (redeployed?)" % action_id)
        except Exception as e:  # network hiccup or a passing 502: retry
            last_error = e
        time.sleep(3 * (attempt + 1))
    raise RuntimeError("Could not call the action at %s: %s" % (url, last_error))


def fetch_json(path, max_age_hours=0):
    """Fetch a JSON endpoint of the site (or the content API) and parse it."""
    return json.loads(fetch(path, max_age_hours=max_age_hours))


def rsc_items(text):
    """The data a WA page carries for its components, as a list of parsed JSON values.

    Since the December 2026 redesign the pages are Next.js App Router pages: the data
    sits in the React Server Components stream, pushed in script chunks as
    self.__next_f.push([1,"..."]); joined, the stream is lines of the form <hex id>:<JSON>."""
    chunks = re.findall(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', text, re.S)
    if not chunks:
        raise RuntimeError("Page has no embedded data (site layout changed?)")
    stream = "".join(json.loads(c) for c in chunks)
    items = []
    for m in re.finditer(r"(?m)^[0-9a-f]+:([\[{].*)$", stream):
        try:
            items.append(json.loads(m.group(1)))
        except ValueError:
            pass
    return items


def _walk(obj):
    stack = [obj]
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            yield o
            stack.extend(reversed(list(o.values())))
        elif isinstance(o, list):
            stack.extend(reversed(o))


def rsc_find(text, key, items=None):
    """The value of the first object on the page that has `key` (None if there is none)."""
    for item in items if items is not None else rsc_items(text):
        for o in _walk(item):
            if key in o:
                return o[key]
    return None


def rsc_find_all(text, key, items=None):
    """Every object on the page that has `key`."""
    return [o for item in (items if items is not None else rsc_items(text)) for o in _walk(item) if key in o]


ACTION_RE = r'createServerReference\)\("([0-9a-f]{40,48})"[^)]{0,160}"%s"'


def find_action(page, action, max_age_hours=0):
    """The current id of a server action the page's scripts declare (it changes whenever
    the site is redeployed), as (id, script name); None when no script declares it."""
    names = sorted(set(re.findall(r'chunks/([A-Za-z0-9_.~-]+\.js)', fetch(page, max_age_hours=max_age_hours))))
    if not names:
        raise RuntimeError("the page %s names no scripts (site changed?)" % page)
    rx = re.compile(ACTION_RE % re.escape(action))
    for name in names:
        try:
            m = rx.search(fetch("/en/_next/static/chunks/" + name, max_age_hours=24 * 30))  # scripts never change
        except Refused:
            raise
        except RuntimeError:
            continue
        if m:
            return m.group(1), name
    return None


def rsc_texts(text):
    """The visible texts of a WA page in reading order (for data the page only renders,
    such as the athlete header and world ranking cards)."""
    chunks = re.findall(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', text, re.S)
    if not chunks:
        raise RuntimeError("Page has no embedded data (site layout changed?)")
    stream = "".join(json.loads(c) for c in chunks)
    lines = {}
    for m in re.finditer(r"(?m)^([0-9a-f]+):([\[{].*)$", stream):
        try:
            lines[m.group(1)] = json.loads(m.group(2))
        except ValueError:
            pass
    out = []

    def walk(o, depth, seen):
        if depth > 400:
            return
        if isinstance(o, str):
            ref = re.match(r"^\$L?([0-9a-f]+)$", o)
            if ref:
                if ref.group(1) in lines and ref.group(1) not in seen:
                    walk(lines[ref.group(1)], depth + 1, seen | {ref.group(1)})
            elif not o.startswith("$") and o.strip():
                out.append(o.strip())
        elif isinstance(o, bool) or o is None:
            return
        elif isinstance(o, (int, float)):
            out.append(str(o))
        elif isinstance(o, list):
            if len(o) == 4 and o[0] == "$" and isinstance(o[3], dict):
                walk(o[3].get("children"), depth + 1, seen)
            else:
                for x in o:
                    walk(x, depth + 1, seen)
        elif isinstance(o, dict):
            if "children" in o:
                walk(o["children"], depth + 1, seen)
            else:  # a wrapper (the stream's root): follow its trees, not its plain props
                for v in o.values():
                    if isinstance(v, list) or (isinstance(v, str) and re.match(r"^\$L?[0-9a-f]+$", v)):
                        walk(v, depth + 1, seen)

    referenced = set()
    for key, value in lines.items():
        referenced |= set(re.findall(r'"\$L?([0-9a-f]+)"', json.dumps(value))) - {key}
    for key, value in lines.items():  # start from the lines no other line points to
        if key not in referenced:
            walk(value, 0, {key})
    return out


def rsc_value(v):
    """React Server Components write undefined as the string '$undefined'."""
    return None if v == "$undefined" else v


def wa_date(iso):
    """'2014-10-12' -> '12 OCT 2014', the date format of the old WA pages kept in the data."""
    try:
        return datetime.datetime.strptime(iso[:10], "%Y-%m-%d").strftime("%d %b %Y").upper()
    except (TypeError, ValueError):
        return iso


def athlete_id(href_or_slug):
    """'/athletes/kenya/name-14989897', '/en/athletes/name-14989897/' or
    '/athletes/athlete=14758189' -> '14989897'.

    World Athletics writes the same number with a leading zero in some places
    ('...-014989897') and without it in others, so leading zeros are dropped: one
    athlete, one id."""
    if not href_or_slug:
        return None
    m = re.search(r"(\d{6,})\s*$", str(href_or_slug).strip().rstrip("/"))
    return (m.group(1).lstrip("0") or None) if m else None


def clean(fragment):
    """HTML fragment -> plain text."""
    text = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", htmllib.unescape(text)).strip()


def parse_date(text):
    """'06 DEC 2026' -> '2026-12-06' (returns the input if it does not parse)."""
    try:
        return datetime.datetime.strptime(text.strip().title(), "%d %b %Y").strftime("%Y-%m-%d")
    except (ValueError, AttributeError):
        return text


def mark_seconds(mark):
    """'2:06:01' -> 7561.0, '28:58' -> 1738.0. None when not a time."""
    if not mark:
        return None
    m = re.match(r"^(\d+(?::\d+){0,2})(\.\d+)?", mark.strip())
    if not m:
        return None
    total = 0
    for part in m.group(1).split(":"):
        total = total * 60 + int(part)
    return total + float(m.group(2) or 0)


def distance_from_name(name):
    """Best guess of a road distance from a race or event name."""
    n = name.lower()
    if re.search(r"half|medio mar|mitja|semi|21\b|bangsaen21|21k", n):
        return "half-marathon"
    if re.search(r"marath|marat", n):
        return "marathon"
    if re.search(r"\b10\s?k|10 kilomet", n):
        return "10km"
    if re.search(r"\b25\s?k", n):
        return "25km"
    if re.search(r"\b5\s?k|5 kilomet", n):
        return "5km"
    if re.search(r"mile", n):
        return "mile"
    return "other"


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=False)
        f.write("\n")


def _discipline_from_args():
    """'--discipline race-walking' (or '--discipline=race-walking') on the command line.
    It is taken out of sys.argv, so the scripts' own arguments are not disturbed."""
    argv = sys.argv
    for i, a in enumerate(argv):
        if a == "--discipline" and i + 1 < len(argv):
            name = argv[i + 1]
            del argv[i:i + 2]
            return name
        if a.startswith("--discipline="):
            del argv[i]
            return a.split("=", 1)[1]
    return None


# The discipline being worked on: --discipline on the command line, else the
# ATHLETICS_DISCIPLINE environment variable, else road running.
DISCIPLINE = _discipline_from_args() or os.environ.get("ATHLETICS_DISCIPLINE") or "road-running"
if not re.match(r"^[a-z0-9-]{1,40}$", DISCIPLINE):
    raise RuntimeError("Bad discipline name: %r" % DISCIPLINE)
os.environ["ATHLETICS_DISCIPLINE"] = DISCIPLINE  # scripts started from this one work on the same


def discipline_names():
    """Every discipline that has a settings file, road running first."""
    folder = os.path.join(ROOT, "config", "disciplines")
    names = sorted(n[:-5] for n in os.listdir(folder) if n.endswith(".json"))
    return sorted(names, key=lambda n: n != "road-running")


def settings_of(name):
    cfg = load_json(os.path.join(ROOT, "config", "disciplines", name + ".json"))
    if cfg is None:
        raise RuntimeError("No settings file config/disciplines/%s.json" % name)
    return cfg


def config():
    """Settings of the discipline being worked on (config/disciplines/<discipline>.json)."""
    return settings_of(DISCIPLINE)


def prize_on():
    """Whether the discipline follows prize money ("prize_money" in its settings): the one
    switch for the prize-money stage, the exchange rates and the site's prize pages."""
    return config().get("prize_money", True) is not False


def require(key):
    """A setting every discipline but road running must give (road running has defaults)."""
    value = config().get(key)
    if value in (None, "", [], {}) and DISCIPLINE != "road-running":
        raise RuntimeError("config/disciplines/%s.json has no %r" % (DISCIPLINE, key))
    return value


# Where the discipline's files live. Road running uses the repository root (its layout
# from before there were other disciplines); every other discipline has its own folder
# ("root" in its settings, e.g. RaceWalking/), so the data of two disciplines never mix.
DROOT_REL = config().get("root") or ""
if not re.match(r"^[A-Za-z0-9_-]{0,40}$", DROOT_REL):
    raise RuntimeError("Bad root folder in the %s settings: %r" % (DISCIPLINE, DROOT_REL))
DROOT = os.path.join(ROOT, DROOT_REL) if DROOT_REL else ROOT
DATA = os.path.join(DROOT, "data")                 # fetched and researched data
NEWSLETTERS = os.path.join(DROOT, "newsletters")   # one Markdown issue per week
DCONFIG = os.path.join(DROOT, "config")            # prize_money.json, agencies.json
RUNS_REL = (DROOT_REL + "/" if DROOT_REL else "") + "pipeline/runs"  # weekly run records (git path)
# downloaded pages; never committed. Road running keeps the original place.
CACHE = os.path.join(ROOT, ".cache") if not DROOT_REL else os.path.join(ROOT, ".cache", DISCIPLINE)
SITE_DATA = os.path.join(ROOT, "site", "data", DISCIPLINE)  # generated dashboard data


def rel(path):
    """Repository-relative path with forward slashes, as git and the checks print it."""
    return os.path.relpath(path, ROOT).replace("\\", "/")


def droot_path(path):
    """A path given relative to the discipline's folder -> repository-relative path."""
    return (DROOT_REL + "/" if DROOT_REL else "") + path


def today_date():
    """Today in UTC (GitHub Actions, the cloud routine and a local run agree on the date),
    or the date in ATHLETICS_TODAY (YYYY-MM-DD) to try the rules on another day."""
    override = os.environ.get("ATHLETICS_TODAY")
    if override:
        return datetime.datetime.strptime(override, "%Y-%m-%d").date()
    return datetime.datetime.now(datetime.timezone.utc).date()


def today():
    return today_date().isoformat()


def active_seasons(cfg=None):
    """Seasons worth fetching today: from the October before a season (its calendar is
    published in advance and January races need attention in December) until the end of
    the following January (late results and corrections)."""
    cfg = cfg or config()
    now = today()
    return [s for s in cfg["seasons"] if "%d-10-01" % (s - 1) <= now <= "%d-01-31" % (s + 1)]


def calendar_path(season):
    return os.path.join(DATA, "calendar", "%s.json" % season)


def calendars():
    """Every stored season calendar, oldest first: [(season, calendar dict)]."""
    out = []
    folder = os.path.join(DATA, "calendar")
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if name.endswith(".json"):
            out.append((int(name[:-5]), load_json(os.path.join(folder, name))))
    return out


def all_races():
    """Priority races of every stored season, each with its 'season'."""
    races = []
    for season, cal in calendars():
        for r in cal["races"]:
            races.append(dict(r, season=season))
    return races
