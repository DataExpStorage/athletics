# Cross country: early feasibility (World Athletics site, 15 Dec 2026)

## Context
The owner is considering a cross-country side project, forked from the road-running tracker. In cross country, times can't be compared between courses, and WA has no top lists for it. So we need another way to pick out the key events and the best athletes.

This is research only. Nothing was built or changed. Status: saved for later; the build starts only after race walking is live (see Roadmap). All checks were read-only GET/POST requests made with our usual polite user agent; the test files were temporary and are not kept.

## What World Athletics offers (all tested live)

| Need | Source | Status |
|---|---|---|
| Tour calendar with level | `/en/api/odm-calendar/3664?season=2026/27&competitionSerieSlug=world-athletics-cross-country-tour`. Same API as our road calendar, circuit 3664. | **Works.** 2025/26 had 27 meets (15 Gold, 6 Silver, 6 Bronze); 2026/27 has 26. Each meet has its Tour level, a ranking category, `hasResults`, and its disciplines (senior XSE, U20 XJ). |
| Every cross-country meet, not just the Tour | `/en/api/competitions?toggle=results&from=…&to=…&disciplineCategoryId=6&top=100&skip=0` | **Works.** 82 meets in 2025/26, each with a ranking category (GW, GL, A, B, F, D) and a permit level. Covers the World Champs (Tallahassee, GW), area championships (European, Asian, South American, Oceania: GL), about 40 national championships (B), and trials such as Kenya's (F). |
| Results | `/en/competitions/calendar-results/results/<id>`, read through `initialView`. Same page as road results. | **Works.** Tested on Itálica and Cinque Mulini 2026. Full fields with place, athlete id, nationality and birth date. Course length is in the heading ("XC 9.55km - GL"). The discipline code varies (XCC at meets, XSE at championships). |
| **Best athletes** | WA World Ranking, **Cross Country** event group (53 men, 54 women), through server action `getWorldRankingsData` on `/en/stats/world-rankings`. Arguments: `{gender, eventGroupId:"cross-country", eventGroupScope:"discipline", areaScope:"world", regionCode:"", limitByCountry:"all", date, page, pageSize}`. | **Works.** 300 men and 215 women ranked (08 Dec 2026). Each athlete comes with the 3 results that score: meet, date, place and ranking category. Past dates work too (checked 31 Mar 2026), so end-of-season snapshots are possible. The page ignores filters in the URL, like the top lists. |
| Tour standings | `/competitions/world-athletics-cross-country-tour/standings` and `/api/odm-standings/…` | **Not available.** The page is linked from the site but returns 404 on the new site, and the API rejects every request we tried. |
| Ranking of the meets themselves | Competition Performance Rankings (`getCompetitionPerformanceRankingsData`) | **No cross-country category.** It covers championships, invitationals, marathon, road and race walking only. |

The results pages give a place and a time but no placing score. The scores appear only in the ranking's scoring results.

## How to pick out key events and best athletes without times

### Key events
Tier each meet by WA's own ranking category, and add the Tour level from circuit 3664:
1. **GW**: the World Cross Country Championships.
2. **GL**: area championships (European, Asian, South American, Oceania, African) and Tour Gold meets.
3. **A**: Tour Silver meets and smaller area events.
4. **Selected B/F meets**, chosen by name in the settings, the same way as `extra_label_races`: national championships and trials of strong cross-country nations (KEN trials, ETH, UGA, USA, ESP, FRA, GBR, ITA…). Most nationals would be ignored.

We can also compute **field strength** for each meet: how many athletes from the current top 50 of the ranking finished in it, from our results plus a ranking snapshot. This shows the strongest race of each week and catches a strong national race, which no WA label would.

### Best athletes ("in focus")
This replaces the road rule "top 20 of a season list with a mark better than last season's 20th". An athlete is in focus for a season if any of these holds:
- in the top N (e.g. 30) of the WA cross-country ranking on the season's close date, or at any weekly snapshot during the season;
- in the top 10 at the World Championships, or the top 3 at an area championship;
- won a Gold meet in the season.

Caveats:
- **Rolling window.** The ranking covers roughly two seasons, not one; use the dates of the scoring results to see this season's results.
- **Ties at the top.** Three Gold wins score 1200, so several athletes tie. The ranking can't separate winners at the top on its own, which is why the placing criteria above are added.

### Not used
Marks are kept only as information on result pages. No top lists, no comparison of times, and no "fastest" claims in the newsletter.

## What carries over from the road project
- **As is:**
  - `wa.py` helpers (fetch, the RSC readers, `post_action`);
  - the results parser;
  - athlete profiles: their `worldRankings` already includes the cross-country ranking;
  - integrity;
  - the whole stage pipeline and checks.
- **Generalise:** `fetch_toplists.discover_action()`, so it can find any action by name (here `getWorldRankingsData`); the id changes with each deploy, as before.
- **New or changed:**
  - **Season model:** cross-country seasons run September–March and are named "2026/27". The project's seasons are calendar years, which affects data paths, `wa.active_seasons()`, focus closing and the site's season picker. This is the biggest change.
  - **Calendar:** two sources (Tour circuit 3664, and the competitions API with category 6). Pick events by ranking category plus a list of named nationals.
  - **Results:** keep senior races only (XSE/XCC), not U20 (XJ), and ignore the mixed relay.
  - **`fetch_xc_ranking.py`:** weekly top 100 per gender, plus a season-close snapshot, replacing the top lists.
  - **Focus rule** in `update_focus.py`, as above.
  - **Site:** ranking tables in place of top lists; field strength on race pages; no record or "fastest" wording.
- **Less useful:** prize money (few Tour meets publish it) and race reports (WA writes fewer for cross country). Entries, team and news work as for road.

## Open points for the owner, before any build
1. **Where to build it:** a `cross-country` branch as a third discipline (`config/disciplines/cross-country.json`, like race walking), or a separate repository. Race walking is on hold under the same discipline mechanism, and the memory note says to wait until road completes a scheduled GitHub update.
2. **Focus size:** top 30 of the ranking, or a different number? And which national championships count as key events?
3. **Season naming:** "2026/27" as WA uses it, or file paths named by the year the season ends.

## Roadmap (owner, 15 Dec 2026)
1. **Mon 21 Dec:** wait for the scheduled road-running update (update.yml at 04:00 UTC, then the routine at 09:00 UTC) and check it, including the new top-list fetcher.
2. **If it works:** upgrade the `race-walking` branch to the current pipeline. It still has the pre-redesign fetchers, and lacks the audit changes and the top-list action. Then review it, finalise it and deploy it.
3. **Once race walking is live:** start coding cross country from this plan.

## Verification (already done, read-only)
- **Tour calendar 3664:** 2025/26 and 2026/27 returned 27 and 26 meets with levels.
- **Competitions API, category 6:** 82 meets in 2025/26 and 39 so far in 2026/27, all with a ranking category.
- **Results pages:** 7242994 (Itálica) and 7235543 (Cinque Mulini) parsed with `wa.rsc_find(..., "initialView")`.
- **`getWorldRankingsData`:** women 215 and men 300 ranked, with scoring results; the past date 2026-03-31 also answered.
- **Tour standings:** 404, recorded as not available.
