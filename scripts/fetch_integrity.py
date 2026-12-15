"""Fetch the Athletics Integrity Unit's decision tables and match them to our athletes.

The AIU publishes its doping and integrity decisions on plain HTML pages, newest first and
not paginated:
  first-instance decisions  https://www.athleticsintegrity.org/disciplinary-process/first-instance-decisions/
  pending appeals           https://www.athleticsintegrity.org/disciplinary-process/pending-appeals/
  appeal decisions          https://www.athleticsintegrity.org/disciplinary-process/appeal-decisions/
  news archive              https://www.athleticsintegrity.org/knowledge-centre/news-archive/

The HTML of these pages is an archived shell (frozen at 22 October 2026); the site's own
script loads the current content from https://www.athleticsintegrity.org/api/pages?path=<page>,
so that is read first, and the HTML only if the content service fails. Newer decision
PDFs are on the AIU's SharePoint (athleticsintegrity.sharepoint.com, public sharing links
that need a cookie set on the first visit).

This script only reads and matches; deciding which of our results a decision annuls is the
integrity stage's work (skill athletics-integrity, file data/integrity/cases.json).

Output: data/integrity/aiu.json
  "firstInstance":   [{date, respondent, nat, violation, outcome, links, status}], all years
  "pendingAppeals":  [{date, appellant, respondent, nat, summary, status}]
  "appealDecisions": [{date, appellant, respondent, nat, adrv, outcome, links}]
  "news":            [{date, title, link}], since 2025
  "matches":         [{table, index, athleteId, name, nat}]: rows naming an athlete who is
                     in our results or top lists (same name words and nationality)
For a matched row, each linked decision PDF is read as text (pdftotext), and the parts the
integrity stage needs are kept in data/integrity/decisions/<pdf name>.txt: the heading,
who the athlete is, and the operative part (the Consequences: ban, disqualification
period, rights of appeal). Decisions do not change, so a stored excerpt is kept.

Usage: python scripts/fetch_integrity.py
"""
import glob
import html
import http.cookiejar
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.parse
import urllib.request
from html.parser import HTMLParser

import wa

SITE = "https://www.athleticsintegrity.org"
PAGES = {
    "firstInstance": "/disciplinary-process/first-instance-decisions/",
    "pendingAppeals": "/disciplinary-process/pending-appeals/",
    "appealDecisions": "/disciplinary-process/appeal-decisions/",
    "news": "/knowledge-centre/news-archive/",
}
SINCE = "2025-01-01"  # news items and decisions kept from this date; older decisions only when they
                      # name an athlete with a result inside the disqualification period
OUT = os.path.join(wa.DATA, "integrity", "aiu.json")
DECISIONS = os.path.join(wa.DATA, "integrity", "decisions")
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                       "september", "october", "november", "december"], 1)}


SHAREPOINT = "https://athleticsintegrity.sharepoint.com/"
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def download(path, final_url=False):
    url = path if path.startswith("http") else SITE + path
    req = urllib.request.Request(url, headers={"User-Agent": wa.USER_AGENT})
    for attempt in range(3):
        try:
            with _opener.open(req, timeout=60) as resp:
                body = resp.read()
                return (body, resp.geturl()) if final_url else body
        except Exception as e:  # noqa: BLE001 - retried, then reported by the caller
            last = e
            time.sleep(2 + attempt * 3)
    raise last


def page_html(path):
    """The current content of an AIU page: from the content service, else the archived HTML."""
    try:
        doc = json.loads(download("/api/pages?path=" + urllib.parse.quote(path.rstrip("/"), safe="")).decode("utf-8"))
        if isinstance(doc.get("contentHtml"), str) and doc["contentHtml"].strip():
            return doc["contentHtml"]
    except Exception as e:  # noqa: BLE001 - fall back to the archived page
        print("  content service failed for %s (%s); reading the archived page" % (path, e))
    return decode(download(path))


def decode(raw):
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def text_of(fragment):
    return re.sub(r"\s+", " ", html.unescape(fragment)).replace(" ", " ").strip()


class Tables(HTMLParser):
    """Every <table> as a list of rows; a row is a list of cells {text, links}."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.row, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = {"text": "", "links": []}
        elif tag == "a" and self.cell is not None:
            href = dict(attrs).get("href")
            if href:
                self.cell["links"].append(urllib.parse.urljoin(SITE + "/", href.strip()))
        elif tag == "br" and self.cell is not None:
            self.cell["text"] += " "

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.cell["text"] = text_of(self.cell["text"])
            self.row.append(self.cell)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.row:
                self.tables[-1].append(self.row)
            self.row = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell["text"] += data


def iso(day_month_year):
    m = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})", day_month_year or "")
    return "%s-%02d-%02d" % (m.group(3), int(m.group(2)), int(m.group(1))) if m else None


def rows(page_html, width):
    """Data rows of the page's first table; a row of fewer cells continues the one above
    (the appeal table spreads one decision's outcome over several rows)."""
    p = Tables()
    p.feed(page_html)
    out = []
    for row in (p.tables[0] if p.tables else []):
        if len(row) >= width:
            if iso(row[0]["text"]):
                out.append([dict(c) for c in row])
        elif out:
            last = out[-1][-1]
            for c in row:
                if c["text"]:
                    last["text"] = (last["text"] + " " + c["text"]).strip()
                last["links"] = last["links"] + c["links"]
    return out


def first_instance(page):
    out = []
    for r in rows(page, 6):
        d = iso(r[0]["text"])
        if d:
            out.append({"date": d, "respondent": r[1]["text"], "nat": r[2]["text"], "violation": r[3]["text"],
                        "outcome": r[4]["text"], "links": r[4]["links"] + r[3]["links"], "status": r[5]["text"]})
    return out


def pending_appeals(page):
    return [{"date": iso(r[0]["text"]), "appellant": r[1]["text"], "respondent": r[2]["text"], "nat": r[3]["text"],
             "summary": r[4]["text"], "status": r[5]["text"]} for r in rows(page, 6)]


def appeal_decisions(page):
    return [{"date": iso(r[0]["text"]), "appellant": r[1]["text"], "respondent": r[2]["text"], "nat": r[3]["text"],
             "adrv": r[4]["text"], "outcome": r[5]["text"], "links": r[5]["links"] + r[4]["links"]} for r in rows(page, 6)]


def news(page):
    out = []
    for m in re.finditer(r"<h4>\s*(\d{1,2}) ([A-Za-z]+) (\d{4})[^<]*</h4>\s*<p>(.*?)</p>(.*?)</li>", page, re.S):
        month = MONTHS.get(m.group(2).lower())
        link = re.search(r'href="([^"]+)"', m.group(5))
        if not month:
            continue
        d = "%s-%02d-%02d" % (m.group(3), month, int(m.group(1)))
        if d >= SINCE:
            out.append({"date": d, "title": text_of(re.sub(r"<[^>]+>", " ", m.group(4))),
                        "link": urllib.parse.urljoin(SITE + "/", link.group(1)) if link else None})
    return out


def tokens(name):
    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    return frozenset(re.findall(r"[a-z]+", text))


def text_date(s):
    m = re.match(r"(\d{1,2}) ([A-Za-z]+) (\d{4})", s or "")
    month = MONTHS.get(m.group(2).lower()) if m else None
    return "%s-%02d-%02d" % (m.group(3), month, int(m.group(1))) if month else None


def dq_from(outcome):
    """First day of the disqualification period in an AIU outcome text, if it says."""
    tail = outcome.split("DQ", 1)[1] if "DQ" in outcome else outcome
    m = re.search(r"(?:since|from)\s+(\d{1,2} [A-Za-z]+ \d{4})", tail)
    return text_date(m.group(1)) if m else None


def result_dates():
    """athlete id -> dates of their results and top-list marks in our data."""
    races = dict((str(r["id"]), r) for r in wa.all_races())
    out = {}
    for f in glob.glob(os.path.join(wa.DATA, "results", "*.json")):
        res = wa.load_json(f)
        day = (races.get(str(res["id"])) or {}).get("startDate")
        for ev in res["events"]:
            for r in ev["results"]:
                if r.get("athleteId") and day:
                    out.setdefault(r["athleteId"], []).append(day)
    for f in glob.glob(os.path.join(wa.DATA, "toplists", "*", "*.json")):
        for r in wa.load_json(f)["rows"]:
            if r.get("athleteId") and r.get("date"):
                out.setdefault(r["athleteId"], []).append(r["date"])
    return out


def in_focus():
    """Athletes in any season's list of athletes in focus: their past bans are shown too."""
    ids = set()
    for f in glob.glob(os.path.join(wa.DATA, "focus", "*.json")):
        ids |= set((wa.load_json(f) or {}).get("athletes") or {})
    return ids


def our_athletes():
    """(athlete id, name, nat) of everyone in our results and top lists."""
    seen = {}
    for f in glob.glob(os.path.join(wa.DATA, "results", "*.json")):
        for ev in wa.load_json(f)["events"]:
            for r in ev["results"]:
                if r.get("athleteId"):
                    seen[r["athleteId"]] = (r["name"], r.get("nat") or "")
    for f in glob.glob(os.path.join(wa.DATA, "toplists", "*", "*.json")):
        for r in wa.load_json(f)["rows"]:
            if r.get("athleteId"):
                seen.setdefault(r["athleteId"], (r["name"], r.get("nat") or ""))
    return [(aid, name, nat, tokens(name)) for aid, (name, nat) in seen.items()]


def match(name, nat, people):
    """The one athlete with this nationality whose name words equal, or (two words at
    least) contain or are contained in, the given name."""
    t = tokens(name)
    if len(t) < 2:
        return None
    same = [p for p in people if p[2] == nat]
    exact = [p for p in same if p[3] == t]
    if len(exact) == 1:
        return exact[0]
    near = [p for p in same if t <= p[3] or p[3] <= t and len(p[3]) >= 2]
    return near[0] if len(near) == 1 else None


OPERATIVE = re.compile(r"^\s*(Decision|Consequences|Conclusions?|Order|Ruling|Sanctions?|Operative part)\s*$", re.I)


def excerpt(text, url):
    """Heading, the paragraph that introduces the athlete, and the operative part to the end."""
    lines = text.replace("\f", "\n").splitlines()
    out = ["Excerpt of %s (heading, the athlete, operative part)." % url, ""]
    out += [l for l in lines[:8] if l.strip()][:3] + [""]
    for i, l in enumerate(lines[:120]):
        if re.search(r"[\u201c\"]the Athlete[\u201d\"]", l):
            j = i
            while j < len(lines) and lines[j].strip():
                out.append(lines[j])
                j += 1
            out.append("")
            break
    heads = [i for i, l in enumerate(lines) if OPERATIVE.match(l)]
    start = heads[-1] if heads else None
    if start is None:
        hits = [i for i, l in enumerate(lines) if re.search(r"disqualif", l, re.I)]
        start = max(0, hits[-1] - 15) if hits else max(0, len(lines) - 60)
    out += lines[start:]
    return "\n".join(out).strip() + "\n"


def save_decision_text(url):
    """Read a decision PDF on the AIU site as text, once. Returns the stored file name."""
    on_site = url.lower().endswith(".pdf") and url.startswith(SITE + "/downloads/")
    if not on_site and not url.startswith(SHAREPOINT):
        return None
    known = load_link_names()
    if url in known and os.path.exists(os.path.join(DECISIONS, known[url])):
        return known[url]
    if on_site:
        name = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(urllib.parse.urlparse(url).path))[:-4] + ".txt"
        if os.path.exists(os.path.join(DECISIONS, name)):
            return name
    tool = shutil.which("pdftotext")
    if not tool:
        print("  pdftotext is not installed: decision text not read for %s" % url)
        return None
    os.makedirs(DECISIONS, exist_ok=True)
    if on_site:
        fetch_url = url
    else:  # a sharing link: /:b:/s/COMMS/<token>, or a folder view carrying the token as "share"
        parts = urllib.parse.urlparse(url)
        token = urllib.parse.parse_qs(parts.query).get("share")
        fetch_url = (SHAREPOINT + ":b:/s/COMMS/" + token[0] if token else
                     urllib.parse.urlunparse(parts._replace(query="", fragment=""))) + "?download=1"
    body, final = download(fetch_url, final_url=True)
    if not body.startswith(b"%PDF"):
        print("  not a PDF: %s" % url)
        return None
    if not on_site:  # named after the file SharePoint serves, e.g. AIU 26-379_Jepchirchir_Decision.pdf
        base = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(final).path))
        name = re.sub(r"[^A-Za-z0-9._-]", "_", base)
        name = (name[:-4] if name.lower().endswith(".pdf") else name) + ".txt"
    target = os.path.join(DECISIONS, name)
    work = tempfile.mkdtemp()
    try:
        pdf, txt = os.path.join(work, "d.pdf"), os.path.join(work, "d.txt")
        with open(pdf, "wb") as f:
            f.write(body)
        subprocess.run([tool, "-layout", "-enc", "UTF-8", pdf, txt], check=True, timeout=120)
        with open(txt, encoding="utf-8", errors="replace") as f:
            text = f.read()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(excerpt(text, url))
    known[url] = name
    wa.save_json(LINK_NAMES, known)
    return name


LINK_NAMES = os.path.join(wa.DATA, "integrity", "decision_files.json")


def load_link_names():
    """Decision link -> stored text file (SharePoint links do not carry the file name)."""
    return wa.load_json(LINK_NAMES) or {}


def main():
    found = {}
    for key, path in PAGES.items():
        try:
            found[key] = page_html(path)
        except Exception as e:  # noqa: BLE001
            print("Could not read %s%s: %s" % (SITE, path, e))
            return 1
    out = {
        "source": SITE,
        "fetched": wa.today(),
        "firstInstance": first_instance(found["firstInstance"]),
        "pendingAppeals": pending_appeals(found["pendingAppeals"]),
        "appealDecisions": appeal_decisions(found["appealDecisions"]),
        "news": news(found["news"]),
        "matches": [],
    }
    if not out["firstInstance"]:
        print("The first-instance table could not be read; stored data kept.")
        return 1
    # a table that read as empty while the stored copy has rows is a bad read, not news:
    # keep the stored rows (the summary says so)
    stored = wa.load_json(OUT) or {}
    kept = []
    for table in ("pendingAppeals", "appealDecisions", "news"):
        if not out[table] and stored.get(table):
            out[table] = stored[table]
            kept.append(table)
    failed_texts = []

    def text_of(u):
        try:
            return save_decision_text(u)
        except Exception as e:  # noqa: BLE001 - one unreadable decision must not stop the rest
            failed_texts.append(u)
            print("  ! decision text not read for %s: %s" % (u, e))
            return None
    people = our_athletes()
    dates = result_dates()
    focus = in_focus()
    for table, fields in (("firstInstance", ("respondent",)), ("pendingAppeals", ("appellant", "respondent")),
                          ("appealDecisions", ("appellant", "respondent"))):
        for i, row in enumerate(out[table]):
            for field in fields:
                p = match(row[field], row["nat"], people)
                if p and table == "firstInstance" and row["date"] < SINCE and p[0] not in focus:
                    # an older decision matters if it annuls something we hold, or (any
                    # decision) if the athlete is in focus: a served ban is shown on the profile
                    start = dq_from(row["outcome"])
                    if not start or not any(d >= start for d in dates.get(p[0], [])):
                        p = None
                if p:
                    entry = {"table": table, "index": i, "athleteId": p[0], "name": p[1], "nat": p[2]}
                    texts = [t for t in (text_of(u) for u in row.get("links", [])) if t]
                    if texts:
                        entry["decisionText"] = texts
                    out["matches"].append(entry)
                    break
    wa.save_json(OUT, out)
    print("AIU: %d first-instance decisions (all years, newest %s), %d pending appeals, %d appeal decisions, %d news items; "
          "%d rows name athletes in our data." % (len(out["firstInstance"]), out["firstInstance"][0]["date"], len(out["pendingAppeals"]),
                                                  len(out["appealDecisions"]), len(out["news"]), len(out["matches"])))
    for m in out["matches"]:
        row = out[m["table"]][m["index"]]
        print("  %s %s: %s (%s) %s" % (m["table"], row["date"], m["name"], m["athleteId"], row.get("status", "")))
    if kept:
        print("WARNING: read as empty, stored rows kept: %s" % ", ".join(kept))
    if failed_texts:
        print("WARNING: %d decision text(s) could not be read" % len(failed_texts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
