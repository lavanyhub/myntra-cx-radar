"""Returns Radar: finds where returns are rising, from order-level data.

Fair comparison: returns arrive days after an order, so "today's" orders always look good.
The radar therefore counts only EARLY returns (within 2 days of the order) and only for orders at least
2 days old, for both the recent window and the baseline. Recent = last 3 such order days; baseline = 28 days before.

Usage:
  python returns_radar.py --file orders.csv
  python returns_radar.py --file export.csv --map created_at:order_date,brand_name:brand,is_returned:returned
  python returns_radar.py --file demo/demo_orders_FAKE.csv --demo
Needed columns (rename with --map): order_date, returned; plus any of brand, category, warehouse, courier,
city, payment, return_reason, return_date.
"""
import argparse, csv, json, os, sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from math import sqrt

HERE = os.path.dirname(os.path.abspath(__file__))
COLS = ["order_id", "order_date", "brand", "category", "warehouse", "courier", "city", "payment", "returned", "return_reason", "return_date"]
DIMS = ["brand", "warehouse", "courier", "city", "category", "payment"]
WINDOW, RECENT, BASE = 2, 3, 28
IST = timezone(timedelta(hours=5, minutes=30))

def d(s):
    try:
        return date.fromisoformat((s or "").strip()[:10])
    except ValueError:
        return None

def load(path, mapping):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        need = [mapping.get(c, c) for c in ("order_date", "returned")]
        miss = [c for c in need if c not in (rd.fieldnames or [])]
        if miss:
            sys.exit(f"Missing column(s) {miss}. File has {rd.fieldnames}. Use --map yourname:order_date,...")
        out = []
        for r in rd:
            o = {c: (r.get(mapping.get(c, c)) or "").strip() for c in COLS}
            o["od"] = d(o["order_date"]); o["rd"] = d(o["return_date"])
            o["ret"] = o["returned"].lower() in ("1", "true", "yes", "y", "returned")
            if o["od"]:
                out.append(o)
    return out

def z(r1, n1, r0, n0):
    if not n1 or not n0:
        return 0.0
    p = (r1 + r0) / (n1 + n0)
    se = sqrt(p * (1 - p) * (1 / n1 + 1 / n0)) or 1
    return (r1 / n1 - r0 / n0) / se

def early(o):
    return o["ret"] and (o["rd"] is None or (o["rd"] - o["od"]).days <= WINDOW)

def analyse(rows):
    last = max(o["od"] for o in rows)
    cutoff = last - timedelta(days=WINDOW)
    elig = [o for o in rows if o["od"] <= cutoff]
    rec_days = {cutoff - timedelta(days=i) for i in range(RECENT)}
    base_days = {cutoff - timedelta(days=RECENT + i) for i in range(BASE)}
    rec = [o for o in elig if o["od"] in rec_days]
    base = [o for o in elig if o["od"] in base_days]
    dims = [k for k in DIMS if any(o[k] for o in rows)]

    def stats(a, b):
        n1, n0 = len(a), len(b)
        r1, r0 = sum(map(early, a)), sum(map(early, b))
        return n1, r1, n0, r0

    N1, R1, N0, R0 = stats(rec, base)
    overall = {"n": N1, "rate": round(100 * R1 / max(N1, 1), 2), "usual": round(100 * R0 / max(N0, 1), 2), "z": round(z(R1, N1, R0, N0), 2)}
    extra_all = max(R1 - N1 * R0 / max(N0, 1), 1)

    segs = []
    for k in dims:
        g1, g0 = defaultdict(list), defaultdict(list)
        for o in rec: g1[o[k]].append(o)
        for o in base: g0[o[k]].append(o)
        for v in sorted(set(g1) | set(g0)):
            if not v:
                continue
            n1, r1, n0, r0 = stats(g1[v], g0[v])
            if n1 < 50 or n0 < 200:
                continue
            rate1, rate0 = r1 / n1, r0 / n0
            zz, lift = z(r1, n1, r0, n0), (rate1 / rate0 if rate0 else 0)
            status = "alert" if zz >= 3 and r1 >= 15 and lift >= 1.3 else "watch" if zz >= 2 else "better" if zz <= -2.5 else "normal"
            c1 = Counter(o["return_reason"] or "unknown" for o in g1[v] if early(o))
            c0 = Counter(o["return_reason"] or "unknown" for o in g0[v] if early(o))
            shift = sorted(((rr, c1[rr] / n1 - c0[rr] / n0) for rr in set(c1) | set(c0)), key=lambda x: -x[1])
            extra = r1 - n1 * rate0
            segs.append({"dim": k, "value": v, "orders": n1, "returns": r1, "rate": round(100 * rate1, 2), "usual": round(100 * rate0, 2),
                         "lift": round(lift, 2), "z": round(zz, 2), "status": status,
                         "reason": shift[0][0] if shift and shift[0][1] > 0 else None,
                         "reason_rise": round(100 * shift[0][1], 2) if shift else 0,
                         "extra": max(round(extra), 0)})
    alerts = sorted([s for s in segs if s["status"] == "alert"], key=lambda s: -s["z"])
    # Is a weaker alert just a side effect of a stronger one? Remove the stronger alerts' orders and test again.
    kept = []
    for s in alerts:
        others = [(k["dim"], k["value"]) for k in kept]
        if others:
            def clean_(g):
                return [o for o in g if o[s["dim"]] == s["value"] and not any(o[dm] == vv for dm, vv in others)]
            n1, r1, n0, r0 = stats(clean_(rec), clean_(base))
            zz = z(r1, n1, r0, n0)
            s["z_without_stronger"] = round(zz, 2)
            if zz < 2:
                s["status"] = "explained"
                s["explained_by"] = [f"{dm}={vv}" for dm, vv in others]
                continue
        kept.append(s)
    explained = [s for s in alerts if s["status"] == "explained"]
    alerts = kept

    days = sorted({o["od"] for o in elig})[-40:]
    by_day = defaultdict(list)
    for o in elig:
        by_day[o["od"]].append(o)
    def series(filt):
        out = []
        for day in days:
            g = [o for o in by_day[day] if filt(o)]
            out.append(round(100 * sum(map(early, g)) / len(g), 2) if g else None)
        return out
    lines = [{"name": "All orders", "dim": None, "values": series(lambda o: True)}]
    for a in alerts[:3]:
        lines.append({"name": a["value"], "dim": a["dim"], "values": series(lambda o, a=a: o[a["dim"]] == a["value"])})

    mix1 = Counter(o["return_reason"] or "unknown" for o in rec if early(o))
    mix0 = Counter(o["return_reason"] or "unknown" for o in base if early(o))
    reasons = sorted(({"reason": r, "now": round(100 * mix1[r] / max(N1, 1), 2), "usual": round(100 * mix0[r] / max(N0, 1), 2)}
                      for r in set(mix1) | set(mix0)), key=lambda x: -x["now"])
    return {"last_order_day": str(last), "window": WINDOW, "recent_days": RECENT, "base_days": BASE,
            "recent_from": str(min(rec_days)), "recent_to": str(max(rec_days)), "orders_total": len(rows),
            "overall": overall, "alerts": alerts, "explained": explained, "segments": segs, "dims": dims,
            "days": [str(x) for x in days], "lines": lines, "reasons": reasons}

def build(res, out, demo):
    res["demo"] = demo
    res["updated"] = datetime.now(IST).strftime("%d %b %Y, %H:%M IST")
    page = open(os.path.join(HERE, "returns_template.html"), encoding="utf-8").read()
    html = page.replace("__DATA__", json.dumps(res, ensure_ascii=False).replace("</", "<\\/"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write(html)
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--map", default="", help="theirs:ours pairs, comma separated")
    ap.add_argument("--out", default=os.path.join(HERE, "workspaces", "returns", "returns_dashboard.html"))
    ap.add_argument("--demo", action="store_true", help="label the page as fake demo data")
    a = ap.parse_args()
    mapping = {ours: theirs for theirs, ours in (p.split(":") for p in a.map.split(",") if ":" in p)}
    rows = load(a.file, mapping)
    res = analyse(rows)
    print(f"{len(rows)} orders; early-return rate last {RECENT} order days {res['overall']['rate']}% vs usual {res['overall']['usual']}%")
    for s in res["alerts"]:
        print(f"  ALERT {s['dim']}={s['value']}: {s['rate']}% vs {s['usual']}% (x{s['lift']}, z={s['z']}), "
              f"mostly {s['reason']}, about {s['extra']} extra returns in {RECENT} days")
    for s in res["explained"]:
        print(f"  explained away: {s['dim']}={s['value']} (z falls to {s['z_without_stronger']} without {', '.join(s['explained_by'])})")
    print("Dashboard:", build(res, a.out, a.demo))

if __name__ == "__main__":
    main()
