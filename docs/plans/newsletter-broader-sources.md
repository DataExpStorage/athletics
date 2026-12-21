# Broader road running newsletter: sources, interviews, social links

## Context

The weekly newsletter (`newsletters/<week>.md`, skill `athletics-newsletter`) now mostly
restates what the dashboard already shows: results, AIU cases, entries. The news stage
(`athletics-news`) searches the web freely for at most 12 items, with no register of the
sources it should read. The owner wants a broader newsletter, road running first and race
walking later:
- previews, reports, interviews and editorials from specialist and national press
  (Kenya, Ethiopia and other strong countries), agencies and athletes' own channels;
- information that World Athletics and organisers miss: competition plans and goals,
  changes of coach, manager, agency or sponsor, details of injuries and illnesses, and
  unexpected things that happened in races;
- long interviews and profiles of athletes in focus, linked in the newsletter and shown
  on the athlete's page.

The newsletter format was frozen until a dedicated review (memory
`newsletter-review-later`); this is that review.

**Feasibility, tested 21 Dec 2026** (27 sources, fetched the way the research agents fetch):

| Kind | Readable | Not readable |
|---|---|---|
| Social networks | none | Instagram, Facebook, TikTok (title only), X (402), Strava (login), YouTube (consent wall) |
| Specialist press | LetsRun, Citius Mag, Track & Field News (pages); RunBlogRun, Japan Running News (feeds) | Athletics Weekly and Runner's World refused by the fetch tool; LetsRun and Citius have no working feed |
| Kenya | Capital FM athletics (feed), Athletics Kenya site | Nation (403), Standard (no content) |
| Ethiopia | Ethiopian News Agency, English (page) | Ethiopian Herald (error), federation site (DNS failure) |
| Uganda | none | Daily Monitor (403) |
| Agencies | HAWI (3 news items), static pages for Global Sports and Rosa | Demadonna (500); no agency has a usable news feed |

**Local-language sources for Kenya and Ethiopia (tested the same day, 16 sources):**

| Country | Readable | Not readable |
|---|---|---|
| Kenya, Swahili | Taifa Leo, Michezo section (few running items; newest from May 2026); VOA Swahili (no sport section); Radio Jambo, Riadha section (stale, newest Sep 2025) | BBC Swahili and DW Kiswahili (refused by the fetch tool) |
| Kenya, English | The Star, athletics section (current, 21 Dec); Citizen Digital (no athletics seen) | Kenyans.co.ke (404) |
| Ethiopia, Amharic | Ethiopian Reporter, sport (current, 20 Dec); Fana, sport category (1 Dec); EBC, sport list (6 Dec, mostly football); VOA Amharic (no sport section) | BBC Amharic and BBC Afaan Oromoo (refused); Addis Zemen at press.et (error page) |
| Ethiopia, English | none | Addis Standard (403) |

- Amharic text is read correctly in Ge'ez script.
- Ethiopian outlets mix Gregorian dates with Ethiopian-calendar dates (for example, "2019
  EC"). Dates need to be converted before the 7-day and 30-day age rules apply.
- None of these offered a feed, so the agent reads their sport pages directly. They
  carry few running items a week, so they add little cost.

What follows from this:
- Athletes' social networks cannot be monitored. Their posts reach us only when the press
  quotes them.
- Agency sites help the team stage (coach, sponsor), not weekly news.
- A source that cannot be opened cannot be cited (principle 2 in `docs/DATA_GATHERING.md`).

**Owner's choices (21 Dec):**
- social links are shown on athlete profiles, recorded only from official pages that link
  to them;
- languages: English plus Japanese, Spanish, Italian, French, German and Portuguese, and
  the key Kenyan (Swahili) and Ethiopian (Amharic) sources that can be read; summaries
  in English;
- the newsletter grows to about 700 words;
- add strong marks from other races and a clear label for the results week.

**Workload:**
- **Weekly run:** the news stage would open about 30 pages instead of about 12, so it
  costs roughly twice as much. The other stages are unchanged.
- **Building it:** five phases, each testable on its own, done in a separate branch and
  worktree. Nothing is pushed until the owner has seen a trial issue and athlete page.

## Decision: should there be a dedicated "press reader"?

**Yes for the reading, which should be a script. Not yet for the research, which should
stay in the news stage.**

- **The press reader is the Phase 1 script.** `scripts/fetch_press.py` reads the feeds of
  every source in the register each week, without AI, and lists what concerns our
  athletes and races. It runs in the data fetch, so it costs nothing per run and fails
  only as an optional fetch.
- **The research stays in one stage, `athletics-news`.** A separate AI "press" stage
  would read many of the same stories as the news stage. That would mean duplicate items
  to reconcile, a tenth stage in the pipeline, and a second reviewer pass every week.
  One stage, starting from the press reader's list, avoids that.
- **When to revisit:** if the news stage becomes too heavy (often INCOMPLETE, or long
  runs), move interviews and features into their own stage with their own files. They
  already differ from news: they are kept for good on athlete pages, while news covers
  one week. The data format below keeps that split easy.

## Decision of 21 December 2026: a weekly press review page, the newsletter unchanged

The owner read the first press review (`docs/plans/press-index-review-2026-12-21.md`) and
chose to keep it as it is, as a separate weekly page, and to leave the newsletter as it is
apart from a link to that page. Two changes only: the items naming athletes or races are
grouped by tag, and Japanese, Swahili and Amharic titles get an English translation.
- **Page:** the dashboard's `#/press/<week>`, one per week; the site adds "Press review
  for this week" under the newsletter of the same week. The newsletter file, its writer
  and its check do not change.
- **No repeats:** each item has `firstSeen`; a week's page holds only the items first seen
  that week (`data/press/<ISO week>.json`, written by `scripts/fetch_press.py`). The
  21-day index remembers what was shown.
- **Grouping:** races first (by date), then athletes (most items first); an item naming
  several appears under each.
- **Translations:** a new stage, `press` (after `fetch`): skill `athletics-press`, agent
  `athletics-translator` (files only, no web, sonnet / low), output
  `data/press_translations.json` keyed by url, checked by `validate.py press` and the
  reviewer. The register's `translate` list names the languages.
- **Race tags:** a city counts only with a word for the race's distance in the title or
  within 80 characters of the city.
- **Phases 2 to 4 below are parked.** Phase 4's validator fix (the newsletter title is
  hard-coded as "Road running weekly"; it should come from `newsletter_title`) is still
  needed before the race-walking routine.

Built and tested 21 Dec 2026 on the branch `newsletter-v2`: the first page (`2026-W52`)
has 97 items, 29 tag groups and 4 translated Japanese titles; the reviewer passed the
translations; a simulated next-week run showed no repeated item.

## Phase 1 (done): source register and press index


**Status 21 Dec 2026: built, on the branch `newsletter-v2`, waiting for the owner's
review.**
- **Register:** 38 sources (29 feeds, 5 pages, 4 blocked).
- **First run:** 29 of 29 feeds read in about 18 seconds; 95 items kept, 18 naming
  athletes in focus and 25 naming races.
- **Feeds work outside the agents' fetch tool:** plain Python reads LetsRun, Athletics
  Weekly and Runner's World feeds, though the agents' fetch tool refuses those sites.
- **Review of the first run:** `docs/plans/press-index-review-2026-12-21.md` (sources
  table, tagged items, other kept items by source).

1. **Source register:** new file `config/press_sources.json`, one entry per source with
   `id`, `name`, `country`, `language`, `kind` (specialist / national / federation /
   organiser / agency), `access` (`feed`, `page` or `blocked`), `url`, `feed`, `grade`
   (reported or official), `note`. It starts with the sources tested readable above,
   including the Kenyan and Ethiopian ones: The Star, Athletics Kenya, Capital FM and
   Taifa Leo for Kenya; Ethiopian Reporter, Fana, EBC and ENA for Ethiopia.
   Before writing it, test a second set of candidates the same way:
   - Kenya and Ethiopia: the news pages of leading race organisers, such as the Great
     Ethiopian Run;
   - Japan: Gekkan Rikujo (monthly athletics magazine);
   - Spain, Italy, France, Germany: a leading running site each;
   - international: Marathon Handbook, Sweat Elite;
   - organisers' press pages: Abbott World Marathon Majors.

   Blocked sources stay in the file as `blocked`, so they are not retried each week.
2. **Press index:** new script `scripts/fetch_press.py`.
   - It reads every `feed` source (RSS and Atom, standard library only) and keeps 21 days
     of items in `data/press_index.json`: title, url, date and source id. It stores
     metadata only, like `data/reports_index.json`.
   - It tags each item with the athletes in focus (from `data/focus/<season>.json`,
     matched on given and family name) and the priority races (calendar names) it
     mentions.
   - It runs as an optional step in `scripts/fetch_all.py` (`STEPS`), next to the report
     index. It prints `WARNING:` for a feed that fails or returns nothing, the same as the
     report index's new warning.
3. **Reuse:**
   - `wa.fetch` (cache, polite delays, `Refused` handling);
   - the index pattern in `scripts/fetch_reports.py` (`save_index`);
   - `validate.check_fetched`: add `press_index.json` there (plain slugs, URLs, no markup).

## Parked phases (from the first plan)

### Phase 2: a broader news stage

Rewrite `.claude/skills/athletics-news/SKILL.md` around the register.

1. **Order of reading:**
   1. the press index items that name athletes in focus or priority races;
   2. the `page` sources' front pages;
   3. targeted searches for the athletes in the last week's and next 10 days' races
      (from the work list).
2. **Topics:** keep the current list, and add competition plans and goals, the details of
   injuries and illnesses, unexpected things that happened in races, and previews and
   reports that add something the World Athletics report lacks.
3. **News items** get two new fields:
   - `kind`: news, plan, team-change, injury, race-incident, preview or report-extra;
   - `athleteIds`, when the athlete has a profile.

   Cap: 15 items.
4. **New list in the same file:** `features`, long interviews and profiles of athletes in
   focus (at most 8 a week; published in the last 30 days, because features surface
   late). Each has `title`, `outlet`, `language`, `date`, `url`, `athleteIds` and a
   one-to-two sentence `summary` of what is new in it.
   - Video and podcasts are included only where a readable page or transcript exists.
   - A feature is never listed twice: the stage reads earlier weeks' files first.
5. **Limit:** at most about 30 pages opened per run.
   - **Swahili and Amharic sources:** read every week through the register's `page`
     entries. Headlines and summaries are written in English, with the source's language
     noted.
   - **Dates:** dates in the Ethiopian calendar are converted to Gregorian before the age
     rules apply.
   - **Names:** athletes' names follow World Athletics' spelling, not a transliteration
     from Ge'ez script. When the athlete cannot be matched with confidence, the item is
     left out.
6. **Team changes feed the team stage:** `scripts/status.py` adds athletes from
   `team-change` items to `team.to_research` the next week.
7. **Checks and scope:**
   - `scripts/validate.py` `check_news` checks the new fields (kinds, ids, language codes,
     URLs, ages);
   - the reviewer (`athletics-check`) keeps checking the content;
   - the stage scope in `pipeline/stages.json` stays `data/news/*.json`.

### Phase 3: athlete pages

1. **Features on profiles:**
   - `scripts/build_index.py` collects `features` from every `data/news/*.json` and writes
     them into each athlete's `site/data/athletes/<id>.json`;
   - `site/app.js` (athlete view) gets an "Interviews and features" card: date, outlet,
     linked title, language, summary.
2. **Social links:**
   - team files (`data/team/<id>.json`) get `social`: a list of `{network, url, source}`.
     The `source` is the official page (agency, brand, race, federation) that links to
     the account;
   - the team stage records them for new profiles, and fills in existing profiles as a
     backlog of about 10 a week (a new work-list part, `team.social_missing`);
   - `validate.check_team` allows only the known network hosts;
   - the athlete page shows the links.

### Phase 4: newsletter format

1. **New shape** (`.claude/skills/athletics-newsletter/SKILL.md`):
   ```
   # Road running weekly: <results window, e.g. 14–20 Dec 2026>
   <lead>
   ## Top results
   ## Other notable marks
   ## News and stories
   ## Interviews and features
   ## What's next
   ```
   - The title shows the results week (`window.results_from` up to yesterday), not the
     run's ISO week. This was parked idea 2.
   - Other notable marks: season top-list marks from races outside the followed calendar
     in the window, for example a new top-10 mark. This was parked idea 1.
     `scripts/newsletter_input.py` adds them as `other_marks`, reusing the logic of the
     site's `otherMarks` (`site/app.js`) in Python.
   - Interviews and features: one line each, with a link, the outlet and the language if
     it is not English.
   - Limit: 700 words.
2. **`scripts/newsletter_input.py`:** adds `features`, `other_marks`, and the kind and
   athletes of each news item.
3. **`scripts/validate.py` `check_newsletters`:**
   - `MAX_NEWSLETTER_WORDS` becomes 760, so the writer's limit stays 700;
   - `NEWSLETTER_HEADINGS` gets the new headings;
   - the title is read from `newsletter_title` in the settings. This also fixes a bug: the
     title is hard-coded as "Road running weekly", which would fail every race-walking
     newsletter. This is needed before the race-walking routine anyway.
   - Links stay limited to sources in the data; `data_sources()` picks up the feature
     URLs from the news files by itself.

### Phase 5: documentation and memory

- **`docs/DATA_GATHERING.md`:** a new section on the press register, the press index,
  features and social links (rules and grades), and the extended news format.
- **`docs/SPECIFICATION.md`:** the newsletter section.
- **`README.md`:** the stage list.
- **Memory:** `newsletter-review-later` is updated, since the format is no longer frozen,
  and the two parked ideas are marked done.
- **Race walking later:** its own register in `RaceWalking/config/`, through `wa.DCONFIG`.
  All scripts above already use the discipline paths, so they need no rewrite.
