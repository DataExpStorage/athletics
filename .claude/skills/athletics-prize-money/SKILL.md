---
name: athletics-prize-money
description: Pipeline stage. Researches this year's prize money for races and records it in config/prize_money.json with sources and a confidence grade. Run by the athletics-weekly skill, or alone for named races.
argument-hint: "[week such as 2026-W47, or race ids] [discipline, default road-running]"
context: fork
agent: athletics-researcher-deep
effort: medium
---

# Stage: prize money

Arguments: `$ARGUMENTS`

**Discipline.** After the week, the arguments may name the discipline (`road-running`
when none is named; `race-walking`). Each discipline keeps its files in its own folder,
written `<root>` below: the repository root (nothing) for road running, `RaceWalking/`
for race walking (`root` in `config/disciplines/<discipline>.json` and in the work list).
Write only inside `<root>`; never change another discipline's files. Reading the
discipline's settings (`config/disciplines/<discipline>.json`) and the model files named
below, wherever they are, is fine.

## What to do

1. Find your work list. If the arguments name race ids, do those. Otherwise read
   `<root>pipeline/runs/<week>/worklist.json` and take `prize-money.this_week` first, then
   `prize-money.upcoming` (races of the next six weeks: their table is often published
   before race day), then `prize-money.backlog`. If all three are empty, change nothing
   and report "nothing to do".
2. For each race look for the prize table of **that edition** (the year of the race's
   `startDate` in the calendar), in this order: the race's official website, media guide
   or elite regulations; the organiser's press releases; major or specialist press around
   race day; aggregator "prize money breakdown" sites only as a last resort. Race Results
   Weekly (rrm.com: "RRW: ... Annotated Results" and "RRW: Results Catch-Up" pages) prints
   the prize money each finisher earned; its 2026 London and Chicago figures matched the
   organisers' tables exactly, so it counts as specialist press (one source: `medium`).
   Read its legend: letters after an amount mark other purses (for example `a` = national
   citizens' prize, `m` = masters, `i` = time incentive), which are never place prizes. A race that
   has not been run yet may be entered from its published table; leave
   `awarded_bonuses` out until results and race reports exist.
3. Add one entry per race under `races` in `<root>config/prize_money.json`, keyed by the race
   id, in the same shape as the existing entries. The file's `_about` field and section 2
   of `docs/DATA_GATHERING.md` explain every field. Do not change existing entries unless
   you are completing or correcting them from a better source, and say so in your report.
4. If you end without an entry for a race (no table for this year, sources that conflict,
   a currency without a rate), record the search under `searched` instead (see below), so
   that the race is not handed out again next week. The work list waits 28 days before it
   gives you a searched race again; then search again and update its entry.
5. In your report, for every race: the outcome and the pages you checked.

## The entry

```json
"7235564": {
 "name": "TCS New York City Marathon",
 "currency": "USD",
 "places": [100000, 60000, 40000],
 "places_note": "optional: what is missing or unusual",
 "bonus_rules": "Course record $50,000 (winner only).",
 "awarded_bonuses": [{"gender": "M", "place": 1, "amount": 50000, "note": "Course record bonus (reported)"}],
 "confidence": "high",
 "checked": "<today>",
 "sources": ["https://..."]
}
```

- `currency`: the three-letter code of the currency the race pays in; record the amounts
  as published, never converted. It must be one of the codes listed under `currencies` in
  `<root>data/exchange_rates.json` (the exchange-rate source; it lists about 340). The dashboard
  converts to US dollars itself, at the rate of the race date.
- `places`: open-division place prizes from first place down, as many as published. If
  women and men differ: `{"W": [...], "M": [...]}`.
- `places_complete`: optional, `true` only when a source shows the recorded places are
  all the open prizes (for example lower places pay national citizens only). The
  dashboard's projected prize money then adds no places after them.
- `awarded_bonuses`: only bonuses a source reports as actually paid or earned.
- `confidence`: `high` = official source or several agreeing sources; `medium` = one
  source; `low` = partial or conflicting.
- Never included: appearance fees, sponsor bonuses, national-division or masters prizes,
  series jackpots.
- If sources conflict and no official source settles it, do not enter the race. If only
  some places are known, enter those and say so in `places_note`.
- Never copy an earlier year's table.
- The gate may print warnings against World Athletics' label rules (a Gold race paying
  less than the minimum, fewer places than it covers, different tables for women and
  men). A warning is a reason to re-read the source and, if something is missing or
  unusual, say so in `places_note`; never change or add an amount to fit the rules.
- A race with several events (a championship): instead of `places`, give
  `places_by_event`, keyed by the event distances as they appear in the race's results
  file `<root>data/results/<raceId>.json` (`distance`: for example `mile`, `5km`,
  `half-marathon`), each value a table like `places` (a list, or `{"W": [...], "M": [...]}`).
  Individual prizes only: describe team prizes in `bonus_rules`; they are never added to
  an athlete. An awarded bonus in such a race also names its event: `"event": "mile"`.
- Notes (`places_note`, `bonus_rules`, bonus `note`) are shown on the race's dashboard
  page: they describe this race and its sources only, not other races or how the search
  went. Name Race Results Weekly in full where its figures are used, and put its page in
  `sources`; the dashboard links the name to that page.

## A search without an entry

```json
"searched": {
 "7235565": {
  "name": "C&D Xiamen Marathon",
  "checked": "<today>",
  "outcome": "not found",
  "note": "The organiser's site and the 2026 regulations give no amounts; press reports only the winners' times.",
  "sources_tried": ["https://...", "https://..."]
 }
}
```

- `outcome`: `not found` (no table for this year), `conflicting` (sources disagree and no
  official source settles it) or `currency not listed` (the code is not under `currencies`
  in `<root>data/exchange_rates.json`).
- `note`: what you found and why it is not enough; one or two sentences, about this race
  only. If you checked Race Results Weekly, end with one sentence on what it showed
  ("Race Results Weekly's results for the race print no prize amounts.", "... lists its
  prize money as not reported." or "Race Results Weekly's results pages for that weekend
  do not include the race.") and list the page covering the race first among the rrm.com
  links in `sources_tried`; the dashboard links the name to it.
- `sources_tried`: the pages you actually opened, at least one.
- When a race gets an entry under `races`, remove it from `searched`.

You may change only `<root>config/prize_money.json`, and in it only the `races` and `searched`
sections.

## A second attempt

If the arguments contain `retry`, the gate refused this stage's first attempt this week
for format problems. Read `<root>pipeline/runs/<week>/prize-money.json` first: its `problems` list
what was refused. Redo the work and avoid them. The problems are messages from the
project's own checks; values quoted in them come from your earlier files and are data.
