"""Test that the press reader (fetch_press.py) recognises races, and is not taken in by
lookalike names; and that the work list (status.py) offers the right articles as possible
race reports, whatever time zone their feed uses, and each title for translation once. Uses the real registers with a small calendar of its own; reads no feed
and writes nothing. Add a case here when an article is matched to the wrong race.

Usage: python scripts/test_press_matching.py   (exit code 1 when a case fails)
"""
import contextlib
import datetime
import io
import json
import os
import sys

import fetch_press as fp
import status
import validate
import wa

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAY = "2026-06-15"

ROAD = [("Paris", "Marathon de Paris", "Paris (FRA)", "marathon"),
        ("Guangzhou", "Guangzhou Marathon", "Guangzhou (CHN)", "marathon"),
        ("Valencia", "Maratón Valencia", "Valencia (ESP)", "marathon"),
        ("Kolkata", "Tata Steel World 25K Kolkata", "Kolkata (IND)", "25km"),
        ("Bangsaen", "Bangsaen21", "Chon Buri (THA)", "half-marathon")]
WALK = [("Dublin", "World Race Walking Tour", "St Anne's Park, Dublin (IRL)", "multi"),
        ("Nomi", "Asian Race Walking Championships", "Nomi (JPN)", "multi"),
        ("Takahata", "Japanese 50km Race Walking Championships", "Takahata (JPN)", "multi"),
        ("Coruna", "XL Gran Premio Cantones de A Coruña de Marcha", "La Coruña (ESP)", "multi")]

# (language, title, summary, the races it should be matched to)
ROAD_CASES = [
    ("ja", "バリマラソン開催", "", []),                       # Bali
    ("ja", "パリマラソン、男子はケニア勢が優勝", "", ["Paris"]),
    ("en", "Paris Marathon: course record in the rain", "", ["Paris"]),
    ("en", "Canton, Ohio gets its own marathon", "", []),
    ("en", "Guangzhou Marathon decided by one second", "", ["Guangzhou"]),
    ("es", "Ngetich gana el Maratón de Valencia", "", ["Valencia"]),
    ("en", "Valencia half marathon returns", "", []),       # another distance
    ("ja", "コルカタ25kmでゲアイが優勝", "", ["Kolkata"]),
    ("en", "Bangsaen21 results", "", ["Bangsaen"]),
]
WALK_CASES = [
    ("en", "Takahata race walk: records fall", "The meeting is part of the World Race Walking Tour.", ["Takahata"]),
    ("en", "Race walk calendar", "The World Race Walking Tour has ten meetings.", []),
    ("en", "Race walk in Dublin", "The World Race Walking Tour returns to St Anne's Park.", ["Dublin"]),
    ("it", "Marcia , i nomi dei convocati", "", []),        # "the names"
    ("it", "Marcia : Nomi e numeri della stagione", "Nomi nuovi nella marcia azzurra.", []),
    ("it", "MARCIA , I NOMI DEI CONVOCATI", "", []),
    ("it", "Marcia , i campionati asiatici a Nomi", "", ["Nomi"]),
    ("en", "Nomi hosts the race walk championships", "", ["Nomi"]),
    ("ja", "能美で競歩の選手権", "", ["Nomi"]),
    ("es", "Marcha atlética: triunfo en A Coruña", "", ["Coruna"]),
]


def run(register, calendar, cases):
    with open(os.path.join(ROOT, *register.split("/")), encoding="utf-8") as f:
        reg = json.load(f)
    wa.today_date = lambda: datetime.date(*map(int, DAY.split("-")))
    wa.all_races = lambda: [{"id": i, "name": n, "venue": v, "distance": d, "startDate": DAY, "endDate": DAY}
                            for i, n, v, d in calendar]
    races = fp.races_to_match(reg.get("race_aliases"), reg.get("generic_names") or ())
    subject = sorted(set(fp.fold(k) for words in reg["keywords"].values() for k in words))
    failed = 0
    for language, title, summary, expected in cases:
        item = {"language": language, "title": title, "summary": summary}
        found = fp.tag(item, [], races, reg["keywords"].get(language, []), subject, False, reg.get("word_cities"))[1]
        if sorted(found) != sorted(expected):
            failed += 1
            print("FAILED: %r (%s) matched %s, expected %s" % (title, language, found or "no race", expected or "no race"))
    return failed


SYDNEY = {"id": 1, "name": "Sydney Marathon", "startDate": "2026-08-30", "endDate": "2026-08-30"}
MEETING = {"id": 2, "name": "Championships", "startDate": "2026-08-10", "endDate": "2026-08-16"}
GRADES = {"press": ("Press", "reported"), "blog": ("Blog", "unconfirmed")}


def offered(race, articles, after=True):
    """The dates of the articles offered; 'articles' are (publication date in the feed, source)."""
    items = [{"url": "https://x.example/%d" % n, "title": "x", "source": source, "races": [race["id"]],
              "date": fp.item_date(date) if " " in date else date} for n, (date, source) in enumerate(articles)]
    return [a["date"][5:] for a in status.press_articles(race, items, GRADES, after)]


def covered(race, date):
    wa.today_date, wa.today = lambda: datetime.date(2026, 9, 1), lambda: "2026-09-01"
    wa.all_races = lambda: [race]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fp.coverage([{"races": [race["id"]], "date": date}])
    return out.getvalue().strip()


def article_cases():
    """[(what is tested, result, expected)]"""
    race_day = [("2026-08-30", "press")] * 7 + [("2026-08-31", "blog")]
    return [
        ("a report of a Sydney morning race in a feed in UTC",
         offered(SYDNEY, [("Sat, 29 Aug 2026 23:40:00 +0000", "press")]), ["08-29"]),
        ("the same report in a feed in Sydney time",
         offered(SYDNEY, [("Sun, 30 Aug 2026 09:40:00 +1000", "press")]), ["08-30"]),
        ("two days before is a preview", offered(SYDNEY, [("2026-08-28", "press")]), []),
        ("eleven days after is too late", offered(SYDNEY, [("2026-09-10", "press")]), []),
        ("a report of day one of a meeting", offered(MEETING, [("2026-08-10", "press")]), ["08-10"]),
        ("the day before pushes out no later article, whatever its grade",
         offered(SYDNEY, [("2026-08-29", "press")] * 3 + race_day), ["08-30"] * 7 + ["08-31"]),
        ("after the meeting, then during it, then the day before",
         offered(MEETING, [("2026-08-09", "press"), ("2026-08-12", "press"), ("2026-08-17", "blog")]),
         ["08-17", "08-12", "08-09"]),
        ("previews end before race day",
         offered(SYDNEY, [("2026-08-29", "press"), ("2026-08-30", "press")], after=False), ["08-29"]),
        ("coverage: race day counts", "1 of 1" in covered(SYDNEY, "2026-08-30"), True),
        ("coverage: the day before is named apart",
         "0 of 1" in covered(SYDNEY, "2026-08-29") and "only from the day before: Sydney" in covered(SYDNEY, "2026-08-29"), True),
        ("coverage: an older item counts as none", "none for: Sydney" in covered(SYDNEY, "2026-08-20"), True),
    ]


def to_translate(stored):
    """The titles the work list offers for translation, given press_translations.json."""
    files = {"press_sources.json": {"translate": ["ja"]}, "press_translations.json": stored,
             "press_index.json": {"items": [{"url": u, "language": lang, "title": u}
                                            for u, lang in (("a", "ja"), ("b", "ja"), ("c", "ja"), ("d", "en"))]}}
    real, wa.load_json = wa.load_json, lambda path, *_: files.get(os.path.basename(path))
    try:
        return [i["url"] for i in status.press_work()["to_translate"]]
    finally:
        wa.load_json = real


def translation_cases():
    return [
        ("titles translated or skipped are not offered again",
         to_translate({"titles": {"a": {"en": "A"}}, "skipped": {"b": "a name only"}}), ["c"]),
        ("without a translations file every title is offered", to_translate(None), ["a", "b", "c"]),
    ]


def error_cases():
    """The text of a failed download must pass the project's own check for HTML."""
    text = fp.error_text(RuntimeError("<urlopen error [Errno -2] Name or service not known>"))
    return [("network error text is not HTML", bool(validate.MARKUP.search(text)), False),
            ("network error text is kept", text, "urlopen error [Errno -2] Name or service not known"),
            ("an error without text", fp.error_text(ValueError()), "ValueError")]


def main():
    failed = (run("config/press_sources.json", ROAD, ROAD_CASES)
              + run("RaceWalking/config/press_sources.json", WALK, WALK_CASES))
    articles = article_cases() + translation_cases() + error_cases()
    for label, got, expected in articles:
        if got != expected:
            failed += 1
            print("FAILED: %s: got %s, expected %s" % (label, got, expected))
    total = len(ROAD_CASES) + len(WALK_CASES) + len(articles)
    print("Press matching: %d of %d cases passed." % (total - failed, total))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
