"""The press reader: read the news feeds of the press sources in config/press_sources.json
and list, in data/press_index.json, the recent items that concern the discipline (an
athlete in focus, a priority race, or a road-running word of the source's language).

No AI and no article text: titles, links, dates and a short plain-text summary only,
like data/reports_index.json. The news stage opens the items it uses and the 'page'
sources itself (see docs/plans/newsletter-broader-sources.md).

- Items are kept for 'keep_days' (21) days; each run merges what the feeds list now with
  what is stored, so a feed that shows only its last 10 items still builds up the window.
- Athletes are matched by name: every word of the family name and one word of the given
  name (accents ignored). Races are matched by their name, or by their city with a word
  for their distance in the title or close to the city (any of the register's languages), for races from
  21 days back to 30 days ahead. The register's 'race_aliases' gives a city's other names
  (another language or script, or the name the race goes by: Bangsaen for Chon Buri).
  A meeting with several events (distance 'multi': race walking, championships) counts
  only with one of the discipline's keywords, unless the source covers nothing else
  (match 'all').
- A feed that fails or lists nothing prints a warning and keeps its stored items, and so
  does a press outlet whose newest item is older than the window; the script fails only
  when no feed at all could be read.
- Each item records 'firstSeen', the day the reader first stored it. Every run also
  writes data/press/<ISO week>.json: the items first seen in that week, which the site
  shows as that week's press review. An article stays in the index for 21 days but is on
  one weekly page only; the index remembers it, so it is not new again when a feed lists
  it once more.
- A discipline without a register (config/press_sources.json in its folder) has no press
  reader.

Usage: python scripts/fetch_press.py [--discipline race-walking]
"""
import datetime
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import wa

REGISTER = os.path.join(wa.DCONFIG, "press_sources.json")
INDEX = os.path.join(wa.DATA, "press_index.json")
WEEKS = os.path.join(wa.DATA, "press")   # one snapshot per ISO week: the weekly press review
MAX_BYTES = 5 * 1024 * 1024    # a feed larger than this is refused
MAX_PER_SOURCE = 80            # newest items kept per source
SUMMARY_CHARS = 400
RACES_BACK, RACES_AHEAD = 21, 30
FEED_SECONDS = 45              # one download, all its reads together: a server that trickles is cut off
READER_SECONDS = 600           # the whole run: feeds not reached by then count as failed
MAX_FRAGMENT = 20000           # characters of a title or summary that are cleaned (the rest is cut)
MAX_URL = 2000                 # a longer link would fail validate.py
MARKUP = re.compile(r"<\s*[A-Za-z/!]")           # what validate.py refuses as markup
PLAIN_URL = re.compile(r"^https?://[^\s<>\"']+$")  # what it accepts as a link
VOICING = "\u3099\u309a"
NEAR = 80                      # characters around a city in which its race's distance must be named
ATOM = "{http://www.w3.org/2005/Atom}"
# words for a race's distance, folded (no accents); "half" phrases are tested first, and a
# marathon is recognised only by a marathon word outside them
HALF = re.compile(r"half[ -]?marathon|halbmarathon|media maraton|medio maraton|mezza maratona|semi[ -]?marathon|"
                  r"meia[ -]maratona|nusu marathon|ハーフ|ግማሽ ማራቶን|(?<!\d)21 ?k(m)?\b|\bhalf\b")
FULL = re.compile(r"marathon|maraton|marato|マラソン|ማራቶን")


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follow 308 redirects too (urllib before Python 3.11 does not)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, 307 if code == 308 else code, msg, headers, newurl)

    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302


_opener = urllib.request.build_opener(_Redirects())


def error_text(e):
    """An error as stored in a data file. Python writes network errors as "<urlopen error
    ...>", which the checks take for HTML and reject together with the whole download."""
    return re.sub(r"\s+", " ", re.sub(r"[<>]", " ", str(e))).strip()[:120] or type(e).__name__


def download(url):
    last = None
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": wa.USER_AGENT,
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5"})
            until = time.time() + FEED_SECONDS
            body = b""
            with _opener.open(req, timeout=20) as resp:
                while True:
                    part = resp.read1(65536)
                    if not part:
                        return body
                    body += part
                    if len(body) > MAX_BYTES:
                        raise RuntimeError("larger than %d bytes" % MAX_BYTES)
                    if time.time() > until:
                        raise RuntimeError("not finished after %d seconds" % FEED_SECONDS)
        except RuntimeError:
            raise
        except urllib.error.HTTPError as e:
            raise RuntimeError("HTTP %s" % e.code)  # a refusal or a moved feed: no retry
        except Exception as e:  # noqa: BLE001 - a network error is tried once more
            last = e
            time.sleep(3)
    raise RuntimeError(str(last)[:120])


def fold(text):
    """Lower case, accents removed, for name matching. The Japanese voicing marks stay:
    they are not accents but make other letters (Bali and Paris differ by nothing else)."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if ch in VOICING or not unicodedata.combining(ch))
    return unicodedata.normalize("NFC", text).lower()


def plain(fragment, limit):
    """Plain text, never anything validate.py takes for markup: one such item would have
    the whole discipline's download refused."""
    text = wa.clean((fragment or "")[:MAX_FRAGMENT])
    for _ in range(3):  # markup that was escaped twice shows only after unescaping
        if not MARKUP.search(text):
            break
        text = wa.clean(text)
    if MARKUP.search(text):
        text = text.replace("<", "")
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


def clean_url(url):
    """The item's link in the form validate.py accepts, or None. Only characters that may
    not stand in a link are encoded, so the links already stored keep their spelling."""
    url = re.sub(r"[\s<>\"']", lambda m: "".join("%%%02X" % b for b in m.group(0).encode("utf-8")), (url or "").strip())
    return url if len(url) <= MAX_URL and PLAIN_URL.match(url) else None


def item_date(text):
    text = (text or "").strip()
    if not text:
        return None
    try:
        if re.match(r"^\d{4}-\d{2}-\d{2}", text):
            return text[:10]
        return parsedate_to_datetime(text).date().isoformat()
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


def parse_feed(body):
    """RSS 2.0 or Atom -> [{title, url, date, summary}]. Feeds are untrusted: a document
    type declaration (entity tricks) is refused before parsing."""
    head = body[:4096].lower()
    if b"\x00" in body[:4096]:
        raise RuntimeError("the feed is in UTF-16 or UTF-32, or not text - refused")  # hides the next check
    if b"<!doctype" in head or b"<!entity" in body.lower():
        raise RuntimeError("the feed declares a document type or entities - refused")
    try:
        root = ET.fromstring(body.strip())
    except (ET.ParseError, ValueError, LookupError) as e:  # the last two: an encoding expat cannot read
        raise RuntimeError("not a readable feed (%s)" % e)
    out = []
    for it in root.iter("item"):
        out.append({"title": it.findtext("title"), "url": (it.findtext("link") or "").strip(),
                    "date": item_date(it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date")),
                    "summary": it.findtext("description")})
    for it in root.iter(ATOM + "entry"):
        link = ""
        for ln in it.findall(ATOM + "link"):
            if ln.get("rel", "alternate") == "alternate" and ln.get("href"):
                link = ln.get("href")
                break
        out.append({"title": it.findtext(ATOM + "title"), "url": link.strip(),
                    "date": item_date(it.findtext(ATOM + "published") or it.findtext(ATOM + "updated")),
                    "summary": it.findtext(ATOM + "summary") or it.findtext(ATOM + "content")})
    if root.tag not in ("rss", ATOM + "feed") and not out:
        raise RuntimeError("not an RSS or Atom feed")
    return out


def athletes_to_match():
    """[(athlete id, WA name, family words, given words)] for the athletes in focus."""
    people = {}
    for season in wa.active_seasons():
        focus = wa.load_json(os.path.join(wa.DATA, "focus", "%s.json" % season)) or {}
        for aid, a in (focus.get("athletes") or {}).items():
            people[str(aid)] = a.get("name") or ""
    out = []
    for aid, name in sorted(people.items()):
        words = name.split()
        family = [fold(w) for w in words if w.isupper() and len(w) > 1]
        given = [fold(w) for w in words if not w.isupper()]
        if family and given:
            out.append((aid, name, family, given))
    return out


def city_of(venue):
    """'Boston, MA (USA)' -> 'Boston'; 'Alexander Stadium, Birmingham (GBR)' -> 'Birmingham'."""
    parts = [p.strip() for p in re.sub(r"\s*\(.*$", "", venue or "").split(",") if p.strip()]
    if len(parts) > 1 and re.match(r"^[A-Z]{2}$", parts[-1]):
        parts.pop()  # a US state
    return parts[-1] if parts else ""


def races_to_match(aliases=None, generic=()):
    """[(race id, name, folded name, [folded city names], distance)] for races near today.
    A name in 'generic' says nothing about which race it is: it is left empty, so only
    the city counts."""
    today = wa.today_date()
    lo = (today - datetime.timedelta(days=RACES_BACK)).isoformat()
    hi = (today + datetime.timedelta(days=RACES_AHEAD)).isoformat()
    out = []
    for r in wa.all_races():
        if lo <= r["startDate"] <= hi:
            city = city_of(r.get("venue"))
            cities = [fold(c) for c in [city] + list((aliases or {}).get(city) or []) if c]
            out.append((r["id"], r["name"], "" if r["name"] in generic else fold(r["name"]), cities, r.get("distance")))
    return out


def words_in(text):
    return set(re.findall(r"[\w'-]+", text))


def distance_named(distance, text):
    """Whether the text names a race of this distance code (marathon, half-marathon, 10km...).
    Japanese words may stand directly before and after it, so only another digit may not
    precede it and only a Latin letter or a digit may not follow."""
    if distance == "half-marathon":
        return bool(HALF.search(text))
    if distance == "marathon":
        return bool(FULL.search(HALF.sub(" ", text)))
    m = re.match(r"^(\d+)km$", distance or "")
    return bool(m and re.search(r"(?<!\d)%s ?k(m|ms)?(?![a-z0-9])" % m.group(1), text))


def city_with_distance(city, named, text, title):
    """The city named, and a word for the race's distance in the title or close to the
    city ("in Valencia ... the 10 km in Bangkok", deep in a summary, is no 10K Valencia).
    'named' tests a text for the race's distance."""
    # scripts without spaces between words (Japanese, Amharic prefixes) have no word edges
    pattern = r"\b%s\b" % re.escape(city) if city.isascii() else re.escape(city)
    found = False
    for m in re.finditer(pattern, text):
        found = True
        if named(text[max(0, m.start() - NEAR):m.end() + NEAR]):
            return True
    return found and named(title)


def without_words(text, cities):
    """The text without the cities' names where they are ordinary words of its language
    (Italian "i nomi": the names). A place is capitalised inside a sentence ("a Nomi")."""
    for city in cities:
        text = re.sub(r"(^\s*|[.!?:;|\u2013\u2014-]\s*)?\b(%s)\b" % re.escape(city),
                      lambda m: m.group(0) if m.group(1) is None and m.group(2) == city else " ",
                      text or "", flags=re.IGNORECASE)
    return text or ""


def tag(item, people, races, keywords, subject=(), dedicated=False, word_cities=None):
    """The athletes and races an item names, and whether it has a keyword of its language.
    'subject': the discipline's keywords in every language, asked of 'multi' meetings
    unless the source covers nothing but the discipline ('dedicated').
    'word_cities': city -> languages in which its name is an ordinary word."""
    ordinary = [c for c, langs in (word_cities or {}).items() if item.get("language") in langs]
    title = without_words(item.get("title"), ordinary)
    text = fold("%s %s" % (title, without_words(item.get("summary"), ordinary)))
    title = fold(title)
    words = words_in(text)
    athletes = [{"id": aid, "name": name} for aid, name, family, given in people
                if all(f in words for f in family) and any(g in words for g in given)]


    def on_subject(t):
        return dedicated or any(k in t for k in subject)

    found = []
    for rid, name, fname, cities, distance in races:
        multi = distance == "multi"
        named = on_subject if multi else (lambda t, d=distance: distance_named(d, t))
        if (fname and fname in text and (not multi or on_subject(text))) or any(
                (len(c) > 3 or not c.isascii()) and city_with_distance(c, named, text, title) for c in cities):
            found.append(rid)
    return athletes, found, any(fold(k) in text for k in keywords)


def week_of(day):
    """'2026-12-21' or a date -> '2026-W52' (ISO week)."""
    if isinstance(day, str):
        day = datetime.date.fromisoformat(day[:10])
    return "%04d-W%02d" % day.isocalendar()[:2]


def coverage(items):
    """Print which races of the window have a press item from their first day on (a possible
    report). An item of the day before may be a report too (the feed's time zone) but is
    mostly a preview: races with nothing later are named apart."""
    lo = (wa.today_date() - datetime.timedelta(days=RACES_BACK)).isoformat()
    run = [r for r in wa.all_races() if lo <= r["startDate"] and r["endDate"] <= wa.today()]
    without, maybe = [], []
    for r in run:
        dates = [i["date"] for i in items if r["id"] in (i.get("races") or [])]
        eve = (datetime.date.fromisoformat(r["startDate"]) - datetime.timedelta(days=1)).isoformat()
        if not any(d >= r["startDate"] for d in dates):
            (maybe if eve in dates else without).append(r["name"])
    print("Race coverage: %d of %d races run in the last %d days have a press item%s%s" % (
        len(run) - len(without) - len(maybe), len(run), RACES_BACK,
        "; only from the day before: " + ", ".join(maybe) if maybe else "",
        "; none for: " + ", ".join(without) if without else ""))


def main():
    reg = wa.load_json(REGISTER)
    if not reg:
        print("Press index: not used for %s (no press_sources.json in its settings folder)." % wa.DISCIPLINE)
        return 0
    keep_from = (wa.today_date() - datetime.timedelta(days=reg.get("keep_days", 21))).isoformat()
    stored = wa.load_json(INDEX) or {}
    people, races = athletes_to_match(), races_to_match(reg.get("race_aliases"), reg.get("generic_names") or ())
    subject = sorted(set(fold(k) for words in (reg.get("keywords") or {}).values() for k in words))
    dedicated = set(s["id"] for s in reg["sources"] if s.get("match") == "all")
    by_url = {}
    for it in stored.get("items") or []:
        if (it.get("date") or "") >= keep_from:
            by_url[it["url"]] = it
    status, failed, read, unusable = {}, [], 0, 0
    until = time.time() + READER_SECONDS
    feeds = [s for s in reg["sources"] if s.get("access") == "feed"]
    for src in feeds:
        try:
            if time.time() > until:
                raise RuntimeError("not read: the reader's %d seconds were used up" % READER_SECONDS)
            entries = parse_feed(download(src["feed"]))
        except Exception as e:  # noqa: BLE001 - whatever is wrong with one feed, the others are read
            failed.append(src["id"])
            status[src["id"]] = {"status": "failed", "error": error_text(e), "checked": wa.today()}
            print("  ! %s: %s - its stored items are kept" % (src["id"], e))
            continue
        read += 1
        keywords = (reg.get("keywords") or {}).get(src.get("language"), [])
        kept = bad = 0
        newest = max((e["date"] for e in entries if e["date"]), default=None)
        for e in sorted(entries, key=lambda e: e["date"] or "", reverse=True):
            if kept >= MAX_PER_SOURCE:
                break
            url, title = clean_url(e["url"]), plain(e["title"], 300)
            if not url or not title:
                bad += 1
                continue
            stored_item = by_url.get(url) or {}
            item = {"source": src["id"], "language": src.get("language"),
                    "title": title, "url": url,
                    "date": e["date"] or stored_item.get("date") or wa.today(),  # no date in the feed: the day it was first seen
                    "summary": plain(e["summary"], SUMMARY_CHARS)}
            if item["date"] < keep_from:
                continue
            athletes, found, running = tag(item, people, races, keywords, subject, src["id"] in dedicated,
                                         reg.get("word_cities"))
            mode = src.get("match", "running")
            if mode == "all" or athletes or found or (mode == "running" and running):
                item["athletes"], item["races"] = athletes, found
                item["firstSeen"] = stored_item.get("firstSeen") or wa.today()
                by_url[item["url"]] = item
                kept += 1
        if bad:
            unusable += bad
            print("  ! %s: %d item(s) without a usable link or title were left out" % (src["id"], bad))
        status[src["id"]] = {"status": "ok" if entries else "empty", "listed": len(entries),
                             "kept": kept, "newest": newest, "checked": wa.today()}
        if not entries:
            print("  ! %s: the feed lists no items - check its address in the register" % src["id"])
        elif newest and newest < keep_from and src.get("kind") in ("specialist", "national"):
            # press outlets publish every week; organisers and federations may be quiet for months
            print("  ! %s: newest item %s is older than the %d-day window - is the feed still updated?"
                  % (src["id"], newest, reg.get("keep_days", 21)))
        else:
            print("  %-18s %3d listed, %3d kept, newest %s" % (src["id"], len(entries), kept, newest))
    if feeds and not read:
        print("WARNING: no press feed could be read - the stored index and weekly review are kept as they were.")
        return 1
    # tags are refreshed for stored items too: the focus list and the calendar change
    for item in by_url.values():
        item.setdefault("firstSeen", wa.today())   # stored before 'firstSeen' existed
        kw = (reg.get("keywords") or {}).get(item.get("language"), [])
        item["athletes"], item["races"], _ = tag(item, people, races, kw, subject, item["source"] in dedicated,
                                                reg.get("word_cities"))
    items = sorted(by_url.values(), key=lambda i: (i.get("date") or "", i["source"]), reverse=True)
    wa.save_json(INDEX, {
        "updated": wa.today(),
        "register": wa.rel(REGISTER),
        "keep_from": keep_from,
        "sources": status,
        "items": items,
    })
    week = week_of(wa.today_date())
    # the week's review only grows: an item that has left the 21-day index stays in it
    review = dict((i["url"], i) for i in (wa.load_json(os.path.join(WEEKS, week + ".json")) or {}).get("items") or [])
    review.update((i["url"], i) for i in items if week_of(i["firstSeen"]) == week)
    new = sorted(review.values(), key=lambda i: (i.get("date") or "", i["source"]), reverse=True)
    wa.save_json(os.path.join(WEEKS, week + ".json"), {
        "week": week,
        "updated": wa.today(),
        "register": wa.rel(REGISTER),
        "keep_from": keep_from,
        # what each feed listed in the latest run, and how many of this week's new items it gave
        "sources": dict((sid, dict(st, new=sum(1 for i in new if i["source"] == sid))) for sid, st in status.items()),
        "items": new,
    })
    coverage(items)
    named = sum(1 for i in items if i["athletes"])
    print("Press index: %d items from the last %d days (%d naming athletes in focus, %d naming races near today); "
          "%d of %d feeds read%s; %d new this week (%s)." % (len(items), reg.get("keep_days", 21), named,
                                      sum(1 for i in items if i["races"]), read, len(feeds),
                                      ", failed: " + ", ".join(failed) if failed else "", len(new), week))
    if failed:
        print("WARNING: %d press feed(s) could not be read: %s" % (len(failed), ", ".join(failed)))
    if unusable:
        print("WARNING: %d press item(s) left out (no usable link or title)" % unusable)
    return 0


if __name__ == "__main__":
    sys.exit(main())
