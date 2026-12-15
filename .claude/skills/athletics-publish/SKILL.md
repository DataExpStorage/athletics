---
name: athletics-publish
description: Pipeline stage. Final step of the weekly run - runs scripts/publish.py, which re-validates everything that was accepted, rebuilds the dashboard data, commits the accepted files and pushes. Never reads web content and never edits data. Run by the athletics-weekly skill.
argument-hint: "<week such as 2026-W47>"
allowed-tools: Bash(python scripts/publish.py *)
---

# Stage: publish

Run `python scripts/publish.py <week>` with the week from the arguments.

It runs the publish gate, rebuilds the dashboard data, commits what the checkers
accepted ("Weekly update <week>", with "- no newsletter" when the newsletter did not
pass), puts the commit on top of origin/main and pushes. It never forces anything: on a
conflict or a refused push the commit stays local and the script says so.

Report its output: the run summary, the number of files committed, and whether it was
pushed (the last line says which).
