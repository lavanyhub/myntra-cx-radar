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

with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["order_id", "order_date", "brand", "category", "warehouse", "courier", "city", "payment", "returned", "return_reason", "return_date"])
    w.writerows(rows)
print(f"wrote {len(rows)} FAKE orders to {OUT}")
