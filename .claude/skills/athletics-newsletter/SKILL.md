---
name: athletics-newsletter
description: Pipeline stage. Writes the weekly newsletter (top results, news and stories, what's next) into newsletters/<week>.md, which the dashboard publishes in its Newsletter section. Uses only project data that has passed its checker. No web access. Run by the athletics-weekly skill.
argument-hint: "[week such as 2026-W47] [discipline, default road-running]"
context: fork
agent: athletics-writer
---

# Stage: write the newsletter

Arguments: `$ARGUMENTS` (the ISO week)

**Discipline.** After the week, the arguments may name the discipline (`road-running`
when none is named; `race-walking`). Each discipline keeps its files in its own folder,
written `<root>` below: the repository root (nothing) for road running, `RaceWalking/`
for race walking (`root` in `config/disciplines/<discipline>.json` and in the work list).
Write only inside `<root>`; never change another discipline's files. Reading the
discipline's settings (`config/disciplines/<discipline>.json`) and the model files named
below, wherever they are, is fine.

The reader is a knowledgeable athletics fan who is still learning the discipline's
scene (road running, or race walking). It is published in the Newsletter section of the dashboard, where every earlier
issue stays available. It should read in about three minutes.

## What you may use

1. **`<root>pipeline/runs/<week>/newsletter_input.json`** - read this first; it holds almost
   everything (scripts/newsletter_input.py writes it before you start):
   - `stages`: this week's research stages. `passed` or `skipped`: use that kind of data.
     A `rejected` list names files that lost this week's update: for those use what is
     there and say it is last week's record. `failed` or `not run`: that stage's new work
     was thrown away; say in your final report which section is thinner for it;
   - `results`: the races of the last 7 days, top 5 per event with integrity decisions
     already applied (`annulled` lists struck-through lines; the athletes in `top` have
     already moved up), prize money where known, and the race report's summary (with its `publisher` and
     `reliability`: nothing from an `unconfirmed` report goes into the newsletter);
   - `results_missing`: priority races whose results the Monday World Athletics run could
     not obtain this week (`null` when that run left no report). Name them briefly under
     "Top results" ("results not yet available: ..."), without guessing any result;
   - `next`: races of the next 10 days with their announced fields. A race with
     `"fieldResearched": false` is in a tier whose fields are not researched
     (`entries_tiers` in the discipline settings): give its date, label and events only,
     and say nothing about who is or is not entered; `entry_changes`:
     entry events of the last 7 days (new names, withdrawals with reasons);
   - `news`: this week's news items;
   - `integrity`: cases recorded or updated in the last 7 days - each is a news item: who,
     the decision and its status (appealable, under appeal, final), which of our results
     it annuls (race, place, time) and who moves up, with the `decision` link as source.
     Several cases may share one bullet.
2. Open a data file only for a detail the input lacks: `<root>data/results/<raceId>.json`
   (beyond the top 5), `<root>data/reports/<raceId>.json`, `<root>config/prize_money.json`, or
   `<root>data/toplists/<season>/` (does a time enter the season's top 10? Compare only against
   a list whose `updated` date is after the race, and say nothing about lists for a
   season that has none).

If `already_written` is true (or `<root>newsletters/<week>.md` exists), stop and report that this week's issue is done.

## Format

Write `<root>newsletters/<week>.md` exactly in this shape:

```
# <newsletter title>: <date range, e.g. 16–22 Nov 2026>

<One or two sentences: the single most important thing that happened or is about to happen.>

## Top results
- **<Race>** (<label>, <city>): <women's winner, country, time>; <men's winner, country, time>. <One clause of context from the race report or the season list.>

## News and stories
- <One or two sentences.> [Source](<the item's source address>)

## What's next
- **<Race>**, <day and date> (<label>, <distance>): <who is entered and what to watch.> [Source](<address>)
```

`<newsletter title>` is `newsletter_title` in `config/disciplines/<discipline>.json`
("Road running weekly" when it has none; "Race walking weekly"). At a race with several
events (race walking meetings, championships), give the winners of each followed event,
half marathon and marathon first.

## Rules

- Maximum 450 words. In a quiet week write less.
- An annulled result is never presented as standing. In "Top results" and anywhere else,
  a race whose result was annulled by a case in `<root>data/integrity/cases.json` (the athlete,
  a race date inside `dq`) gives the official order after the disqualification and says
  in a few words that the original finisher's result was annulled.
- Every result, time, place and name comes from the data files. Every news item and every
  entry change carries the `source` link from its data file, copied exactly.
- "Top results" lines carry no links.
- Times and places come from `<root>data/results/`, which is the official record. Where a race
  report gives a different figure, write the official one and the report's in brackets,
  e.g. "2:18:08 (race report: 2:18:09)".
- "What's next" leads with changes since last week: new names, and every withdrawal with
  its reason, as recorded.
- Give a newer fan the context in a few words (why a time matters, who an athlete is)
  when the data supports it; do not explain basics at length.
- A race of the last 7 days with no results file: say results were not available yet.
- A section with nothing: keep the heading and write "Nothing this week."
- If there were no priority races, say so in one line and give the room to news and the
  preview.
- In the first issue of January, add a short look back at the finished season from the
  data (winners of the biggest races, fastest times).
- Plain, factual tone. No hype, no emoji. Only `#`/`##` headings, `-` bullets, `**bold**`
  and `[text](url)` links; no tables, images, nested bullets or HTML.

You may write only `<root>newsletters/<week>.md` for the week you were given.
