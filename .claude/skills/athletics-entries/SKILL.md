---
name: athletics-entries
description: Pipeline stage. Tracks announced elite fields and withdrawals (with reasons) for the season's races - upcoming ones first, then earlier races as a backlog - in data/entries/<raceId>.json, keeping an append-only history. Run by the athletics-weekly skill, or alone for named races.
argument-hint: "[week such as 2026-W47, or race ids] [discipline, default road-running]"
context: fork
agent: athletics-researcher
---

# Stage: announced entries and withdrawals

Arguments: `$ARGUMENTS`

**Discipline.** After the week, the arguments may name the discipline (`road-running`
when none is named; `race-walking`). Each discipline keeps its files in its own folder,
written `<root>` below: the repository root (nothing) for road running, `RaceWalking/`
for race walking (`root` in `config/disciplines/<discipline>.json` and in the work list).
Read and write only inside `<root>`; never touch another discipline's files.

## What to do

1. Find your work list. If the arguments name race ids, do those. If they also say
   `preview` (the midweek preview run), the races start in the next few days: look first
   for the World Athletics preview of each (on worldathletics.org, published about three
   days before the race) and the organisers' or World Athletics' entry list, record who
   they name, and do nothing else. Otherwise read
   `<root>pipeline/runs/<week>/worklist.json`: `entries.upcoming` (races in the next six weeks,
   nearest first), `entries.just_run` (races run this week that have an entry list) and
   `entries.backlog` (races of the season already run whose announced field was never
   researched; most important first, as ordered in the work list). Upcoming races come first;
   work on the backlog with the time left. The work list holds only the tiers whose fields
   are researched (`entries_tiers` in the settings; race walking: Championship and Gold);
   do not research the races in `entries.not_researched`.
2. For each upcoming race, find who is announced and who has withdrawn. Look at the race's
   official website and press releases first, then World Athletics previews (recent ones
   are saved under `.cache/reports/` (`.cache/<discipline>/reports/` for disciplines other than road running)), the athlete's own verified social media for
   withdrawals, then major or specialist press.
3. Update `<root>data/entries/<raceId>.json`, creating it if it does not exist. The model is
   `data/entries/7235578.json` (a road running file; the format is the same in every discipline); the full rules are in section 3 of
   `docs/DATA_GATHERING.md`.
4. For each race in `just_run`: compare the announced list with
   `<root>data/results/<raceId>.json` (it holds the top 20 only). For an announced athlete who
   is missing and has no withdrawal recorded, search once for the reason and append a
   `withdrawn` event, or add to the file's `note` that they did not appear in the top 20,
   reason unknown.
5. For each race in `backlog`: reconstruct the field after the event. Find the elite
   field announcements from before the race (organiser's site and press releases, World
   Athletics preview, press) and record each athlete with the date of the source that
   named them; find withdrawals before the race and record each with its reason; then
   compare with the results as in step 4. Keep the events already in a file (for example
   a single recorded withdrawal) and add to them. When the search is done, set
   `"searched": "<today>"` in the file, even if no announced field was found (then
   create the file with an empty `entries` list and say so in `note`), so the race
   leaves the backlog.

## The file

```json
{
 "raceId": 7235578,
 "race": "the race name",
 "checked": "<today>",
 "note": "what is still missing, e.g. final start list not published yet",
 "entries": [
  {"name": "Yomif KEJELCHA", "nat": "ETH", "gender": "M", "pb": "1:59:41",
   "history": [
    {"date": "2026-07-02", "type": "announced", "reliability": "official", "note": "optional", "source": "https://..."},
    {"date": "2026-11-13", "type": "withdrawn", "reliability": "official",
     "reason": "Injury during his build-up; type not given.", "note": "optional", "source": "https://..."}
   ]}
 ]
}
```

## Rules that matter most

- **History is append-only.** Never delete, reorder or rewrite an existing event. Record
  every change by appending: `announced` (first time named), `confirmed` (named again in a
  newer source), `withdrawn`. If an athlete re-enters after withdrawing, append a new
  `announced` event; the withdrawal stays.
- `date` is when the announcement or withdrawal was made, not when you found it. If only
  the month is known, write `2026-08`.
- Every `withdrawn` event has a `reason` in the source's own terms (which injury, illness,
  visa, switched to another race). If none was given, write "No reason given." Never guess.
- When a better source confirms an entry, append a `confirmed` event with the better
  grade; do not edit the old event.
- `pb` is the athlete's best at the race distance, or "debut".
- Set `checked` to today on every file you review, even when nothing changed.

You may write only files matching `<root>data/entries/<number>.json`.
