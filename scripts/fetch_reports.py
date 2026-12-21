"""World Athletics race reports and previews -> .cache[/<discipline>]/reports/{slug}.txt

Since the redesign of 2026-12-14 the articles come from the site's content API: the
latest stories (up to MAX_STORIES) carrying the discipline's series tag ('reports_tag'
in the settings: the label road races for road running, the Race Walking Tour for race
walking) are listed, and the full text of each new one is read. They are World Athletics'
copyright, so they stay in the local cache and are never committed or published. The
summaries written from them go in data/reports/{raceId}.json (see
routine/newsletter_prompt.md).

The list itself (title, kind, date and address of each article, no text) is kept in
data/reports_index.json, which is committed: the weekly cloud run, which has no cache,
uses it to find the report of each race without searching the web.

Usage: python scripts/fetch_reports.py              list articles and save new ones
       python scripts/fetch_reports.py --cached     use the downloaded lists and texts (only
                                                    what is not in the cache yet is requested)
       python scripts/fetch_reports.py --index-only update data/reports_index.json only
"""
import os
import re
import sys

import wa

# road running's tag is its default; any other discipline must name its own
TAG = wa.require("reports_tag") or "world-athletics-label-road-races"
if not re.match(r"^[a-z0-9-]{1,80}$", TAG):
    raise RuntimeError("Bad reports_tag in the settings: %r" % TAG)
STORY_PAGE = "/en/competitions/%s/news/%%s" % TAG
OUT = os.path.join(wa.CACHE, "reports")
INDEX = os.path.join(wa.DATA, "reports_index.json")
INDEX_KEEP_DAYS = 120  # articles older than this are dropped from the index
KIND = {"previews": "preview", "reports": "report"}
MAX_STORIES = 100  # the API serves the latest 100 stories of the whole site


def stories(max_age_hours):
    """The latest stories carrying the series tag, newest first. The API filters by tag
    (tags.slug); the tag is still checked on every story in case it stops doing so."""
    url, found, pages = wa.DAPI + "/stories?tags.slug=" + TAG, [], 0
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


def save_index(found):
    """Merge the listed articles into data/reports_index.json (metadata only)."""
    import datetime
    old = (wa.load_json(INDEX) or {}).get("articles") or []
    by_slug = dict((a["slug"], a) for a in old if isinstance(a, dict) and a.get("slug"))
    for a in found:
        by_slug[a["slug"]] = a
    keep_from = (wa.today_date() - datetime.timedelta(days=INDEX_KEEP_DAYS)).isoformat()
    articles = sorted((a for a in by_slug.values() if (a.get("date") or "") >= keep_from),
                      key=lambda a: (a.get("date") or "", a["slug"]), reverse=True)
    wa.save_json(INDEX, {"source": wa.DAPI + "/stories?tags.slug=" + TAG, "updated": wa.today(), "articles": articles})
    print("Report index: %d articles listed now, %d kept (last %d days)." % (len(found), len(articles), INDEX_KEEP_DAYS))
    if not found:
        print("WARNING: no story is listed for the tag %r: the tag may have changed (reports_tag in the settings)." % TAG)


def main():
    cached = "--cached" in sys.argv
    index_only = "--index-only" in sys.argv
    age = 24 * 365 if cached else 0
    os.makedirs(OUT, exist_ok=True)
    seen = set()
    listed = []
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
        title = wa.clean(str(story.get("title") or ""))[:200]
        listed.append({"slug": slug, "title": title, "kind": kind,
                       "date": str(story.get("contentDate") or "")[:10], "url": url})
        if index_only:
            continue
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
    save_index(listed)


if __name__ == "__main__":
    main()
