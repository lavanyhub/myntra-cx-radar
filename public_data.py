"""Text-free public data. Each complaint keeps only an id, date, rating, problem tag and the
sub-reasons it mentions. The review text itself is never stored here, so this file can be public."""
import csv, hashlib, os, re
from analysis import SUBS

HERE = os.path.dirname(os.path.abspath(__file__))
EVENTS = os.path.join(HERE, "data_public", "events.csv")
FIELDS = ["id", "date", "rating", "tag", "subs"]

def rid(date, text):
    """A one-way fingerprint, used only to avoid counting the same review twice."""
    return hashlib.sha1(f"{date}|{text[:80]}".encode("utf-8")).hexdigest()[:12]

def subs_for(tag, text):
    t = text.lower()
    return ";".join(name for name, pat in SUBS.get(tag, []) if re.search(pat, t))

def to_event(date, rating, tag, text):
    return {"id": rid(date, text), "date": date, "rating": str(rating), "tag": tag, "subs": subs_for(tag, text)}

def load():
    if not os.path.exists(EVENTS):
        return []
    with open(EVENTS, encoding="utf-8") as f:
        return list(csv.DictReader(f))

def save(events):
    os.makedirs(os.path.dirname(EVENTS), exist_ok=True)
    events.sort(key=lambda e: (e["date"], e["id"]))
    with open(EVENTS, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader(); w.writerows(events)

def as_rows(events):
    """Shape events like the full rows the analysis expects, with no review text."""
    return [{"date": e["date"], "rating": e["rating"], "tag": e["tag"], "review": "", "subs": e["subs"]} for e in events]

if __name__ == "__main__":
    # One-time seed from the full local data (run on the laptop).
    import store
    rows = store.load()
    ev = {}
    for r in rows:
        e = to_event(r["date"], r["rating"], r["tag"], r["review"])
        ev[e["id"]] = e
    save(list(ev.values()))
    print(f"wrote {len(ev)} text-free events to {EVENTS}")
