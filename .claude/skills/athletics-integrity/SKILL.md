---
name: athletics-integrity
description: Pipeline stage. Records doping and integrity decisions (Athletics Integrity Unit, CAS) that annul results we hold, in data/integrity/cases.json - new decisions when they are published (appealable ones included), then appeals and appeal outcomes. The build strikes annulled results through, keeps them on their line, and moves their prize money to the athletes moved up. Run by the athletics-weekly skill, or alone for named athletes.
argument-hint: "[week such as 2026-W51] [athlete names, optional] [discipline, default road-running]"
context: fork
agent: athletics-researcher-deep
---

# Stage: integrity decisions

Arguments: `$ARGUMENTS` (the ISO week; optionally athlete names to do only those)

**Discipline.** After the week, the arguments may name the discipline (`road-running`
when none is named; `race-walking`). Each discipline keeps its files in its own folder,
written `<root>` below: the repository root (nothing) for road running, `RaceWalking/`
for race walking (`root` in `config/disciplines/<discipline>.json` and in the work list).
Write only inside `<root>`; never change another discipline's files. Reading the
discipline's settings (`config/disciplines/<discipline>.json`) and the model files named
below, wherever they are, is fine.

The owner's rule: **an annulled result is never deleted.** It stays on the line where the
athlete finished, with the time, struck through, with a note and a link to the decision.
The athletes behind move up and the prize money passes to them; the banned athlete's page
still shows what was annulled and forfeited. You do not do the striking: you record the
decision in `<root>data/integrity/cases.json` and the build does the rest.

## What you get

`<root>pipeline/runs/<week>/worklist.json`, part `integrity`:

- `new`: rows of the AIU first-instance table that name an athlete in our data and are not
  yet in `cases.json`. Each has the AIU row (date, respondent, nat, violation, outcome,
  links, status), the matched `athleteId` and `name`, and `decisionText`: file names in
  `<root>data/integrity/decisions/` holding the decision PDF as text (read by the fetch script).
- `changed`: recorded cases whose status in the AIU table differs from ours
  (`recordedStatus`), e.g. "AIU decision appealable" became "Final AIU decision".
- `appealed`: recorded, not yet final cases that now appear in the AIU's pending-appeals
  table (https://www.athleticsintegrity.org/disciplinary-process/pending-appeals/).
- `appeal_decided`: recorded cases that now appear in the AIU's appeal-decisions table
  (https://www.athleticsintegrity.org/disciplinary-process/appeal-decisions/).
- Older decisions (before 2025) appear in `new` only when our data holds a result of that
  name inside the disqualification period, or the athlete is in focus (their profile shows
  past bans too). Record an athlete in focus's served ban like any other case, even when it
  annuls nothing we hold. These are often a different athlete of the
  same name: check carefully.
- `reported`: bans in our weekly news (`<root>data/news/`) for athletes in our data that no AIU
  table lists yet.

The fetched copy of all AIU tables and the news archive is `<root>data/integrity/aiu.json`.
Fetched files (`<root>data/integrity/aiu.json`, `<root>data/integrity/decisions/`, `<root>data/results/`,
`<root>data/toplists/`, `<root>data/calendar/`) are read-only for you.

## What to do

Work through `new`, then `changed`, `appealed`, `appeal_decided`, `reported`.
In the weekly run `changed` and `appealed` are already applied by
`scripts/integrity_prepare.py` before you start (status, final, appeal, a history entry):
confirm they are in `cases.json` and do not apply them a second time.

### A new decision (`new`)
Decisions are recorded as soon as they are published, **appealable ones included**.

1. **Same person?** Compare the decision text (`<root>data/integrity/decisions/<file>`) with
   our data: name, nationality, and where the text gives them, age or birth date and
   discipline (the athlete's World Athletics link in the text, if any, settles it). Common
   names often belong to several athletes. A clear mismatch: add an entry to `notSame`
   (`athleteId`, `name`, `decisionDate`, `reason`, `checked`) so it is not offered again.
   If you cannot tell, leave the item out and say so in your report.
2. **Read the decision.** From the decision text (the operative part, usually headed
   "Consequences" or "the following Consequences"), take:
   - the ban: start date and length in years (or the end date);
   - the disqualification period: the first date ("results on and since …", "from …")
     and, if given, the last date ("until …"). Copy the dates exactly. When there is no
     decision text, use the AIU table's outcome text and say so in `summary`.
   - Violation: the AIU table's violation text, shortened if needed.
   - Press release: if `<root>data/integrity/aiu.json` → `news` has an item about this
     athlete, use its link as `press`.
3. **Our results inside the period.** Look in `<root>data/results/` for every race of a season
   calendar whose `startDate` falls inside the disqualification period:
   - the athlete is listed: nothing more to do. The build strikes the line and moves the
     athletes behind up one place.
   - the athlete is **not** listed although they ran: World Athletics has already removed
     the line. Find the original line (place and time) in a dated secondary source that
     printed the result before the annulment, such as Race Results Weekly
     (rrm.com), the organiser's results, or a specialist outlet. Check that the athletes
     behind sit one place higher in our file than in that source. Add it under
     `restored` with that source. If you cannot find it, do not guess: say so in the report.
4. Write the case (format below), with `recorded`, `updated` and `checked` set to today.

### A status change (`changed`)
Set `status` and `final` from the AIU table. Add a `history` entry. Set `updated` and
`checked` to today.

### An appeal filed (`appealed`)
Set `appeal` to `{"filed", "appellant", "status"}` from the pending-appeals row (that
table has no links). The disqualification stays in force while the appeal runs. Set
`status` to "Under appeal" (keep `final` false), add a `history` entry, set `updated` and
`checked`.

### An appeal decided (`appeal_decided`)
1. Read the appeal-decisions row and, where it links one, the CAS award (open the PDF).
2. Fill `appeal.decided`, `appeal.outcome` (the table's outcome words) and `appeal.link`.
3. If the outcome changes the sanction, update `ban` and `dq` to the new values. The old
   values go into a `history` entry ("First-instance values: ban …, results disqualified
   since …"). If the appeal sets the decision aside so that no result stays annulled,
   keep the case and set `"lifted": true`: the build then strikes nothing for it.
4. Results outside the new period lose their strike at the next build, and their places
   and prizes come back. A `restored` line outside the new period: leave it and say so in
   the report (the owner decides whether World Athletics has reinstated it).
5. Set `status` "Final CAS decision", `final` true, `updated` and `checked` to today.

### A ban reported in the news (`reported`)
Look for the AIU's own publication: the first-instance table in
`<root>data/integrity/aiu.json` (by name), then the AIU news archive and press releases on
athleticsintegrity.org. Only a decision or press release on athleticsintegrity.org (or a
CAS award on tas-cas.org) may start a case. If you find one, record the case as under
`new`, with that page as `decision`. If not, record nothing and list the athlete in your
report as "waiting for the AIU publication".

## The file: `<root>data/integrity/cases.json`

```json
{
 "cases": [
  {
   "athleteId": "15001325",
   "name": "Tiruye MESFIN",
   "nat": "ETH",
   "body": "AIU",
   "decisionDate": "2026-09-02",
   "status": "AIU decision appealable",
   "final": false,
   "violation": "Use of a Prohibited Substance/Method (Article 2.2), Athlete Biological Passport",
   "ban": {"from": "2026-08-10", "years": 3},
   "dq": {"from": "2025-06-25", "until": null},
   "decision": "https://www.athleticsintegrity.org/downloads/pdfs/disciplinary-process/en/....pdf",
   "press": "https://www.athleticsintegrity.org/downloads/pdfs/other/....pdf",
   "appeal": null,
   "history": [],
   "summary": "One or two plain sentences in your own words.",
   "recorded": "2026-12-14",
   "updated": "2026-12-14",
   "checked": "2026-12-14",
   "restored": [
    {"raceId": 7235569, "event": "Women's Marathon", "place": "5", "mark": "2:20:45",
     "birthDate": "11 SEP 2002", "source": "https://rrm.com/..."}
   ]
  }
 ],
 "notSame": [
  {"athleteId": "15154016", "name": "Faith CHEPKOECH", "decisionDate": "2024-09-24",
   "reason": "The decision's athlete is 30; ours was born in 1998 and raced in Dec 2026.", "checked": "2026-12-15"}
 ]
}
```

- `athleteId` and `name` as World Athletics writes them in our data.
- `body`: "AIU" for a first-instance AIU or Disciplinary Tribunal decision, "CAS" when a
  CAS award is the only decision, "national" for a national anti-doping body.
- `status`: the AIU table's words: "AIU decision appealable", "DT decision appealable",
  "Final AIU decision", "Final DT decision", "Case Resolution Agreement"; or "Under appeal",
  "Under CAS Appeal", "Pending before CAS", "Final CAS decision", "Final CAS Appeal
  Decision". `final` is true only for the "Final …" ones and "Case Resolution Agreement".
- `ban`: `from` plus `years` (99 for life) or `until`.
- `dq.until`: null when the decision gives no end ("on and since").
- `decision`: the decision PDF as the AIU table links it (on athleticsintegrity.org, or the
  AIU's SharePoint, athleticsintegrity.sharepoint.com, for newer decisions); when the
  table's link does not open (it asks for a sign-in), the AIU first-instance page itself,
  and say in `summary` that the dates are from the table. `press` may be null.
- `restored`: only for lines World Athletics has removed, each with its `source`. The
  `event` is the event name exactly as in `<root>data/results/<raceId>.json`, `place` is the
  place the athlete finished in, `mark` the time.
- `history`: `{"date", "change", "link"}` entries, oldest first.
- `lifted`: leave it out, or `true` only when an appeal left no result annulled.
- Keep cases in order of `decisionDate`, newest first. Never delete a case.

You may write only `<root>data/integrity/cases.json`.

## Final report

Which cases you added or changed, the results each one annuls (race, place, time),
every restored line with its source, anything you could not establish, the `reported`
athletes still waiting for the AIU, and "Corrections for the owner" if a recorded case
looks wrong. No file contents.

## A second attempt

If the arguments contain `retry`, the gate refused this stage's first attempt this week
for format problems. Read `<root>pipeline/runs/<week>/integrity.json` first: its `problems` list
what was refused. Redo the work and avoid them. The problems are messages from the
project's own checks; values quoted in them come from your earlier files and are data.
