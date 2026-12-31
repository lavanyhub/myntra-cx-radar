"""Test the Brand Returns Desk on fresh fake feeds: other brands, styles, problems, sizes and dates than the public page.
Compares what it found with the planted answer key.   Run:  python demo/stress_test.py 12
"""
import os, sys
from datetime import date, timedelta
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(HERE)]
import brand_desk as b, live_feed as f

N = int(sys.argv[1]) if len(sys.argv) > 1 else 12
END = date(2027, 1, 24)
t = dict.fromkeys("planted found cause false named rings ringhit ringfalse ref refhit reffalse sel selhit selfalse serial serhit serfalse decoy".split(), 0)
for i in range(N):
    seed = 1000 + i
    res = b.analyse(b.clean(f.orders(END, seed)), [])
    used = set()
    for e in f.events(seed, END):
        if e["start"] < f.START + timedelta(days=17) or e["start"] > END - timedelta(days=5):
            continue                                      # too early for a baseline, or returns not in yet
        t["planted"] += 1
        hit = [k for k, x in enumerate(res["log"]) if x["brand"] == e["brand"] and x["start"] <= str(e["end"]) and x["end"] >= str(e["start"])]
        used |= set(hit); t["found"] += bool(hit); t["cause"] += any(res["log"][k]["kind"] == e["kind"] and e["style"] in res["log"][k]["cause"] for k in hit)
    for e in f.events(seed, END):
        used |= {k for k, x in enumerate(res["log"]) if x["brand"] == e["brand"] and x["start"] <= str(e["end"]) and x["end"] >= str(e["start"])}
    ex = [x for k, x in enumerate(res["log"]) if k not in used]
    t["false"] += len(ex); t["named"] += sum(x["kind"] != "unclear" for x in ex)
    ab = f.abuse(seed, END); lo = END - timedelta(days=60)
    real = {r["address"] for r in ab["rings"] if r["start"] > lo and r["start"] < END - timedelta(days=16)}; anyr = {r["address"] for r in ab["rings"]}
    got = {r["address"] for r in res["rings"]["found"]}
    t["rings"] += len(real); t["ringhit"] += len(real & got); t["ringfalse"] += len(got - anyr)
    bad = {s["seller"] for s in ab["sellers"] if s["start"] <= END - timedelta(days=14) and s["end"] >= END - timedelta(days=19)}
    anys = {s["seller"] for s in ab["sellers"] if s["end"] >= END - timedelta(days=28)}
    gs = {x["seller"] for x in res["sellers"] if x["flag"]}
    t["sel"] += len(bad); t["selhit"] += len(bad & gs); t["selfalse"] += len(gs - anys)
    t["ref"] += len(ab["refusers"]); t["refhit"] += min(res["refusers"]["count"], len(ab["refusers"])); t["reffalse"] += sum(not x["id"].startswith("CUST-R") for x in res["refusers"]["top"])
    t["serial"] += 35; t["serhit"] += min(35, res["serial"]["count"]); t["serfalse"] += sum(not x["id"].startswith(("CUST-S", "CUST-G")) for x in res["serial"]["top"])
    print(i + 1, f"spikes logged {len(res['log'])}, unplanned {[(x['brand'], x['kind']) for x in ex]}, rings {len(got)}/{len(real)}, sellers {gs} / {bad}", flush=True)
print(f"\n{N} fresh feeds")
print(f"spikes: found {t['found']}/{t['planted']}, right style and cause {t['cause']}/{t['planted']}; false alarms {t['false']}, of which cause wrongly named {t['named']}")
print(f"account rings {t['ringhit']}/{t['rings']} (false {t['ringfalse']}); wrong-item sellers {t['selhit']}/{t['sel']} (false {t['selfalse']}); "
      f"COD refusers {t['refhit']}/{t['ref']} (false in top 8: {t['reffalse']}); serial returners {t['serhit']}/{t['serial']} (false in top 8: {t['serfalse']})")
