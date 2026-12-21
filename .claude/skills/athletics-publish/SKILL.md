---
name: athletics-publish
description: Pipeline stage. Final step of the weekly run - runs scripts/publish.py, which re-validates everything that was accepted, rebuilds the dashboard data, commits the accepted files and pushes. Never reads web content and never edits data. Run by the athletics-weekly skill.
argument-hint: "<week such as 2026-W47> [discipline, default road-running] [previews]"
allowed-tools: Bash(python scripts/publish.py *)
---

# Stage: publish

Arguments: `$ARGUMENTS` (the ISO week; optionally the discipline, default road running;
`previews` for the midweek preview run)

Run `python scripts/publish.py <week>` with the week from the arguments. For a
discipline other than road running add `--discipline <discipline>`, and for the preview
run add `previews`, for example `python scripts/publish.py 2027-W08 --discipline race-walking previews`.

It runs the publish gate, rebuilds the dashboard data, commits what the checkers
accepted ("Weekly update <week>", "Weekly update (<discipline>) <week>" for another
discipline, "Previews update ..." for the preview run, with "- no newsletter" when the newsletter did not
pass), puts the commit on top of origin/main and pushes. It never forces anything: on a
conflict or a refused push the commit stays local and the script says so.

Report its output: the run summary, the number of files committed, and whether it was
pushed (the last line says which).
