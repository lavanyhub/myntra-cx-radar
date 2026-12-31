"""Nightly cloud run (GitHub Actions). Works without the review texts:
collect new reviews -> tag -> keep text-free events -> spikes + live scores -> public site in docs/ -> Telegram.
Run locally too:  python cloud_run.py --offline
"""
import json, os, shutil, sys, time
from datetime import date, timedelta
import analysis, dashboard, helpers, public_data as pdata
from store import clean, APP
from tagger import tag

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "docs")
ALERTED = os.path.join(HERE, "data_public", "alerted.json")

def collect(events, max_fetch=20000):
    from google_play_scraper import reviews, Sort
    seen = {e["id"] for e in events}
    stop_at = str(date.fromisoformat(max(e["date"] for e in events)) - timedelta(days=1))
    added, token, fetched = [], None, 0
    while fetched < max_fetch:
        batch, token = reviews(APP, lang="en", country="in", sort=Sort.NEWEST, count=200, continuation_token=token)
        if not batch:
            break
        fetched += len(batch)
        for r in batch:
            d, text = str(r["at"].date()), clean(r["content"])
            if r["score"] <= 3 and len(text) > 20:
                e = pdata.to_event(d, r["score"], tag(text), text)
                if e["id"] not in seen:
                    seen.add(e["id"]); added.append(e)
        if str(batch[-1]["at"].date()) < stop_at or token.token is None:
            break
        time.sleep(1)
    events.extend(added)
    return added

def main():
    t0 = time.time()
    if "--telegram-test" in sys.argv:
        ok = helpers.send_telegram("Myntra CX Radar is connected. You'll get a message here when a problem spikes.\n"
                                   "Live dashboard: https://lavanyhub.github.io/myntra-cx-radar/")
        print("[0] Telegram test message", "sent" if ok else "NOT sent: secrets missing")
    events = pdata.load()
    print(f"[1] {len(events)} complaints on file (text-free)")
    if "--offline" not in sys.argv:
        try:
            print(f"[2] collected {len(collect(events))} new complaints")
        except Exception as e:
            print(f"[2] collection failed, using saved data: {e}")
    pdata.save(events)
    rows = pdata.as_rows(events)

    flags = analysis.spikes(rows)
    for f in flags:
        f["jumped"] = analysis.jumped_words(rows, f["week"], f["tag"])
    live = analysis.live_scores(rows)
    hot = ", ".join(f"{s['tag']} {s['status']}" for s in live["scores"] if s["status"] in ("alert", "watch"))
    print(f"[3] {len(flags)} weekly spikes in history; live: {hot or 'all normal'}")

    alerted = json.load(open(ALERTED)) if os.path.exists(ALERTED) else {}
    latest_week = analysis.week_of(live["last_day"])
    msgs = []
    for f in flags:
        key = f"{f['week']}|{f['tag']}"
        if f["week"] == latest_week and alerted.get(key) != f["count"]:
            top = f["jumped"]["top"]
            msgs.append((key, f["count"], f"Myntra CX Radar: weekly spike in {dashboard.LABELS.get(f['tag'], f['tag'])}\n"
                         f"Week of {f['week']}: {100*f['share']:.1f}% of complaints (usual {100*f['usual']:.1f}%)"
                         + (f"\nBiggest rise: {top['reason']} ({top['share']}%, usually {top['usual']}%)" if top else "")))
    for s in live["scores"]:
        key = f"live|{live['last_day']}|{s['tag']}"
        if s["status"] == "alert" and key not in alerted:
            msgs.append((key, s["count"], f"Myntra CX Radar LIVE: {dashboard.LABELS.get(s['tag'], s['tag'])} is rising\n"
                         f"Last {live['recent_days']} days: {s['recent']}% of complaints ({s['count']}), usual {s['usual']}%"))
    for key, count, msg in msgs:
        try:
            sent = helpers.send_telegram(msg + "\nhttps://lavanyhub.github.io/myntra-cx-radar/")
        except Exception as e:
            sent = False; print("    telegram error:", e)
        print(f"[4] alert {'sent' if sent else 'not sent (no Telegram secrets)'}: {key}")
        alerted[key] = count
    json.dump(alerted, open(ALERTED, "w"), indent=1)

    dashboard.build(rows, flags, {}, public=True, out=os.path.join(DOCS, "index.html"))
    chk = open(os.path.join(HERE, "wrong_item", "checker.html"), encoding="utf-8").read()
    open(os.path.join(DOCS, "packing-check.html"), "w", encoding="utf-8").write(
        chk.replace("../outputs/dashboard.html", "index.html").replace("../docs/returns-radar.html", "returns-radar.html").replace("../docs/dispute-desk.html", "dispute-desk.html").replace("../docs/delivery-radar.html", "delivery-radar.html").replace("../docs/brand-returns.html", "brand-returns.html"))
    desk = open(os.path.join(HERE, "disputes", "desk.html"), encoding="utf-8").read()
    open(os.path.join(DOCS, "dispute-desk.html"), "w", encoding="utf-8").write(desk)
    open(os.path.join(DOCS, ".nojekyll"), "w").close()
    print(f"[5] public site built in docs/  ({time.time()-t0:.1f}s)")

if __name__ == "__main__":
    main()
