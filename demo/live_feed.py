"""FAKE order feed that grows by one day every day. Not Myntra data. Every brand, seller and customer is invented.

Each day has its own random seed, so yesterday's orders never change and tomorrow adds a new day. Returns show up
only once their return date has passed, as they would in a real feed.

Planted (the "answer key" is events() and abuse()):
  spikes    a style with a wrong size chart, misleading photos or a bad batch, for a few days; some come back after the fix
  warehouse a warehouse that packs wrong items for a few days
  abuse     serial returners, account rings sharing one address, repeat COD refusers, a seller shipping wrong items
  decoys    hostels and offices: many honest accounts at one address. The checks should leave these alone.
"""
import random
from datetime import date, timedelta

START = date(2026, 10, 17)
KEEP = 120                                   # days of history to analyse
BRANDS = {"Northwind Denim": "apparel", "Kesari Ethnic": "apparel", "UrbanLoop": "apparel", "Tarang Kurtis": "apparel",
          "Stridex": "footwear", "Pebble Steps": "footwear", "Glow Theory": "beauty", "Aamra Botanics": "beauty",
          "Monsoon Tees": "apparel", "Kraftbag": "accessories", "Velvet Hour": "accessories", "Basecamp Active": "apparel"}
STYLES = {"Northwind Denim": ["ND-501 Slim", "ND-220 Relaxed", "ND-310 Jacket", "ND-118 Shorts", "ND-405 Bootcut"],
          "Kesari Ethnic": ["KE-11 Anarkali", "KE-24 Sharara", "KE-32 Dupatta set", "KE-47 Saree", "KE-50 Lehenga"],
          "UrbanLoop": ["UL-01 Hoodie", "UL-08 Joggers", "UL-14 Overshirt", "UL-19 Cargo", "UL-23 Tee"],
          "Tarang Kurtis": ["TK-07 Rust A-line", "TK-12 Indigo straight", "TK-18 Chikankari", "TK-21 Short kurti", "TK-30 Kurta set"],
          "Stridex": ["SX-Run 2", "SX-Court", "SX-Trail", "SX-Slide", "SX-Lite"],
          "Pebble Steps": ["PS-Ballet", "PS-Block heel", "PS-Kolhapuri", "PS-Sneaker", "PS-Loafer"],
          "Glow Theory": ["GT-Serum", "GT-Tint", "GT-Kajal", "GT-Mask", "GT-Sunscreen"],
          "Aamra Botanics": ["AB-Shampoo", "AB-Oil", "AB-Face wash", "AB-Lotion", "AB-Scrub"],
          "Monsoon Tees": ["MT-Oversized", "MT-Polo", "MT-Graphic", "MT-Henley", "MT-Crop"],
          "Kraftbag": ["KB-Tote", "KB-Sling", "KB-Laptop bag", "KB-Clutch", "KB-Wallet"],
          "Velvet Hour": ["VH-Watch", "VH-Earrings", "VH-Bracelet", "VH-Sunglasses", "VH-Belt"],
          "Basecamp Active": ["BA-Leggings", "BA-Sports bra", "BA-Shorts", "BA-Tank", "BA-Jacket"]}
STYLE_W = [.40, .20, .16, .13, .11]
SIZES = {"apparel": ["S", "M", "L", "XL"], "footwear": ["UK 6", "UK 7", "UK 8", "UK 9"], "beauty": ["One size"], "accessories": ["One size"]}
PRICE = {"apparel": 1300, "footwear": 1900, "beauty": 600, "accessories": 1100}
RATE = {"apparel": .22, "footwear": .18, "beauty": .05, "accessories": .08}
PINS = {"Mumbai": ["400053", "400601"], "Delhi": ["110017", "110092"], "Bengaluru": ["560034", "560066"], "Hyderabad": ["500032", "500081"],
        "Chennai": ["600042", "600096"], "Kolkata": ["700019", "700091"], "Pune": ["411014", "411045"], "Jaipur": ["302017", "302021"],
        "Lucknow": ["226010", "226016"], "Indore": ["452001", "452010"]}
WAREHOUSES = ["WH-Bhiwandi", "WH-Gurgaon", "WH-Bengaluru", "WH-Kolkata", "WH-Nagpur"]
COURIERS = ["NorthLine", "Swiftora", "Kargo One", "Delvio"]
SELLERS = ["Zenith Retail", "Bluepeak Traders", "Oakline Store", "Silverfern", "Metro Threads", "Canopy Mart", "Harbour Goods",
           "Lotus Lane", "Primewear Hub", "Redbrick Retail", "Saffron Street", "Quillon Co", "Tidewater", "Vista Vogue", "Wren & Co",
           "Amberleaf", "Copperfield", "Driftwood"]
REASONS = ["size_fit", "quality", "not_as_shown", "changed_mind", "wrong_item", "damaged"]
REASON_W = [.44, .18, .15, .12, .05, .06]
KINDS = {"size_chart": "size_fit", "catalog": "not_as_shown", "quality": "quality"}
SERIAL = [f"CUST-S{i:02d}" for i in range(1, 36)]
REFUSERS = [f"CUST-R{i:02d}" for i in range(1, 19)]
D = timedelta(days=1)
FIELDS = ["order_id", "order_date", "brand", "category", "warehouse", "courier", "city", "payment", "returned", "return_reason", "return_date",
          "business_type", "style", "size", "fit_note", "pincode", "customer_id", "customer_type", "order_value", "seller", "address_id", "cod_refused"]
TEXT = {"size_chart": ("{s}: size chart runs small", "Correct the size chart and add a 'size up' note", "Brand + category manager"),
        "catalog": ("{s}: photo does not match product", "Re-shoot the photos against the real product", "Brand catalogue lead"),
        "quality": ("{s}: poor quality batch", "Pull the batch and inspect the next one", "Brand quality lead")}


def events(seed, end):
    """Return-spike answer key: brand, style, kind, start, end, strength, fix date (or None), due date."""
    out = []
    def add(b, k, s, n, p, agreed, due, fix, si=0):
        out.append(dict(brand=b, style=STYLES[b][si], kind=k, start=s, end=s + (n - 1) * D, p=p, agreed=agreed, due=due, fix=fix))
    if seed == 42:                                                       # the story shown on the public page
        add("Tarang Kurtis", "catalog", date(2026, 11, 5), 4, .48, date(2026, 11, 8), date(2026, 11, 12), date(2026, 11, 9))
        add("Stridex", "size_chart", date(2026, 11, 8), 9, .42, date(2026, 11, 14), date(2026, 11, 20), date(2026, 11, 17))
        add("Tarang Kurtis", "catalog", date(2026, 11, 20), 5, .48, date(2026, 11, 27), date(2026, 12, 10), date(2027, 1, 9))
        add("Northwind Denim", "size_chart", date(2026, 12, 25), 8, .42, date(2027, 1, 1), date(2027, 1, 6), date(2027, 1, 2))
        first = date(2027, 1, 6)
    else:
        first = START + 19 * D
    k, last, prev = 0, None, None
    while first + k * 10 * D <= end:
        r = random.Random(f"{seed}|event|{k}")
        s = first + (k * 10 + r.randint(0, 3)) * D
        if prev and r.random() < .3:                                     # the last fix did not hold
            b, kind, si = prev
        else:
            b = r.choice([x for x in BRANDS if x != last and BRANDS[x] != "beauty"]); si = r.choice([0, 0, 0, 1])
            kind = r.choice(["size_chart", "catalog", "quality"] if BRANDS[b] in ("apparel", "footwear") else ["catalog", "quality"])
        n = r.randint(4, 7); agreed = s + n * D; slow = r.random() < .25
        add(b, kind, s, n, r.uniform(.32, .5), agreed, agreed + 5 * D, agreed + (r.randint(9, 16) if slow else r.randint(0, 3)) * D, si)
        last, prev, k = b, (b, kind, si), k + 1
    return out


def warehouse_events(seed, end):
    out = [dict(warehouse="WH-Nagpur", start=date(2026, 12, 27), end=date(2027, 1, 1))] if seed == 42 else []
    k = 0
    while START + (90 + k * 25) * D <= end:
        r = random.Random(f"{seed}|wh|{k}"); s = START + (90 + k * 25 + r.randint(0, 10)) * D
        out.append(dict(warehouse=r.choice(WAREHOUSES), start=s, end=s + r.randint(3, 5) * D)); k += 1
    return out


def abuse(seed, end):
    """Abuse answer key. New account rings and a new bad seller appear over time."""
    rings, sellers, k = [], [], 0
    while START + (20 + 35 * k) * D <= end:
        r = random.Random(f"{seed}|ring|{k}"); city = "Delhi" if k == 1 and seed == 42 else r.choice(list(PINS))
        brand = "Velvet Hour" if k == 1 and seed == 42 else r.choice(["Velvet Hour", "Kraftbag", "Stridex", "Kesari Ethnic"])
        s = START + (20 + 35 * k + r.randint(0, 6)) * D
        rings.append(dict(address=f"ADDR-X{seed}-{k}", city=city, pincode=PINS[city][-1], brand=brand, style=STYLES[brand][0], start=s,
                          end=s + 20 * D, accounts=[f"CUST-G{k}{i:02d}" for i in range(r.randint(5, 8))])); k += 1
    k = 0
    while START + (35 + 60 * k) * D <= end:
        r = random.Random(f"{seed}|seller|{k}"); s = START + (35 + 60 * k) * D
        sellers.append(dict(seller="Zenith Retail" if k == 0 and seed == 42 else r.choice(SELLERS), start=s, end=s + 45 * D)); k += 1
    decoys = [dict(address=f"ADDR-HOSTEL-{i}", city=c, accounts=[f"CUST-H{i}{j:02d}" for j in range(16)]) for i, c in enumerate(["Pune", "Bengaluru", "Delhi", "Chennai"])]
    return dict(rings=rings, sellers=sellers, decoys=decoys, serial=SERIAL, refusers=REFUSERS)


def orders(end, seed=42):
    ev, wh, ab = events(seed, end), warehouse_events(seed, end), abuse(seed, end)
    rows, day = [], max(START, end - (KEEP - 1) * D)
    while day <= end:
        r = random.Random(f"{seed}|{day}"); n = int(r.gauss(1200, 60) * (1.12 if day.weekday() >= 5 else 1)); c = 0
        hot = {(e["brand"], e["style"]): e for e in ev if e["start"] <= day <= e["end"]}
        badwh = {w["warehouse"] for w in wh if w["start"] <= day <= w["end"]}
        bads = {s["seller"] for s in ab["sellers"] if s["start"] <= day <= s["end"]}
        rings = [x for x in ab["rings"] if x["start"] <= day <= x["end"]]
        jobs = [None] * n + [x for x in rings for _ in range(r.choice([1, 1, 2]))]
        for ring in jobs:
            c += 1
            brand = ring["brand"] if ring else r.choice(list(BRANDS)); cat = BRANDS[brand]; bi = list(BRANDS).index(brand)
            style = ring["style"] if ring else r.choices(STYLES[brand], STYLE_W)[0]
            w = r.choice(WAREHOUSES); city = ring["city"] if ring else r.choice(list(PINS)); pin = ring["pincode"] if ring else r.choice(PINS[city])
            pay = "COD" if r.random() < .35 else "Prepaid"; bt = "Marketplace" if r.random() < .6 else "Wholesale"
            seller = SELLERS[(bi * 3 + r.randrange(3)) % 18] if bt == "Marketplace" else "Direct from brand"
            new = r.random() < .28; cust = f"CUST-N{day:%y%m%d}{c:04d}" if new else f"CUST-{r.randint(1, 24000):05d}"; addr = "ADDR-" + cust[5:]
            ret = r.random() < RATE[cat] * (1.15 if pay == "COD" else 1); reason = r.choices(REASONS, REASON_W)[0] if ret else ""
            refused = pay == "COD" and r.random() < .06
            fit = ("too_small" if r.random() < .55 else "too_large") if reason == "size_fit" else ""
            x, u = r.random(), r.random()
            e = hot.get((brand, style))
            if ring:
                cust, addr, new = r.choice(ring["accounts"]), ring["address"], False; refused = False
                ret, reason, fit = x < .9, "not_as_shown" if x < .9 else "", ""
            elif e and not ret and x < e["p"]:
                ret, reason, fit = True, KINDS[e["kind"]], "too_small" if e["kind"] == "size_chart" else ""
            elif w in badwh and not ret and x < .05:
                ret, reason = True, "wrong_item"
            elif seller in bads and not ret and x < .07:
                ret, reason = True, "wrong_item"
            if not ring:
                if u < .006 and pay == "COD":
                    cust, new, refused = r.choice(REFUSERS), False, r.random() < .75; addr = "ADDR-" + cust[5:]
                elif u < .010:
                    dc = r.choice(ab["decoys"]); cust, addr, new, city = r.choice(dc["accounts"]), dc["address"], False, dc["city"]; pin = PINS[city][0]
                elif ret and u > (.60 if brand == "Kraftbag" else .99):
                    cust, new = r.choice(SERIAL), False; addr = "ADDR-" + cust[5:]
            if refused:
                ret, reason, fit = False, "", ""
            rd = day + min(int(r.expovariate(1 / 3.2)) + 1, 20) * D
            if ret and rd > end:
                ret, reason, fit = False, "", ""
            rows.append(dict(zip(FIELDS, [f"ORD{day:%y%m%d}{c:04d}", str(day), brand, cat, w, r.choice(COURIERS), city, pay, "1" if ret else "0", reason,
                        str(rd) if ret else "", bt, style, r.choice(SIZES[cat]), fit, pin, cust, "new" if new else "repeat",
                        str(max(199, round(r.lognormvariate(0, .35) * PRICE[cat] / 10) * 10)), seller, addr, "1" if refused else "0"])))
        day += D
    return rows


def actions(end, seed=42):
    """What the team's action tracker would say on that day."""
    out = []
    for e in events(seed, end):
        if e["agreed"] > end:
            continue
        issue, fix, owner = TEXT[e["kind"]]
        done = e["fix"] <= end
        out.append(dict(brand=e["brand"], issue=issue.format(s=e["style"]), agreed_fix=fix, owner=owner, status="Done" if done else "In progress",
                        agreed_date=str(e["agreed"]), due_date=str(e["due"]), fix_date=str(e["fix"]) if done else ""))
    return out
