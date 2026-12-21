# Race walking tracker

The race walking part of the Athletics tracker. It uses the same scripts, weekly pipeline
and dashboard as road running (see the main [README](../README.md)), but all of its data
lives in this folder and never mixes with road running's.

Key events: **Half Marathon Race Walk** and **Marathon Race Walk** (the championship
distances from 2026). Also monitored: **10,000 m Race Walk**. The 20 km Race Walk is not followed: it is being
phased out.

## Use it on this PC

```
python scripts/fetch_all.py --build --discipline race-walking   # fetch and rebuild
python scripts/serve.py                                   # then open http://localhost:8765/?d=race-walking
python scripts/status.py --discipline race-walking        # what is gathered, what is missing
python scripts/validate.py --discipline race-walking      # check every file
```

Every script takes `--discipline race-walking`; without it, it works on road running.

## What is where

| Path | Purpose |
|---|---|
| `config/disciplines/race-walking.json` (repository root) | Settings: seasons, calendar queries, tiers, extra races, followed events, top lists, inclusion rule, dashboard labels |
| `RaceWalking/data/calendar/<season>.json` | Followed races of a season |
| `RaceWalking/data/results/<raceId>.json` | Top 20 per followed event |
| `RaceWalking/data/toplists/<season>/` | Season top 100: half marathon, marathon, 10,000 m |
| `RaceWalking/data/focus/<season>.json` | Yearly lists of athletes in focus |
| `RaceWalking/data/athletes/` | Profiles of the athletes in focus |
| `RaceWalking/data/reports/`, `entries/`, `team/`, `news/` | Researched data (weekly pipeline) |
| `RaceWalking/config/agencies.json` | Representative to agency map for race walkers |
| `RaceWalking/newsletters/<week>.md` | "Race walking weekly", one issue per ISO week |
| `RaceWalking/pipeline/runs/<week>/` | Handoff records of each weekly run |
| `RaceWalking/docs/DATA_GATHERING.md` | What is followed and why, inclusion criteria, sources |

## Weekly run

`/athletics-weekly race-walking` in Claude Code runs the same nine stages as road running,
with the prize-money stage skipped (little prize money is published for race walking;
`prize_money` in its settings is the one switch). The
weekly cloud routine uses `routine/race_walking_prompt.md`.

Announced fields are researched for Championship and Gold races only. World Athletics
previews of Gold meetings come out about three days before the race, after the Monday run,
so `/athletics-previews race-walking` (cloud routine: `routine/race_walking_previews_prompt.md`,
Thursday afternoon) picks them up in weeks with such a race and does nothing otherwise.
