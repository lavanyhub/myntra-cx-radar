"""Load, save and collect complaints. New reviews are fetched newest-first until we reach
the newest date already saved, so a daily run takes seconds."""
import csv, os, re, time
from datetime import timedelta
from tagger import tag

DATA = os.path.join(os.path.dirname(__file__), "data", "complaints.csv")
FIELDS = ["date", "rating", "review", "tag"]
APP = "com.myntra.android"

def clean(text):
    text = re.sub(r"\S+@\S+", "[email]", text or "")
    text = re.sub(r"\+?\d[\d -]{7,}\d", "[number]", text)
    return " ".join(text.split())

def load():
    if not os.path.exists(DATA):
        return []
    with open(DATA, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def save(rows):
    rows.sort(key=lambda r: r["date"])
    with open(DATA, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)

def import_first_batch(path):
    """One-time: bring in the 7,203 complaints collected earlier, re-tagged."""
    with open(path, encoding="utf-8-sig") as f:
        rows = [{"date": r["date"], "rating": r["rating"], "review": r["review"].lstrip("'"),
                 "tag": tag(r["review"])} for r in csv.DictReader(f)]
    save(rows)
    return rows

def collect_new(rows, max_fetch=20000):
    from google_play_scraper import reviews, Sort
    seen = {(r["date"], r["review"][:80]) for r in rows}
    newest = max(r["date"] for r in rows)
    stop_at = str(__import__("datetime").date.fromisoformat(newest) - timedelta(days=1))
    added, token, fetched = [], None, 0
    while fetched < max_fetch:
        batch, token = reviews(APP, lang="en", country="in", sort=Sort.NEWEST,
                               count=200, continuation_token=token)
        if not batch:
            break
        fetched += len(batch)
        for r in batch:
            d, text = str(r["at"].date()), clean(r["content"])
            if r["score"] <= 3 and len(text) > 20 and (d, text[:80]) not in seen:
                seen.add((d, text[:80]))
                added.append({"date": d, "rating": r["score"], "review": text, "tag": tag(text)})
        if str(batch[-1]["at"].date()) < stop_at or token.token is None:
            break
        time.sleep(1)
    rows.extend(added)
    save(rows)
    return added
