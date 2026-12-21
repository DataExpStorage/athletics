"""Fetch the exchange rate of every non-USD prize currency on its race's date.

Prize money is converted to US dollars at the rate of the race date (startDate), all
from one source: the daily rates of the free currency-api
(https://github.com/fawazahmed0/exchange-api), served by jsDelivr, with its Cloudflare
mirror as a fallback. Rates of past dates do not change, so a stored rate is never
fetched again.

Output: data/exchange_rates.json
  "rates":      {race date: {currency: US dollars per unit}}
  "currencies": every currency code the source lists (the prize file may use only these)

Usage: python scripts/fetch_rates.py
"""
import json
import os
import sys
import urllib.request

import wa

PATH = os.path.join(wa.DATA, "exchange_rates.json")
SOURCE = "currency-api by fawazahmed0 (daily rates), https://github.com/fawazahmed0/exchange-api"
URLS = ("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{date}/v1/currencies/usd.json",
        "https://{date}.currency-api.pages.dev/v1/currencies/usd.json")


def download(date):
    """Units of every currency per US dollar on `date`, or None if no copy answers."""
    for url in URLS:
        url = url.format(date=date)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": wa.USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as resp:
                doc = json.loads(resp.read().decode("utf-8"))
            if doc.get("date") == date and isinstance(doc.get("usd"), dict):
                return doc["usd"]
            print("  %s: answered for %s instead of %s" % (url, doc.get("date"), date))
        except Exception as e:  # noqa: BLE001 - try the mirror, then report
            print("  %s: %s" % (url, e))
    return None


def needed(prize, races, today):
    """(race date, currency) pairs the prize file needs, for races that have taken place."""
    dates = dict((str(r["id"]), r["startDate"]) for r in races)
    pairs = set()
    for rid, entry in (prize.get("races") or {}).items():
        cur, date = entry.get("currency"), dates.get(rid)
        if cur and cur != "USD" and date and date <= today:
            pairs.add((date, cur))
    return pairs


def main():
    if not wa.prize_on():
        print("Exchange rates: not used for %s (no prize money in its settings)." % wa.DISCIPLINE)
        return
    store = wa.load_json(PATH, {})
    rates = store.get("rates") or {}
    currencies = set(store.get("currencies") or [])
    prize = wa.load_json(os.path.join(wa.DCONFIG, "prize_money.json"), {"races": {}})
    missing = sorted(p for p in needed(prize, wa.all_races(), wa.today()) if p[1] not in rates.get(p[0], {}))
    failed = stored = 0
    unlisted = []
    for date in sorted(set(d for d, _ in missing)):
        table = download(date)
        if table is None:
            failed += 1
            continue
        currencies |= set(k.upper() for k in table)
        for d, cur in missing:
            if d != date:
                continue
            per_usd = table.get(cur.lower())
            if not per_usd:
                print("  %s: the source has no rate for %s" % (date, cur))
                unlisted.append("%s %s" % (date, cur))
                continue
            rates.setdefault(date, {})[cur] = round(1.0 / per_usd, 8)
            stored += 1
            print("  %s %s = %.6f USD" % (date, cur, rates[date][cur]))
    if not currencies:  # first run with nothing to convert: still learn the currency list
        table = download(wa.today())
        currencies = set(k.upper() for k in table or {})
    wa.save_json(PATH, {"source": SOURCE, "rates": dict(sorted(rates.items())),
                        "currencies": sorted(currencies)})
    print("Exchange rates: %d needed, %d stored now, %d dates could not be fetched, %d rates not listed by the source."
          % (len(missing), stored, failed, len(unlisted)))
    if failed and failed == len(set(d for d, _ in missing)):
        sys.exit(1)  # the source is unreachable: nothing new, stored rates stay


if __name__ == "__main__":
    main()
