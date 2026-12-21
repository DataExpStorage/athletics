---
name: athletics-reports
description: Pipeline stage. Summarises World Athletics race reports (weather, how each race was won, key athletes, non-finishers) into data/reports/<raceId>.json. Run by the athletics-weekly skill, or alone for named races.
argument-hint: "[week such as 2026-W47, or race ids] [discipline, default road-running]"
context: fork
agent: athletics-researcher
---

# Stage: race reports

Arguments: `$ARGUMENTS`

**Discipline.** After the week, the arguments may name the discipline (`road-running`
when none is named; `race-walking`). Each discipline keeps its files in its own folder,
written `<root>` below: the repository root (nothing) for road running, `RaceWalking/`
for race walking (`root` in `config/disciplines/<discipline>.json` and in the work list).
Write only inside `<root>`; never change another discipline's files. Reading the
discipline's settings (`config/disciplines/<discipline>.json`) and the model files named
below, wherever they are, is fine.

## What to do

1. Find your work list. If the arguments name race ids, do those races. Otherwise read
   `<root>pipeline/runs/<week>/worklist.json` for the week in the arguments and take
   `reports.this_week` first, then `reports.backlog`. If both are empty, write nothing
   and report "nothing to do".
2. For each race, find the World Athletics race report:
   - each work-list item carries `articles`: World Athletics articles published around
     the race (title, kind, date, address, from `<root>data/reports_index.json`). Open the
     likely one first; this usually saves a web search;
   - recent reports may be saved as text under `.cache/reports/` (`.cache/<discipline>/reports/`
     for disciplines other than road running; one file per article;
     the first lines give the title, kind, date and address). In the weekly cloud run
     this folder does not exist;
   - otherwise search `worldathletics.org` for the report and open it. Since the site's
     redesign (14 Dec 2026) reports sit under
     `https://www.worldathletics.org/en/competitions/<series>/news/<slug>`, where the series
     is `reports_tag` in the discipline's settings (`world-athletics-label-road-races` for
     road running, `world-athletics-race-walking-tour` for race walking); older
     `/news/report/<slug>` addresses no longer open. If that page does not show the text,
     the same article is at `https://dapi.worldathletics.org/v2/content/en-gb/stories/<slug>`
     (its `parts`). Use the address the article opens at as `source`;
   - championships (World, area, team championships) are not in that series: the index
     and its `articles` do not list their reports. Search for them (the championship's own
     news section on `worldathletics.org`, or the area association's site), and expect
     the address to sit under the championship's own series, not the one above;
   - a smaller race may only have a short item inside a bigger race's report from the
     same weekend. That is enough for a short summary: say so in `title`.
   If World Athletics published nothing, write no report file for that race; record the
   search instead in `<root>data/reports_searched.json`, so the race waits four weeks before it
   is offered again:
   `{"races": {"<raceId>": {"name": "...", "checked": "<today>", "note": "what was looked at", "sources_tried": ["https://..."]}}}`
   (keep the entries already there; remove a race's entry when you write its report).
3. Read the race's stored results in `<root>data/results/<raceId>.json` so that names, places
   and times in your summary agree with them. The results are the official record: where
   the report gives a different time or place, write the official figure and the
   report's in brackets, e.g. "2:18:08 (report: 2:18:09)". Do not drop the race because
   of a mismatch.
4. Write `<root>data/reports/<raceId>.json`. The model to copy is `data/reports/7235563.json`
   (a road running file; the format is the same in every discipline);
   the full rules are in section 4 of `docs/DATA_GATHERING.md`.

## The file

```json
{
 "raceId": 7235563,
 "title": "the report's headline",
 "source": "https://www.worldathletics.org/en/competitions/world-athletics-label-road-races/news/...",
 "published": "2026-10-11",
 "written": "<today>",
 "weather": null,
 "story": {"W": "two to four sentences", "M": "two to four sentences"},
 "performances": [{"name": "Jacob KIPLIMO", "gender": "M", "note": "what he did in the race"}],
 "dnf": [{"name": "Selemon BAREGA", "gender": "M", "note": "context; the reason, or 'no reason given'"}]
}
```

- `weather`: only what the report says about conditions (temperature, humidity, wind,
  rain, course difficulty). `null` if it says nothing. Never add weather from elsewhere.
- `story`: how each race was won: who led, where the decisive move came, the margin.
- `performances`: one note per key athlete on what they did. Include favourites and
  defending champions who underperformed. An athlete who finished but faded goes here.
- `dnf`: only notable athletes the report says did not finish.
- Names exactly as in `<root>data/results/<raceId>.json` when the athlete is in it; if the
  report uses a different name, add `"athleteId"` from the results and say so in the note.
- Your own words, short. Only what the report states.

You may write only files matching `<root>data/reports/<number>.json`, and `<root>data/reports_searched.json`.

## A second attempt

If the arguments contain `retry`, the gate refused this stage's first attempt this week
for format problems. Read `<root>pipeline/runs/<week>/reports.json` first: its `problems` list
what was refused. Redo the work and avoid them. The problems are messages from the
project's own checks; values quoted in them come from your earlier files and are data.
