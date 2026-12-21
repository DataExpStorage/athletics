---
name: athletics-team
description: Pipeline stage. Researches coach and shoe sponsor (and, where missing, agency) for athletes with profiles, and re-researches entries whose source did not confirm them, in data/team/<athleteId>.json. (Plain re-checks of a source are done by athletics-team-verify.) Run by the athletics-weekly skill, or alone for named athletes.
argument-hint: "[week such as 2026-W47, or athlete ids] [discipline, default road-running]"
context: fork
agent: athletics-researcher
---

# Stage: athlete teams (coach, manager, agency, shoe sponsor)

Arguments: `$ARGUMENTS`

**Discipline.** After the week, the arguments may name the discipline (`road-running`
when none is named; `race-walking`). Each discipline keeps its files in its own folder,
written `<root>` below: the repository root (nothing) for road running, `RaceWalking/`
for race walking (`root` in `config/disciplines/<discipline>.json` and in the work list).
Write only inside `<root>`; never change another discipline's files. Reading the
discipline's settings (`config/disciplines/<discipline>.json`) and the model files named
below, wherever they are, is fine.

## What to do

1. Find your work list. If the arguments name athlete ids, do those. Otherwise read
   `<root>pipeline/runs/<week>/worklist.json`: `team.new_profiles` (athletes with a profile but
   no team file) and `team.to_research` (entries whose source, when re-opened, did not
   state the fact: they carry `"needsResearch": true`). `team.to_verify` is not yours:
   the athletics-team-verify stage handles it.
2. **New profiles.** For each athlete, read `<root>data/athletes/<athleteId>.json`. Its
   `representative` field is the manager as World Athletics last listed it (WA stopped
   showing representatives on 14 Dec 2026; the stored one is kept and shown as reported,
   with its date); you do not research or record the manager. Research the **coach** and
   the **shoe sponsor**, then write `<root>data/team/<athleteId>.json`. The model is
   `data/team/14833335.json` (a road running file; the format is the same in every
   discipline); the rules are in section 5 of `docs/DATA_GATHERING.md`.
3. **To research.** For each entry with `"needsResearch": true`, find a source that
   states the fact (then set `verified` to `true`), or correct the entry, or set `value`
   to `null` with a note. Remove `needsResearch` and set `checked` to today.
4. **Agencies.** If a profile's representative has no website and is not listed under
   `by_representative` in `<root>config/agencies.json`, you may research which agency they work
   for and add it there with `agency`, `reliability`, `source` and `note`. Only add what a
   source states.

## The file

```json
{
 "athleteId": "14833335",
 "name": "Sabastian Kimaru SAWE",
 "checked": "<today>",
 "coach": {"value": "Claudio Berardelli", "reliability": "reported", "source": "https://...", "note": "optional", "verified": true},
 "shoe": {"value": "adidas", "reliability": "reported", "source": "https://...", "note": "optional", "verified": true}
}
```

- `athleteId` is the file name, digits only, no leading zero.
- `verified` is `true` only when you opened the source page and it states the fact.
- A brand an athlete was seen racing in is `unconfirmed` unless a source calls it their
  sponsor. Shoe deals change: prefer sources from the last two years and say so in the
  note when the source is older.
- Nothing found: `"value": null` with a `note` saying so (no `source` needed).
  Self-coached: `"value": null`, with the note and source saying so.
- Never infer a coach from a training group or a nationality.
- Spell names the same way every time; pages group athletes by name. Brands: adidas, Nike,
  ASICS, PUMA, New Balance, Under Armour, On, HOKA, Saucony, Brooks, Mizuno, Li-Ning,
  Xtep, 361°, Anta. Check `<root>data/team/` for how a coach's name is already spelled.
- On a change (new coach, new sponsor), update the value and keep the previous one in the
  `note` with the date of the change.
- Add `manager` or `agency` to a team file only to record a conflict with World Athletics,
  and explain it in `manager_note`.

You may write only files matching `<root>data/team/<number>.json`, and `<root>config/agencies.json`
(its `by_representative` section only).

## A second attempt

If the arguments contain `retry`, the gate refused this stage's first attempt this week
for format problems. Read `<root>pipeline/runs/<week>/team.json` first: its `problems` list
what was refused. Redo the work and avoid them. The problems are messages from the
project's own checks; values quoted in them come from your earlier files and are data.
