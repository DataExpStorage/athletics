---
name: athletics-press
description: Pipeline stage. Translates into English the titles of press items in the languages the press register names (Japanese, Swahili, Amharic), in data/press_translations.json, for the weekly press review page on the dashboard. No web access. Run by the athletics-weekly skill after the fetch.
argument-hint: "[week such as 2026-W52] [discipline, default road-running]"
context: fork
agent: athletics-translator
---

# Press: English titles for the weekly press review

Arguments: `$ARGUMENTS`

**Discipline.** After the week, the arguments may name the discipline (`road-running`
when none is named; `race-walking`). Each discipline keeps its files in its own folder,
written `<root>` below: the repository root (nothing) for road running, `RaceWalking/`
for race walking (`root` in `config/disciplines/<discipline>.json` and in the work list).
Write only inside `<root>`; never change another discipline's files.

The press reader (`scripts/fetch_press.py`) lists the week's press items in
`<root>data/press_index.json`; the dashboard shows them as the weekly press review. Items
in Japanese, Swahili and Amharic get an English title from this stage, shown under the
original.

1. Your work list: `press.to_translate` in `<root>pipeline/runs/<week>/worklist.json`.
   Each entry has the item's `url`, `language`, `source` and `title`. If it is empty,
   write nothing and report "nothing to do".
2. Open `<root>data/press_translations.json`; if it does not exist, start it as
   ```json
   {
    "_about": "English titles of press items in other languages, keyed by the item's url (data/press_index.json); written by the press stage, shown on the weekly press review page. 'skipped': items not translated, with the reason.",
    "titles": {},
    "skipped": {}
   }
   ```
3. For each entry of the work list, translate the title by the rules of your agent
   definition and add, under `titles`, the item's exact `url` as the key:
   ```json
   "https://www.example.jp/news/12345": {
    "en": "Marathon national record holder withdraws from Osaka with a foot injury",
    "language": "ja",
    "translated": "2027-01-04"
   }
   ```
   (an invented example: never copy it). `translated` is today's date. A title you do not translate goes under `skipped`
   instead: `"<url>": "<short reason>"`.
4. Keep every entry already in the file. Add entries only for the urls of your work list,
   copied exactly.

You may change only `<root>data/press_translations.json`.

Report: how many titles you translated, and which you skipped and why.
