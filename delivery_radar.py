"""Delivery Radar: find the delivery failures that cost the most money.

Four checks on order-level shipment data:
  1. Stuck parcels    - no new scan for much longer than normal on that hub and courier
  2. False delivered  - agents whose "delivered" scans are far from the address and get "never received" claims
  3. Fake attempts    - agents who mark "customer not reachable" without a logged call, or the customer says no one tried
  4. Seller cancels   - sellers cancelling far more orders than usual (out of stock)

Usage:
  python delivery_radar.py                                  # the FAKE demo file
  python delivery_radar.py --file my_shipments.csv --name myrun [--now "2026-12-31 18:00"]

Writes docs/delivery-radar.html (demo) or workspaces/<name>/delivery_dashboard.html.
Money is worked out on the page from editable assumptions, so a team can put in its own costs.
"""
import argparse, csv, json, math, os, statistics
from collections import defaultdict
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.join(HERE, "demo", "shipments_FAKE.csv")
F = "%Y-%m-%d %H:%M"
STAGES = [("order_time", "packed_time", "Packing"), ("packed_time", "picked_time", "Courier pickup"),
          ("picked_time", "hub_in_time", "Line haul to hub"), ("hub_in_time", "out_for_delivery_time", "Leaving the hub"),
          ("out_for_delivery_time", "delivered_time", "Last mile")]
REQUIRED = ["order_id", "order_time", "order_value", "seller", "city", "dest_hub", "courier", "agent", "packed_time",
            "picked_time", "hub_in_time", "out_for_delivery_time", "delivered_time", "first_attempt", "call_logged",
            "customer_reply", "delivered_gps_m", "claim_not_received", "cancelled_by", "status"]


def t(s):
    if isinstance(s, datetime) or not s:
        return s or None
    return datetime.strptime(s, F)


def p90(xs):
    xs = sorted(xs)
    return xs[int(.9 * (len(xs) - 1))] if xs else None


def poisson_z(obs, exp):
    return (obs - exp) / math.sqrt(exp) if exp > 0 else 0.0


def two_prop_z(a, n, b, m):
    if n == 0 or m == 0:
        return 0.0
    p = (a + b) / (n + m)
    se = math.sqrt(p * (1 - p) * (1 / n + 1 / m)) if 0 < p < 1 else 0
    return (a / n - b / m) / se if se else 0.0


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    missing = [c for c in REQUIRED if c not in rows[0]]
    if missing:
        raise SystemExit(f"Missing columns in {path}: {', '.join(missing)}. See the column list on the Delivery Radar page.")
    for r in rows:
        for a, b, _ in STAGES:
            r[a] = t(r[a]); r[b] = t(r[b])
        r["order_value"] = float(r["order_value"] or 0)
    return rows


def stuck_check(rows, now):
    # normal time for each step, learned from parcels that finished that step
    dur = defaultdict(list)
    for r in rows:
        for a, b, name in STAGES:
            if name == "Last mile" and r["first_attempt"] != "delivered":
                continue
            if r[a] and r[b]:
                h = (r[b] - r[a]).total_seconds() / 3600
                dur[(name, r["courier"], r["dest_hub"])].append(h)
                dur[(name, r["courier"])].append(h)
                dur[(name,)].append(h)

    def normal(name, c, hub):
        for k in ((name, c, hub), (name, c), (name,)):
            if len(dur.get(k, [])) >= 30:
                return p90(dur[k])
        return p90(dur[(name,)])

    inflight = []
    for r in rows:
        if r["status"].startswith("cancelled") or r["status"] in ("delivered", "rto_after_failed_attempt"):
            continue
        for a, b, name in STAGES:
            if r[a] and not r[b]:
                if name == "Last mile" and r["first_attempt"] == "not_reachable":
                    break                                  # waiting for a booked re-attempt, not stuck
                waited = (now - r[a]).total_seconds() / 3600
                lim = normal(name, r["courier"], r["dest_hub"])
                limit = max(lim * 1.5, lim + 6)
                inflight.append(dict(hub=r["dest_hub"], courier=r["courier"], stage=name, waited=waited, normal=lim,
                                     stuck=waited > limit, value=r["order_value"], since=r[a]))
                break
    base = sum(x["stuck"] for x in inflight) / max(1, len(inflight))
    g = defaultdict(list)
    for x in inflight:
        g[(x["hub"], x["stage"])].append(x)
    groups = []
    for (hub, st), xs in g.items():
        s = [x for x in xs if x["stuck"]]
        if not s:
            continue
        z = poisson_z(len(s), len(xs) * base)
        per = defaultdict(lambda: [0, 0])
        for x in xs:
            per[x["courier"]][0] += 1; per[x["courier"]][1] += x["stuck"]
        hit = [c for c, (n, k) in per.items() if k >= 5 and k / n >= 0.25]
        groups.append(dict(hub=hub, stage=st, inflight=len(xs), stuck=len(s), value=round(sum(x["value"] for x in s)),
                           waited=round(statistics.median(x["waited"] for x in s), 1),
                           normal=round(statistics.median(x["normal"] for x in xs), 1),
                           since=min(x["since"] for x in s).strftime("%d %b %H:%M"), z=round(z, 1),
                           couriers=sorted(([c, n, k] for c, (n, k) in per.items()), key=lambda r: -r[2]),
                           cause="hub" if len(hit) >= 2 else ("courier" if len(hit) == 1 else "scattered"),
                           level="alert" if z >= 3 and len(s) >= 25 else ("watch" if z >= 2 and len(s) >= 10 else "normal")))
    groups.sort(key=lambda x: ({"alert": 0, "watch": 1}.get(x["level"], 2), -x["value"]))
    hubs = defaultdict(lambda: [0, 0, 0])
    cour = defaultdict(lambda: [0, 0])
    for x in inflight:
        h = hubs[x["hub"]]; h[0] += 1
        if x["stuck"]:
            h[1] += 1; h[2] += x["value"]; cour[x["courier"]][0] += 1; cour[x["courier"]][1] += x["value"]
    by_hub = sorted(([k, v[0], v[1], round(v[2])] for k, v in hubs.items()), key=lambda r: -r[3])
    stuck = [x for x in inflight if x["stuck"]]
    return dict(inflight=len(inflight), stuck=len(stuck), value=round(sum(x["value"] for x in stuck)),
                base_rate=round(base * 100, 2), groups=groups[:20], by_hub=by_hub,
                by_courier={k: [v[0], round(v[1])] for k, v in cour.items()})


def agent_table(rows, key_ok, is_bad, extra):
    """Per agent: how often the bad thing happens vs the rest of the same courier."""
    a = defaultdict(lambda: defaultdict(float)); c = defaultdict(lambda: [0, 0])
    for r in rows:
        if not key_ok(r):
            continue
        bad = is_bad(r)
        d = a[(r["agent"], r["courier"], r["city"])]
        d["n"] += 1; d["bad"] += bad
        extra(d, r)
        c[r["courier"]][0] += 1; c[r["courier"]][1] += bad
    out = []
    for (ag, cour, city), d in a.items():
        cn, cb = c[cour]
        rest = (cb - d["bad"]) / max(1, cn - d["n"])
        z = poisson_z(d["bad"], d["n"] * rest)
        row = dict(agent=ag, courier=cour, city=city, z=round(z, 1), rest=round(rest * 1000, 1))
        row.update({k: (round(v) if k != "value" else round(v)) for k, v in d.items()})
        row["level"] = "alert" if z >= 3 and d["bad"] >= 5 else ("watch" if z >= 2 and d["bad"] >= 3 else "normal")
        out.append(row)
    out.sort(key=lambda x: -x["z"])
    return out


def false_delivered(rows):
    far = lambda r: float(r["delivered_gps_m"] or 0) > 500

    def extra(d, r):
        cl = r["claim_not_received"] == "1"
        d["far"] += far(r); d["claims"] += cl
        if cl and far(r):
            d["proven"] += 1; d["value"] += r["order_value"]
    agents = agent_table(rows, lambda r: r["status"] == "delivered",
                         lambda r: r["claim_not_received"] == "1" and far(r), extra)
    tot = defaultdict(float)
    for x in agents:
        for k in ("n", "claims", "far", "proven", "value"):
            tot[k] += x.get(k, 0)
    flagged = [x for x in agents if x["level"] == "alert"]
    return dict(deliveries=int(tot["n"]), claims=int(tot["claims"]), far=int(tot["far"]), proven=int(tot["proven"]),
                proven_value=round(tot["value"]), flagged_value=round(sum(x["value"] for x in flagged)),
                agents=agents[:15], all=agents, flagged=len(flagged))


def fake_attempts(rows):
    nr = lambda r: r["first_attempt"] == "not_reachable"
    sus = lambda r: nr(r) and (r["call_logged"] == "0" or r["customer_reply"] == "no")

    def extra(d, r):
        d["nr"] += nr(r)
        if sus(r):
            d["no_call"] += r["call_logged"] == "0"; d["said_no"] += r["customer_reply"] == "no"
            if r["status"] == "rto_after_failed_attempt":
                d["rto"] += 1; d["value"] += r["order_value"]
    agents = agent_table(rows, lambda r: r["first_attempt"] in ("delivered", "not_reachable"), sus, extra)
    tot = defaultdict(float)
    for x in agents:
        for k in ("n", "nr", "bad", "rto", "value"):
            tot[k] += x.get(k, 0)
    flagged = [x for x in agents if x["level"] == "alert"]
    return dict(attempts=int(tot["n"]), not_reachable=int(tot["nr"]), suspicious=int(tot["bad"]), rto=int(tot["rto"]),
                rto_value=round(tot["value"]), flagged=len(flagged),
                flagged_suspicious=int(sum(x["bad"] for x in flagged)), flagged_rto=int(sum(x.get("rto", 0) for x in flagged)),
                flagged_rto_value=round(sum(x.get("value", 0) for x in flagged)), agents=agents[:15], all=agents)


def seller_cancels(rows, now, recent_days=10):
    cut = now - timedelta(days=recent_days)
    s = defaultdict(lambda: [0, 0, 0, 0, 0.0]); daily = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for r in rows:
        if r["status"] == "cancelled_by_customer":
            continue
        c = r["cancelled_by"] == "seller"; i = 0 if r["order_time"] >= cut else 2
        d = s[r["seller"]]; d[i] += 1; d[i + 1] += c
        if c and i == 0:
            d[4] += r["order_value"]
        daily[r["order_time"].strftime("%Y-%m-%d")][r["seller"]][0] += 1
        daily[r["order_time"].strftime("%Y-%m-%d")][r["seller"]][1] += c
    out = []
    for name, (n, c, m, b, v) in s.items():
        z = two_prop_z(c, n, b, m)
        exp = n * (b / m if m else 0)
        out.append(dict(seller=name, recent=n, cancels=c, rate=round(100 * c / max(1, n), 1), usual=round(100 * b / max(1, m), 1),
                        z=round(z, 1), extra=max(0, round(c - exp)), value=round(v),
                        extra_value=round(v * max(0, c - exp) / c) if c else 0,
                        level="alert" if z >= 3 and c >= 20 and c / max(1, n) >= 2 * b / max(1, m) else ("watch" if z >= 2 else "normal")))
    out.sort(key=lambda x: -x["z"])
    alerts = [x["seller"] for x in out if x["level"] == "alert"]
    days = sorted(daily)
    series = {"days": days, "alert": [], "rest": []}
    for d in days:
        a = [sum(v[i] for k, v in daily[d].items() if k in alerts) for i in (0, 1)]
        o = [sum(v[i] for k, v in daily[d].items() if k not in alerts) for i in (0, 1)]
        series["alert"].append(round(100 * a[1] / a[0], 2) if a[0] else None)
        series["rest"].append(round(100 * o[1] / o[0], 2) if o[0] else None)
    return dict(sellers=out[:15], recent_days=recent_days, alerts=alerts, series=series,
                cancels=sum(x["cancels"] for x in out), extra=sum(x["extra"] for x in out if x["level"] == "alert"),
                extra_value=sum(x["extra_value"] for x in out if x["level"] == "alert"))


def courier_scores(rows, st, fd, fa):
    c = defaultdict(lambda: defaultdict(float))
    for r in rows:
        c[r["courier"]]["orders"] += 1
    for k, (n, v) in st["by_courier"].items():
        c[k]["stuck"] += n; c[k]["stuck_value"] += v
    for a in fd["all"]:
        c[a["courier"]]["proven"] += a.get("proven", 0); c[a["courier"]]["proven_value"] += a.get("value", 0)
    for a in fa["all"]:
        c[a["courier"]]["fake"] += a["bad"]; c[a["courier"]]["rto"] += a.get("rto", 0)
        c[a["courier"]]["rto_value"] += a.get("value", 0)
    return [dict(courier=k, **{kk: round(vv) for kk, vv in v.items()}) for k, v in sorted(c.items(), key=lambda kv: -kv[1]["orders"])]


def analyse(path, now=None):
    rows = load(path)
    if now is None:
        now = max(r[b] for r in rows for _, b, _ in STAGES if r[b])
    st = stuck_check(rows, now)
    fd = false_delivered(rows)
    fa = fake_attempts(rows)
    sc = seller_cancels(rows, now)
    vals = [r["order_value"] for r in rows]
    cs = courier_scores(rows, st, fd, fa)
    fd.pop("all"); fa.pop("all")
    return dict(now=now.strftime("%d %b %Y, %H:%M"), orders=len(rows), avg_value=round(statistics.mean(vals)),
                first=min(r["order_time"] for r in rows).strftime("%d %b"), last=now.strftime("%d %b"),
                stuck=st, false_delivered=fd, fake_attempts=fa, seller_cancels=sc, couriers=cs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=DEMO)
    ap.add_argument("--name", default=None)
    ap.add_argument("--now", default=None, help='"YYYY-MM-DD HH:MM", default = latest scan in the file')
    a = ap.parse_args()
    res = analyse(a.file, t(a.now) if a.now else None)
    res["demo"] = os.path.abspath(a.file) == os.path.abspath(DEMO)
    if a.name:
        out = os.path.join(HERE, "workspaces", a.name, "delivery_dashboard.html"); os.makedirs(os.path.dirname(out), exist_ok=True)
    else:
        out = os.path.join(HERE, "docs", "delivery-radar.html")
    page = open(os.path.join(HERE, "delivery_template.html"), encoding="utf-8").read()
    open(out, "w", encoding="utf-8").write(page.replace("__DATA__", json.dumps(res, ensure_ascii=False).replace("</", "<\\/")))
    print(f"orders {res['orders']:,}  stuck {res['stuck']['stuck']} (alerts: "
          + ", ".join(f"{g['hub']}/{g['stage']} {g['stuck']} ({g['cause']})" for g in res['stuck']['groups'] if g['level'] == 'alert') + ")")
    print("false-delivered alerts:", [(x["agent"], x["bad"], x["z"]) for x in res["false_delivered"]["agents"] if x["level"] == "alert"])
    print("fake-attempt alerts:", [(x["agent"], x["bad"], x["z"]) for x in res["fake_attempts"]["agents"] if x["level"] == "alert"])
    print("seller alerts:", [(x["seller"], x["rate"], x["usual"], x["z"]) for x in res["seller_cancels"]["sellers"] if x["level"] == "alert"])
    print("wrote", out)


if __name__ == "__main__":
    main()
