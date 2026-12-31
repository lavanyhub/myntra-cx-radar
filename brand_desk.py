"""Brand Returns Desk: baseline -> daily spike log -> root cause per brand -> action tracker -> before/after.

Usage:
  python brand_desk.py --demo                                    # FAKE demo orders -> docs/brand-returns.html
  python brand_desk.py --file orders.csv [--actions actions.csv] # -> workspaces/brands/brand_returns.html

Definitions (also printed on the page):
  Return %        share of orders returned, counting only orders at least 21 days old so late returns are in.
  Early return %  share returned within 2 days, counting only orders at least 2 days old. Used for daily spikes.
  Spike           last 3 order days vs the brand's 28 days before (its own earlier spike days left out):
                  z >= 3, at least 15 early returns, at least 1.3x usual. Checked for every past day too.
                  Each style is checked as well, with a stricter z >= 3.5 because there are more of them. A problem
                  in one style can be too diluted to show at brand level.
  Serial returner at least 6 returns and at least 75% of orders returned. For review only, never auto-blocking.
"""
import argparse, csv, json, os, sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from returns_radar import z, WINDOW, RECENT, BASE

HERE = os.path.dirname(os.path.abspath(__file__))
IST = timezone(timedelta(hours=5, minutes=30))
NEED = ["order_date", "brand", "returned", "return_date"]
OPT = ["order_id", "category", "business_type", "style", "size", "fit_note", "pincode", "city", "warehouse", "courier",
       "payment", "customer_id", "customer_type", "return_reason", "order_value"]
DRILL = ["style", "business_type", "size", "city", "pincode", "customer_type", "payment", "warehouse"]
MATURE, MIN_BASE = 21, 14


def day(s):
    try:
        return date.fromisoformat((s or "").strip()[:10])
    except ValueError:
        return None


def load(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        miss = [c for c in NEED if c not in (rd.fieldnames or [])]
        if miss:
            sys.exit(f"Missing column(s) {miss}. The file has {rd.fieldnames}.")
        out = []
        for r in rd:
            o = {c: (r.get(c) or "").strip() for c in NEED + OPT}
            o["od"], o["rd"] = day(o["order_date"]), day(o["return_date"])
            if not o["od"] or not o["brand"]:
                continue
            o["ret"] = o["returned"].lower() in ("1", "true", "yes", "y", "returned")
            o["early"] = o["ret"] and (o["rd"] is None or (o["rd"] - o["od"]).days <= WINDOW)
            o["value"] = float(o["order_value"] or 0)
            out.append(o)
    return out


def pct(a, b):
    return round(100 * a / b, 2) if b else None


def nr(g):
    return len(g), sum(o["early"] for o in g)


def test(rec, base):
    n1, r1 = nr(rec); n0, r0 = nr(base)
    lift = (r1 / n1) / (r0 / n0) if n1 and n0 and r0 else 0
    return dict(n=n1, r=r1, rate=pct(r1, n1), usual=pct(r0, n0), z=round(z(r1, n1, r0, n0), 2), lift=round(lift, 2),
                extra=round(r1 - n1 * r0 / n0, 1) if n0 else 0)


def is_spike(t, zmin=3):
    return t["z"] >= zmin and t["r"] >= 15 and t["lift"] >= 1.3


def episodes(by_day, first, cutoff, zmin=3):
    """Walk through every day as if it were today and log each spike."""
    out, bad, cur = [], set(), None
    c = first + timedelta(days=MIN_BASE + RECENT - 1)
    while c <= cutoff:
        rdays = [c - timedelta(days=i) for i in range(RECENT)]
        bdays = [c - timedelta(days=RECENT + i) for i in range(BASE)]
        bdays = [x for x in bdays if x >= first and x not in bad]
        if len(bdays) >= MIN_BASE:
            t = test([o for x in rdays for o in by_day[x]], [o for x in bdays for o in by_day[x]])
            if is_spike(t, zmin):
                if cur and (c - cur["last"]).days <= 2:
                    cur["last"] = c; cur["days"] |= set(rdays)
                    if t["z"] > cur["peak"]["z"]:
                        cur["peak"], cur["at"], cur["base"] = t, c, bdays
                else:
                    cur = dict(first=c, last=c, days=set(rdays), peak=t, at=c, base=bdays); out.append(cur)
                bad |= set(rdays)
        c += timedelta(days=1)
    return out


FIX = {
    "size_chart": ("Size chart is wrong on {style}", "Correct the size chart for {style} and add a “{hint}” note on the product page.",
                   "Pause ads on {style} and show the note today, before the chart is fixed.", "Brand + category manager"),
    "catalog": ("Photos or description do not match {style}", "Re-shoot {style} against the real product and approve the photos before relisting.",
                "Hide the misleading photos and add the true colour and fabric in the description.", "Brand catalogue lead"),
    "quality": ("Quality problem in {style}", "Trace the batch of {style}, inspect the stock and send back the bad pieces.",
                "Hold dispatch of {style} until a sample passes a quality check.", "Brand quality lead"),
    "wrong_item": ("Wrong item packed at {warehouse}", "Scan and photograph every parcel at packing in {warehouse}.",
                   "Double-check every order from {warehouse} this week.", "Warehouse operations"),
    "unclear": ("No single cause found yet", "Read the return comments and call 10 customers before asking the brand for a fix.",
                "Keep watching daily.", "Returns analyst"),
}


def root_cause(rec, base):
    n1, n0 = len(rec), len(base)
    whole = test(rec, base)
    total = max(whole["extra"], 1)
    drill = {}
    for k in DRILL:
        a, b = defaultdict(list), defaultdict(list)
        for o in rec: a[o[k]].append(o)
        for o in base: b[o[k]].append(o)
        vals = []
        for v in a:
            if not v or len(b[v]) < 40 or len(a[v]) < 10:
                continue
            t = test(a[v], b[v])
            vals.append(dict(v=v, n=t["n"], r=t["r"], rate=t["rate"], usual=t["usual"], z=t["z"],
                             share=max(0, min(100, round(100 * t["extra"] / total)))))
            # stands out = holds half the problem AND far more than its share of orders
            vals[-1]["hot"] = t["z"] >= 3.5 and vals[-1]["share"] >= 50 and vals[-1]["share"] >= 150 * t["n"] / n1
        if len(vals) > 1:
            drill[k] = sorted(vals, key=lambda x: -x["share"])[:5]
    c1, c0 = (Counter(o["return_reason"] or "unknown" for o in g if o["early"]) for g in (rec, base))
    reasons = sorted((dict(reason=r, now=pct(c1[r], n1), usual=pct(c0[r], n0)) for r in set(c1) | set(c0)),
                     key=lambda x: x["usual"] - x["now"])
    top = reasons[0]["reason"] if reasons else "unknown"

    # Proof: one style (or warehouse) holds at least half of the extra returns, and without it the brand is no longer a spike.
    def without(k):
        if k not in drill:
            return None
        v = max(drill[k], key=lambda x: x["z"])["v"]
        t = test([o for o in rec if o[k] != v], [o for o in base if o[k] != v])
        mine = next(x for x in drill[k] if x["v"] == v)
        return dict(dim=k, value=v, z=t["z"], rate=t["rate"], usual=t["usual"], share=mine["share"],
                    proven=not is_spike(t) and mine["share"] >= 50 and mine["z"] >= 3.5)
    ws, ww = without("style"), without("warehouse")
    kind = "unclear"
    if ws and ws["proven"]:
        # The reason must have jumped inside that style too. Otherwise a chance blip gets a confident-sounding cause.
        a, b = ([o for o in g if o["style"] == ws["value"]] for g in (rec, base))
        cnt = lambda g, r: sum(o["early"] and (o["return_reason"] or "unknown") == r for o in g)
        rz = {r: z(cnt(a, r), len(a), cnt(b, r), len(b)) for r in {o["return_reason"] or "unknown" for o in a if o["early"]}}
        top = max(rz, key=rz.get)
        ws["reason"], ws["reason_z"] = top, round(rz[top], 1)
        ws["proven"] = rz[top] >= 3.5 and cnt(a, top) >= 8
    if ws and ws["proven"]:
        kind = {"size_fit": "size_chart", "not_as_shown": "catalog", "quality": "quality", "damaged": "quality"}.get(top, "unclear")
    elif ww and ww["proven"] and top == "wrong_item":
        kind = "wrong_item"
    fits = Counter(o["fit_note"] for o in rec if o["early"] and o["fit_note"] and ws and o["style"] == ws["value"])
    hint = "size up" if fits["too_small"] >= fits["too_large"] else "size down"
    f = [x.format(style=ws["value"] if ws else "", warehouse=ww["value"] if ww else "", hint=hint) for x in FIX[kind]]
    return dict(kind=kind, cause=f[0], structural=f[1], interim=f[2], owner=f[3], reasons=reasons[:5], drill=drill,
                proof=ww if kind == "wrong_item" else ws, fit=dict(fits))


def serials(rows):
    c = defaultdict(list)
    for o in rows:
        if o["customer_id"]:
            c[o["customer_id"]].append(o)
    out = []
    for k, g in c.items():
        r = [o for o in g if o["ret"]]
        if len(r) >= 6 and len(r) / len(g) >= .75:
            b = Counter(o["brand"] for o in r).most_common(1)[0]
            out.append(dict(id=k, orders=len(g), returns=len(r), pct=pct(len(r), len(g)), brand=b[0], brand_n=b[1],
                            value=round(sum(o["value"] for o in r))))
    ids = {x["id"] for x in out}
    allr, mine = Counter(), Counter()
    for o in rows:
        if o["ret"]:
            allr[o["brand"]] += 1; mine[o["brand"]] += o["customer_id"] in ids
    brands = sorted((dict(brand=b, returns=allr[b], serial=mine[b], pct=pct(mine[b], allr[b])) for b in allr), key=lambda x: -x["pct"])
    out.sort(key=lambda x: -x["returns"])
    return dict(count=len(out), returns=sum(x["returns"] for x in out), value=sum(x["value"] for x in out), top=out[:10], brands=brands[:5])


def analyse(rows, actions):
    first, last = min(o["od"] for o in rows), max(o["od"] for o in rows)
    cutoff = last - timedelta(days=WINDOW)
    brands = sorted({o["brand"] for o in rows})
    cat = {o["brand"]: o["category"] for o in rows}
    bd = {b: defaultdict(list) for b in brands}
    for o in rows:
        if o["od"] <= cutoff:
            bd[o["brand"]][o["od"]].append(o)

    log = []
    for b in brands:
        eps = episodes(bd[b], first, cutoff)
        for e in eps:
            e["level"] = "brand"
        for st in sorted({o["style"] for g in bd[b].values() for o in g if o["style"]}):
            sd = defaultdict(list, {x: [o for o in g if o["style"] == st] for x, g in bd[b].items()})
            for e in episodes(sd, first, cutoff, 3.5):
                if not any(e["days"] & q["days"] for q in eps):      # already caught at brand level
                    e["level"] = "style"; e["style"] = st; eps.append(e)
        for e in sorted(eps, key=lambda e: e["first"]):
            rec = [o for x in e["days"] for o in bd[b][x]]
            base = [o for x in e["base"] for o in bd[b][x]]
            t = e["peak"]
            known = e["first"] + timedelta(days=WINDOW)
            nxt = (known.replace(day=28) + timedelta(days=4)).replace(day=1)
            log.append(dict(brand=b, category=cat[b], start=str(min(e["days"])), end=str(max(e["days"])), flagged=str(known),
                            earlier=(nxt - known).days, live=e["last"] >= cutoff, rate=t["rate"], usual=t["usual"], z=t["z"], lift=t["lift"],
                            orders=t["n"], returns=t["r"], extra=max(0, round(test(rec, base)["extra"])), level=e["level"], style=e.get("style"), **root_cause(rec, base)))
    log.sort(key=lambda x: (not x["live"], -x["extra"]))
    count = Counter(e["brand"] for e in log)
    for e in log:
        e["repeat"] = e["kind"] != "unclear" and sum(q["brand"] == e["brand"] and q["cause"] == e["cause"] for q in log) > 1
    spike_days = defaultdict(set)
    for e in log:
        x = day(e["start"])
        while x <= day(e["end"]):
            spike_days[e["brand"]].add(x); x += timedelta(days=1)

    # Phase 1: baseline, brand x business type, against platform and category
    old = [o for o in rows if o["od"] <= last - timedelta(days=MATURE)]
    share = lambda g: pct(sum(o["ret"] for o in g), len(g))
    platform = share(old)
    bycat = defaultdict(list); bybt = defaultdict(list)
    for o in old:
        bycat[o["category"]].append(o); bybt[(o["brand"], o["business_type"])].append(o)
    bts = sorted({o["business_type"] for o in rows if o["business_type"]})
    baseline = []
    r3 = [cutoff - timedelta(days=i) for i in range(RECENT)]
    b28 = [cutoff - timedelta(days=RECENT + i) for i in range(BASE)]
    for b in brands:
        def now(f):
            return test([o for x in r3 for o in bd[b][x] if f(o)], [o for x in b28 if x not in spike_days[b] for o in bd[b][x] if f(o)])
        mine = [o for o in old if o["brand"] == b]
        t = now(lambda o: True)
        baseline.append(dict(brand=b, category=cat[b], pct=share(mine), cat_pct=share(bycat[cat[b]]), now=t["rate"], usual=t["usual"], z=t["z"],
                             status="alert" if is_spike(t) else "watch" if t["z"] >= 2 else "normal", spikes=count[b],
                             bt=[dict(bt=k, pct=share(bybt[(b, k)]), **{q: v for q, v in now(lambda o: o["business_type"] == k).items() if q in ("rate", "usual", "z", "r", "lift")}) for k in bts]))
        for q in baseline[-1]["bt"]:
            q["flag"] = is_spike(q)
    baseline.sort(key=lambda x: -x["z"])

    # daily grid: each brand's early return % against its own usual
    days = [cutoff - timedelta(days=i) for i in range(55, -1, -1)]
    days = [x for x in days if x >= first]
    grid = []
    for x in baseline:
        b = x["brand"]
        calm = [o for q, g in bd[b].items() if q not in spike_days[b] for o in g]
        u = pct(sum(o["early"] for o in calm), len(calm))
        grid.append(dict(brand=b, usual=u, v=[pct(*reversed(nr(bd[b][q]))) for q in days], s=[q in spike_days[b] for q in days]))

    # Warehouse problems hit many brands, so they must not go into a brand's evidence pack
    ops = []
    for w in sorted({o["warehouse"] for o in rows if o["warehouse"]}):
        a = [o for b in brands for x in r3 for o in bd[b][x] if o["warehouse"] == w]
        c = [o for b in brands for x in b28 for o in bd[b][x] if o["warehouse"] == w]
        wi = lambda g: sum(o["early"] and o["return_reason"] == "wrong_item" for o in g)
        zz = z(wi(a), len(a), wi(c), len(c))
        if zz >= 3 and wi(a) >= 10:
            ops.append(dict(warehouse=w, now=pct(wi(a), len(a)), usual=pct(wi(c), len(c)), z=round(zz, 1), n=wi(a),
                            brands=len({o["brand"] for o in a if o["early"] and o["return_reason"] == "wrong_item"})))

    # Phase 3: before vs after each fix, next to similar brands over the same days
    impact = []
    for a in actions:
        fd, b = day(a.get("fix_date")), a["brand"]
        if not fd or b not in bd:
            continue
        ep = [e for e in log if e["brand"] == b and day(e["start"]) < fd and e["kind"] != "unclear"]
        if not ep:
            continue
        e = max(ep, key=lambda e: e["start"])
        sd = [x for x in bd[b] if day(e["start"]) <= x <= day(e["end"]) and x < fd]
        ad = [x for x in bd[b] if x >= fd]
        peers = [q for q in brands if q != b and cat[q] == cat[b]]
        rate = lambda bs, ds: pct(sum(o["early"] for q in bs for x in ds for o in bd[q][x]), sum(len(bd[q][x]) for q in bs for x in ds))
        back = [e2 for e2 in log if e2["brand"] == b and e2["cause"] == e["cause"] and day(e2["start"]) >= fd]
        ser = sorted(x for x in bd[b])
        roll = [rate([b], ser[max(0, i - 2):i + 1]) for i in range(len(ser))]
        before, after = rate([b], sd), rate([b], ad)
        impact.append(dict(brand=b, issue=a["issue"], fix=a["agreed_fix"], fix_date=str(fd), usual=e["usual"], before=before, after=after,
                           after_days=len(ad), peer_before=rate(peers, sd), peer_after=rate(peers, ad), peers=peers,
                           back=[dict(start=q["start"], end=q["end"], rate=q["rate"]) for q in back],
                           held=not back, days=[str(x) for x in ser], roll=roll,
                           saved=0 if back else max(0, round(((before - after) - (rate(peers, sd) - rate(peers, ad) if peers else 0)) / 100 * sum(len(bd[b][x]) for x in ad)))))
    return dict(first=str(first), last=str(last), cutoff=str(cutoff), orders=len(rows), platform=platform, brands=len(brands), log=log,
                baseline=baseline, grid=dict(days=[str(x) for x in days], rows=grid), ops=ops, serial=serials(rows), actions=actions,
                impact=impact, repeat=sorted({e["brand"] for e in log if e["repeat"]}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file"); ap.add_argument("--actions"); ap.add_argument("--demo", action="store_true"); ap.add_argument("--out")
    a = ap.parse_args()
    if a.demo:
        a.file = os.path.join(HERE, "demo", "demo_orders_FAKE.csv"); a.actions = os.path.join(HERE, "demo", "brand_actions_FAKE.csv")
    if not a.file:
        ap.error("give --file orders.csv or --demo")
    out = a.out or os.path.join(HERE, *(["docs", "brand-returns.html"] if a.demo else ["workspaces", "brands", "brand_returns.html"]))
    acts = list(csv.DictReader(open(a.actions, encoding="utf-8-sig"))) if a.actions else []
    res = analyse(load(a.file), acts)
    res["demo"] = a.demo; res["updated"] = datetime.now(IST).strftime("%d %b %Y, %H:%M IST")
    print(f"{res['orders']:,} orders, platform return {res['platform']}%")
    for e in res["log"]:
        print(f"  {'LIVE' if e['live'] else 'past'} {e['brand']} {e['start']}..{e['end']} flagged {e['flagged']} {e['rate']}% vs {e['usual']}% z={e['z']} extra={e['extra']} -> {e['cause']} | proof {e['proof']}")
    print("  warehouse:", res["ops"]); print("  serial:", res["serial"]["count"], res["serial"]["brands"][:2])
    for i in res["impact"]:
        print("  impact", {k: i[k] for k in ("brand", "usual", "before", "after", "peer_before", "peer_after", "held", "back", "saved")})
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    page = open(os.path.join(HERE, "brand_template.html"), encoding="utf-8").read()
    open(out, "w", encoding="utf-8").write(page.replace("__DATA__", json.dumps(res, ensure_ascii=False).replace("</", "<\\/")))
    print("wrote", out)


if __name__ == "__main__":
    main()
