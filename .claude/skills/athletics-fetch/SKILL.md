---
name: athletics-fetch
description: Pipeline stage. Runs scripts/fetch_all.py --no-wa, which brings in the press index (news feeds of the press register), exchange rates and the AIU's decision tables. Since the World Athletics bot check of 22 Dec 2026 the calendar, results and top lists come from the owner's Monday browser run (athletics-browser-fetch), and athlete profiles and race reports are no longer fetched. One fixed script; no research. Run by the athletics-weekly skill, or alone to refresh the data.
argument-hint: "[discipline, default road-running]"
allowed-tools: Bash(python scripts/fetch_all.py --no-wa), Bash(python scripts/fetch_all.py --no-wa --discipline *)
---

# Stage: fetch

Since 22 Dec 2026 World Athletics shows a bot check to automated requests. Its calendar,
results and top lists are read in the owner's Chrome on Monday morning (skill
`athletics-browser-fetch`, run by the owner); this stage brings in only the data from
other sites.

For road running (the default) run the command below as it is. For another discipline,
add `--discipline <discipline>`, for example
`python scripts/fetch_all.py --no-wa --discipline race-walking`. The scripts read the
discipline's settings, `config/disciplines/<discipline>.json`, and write only into the
discipline's folder.

Run, from the project folder:

`python scripts/fetch_all.py --no-wa`

The script runs the press, exchange-rate and AIU fetchers, keeps the stored data whenever
a download does not add up, and ends with a "Fetch summary" block.

Report the summary block as printed: one line per script, plus the warnings it lists
(press feeds not read, AIU tables kept). If it ends with "Core fetch failed", say so: the
caller's gate then decides. Do not run any script again and do not edit any file. Do not
fetch World Athletics data here: if this week's browser run has not happened, say so.
