"""Brand Returns Desk: baseline -> daily spike log -> root cause per brand -> action tracker -> before/after.

Usage:
  python brand_desk.py --live [--telegram]                       # FAKE daily feed up to yesterday -> docs/brand-returns.html
  python brand_desk.py --file orders.csv [--actions actions.csv] # -> workspaces/brands/brand_returns.html

Definitions (also printed on the page):
  Return %        share of orders returned, counting only orders at least 21 days old so late returns are in.
  Early return %  share returned within 2 days, counting only orders at least 2 days old. Used for daily spikes.
  Spike           last 3 order days vs the brand's 28 days before (its own earlier spike days left out):
                  z >= 3, at least 15 early returns, at least 1.3x usual. Checked for every past day too.
                  Each style is checked as well, with a stricter z >= 3.5 because there are more of them. A problem
                  in one style can be too diluted to show at brand level.
  Abuse checks    (for review only, never auto-blocking)
    Serial returner     at least 6 returns and at least 75% of orders returned
    Account ring        at least 4 accounts at one address, at least 8 returns and at least 60% returned, last 60 days
    COD refuser         at least 4 cash orders refused at the door and at least 50% of their cash orders
    Wrong-item seller   wrong-item returns at least 2x other sellers, z >= 4, at least 10, last 28 days
"""
import argparse, csv, json, os, sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from returns_radar import z, WINDOW, RECENT, BASE

HERE = os.path.dirname(os.path.abspath(__file__))
IST = timezone(timedelta(hours=5, minutes=30))
NEED = ["order_date", "brand", "returned", "return_date"]
OPT = ["order_id", "category", "business_type", "style", "size", "fit_note", "pincode", "city", "warehouse", "courier",
       "payment", "customer_id", "customer_type", "return_reason", "order_value", "seller", "address_id", "cod_refused"]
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
        return clean(rd)


def clean(raw):
    out = []
    for r in raw:
        o = {c: (r.get(c) or "").strip() for c in NEED + OPT}
        o["od"], o["rd"] = day(o["order_date"]), day(o["return_date"])
        if not o["od"] or not o["brand"]:
            continue
        o["ret"] = o["returned"].lower() in ("1", "true", "yes", "y", "returned")
        o["early"] = o["ret"] and (o["rd"] is None or (o["rd"] - o["od"]).days <= WINDOW)
        o["value"] = float(o["order_value"] or 0)
        o["refused"] = o["cod_refused"].lower() in ("1", "true", "yes", "y")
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


def serials(rows, skip):
    c = defaultdict(list)
    for o in rows:
        if o["customer_id"] and o["customer_id"] not in skip:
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
    return dict(count=len(out), returns=sum(x["returns"] for x in out), value=sum(x["value"] for x in out), top=out[:8], brands=brands[:5])


def rings(rows, last, days=60):
    """Several accounts at one address that send nearly everything back. Many accounts alone is fine: that is a hostel."""
    g = defaultdict(list)
    for o in rows:
        if o["address_id"] and o["od"] > last - timedelta(days=days):
            g[o["address_id"]].append(o)
    out, busy = [], 0
    for a, x in g.items():
        acc = {o["customer_id"] for o in x}
        if len(acc) < 4:
            continue
        r = [o for o in x if o["ret"]]
        if len(r) < 8 or len(r) / len(x) < .6:
            busy += 1; continue
        st, rs = Counter(o["style"] for o in r).most_common(1)[0], Counter(o["return_reason"] for o in r).most_common(1)[0]
        out.append(dict(address=a, city=x[0]["city"], pincode=x[0]["pincode"], accounts=len(acc), ids=sorted(acc), orders=len(x), returns=len(r),
                        pct=pct(len(r), len(x)), style=st[0], style_n=st[1], reason=rs[0], reason_n=rs[1], value=round(sum(o["value"] for o in r)),
                        first=str(min(o["od"] for o in x)), last=str(max(o["od"] for o in x))))
    return dict(found=sorted(out, key=lambda x: -x["value"]), cleared=busy)


def refusers(rows):
    g = defaultdict(list); cod = [o for o in rows if o["payment"].upper() == "COD"]
    for o in cod:
        if o["customer_id"]:
            g[o["customer_id"]].append(o)
    out = []
    for k, x in g.items():
        r = [o for o in x if o["refused"]]
        if len(r) >= 4 and len(r) / len(x) >= .5:
            out.append(dict(id=k, orders=len(x), refused=len(r), pct=pct(len(r), len(x)), value=round(sum(o["value"] for o in r))))
    out.sort(key=lambda x: -x["refused"])
    return dict(count=len(out), refused=sum(x["refused"] for x in out), value=sum(x["value"] for x in out), top=out[:8],
                normal=pct(sum(o["refused"] for o in cod), len(cod)))


def bad_sellers(rows, last, days=28):
    """Orders from a warehouse in trouble that week are left out, or its sellers would take the blame."""
    x = [o for o in rows if o["seller"] and o["business_type"] != "Wholesale" and last - timedelta(days=days) < o["od"] <= last - timedelta(days=WINDOW)]
    wi = lambda o: o["ret"] and o["return_reason"] == "wrong_item"
    cell, tot = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
    for o in rows:
        k = (o["warehouse"], o["od"]); cell[k][0] += 1; cell[k][1] += wi(o); tot[o["warehouse"]][0] += 1; tot[o["warehouse"]][1] += wi(o)
    def trouble(o):
        n = r = 0
        for i in (-1, 0, 1):
            c = cell.get((o["warehouse"], o["od"] + timedelta(days=i)), (0, 0)); n += c[0]; r += c[1]
        tn, tr = tot[o["warehouse"]]
        return z(r, n, tr - r, tn - n) >= 4
    memo = {}
    x = [o for o in x if not memo.setdefault((o["warehouse"], o["od"]), trouble(o))]
    g = defaultdict(lambda: [0, 0])
    for o in x:
        g[o["seller"]][0] += 1; g[o["seller"]][1] += wi(o)
    N, R = sum(v[0] for v in g.values()), sum(v[1] for v in g.values()); out = []
    for k, (n, r) in g.items():
        rest = (R - r) / max(1, N - n); zz = z(r, n, R - r, N - n)
        out.append(dict(seller=k, orders=n, wrong=r, rate=pct(r, n), others=round(100 * rest, 2), z=round(zz, 1), flag=zz >= 4 and r >= 10 and r / n >= 2 * rest))
    return sorted(out, key=lambda x: -x["z"])[:6]


def drill(rows, cutoff, spike_days, days=7):
    """Brand -> style -> reason, size, city, pincode. Last 7 order days against the 28 before."""
    lo, b0 = cutoff - timedelta(days=days), cutoff - timedelta(days=days + BASE)
    A, Bs = defaultdict(lambda: [0, 0, 0, 0]), {}
    for o in rows:
        if not b0 < o["od"] <= cutoff:
            continue
        i = 0 if o["od"] > lo else 2
        if i == 2 and o["od"] in spike_days[o["brand"]]:
            continue
        keys = [(o["brand"],), (o["brand"], o["style"])] + [(o["brand"], o["style"], k, o[k]) for k in ("size", "city", "pincode") if o[k]]
        for k in keys:
            A[k][i] += 1; A[k][i + 1] += o["early"]
        if o["early"]:
            A[(o["brand"], o["style"], "reason", o["return_reason"] or "unknown")][i + 1] += 1
    def cell(k, n1=None, n0=None):
        a = A[k]; n1, n0 = n1 or a[0], n0 or a[2]
        return dict(v=k[-1], n=n1, r=a[1], rate=pct(a[1], n1), usual=pct(a[3], n0), z=round(z(a[1], n1, a[3], n0), 1))
    out = []
    for (b,) in [k for k in A if len(k) == 1]:
        st = []
        for k in [k for k in A if len(k) == 2 and k[0] == b]:
            c = cell(k); c["d"] = {}
            for dim in ("reason", "size", "city", "pincode"):
                v = [cell(q, *((A[k][0], A[k][2]) if dim == "reason" else ())) for q in A if len(q) == 4 and q[:2] == k and q[2] == dim]
                c["d"][dim] = sorted((x for x in v if x["n"]), key=lambda x: -(x["r"] - x["n"] * (x["usual"] or 0) / 100))[:6]
            st.append(c)
        out.append(dict(**cell((b,)), styles=sorted(st, key=lambda x: -x["z"])))
    return sorted(out, key=lambda x: -x["z"])


def analyse(rows, actions):
    everything, rows = rows, [o for o in rows if not o["refused"]]      # refused at the door is not a return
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
    days = [cutoff - timedelta(days=i) for i in range(59, -1, -1)]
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

    # Phase 3: daily counts, so the page can work out before/after for any fix date typed into the tracker
    alld = [first + timedelta(days=i) for i in range((cutoff - first).days + 1)]
    daily = {b: [[len(bd[b][x]) for x in alld], [sum(o["early"] for o in bd[b][x]) for x in alld]] for b in brands}
    ring = rings(rows, last)
    inring = {c for r in ring["found"] for c in r["ids"]}
    for r in ring["found"]:
        r.pop("ids")
    # Movers: brands and styles furthest from their own usual level over the last 3 order days
    mv = [dict(brand=b["brand"], style=None, now=b["now"], usual=b["usual"], z=b["z"]) for b in baseline]
    for b in brands:
        for s_ in sorted({o["style"] for x in r3 for o in bd[b][x] if o["style"]}):
            t = test([o for x in r3 for o in bd[b][x] if o["style"] == s_], [o for x in b28 if x not in spike_days[b] for o in bd[b][x] if o["style"] == s_])
            if t["n"] >= 30 and t["usual"] is not None:
                mv.append(dict(brand=b, style=s_, now=t["rate"], usual=t["usual"], z=t["z"]))
    movers = dict(up=sorted((m for m in mv if m["z"] > 0), key=lambda m: -m["z"])[:6], down=sorted((m for m in mv if m["z"] < 0), key=lambda m: m["z"])[:6])
    return dict(first=str(first), last=str(last), cutoff=str(cutoff), orders=len(rows), platform=platform, brands=len(brands), log=log,
                baseline=baseline, grid=dict(days=[str(x) for x in days], rows=grid), ops=ops, serial=serials(rows, inring), actions=actions,
                rings=ring, refusers=refusers(everything), sellers=bad_sellers(rows, last), movers=movers, tree=drill(rows, cutoff, spike_days),
                daily=dict(days=[str(x) for x in alld], b=daily), cat=cat, today=str(last + timedelta(days=1)), repeat=sorted({e["brand"] for e in log if e["repeat"]}))


def overdue(res):
    return [a for a in res["actions"] if a.get("status") not in ("Done", "Dropped") and a.get("due_date") and a["due_date"] < res["today"]]


def brief(res):
    """The morning summary: same words on the page and on Telegram."""
    f = lambda s: f"{day(s).day} {day(s):%b}"
    live = [e for e in res["log"] if e["live"]]
    new = [e for e in live if e["flagged"] == res["last"]]
    out = []
    for e in live:
        why = e["cause"] + "." if e["kind"] != "unclear" else "No clear cause, so it may be chance. Check before calling the brand."
        out.append(("alert" if e["kind"] != "unclear" else "watch", f"{'NEW: ' if e in new else ''}{e['style'] or e['brand']} returns are at {e['rate']:.1f}% (usually {e['usual']:.1f}%). {why}"))
    if not live:
        out.append(("ok", "No brand is in a return spike today."))
    for o in res["ops"]:
        out.append(("alert", f"{o['warehouse']} is sending wrong items: {o['now']:.1f} per 100 orders, usually {o['usual']:.1f}."))
    for a in overdue(res):
        out.append(("watch", f"Overdue fix: {a['brand']}, {a['issue']}. Was due {f(a['due_date'])}, owner {a['owner']}."))
    shown = {e["brand"] for e in live}
    up = [m for m in res["movers"]["up"] if m["z"] >= 2 and m["brand"] not in shown][:2]
    for m in up:
        out.append(("watch", f"Rising: {m['style'] or m['brand']} at {m['now']:.1f}% (usually {m['usual']:.1f}%). Not a spike, may be chance."))
    bad = [x["seller"] for x in res["sellers"] if x["flag"]]
    ab = [f"{len(res['rings']['found'])} account ring{'s' if len(res['rings']['found']) > 1 else ''}" if res["rings"]["found"] else "", f"{res['refusers']['count']} repeat COD refusers" if res["refusers"]["count"] else "",
          f"wrong items from {', '.join(bad)}" if bad else ""]
    if any(ab):
        out.append(("watch", "To review: " + ", ".join(x for x in ab if x) + "."))
    return out


def telegram_text(res):
    icon = {"alert": "\U0001F534", "watch": "\U0001F7E1", "ok": "\U0001F7E2"}
    d = day(res["last"])
    return (f"Brand Returns Desk, {d.day} {d:%b %Y}\nDEMO: made-up orders, not Myntra data\n\n" + "\n".join(f"{icon[k]} {t}" for k, t in res["brief"])
            + "\n\nhttps://lavanyhub.github.io/myntra-cx-radar/brand-returns.html")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file"); ap.add_argument("--actions"); ap.add_argument("--out")
    ap.add_argument("--live", action="store_true", help="use the FAKE daily feed, up to yesterday")
    ap.add_argument("--end", help="last day of the fake feed, YYYY-MM-DD")
    ap.add_argument("--telegram", action="store_true", help="send the daily summary")
    a = ap.parse_args()
    if a.live:
        sys.path.insert(0, os.path.join(HERE, "demo"))
        import live_feed
        end = day(a.end) or datetime.now(IST).date() - timedelta(days=1)
        rows, acts = clean(live_feed.orders(end)), live_feed.actions(end)
    elif a.file:
        rows, acts = load(a.file), list(csv.DictReader(open(a.actions, encoding="utf-8-sig"))) if a.actions else []
    else:
        ap.error("give --file orders.csv or --live")
    out = a.out or os.path.join(HERE, *(["docs", "brand-returns.html"] if a.live else ["workspaces", "brands", "brand_returns.html"]))
    res = analyse(rows, acts)
    res["demo"] = a.live; res["updated"] = datetime.now(IST).strftime("%d %b %Y, %H:%M IST"); res["brief"] = brief(res)
    print(f"{res['orders']:,} orders to {res['last']}, platform return {res['platform']}%")
    for e in res["log"]:
        print(f"  {'LIVE' if e['live'] else 'past'} {e['brand']} {e['start']}..{e['end']} {e['rate']}% vs {e['usual']}% z={e['z']} -> {e['cause']}")
    print("  rings", [(r["address"], r["accounts"], r["returns"], r["pct"]) for r in res["rings"]["found"]], "cleared", res["rings"]["cleared"])
    print("  COD refusers", res["refusers"]["count"], " serial", res["serial"]["count"], " sellers", [(x["seller"], x["rate"], x["others"], x["z"]) for x in res["sellers"] if x["flag"]])
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    page = open(os.path.join(HERE, "brand_template.html"), encoding="utf-8").read()
    open(out, "w", encoding="utf-8").write(page.replace("__DATA__", json.dumps(res, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")))
    print("wrote", out, f"({os.path.getsize(out) // 1024} KB)")
    text = telegram_text(res)
    if a.telegram:
        import helpers
        try:
            print("telegram", "sent" if helpers.send_telegram(text) else "not sent (no secrets)")
        except Exception as e:
            print("telegram error:", type(e).__name__)
    else:
        print("\n" + text)


if __name__ == "__main__":
    main()
