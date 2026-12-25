---
name: athletics-check-strict
description: The stricter reviewer for the two stages whose output is legal or public - integrity decisions (data/integrity/cases.json) and the weekly newsletter. Reads what the stage changed and returns a verdict. Read-only. Run by the athletics-weekly skill after the integrity and newsletter stages.
argument-hint: "<integrity|newsletter> <week such as 2026-W47> [discipline, default road-running]"
context: fork
agent: athletics-checker-strict
---

# Strict review of one stage's output

Arguments: `$ARGUMENTS` (the stage name, then the ISO week)

**Discipline.** After the week, the arguments may name the discipline (`road-running`
when none is named; `race-walking`). Each discipline keeps its files in its own folder,
written `<root>` below: the repository root (nothing) for road running, `RaceWalking/`
for race walking (`root` in `config/disciplines/<discipline>.json` and in the work list).
Write only inside `<root>`; never change another discipline's files. Reading the
discipline's settings (`config/disciplines/<discipline>.json`) and the model files named
below, wherever they are, is fine.

1. Read `<root>pipeline/runs/<week>/<stage>.json`. If its `status` is not `awaiting-review`,
   answer `VERDICT: failed` with the problem "stage is not awaiting review". Read the
   diff its `diff` field names; open the listed files where you need more context.
   Scripts have already checked the format, links, word count and sections, and that no
   committed case or history entry was removed or rewritten.
2. `integrity`, for every new or changed case:
   - `decision` is an athleticsintegrity.org (or its SharePoint) or tas-cas.org address;
   - where a decision text exists in `<root>data/integrity/decisions/` (named after the
     decision PDF), the ban start and length and the disqualification dates agree with
     its operative part; a date that disagrees is a failure;
   - `status` matches the AIU row in `<root>data/integrity/aiu.json` for that athlete, or a
     later appeal row;
   - the athlete is the same person as in our data (name, nationality, birth year or
     races where the text gives them); a doubtful match is a failure;
   - every `restored` line names a source that is not World Athletics, its race starts
     inside the disqualification period, the athlete is not already in that event in
     `<root>data/results/`, and its place fits the athletes behind (they sit one place higher);
   - a `summary` that calls a not-final decision final, or blames anyone beyond what the
     decision says, is a failure.
3. `newsletter`:
   - every result in "Top results" agrees with `<root>data/results/` (a report's different
     figure in brackets is allowed; an unmarked difference in a time or place is a note,
     a wrong winner is a failure);
   - no result annulled by a case in `<root>data/integrity/cases.json` (its athlete, a race
     inside the disqualification period) is presented as standing;
   - nothing rests on a race report graded `unconfirmed` in `<root>data/reports/`: that is
     a failure;
   - every statement is supported by the data file its link or section draws on; nothing
     is added from outside the project's data.
4. Answer in the exact verdict form from your instructions.
