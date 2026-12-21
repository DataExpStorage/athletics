"""Profiles of the athletes in focus -> data/athletes/{id}.json

Who gets a profile is decided by the yearly focus lists (scripts/update_focus.py).
Profiles are refreshed when older than the configured number of days, or when the
athlete has a newer qualifying result than the profile.

A profile keeps every season's results it has read (resultsBySeason): the results tab
shows the current season only, so a refresh replaces that season and keeps the earlier
ones, and an empty list never replaces a stored one.

Since the World Athletics redesign of 2026-12-14 a profile is spread over several tab
pages (TABS); each carries the athlete header. The representative (manager) is no longer
shown: the one read before the redesign is kept as it was.
"""
import datetime
import glob
import os
import re

import update_focus
import wa

# events whose progression of season bests is kept ('progression_words' in the settings)
ROAD_WORDS = tuple(wa.config().get("progression_words") or ("marathon", "kilometres", "road", "mile"))
EXCLUDE_WORDS = tuple(wa.config().get("progression_exclude") or ())
TABS = ("bests", "results", "progression", "honours", "current_world_ranking")
KEEP_FILLED = ("personalBests", "roadProgression", "honours")  # never replaced by an empty list


def wanted(cfg):
    """athleteId -> (profile path, latest qualifying date, prominence: lower = more prominent).

    The athletes are those kept up to date by the yearly focus lists (update_focus.py):
    last season's final list plus everyone on this season's list. This season's athletes
    come first; those carried over from last season after them."""
    slugs = {}
    for f in glob.glob(os.path.join(wa.DATA, "results", "*.json")):
        for ev in wa.load_json(f)["events"]:
            for r in ev["results"]:
                if r.get("athleteId") and r.get("slug"):
                    slugs[r["athleteId"]] = r["slug"]
    out = {}
    for aid, info in update_focus.kept_up_to_date(cfg).items():
        dates = [r["date"] for r in info["reasons"] if r.get("date")]
        out[aid] = (profile_path(aid, slugs.get(aid)),
                    max(dates) if dates else "",
                    update_focus.prominence(info["reasons"]) + (0 if info["current"] else 1000))
    return out


def profile_path(aid, slug=None):
    """'/en/athletes/sammy-kitwara-14208598'; older stored slugs carry the country
    ('kenya/sammy-kitwara-14208598'), which the new addresses do not."""
    slug = (slug or "").strip("/").split("/")[-1]
    if not re.match(r"^[a-z0-9-]{1,120}$", slug or "") or wa.athlete_id(slug) != aid:
        slug = aid  # the site also accepts the bare id
    return "/en/athletes/" + slug


# events the new pages name by their code only
EVENT_CODES = {"20K": "20,000 Metres", "HOUR": "One Hour"}


def event_name(name):
    """"Men's 10 kilometres road" -> '10 Kilometres Road', the names stored before the redesign."""
    name = re.sub(r"^(Men's|Women's|Mixed)\s+", "", (name or "").strip())
    if name in EVENT_CODES:
        return EVENT_CODES[name]
    return " ".join(w[:1].upper() + w[1:] for w in name.split(" "))


def group_name(name):
    """"Men's overall ranking" -> "Men's Overall Ranking" (world ranking event groups)."""
    m = re.match(r"^((?:Men's|Women's|Mixed)\s+)?(.*)$", (name or "").strip())
    return (m.group(1) or "") + event_name(m.group(2))


def place(p):
    return (str(p) if p is not None else "").rstrip(".")


def city(venue):
    """'Chicago, IL (USA)' -> 'Chicago, IL'"""
    return re.sub(r"\s*\([A-Z]{3}\)\s*$", "", venue or "")


class MissingTable(RuntimeError):
    """A tab page has neither its table nor a 'no information' note: its layout changed.
    The profile is not saved, so a good stored profile is never replaced by an empty one."""


def says_nothing(text):
    """True when the tab page states it has nothing to show, e.g. 'No honours
    information is available for this athlete.'"""
    return any(re.match(r"^No .*\bavailable\b", t) for t in wa.rsc_texts(text))


def require(found, text, tab):
    if found is None and not says_nothing(text):
        raise MissingTable("the %s page has no table and no 'not available' note (layout changed?)" % tab)


def parse_header(texts, aid):
    """Given name, family name, nationality and birth date from the athlete header, which
    reads: given name, FAMILY NAME, [Date of birth, 26 Nov 1986,] KEN, Code, <id>."""
    for c in range(1, len(texts) - 1):
        if texts[c] == "Code" and texts[c + 1] == str(aid):
            break
    else:
        return None
    nat = texts[c - 1] if re.match(r"^[A-Z]{3}$", texts[c - 1]) else None
    end = c - 1 if nat else c
    birth = ""
    if end >= 2 and texts[end - 2] == "Date of birth":
        birth = texts[end - 1]
        end -= 2
        try:
            birth = datetime.datetime.strptime(birth, "%d %b %Y").strftime("%Y-%m-%d")
        except ValueError:
            pass
    if end < 2:
        return None
    return {"givenName": texts[end - 2], "familyName": texts[end - 1], "country": nat, "birthDate": birth}


def birth_date(iso, old=""):
    """'1986-11-26' as is; '2003-01-01' -> '2003': the site now gives 1 January of the
    year where only the year is known, as the stored profiles had it. A full 1 January
    date read before the redesign is kept."""
    if re.match(r"^\d{4}-01-01$", iso or ""):
        return old if (old or "").startswith(iso[:4]) else iso[:4]
    return iso or ""


def bests_row(r, season=False):
    indoor = r.get("environment") == "indoor"
    venue = r.get("venueDisplayName")
    if indoor and venue and not venue.endswith("(i)"):
        venue += " (i)"  # how the venue of an indoor mark was written before the redesign
    row = {
        "discipline": event_name(r.get("discipline")),
        "mark": r.get("result"),
        "venue": venue,
        "date": wa.wa_date(r.get("dateIso")),
        "resultScore": r.get("score"),
        "indoor": indoor,
        "notLegal": bool(wa.rsc_value(r.get("notLegal"))),
    }
    if season:
        row["competition"] = r.get("competitionName")
        if r.get("listPosition"):
            row["listPosition"] = str(r["listPosition"])
    return dict((k, v) for k, v in row.items() if v not in (None, "", []))


def parse_bests(text):
    found = wa.rsc_find_all(text, "rows")
    pbs = sbs = None
    year = None
    for o in found:
        if not isinstance(o.get("rows"), list):
            continue
        if o.get("showSeasonSelector") is False and pbs is None:
            pbs = [bests_row(r) for r in o["rows"]]
        elif o.get("showSeasonSelector") and sbs is None:
            sbs = [bests_row(r, season=True) for r in o["rows"]]
            year = o.get("selectedSeason")
    male = None
    names = [r.get("discipline") or "" for o in found for r in (o.get("rows") or []) if isinstance(r, dict)]
    if any(n.startswith("Men's") for n in names):
        male = True
    elif any(n.startswith("Women's") for n in names):
        male = False
    ids = dict((r.get("disciplineId"), event_name(r.get("discipline"))) for o in found
               for r in (o.get("rows") or []) if isinstance(r, dict) and r.get("disciplineId"))
    require(pbs, text, "bests")
    return pbs or [], sbs or [], year, male, ids


def parse_results(text):
    by_season = wa.rsc_find(text, "rowsBySeason")
    selected = wa.rsc_find(text, "selectedSeason")
    require(by_season, text, "results")
    rows = (by_season or {}).get(str(selected)) or []
    season = []
    for r in rows:
        season.append({
            "discipline": event_name(r.get("discipline")),
            "date": (r.get("dateIso") or "")[:10],
            "competition": ", ".join(x for x in (r.get("competitionName"), city(r.get("venueDisplayName"))) if x),
            "country": r.get("venueCountry"),
            "category": r.get("category"),
            "race": r.get("race"),
            "place": place(r.get("place")),
            "mark": r.get("result"),
            "score": r.get("score"),
            "competitionId": str(r["competitionId"]) if r.get("competitionId") else None,
        })
    season.sort(key=lambda r: r["date"], reverse=True)
    return season, int(selected) if str(selected or "").isdigit() else selected


ROAD_CODES = {"MAR": "Marathon", "HMAR": "Half Marathon", "MILER": "Mile Road", "10MR": "10 Miles Road"}


def parse_progression(text, names):
    progression = []
    blocks = None
    for o in wa.rsc_find_all(text, "disciplineLabels"):
        if isinstance(o.get("data"), list):
            blocks = o["data"]
            break
    require(blocks, text, "progression")
    for block in blocks or []:
        if not isinstance(block, dict) or not isinstance(block.get("rows"), list):
            continue
        disc = block.get("discipline") or {}
        code = disc.get("code") or ""
        name = names.get(disc.get("id")) or ROAD_CODES.get(code)
        if not name:
            m = re.match(r"^(\d+)RR$", code)
            name = "%s Kilometres Road" % m.group(1) if m else code
        if not any(w in name.lower() for w in ROAD_WORDS) or any(w in name.lower() for w in EXCLUDE_WORDS):
            continue
        # One mark per season. The page can show several: the season's best on the lists
        # and faster marks that are not on them (list position 0, e.g. point-to-point
        # courses). Position 0 also means "beyond the list depth", so an unlisted mark is
        # kept when the season has no listed one.
        best = {}
        for r in block["rows"]:
            year = (r.get("dateIso") or "")[:4]
            if not year:
                continue
            key = (0 if r.get("listPosition") else 1, r.get("resultNumeric") or wa.mark_seconds(r.get("result")) or 0)
            if year not in best or key < best[year][0]:
                best[year] = (key, r)
        results = []
        for _, r in best.values():
            results.append(dict((k, v) for k, v in (
                ("season", (r.get("dateIso") or "")[:4]),
                ("mark", r.get("result")),
                ("venue", r.get("venueDisplayName")),
                ("date", wa.wa_date(r.get("dateIso"))),
            ) if v))
        results.sort(key=lambda x: x.get("season", ""))
        progression.append({"discipline": name, "results": results})
    return progression


def parse_honours(text):
    honours = []
    categories = wa.rsc_find(text, "categories")
    require(categories, text, "honours")
    for cat in categories or []:
        if not isinstance(cat, dict):
            continue
        honours.append({
            "category": cat.get("categoryName"),
            "results": [dict((k, v) for k, v in (
                ("place", r.get("place")),
                ("discipline", event_name(r.get("discipline"))),
                ("competition", r.get("competitionName")),
                ("mark", r.get("result")),
                ("date", wa.wa_date(r.get("dateIso"))),
            ) if v not in (None, "")) for r in cat.get("rows") or []],
        })
    return honours


def parse_rankings(texts):
    """'Current world ranking positions', then per event group: name, Place, n, Score, n."""
    if "Current world ranking positions" not in texts:
        if any(re.match(r"^No .*\bavailable\b", t) for t in texts):
            return []
        raise MissingTable("the world ranking page has no rankings and no 'not available' note (layout changed?)")
    part = texts[texts.index("Current world ranking positions") + 1:]
    if "Highest world ranking positions" in part:
        part = part[:part.index("Highest world ranking positions")]
    out = []
    i = 0
    number = lambda x: int(x) if x.isdigit() else x
    while i + 2 < len(part):
        if part[i + 1] != "Place":
            i += 1
            continue
        entry = {"eventGroup": group_name(part[i]), "place": number(part[i + 2])}
        i += 3
        if part[i:i + 1] == ["Score"] and i + 1 < len(part):
            entry["rankingScore"] = number(part[i + 1])
            i += 2
        out.append(entry)
    return out


COUNTRY_NAMES = {}


def country_name(code):
    """'KEN' -> 'Kenya', from the member federations list of the calendar page (read once
    a week): the athlete pages no longer give the full name."""
    if not COUNTRY_NAMES:
        try:
            feds = wa.rsc_find(wa.fetch("/en/competitions/calendar-results", max_age_hours=24 * 7), "memberFederations")
            COUNTRY_NAMES.update((f["code"], f["name"]) for f in feds or [] if f.get("code") and f.get("name"))
        except wa.Refused:
            raise
        except Exception as e:
            print("  ! country names: %s" % e)
        COUNTRY_NAMES.setdefault("", "")  # read once per run, even when it failed
    return COUNTRY_NAMES.get(code)


def results_by_season(old, season, year):
    """The stored seasons' results with the season just read put in. Older profiles hold
    one season as seasonResults/seasonYear; they are carried over."""
    by = dict((old or {}).get("resultsBySeason") or {})
    if (old or {}).get("seasonResults") and old.get("seasonYear"):
        by.setdefault(str(old["seasonYear"]), old["seasonResults"])
    if year and (season or not by.get(str(year))):
        by[str(year)] = season
    return dict(sorted(by.items(), reverse=True))


def fetch_profile(aid, path, old=None):
    """The athlete's profile in the stored format, read from the tab pages."""
    pages = dict((tab, wa.fetch("%s/%s" % (path, tab))) for tab in TABS)
    header = parse_header(wa.rsc_texts(pages["bests"]), aid)
    if not header:
        raise MissingTable("no athlete header with the id %s (layout changed?)" % aid)
    pbs, sbs, sb_year, male, names = parse_bests(pages["bests"])
    season, year = parse_results(pages["results"])
    old = old or {}
    representative = old.get("representative")
    return {
        "givenName": header["givenName"],
        "familyName": header["familyName"],
        "country": header["country"],
        "countryName": (old.get("countryName") if old.get("country") == header["country"] else None)
                       or country_name(header["country"]),
        "birthDate": birth_date(header["birthDate"], old.get("birthDate")),
        "male": male if male is not None else old.get("male"),
        "personalBests": pbs,
        "seasonBests": sbs,
        "resultsBySeason": results_by_season(old, season, year or (int(sb_year) if str(sb_year or "").isdigit() else None)),
        "roadProgression": parse_progression(pages["progression"], names),
        "honours": parse_honours(pages["honours"]),
        "worldRankings": parse_rankings(wa.rsc_texts(pages["current_world_ranking"])),
        # no longer on World Athletics profiles: the last one read is kept (see the
        # docstring), with the date it was read (the old profile's date, before the redesign)
        "representative": representative,
        "representativeAsOf": (old.get("representativeAsOf") or old.get("fetched")) if representative else None,
    }


def main():
    cfg = wa.config()
    today = wa.today_date()
    want = wanted(cfg)
    done = skipped = failed = 0
    refused = False
    # Profiles are fetched slowly and a few per run: the site refuses bulk requests.
    # Missing profiles come first (most prominent athletes first), then stale ones.
    wa.MIN_INTERVAL = cfg.get("athlete_request_interval_seconds", 6)
    queue = []
    for aid in want:
        path, last_result, prominence = want[aid]
        old = wa.load_json(os.path.join(wa.DATA, "athletes", "%s.json" % aid))
        if old:
            fetched = old.get("fetched", "")
            age = (today - datetime.date(*map(int, fetched.split("-")))).days if fetched else 999
            if age < cfg["athlete_refresh_days"] and last_result <= fetched:
                skipped += 1
                continue
        queue.append((1 if old else 0, prominence, aid))
    queue.sort()
    for _, _, aid in queue[:cfg["athlete_max_per_run"]]:
        path = want[aid][0]
        out = os.path.join(wa.DATA, "athletes", "%s.json" % aid)
        try:
            profile = fetch_profile(aid, path, wa.load_json(out))
        except wa.Refused as e:
            print("  Stopping: %s" % e)
            refused = True
            break
        except Exception as e:
            profile = None
            print("  ! athlete %s: %s" % (aid, e))
        old = wa.load_json(out) or {}
        lost = [k for k in KEEP_FILLED if old.get(k) and not (profile or {}).get(k)]
        if profile and lost:
            # careers do not disappear: an empty list where the stored profile had data
            # means the page was not read properly
            print("  ! athlete %s: %s empty now, stored profile kept" % (aid, ", ".join(lost)))
            profile = None
        if not profile:
            failed += 1
            continue
        profile = dict([("id", aid)] + list(profile.items()))
        profile["fetched"] = today.isoformat()
        profile["source"] = wa.BASE + path
        wa.save_json(out, profile)
        done += 1
    print("Athletes: %d wanted, %d fetched now, %d up to date, %d still waiting, %d failed" % (
        len(want), done, skipped, len(queue) - done - failed, failed))
    return {"wanted": len(want), "fetched": done, "up_to_date": skipped,
            "waiting": len(queue) - done - failed, "failed": failed, "refused": refused}


if __name__ == "__main__":
    main()
