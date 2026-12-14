---
name: athletics-fetch
description: Pipeline stage. Runs the project's fetch scripts to bring in the latest calendar, race results, athlete profiles and report texts from World Athletics and the AIU's decision tables (season top lists are frozen since the site's December 2026 redesign). Runs fixed scripts only; no research. Run by the athletics-weekly skill, or alone to refresh the data.
argument-hint: "[discipline, default road-running]"
allowed-tools: Bash(python scripts/fetch_calendar.py), Bash(python scripts/fetch_results.py), Bash(python scripts/fetch_toplists.py), Bash(python scripts/update_focus.py), Bash(python scripts/fetch_athletes.py), Bash(python scripts/fetch_reports.py), Bash(python scripts/fetch_integrity.py), Read
---

# Stage: fetch

This stage only runs fixed scripts. It never opens web pages itself and never edits a
file by hand. The discipline is road running (the scripts read
`config/disciplines/road-running.json`); other disciplines are not built yet.

Run these, one at a time, from the project folder, in this order:

1. `python scripts/fetch_calendar.py`
2. `python scripts/fetch_results.py`
3. `python scripts/fetch_toplists.py`
4. `python scripts/update_focus.py` (updates the yearly lists of athletes in focus; no
   web requests)
5. `python scripts/fetch_athletes.py`
6. `python scripts/fetch_reports.py`
7. `python scripts/fetch_integrity.py` (the Athletics Integrity Unit's decision tables,
   pending appeals, appeal decisions and news archive; decision PDFs of athletes in our
   data are stored as text)

Rules:

- If a script prints that World Athletics **declined** or **refused** a request, the site
  is asking automated requests to stop. Do not run that script again in this run and do
  not try another way to get the same data. Carry on with the next script; what was
  already fetched is kept. `fetch_athletes.py` stops by itself after 8 profiles
  (`athlete_max_per_run`) or at the first refusal; that is normal.
- If a script fails for another reason (an error mentioning the page layout, a refused
  calendar such as "the calendar says N races but lists M" or "label races now, N stored
  - refused", "No results page could be read", or a Python traceback), stop the stage and
  report the last lines it printed. Do not edit the script. These stops are deliberate:
  the stored data is kept rather than replaced by a bad download.
- Normal, report but carry on:
  - "no label races in the World Athletics calendar yet" for a future season;
  - "Top lists: not fetched" (frozen since the site's redesign of 14 Dec 2026);
  - "N days, only the first day's results are read" and "... is not on the first day's
    page - not saved, read by hand" (multi-day races: name them in the report so the owner
    can check them);
  - "! athlete <id>: ... stored profile kept" or "layout changed?" for single profiles
    (the stored profile stays; name them in the report);
  - calendar changes printed by `fetch_calendar.py` ("* added", "* removed", "* kept",
    "* changed"): races appear, move and change label during a season; list them;
  - "new label level ... not followed" and "distance not recognised from the name" (name
    them in the report: the owner decides);
  - `fetch_integrity.py`: its summary and the rows it lists as naming athletes in our
    data; "Could not read …" or "pdftotext is not installed" (the stored AIU data is kept).

Report in a few lines: what each script printed as its summary line, and any refusal or
failure. The caller then runs the checker (`python scripts/check_stage.py gate fetch`).
