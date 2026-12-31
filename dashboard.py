"""Build outputs/dashboard.html: one self-contained page, open it in any browser."""
import json, os
from collections import Counter
from datetime import datetime, timedelta, timezone
IST = timezone(timedelta(hours=5, minutes=30))
from analysis import weekly, breakdown, SUBS, live_scores, daily

HERE = os.path.dirname(__file__)
LABELS = {"delivery": "Delivery", "other": "Other / vague", "return_pickup": "Return pickup",
          "refund": "Refund", "wrong_item": "Wrong item", "support": "Customer support",
          "quality": "Quality", "dispute": "Rejected return", "app_issue": "App issue",
          "pricing_fees": "Fees & pricing", "size_fit": "Size & fit"}

def build(rows, flags, summaries, public=False, out=None):
    weeks = weekly(rows)
    totals = Counter(r["tag"] for r in rows)
    top = [t for t, _ in totals.most_common() if t != "other"][:6]
    data = {
        "updated": datetime.now(IST).strftime("%d %b %Y, %H:%M IST"),
        "updatedIso": datetime.now(IST).isoformat(timespec="seconds"),
        "live": live_scores(rows),
        "compare": (__import__("json").load(open(os.path.join(HERE, "data_public", "compare.json"), encoding="utf-8"))
                    if os.path.exists(os.path.join(HERE, "data_public", "compare.json")) else None),
        "verify": (__import__("json").load(open(os.path.join(HERE, "data_public", "verify.json"), encoding="utf-8"))
                   if os.path.exists(os.path.join(HERE, "data_public", "verify.json")) else None),
        "daily": daily(rows),
        "first": min(r["date"] for r in rows), "last": max(r["date"] for r in rows),
        "n": len(rows), "labels": LABELS,
        "weeks": list(weeks),
        "series": {t: [round(100 * c[t] / sum(c.values()), 1) for c in weeks.values()] for t in top},
        "weekTotals": [sum(c.values()) for c in weeks.values()],
        "mix": totals.most_common(),
        "flags": [dict(f, summary="" if public else summaries.get(f"{f['week']}|{f['tag']}", ""),
                       jumped=dict(f.get("jumped") or {}, examples=[] if public else (f.get("jumped") or {}).get("examples", [])))
                  for f in flags],
        "breakdowns": {t: breakdown(rows, t) for t in SUBS},
        "public": public,
        "reviews": [] if public else [[r["date"], r["rating"], r["tag"], r["review"]] for r in sorted(rows, key=lambda r: r["date"], reverse=True)],
    }
    page = open(os.path.join(HERE, "dashboard_template.html"), encoding="utf-8").read()
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = page.replace("__DATA__", blob)
    if public:
        html = html.replace("../wrong_item/checker.html", "packing-check.html")
    else:
        html = html.replace('href="returns-radar.html"', 'href="../docs/returns-radar.html"').replace('href="dispute-desk.html"', 'href="../docs/dispute-desk.html"').replace('href="delivery-radar.html"', 'href="../docs/delivery-radar.html"').replace('href="brand-returns.html"', 'href="../docs/brand-returns.html"')
    out = out or os.path.join(HERE, "outputs", "dashboard.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    return out
