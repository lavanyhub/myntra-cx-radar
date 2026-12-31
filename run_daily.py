"""Daily run: collect new reviews -> tag -> find spikes -> AI summary -> alert -> dashboard.
Usage:  python run_daily.py            (normal daily run)
        python run_daily.py --offline  (skip collecting, just rebuild)
"""
import json, os, sys, time
import store, analysis, helpers, dashboard

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")
SUMMARIES = os.path.join(OUT, "summaries.json")
ALERTED = os.path.join(OUT, "alerted.json")

def load_json(path):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}

def main():
    t0 = time.time()
    rows = store.load() or store.import_first_batch(os.path.join(HERE, "data", "raw_import.csv"))
    print(f"[1] {len(rows)} complaints on file")

    if "--offline" not in sys.argv:
        try:
            added = store.collect_new(rows)
            print(f"[2] collected {len(added)} new complaints")
        except Exception as e:
            print(f"[2] collection failed, using saved data: {e}")

    flags = analysis.spikes(rows)
    latest_week = analysis.week_of(max(r["date"] for r in rows))
    print(f"[3] {len(flags)} spikes in history, {sum(f['week'] == latest_week for f in flags)} this week")

    for f in flags:
        f["jumped"] = analysis.jumped_words(rows, f["week"], f["tag"])

    summaries = load_json(SUMMARIES)
    if os.environ.get("CX_AI") != "1":
        print("    AI summaries off (set CX_AI=1 to turn on gemma)")
    elif helpers.ensure_ollama():
        for f in flags:
            key = f"{f['week']}|{f['tag']}"
            if key not in summaries or f["week"] == latest_week:
                s = time.time()
                summaries[key] = helpers.summarise_spike(f["tag"], analysis.reviews_for(rows, f["week"], f["tag"]), f["jumped"])
                print(f"    summary {key} in {time.time()-s:.1f}s")
        json.dump(summaries, open(SUMMARIES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    else:
        print("    Ollama not running: skipped AI summaries")

    alerted = load_json(ALERTED)
    for f in [f for f in flags if f["week"] == latest_week]:
        key = f"{f['week']}|{f['tag']}"
        if alerted.get(key) == f["count"]:
            continue
        top = f["jumped"]["top"]
        why = f"Biggest rise inside it: {top['reason']} ({top['share']}% of these, usually {top['usual']}%)" if top else "No single sub-reason stands out"
        quotes = "\n".join(f"- \"{q}\"" for q in f["jumped"]["examples"])
        msg = (f"Myntra CX Radar: spike in {dashboard.LABELS.get(f['tag'], f['tag'])}\n"
               f"Week of {f['week']}: {100*f['share']:.1f}% of complaints (usual {100*f['usual']:.1f}%, "
               f"{f['count']} complaints)\n{why}\n\nWhat customers say:\n{quotes}"
               + (f"\n\nAI guess: {summaries[key]}" if key in summaries else ""))
        sent = helpers.send_telegram(msg)
        print(f"[4] alert {'sent to Telegram' if sent else 'not sent (no Telegram token set)'}: {key}")
        open(os.path.join(OUT, "latest_alert.txt"), "w", encoding="utf-8").write(msg)
        alerted[key] = f["count"]
    live = analysis.live_scores(rows)
    hot = [s for s in live["scores"] if s["status"] == "alert"]
    print(f"[4] live check, last {live['recent_days']} days ({live['recent_n']} complaints) vs previous "
          f"{live['base_days']}: {len(hot)} alert(s), {sum(s['status'] == 'watch' for s in live['scores'])} to watch")
    for s in hot:
        key = f"live|{live['last_day']}|{s['tag']}"
        if key in alerted:
            continue
        msg = (f"Myntra CX Radar LIVE: {dashboard.LABELS.get(s['tag'], s['tag'])} is rising\n"
               f"Last {live['recent_days']} days: {s['recent']}% of complaints ({s['count']}), "
               f"usual {s['usual']}% (z = {s['z']})")
        sent = helpers.send_telegram(msg)
        print(f"    live alert {'sent to Telegram' if sent else 'saved (no Telegram token)'}: {s['tag']}")
        open(os.path.join(OUT, "latest_alert.txt"), "w", encoding="utf-8").write(msg)
        alerted[key] = s["count"]
    json.dump(alerted, open(ALERTED, "w"), indent=1)

    path = dashboard.build(rows, flags, summaries)
    print(f"[5] dashboard: {path}\nDone in {time.time()-t0:.1f}s")

if __name__ == "__main__":
    main()
