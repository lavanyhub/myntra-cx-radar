"""Test the Brand Returns Desk on fresh fake datasets it was not tuned on.

Each run makes a new set of orders with the same planted problems but different random numbers, then counts what
was found, what was missed and what was a false alarm.   Run:  python demo/stress_test.py 12
"""
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import brand_desk as b

src = open(os.path.join(HERE, "generate_demo_orders.py"), encoding="utf-8").read()
PLANTED = [("Northwind Denim", "2026-12-25", "2026-12-30", "size_chart"), ("Stridex", "2026-11-08", "2026-11-16", "size_chart"),
           ("Tarang Kurtis", "2026-11-05", "2026-11-08", "catalog"), ("Tarang Kurtis", "2026-11-20", "2026-11-24", "catalog")]
N = int(sys.argv[1]) if len(sys.argv) > 1 else 12
tot = dict(found=0, cause=0, planted=0, false=0, false_named=0, wh=0, wh_false=0, serial=0, serial_false=0)
for i in range(N):
    with tempfile.TemporaryDirectory() as tmp:
        code = src.replace("random.seed(42)", f"random.seed({1000 + i})").replace("random.Random(7)", f"random.Random({2000 + i})")
        ns = {"__file__": os.path.join(tmp, "g.py"), "__name__": "gen", "print": lambda *a: None}
        exec(compile(code, "gen", "exec"), ns)
        res = b.analyse(b.load(os.path.join(tmp, "demo_orders_FAKE.csv")), [])
    used = set()
    for br, s, e, kind in PLANTED:
        tot["planted"] += 1
        hit = [k for k, x in enumerate(res["log"]) if x["brand"] == br and x["start"] <= e and x["end"] >= s]
        used |= set(hit); tot["found"] += bool(hit); tot["cause"] += any(res["log"][k]["kind"] == kind for k in hit)
    extra = [x for k, x in enumerate(res["log"]) if k not in used]
    tot["false"] += len(extra); tot["false_named"] += sum(x["kind"] != "unclear" for x in extra)
    tot["wh"] += any(o["warehouse"] == "WH-Nagpur" for o in res["ops"]); tot["wh_false"] += sum(o["warehouse"] != "WH-Nagpur" for o in res["ops"])
    tot["serial"] += res["serial"]["count"]
    print(i + 1, "log:", [(x["brand"], x["start"][5:], x["kind"]) for x in res["log"]], flush=True)
print(f"\n{N} fresh datasets: planted spikes found {tot['found']}/{tot['planted']}, right cause named {tot['cause']}/{tot['planted']}")
print(f"false alarms {tot['false']} ({tot['false'] / N:.1f} per dataset), of which a cause was wrongly named: {tot['false_named']}")
print(f"warehouse problem found {tot['wh']}/{N}, wrong warehouse {tot['wh_false']}; serial returners flagged {tot['serial'] / N:.1f} per dataset (35 planted)")
