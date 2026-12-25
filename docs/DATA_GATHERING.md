# Athletics Tracker: data gathering specification

Version of 16 November 2026. The project continues into 2027 and later seasons, and so
does this work (section 6). Specifies the four kinds of data that cannot be fetched
automatically and have to be researched: **prize money**, **announced elite fields and
withdrawals**, **race reports**, and **athlete teams** (coach, manager, agency, shoe
sponsor; section 5). It defines what to collect, from where, in what
format, to what standard, and what is still outstanding.

The overall project is described in [SPECIFICATION.md](SPECIFICATION.md). Each kind of
data is gathered by its own pipeline stage, a skill under `.claude/skills/`
(`athletics-prize-money`, `athletics-entries`, `athletics-reports`, `athletics-team`,
`athletics-news` for the week's news, and `athletics-integrity` for doping and integrity
decisions, section 5b). The skills are the operational short form of
this document; if a skill and this document disagree, this document is right and the
skill should be corrected. Every stage's output is checked by `scripts/check_stage.py`
and the `athletics-check` reviewer before the next stage uses it.

**Since 22 Dec 2026** World Athletics blocks automated access with a bot check. The
research stages no longer open worldathletics.org pages (rule in the researcher agents),
the race reports stage (section 4) works from organisers and the press, and athlete profiles are no longer fetched
(the stored ones are frozen; section 5 works from them). The calendar, results and top
lists come from the owner's Monday browser run (SPECIFICATION.md, "the browser run").

## 1. Principles for all four

1. **Only what a source states.** Never fill a gap from memory, from an earlier year, or
   by estimate. Missing is recorded as missing.
2. **Every fact has a source that was actually opened.** A search-result summary is not
   a source; open the page.
3. **This year's edition only.** Prize tables, fields and reports from earlier years are
   not carried over.
4. **Grade the reliability** using the scales below, and record the date checked.
5. **History is never deleted.** Corrections are made by adding, not by overwriting,
   wherever the format has a history.
6. **Names as World Athletics writes them** in `data/results/<raceId>.json` or the top
   lists (given name, then FAMILY NAME in capitals). When a source uses a different
   name, keep the World Athletics name, add `athleteId`, and mention the other name in
   the note.
7. **Summaries in our own words.** Do not copy sentences from articles. Short quotes
   from an athlete are acceptable when they carry the reason for something.
8. After any change, run `python scripts/build_index.py` and check the affected race and
   athlete pages. `python scripts/status.py --missing` shows what is outstanding.

Source ranking, used throughout:

| Grade | Meaning | Examples |
|---|---|---|
| Official | The race organiser, World Athletics, or the athlete themself | Race website, organiser press release, official guidebook, athlete's verified social media |
| Reported | A major or specialist news outlet | World Athletics news, LetsRun, Athletics Weekly, Runner's World, Citius Mag, Marathon Handbook, national press |
| Unconfirmed | One secondary source, an aggregator, a betting or content-farm site, a forum, a rumour | |

## 2. Prize money

### What to collect

For each priority race, for this year's edition:

- place-by-place prizes for the open (elite) division, as many places as published;
- whether women and men are paid the same;
- the bonus rules (course record, world record, time bonuses);
- bonuses reported as actually paid after the race;
- currency.

Never included: appearance fees, sponsor or shoe-company bonuses, national-division or
masters prizes, series prizes (for example the Marathon Majors series jackpot).

### Where to look

1. The race's official website, media guide, elite athlete regulations or guidebook.
2. The organiser's press releases.
3. Major or specialist press published around race day.
4. Aggregator "prize money breakdown" sites only as a last resort, graded low.

### Format: `config/prize_money.json`, one entry per race under `races`

```json
"7235564": {
 "name": "TCS New York City Marathon",
 "currency": "USD",
 "places": [100000, 60000, 40000, 25000, 15000, 10000, 7500, 5000, 2500, 2000],
 "places_note": "optional: what is missing or unusual",
 "bonus_rules": "Course record $50,000 (winner only).",
 "awarded_bonuses": [
  {"gender": "M", "place": 1, "amount": 50000, "note": "Course record bonus (reported)"}
 ],
 "confidence": "high",
 "checked": "2026-11-16",
 "sources": ["https://..."]
}
```

- `places` is a list from first place down. If women and men differ, use
  `{"W": [...], "M": [...]}`.
- `awarded_bonuses` only for bonuses a source reports as paid or earned; identify the
  athlete by gender and finishing place.
- `confidence`: `high` = official source or several agreeing sources; `medium` = one
  source; `low` = partial or conflicting.
- Amounts are recorded in the currency the race pays in, never converted. The dashboard
  converts every amount to US dollars at the exchange rate of the race date (its
  `startDate`), all from one source: the daily rates of the free currency-api
  (github.com/fawazahmed0/exchange-api). `scripts/fetch_rates.py` stores the rate of each
  non-USD prize currency on its race date in `data/exchange_rates.json`, once (past rates
  do not change); it runs in every update.yml run. Until a race's rate is stored, the
  dashboard shows its amounts in their own currency and leaves them out of US-dollar
  totals. A currency the source does not list is recorded under `searched` with outcome
  `currency not listed`.

### Rules

- If sources conflict and no official source settles it, do not enter the race.
- A race searched for without an entry (no table for this year, conflicting sources, a
  currency without a rate) is recorded under `searched` in the same file: `name`,
  `checked`, `outcome` (`not found`, `conflicting`, `currency not listed`), `note` and
  `sources_tried`. The weekly work list waits 28 days before handing it out again, so the
  backlog moves on to other races instead of repeating the same five every week.
- If only some places are known, enter those and say so in `places_note`.
- Multi-event championships use `places_by_event` instead of `places`: one table per event
  distance, keyed as in the race's results file (`mile`, `5km`, `half-marathon`).
  Individual prizes only; team prizes are described in `bonus_rules`.

### Current state

Entered for 2026 (14 December 2026), 40 races:
- high: Tokyo, London, New York, Chicago (places 1–5), Berlin, Mexico City, Valencia,
  Shanghai, Singapore, Hong Kong, Mumbai, Dubai, Beijing, Istanbul, Burj2Burj Half,
  Delhi Half, Bengaluru 10K, Okpekpe 10 km, Lisbon Half (places 1–5, from the organiser's
  regulations PDF);
- medium: Boston, Ras Al Khaimah Half, Brașov 10K, Guadalajara Half, Hong Kong–Zhuhai–Macao
  Bridge Half, Daegu (winner), Port Gentil 10 km (winner), Ljubljana (winner);
- low: Nagoya Women's (winner, ¥15,000,000 from one press report, backed by the organiser's
  2027 figure; owner's decision), Paris (places 1–3, one Kenyan outlet);
- Road Running Championships (medium, per event, from Race Results Weekly's annotated
  results; men's 5 km places 5–8 left out because RRW prints the mile's amounts there);
- medium, from Race Results Weekly (rrm.com) "Results Catch-Up" pages, which print what
  each finisher earned: Houston Marathon and Houston Half (with course-record bonuses),
  Seoul (with course-record bonus), Wuxi, Málaga Half (places 1–3), Berlin Half, Sydney
  (with course-record bonus), Frankfurt, Valencia Half, Shenzhen. Seoul, Frankfurt and
  Valencia Half graded prizes by time, so their tables are what was paid in 2026. Each
  was checked against RRW's page text, not a summary, and the winners and times match our
  results. RRW lists many more races without amounts ("Not reported", "By private
  arrangement") and does not cover Chongqing, Lagos, Shanghai Half, Meishan, Lille,
  Lanzhou, Dongying or Hangzhou.

On 14 December every earlier 2026 entry that RRW also covers was compared with its page
text. Every amount we already had agreed with RRW, so RRW's lower places were added and
the confidence raised (to high where an earlier independent source agreed, to medium where
that source was weak). RRW also gives the bonuses actually paid: London's time bonuses
(replacing a press estimate), Berlin's time bonuses and Hong Kong's Marathon Challenge
bonuses. Valencia now shows what each place was paid, since slower finishers fall into
lower time bands. Beijing's CNY 60,000 record bonus is converted at the race-day rate
(USD 8,973); RRW's USD 7,472 fits no 2026 rate. RRW prints no amounts for Daegu, Paris
("Yes, but not reported"), Port Gentil, Ljubljana, Burj2Burj or the Bridge Half, and
has no page for Tokyo, Nagoya, Lisbon Half, Mexico City, Guadalajara Half or Okpekpe.

Searched without an entry on 14 December 2026 (see `searched` in the file): every other
2026 race that was run, 32 in all, each now also checked against RRW. Lagos is
`conflicting`; the rest are `not found`, mostly because the organiser's pages already
show 2027 or give the table only as an image. PDFs the research tools cannot read were
downloaded and read as text on 14 December (Lisbon: entered; Frankfurt, Hamburg,
Rotterdam, Valencia 10K: no amounts; Marugame: Japanese text not extractable).

Entered for 2027 before race day (14 December 2026), from tables organisers have already
published: Tokyo, Nagoya Women's (winner), Hong Kong, Mumbai, Málaga Half (high); Houston
Half (low, winner, one aggregator). Searched: Hong Kong Half and Valencia Half (tables not
readable). Houston Marathon and Wan Jin Shi 2027 also have figures out but are not yet in
the 2027 label calendar. A race entered before it is run gets no `awarded_bonuses` until
results exist; non-USD amounts show in their own currency until the race-day rate is
fetched. Since 14 December 2026 the weekly work list also hands the prize-money stage the
races of the next six weeks that have no entry (`prize-money.upcoming`, up to 8, nearest
first).

To improve: Boston needs places 4 and lower and a source that could be opened; Chicago
needs places 6–10 if paid; Berlin needs a second source and its bonus rules; London's
$300,000 bonus for the winner is a press estimate.

Unresolved: Sydney. No 2026 open-division table was found; earlier sources disagreed on
the international elite prizes (one gives AUD 100,000 for the win, another calls the
figures unconfirmed).

## 3. Announced elite fields and withdrawals

### What to collect

For each priority race from six weeks before race day until the results are in:

- every elite athlete announced to run, with nationality, gender and best time at the
  distance ("debut" if it is their first);
- every change: new names, re-confirmations in newer sources, and **every withdrawal
  with its reason**;
- after the race: announced athletes who did not start, and why.

### Where to look

1. The race's official website and press releases (elite field announcements usually
   come in two or three waves, with a final start list in race week).
2. The athlete's own verified social media for withdrawals.
3. Major or specialist press. (World Athletics previews were read until 22 Dec 2026;
   the site now blocks automated access.)

### Format: `data/entries/<raceId>.json`

```json
{
 "raceId": 7235578,
 "race": "Maratón Valencia Trinidad Alfonso Zurich",
 "checked": "2026-11-16",
 "note": "what is still missing, e.g. final start list not published yet",
 "entries": [
  {"name": "Yomif KEJELCHA", "nat": "ETH", "gender": "M", "pb": "1:59:41",
   "athleteId": "optional",
   "history": [
    {"date": "2026-07-02", "type": "announced", "reliability": "official",
     "note": "optional", "source": "https://..."},
    {"date": "2026-11-13", "type": "withdrawn", "reliability": "official",
     "reason": "Injury during his build-up; type not given.",
     "note": "optional detail or short quote", "source": "https://..."}
   ]}
 ]
}
```

Event types: `announced` (first time named), `confirmed` (named again in a newer
source), `withdrawn`. The current status is taken from the latest event. The reliability
shown for a starter is the best grade among the events since their last withdrawal.

### Rules

- `date` is when the announcement or withdrawal was made, not when it was found. If only
  the month is known, write `2026-08`.
- Never delete or rewrite an event, and never rename an athlete already in a file. If an
  athlete re-enters after withdrawing, append a new `announced` event. New events go at
  the end of the list with their real dates; the site sorts each history by date, so an
  older event found late is still placed correctly.
- An existing event or name changes only when the owner decides it: the researcher lists
  suspected errors as "Corrections for the owner", and an approved correction is made in
  a run for that race alone. Example: on 25 Nov 2026 the owner had Sawe's Berlin
  withdrawal re-sourced to the organisers' notice, and named the Valencia entrant
  "Alexander MUTISO MUNYAO" (organiser's and World Athletics' names together).
- A `withdrawn` event must have a `reason` in the source's terms: the injury and which,
  illness, visa, switched to another race. If none was given, write "No reason given."
  Its source reports that athlete's withdrawal (not a preview of another race that
  mentions it). Two `withdrawn` events for the same withdrawal must not disagree.
- A site that reprints an organiser's release is graded Reported; Official needs the
  organiser's own page.
- When a better source confirms an entry, append a `confirmed` event with the better
  grade rather than changing the old one.
- Set `checked` to today's date on every review, even when nothing changed.
- A known withdrawal is worth recording even when the full field was never tracked (as
  for Sawe and Berlin 2026); say so in `note`.
- After the race, compare the list with `data/results/<raceId>.json`. For an announced
  athlete not in the results with no withdrawal recorded, search once for the reason and
  record it, or note that they did not start, reason unknown. Bear in mind the results
  hold only the top 20. That note goes on the athlete's latest history event, not in the
  file's `note`, which stays a few sentences long (every text field is limited to 2,000
  characters by `scripts/validate.py`).
- **Every race of the season is covered, not only upcoming ones.** Races already run
  whose field was never tracked form a backlog (`entries.backlog` in the work list, five
  per weekly run, Majors and Platinum first, most recent first). For these the field is
  reconstructed from the announcements and press releases made before the race, with
  their original dates, plus any withdrawals and their reasons, then compared with the
  results. When the search is finished, `"searched": "<date>"` is set in the file, even
  if nothing was found (empty `entries`, explained in `note`), so the race leaves the
  backlog. A file holding only a stray withdrawal (Berlin) stays in the backlog until
  then.

### Current state

- Valencia Marathon (6 Dec): 15 athletes announced, one withdrawn (Kejelcha, 13 Nov,
  injury). Six of the women were last confirmed in the July list. The organisers
  promised a complete line-up in October and it has not been found. Agnes Jebet Ngetich
  is graded Reported; the original announcement of her debut has not been found.
- Berlin Marathon (27 Sep, run): Sawe's withdrawal only.
- The other eleven upcoming races have no file yet.

## 4. Race reports

*Since 22 Dec 2026 World Athletics race reports cannot be read (bot check). Since 25 Dec
2026 the summaries come from organisers and the press; the owner accepted the pilot
reports that day. Stored World Athletics summaries stay on the dashboard.*

### What to collect

From a report of each priority race:

- **weather and conditions** as stated (temperature, humidity, wind, rain, course
  difficulty);
- **how each race was won**: who led, where the decisive move came, the margin;
- **a note per key athlete** on what they did: led from the start, attacked at a given
  point, outsprinted a rival, faded after an injury, debut, record. Include favourites
  and defending champions who underperformed;
- **notable athletes who did not finish**, with the reason if given.

### Where to look

1. The press reader's items about the race (section 5c), which the work list gives as
   `articles`: published from the day before the start (a feed dates its items in its own
   time zone) to ten days after the end; those from the last day on come first, then those
   from during the meeting, then the day before, each by grade.
2. One search per race, in English and where useful in the country's language: the
   organiser's site, then specialist press (Race Results Weekly, German Road Races, AIMS,
   LetsRun, Japan Running News; Marcia dal Mondo for race walking), then national press.
3. An aggregator (FatMarathoner) only when nothing better opens, graded Unconfirmed.
4. Bare results are not a report. If nothing tells how a race went, write no file and
   record the search in `data/reports_searched.json` with `"scope": "press"`; the race is
   offered again after 28 days. Entries without `scope` are searches of World Athletics
   only, made before the block; they do not hold a race back.

What to expect, from a test of 25 Dec 2026: the Majors and most Platinum races in Europe,
America and Japan have full reports; many Chinese, Indian, African and Gulf races have
podiums only, one aggregator, or nothing readable.

### Format: `data/reports/<raceId>.json`

```json
{
 "raceId": 7235563,
 "title": "the report's headline",
 "source": "https://...",
 "publisher": "AIMS",
 "reliability": "reported",
 "other_sources": ["https://..."],
 "published": "2026-10-11",
 "written": "2026-11-16",
 "weather": null,
 "story": {"W": "two to four sentences", "M": "two to four sentences"},
 "performances": [
  {"name": "Jacob KIPLIMO", "gender": "M", "note": "what he did in the race"}
 ],
 "dnf": [
  {"name": "Selemon BAREGA", "gender": "M", "note": "context; reason or 'no reason given'"}
 ]
}
```

### Rules

- `publisher` (whose page `source` is) and `reliability` (section 1) are required for every
  source other than World Athletics; files without them are World Athletics summaries
  written before the block. `other_sources` is optional: further pages a fact came from.
- A page that names other winners than the stored results is not used.
- `weather` is `null` when the report says nothing. Do not add weather from other
  sources unless a separate field is introduced for it (see section 7).
- An athlete who finished but dropped out of contention goes in `performances`, not
  `dnf`.
- Reports use everyday names that can differ from World Athletics' result names (for
  example "Tadese Bikila" for Tadese TAKELE, "Alexander Mutiso Munyao" for Alexander
  MUNYAO). Use the results name, add `athleteId`, and mention the report's name in the
  note.
- The stored results are the official record. Where the report gives a different time
  or place, write the official figure with the report's in brackets, e.g. "2:18:08
  (report: 2:18:09)". A mismatch like this does not stop the report from being used.
- After building, check that every named athlete was matched: unmatched names are not
  linked and do not appear on any profile.

### Current state

Summarised: Tokyo, Boston, London, Sydney, Berlin, Chicago, Amsterdam, Valencia Half,
New York, Hong Kong-Zhuhai-Macao Bridge Half (full reports); Beijing, Delhi, Ljubljana
(short items inside the Amsterdam report).

Of these thirteen, only three reports mention the weather and only two name
non-finishers, none with a reason.

## 5. Athlete teams: coach, manager, agency, shoe sponsor

### What to collect

For every athlete with a profile in the tracker, and for each new profile as it arrives:
the current **coach**, **manager**, **agency** and **shoe sponsor**.

### Where it comes from

| Item | Source | How |
|---|---|---|
| Manager | The "athlete representative" the World Athletics profile listed until the site's redesign of 14 Dec 2026; WA no longer shows it | Kept from the last profile read before the redesign (name, country and business website only; contact details are never stored), with its date (`representativeAsOf`). Graded Reported, not verified. To be reviewed with the finished site: if WA does not show representatives again, another source is needed |
| Agency | The website World Athletics listed for the representative, mapped to an agency name in `config/agencies.json` (`by_website`) | Automatic once the website is in the map; graded Reported like the manager. For a representative with no website, research the agency once and add it under `by_representative` with a grade and source; it then applies to all their athletes |
| Coach | Organiser, agency and brand pages; interviews; specialist press | Researched |
| Shoe sponsor | The brand's own announcement or athlete page; the agency's profile; press that names the sponsor | Researched |

### Format: `data/team/<athleteId>.json`

```json
{
 "athleteId": "14833335",
 "name": "Sabastian Kimaru SAWE",
 "checked": "2026-11-16",
 "coach": {"value": "Claudio Berardelli", "reliability": "reported",
           "source": "https://...", "note": "optional", "verified": false},
 "shoe": {"value": "adidas", "reliability": "reported", "source": "https://...",
          "note": "optional", "verified": false},
 "agency": {"...": "only to override or supply what the profile does not give"},
 "manager": {"...": "only to override the profile"},
 "manager_note": "optional, e.g. a conflict between sources"
}
```

### Rules

- `verified` is `true` only when the source page was opened and states the fact. Entries
  found through a search summary are `false` and show "to verify" on the dashboard.
- A brand an athlete was seen racing in is graded Unconfirmed unless a source calls it
  their sponsor. Shoe deals change often: prefer sources from the last two years and say
  so in the note when the source is older.
- Nothing found: `value` is `null` with a note. Self-coached: `value` is `null`, with the
  note and source saying so. Never infer a coach from a training group or a nationality.
- Spell names the same way every time, because the coach, manager, agency and brand
  pages group athletes by name. Brands: adidas, Nike, ASICS, PUMA, New Balance, Under
  Armour, On, HOKA, Saucony, Brooks, Mizuno, Li-Ning, Xtep, 361°, Anta.
- On a change, update the value and keep the previous one in the note with the date.
- World Athletics was taken as right about the current representative. Its listing is
  now frozen at the redesign (14 Dec 2026), so a newer press report naming someone else
  may simply be more recent: record it in `manager_note` with its date.

### Current state (29 profiles)

| Item | Found | Notes |
|---|---|---|
| Manager | 26 | From World Athletics. Three athletes have no representative listed |
| Agency | 17 | 13 from the representative's website, 3 through Eric Lilot (Unconfirmed), 1 researched (Unconfirmed) |
| Coach | 19, plus one self-coached | All from search summaries; none opened and verified yet |
| Shoe sponsor | 16 | Three from the brand or agency itself; four rest on one weak source or on "seen racing in" and are graded Unconfirmed |

To do: open and verify the 37 researched entries; find the agency for the representatives
with no website (Monica Pont Chafer, Karen Lin, Stephen Haas, Christian Calanni, Jozsef
Babinyecz, Hannah Biwott-van de Veen); confirm that Eric Lilot works for Demadonna;
resolve Kidsan Alema (Moyo Sports has a profile for her, World Athletics lists Monica
Pont Chafer); resolve Justus Kangogo's coach (two names in one article). Six athletes have
nothing beyond the World Athletics representative. About 740 athletes still await a
profile and so have no team data.

## 5a. Race backlog as of 16 November 2026

Run `python scripts/status.py --missing` for the current list. Suggested order within
each task: Platinum before Gold, most recent first.

### Races already run (50)

`P` = prize money, `R` = race report; a dash means still to do. Announced entries and
withdrawals (added 17 November 2026) are also still to do for every race run so far: none
had its field tracked, Berlin has only Sawe's withdrawal.

| Date | Race | Tier | P | R |
|---|---|---|---|---|
| 11 Jan | Xiamen Marathon | Platinum | – | – |
| 11 Jan | Houston Marathon | Gold | – | – |
| 11 Jan | Houston Half Marathon | Gold | – | – |
| 16 Jan | Doha Marathon | Gold | – | – |
| 18 Jan | Chongqing Marathon | Gold | – | – |
| 18 Jan | Hong Kong Marathon | Gold | – | – |
| 18 Jan | Mumbai Marathon | Gold | – | – |
| 25 Jan | Osaka Women's Marathon | Platinum | – | – |
| 8 Feb | Burj2Burj Half Marathon | Gold | – | – |
| 14 Feb | Lagos City Marathon | Gold | – | – |
| 14 Feb | Ras Al Khaimah Half Marathon | Gold | – | – |
| 15 Feb | Barcelona Half Marathon | Gold | – | – |
| 22 Feb | Guadalajara Half Marathon | Platinum | – | – |
| 22 Feb | Daegu Marathon | Gold | – | – |
| 22 Feb | Osaka Marathon | Gold | – | – |
| 1 Mar | Tokyo Marathon | Platinum, Major | done | done |
| 8 Mar | Nagoya Women's Marathon | Platinum | – | – |
| 15 Mar | Seoul Marathon | Platinum | – | – |
| 15 Mar | Meishan Renshou Half Marathon | Platinum | – | – |
| 15 Mar | New Taipei City Marathon | Gold | – | – |
| 15 Mar | Shanghai Half Marathon | Gold | – | – |
| 22 Mar | Wuxi Marathon | Gold | – | – |
| 29 Mar | Yangzhou Half Marathon | Platinum | – | – |
| 12 Apr | Rotterdam Marathon | Gold | – | – |
| 12 Apr | Paris Marathon | Gold | – | – |
| 19 Apr | Istanbul Half Marathon | Gold | – | – |
| 20 Apr | Boston Marathon | Platinum, Major | partial | done |
| 26 Apr | London Marathon | Platinum, Major | done | done |
| 26 Apr | Gifu Half Marathon | Gold | – | – |
| 26 Apr | World 10K Bengaluru | Gold | – | – |
| 24 May | Lanzhou Marathon | Gold | – | – |
| 30 May | Okpekpe 10 km | Gold | – | – |
| 28 Jun | Port-Gentil 10 km | Gold | – | – |
| 30 Aug | Sydney Marathon | Platinum, Major | conflict | done |
| 30 Aug | Mexico City Marathon | Gold | – | – |
| 19–20 Sep | World Road Running Championships | Championship | not supported | – |
| 27 Sep | Berlin Marathon | Platinum, Major | one source | done |
| 27 Sep | Taiyuan Marathon | Gold | – | – |
| 11 Oct | Chicago Marathon | Platinum, Major | places 1–5 | done |
| 18 Oct | Amsterdam Marathon | Platinum | – | done |
| 18 Oct | Beijing Marathon | Gold | – | short |
| 18 Oct | Ljubljana Marathon | Gold | – | short |
| 18 Oct | Delhi Half Marathon | Gold | – | short |
| 18 Oct | Dongying Marathon | Gold | – | – |
| 24 Oct | Jakarta Half Marathon | Gold | – | – |
| 25 Oct | Valencia Half Marathon | Gold | – | done |
| 1 Nov | New York City Marathon | Platinum, Major | done | done |
| 1 Nov | Istanbul Marathon | Gold | – | – |
| 1 Nov | Hangzhou Marathon | Gold | – | – |
| 15 Nov | Hong Kong-Zhuhai-Macao Bridge Half | Platinum | – | done |

Totals: prize money entered for 6 of 50 (44 to do, of which Sydney is unresolved and the
championships are not supported); race reports summarised for 13 of 50 (37 to do; some
will have no World Athletics report).

### Upcoming races (12): announced entries

| Date | Race | Tier | Entries |
|---|---|---|---|
| 6 Dec | Valencia Marathon | Platinum | tracked; final start list outstanding |
| 6 Dec | Shanghai Marathon | Platinum | – |
| 6 Dec | Singapore Marathon | Gold | – |
| 6 Dec | Shenzhen Marathon | Gold | – |
| 12 Dec | Sharqiyah International Race 5 km | Platinum | – |
| 12 Dec | Sharqiyah International Race Half Marathon | Gold | – |
| 12 Dec | Abu Dhabi Marathon | Gold | – |
| 20 Dec | Bangsaen21 Half Marathon | Platinum | – |
| 20 Dec | Guangzhou Marathon | Gold | – |
| 20 Dec | Taipei Marathon | Gold | – |
| 20 Dec | Kolkata 25K | Gold | – |
| 27 Dec | Shanghai Elite 10K | Gold | – |

One combined search for the Shanghai, Singapore, Shenzhen and Abu Dhabi fields found
nothing; each needs its own search, starting from the organiser's site. Several of these
races announce late and mainly in Chinese.

After each of these races is run, its prize money and race report join the backlog above.

### Suggested order of work

1. Entries for the six December races in the next four weeks, Valencia's final start
   list first.
2. Race reports for the Platinum races without one (Xiamen, Osaka Women's, Guadalajara,
   Nagoya, Seoul, Meishan, Yangzhou) and for the World Road Running Championships.
3. Prize money for the remaining Platinum races and the unresolved Majors (Sydney,
   Boston, Chicago, Berlin).
4. Race reports, then prize money, for the Gold races, most recent first.
5. Announced entries and withdrawals for the races already run: the Majors first
   (Tokyo, Boston, London, Sydney, Berlin, Chicago, New York), then Platinum, then Gold,
   most recent first.

## 5b. Integrity decisions (doping bans that annul results)

### What to collect
Every decision of the Athletics Integrity Unit (or, on appeal, the Court of Arbitration
for Sport) that annuls a result we hold: athlete, decision date and status, ban,
disqualification period, decision and press release links, and later the appeal and its
outcome. Recorded in `data/integrity/cases.json` (format in the `athletics-integrity`
skill).

### Where it comes from
- `scripts/fetch_integrity.py` (part of every fetch) reads the AIU's
  [first-instance decisions](https://www.athleticsintegrity.org/disciplinary-process/first-instance-decisions/),
  [pending appeals](https://www.athleticsintegrity.org/disciplinary-process/pending-appeals/),
  [appeal decisions](https://www.athleticsintegrity.org/disciplinary-process/appeal-decisions/)
  and [news archive](https://www.athleticsintegrity.org/knowledge-centre/news-archive/)
  into `data/integrity/aiu.json`, matches the rows to athletes in our results and top
  lists (name and nationality), and stores each matched decision PDF as text.
- The decision text gives the exact disqualification period ("results on and since …").
- A ban reported in the news before the AIU lists it is not recorded until the AIU (or
  CAS) publishes it.

### Rules
- **The original result is never removed.** It stays on its line with its time, struck
  through, with a note and the decision link, on the results page and on the athlete's
  page. The prize money passes to the athletes moved up; the banned athlete's page keeps
  the forfeited amount.
- Decisions are processed when they are published, including "AIU decision appealable".
  After that the stage follows the case: an appeal listed under pending appeals is
  recorded (the disqualification stays in force), and an appeal decision updates the ban
  and disqualification period, keeping the earlier values in the case's history.
- When World Athletics has already removed the line, it is restored from a dated
  secondary source that printed the result before the annulment (for example Race Results
  Weekly), named in the case.

### Current state (14 December 2026)
Six AIU decisions since 2025 name athletes in our data (Ruti Aga, Philemon Kiplimo,
Tiruye Mesfin, Ruth Chepngetich, Cornelius Kibet Kiplagat, Judy Jelagat Kemboi). Peres
Jepchirchir's ban was reported in the news on 19 November 2026 but was not yet in the AIU
tables.

## 5c. Press register and press index

The sources the news stage reads beyond World Athletics, organisers and the AIU are listed
in `config/press_sources.json` (road running) and
`RaceWalking/config/press_sources.json` (race walking, since 25 Dec 2026). The plan behind
it is `docs/plans/newsletter-broader-sources.md`.

| Field | Meaning |
|---|---|
| `access` | `feed`: read every week by `scripts/fetch_press.py`. `page`: no usable feed; the news stage opens the page itself. `blocked`: could not be read on the date in the note; not tried |
| `kind`, `grade` | specialist, national, federation, organiser or agency; graded official, reported or (aggregators) unconfirmed as in section 1 |
| `language` | two-letter code; titles in the register's `translate` languages get an English title (see the weekly press review below) |
| `match` | which feed items are kept: `names` (only those naming an athlete in focus or a race near today), `running` (also those with a road-running word of the language, from `keywords`), `all` |

`race_aliases` in the register gives the other names of a race's city, in other languages
and scripts or as the race is known (Bangsaen for Chon Buri, コルカタ for Kolkata). Add a
name there when a race was reported but not recognised. `generic_names` lists race names
that do not say which race it is ("World Race Walking Tour"): those races are matched by
city only. `word_cities` lists cities whose name is an ordinary word in a language (Nomi,
Italian for "names"): there only the capitalised name inside a sentence counts.

`scripts/test_press_matching.py` tests the matching with genuine and lookalike titles on
every GitHub run; a failure marks the run as failed but holds back no data. When an article
is matched to the wrong race, add it there as a case, then fix the register or the script.

**The press reader** (`scripts/fetch_press.py`, part of `fetch_all.py`, optional) keeps 21
days of items in `data/press_index.json`: source, title, link, date, a short plain-text
summary, the athletes in focus and the races it names. It never stores article text.
- Athletes are matched by every word of the family name and one word of the given name,
  accents ignored. Amharic and Japanese sources write names in their own scripts, so they
  are kept by their running words and scanned by the news stage.
- Races are matched by name, or by city (or one of its `race_aliases`) together with a word
  for their distance. Meetings with several events (race walking) need a race walking word
  instead, unless the source covers nothing else.
- Each run prints the race coverage: which races of the last 21 days have an item from race
  day on, and which have none.
- Tags are hints for the news stage, which opens the article before using anything from
  it (principle 2). An item from a site the agents cannot open (see the register's
  notes) cannot be cited.

State on 21 December 2026:
- **Register:** 38 sources (29 feeds, 5 pages, 4 blocked) in English, Swahili, Amharic,
  Japanese, Spanish, Italian, French, German and Portuguese.
- **First run:** 95 items, 18 of them naming athletes in focus.
- **Not usable:** social networks (Instagram, X, Facebook, TikTok, Strava, YouTube) need a
  login, so they are not in the register; athletes' posts reach the tracker only when the
  press quotes them. Agency sites have little dated news and serve the team stage
  instead.

Changed on 25 December 2026: German Road Races, Race Results Weekly, AIMS, Khaleej Times,
The National and FatMarathoner added; Watch Athletics and Daily Sabah recorded as blocked.
Of the 11 races of 6-20 December, the reader now recognises an item for 6 (2 before).

Never delete a source from the register while the index holds its items: set its `access`
to `blocked` instead. The reader leaves out items without a usable link or title and says
how many; a feed it cannot read never stops the others.

To add a source, test its feed with the reader and record what you found in `note`, with
the date. A feed that fails, or a press outlet with nothing in the window, prints a
warning in the fetch summary.

**The weekly press review** is the dashboard page `#/press/<week>`, linked under each
newsletter. The newsletter itself does not change.
- Each item in the index has `firstSeen`, the day the reader first stored it. Every run
  writes `data/press/<ISO week>.json` with the items first seen in that week, so an
  article is in one weekly review only. A later run in the same week rewrites that
  week's file; earlier weeks stay as they were.
- The 21-day window remembers what was already shown: an article that leaves a feed and
  comes back is not new again, and an article older than 21 days is never stored.
- **English titles:** the register's `translate` languages (`ja`, `sw`, `am`) get an
  English title from the `press` stage (`athletics-press`, run by the `athletics-translator`
  agent: files only, no web). They are kept in `data/press_translations.json`, keyed by
  the item's url, so a title is translated once. A title that reads like an instruction,
  or cannot be translated with confidence, is recorded under `skipped` with the reason,
  and is not offered again; to have it tried once more, delete its line there.
  The translation adds nothing to the title; the reviewer checks that.

## 6. Continuing into 2027 and later seasons

The work in this document does not end with a season. Each season brings a new set of
races, each with a new World Athletics id, and everything is gathered again for it.

What carries over and what does not:

| | Carries over to the new season? |
|---|---|
| Formats, rules, reliability grades | Yes, unchanged |
| Prize money | **No.** A new entry per race per year, from that year's sources. Last year's table is a guide to where to look, never a value to copy |
| Announced entries | No. A new file per race per year |
| Race reports | No. A new file per race per year |
| Athlete identities | Yes. Athlete ids are permanent, so a profile shows withdrawals and race notes from every season |
| The 2026 backlog | Stays open. Earlier seasons' gaps can still be filled; the new season's races take priority |

Timetable around the turn of the year:

- **October to December:** watch for the new season's label calendar (the update prints
  "no label races in the World Athletics calendar yet" until it appears). Once it is
  there it keeps growing through the season: new races, label changes and new label
  levels are listed in the weekly report (work list `calendar`), for the owner to act on
  (`tiers`, `label_levels_known`, `distance_overrides`, `extra_races`). Elite fields for the January
  races (Xiamen, Houston, Osaka Women's, Mumbai, Hong Kong, Doha and others) are
  announced from November.
- **Before the calendar is published:** January races have no World Athletics id, so no
  entry file can be made. Record announcements in the newsletter with sources, and keep
  a note of them; create the files as soon as the ids exist, with the original
  announcement dates.
- **When the calendar appears:** run `python scripts/status.py --missing`; create entry
  files for races in the next six weeks; compare the new priority set with last year's
  and note races that gained or lost a Platinum or Gold label.
- **1 February:** the previous season's list of athletes in focus closes automatically
  (`scripts/update_focus.py` in the weekly fetch) and its final list is carried into the
  new season. Nothing to do by hand; check the line it prints.
- **January:** finish the old season's last races (late December races, late results),
  then write the season look-back in the first newsletter of the year.
- **Each new season:** add the championship road races for that year to `extra_races`
  in `config/disciplines/road-running.json`; add that season's editions of the unlabelled
  extra races (`extra_unlabelled_races`: Hamburg Marathon, Lille 10 km, Herzogenaurach
  10 km) to `extra_races` with their event ids; check that every `extra_label_races` entry
  was matched (the calendar update lists the Extra races it found; a sponsor change in a
  race name can break a match).

Prize money in a new season: organisers often change the table (Tokyo has announced a
first prize of $170,000 for 2027, up from $80,000). Always confirm the year on the
source.

## 7. Open questions

- **Sydney prize money:** needs an official source for the international elite prizes.
- **Weather from other sources:** ten of thirteen reports say nothing about the weather.
  If weather matters for every race, a separate, clearly labelled field fed from a
  weather archive would be needed; it should not be mixed into the report summary.
- **Did-not-start detection:** results hold only the top 20, so an announced athlete who
  is missing may have finished lower. Storing the full finisher list would settle it.
- **Non-English sources:** many Asian label races publish fields only in Chinese,
  Japanese or Korean. These count as official sources; note the language in the event.
- **Cadence:** a weekly check can be up to a week late on a withdrawal. In the fortnight
  before a Major or other headline race, a second check mid-week is worth considering.

## 8. Weekly checklist

1. `python scripts/fetch_all.py --build`, then `python scripts/status.py --missing` (it lists
   every season).
2. Races run in the last 7 days: race report summary, then prize money.
3. Races in the next 6 weeks: review entries, append changes, set `checked`.
4. Races run in the last 7 days that had an entry list: compare with results.
5. A few items from the backlog in the suggested order, including entries for races
   already run.
6. `python scripts/build_index.py`; look at the changed race pages and at one athlete
   page per change.
7. Write the newsletter; commit researched files together with it.
