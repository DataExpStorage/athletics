# Race walking: what is followed, who is in focus, where to look

Version of 30 November 2026 (20 km RW dropped; Chinese, Japanese (half marathon and marathon) and Russian national championships as tier National; the rest as of 17 November). This file records the race-walking choices. The file
formats and research rules are the same as road running's and stay in
[docs/DATA_GATHERING.md](../../docs/DATA_GATHERING.md) (sections 3 to 7); only the
differences are written here.

## 1. The review behind the choices (2022-2026)

Sources reviewed:
- the World Athletics calendar for 2022-2027, read through the calendar search;
- the results of the 2026 races;
- the season top 100 lists:
  - 20 km RW, 2022-2026;
  - 35 km RW, 2022-2025;
  - 10,000 m RW, 2022-2026;
  - Half Marathon RW and Marathon RW, 2025-2026.

What it showed:

- **The distances changed in 2026.** The championship road distances are now the Half
  Marathon RW and the Marathon RW; until 2025 they were 20 km and 35 km.
  - Both new lists start in 2025, but only with autumn races (21-83 marks).
  - The 2026 lists are full. Their 20th marks:

    | List | Women | Men |
    |---|---|---|
    | Half marathon RW | 1:33:31 | 1:23:23 |
    | Marathon RW | 3:29:35 | 3:03:21 |

- **20 km RW has become a minor event.** Its 2026 list comes from:
  - Russian domestic races;
  - Korean races;
  - the African Championships;
  - one January race in Tokyo.

  Since 30 November 2026 it is **not followed at all**, because it is being phased out:
  its results, season lists and focus reasons were removed (section 3).
- **10,000 m RW is a track event.** Its marks come from national championships and track
  meetings. Its only championship is the Commonwealth Games (Birmingham 2022, Glasgow
  2026).
- **Where the fast marks come from.** By the number of top-100 marks per meeting, the
  meetings deep every year are:
  - Taicang (Chinese Grand Prix, Gold): 9 to 32 marks per list;
  - A Coruña (Gold);
  - Poděbrady (Gold; also the European Race Walking Team Championships in 2023 and 2025);
  - Dudince (Gold);
  - the global and European championships.

  Outside Gold, three Japanese races are deep every year:
  - **Kobe**, the Japanese Half Marathon RW Championships in February (tier National since
    30 November 2026): 10 of the 2026 men's half
    marathon top 20;
  - **Nomi**, the Asian and Japanese championships in March (the Japanese Marathon RW
    Championships are tier National since 30 November 2026);
  - **Takahata** in October: 6 of the 2026 men's marathon top 20.
- **National championships (tier National, since 30 November 2026).** Reviewed on the 2026
  calendar for championships held over followed events:
  - **Chinese Race Walking Championships** (Langfang, 5-6 Sep 2026): half marathon and
    marathon RW, full top 20s, 3-7 marks in each 2026 top 100 list. Followed.
  - **Russian Championships** (track, Yekaterinburg, 23-26 Jul 2026): 10,000 m RW.
    Followed.
  - Not followed, because they are held over 20 km and 35 km: the Russian Race Walking
    Championships (Saransk, May; World Athletics' results page fails, and none of its marks
    is in a followed top 100), the National Race Walking Cup (Sochi, Feb) and the National
    Race Walking Team Championships (Cheboksary, Sep).
  - **Watched from 2027:** the Russian Race Walking Championships (`national_watch`). When
    World Athletics lists the 2027 edition, the calendar refresh records it under `watch`
    in the season's calendar (not as a race), and the weekly run reports a request to
    check its distances. If it moves to the half marathon and marathon RW, add it to
    `national_championships` (country RUS, group 3735) and remove the watch rule.
  - Both move to a new city every year (Huangshan, Taian, Hefei, Langfang; Kazan,
    Yekaterinburg), so they are found by World Athletics calendar group and country
    (`national_championships`) on every calendar refresh: the Chinese in "National Senior
    Outdoor Race Walking Championships", the Russian in "National Senior Outdoor
    Championships". A new edition appears as soon as World Athletics lists it.
- **Deep but not followed as races:** the Chinese Grand Prix legs other than Taicang
  (Huangshan, Hanzhong, Hefei) and Russian domestic meetings (the Russian Cup in
  Cheboksary, Sochi, Saransk, Votkinsk). Their athletes enter only through the season
  lists.
- **List artefacts, not consistent:** Zittau and Dublin top the 2025 half-marathon and
  marathon lists only because those distances started in autumn 2025.

## 2. Competitions followed

The calendar comes from the World Athletics calendar search (`calendar_queries` in the
settings). Any season can be read with it, so it is refreshed for every active season on
every run. Since the site's redesign of 14 Dec 2026 the search is the calendar page's own
API (`/en/api/competitions`, same filters and ranking category ids as before), and the
Tour levels come from the Tour's calendar (`/en/api/odm-calendar/3692`, `tour_group`). A
search that does not add up to its own count, a Tour level count that does not match, or a
season that loses more than a fifth of its races is refused and the stored calendar kept;
what changed is recorded in the calendar file (`changes`).

| Tier | What | How it is found |
|---|---|---|
| Championship, global | Olympic Games, World Championships, World Athletics Race Walking Team Championships | ranking category OW or GW |
| Championship, area | European Championships, European RW Team Championships, Asian Games / Championships / RW Championships, Pan American, African, Oceania, South American championships and games, Commonwealth Games | ranking category GL or A and not a tour meeting, or a tour meeting whose name is an area championship (`championship_name`) |
| Gold | Race Walking Tour Gold | the tour's own level |
| National | Japanese Half Marathon RW Championships (Kobe) and Marathon RW Championships (Nomi), Bronze label | city in the venue, entry with `"tier": "National"` (`extra_label_races`); the label is kept. An area championship at Nomi (2026: Asian RW Championships) stays Championship |
| National | Chinese Race Walking Championships, Russian Championships (10,000 m RW) | calendar group and country code in the venue (`national_championships`) |
| Extra | Takahata (Bronze label, deep every year) | city in the venue (`extra_label_races`) |
| Silver, Bronze | the rest of the Race Walking Tour | the tour's own level |

Number of races:

| Season | Total | Championship | Gold | Silver | Bronze | National | Extra |
|---|---|---|---|---|---|---|---|
| 2026 | 37 | 9 | 6 | 10 | 8 | 3 | 1 |
| 2027 (calendar of 21 Dec 2026) | 26 | 4 | 8 | 5 | 6 | 2 | 1 |

Kobe and Nomi's Japanese RW Championships count as National, not Extra (since 30 November
2026), as do the Chinese and Russian championships. Other national championships on the
tour (Australian, Brazilian and others) keep their tour levels.

The 2027 championships include the World Championships in Beijing (September) and the
European RW Team Championships in Serres (May).

**Events kept.** Only these are kept from a results page:
- half marathon RW;
- marathon RW;
- 10,000 m RW.

Senior races only: events under U20, U18, U23, Youth, Masters, Open Event or Para titles
are dropped, and so are mixed relays. A meeting held without any of these (in 2026: Penn
Relays and the Oceania Championships, with 5,000 m walks; Madrid, with 10 km; the African
Championships, with 20 km only) is stored
as "held without followed events", so it is not asked for again.

## 3. Athletes in focus

The same yearly mechanism as road running is used (`scripts/update_focus.py`).

An athlete is in focus for season Y if, in Y, they:

1. finish in the **top 8** of an event at a **global championship**;
2. finish in the **top 3** of an event at an **area championship**;
3. finish in the **top 5** of an event at a **Gold** meeting;
4. finish in the **top 3** of an event at a **National** championship (China; Japan's half
   marathon championships in Kobe and marathon championships in Nomi; Russia); or
5. are in the **top 10** of a season list with a mark **better than the 10th mark of the
   same list in Y-1**. This applies to all three lists: half marathon, marathon and
   10,000 m.

Silver, Bronze and Extra placings do not count, because the season lists catch the fast
walkers there.

On the 2026 data the list holds **137 athletes**:
- 128 from races (global 32, area 49, Gold 61, National 24; some athletes qualify more
  than once). The National championships added 12 new athletes (7 Chinese, 3 Russian,
  2 Japanese); the other 12 of their medallists were already in.
- 48 from the season lists, 9 of them not already in through races:
  - the half-marathon and marathon lists add 10 per gender each;
  - the 10,000 m list adds 9 women and 8 men.
- Until 30 November 2026 the list held 129: dropping 20 km RW removed the top 3 of the
  African Championships 20 km walks (Accra, May). Four athletes left the list (Souad Azzi,
  Silvia Jerono Kemboi, Wubalem Shugute, Yasin Abduselam Abdulwahab); Stephen Ndangiri
  Kihu and Misgana Wakuma stay through other placings. The 20 km list had added nobody.
- For 2026 the thin 2025 half-marathon and marathon lists make the threshold loose, which
  is acceptable in the first year of the new distances.

Other rules tried during planning, with their 2026 counts:

| Rule | Athletes |
|---|---|
| First proposal (extra top 3, Silver winners, top-20 lists) | 156 |
| Area championships top 5 | 164 |
| This rule, but with top-20 lists | 144 |

Profiles are fetched by GitHub Actions in batches of 8, at 01:00 and 13:00 UTC. Road
running uses 07:00 and 19:00.

## 4. Research specifics

- **Race reports.**
  - World Athletics' own reports cannot be read since 22 Dec 2026. Reports come from Marcia
    dal Mondo, federations (USATF, RFEA, FIDAL), championship organisers and national
    press, found through the press reader (`RaceWalking/config/press_sources.json`) and one
    search per race.
  - Smaller meetings often have none. Write no file then.
  - Times at a meeting with several events: give each event in `story` (women and men),
    half marathon and marathon first.
- **Entries.** Researched for **Championship and Gold races only** (`entries_tiers`).
  A review of the 2026 races (30 November 2026) found:
  - championships: official entry lists (World Athletics, organisers) and federation team
    selections, published two or more weeks before, so the Monday run finds them;
  - Gold: a World Athletics preview naming the leading walkers, published 3 days before
    the race (2026: Dudince, Poděbrady, Rio Maior, A Coruña, Madrid; none found for Taicang);
  - National, Extra, Silver and Bronze: no entry list; at most a press piece (Warsaw,
    Takahata) or an expected number of starters (Alytus). These are listed as upcoming
    without a search.

  Gold previews come out on Tuesday to Thursday, after the Monday run. A **midweek
  preview run** (`athletics-previews` skill; settings `preview_run`) researches only the
  Championship and Gold races starting in the next 1-4 days. With no such race it stops
  at once. Planned for Thursday afternoon (UTC): it catches previews for Friday to Sunday
  races. An empty field after a search is a valid result (`searched` set, `note` says so).
- **Teams.** Coach and shoe sponsor as for road running. Walkers' coaches are often
  national coaches; record what a source states. Shoe deals are rarer: `null` with a note
  is common.
- **News.** World Athletics, European Athletics, the AIU, national federations, and the
  sources in `news_sources`. Judging decisions (red cards, penalty zone, disqualification)
  and rule changes are race-walking news worth including.
- **Prize money.** Not researched for now (`prize_money: false`). World Athletics pays
  prize money at its championships and at Gold tour meetings, but breakdowns are rarely
  published, and a meeting holds several events, so one table per race does not fit.

## 5. A new season

1. Add the year to `seasons` in `config/disciplines/race-walking.json` in the autumn
   before. The calendar search picks up its races as soon as World Athletics lists them.
2. Check the first calendar of the new season against the table in section 2, especially
   the championships and the Extra matches.
