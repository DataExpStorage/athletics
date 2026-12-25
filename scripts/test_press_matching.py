"""Test that the press reader (fetch_press.py) recognises races, and is not taken in by
lookalike names. Uses the real registers with a small calendar of its own; reads no feed
and writes nothing. Add a case here when an article is matched to the wrong race.

Usage: python scripts/test_press_matching.py   (exit code 1 when a case fails)
"""
import datetime
import json
import os
import sys

import fetch_press as fp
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


def main():
    failed = (run("config/press_sources.json", ROAD, ROAD_CASES)
              + run("RaceWalking/config/press_sources.json", WALK, WALK_CASES))
    total = len(ROAD_CASES) + len(WALK_CASES)
    print("Press matching: %d of %d cases passed." % (total - failed, total))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
