"""Weekly trend, spike detection and problem breakdowns."""
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import mean, pstdev

MIN_WEEKS, MIN_COUNT, SIGMAS = 4, 20, 2

def week_of(d):
    d = date.fromisoformat(d)
    return str(d - timedelta(days=d.weekday()))

def weekly(rows):
    weeks = defaultdict(Counter)
    for r in rows:
        weeks[week_of(r["date"])][r["tag"]] += 1
    return dict(sorted(weeks.items()))

def spikes(rows):
    """A week is flagged when a problem's share beats its own earlier average + 2 SD."""
    weeks = weekly(rows)
    tags = {t for c in weeks.values() for t in c}
    found = []
    for t in sorted(tags):
        history = []
        for wk, c in weeks.items():
            total = sum(c.values())
            share = c[t] / total
            if len(history) >= MIN_WEEKS and c[t] >= MIN_COUNT:
                usual = mean(history)
                limit = usual + SIGMAS * pstdev(history)
                if share > limit:
                    found.append({"week": wk, "tag": t, "share": share, "usual": usual,
                                  "limit": limit, "count": c[t]})
            history.append(share)
    return sorted(found, key=lambda s: s["week"])

def reviews_for(rows, week, tag):
    return [r for r in rows if r["tag"] == tag and week_of(r["date"]) == week]

STOP = set("""a an the and or but if to of in on at for with from by is are was were be been it its this that
i me my we our you your they them their he she his her not no so very just also only even than then
have has had do did does done can could will would should get got app myntra order ordered product
products please also one two all any after before when what why how which who there here more most
""".split())

def words(text):
    return {w for w in re.findall(r"[a-zA-Z\u0900-\u097F]{3,}", text.lower()) if w not in STOP}

def jumped_words(rows, week, tag):
    """Explain a spike: which sub-reason rose most versus this problem's other weeks, with 3 real quotes
    (quotes only when review text is available)."""
    subs = SUBS.get(tag, [])
    spike = [r for r in rows if r["tag"] == tag and week_of(r["date"]) == week]
    rest = [r for r in rows if r["tag"] == tag and week_of(r["date"]) != week]
    rises = []
    for name, pat in subs:
        s_ = sum(hit(r, name, pat) for r in spike) / max(len(spike), 1)
        u_ = sum(hit(r, name, pat) for r in rest) / max(len(rest), 1)
        rises.append({"reason": name, "share": round(100 * s_), "usual": round(100 * u_), "pat": pat})
    rises.sort(key=lambda x: x["share"] - x["usual"], reverse=True)
    top = rises[0] if rises and rises[0]["share"] - rises[0]["usual"] >= 5 else None
    texts = [r["review"] for r in spike if r.get("review")]
    pool = [t for t in texts if top and re.search(top["pat"], t.lower())] or texts
    examples = sorted((t for t in pool if 60 <= len(t) <= 400), key=lambda t: abs(len(t) - 160))[:3]
    for r in rises:
        r.pop("pat")
    return {"top": top and {k: top[k] for k in ("reason", "share", "usual")}, "reasons": rises,
            "examples": [t[:220] for t in examples]}

SUBS = {
    "delivery": [("Cancelled by Myntra", r"cancel"),
                 ("Late or date pushed back", r"delay|late\b|not on time|date (is )?(extend|chang|shift)|still (not|haven)"),
                 ("Agent behaviour or no call", r"delivery (boy|agent|partner|guy|executive)|didn'?t call|no call|missed call"),
                 ("Marked delivered, not received", r"(marked|mark|show(s|ing)?|status).{0,30}deliver|deliver.{0,20}(but|not) .{0,20}receiv")],
    "refund": [("After cancellation", r"cancel"),
               ("Marked refunded, not received", r"(shows?|marked|successful|credited|reference|ref).{0,40}(not|never|haven)"),
               ("After return", r"return"),
               ("Myntra cash or credit", r"myntra ?cash|mycash|credit")],
    "return_pickup": [("Exchange not completed", r"exchang"),
                      ("Pickup never came", r"(no ?one|nobody|didn'?t|not|never).{0,25}(came|come|pick|visit)|pickup (not|never)"),
                      ("Status failed or not updated", r"fail|not updat|didn'?t updat|status"),
                      ("Tag or brand mismatch", r"\btag|brand")],
    "wrong_item": [("Different product", r"different|another|instead|sent me|wrong product|wrong item"),
                   ("Return then rejected", r"reject|refus|not accept|declin"),
                   ("Wrong size", r"size"),
                   ("Missing or empty", r"missing|empty")],
    "dispute": [("Tag missing", r"tag|brand"),
                ("Quality check failed", r"quality check|\bqc\b|quality test"),
                ("Package said untampered", r"seal|tamper")],
    "app_issue": [("Login or account blocked", r"login|log in|logging|sign in|account|deactivat|blocked|otp"),
                  ("Slow, loading or crashing", r"slow|loading|load|crash|lag|not working|hang"),
                  ("Rewards or features missing", r"spin|scratch|reward|glam|feature|option"),
                  ("Search, filters or images", r"search|filter|image|photo|picture")],
    "quality": [("Fake or duplicate", r"fake|duplicate|copy|original|नकली|nakli"),
                ("Damaged or used", r"damage|broken|torn|used|old"),
                ("Not as shown", r"as shown|not (the )?same|image|photo|picture"),
                ("Poor material", r"material|fabric|cheap|low quality|bad quality|poor quality")],
}

def hit(r, name, pat):
    """Does this complaint mention a sub-reason? Uses the text when there is one,
    else the sub-reasons saved in the text-free public data."""
    if r.get("review"):
        return bool(re.search(pat, r["review"].lower()))
    return name in (r.get("subs") or "").split(";")

def breakdown(rows, tag):
    part = [r for r in rows if r["tag"] == tag]
    return {"total": len(part),
            "parts": [(name, sum(hit(r, name, p) for r in part)) for name, p in SUBS.get(tag, [])]}


# ---------- live (daily) view ----------
from math import sqrt

def live_scores(rows, recent_days=3, base_days=28):
    """Compare each problem's share in the last few days with the 4 weeks before.
    Uses a two-proportion z-score: how unusual the recent share is, given how much data is behind it."""
    last = max(date.fromisoformat(r["date"]) for r in rows)
    age = lambda r: (last - date.fromisoformat(r["date"])).days
    recent = [r for r in rows if age(r) < recent_days]
    base = [r for r in rows if recent_days <= age(r) < recent_days + base_days]
    n1, n0 = len(recent), len(base)
    c1, c0 = Counter(r["tag"] for r in recent), Counter(r["tag"] for r in base)
    out = []
    for t in sorted(set(c1) | set(c0)):
        p1, p0 = (c1[t] / n1 if n1 else 0), (c0[t] / n0 if n0 else 0)
        p = (c1[t] + c0[t]) / max(n1 + n0, 1)
        se = sqrt(p * (1 - p) * (1 / max(n1, 1) + 1 / max(n0, 1))) or 1
        z = (p1 - p0) / se
        if z >= 2.5 and c1[t] >= 10:
            status = "alert"
        elif z >= 1.5 and c1[t] >= 5:
            status = "watch"
        elif z <= -2:
            status = "better"
        else:
            status = "normal"
        out.append({"tag": t, "recent": round(100 * p1, 1), "usual": round(100 * p0, 1), "count": c1[t],
                    "z": round(z, 2), "status": status})
    out.sort(key=lambda s: -s["z"])
    return {"last_day": str(last), "recent_days": recent_days, "base_days": base_days,
            "recent_n": n1, "base_n": n0, "scores": out}

def daily(rows, days=30):
    """Complaints per day for the last `days` days, total and per problem."""
    last = max(date.fromisoformat(r["date"]) for r in rows)
    span = [str(last - timedelta(days=i)) for i in range(days - 1, -1, -1)]
    c = defaultdict(Counter)
    for r in rows:
        if r["date"] >= span[0]:
            c[r["date"]][r["tag"]] += 1
    return {"days": span, "totals": [sum(c[d].values()) for d in span],
            "by_tag": {d: dict(c[d]) for d in span}}
