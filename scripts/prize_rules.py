"""World Athletics label rules on prize money, applied to config/prize_money.json.

The minimums come from the Label Road Races Regulations (Book C, C1.6), stored per label
year under `label_prize_minimums` in the discipline settings. Two uses:

- warnings(): what validate.py reports, without failing, for a Platinum or Gold race whose
  recorded table pays less than the Gold minimum (rule 7.1), covers fewer places than it,
  or differs between women and men (rule 6.5.2). A warning asks for the source to be
  checked; it is never a reason to change a recorded amount.
- project(): the "projected" prize money the dashboard shows beside the recorded tables.
  Each place of a Platinum or Gold race is, in this order:
    recorded   - this edition's recorded amount;
    previous   - the previous edition's recorded amount (same venue and distance, the
                 season before), raised to this year's Gold minimum for a Gold race;
    minimum    - the Gold minimum of rule 7.1 (for Platinum too: the floor a new Platinum
                 race must offer), or
    scaled     - the minimum scaled down where the race's own recorded prizes are below it
                 (a Platinum race that has always paid less, like Berlin), so the gap is
                 filled in proportion to what the race really pays.
  A projected place never exceeds the place above it. An entry with "places_complete":
  true says its recorded places are all the open prizes (Chicago pays places 6+ to US
  citizens only): nothing is projected beyond them. Projected amounts for a gap are a
  floor, not an estimate of what the race paid.
"""
import datetime
import re
import unicodedata

import wa

LABEL_TIERS = ("Platinum", "Gold")
TOP = 8                 # the regulations count prizes over the top 8 places
NEAREST_RATE_DAYS = 60  # without a rate for the race date, the nearest one this close is used


def minimums(cfg=None):
    return (cfg or wa.config()).get("label_prize_minimums") or {}


def gold_minimum(mins, year, distance):
    """The Gold table for a label year (a later year without one uses the latest), and its year."""
    years = sorted(int(y) for y in mins if re.match(r"^\d{4}$", str(y)))
    if not years:
        return [], None
    use = max([y for y in years if y <= int(year)] or [years[0]])
    return mins[str(use)]["gold"]["marathon" if distance == "marathon" else "other"], use


def usd_rate(rates, currency, day, nearest_days=NEAREST_RATE_DAYS):
    """US dollars per unit of the currency at the race date, or the nearest stored date."""
    if currency == "USD":
        return 1.0, day
    if currency in (rates.get(day) or {}):
        return rates[day][currency], day
    try:
        d0 = datetime.date.fromisoformat(day)
    except (TypeError, ValueError):
        return None, None
    best = None
    for d, cur in rates.items():
        if currency in (cur or {}):
            gap = abs((datetime.date.fromisoformat(d) - d0).days)
            if gap <= nearest_days and (best is None or gap < best[0]):
                best = (gap, cur[currency], d)
    return (best[1], best[2]) if best else (None, None)


def tables_by_sex(entry):
    places = entry.get("places")
    if isinstance(places, dict):
        return {"W": places.get("W") or [], "M": places.get("M") or []}
    if isinstance(places, list):
        return {"W": places, "M": places}
    return None


def money(x):
    return "$" + format(int(round(x)), ",")


def warnings(entry, race, mins, rates):
    """Rule warnings for one recorded table of a Platinum or Gold race (text, no prefix)."""
    tables = tables_by_sex(entry)
    if race.get("tier") not in LABEL_TIERS or not tables:
        return []
    year = int(race["startDate"][:4])
    m, myear = gold_minimum(mins, year, race.get("distance"))
    if not m:
        return []
    rate, _ = usd_rate(rates, entry.get("currency"), race["startDate"])
    out = []
    one = sexes_of(race)
    if len(one) == 1:
        tables = {"W": tables[one[0]], "M": tables[one[0]]}
    same = tables["W"] == tables["M"]
    for sex in (("W/M",) if same else ("W", "M")):
        table = tables["W" if sex in ("W/M", "W") else "M"]
        who = "" if same else ("women " if sex == "W" else "men ")
        if rate:
            low = ["%d: %s < %s" % (i + 1, money(table[i] * rate), money(m[i]))
                   for i in range(min(len(m), len(table))) if table[i] * rate + 0.5 < m[i]]
            if low and race["tier"] == "Gold":
                out.append("%sbelow the %d Gold minimum (rule 7.1) at place %s" % (who, myear, ", ".join(low)))
            elif low:
                out.append("%sbelow the %d Gold minimum at place %s: allowed only for a race that held a Platinum "
                           "label the year before (rules 2.3, 7.2)" % (who, myear, ", ".join(low)))
        if race["tier"] == "Gold" and len(table) < len(m):
            if entry.get("places_complete"):
                out.append("%spays %d place(s); the Gold minimum covers %d (rule 7.1)" % (who, len(table), len(m)))
            else:
                out.append("%sonly %d of the %d places the Gold minimum covers are recorded" % (who, len(table), len(m)))
    if not same:
        diff = [i + 1 for i, (a, b) in enumerate(zip(tables["W"], tables["M"])) if a != b]
        if len(tables["W"]) != len(tables["M"]):
            diff.append("count %d/%d" % (len(tables["W"]), len(tables["M"])))
        out.append("women's and men's tables differ at places %s (rule 6.5.2 asks for equal prize money; prizes "
                   "graded by finishing time can explain it, see places_note)" % ", ".join(map(str, diff)))
    return out


def _words(name):
    plain = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    return set(w for w in re.findall(r"[a-z]+", plain) if len(w) > 2) - {"marathon", "half", "the", "and"}


def previous_edition(race, races):
    """The same race the season before: same venue and distance; the name decides a tie."""
    season = int(race["startDate"][:4])
    cands = [r for r in races if int(r["startDate"][:4]) == season - 1 and r.get("venue") == race.get("venue")
             and r.get("distance") == race.get("distance")]
    if len(cands) > 1:
        scored = sorted(cands, key=lambda r: -len(_words(r["name"]) & _words(race["name"])))
        if len(_words(scored[0]["name"]) & _words(race["name"])) == len(_words(scored[1]["name"]) & _words(race["name"])):
            return None
        cands = scored[:1]
    return cands[0] if cands else None


SINGLE_SEX = {"W": re.compile(r"\b(women'?s?|ladies|female|femenin[oa]|feminin[eo]?)\b", re.I),
              "M": re.compile(r"\b(men'?s|male)\b", re.I)}


def sexes_of(race):
    """The sexes a race is run for: from its results, or a women's or men's race by name."""
    found = set(ev.get("gender") for ev in race.get("events") or [])
    if found & {"W", "M"}:
        return [s for s in ("W", "M") if s in found]
    for sex, rx in SINGLE_SEX.items():
        if rx.search(race.get("name") or ""):
            return [sex]
    return ["W", "M"]


def _usd_table(entry, race, rates):
    tables = tables_by_sex(entry) if entry else None
    if not tables:
        return None, None
    rate, day = usd_rate(rates, entry.get("currency"), race["startDate"], nearest_days=10000)
    if not rate:
        return None, None
    return {s: [x * rate for x in t] for s, t in tables.items()}, day


def project(race, entry, prev_race, prev_entry, mins, rates):
    """Projected prize table (US dollars, places 1 to 8 at most) of a Platinum or Gold race."""
    m, myear = gold_minimum(mins, int(race["startDate"][:4]), race.get("distance"))
    known, rate_day = _usd_table(entry, race, rates)
    prev, _ = _usd_table(prev_entry, prev_race, rates) if prev_entry else (None, None)
    # recorded places that are all the open prizes, this edition's or (without a table this
    # year) the previous edition's: nothing is projected beyond them
    complete = bool(entry.get("places_complete")) if known else bool(prev and prev_entry.get("places_complete"))
    gold = race.get("tier") == "Gold"
    out = {"minimumYear": myear, "sexes": sexes_of(race)}
    for sex in ("W", "M"):
        if sex not in out["sexes"]:
            out[sex], out["total" + sex], out["recorded" + sex] = [], 0, 0
            continue
        k = (known or {}).get(sex) or []
        p = (prev or {}).get(sex) or []
        base = k or p
        ratio = min([1.0] + [base[i] / m[i] for i in range(min(len(base), len(m))) if m[i]])
        if gold:
            ratio = 1.0  # a Gold race must pay the minimum whatever it paid before
        places = min(TOP, len(k or p)) if complete else min(TOP, max(len(m), len(k), len(p)))
        rows = []
        for i in range(places):
            if i < len(k):
                v, basis = k[i], "recorded"
            elif i < len(p):
                v, basis = p[i], "previous"
                if gold and i < len(m) and m[i] > v:
                    v, basis = m[i], "minimum"
            elif i < len(m):
                v, basis = round(m[i] * ratio, -2) if ratio < 1 else m[i], "minimum" if ratio == 1 else "scaled"
            else:
                break
            if rows and v > rows[-1]["usd"] and basis != "recorded":
                v = rows[-1]["usd"]
            rows.append({"usd": int(round(v)), "basis": basis})
        out[sex] = rows
        out["total" + sex] = sum(r["usd"] for r in rows)
        out["recorded" + sex] = sum(r["usd"] for r in rows if r["basis"] == "recorded")
    if known:
        out["currency"] = entry.get("currency")
        if entry.get("currency") != "USD":
            out["rateDate"] = rate_day
    if prev and any(r["basis"] == "previous" for s in out["sexes"] for r in out[s]):
        out["previous"] = {"id": prev_race["id"], "name": prev_race["name"], "date": prev_race["startDate"]}
    return out
