"""Authenticity check: are the complaints in this project real Google Play reviews?

It fetches Myntra's newest reviews straight from Google Play, makes the same one-way fingerprint
(date + opening words) used in data_public/events.csv, and counts how many are already on file.
Fake or invented reviews could never match real ones. Anyone can run it:
    pip install google-play-scraper
    python verify_reviews.py
Reviews that were edited or deleted since collection, or posted after the last collection, can't match.
"""
import json, os, sys
from datetime import datetime, timedelta, timezone
from google_play_scraper import reviews, Sort
import public_data as pdata
from store import clean, APP

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data_public", "verify.json")
IST = timezone(timedelta(hours=5, minutes=30))

def main(n=1000):
    events = pdata.load()
    ids = {e["id"] for e in events}
    first, last = min(e["date"] for e in events), max(e["date"] for e in events)
    fetched, token, checkable, matched, examples = 0, None, 0, 0, []
    while fetched < n:
        batch, token = reviews(APP, lang="en", country="in", sort=Sort.NEWEST, count=200, continuation_token=token)
        if not batch:
            break
        fetched += len(batch)
        for r in batch:
            d, text = str(r["at"].date()), clean(r["content"])
            if r["score"] > 3 or len(text) <= 20 or not (first <= d < last):
                continue                      # only complaints from days the project has fully collected
            checkable += 1
            if pdata.rid(d, text) in ids:
                matched += 1
                if len(examples) < 3:
                    examples.append({"date": d, "rating": r["score"], "start": text[:60] + "…"})
        if token.token is None:
            break
    res = {"checked_at": datetime.now(IST).strftime("%d %b %Y, %H:%M IST"), "fetched_from_google_play": fetched,
           "checkable": checkable, "matched": matched, "match_rate": round(100 * matched / checkable, 1) if checkable else None,
           "examples": []}   # no review text in the public file; examples are only printed locally
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"Fetched {fetched} reviews from Google Play just now; {checkable} were complaints from days already on file;"
          f" {matched} of them ({res['match_rate']}%) match this project's data.")
    for e in examples:
        print(f"  e.g. {e['date']} {e['rating']}* {e['start']}")
    return res

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1000)
