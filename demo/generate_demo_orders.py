"""FAKE demo orders for showing the Returns Radar. Not Myntra data. Brand names are invented.

75 days of orders, with two problems planted so we can check the radar finds them on its own:
  1. Brand "Northwind Denim": a wrong size chart in the last 6 days -> size returns jump.
  2. Warehouse "WH-Nagpur": a packing error in the last 4 days -> wrong-item returns jump.
Run:  python demo/generate_demo_orders.py
"""
import csv, os, random
from datetime import date, timedelta

random.seed(42)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "demo_orders_FAKE.csv")
END = date(2026, 12, 30); DAYS = 75
BRANDS = {"Northwind Denim": "apparel", "Kesari Ethnic": "apparel", "UrbanLoop": "apparel", "Tarang Kurtis": "apparel",
          "Stridex": "footwear", "Pebble Steps": "footwear", "Glow Theory": "beauty", "Aamra Botanics": "beauty",
          "Monsoon Tees": "apparel", "Kraftbag": "accessories", "Velvet Hour": "accessories", "Basecamp Active": "apparel"}
WAREHOUSES = ["WH-Bhiwandi", "WH-Gurgaon", "WH-Bengaluru", "WH-Kolkata", "WH-Nagpur"]
COURIERS = ["Ekart", "Delhivery", "XpressBees", "Shadowfax"]
CITIES = ["Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Chennai", "Kolkata", "Pune", "Jaipur", "Lucknow", "Indore"]
BASE_RATE = {"apparel": .22, "footwear": .18, "beauty": .05, "accessories": .08}
REASONS = [("size_fit", .44), ("quality", .18), ("not_as_shown", .15), ("changed_mind", .12), ("wrong_item", .05), ("damaged", .06)]

def pick(weights):
    total = sum(w for _, w in weights)
    x, acc = random.random() * total, 0
    for k, w in weights:
        acc += w
        if x < acc:
            return k
    return weights[-1][0]

rows, oid = [], 100000
for d in range(DAYS):
    day = END - timedelta(days=DAYS - 1 - d)
    n = int(random.gauss(1200, 60) * (1.12 if day.weekday() >= 5 else 1))
    for _ in range(n):
        oid += 1
        brand = random.choice(list(BRANDS)); cat = BRANDS[brand]
        wh, cr, city = random.choice(WAREHOUSES), random.choice(COURIERS), random.choice(CITIES)
        pay = "COD" if random.random() < .35 else "Prepaid"
        p = BASE_RATE[cat] * (1.15 if pay == "COD" else 1)
        reasons = list(REASONS)
        days_left = (END - day).days
        if brand == "Northwind Denim" and days_left <= 5:          # planted problem 1
            p += .14; reasons = [("size_fit", .75)] + [(k, w * .45) for k, w in REASONS if k != "size_fit"]
        if wh == "WH-Nagpur" and days_left <= 3:                    # planted problem 2
            p += .06; reasons = [("wrong_item", .45)] + [(k, w * .58) for k, w in REASONS if k != "wrong_item"]
        returned = random.random() < p
        reason = pick(reasons) if returned else ""
        lag = min(int(random.expovariate(1 / 3.2)) + 1, 20) if returned else 0
        rdate = day + timedelta(days=lag) if returned else None
        if rdate and rdate > END:                                   # not returned yet as of today
            returned, reason, rdate = False, "", None
        rows.append([f"ORD{oid}", str(day), brand, cat, wh, cr, city, pay, int(returned), reason, str(rdate) if rdate else ""])

# ---------- extra detail for the Brand Returns Desk ----------
# Uses its own random stream, so the orders above stay exactly the same.
# Planted here:
#   3. Northwind Denim's jump sits in one style (ND-501 Slim), mostly "too small".
#   4. Stridex: wrong size chart on one style, 8-16 Nov. Fixed on 17 Nov and stays fixed.
#   5. Tarang Kurtis: photo does not match the product on one style, 5-8 Nov. "Fixed" on 9 Nov, comes back 20-24 Nov.
#   6. 35 serial returners who send back almost everything, mostly from Kraftbag.
R = random.Random(7)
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
PINS = {"Mumbai": ["400053", "400076", "400601", "400703"], "Delhi": ["110017", "110058", "110085", "110092"],
        "Bengaluru": ["560034", "560037", "560066", "560100"], "Hyderabad": ["500032", "500049", "500072", "500081"],
        "Chennai": ["600017", "600042", "600096", "600119"], "Kolkata": ["700019", "700064", "700091", "700156"],
        "Pune": ["411014", "411028", "411045", "411057"], "Jaipur": ["302017", "302020", "302021", "302039"],
        "Lucknow": ["226010", "226016", "226021", "226028"], "Indore": ["452001", "452010", "452016", "452018"]}
BT = {"Marketplace": .6, "Wholesale": .4}
SERIAL = [f"CUST-S{i:02d}" for i in range(1, 36)]
full = []
for r in rows:
    oid, day, brand, cat, wh, cr, city, pay, ret, reason, rdate = r
    dd = date.fromisoformat(day); left = (END - dd).days
    style = R.choices(STYLES[brand], STYLE_W)[0]
    fit = ("too_small" if R.random() < .55 else "too_large") if reason == "size_fit" else ""
    if brand == "Northwind Denim" and left <= 5 and reason == "size_fit" and R.random() < .72:
        style, fit = STYLES[brand][0], ("too_small" if R.random() < .92 else "too_large")
    plant = None
    if brand == "Stridex" and 44 <= left <= 52 and style == "SX-Run 2":
        plant = ("size_fit", "too_small", .42)
    if brand == "Tarang Kurtis" and (52 <= left <= 55 or 36 <= left <= 40) and style == "TK-07 Rust A-line":
        plant = ("not_as_shown", "", .48)
    if plant and not ret and R.random() < plant[2]:
        rd = dd + timedelta(days=min(int(R.expovariate(1 / 3.2)) + 1, 20))
        ret, reason, fit, rdate = 1, plant[0], plant[1], str(rd)
    new = R.random() < .28
    cust = f"CUST-N{oid[3:]}" if new else f"CUST-{R.randint(1, 24000):05d}"
    if ret and R.random() < (.42 if brand == "Kraftbag" else .012):
        cust, new = R.choice(SERIAL), False
    elif not ret and brand == "Kraftbag" and R.random() < .006:
        cust, new = R.choice(SERIAL), False
    value = max(199, round(R.lognormvariate(0, .35) * PRICE[cat] / 10) * 10)
    full.append([oid, day, brand, cat, wh, cr, city, pay, ret, reason, rdate,
                 R.choices(list(BT), list(BT.values()))[0], style, R.choice(SIZES[cat]), fit, R.choice(PINS[city]),
                 cust, "new" if new else "repeat", value])

with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["order_id", "order_date", "brand", "category", "warehouse", "courier", "city", "payment", "returned", "return_reason", "return_date",
                "business_type", "style", "size", "fit_note", "pincode", "customer_id", "customer_type", "order_value"])
    w.writerows(full)

# The two past fixes, as a team would log them
with open(os.path.join(HERE, "brand_actions_FAKE.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["brand", "issue", "agreed_fix", "owner", "status", "agreed_date", "fix_date"])
    w.writerow(["Tarang Kurtis", "TK-07 Rust A-line: photo does not match product", "Brand to re-shoot photos for TK-07", "Brand catalogue lead", "Done", "2026-11-08", "2026-11-09"])
    w.writerow(["Stridex", "SX-Run 2: size chart runs small", "Correct the size chart and add a 'size up' note", "Brand + category manager", "Done", "2026-11-14", "2026-11-17"])
print(f"wrote {len(full)} FAKE orders to {OUT}")
