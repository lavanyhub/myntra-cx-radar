"""FAKE shipment logs for the Delivery Radar demo. Not Myntra data.

One row per order with its scan times, delivery GPS, first-attempt call log and
seller cancellation. Couriers, sellers and agents are invented. Four problems are
planted so we can check that the radar finds them:

  1. Stuck parcels: HUB-Lucknow stops sending parcels out from 29 Dec 14:00.
  2. False "delivered": Swiftora agents SW-PUN-03 and SW-PUN-07 mark parcels
     delivered far from the address from 15 Dec, and many of those customers
     later say they never got it.
  3. Fake "customer not reachable": NorthLine agents NL-DEL-04 and NL-DEL-09 mark
     many first attempts "not reachable" without calling, from 12 Dec.
  4. Seller cancellations: Urban Loom and Kavya Ethnic cancel many orders for
     "out of stock" in the last 10 days (sale period).

Run:  python demo/generate_shipments.py      -> demo/shipments_FAKE.csv
"""
import csv, math, os, random
from datetime import datetime, timedelta

random.seed(42)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "shipments_FAKE.csv")

START = datetime(2026, 12, 1)
END = datetime(2026, 12, 31, 18, 0)          # "now" for the demo
DAYS = (END - START).days + 1
PER_DAY = 2600

COURIERS = [("NorthLine", .40, 1.0), ("Swiftora", .30, 1.0), ("Kargo One", .20, 1.15), ("Delvio", .10, 1.05)]
CITIES = {  # city: (share, line-haul hours from the warehouse)
    "Mumbai": (.15, 14), "Delhi": (.15, 20), "Bengaluru": (.13, 10), "Pune": (.08, 16), "Hyderabad": (.08, 18),
    "Kolkata": (.07, 34), "Jaipur": (.06, 26), "Lucknow": (.07, 30), "Nagpur": (.04, 24), "Indore": (.05, 24),
    "Chandigarh": (.06, 28), "Kochi": (.06, 22)}
SELLERS = ["Northwind Denim", "Urban Loom", "Kavya Ethnic", "Stridewell", "Mira & Co", "Basecamp Active", "Indigo Thread",
           "Saanjh", "Peakform", "Little Lark", "Velvet Row", "Coastline", "Aarna Jewels", "Doru Footwear", "Kinfolk Basics",
           "Monsoon Edit", "Ironleaf", "Halo Beauty", "Tilt Studio", "Rangrez", "Brightside Kids", "Oakmere", "Nila", "Pulse Sport",
           "Fable Knits", "Ember & Ash", "Loom Theory", "Sitara", "Grey Atlas", "Juniper Lane"]
CATS = {"Women ethnic": 1499, "Men casual": 1199, "Footwear": 1899, "Women western": 1399, "Sportswear": 1599,
        "Kids": 899, "Beauty": 699, "Accessories": 999}
SELLER_CAT = {s: random.choice(list(CATS)) for s in SELLERS}
SELLER_W = [random.uniform(.5, 2) for _ in SELLERS]
for s in ("Urban Loom", "Kavya Ethnic"):
    SELLER_CAT[s] = "Women ethnic"; SELLER_W[SELLERS.index(s)] = 2.2

def pick(items, weights):
    return random.choices(items, weights=weights)[0]

def lognorm(mean_h, spread=.45):
    mu = math.log(mean_h) - spread ** 2 / 2
    return random.lognormvariate(mu, spread)

AGENTS = {}
for c, *_ in COURIERS:
    for city in CITIES:
        n = random.randint(10, 14)
        code = {"NorthLine": "NL", "Swiftora": "SW", "Kargo One": "KO", "Delvio": "DV"}[c]
        AGENTS[(c, city)] = [f"{code}-{city[:3].upper()}-{i:02d}" for i in range(1, n + 1)]
for a in ("SW-PUN-03", "SW-PUN-07"):
    assert a in AGENTS[("Swiftora", "Pune")]
for a in ("NL-DEL-04", "NL-DEL-09"):
    assert a in AGENTS[("NorthLine", "Delhi")]

BAD_GPS = {"SW-PUN-03", "SW-PUN-07"}
BAD_CALL = {"NL-DEL-04", "NL-DEL-09"}
BAD_SELLERS = {"Urban Loom": .15, "Kavya Ethnic": .12}
STUCK_HUB, STUCK_FROM = "HUB-Lucknow", datetime(2026, 12, 29, 14, 0)

FIELDS = ["order_id", "order_time", "order_value", "seller", "category", "city", "dest_hub", "courier", "agent",
          "packed_time", "picked_time", "hub_in_time", "out_for_delivery_time", "delivered_time",
          "first_attempt", "call_logged", "call_seconds", "customer_reply", "delivered_gps_m",
          "claim_not_received", "cancelled_by", "cancel_reason", "status"]

def fmt(t):
    return t.strftime("%Y-%m-%d %H:%M") if t else ""

rows = []
oid = 500000
for d in range(DAYS):
    day = START + timedelta(days=d)
    sale = day >= datetime(2026, 12, 22)
    n = int(PER_DAY * (1.35 if sale else 1) * random.uniform(.9, 1.1))
    for _ in range(n):
        t0 = day + timedelta(minutes=random.randint(0, 24 * 60 - 1))
        if t0 > END - timedelta(hours=1):
            continue
        oid += 1
        seller = pick(SELLERS, SELLER_W); cat = SELLER_CAT[seller]
        value = max(249, round(random.lognormvariate(math.log(CATS[cat]), .45) / 10) * 10)
        city = pick(list(CITIES), [v[0] for v in CITIES.values()])
        cname, _, slow = pick(COURIERS, [c[1] for c in COURIERS])
        hub = "HUB-" + city
        r = dict(order_id=f"ORD{oid}", order_time=fmt(t0), order_value=value, seller=seller, category=cat, city=city,
                 dest_hub=hub, courier=cname, agent="", first_attempt="", call_logged="", call_seconds="",
                 customer_reply="", delivered_gps_m="", claim_not_received=0, cancelled_by="", cancel_reason="")
        # seller cancellation happens before packing
        p_cancel = .025
        if seller in BAD_SELLERS and day >= datetime(2026, 12, 21):
            p_cancel = BAD_SELLERS[seller]
        if random.random() < p_cancel:
            r.update(cancelled_by="seller", cancel_reason="out of stock", status="cancelled_by_seller")
            rows.append(r); continue
        if random.random() < .035:
            r.update(cancelled_by="customer", cancel_reason="changed mind", status="cancelled_by_customer")
            rows.append(r); continue
        packed = t0 + timedelta(hours=lognorm(5))
        picked = packed + timedelta(hours=lognorm(4))
        hub_in = picked + timedelta(hours=lognorm(CITIES[city][1] * slow, .3))
        stay = lognorm(9 * slow, .4)
        if random.random() < .008:                         # normal random delays
            stay += random.uniform(24, 60)
        if hub == STUCK_HUB and hub_in >= STUCK_FROM and random.random() < .75:
            stay += 200                                    # the planted hub problem
        ofd = hub_in + timedelta(hours=stay)
        agent = random.choice(AGENTS[(cname, city)])
        r["agent"] = agent
        stages = [("packed_time", packed), ("picked_time", picked), ("hub_in_time", hub_in), ("out_for_delivery_time", ofd)]
        status = "placed"
        for k, t in stages:
            if t <= END:
                r[k] = fmt(t); status = k.replace("_time", "")
            else:
                break
        if status != "out_for_delivery":
            r["status"] = "in_transit_" + status
            rows.append(r); continue
        # first delivery attempt
        p_nr = .055; call_p = .92; say_no = .07
        if agent in BAD_CALL and day >= datetime(2026, 12, 12):
            p_nr, call_p, say_no = .24, .2, .7
        if random.random() < p_nr:
            r["first_attempt"] = "not_reachable"
            called = random.random() < call_p
            r["call_logged"] = int(called); r["call_seconds"] = random.randint(12, 70) if called else 0
            if random.random() < .6:                       # customer answers the "did we try to reach you?" message
                r["customer_reply"] = "no" if random.random() < say_no else "yes"
            if random.random() < .3:
                r["status"] = "rto_after_failed_attempt"
                rows.append(r); continue
            deliv = ofd + timedelta(hours=24 + lognorm(4))
        else:
            r["first_attempt"] = "delivered"
            deliv = ofd + timedelta(hours=lognorm(4))
        if deliv > END:
            r["status"] = "out_for_delivery"
            rows.append(r); continue
        gps = random.lognormvariate(math.log(40), .8)
        if random.random() < .012:
            gps = random.uniform(500, 2500)                # ordinary GPS noise
        claim_p = .004
        bad = agent in BAD_GPS and day >= datetime(2026, 12, 15) and random.random() < .12
        if bad:
            gps = random.uniform(1200, 7000); claim_p = .65
        elif gps > 500:
            claim_p = .05
        r.update(delivered_time=fmt(deliv), delivered_gps_m=int(gps), status="delivered",
                 claim_not_received=int(random.random() < claim_p))
        rows.append(r)

with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
print(f"wrote {len(rows):,} FAKE orders to {OUT}")
