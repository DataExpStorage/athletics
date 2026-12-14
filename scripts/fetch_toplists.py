"""Season top lists (best mark per athlete) -> data/toplists/{season}/{distance}-{gender}.json

FROZEN since the World Athletics redesign of 2026-12-14. The old top list pages
(/records/toplists/road-running/<event>/outdoor/<gender>/senior/<season>) now redirect to
/en/stats/top-lists, which ignores the year, event and gender in the address and always
shows the same default list; the site filters it in the browser through an internal
server action. Until World Athletics serves filtered lists again, this script keeps the
stored lists (the 2026 season ended with them; 2025 gives the 2026 thresholds) and only
says so, so that the weekly update carries on.

Recheck in early January 2027, before the 2027 lists matter.
"""
import glob
import os

import wa

TOPLIST_PAGE = "/en/stats/top-lists"


def main():
    stored = sorted(glob.glob(os.path.join(wa.DATA, "toplists", "*", "*.json")))
    seasons = sorted(set(os.path.basename(os.path.dirname(f)) for f in stored))
    print("Top lists: not fetched - World Athletics no longer serves them by address since its "
          "2026-12-14 redesign. Keeping the %d stored lists (seasons %s)." % (len(stored), ", ".join(seasons) or "none"))


if __name__ == "__main__":
    main()
