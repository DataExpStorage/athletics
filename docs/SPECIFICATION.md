# Athletics Tracker: project specification

Version of 16 November 2026. Describes the project as built, what is still to be set up,
and what is planned. The companion document
[DATA_GATHERING.md](DATA_GATHERING.md) specifies the research work that has to continue
by hand or by a scheduled Claude run.

## 1. Purpose

A personal resource for following the sport of athletics that gives a clearer overall
picture than the World Athletics website:

- an interactive dashboard with an overview and drill-down to race and athlete level;
- a weekly newsletter with the important results and news, published in its own section
  of the dashboard, where every earlier issue stays available. There are no
  notifications: the owner reads it on the site.

Constraints:

- No cost beyond the owner's existing Claude Pro subscription. Everything else uses free
  tiers (GitHub).
- Personal, non-commercial use. Every page links back to its source.
- Data comes from the public World Athletics website plus open web research.

## 2. Scope

The owner divides athletics into four groups: Olympic track and field, race walking,
cross country, and road running. **Road running** (phase 1) and **race walking** (phase 2,
November 2026) are built. Race walking is described in
[RaceWalking/docs/DATA_GATHERING.md](../RaceWalking/docs/DATA_GATHERING.md); this
document describes road running, and the parts both share (section 3a).

Priority races for a season ("the priority set"):

| Group | 2026 count | How identified |
|---|---|---|
| World Athletics Platinum Label road races | 20 | Label level `Platinum` in the label road races calendar |
| World Athletics Gold Label road races | 41 | Label level `Gold` |
| Championship road races | 1 | Listed by hand in `config/disciplines/road-running.json` (`extra_races`) |
| Extra races (consistently fast) | 15 | 13 label races matched by name each season (`extra_label_races`); Hamburg Marathon, Lille 10 km and Herzogenaurach 10 km have no label and are added by hand each year (`extra_unlabelled_races`, `extra_races`). Herzogenaurach had no 2026 edition |

The seven World Marathon Majors (Tokyo, Boston, London, Sydney, Berlin, Chicago, New York)
are all Platinum and are flagged by event ID in `config/disciplines/road-running.json` (`majors`).

2026 split of the 61 label races by distance: marathon 39 (14 Platinum, 25 Gold), half
marathon 16 (5 + 11), 10 km 4 (0 + 4), other 2 (a Platinum 5 km, a Gold 25 km).

The extra races were chosen from the 2022-2026 season lists: races outside the Platinum
and Gold tiers that produced top-100 marks in most years and a good share of the top 20
(10 km: Valencia, Castellón, Lille, Herzogenaurach, Brașov; half marathon: Lisbon
(March), Berlin, Buenos Aires, Antrim Coast, Marugame, Málaga; marathon: Hamburg,
Seville, Dubai, Barcelona, Frankfurt). They have the tier "Extra" on the dashboard, are
covered by the weekly research like the other races, and only their winners (at the
race's main distance) count for the athletes in focus; faster finishers are picked up by
the season lists.

Any other race can be added through `extra_races` with its World Athletics event ID.

### Seasons

The project is continuous: it runs on into 2027 and later seasons, and earlier seasons
stay in the repository and on the dashboard.

- `config/disciplines/road-running.json` lists the seasons followed (`seasons`, currently 2026 and 2027).
  Starting a new season means adding its year there, plus that year's championship
  races under `extra_races`. Nothing else has to be reset.
- A season is **active** from 1 October of the year before (its calendar is published in
  advance, and January races need attention in December) until 31 January of the year
  after (late results and corrections). Only active seasons are fetched.
- Calendars and top lists are stored per season (`data/calendar/<season>.json`,
  `data/toplists/<season>/`). Results, entries, reports and prize money are stored per
  race; a race's World Athletics id is new every year, so one race in two seasons is two
  records.
- Marathon Majors are recognised by name (a Platinum marathon whose name contains one of
  the names in `majors`), so the list carries over from year to year. It needs editing
  only if the series itself changes.
- The priority set is whatever is Platinum or Gold in that season: races can gain or
  lose a label from one year to the next.
- The dashboard has a season selector. Upcoming races, Running next and the newsletter
  work across the year boundary: in December they include the January races of the next
  season, once those are known.
- The site opens on the current year's season. A season picked in the selector is kept
  until the year it was picked in ends, so from 1 January everyone opens on the new
  season.
- One page per athlete, covering every season: the selector does not change it.
  Priority races has a season picker (newest season first, each with its known prize
  money); All results has a card per season, newest first; Race Reports and
  Announcements and Withdrawals run newest first across seasons; Season bests (athletes
  without a full profile) is one table that gains a line per season and distance. The
  selector sets the season of the Overview, Races, distance lists, Latest runs and the
  prize money page.
- Profiles keep every season's results they have read (`resultsBySeason`). World
  Athletics shows the current season only, so a refresh replaces that season, keeps the
  earlier ones, and never replaces a stored list with an empty one.

Limits found when building this:

- The World Athletics label page serves one season only, its latest; the site's own
  season switch works only in a browser. Each update stores the season the page shows
  from the page, and every other active season from the World Athletics calendar search
  filtered to the label road races (group 3775), which lists any season with the same
  label levels. Since 30 November 2026 this gives the 2027 calendar while the page still
  shows 2026; a check that day rebuilt the 2026 calendar from the search identically
  (77 races), except the country code, which the search leaves out and the script takes
  from the venue.
- Fast races without a label (tier Extra, `extra_races`) still have to be added by hand
  for each season, once their World Athletics event id exists.

## 3. Architecture

```
                 World Athletics website                 Organisers, press
                          |                                     |
          scripts/fetch_*.py (automatic)          research (Claude, weekly or on request)
                          |                                     |
                          v                                     v
   data/calendar/, results/, toplists/,          config/prize_money.json, data/entries/,
   athletes/                                      data/reports/, newsletters/
                          \                                     /
                           scripts/build_index.py  ->  site/data/
                                         |
                           site/ (static dashboard, including the newsletter)
                                         |
                               GitHub Pages / local
```

Two kinds of data, kept strictly apart:

- **Fetched data** is produced by scripts from World Athletics pages and can be
  regenerated at any time.
- **Researched data** needs reading and judgement (prize money, announced entries, race
  report summaries, the newsletter). It is written by hand or by a Claude run, always
  with sources, and cannot be regenerated. See DATA_GATHERING.md.

Technology: Python 3.7+ standard library only (no packages to install); a static site in
plain HTML, CSS and JavaScript with no build step; git for storage and history.

## 3a. Disciplines

Each discipline has a settings file, `config/disciplines/<discipline>.json`, and a
folder for its files (`root` in the settings): the repository root for road running,
`RaceWalking/` for race walking. Inside that folder the layout is the same: `data/`,
`newsletters/`, `config/prize_money.json`, `config/agencies.json`, `pipeline/runs/`.

- Every script takes `--discipline <discipline>` (or the `ATHLETICS_DISCIPLINE`
  environment variable); without it, it works on road running. `scripts/wa.py` resolves
  the discipline and its paths; no other script builds a data path by itself.
- The calendar source is chosen per discipline: the label road races calendar
  (`/en/api/odm-calendar/3775`) for road running; the World Athletics calendar search
  (`/en/api/competitions`, any date range, by series and ranking category, with the Tour
  levels from `/en/api/odm-calendar/3692`) for race walking.
- Multi-day results pages: the page serves its first day; the other days are read through
  the page's server action (`getCompetitionResultsView`, id read from the page's scripts).
  If that fails, only the first day is read, as before.
- Race reports are listed by the discipline's content-API tag (`reports_tag`).
- Results keep only the events listed in `events` (race walking); road running keeps all
  and guesses the distance from the event name.
- The rule for athletes in focus is set per discipline in `profile_rule`, with limits
  by tier, by championship class and per season list.
- The dashboard is built per discipline into `site/data/<discipline>/`, with
  `site/data/disciplines.json` listing what has been built; the header switch reloads
  the page with `?d=<discipline>`. Labels, distances, tiers, colours, personal-best and
  honours rules come from `display` in the settings.
- The weekly pipeline runs one discipline at a time. `pipeline/stages.json` paths are
  relative to the discipline's folder, and the checker rejects any change outside it.
  Stages a discipline does not use are listed under `disciplines` (race walking skips
  prize money).

## 4. Repository layout

| Path | Contents |
|---|---|
| `config/disciplines/road-running.json` | Seasons followed, tiers followed, Majors, extra races, distance overrides, top list distances, limits, the label rules' minimum prize money (`label_prize_minimums`) |
| `config/prize_money.json` | Researched prize money per race, in the race's own currency |
| `scripts/prize_rules.py` | World Athletics label rules on prize money (Label Road Races Regulations, C1.6): warnings for `validate.py` and the projected prize money of Platinum and Gold races for the dashboard |
| `scripts/fetch_rates.py` | Exchange rate of each non-USD prize currency on its race date → `data/exchange_rates.json` (one source: currency-api daily rates) |
| `scripts/fetch_integrity.py` | Athletics Integrity Unit tables (first-instance decisions, pending appeals, appeal decisions, news archive) → `data/integrity/aiu.json`; decision PDFs of athletes in our data as text → `data/integrity/decisions/` |
| `scripts/wa.py` | The only module that knows how World Athletics pages are built: polite fetching, cache, parsing helpers |
| `scripts/fetch_calendar.py` | Label calendar → `data/calendar/<season>.json` |
| `scripts/fetch_results.py` | Results of races run → `data/results/<raceId>.json` |
| `scripts/fetch_toplists.py` | Season top 100 per distance and gender → `data/toplists/<season>/`, through the top-lists page's server action since the redesign of 14 Dec 2026 (see section 5) |
| `scripts/update_focus.py` | Yearly lists of athletes in focus → `data/focus/<season>.json` |
| `scripts/fetch_athletes.py` | Profiles of the athletes in focus → `data/athletes/<athleteId>.json` |
| `scripts/profile_batch.py` | One scheduled batch of profiles: fetch, check, commit, log |
| `scripts/fetch_reports.py` | Saves recent World Athletics report texts to the local cache for reading; `--index-only` keeps their titles, dates and addresses (no text) in `data/reports_index.json` |
| `scripts/fetch_press.py` | The press reader: reads the news feeds in `config/press_sources.json` and keeps 21 days of items about the athletes in focus, races near today and road running in `data/press_index.json` (titles, links, dates, short summaries; no article text), each with the day it was first seen; writes the week's new items to `data/press/<ISO week>.json`, the weekly press review |
| `scripts/test_press_matching.py` | Tests the press reader's race matching with genuine and lookalike titles; run by GitHub Actions on every run |
| `scripts/fetch_all.py` | Runs every fetch script in order with one summary; a failed core fetch (calendar, results, focus) fails, an optional one warns |
| `scripts/publish.py` | The publish stage: gate, build, one commit, rebase on origin/main, push (never forced) |
| `scripts/integrity_prepare.py` | Copies AIU status changes and filed appeals into `cases.json` before the integrity researcher starts |
| `scripts/newsletter_input.py` | Gathers the newsletter's inputs, with integrity decisions applied, into `pipeline/runs/<week>/newsletter_input.json` |
| `scripts/build_index.py` | Merges everything into `site/data/site.json` and `site/data/athletes/` |
| `scripts/status.py` | Lists, per race, what has been gathered and what is missing; `--json` gives the pipeline's work list |
| `scripts/validate.py` | Format and content checks for researched and fetched files |
| `scripts/check_stage.py` | The checker between pipeline stages; writes the handoff records |
| `pipeline/stages.json` | The stages: order, permitted files, checks, dependencies |
| `pipeline/runs/<week>/` | Handoff records and work list of each weekly run |
| `.claude/skills/athletics-*/` | One skill per stage, the reviewer skill and the coordinator |
| `.claude/agents/athletics-*.md` | The researcher, writer and checker subagents with their tool limits |
| `data/news/<week>.json` | The week's news items with sources, input to the newsletter |
| `data/integrity/cases.json` | Researched doping and integrity decisions that annul results we hold, with their appeals |
| `scripts/serve.py` | Local preview at http://localhost:8765 (served without caching, so a refresh always shows the latest build) |
| `config/agencies.json` | Maps a World Athletics representative to an agency, by website or by name |
| `data/team/<athleteId>.json` | Researched coach and shoe sponsor per athlete |
| `data/entries/<raceId>.json` | Researched announced entries and withdrawals |
| `data/reports/<raceId>.json` | Researched summaries of race reports |
| `newsletters/<ISO week>.md` | One newsletter per week |
| `routine/newsletter_prompt.md` | Instructions for the weekly Claude run |
| `site/` | The dashboard (`index.html`, `app.js`, `style.css`); `site/data/<discipline>/` is generated and not committed |
| `RaceWalking/` | Race walking: the same layout as the road-running folders above (`data/`, `newsletters/`, `config/`, `pipeline/runs/`), plus its README and `docs/DATA_GATHERING.md` |
| `.github/workflows/update.yml` | Weekly data update, site build and publication |
| `.cache/` | Downloaded pages and report texts; never committed |

## 5. Fetched data

World Athletics relaunched its site on 14 December 2026. Since then the data is read from
the site's own JSON endpoints (calendar, report texts) or from the data embedded in its
pages (the React Server Components stream: `wa.rsc_items`, `wa.rsc_find`,
`wa.rsc_texts`). All addresses are under `https://www.worldathletics.org/en/`. No key or
login is involved.

| Data | Source page | Stored | Notes |
|---|---|---|---|
| Calendar | `/en/api/odm-calendar/3775?season=<season>&competitionSerieSlug=world-athletics-label-road-races` (the calendar of the label road races page) | id, name, venue, country, dates, tier, Major flag, distance | One request per season. The calendar has no distance field: distance is derived from the race name, with overrides in `config/disciplines/road-running.json`. A download whose race count does not match the calendar's own totals, or that loses more than a fifth of a season's races, is refused and the stored calendar kept. More races and new label levels are expected during a season and are saved; every change (race added, removed, moved, re-labelled) is recorded in the file's `changes` (kept 90 days) and goes into the weekly report through the work list. A race that leaves the calendar after its results were stored is kept (`notInCalendar`). A label level in neither `tiers` nor `label_levels_known` is reported on every run |
| Results | `/en/competitions/calendar-results/results/<raceId>` | Per event: top 20 with place, time, name, nationality, athlete id, records; number of finishers | The page serves the first day only: a multi-day race whose own distance is not on it is not saved (read by hand); stored events of other days are kept. Where a race lists its elite field and a second field separately, they are merged and re-ranked by time |
| Top lists | `/en/stats/top-lists`, server action `getTopListsData` (since 15 Dec 2026; formerly `/records/toplists/...`) | Top 100, best time per athlete | Marathon, half marathon, 10 km. The page loads lists through a Next.js server action; the script calls it the same way (season, senior, world, all results, 100 a page). Its id changes with each deploy: the id used is stored in each list, and on a 404 the current one is read from the page's scripts. The action also returns marks from courses that are not record-eligible, which the old lists left out: they are recognised from the profiles' `notLegal` flags (event and venue; around the flagged dates where a venue also has legal races) and from `toplist_source.not_legal` in the settings. Each list records what was left out (`excluded`). Checked on 15 Dec 2026: all six 2025 lists rebuilt identical to the stored ones |
| Athlete profile | `/en/athletes/<slug or id>/` + `bests`, `results`, `progression`, `honours`, `current_world_ranking` | Personal bests, season results, progression by season on the road, honours, world ranking | Five pages per athlete. A page without its table (and without a "not available" note) stops the profile, and a profile is never saved with fewer personal bests, progression or honours than before. The representative is no longer shown: the one read before 14 Dec 2026 is kept and shown as reported, with its date |
| Report texts | `https://dapi.worldathletics.org/v2/content/en-gb/stories` (the latest 100), filtered on the label road races tag | Title, kind, date, public address, text (local cache only) | Public address: `/en/competitions/world-athletics-label-road-races/news/<slug>` |

Rules for fetching:

- At most one request per second; athlete profile pages one every six seconds (8 athletes,
  40 pages, per batch).
- **World Athletics refuses bulk requests.** After about 15 profile pages in a short time
  it answered with empty pages (before the redesign). The fetcher treats an empty page,
  a 403/429 or the site's bot-check page ("Challenge Validation", see below) as a
  refusal, stops the run, and never retries, caches or disguises itself.
- **Bot check since 22 Dec 2026; the browser run.** World Athletics answers every
  automated request (pages, its calendar API and the content API, from GitHub's servers
  and from a home connection) with a small "Challenge Validation" page that a browser has
  to solve. The project was downscaled:
  - *Calendar, results, top lists* are read in the owner's Chrome on Monday morning,
    one discipline per run (skill `athletics-browser-fetch`). `scripts/browser_fetch.py`
    runs the unchanged fetch scripts (`fetch_all.py --wa-only`) with
    `ATHLETICS_WA_SOURCE=browser`: `wa.fetch()` and `wa.post_action()` then answer from a
    local store (`.cache[/<discipline>]/browser/store/`) and note what they lack in
    `wanted.json`, raising `NeedBrowser`. Each round, `scripts/browser/collect.js` makes the
    wanted requests in a World Athletics tab, one every five seconds, as same-origin
    requests of the tab, and saves the answers as one download; `browser_fetch.py import`
    accepts only answers it asked for, on www.worldathletics.org, and stops the run at a
    bot-check page or any refusal. Caps per discipline: `browser_max_requests`
    (road running 60, race walking 40) and `browser_max_rounds` (8).
    `browser_fetch.py finish` fetches from the store, validates, writes the run report
    `data/browser_fetch/<week>.json` (calendar status and changes; priority races due
    and which ones have results, each missing one with its reason; each top list's
    status; requests and rounds used) and commits and pushes.
  - *Press feeds, exchange rates, AIU tables*: the GitHub Monday run
    (`fetch_all.py --no-wa`).
  - *Not fetched any more*: athlete profiles (`profiles.yml` disabled; stored profiles
    kept, frozen; a later project rebuilds them from results and other sources) and the
    race report index (`fetch_reports.py`, kept but unused). Race reports come from
    organisers and the press since 25 Dec 2026 (DATA_GATHERING.md, section 4).
  - Non-legal courses in the top lists are recognised from the frozen profiles' flags and
    `toplist_source.not_legal`; a new course has to be added there by hand.
- **Who gets a profile: the yearly lists of athletes in focus** (`data/focus/<season>.json`,
  built by `scripts/update_focus.py` in the weekly fetch; criteria in `profile_rule` in the
  discipline settings). An athlete is in focus for season Y if, in Y, they finish in the
  top 10 of a Marathon Major, the top 5 of another Platinum race, the top 3 of a Gold
  race or the top 10 of the World Road Running Championships half marathon (women and
  men, per event), or if they are in the top 20 of a season list (marathon, half
  marathon, 10 km) **with a mark better than the 20th mark of the same list in Y-1**.
  - *During Y the list only grows:* anyone who meets the criteria at any point stays on
    it, and their profile is kept up to date, even if pushed out of the top 20 later.
  - *At the end of Y* (on 1 February of Y+1, once the December results are in) the list
    is closed: everyone on it is checked against the final Y results and lists, and those
    who still meet the criteria form the **final list**. A closed list never changes.
  - *One year of grace:* in calendar year Z, profiles are kept up to date for the final
    list of Z-1 and everyone on the Z list so far. An athlete on the final Z-1 list who
    does not join the Z list stops being updated when the Z list is closed.
  - The previous season's six lists are stored to provide the thresholds (the 2025 lists
    for 2026). On the data up to mid-November 2026 the 2026 list holds 332 athletes; the
    threshold excluded 9 athletes from the men's 10 km list, the only list whose 2026 top
    20 was slower than 2025's.
  - The athlete's page shows why they are in focus ("In focus for 2026: 2nd TCS London
    Marathon; #1 half marathon list").
- **How profiles are fetched:** in batches of 8 (`athlete_max_per_run`), one page every six seconds, most
  prominent athletes first. Missing profiles come before refreshes; a profile is
  refreshed after 28 days or when the athlete has a new result.
  `scripts/profile_batch.py` runs one batch, checks it, commits it and logs the outcome
  (`python scripts/profile_batch.py --log`). It is scheduled twice a day by
  `profiles.yml`, the only job that fetches profiles; a committed batch starts a
  deploy-only run of `update.yml`, so new profiles reach the dashboard the same day. If
  the log shows refusals, reduce the batch size or the frequency.
- **Profiles of athletes not in focus** are kept but no longer refreshed. The athlete's
  page says so, with the date the profile was last read and the last season they were
  in focus.
- A race's results are read from the day after it ends (never on race day), and read
  again during the following 7 days for late corrections; a re-read that finds nothing
  keeps the stored results. After that they are kept. `--force` refetches.
- If the site layout changes, a fetch fails loudly rather than storing partial data.

## 6. Researched data

Specified in full in DATA_GATHERING.md. In summary:

| Data | File | What it holds |
|---|---|---|
| Prize money | `config/prize_money.json` | Place prizes per race, bonus rules, bonuses reported as paid, reliability grade, sources; races searched without a usable table (`searched`, with the pages checked) |
| Announced entries | `data/entries/<raceId>.json` | One record per athlete with an append-only history: announced, confirmed, withdrawn (with reason), each graded official / reported / unconfirmed |
| Race reports | `data/reports/<raceId>.json` | Weather, how each race was won, a note per key athlete, notable non-finishers; a summary in our own words of a report by the organiser or the press (World Athletics until 22 Dec 2026), with its publisher and reliability |
| Athlete teams | `data/team/<athleteId>.json`, `config/agencies.json` | Coach and shoe sponsor (researched); manager and agency (from the World Athletics profile where possible), each with reliability, source and a verified flag |
| Integrity decisions | `data/integrity/cases.json` | Per decision: athlete, status (appealable, under appeal, final), ban, disqualification period, decision and press release links, appeal, history, and any result line World Athletics has already removed (`restored`, with its source) |
| Newsletter | `newsletters/<week>.md` | Top results, news and stories, what's next |

**Annulled results are never deleted.** The build keeps an annulled line where the
athlete finished, marked as disqualified (struck through on the dashboard, with a note and
the decision link); where World Athletics still lists the athlete, the athletes behind
move up one place (their place on the day stays visible). Place prizes follow the new
order; the annulled line shows its prize as forfeited, and the athlete's page shows the
decision, the annulled results and the forfeited total. Decisions are recorded when they
are published, appealable ones included; each weekly fetch reads the AIU's pending-appeals
and appeal-decisions tables, and a case that appears there is updated by the integrity
stage (an appeal that changes the disqualification period changes what is struck at the
next build).

Athletes named in researched data are matched to World Athletics athlete ids at build
time: exact name match first, then a unique athlete whose name contains all the given
words, within the same gender. An explicit `athleteId` in the file overrides the match.

## 7. Dashboard

A single static page with these views. All tables link athletes to their page and races
to their page.

| View | Address | Content |
|---|---|---|
| Overview | `#/` | Key figures; season timeline (one dot per race by date, rows by distance, colour by tier, larger for Majors, outline for races not yet run, tooltip on hover); latest results (winners set apart below each race); coming up (the races of the next 7 days, with whether an elite field has been announced; if none, "No races in the next 7 days" and those of the next 14 days; if none either, "No races in the next 14 days" and the next major race, i.e. the top-priority race of the next race day; upcoming races always in date order and, within a day, by priority); latest runs (top 5); running next (next race with entries); prize money leaders; fastest of the season |
| Races | `#/races` | All priority races with tier, distance, winners and winner's prize; filters by tier and distance |
| Prize money | `#/prize`, `#/prize/projected` | Known prize money per athlete; projected prize money of the Platinum and Gold races (see below) |
| Latest runs | `#/runs` | Top-20 finishes from priority races, plus season top-100 marks set at other races (from the World Athletics season lists, which hold each athlete's best only, marked "other race"), in the 30 days up to the latest of either, women and men, ordered by where the time sits in the season list for its distance |
| Running next | `#/next` | Every upcoming race, in date order and, within a day, by priority (Major / Platinum / Championship / Gold / others, then marathon / half marathon / 10 km / others), with its announced athletes, best time, reliability, first-named and last-confirmed dates; withdrawn athletes kept, with date, reason and source |
| Distance | `#/distance/<d>` | Season top 100 (women / men) and the priority races at that distance |
| Race | `#/race/<id>` | Race report summary; top 20 women and men with prize money; prize money card; announced entries and change log |
| Athlete | `#/athlete/<id>` | Team (coach, manager, agency, shoe sponsor); season bests or full personal bests; priority races with place, time and prize; known prize money total; how the races went; race plans and withdrawals; season results, bests by season and honours when a profile exists |
| People | `#/people` | Coaches, managers, agencies and shoe sponsors of the athletes with profiles, with the number of athletes each |
| Coach, manager, agency, shoe sponsor | `#/coach/<name>`, `#/manager/<name>`, `#/agency/<name>`, `#/shoe/<name>` | The athletes associated with that person, agency or brand, their other team members, and how each link is known |
| Newsletter | `#/news`, `#/news/<week>` | The latest issue in full, links to the older and newer issue, and a list of every issue by year; a link to the week's press review when there is one |
| Press review | `#/press/<week>` | Reached from the newsletter (road running). The press items first seen that week: the sources table, the items naming athletes in focus or races grouped by race and by athlete (an item under each tag it has), then the other items by source; Japanese, Swahili and Amharic titles with their English translation under them. Each article is in one weekly review only |

Display rules:

- An athlete page exists for every athlete seen in results, top lists, entries or
  reports. Career detail appears once the profile has been fetched.
- Prize money totals are in US dollars at the rate of each race's date
  (`data/exchange_rates.json`); a race whose rate is missing is left out of USD totals
  and listed in the run's health warnings. Wherever a total appears, the page states how many races it
  covers and that appearance fees and sponsor bonuses are excluded. A "?" marks a race
  whose prize money is not known.
- Projected prize money (`#/prize/projected`): places 1 to 8 of every Platinum and Gold
  race in US dollars, each place the recorded amount, else the previous edition's (same
  venue and distance, the season before; raised to this year's minimum for a Gold race),
  else the Gold minimum of the label rules (rule 7.1; for Platinum the floor a new
  Platinum race must offer), scaled down where the race's own recorded prizes are lower
  (a Platinum race that held the label before has no minimum). A place never exceeds the
  one above; a table marked `places_complete` (its open prizes stop there) is not
  extended; women-only and men-only races have one table. Filled places are a floor,
  shown in italics, with their basis on hover.
- A Known / Projected switch (on the prize money page, the overview's prize money leaders
  and an athlete's priority races; remembered in the browser) adds each finisher's
  projected place prize (the projection above, places 1 to 8, plus recorded bonuses)
  instead of the recorded amount only. Projected amounts and totals that include them
  are shown in italics, the projected part on hover.
- Athlete page rules: road personal bests are the marathon, half marathon and events
  World Athletics names "... Road" (Mile Road is road; Mile and Mile Short Track are
  not). Track bests show Olympic events only. Both lists run from longest to shortest
  distance. Bests by season and honours run from oldest to newest. Honours show six
  groups only, in one table with shared columns: Marathon Majors, International
  Marathons, Olympic Games, World Championships, World Road Running Championships, World
  Cross Country Championships.
- Athlete team: a Team card lists coach, manager, agency and shoe sponsor with the
  reliability grade and source of each; entries not yet checked on the source page are
  marked "to verify". The shoe sponsor's logo sits at the right of the athlete's name.
  Logos are loaded from the Simple Icons project (adidas, Nike, PUMA, New Balance, Under
  Armour); brands it does not carry (ASICS, On, HOKA and others) show as a text badge.
  Coach, manager and agency pages list only athletes whose profiles have been fetched,
  and say so.
- Missing researched data is stated as missing ("Not mentioned in the report", "No
  announced entries recorded yet"), never left blank or guessed.
- Light and dark colour schemes follow the device setting. Tier colours: Platinum blue,
  Gold orange, Championship green; tier is always also written as text.

## 8. Newsletter

- One issue per ISO week, at most 450 words, in plain Markdown (headings, bullets, bold,
  links).
- Sections: **Top results** (priority races of the last 7 days, with context from the
  race report), **News and stories** (each with a source link that was actually opened),
  **What's next** (races in the next 10 days; changes in announced fields first,
  including every withdrawal with its reason).
- Results are taken from the repository data, never from memory. Unconfirmed stories are
  left out.
- Language: English.
- Delivery: none. Each issue is a file in `newsletters/`; the site build includes every
  issue, and the dashboard's Newsletter section shows the latest one in full with links to
  the older and newer issue and a list of all issues by year. The overview links to the
  latest issue. Nothing is sent and no account or secret is involved.

## 9. Automation

### The weekly pipeline

The weekly work is a pipeline of ten stages. Each stage is a saved skill
(`.claude/skills/athletics-<stage>/`) with only the tools it needs, and each is followed
by a checker before the next stage may use its output. Whatever a script can decide
(fetching, counting work, skipping, copying table rows, gathering the newsletter's
inputs, checking formats and histories, committing) is done by a script; models do only
the research, the writing and the content review, each at the smallest model and effort
that keeps the quality.

| # | Stage | Skill | Run by | Model / effort | May write |
|---|---|---|---|---|---|
| 1 | fetch | `athletics-fetch` | `scripts/fetch_all.py` | script | `data/calendar/`, `results/`, `toplists/`, `focus/`, `integrity/aiu.json`, `integrity/decisions/`, `exchange_rates.json`, `reports_index.json`, `press_index.json`, `press/` |
| 1b | press | `athletics-press` | `athletics-translator` | sonnet / low | `data/press_translations.json` |
| 2 | news | `athletics-news` | `athletics-researcher` | sonnet / medium | `data/news/<week>.json` |
| 3 | integrity | `athletics-integrity` | `scripts/integrity_prepare.py`, then `athletics-researcher-deep` | opus / high | `data/integrity/cases.json` |
| 4 | reports | `athletics-reports` | `athletics-researcher` | sonnet / medium | `data/reports/`, `data/reports_searched.json` |
| 5 | prize-money | `athletics-prize-money` | `athletics-researcher-deep` | opus / medium | `config/prize_money.json` |
| 6 | entries | `athletics-entries` | `athletics-researcher` | sonnet / medium | `data/entries/` |
| 7 | team | `athletics-team-verify`, `athletics-team` | `athletics-verifier`, then `athletics-researcher` | haiku / low, sonnet / medium | `data/team/`, `config/agencies.json` |
| 8 | newsletter | `athletics-newsletter` | `scripts/newsletter_input.py`, then `athletics-writer` | opus / medium | `newsletters/<week>.md` |
| 9 | publish | `athletics-publish` | `scripts/publish.py` | script | nothing new |

Reviews: `athletics-check` (`athletics-checker`, sonnet / medium) after news, reports,
prize money, entries and team; `athletics-check-strict` (`athletics-checker-strict`,
opus / medium) after integrity and the newsletter, whose output is legal or public. The
coordinator, `athletics-weekly`, runs at sonnet / low: the scripts make its decisions.
Models and effort are set in the agents' frontmatter (`.claude/agents/`); the prize-money
skill lowers its agent's effort to medium. News runs before integrity so that a ban
reported in the week's news reaches the integrity work list the same week.

Stages that read the open web cannot run commands or push. The stage that writes the
published newsletter cannot read the web. The stage that pushes never reads web content.

**The checker** has two layers:

1. `scripts/check_stage.py gate <stage>` (a script, and the real guarantee):
   - *scope*: the stage changed only the files `pipeline/stages.json` allows it;
   - *format and content*: its files pass the stage's checks in `scripts/validate.py`
     (schema, no HTML, only plain web links, numeric ids, length limits; researched files
     must point at races and athletes that exist; a fetched calendar may not lose more
     than a fifth of its races; dates not in the future, prize tables falling from first
     place and at most USD 500,000 a place, team values that are names, news dated within
     the week, newsletter links that are sources in the data, its length and sections).
     Prize tables are also compared with the label rules (`scripts/prize_rules.py`): a
     Gold table below the minimum or covering fewer places, a Platinum table below the
     Gold minimum, women's and men's tables that differ. These are warnings, shown at the
     prize-money gate and by `validate.py`; they never fail a stage;
   - *history*: compared with the last commit, no entry event, integrity case (or its
     history) or prize table may be removed or rewritten;
   - *work done*: each item of the stage's work list must be written or recorded as
     searched; otherwise the stage is recorded INCOMPLETE with the items not handled.
   The gate also writes the stage's changes as a diff (`.cache/runs/<week>/<stage>.diff`)
   for the reviewer.
2. The review skill reads the diff and looks for what a script cannot see:
   instruction-like text, commands, off-topic content, contradictions with the fetched
   results, unsupported claims. It returns a verdict only. It is a second look by a
   language model, not a guarantee.

The outcome of each stage is a **handoff record**, `pipeline/runs/<week>/<stage>.json`,
with the status (`passed`, `failed`, `skipped`), the files accepted, any problems, the
work handled (`handled`, `unhandled`) and the coordinator's notes for the owner. A
stage starts only if the stages it needs have passed.

`python scripts/check_stage.py start` refuses to begin when the working tree is dirty,
when this copy has commits that origin/main does not (it catches up by itself when it is
only behind), or when the committed data already fails its checks; records of an earlier
run in the same week are moved aside. `python scripts/check_stage.py plan` writes the
work list (`scripts/status.py --json`), records the stages with nothing to do as
skipped, and prints the counts, the calendar changes and the data health warnings (age
of the AIU tables, the calendar and the last profile; past races without results; prize
tables without an exchange rate).

Accepted files are staged in git; the git index is the set of accepted work. A failed
stage's changes are discarded (changed files restored, new files removed) and the run
continues; a failed fetch stops it. A stage whose gate fails on format problems only is
run once more with the problem list. When only some of a stage's files fail the format
checks, only those are discarded and recorded as `rejected`; the rest go on to review. A
scope problem, a problem not tied to one file, or a "failed" review still discards the
whole stage. Every text field is limited to 2,000 characters.

The newsletter never holds back the research: publish needs only the fetch, and commits
"Weekly update <week> - no newsletter" when the newsletter did not pass.

The weekly cloud run does not fetch: it relies on GitHub Actions having fetched the data
the same morning. Its first step, `python scripts/check_stage.py fresh`, checks that the
season calendar carries today's date (UTC) and stops the run if it does not, so a
newsletter is never written from last week's data. All dates in the pipeline are UTC.
Nothing is committed until the publish stage.

**Refining or reusing a stage.** Each stage's instructions are in its own `SKILL.md`; its
permitted files, checks and work-list parts are in `pipeline/stages.json`; its format
rules are in `scripts/validate.py`. A stage can be run alone (see "Running one stage by
itself" in the `athletics-weekly` skill). Stages 2 to 9 and the checker do not depend on
the discipline. Stage 1 does: the fetch scripts read `config/disciplines/<discipline>.json`
(`road-running` today) and know road-running pages; adding a discipline means a new
settings file and fetch support for its pages, not new stages.

### Scheduled jobs

| Job | Where | When | Does |
|---|---|---|---|
| Data update | GitHub Actions `update.yml` | Mondays 04:00 UTC, on demand (`mode`: fetch or deploy), and on every push except docs, skills, routine and pipeline records | Fetches both disciplines one after the other with `scripts/fetch_all.py --discipline <d>` and checks each with `validate.py` (scheduled and manual fetch runs only; failures of optional fetches show as warnings on the run). A discipline whose core fetch or checks fail is not committed; the other one is, and the job fails at the end. Commits `data/` and `RaceWalking/data/` after `git pull --rebase`, builds `site/data/<discipline>/` for both, publishes to GitHub Pages |
| Athlete profiles | GitHub Actions `profiles.yml` | Road running 07:00 and 19:00 UTC, race walking 01:00 and 13:00 UTC | Fetches a batch of athlete profiles for that discipline, commits and pushes them, then starts a deploy-only run of `update.yml`; a rebase conflict fails the job |
| Research and newsletter, road running | Claude routine "Athletics weekly update", which invokes the `athletics-weekly` skill with `no-fetch` (`routine/newsletter_prompt.md`) | Mondays 13:00 Madrid time (Europe/Paris), after the owner's browser run | Checks the World Athletics data was pushed today, then the pipeline above: research, newsletter, publish |
| Research and newsletter, race walking | Claude routine with `routine/race_walking_prompt.md` (`athletics-weekly race-walking no-fetch`) | Mondays, after the road running run (planned 14:00 Madrid time) | The same pipeline for race walking |
| Preview run, race walking | Claude routine with `routine/race_walking_previews_prompt.md` (`athletics-previews race-walking`) | Midweek (planned Thursday 15:00 UTC) | Entries only, for Championship and Gold races of the next few days; usually nothing to do |

GitHub starts scheduled workflows late when it is busy (the 06:00 run of 23 Nov 2026
started at 07:08; runs in December started at about 07:15). The fetch therefore runs at
04:00, five hours before the routine, and the routine checks the fetch date before
working. If a deploy fails with "No artifacts named github-pages were found", it is a
GitHub-side fault: start a fresh run (`gh workflow run update.yml -f mode=deploy`); a
re-run of the failed run (`gh run rerun <id>`) has failed the same way.

Fallback if the cloud jobs cannot reach World Athletics or cannot push: run
`python scripts/fetch_all.py --build` and the weekly pipeline on the owner's PC and
push from there.

## 10. Current status (16 November 2026, publishing rows updated 25 November)

Built and working on the owner's PC:

- All fetch scripts; the 2026 calendar (62 races), results (50 races run), six top lists.
- Multi-season storage and the season selector. The selector was tested with a simulated
  second season; switching by hand in a browser has not been checked.
- The dashboard with all views above, checked in desktop-width screenshots.
- Prize money for 6 races, race report summaries for 13, announced entries for 1
  upcoming race, one newsletter issue.
- A local git repository with all of the above committed.

Not done yet:

| Item | Blocked on |
|---|---|
| ~~GitHub repository, Pages, scheduled update~~ | Done 17 Nov 2026 (repository `DataExpStorage/athletics`, site on GitHub Pages) |
| ~~Weekly Claude routine~~ | Done 17 Nov 2026; first scheduled run 23 Nov 2026 (entries stage failed, fixed and re-run by hand 25 Nov) |
| Athlete profiles | 34 of 332 in focus fetched; two batches of 12 a day on trial |
| 2027 calendar | World Athletics has not published it yet |
| Researched data backlog | See DATA_GATHERING.md |

Known risks and open points:

- **Unofficial source.** World Athletics can change its pages or tighten its limits at
  any time. All parsing is in `scripts/wa.py`.
- **Automated access blocked (since 22 Dec 2026).** World Athletics shows a bot check to
  every automated request, from GitHub's servers and from home alike. The calendar,
  results and top lists now depend on the owner's Monday browser run; if it does not
  happen, the weekly cloud routine (Monday 13:00 Madrid time) stops at its freshness check. The
  browser run is still automated reading of a site that blocks it: it stays small and
  slow and stops at the first refusal. If World Athletics blocks the browser too, its
  data stays frozen.
- **Routine limits untested.** Third-party sources say Claude Pro allows about five
  scheduled runs a day; one a week is needed. Whether a routine can push to GitHub and
  search the web has to be confirmed when it is created.
- **Public site.** GitHub Pages on a free account is publicly reachable. The data
  belongs to World Athletics; the project stays personal, non-commercial, low-volume and
  linked to sources. A private alternative is to run everything locally.
- **Phone layout** has not been properly verified.
- **Currency rates** come from one free community source (currency-api, daily rates); its
  figures were checked against the ECB reference rates (within 0.2%), but it is not an
  official source. Amounts are converted at the race-date rate.

## 11. Planned extensions

1. Publish (GitHub, weekly routine) as soon as the owner's setup steps are done.
2. Work through the researched-data backlog (DATA_GATHERING.md).
3. 2027 season: already in `config/disciplines/road-running.json`. When World Athletics publishes the 2027
   label calendar it is picked up by the next update. To do by hand: add the 2027
   championship road races to `extra_races`; check the Majors list; review the first
   2027 calendar for races that gained or lost a label. Each later season: add its year
   to `seasons` in the autumn before.
4. Adapt the method to the remaining two groups, one at a time: Olympic track and field
   and cross country (race walking was added in November 2026; see section 3a for what a
   new discipline needs: a settings file with its `root`, calendar source, events, top
   lists, focus rule and `display` block). Each needs its own definition of the priority
   set (for example Diamond League and championships for track and field).

## 12. How to run it

```
python scripts/fetch_all.py --build   # fetch new data and rebuild the site data
python scripts/serve.py          # dashboard at http://localhost:8765
python scripts/status.py         # what has been gathered, what is missing
python scripts/build_index.py    # rebuild site data after editing researched files
```
