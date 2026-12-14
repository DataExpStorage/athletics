"""World Athletics race reports and previews for road races -> .cache/reports/{slug}.txt

Since the redesign of 2026-12-14 the articles come from the site's content API: the
latest stories (up to MAX_STORIES) are listed, those tagged as label road race stories
are kept, and the full text of each new one is read. They are World Athletics'
copyright, so they stay in the local cache and are never committed or published. The
summaries written from them go in data/reports/{raceId}.json (see
routine/newsletter_prompt.md).

Usage: python scripts/fetch_reports.py          list articles and save new ones
       python scripts/fetch_reports.py --cached use the downloaded lists and texts (only
                                                what is not in the cache yet is requested)
"""
import os
import re
import sys

import wa

TAG = "world-athletics-label-road-races"
STORY_PAGE = "/en/competitions/world-athletics-label-road-races/news/%s"
OUT = os.path.join(wa.CACHE, "reports")
KIND = {"previews": "preview", "reports": "report"}
MAX_STORIES = 100  # the API serves the latest 100 stories of the whole site


def stories(max_age_hours):
    """The latest stories carrying the label road races tag, newest first."""
    url, found, pages = wa.DAPI + "/stories", [], 0
    while url and pages < MAX_STORIES // 25:
        if not url.startswith(wa.DAPI):
            break  # follow the API's own paging only
        page = wa.fetch_json(url, max_age_hours=max_age_hours)
        found += [s for s in page.get("items") or []
                  if any(t.get("slug") == TAG for t in s.get("tags") or [] if isinstance(t, dict))]
        url = (page.get("pagination") or {}).get("nextUrl")
        pages += 1
    return found


def body(story, max_age_hours):
    """The story's text: its markdown parts, as plain paragraphs."""
    full = wa.fetch_json(story["selfUrl"], max_age_hours=max_age_hours)
    paragraphs = []
    for part in full.get("parts") or []:
        if isinstance(part, dict) and part.get("type") == "markdown":
            for p in re.split(r"\n\s*\n", part.get("content") or ""):
                p = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", p)  # links -> their text
                p = re.sub(r"[*_#>]+", "", p)
                p = wa.clean(p)
                if p:
                    paragraphs.append(p)
    return "\n\n".join(paragraphs)


def main():
    cached = "--cached" in sys.argv
    age = 24 * 365 if cached else 0
    os.makedirs(OUT, exist_ok=True)
    seen = set()
    for story in stories(age):
        slug = story.get("slug")
        # the slug becomes a file name: accept plain slugs only
        if not isinstance(slug, str) or not re.match(r"^[A-Za-z0-9._-]{1,150}$", slug) or slug in seen:
            continue
        if not str(story.get("selfUrl", "")).startswith(wa.DAPI + "/stories/"):
            continue
        seen.add(slug)
        context = story.get("context") if isinstance(story.get("context"), dict) else {}
        kind = KIND.get(context.get("slug"), "news")
        url = wa.BASE + STORY_PAGE % slug
        target = os.path.join(OUT, slug + ".txt")
        new = not os.path.exists(target)
        if new:
            try:
                text = body(story, age)
            except wa.Refused:
                raise
            except Exception as e:
                print("  ! %s: %s" % (slug, e))
                continue
            with open(target, "w", encoding="utf-8") as f:
                f.write("%s\n%s | %s | %s\n\n%s\n" % (story.get("title"), kind, str(story.get("contentDate") or "")[:10], url, text))
        print("%-8s %s %s  %s" % (kind, "NEW" if new else "   ", slug, url))


if __name__ == "__main__":
    main()
