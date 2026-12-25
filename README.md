# Athletics tracker

A personal dashboard and weekly newsletter for following athletics. Data comes from the
public World Athletics website. Two disciplines are covered, each with its own data,
newsletter and weekly run, on the same scripts, pipeline and dashboard:

- **Road running** (files at the repository root): the season's Platinum and Gold label
  races, the World Marathon Majors, championship road races and 15 consistently fast
  "extra" races.
- **Race walking** (all files under [`RaceWalking/`](RaceWalking/README.md)): World
  Athletics and area championships, the Race Walking Tour and three deep Japanese races;
  key events Half Marathon and Marathon Race Walk, with 10,000 m monitored (20 km is
  not followed).

The dashboard has a switch between the two; their data never mix.

## Use it on this PC

**Every Monday, around 10:00 Madrid time** (before the weekly cloud routine at 13:00 Madrid time):
with Chrome open and the Claude extension connected, open Claude Code in this folder and
type

```
/athletics-browser-fetch road-running
/athletics-browser-fetch race-walking
```

one after the other (wait for the first one's report). Chrome must be allowed to download
several files from www.worldathletics.org (chrome://settings/content/automaticDownloads;
set once). Each reads the World Athletics
calendar, results and top lists in a Chrome tab, checks and pushes them, and reports what
was and was not obtained ("10 priority races due this week, results for 5; missing: ...").
The report is kept in `data/browser_fetch/<week>.json` (race walking: under
`RaceWalking/`). Why: since 22 Dec 2026 World Athletics shows a bot check to automated
requests (see "Things to know").

```
python scripts/fetch_all.py --no-wa --build   # press feeds, rates, AIU; rebuild the site data
python scripts/serve.py                       # open the dashboard at http://localhost:8765
```

Every script works on road running unless given `--discipline race-walking`
(for example `python scripts/fetch_all.py --build --discipline race-walking`).

Needs Python 3.7 or newer; no extra packages.

## What is where

| Path | Purpose |
|---|---|
| `config/disciplines/road-running.json` | Season, label tiers to follow, Marathon Majors, extra races (by World Athletics event ID), limits, dashboard labels |
| `config/disciplines/race-walking.json` | The same for race walking; its `root` (`RaceWalking`) is the folder all its files live in |
| `RaceWalking/` | Race walking's data, newsletters, research config and run records |
| `scripts/wa.py` | Everything that knows how World Athletics pages are built |
| `scripts/fetch_*.py` | Calendar, race results, season top lists, athlete profiles → `data/` |
| `scripts/build_index.py` | Merges `data/` and `newsletters/` into `site/data/` |
| `site/` | The dashboard (static page) |
| `newsletters/` | One Markdown file per week; all of them are shown in the dashboard's Newsletter section |
| `routine/newsletter_prompt.md` | Instructions for the weekly Claude run that writes the newsletter (road running) |
| `routine/race_walking_prompt.md` | The same for race walking |
| `.github/workflows/` | Weekly data update and publishing of the dashboard |

## Things to know

- World Athletics has no official public data feed. The scripts read the same pages and
  site endpoints a browser does, slowly (at most one request per second, one every six
  seconds for profiles). If the site changes, the fix belongs in `scripts/wa.py`. The site
  was relaunched on 14 Dec 2026; the scripts were adapted the same day. The season top
  lists come from the top-lists page's server action since 15 Dec 2026 (see
  `scripts/fetch_toplists.py`). Athlete profiles no longer show the **representative**
  (the last one read is kept, shown as reported); to be reviewed once WA finishes its
  rollout. Fetches that do not add up (a calendar that lost races, a profile page without
  its table, a multi-day race without its main distance) are refused rather than saved.
- **Downscaled since 22 Dec 2026.** World Athletics answers every automated request with
  a bot check ("Challenge Validation" page), and asking for access is not an option. So:
  - the calendar, race results and top lists are read in the owner's Chrome on Monday
    (`scripts/browser_fetch.py`, `scripts/browser/collect.js`, skill
    `athletics-browser-fetch`): a few dozen requests a week, five seconds apart, within
    the caps `browser_max_requests` and `browser_max_rounds` in the discipline settings;
    it stops at the first refusal and never interacts with the check;
  - the GitHub Monday run fetches only the press feeds, exchange rates and AIU tables
    (`fetch_all.py --no-wa`);
  - athlete profiles are no longer fetched: the stored ones are kept as they are, with
    the date they were read (`profiles.yml` is disabled). Rebuilding profiles from race
    results and other sources is a later project;
  - World Athletics race reports and news are no longer read, and the research agents do
    not open World Athletics pages. Race reports are summarised from organisers and the
    press instead; the stage restarts when its `paused` line in `pipeline/stages.json` is
    removed.
- Before 22 Dec 2026 the site already refused bulk requests for athlete profiles. Profiles are collected in small
  batches (8 athletes, 40 pages, twice a day) for the **athletes in focus**: a yearly list of top finishers
  of the priority races and leaders of the season lists who beat last year's 20th mark
  (`data/focus/<season>.json`, built by `scripts/update_focus.py`). The list grows during
  the year, is reduced to a final list at the end of it, and that final list is kept up
  to date for one more year. `python scripts/profile_batch.py --log` shows how the
  batches went; a profile that is no longer refreshed is marked as such.
- To follow a race outside the Platinum and Gold tiers, add it to `extra_races` in
  `config/disciplines/road-running.json` with its World Athletics event ID (the number in its results URL).
- Prize money is not published by World Athletics. It is entered by hand in
  `config/prize_money.json` from organisers and press, with sources and a reliability
  grade. Season totals per athlete count only races that have an entry, and never include
  appearance fees or sponsor bonuses.
- Announced entries and withdrawals live in `data/entries/<raceId>.json`, one record per
  athlete with an append-only history (announced, confirmed, withdrawn with reason), each
  event graded official / reported / unconfirmed with its source. They are researched by
  the weekly Claude run, not fetched automatically. The site shows them on the Running
  next page, on each race page and on each athlete's page.
- Race reports: `data/reports/<raceId>.json` holds a short summary, written in our own
  words, of a race report by the organiser or the press (World Athletics until 22 Dec 2026;
  each names its publisher and reliability): weather, how each race was won, notes on
  key athletes and notable non-finishers. The report texts themselves are never stored.
- Seasons: `config/disciplines/road-running.json` lists the seasons followed. Calendars and top lists are
  stored per season; a season is fetched from the October before it until the end of the
  following January. Earlier seasons stay in the repository and in the dashboard's
  season selector. See `docs/SPECIFICATION.md` and `docs/DATA_GATHERING.md`.
- Personal, non-commercial use. Every page links back to the World Athletics source.

## The weekly pipeline

The weekly work runs as ten stages, each a skill in `.claude/skills/` with a checker
after it: fetch, press (English titles for the press review), news, integrity, reports, prize-money, entries, team, newsletter, publish. In
Claude Code, run `/athletics-weekly` in this folder (road running) or
`/athletics-weekly race-walking`. A single stage can be run alone, for example
`/athletics-reports 7235563`. A run works on one discipline and may change nothing outside
that discipline's folder. See section 9 of `docs/SPECIFICATION.md`.

- `python scripts/check_stage.py summary` shows the state of this week's run.
- `python scripts/validate.py` checks every researched and fetched file.
- Stages, their permitted files and checks: `pipeline/stages.json`.

## Publishing (one-time setup)

1. Create a repository on GitHub and push this folder to its `main` branch.
2. Repository Settings → Pages → Source: **GitHub Actions**.
3. Schedule a weekly Claude run that follows `routine/newsletter_prompt.md`. Give it
   access to this one repository only, with permission to write contents but **not** to
   change workflows.
   Schedule it after the owner's Monday browser run (it runs at 13:00 Madrid time,
   `CRON_TZ=Europe/Paris 0 13 * * 1`): the run stops if the World Athletics data was not
   pushed that day.

## Safety of the automation

- The researched files (prize money, entries, reports, teams, newsletters) are treated as
  untrusted input. `scripts/validate.py` checks them, and the site is not built unless
  they pass.
- No secrets are used anywhere: the project sends nothing and logs in to nothing. The
  newsletter is simply a page of the dashboard.
- The dashboard only follows `http(s)` links from data and has a content security policy,
  so data cannot run scripts in the browser.
