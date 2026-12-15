---
name: athletics-fetch
description: Pipeline stage. Runs scripts/fetch_all.py, which brings in the latest calendar, race results, focus lists, the index of World Athletics race reports, exchange rates and the AIU's decision tables (top lists are frozen since the site's December 2026 redesign; athlete profiles come from the twice-daily batches). One fixed script; no research. Run by the athletics-weekly skill, or alone to refresh the data.
argument-hint: "[discipline, default road-running]"
allowed-tools: Bash(python scripts/fetch_all.py), Bash(python scripts/fetch_all.py --build)
---

# Stage: fetch

Run, from the project folder:

`python scripts/fetch_all.py`

The script runs every fetcher in order, stops by itself where it must (a calendar refused
as a bad download, results that could not be read), keeps the stored data whenever a
download does not add up, and ends with a "Fetch summary" block.

Report the summary block as printed: one line per script, plus the warnings it lists
(multi-day races not saved, single profiles kept, calendar changes, AIU tables kept,
refusals by World Athletics). If it ends with "Core fetch failed", say so: the caller's
gate then decides. Do not run any script again and do not edit any file.

Run by hand to refresh the dashboard: `python scripts/fetch_all.py --build`.
