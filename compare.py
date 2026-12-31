"""Compare Myntra with Ajio, Flipkart and Meesho on the same 30 days of Google Play reviews.
Collects all star ratings, tags complaints (1-3 stars) with tagger.py and praise (4-5 stars) with praise.py.
Raw texts stay in workspaces/ (not published); only totals go to data_public/compare.json.
Run:  python compare.py            (collect + analyse)
      python compare.py --offline  (analyse what was collected)
"""
import csv, json, os, sys, time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from store import clean
from tagger import tag, TAGS
from praise import praise_tag, PRAISE

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "workspaces", "compare_raw.csv")
OUT = os.path.join(HERE, "data_public", "compare.json")
APPS = {"Myntra": "com.myntra.android", "Ajio": "com.ril.ajio", "Flipkart": "com.flipkart.android", "Meesho": "com.meesho.supply"}
END = date(2026, 12, 30); START = END - timedelta(days=29)
IST = timezone(timedelta(hours=5, minutes=30))

def collect(app_id, cap=80000):
    from google_play_scraper import reviews, Sort
    rows, token, fetched = [], None, 0
    while fetched < cap:
        batch, token = reviews(app_id, lang="en", country="in", sort=Sort.NEWEST, count=200, continuation_token=token)
        if not batch:
            break
        fetched += len(batch)
        for r in batch:
            d = r["at"].date()
            if START <= d <= END:
                rows.append([str(d), r["score"], clean(r["content"])])
        if batch[-1]["at"].date() < START or token.token is None:
            break
        time.sleep(0.6)
    return rows, fetched

def main():
    os.makedirs(os.path.dirname(RAW), exist_ok=True)
    if "--offline" not in sys.argv:
        with open(RAW, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["app", "date", "rating", "text"])
            for name, app_id in APPS.items():
                t0 = time.time(); rows, fetched = collect(app_id)
                w.writerows([[name] + r for r in rows])
                oldest = min((r[0] for r in rows), default="-")
                print(f"{name}: kept {len(rows)} reviews from {oldest} to {END} ({fetched} fetched, {time.time()-t0:.0f}s)", flush=True)
    by = {n: [] for n in APPS}
    with open(RAW, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            by[r["app"]].append(r)
    res = {"period": [str(START), str(END)], "checked_at": datetime.now(IST).strftime("%d %b %Y"), "apps": {}}
    for name, rows in by.items():
        comp = [r for r in rows if int(r["rating"]) <= 3 and len(r["text"]) > 20]
        happy = [r for r in rows if int(r["rating"]) >= 4 and len(r["text"]) > 15]
        ct, pt = Counter(tag(r["text"]) for r in comp), Counter(praise_tag(r["text"]) for r in happy)
        stars = Counter(int(r["rating"]) for r in rows)
        oldest = min((r["date"] for r in rows), default=None)
        res["apps"][name] = {
            "reviews": len(rows), "oldest": oldest, "full_period": oldest == str(START),
            "avg_stars": round(sum(k * v for k, v in stars.items()) / max(len(rows), 1), 2),
            "low_star_share": round(100 * sum(v for k, v in stars.items() if k <= 3) / max(len(rows), 1), 1),
            "complaints": len(comp), "praise": len(happy),
            "complaint_mix": {t: round(100 * ct[t] / max(len(comp), 1), 1) for t in TAGS},
            "praise_mix": {t: round(100 * pt[t] / max(len(happy), 1), 1) for t in PRAISE}}
        a = res["apps"][name]
        print(f"{name}: {a['reviews']} reviews, avg {a['avg_stars']} stars, {a['low_star_share']}% 1-3 stars; "
              f"delivery {a['complaint_mix']['delivery']}% of complaints; top praise "
              + ", ".join(f"{k} {v}%" for k, v in sorted(a["praise_mix"].items(), key=lambda x: -x[1])[:3]))
    json.dump(res, open(OUT, "w", encoding="utf-8"), indent=1)
    print("saved", OUT)

if __name__ == "__main__":
    main()
