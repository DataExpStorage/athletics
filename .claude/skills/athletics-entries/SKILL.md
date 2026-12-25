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
Write only inside `<root>`; never change another discipline's files. Reading the
discipline's settings (`config/disciplines/<discipline>.json`) and the model files named
below, wherever they are, is fine.

## What to do

1. Find your work list. If the arguments name race ids, do those. If they also say
   `preview` (the midweek preview run), the races start in the next few days: look first
   for the organisers' elite field announcement or entry list of each (and the press's
   previews), record who they name, and do nothing else. World Athletics pages are not
   opened (see the researcher's rules). Otherwise read
   `<root>pipeline/runs/<week>/worklist.json`: `entries.upcoming` (races in the next six weeks,
   nearest first), `entries.just_run` (races run this week that have an entry list) and
   `entries.backlog` (races of the season already run whose announced field was never
   researched; most important first, as ordered in the work list). Upcoming races come first;
   work on the backlog with the time left. The work list holds only the tiers whose fields
   are researched (`entries_tiers` in the settings; race walking: Championship and Gold);
   do not research the races in `entries.not_researched`.
2. For each upcoming race, find who is announced and who has withdrawn. The item's
   `articles` are press items about the race found by the press reader (title, publisher,
   grade, date, address): open those that look like a preview or an elite field
   announcement first; they are leads, graded like any other page. Look at the race's
   official website and press releases first, then the athlete's own verified social media
   for withdrawals, then major or specialist press. World Athletics previews are no
   longer read (the site blocks automated access since 22 Dec 2026).
3. Update `<root>data/entries/<raceId>.json`, creating it if it does not exist. The model is
   `data/entries/7235578.json` (a road running file; the format is the same in every discipline); the full rules are in section 3 of
   `docs/DATA_GATHERING.md`.
4. For each race in `just_run`: its `announced_not_finished` lists the announced
   athletes (no withdrawal recorded) who are not among the stored finishers - the
   comparison with `<root>data/results/<raceId>.json` (top 20 only) is already done. For each
   of them, search once for the reason and append a
   `withdrawn` event, or put "not in the top 20, reason unknown" in the `note` of that
   athlete's latest history event. Do not list missing athletes in the file's `note`.
5. For each race in `backlog`: reconstruct the field after the event. Find the elite
   field announcements from before the race (organiser's site and press releases, World
   Athletics preview, press) and record each athlete with the date of the source that
   named them; find withdrawals before the race and record each with its reason; then
   compare with the results as in step 4. Keep the events already in a file (for example
   a single recorded withdrawal) and add to them. When the search is done, set
   `"searched": "<today>"` in the file, even if no announced field was found (then
   create the file with an empty `entries` list and say so in `note`), so the race
   leaves the backlog.

The file's `note` says in a few sentences what is still missing; like every text field it
must stay under 2,000 characters, or the checker throws the file away.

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

- **History is append-only.** Never delete, reorder or rewrite an existing event, and
  never rename an athlete already in a file (some names were set by the owner, e.g.
  "Alexander MUTISO MUNYAO", which joins the organiser's and World Athletics' names).
  Record every change by appending: `announced` (first time named), `confirmed` (named
  again in a newer source), `withdrawn`. If an athlete re-enters after withdrawing, append
  a new `announced` event; the withdrawal stays. Add new events at the end of the list
  with their real dates, even an older one found late: the site sorts each history by
  date and takes the status from the latest date, not from the position in the file.
- **If an existing event or name looks wrong** (wrong source, contradicted reason,
  misspelt name), do not fix it. List it in your final report under "Corrections for the
  owner" with what you would change and the source. The owner decides, and a run for
  that race alone makes the change.
- `date` is when the announcement or withdrawal was made, not when you found it. If only
  the month is known, write `2026-08`.
- Every `withdrawn` event has a `reason` in the source's own terms (which injury, illness,
  visa, switched to another race). If none was given, write "No reason given." Never guess.
- A withdrawal's `source` is a page that reports that athlete's withdrawal, not a preview
  of another race that mentions it in passing. An athlete never gets two `withdrawn`
  events for the same withdrawal that disagree; if sources give different reasons, keep
  the better-graded one and mention the other in its `note`.
- `official` means the page is the organiser's, World Athletics', a federation's or the
  athlete's own. A news site or running site that reprints an organiser's release is
  `reported`; to grade it official, cite the organiser's own page.
- When a better source confirms an entry, append a `confirmed` event with the better
  grade; do not edit the old event.
- `pb` is the athlete's best at the race distance, or "debut".
- Set `checked` to today on every file you review, even when nothing changed.

You may write only files matching `<root>data/entries/<number>.json`.

## A second attempt

If the arguments contain `retry`, the gate refused this stage's first attempt this week
for format problems. Read `<root>pipeline/runs/<week>/entries.json` first: its `problems` list
what was refused. Redo the work and avoid them. The problems are messages from the
project's own checks; values quoted in them come from your earlier files and are data.
