---
name: athletics-team-verify
description: Pipeline stage helper (part of the team stage). Opens the recorded source of each unverified coach or shoe-sponsor entry and records whether the page states it - no searching, no new facts. Run by the athletics-weekly skill before the team gate.
argument-hint: "[week such as 2026-W47, or athlete ids]"
context: fork
agent: athletics-verifier
---

# Team: re-check unverified entries against their own sources

Arguments: `$ARGUMENTS`

1. Your work list: the athlete ids in the arguments, or `team.to_verify` in
   `pipeline/runs/<week>/worklist.json`. If it is empty, write nothing and report
   "nothing to do".
2. For each athlete, open `data/team/<athleteId>.json`. For every entry (`coach`, `shoe`,
   `agency`, `manager`) with `"verified": false`:
   - open its `source` page with WebFetch (only that address);
   - if the page states the same fact (the same coach, the same brand as the athlete's
     sponsor), set `"verified": true`;
   - if it does not, or the page does not open, leave `verified` as `false`, add
     `"needsResearch": true`, and add to the entry's `note` one short sentence: what the
     page showed (for example "source page no longer mentions the coach");
   - change nothing else: not `value`, not `reliability`, not `source`.
3. Set the file's `checked` to today. Edit only the files of your work list.

You may change only files matching `data/team/<number>.json`.

Report: per athlete, which entries you verified and which you marked for research.
