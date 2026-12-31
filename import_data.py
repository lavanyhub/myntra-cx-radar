"""Import any complaint file (support tickets, chats, survey comments) and analyse it,
whatever its column names. It goes into its own folder, so the Play Store data is never touched.

Example:
  python import_data.py --file tickets.csv --date-col created_at --text-col description --name tickets
  python import_data.py --file survey.xlsx.csv --date-col Date --text-col Comment --rating-col Score

Output: workspaces/<name>/complaints.csv (tagged) and workspaces/<name>/dashboard.html
"""
import argparse, csv, os, sys
from datetime import datetime
import analysis, dashboard
from tagger import tag
from store import clean

HERE = os.path.dirname(os.path.abspath(__file__))
DATE_FORMATS = ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d %b %Y", "%b %d, %Y"]

def parse_date(s):
    s = (s or "").strip()[:19]
    for cut in (19, 10):
        for f in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"] + DATE_FORMATS:
            try:
                return str(datetime.strptime(s[:cut], f).date())
            except ValueError:
                pass
    return None

def main():
    ap = argparse.ArgumentParser(description="Import a complaint file and build its dashboard")
    ap.add_argument("--file", required=True)
    ap.add_argument("--date-col", required=True, help="column holding the date")
    ap.add_argument("--text-col", required=True, help="column holding the complaint text")
    ap.add_argument("--rating-col", help="optional: column with a 1-5 rating")
    ap.add_argument("--name", default="imported", help="folder name under workspaces/")
    a = ap.parse_args()

    with open(a.file, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        missing = [c for c in [a.date_col, a.text_col, a.rating_col] if c and c not in (rd.fieldnames or [])]
        if missing:
            sys.exit(f"Column(s) not found: {missing}. The file has: {rd.fieldnames}")
        rows, skipped = [], 0
        for r in rd:
            d, text = parse_date(r[a.date_col]), clean(r[a.text_col])
            if not d or len(text) < 5:
                skipped += 1
                continue
            rating = (r.get(a.rating_col) or "").strip() if a.rating_col else ""
            rows.append({"date": d, "rating": rating if rating.isdigit() else "0", "review": text, "tag": tag(text)})
    if not rows:
        sys.exit("No usable rows: check the date and text columns.")
    print(f"Imported {len(rows)} complaints ({skipped} skipped: no date or empty text)")

    out = os.path.join(HERE, "workspaces", a.name)
    os.makedirs(out, exist_ok=True)
    rows.sort(key=lambda r: r["date"])
    with open(os.path.join(out, "complaints.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["date", "rating", "review", "tag"]); w.writeheader(); w.writerows(rows)

    flags = analysis.spikes(rows)
    for fl in flags:
        fl["jumped"] = analysis.jumped_words(rows, fl["week"], fl["tag"])
    path = dashboard.build(rows, flags, {}, out=os.path.join(out, "dashboard.html"))
    other = sum(r["tag"] == "other" for r in rows)
    print(f"{len(flags)} weekly spikes found. Dashboard: {path}")
    if other / len(rows) > 0.3:
        print(f"Note: {100*other/len(rows):.0f}% of rows were tagged 'other'. The keyword rules were written for app reviews;"
              " tag ~50 of these rows by hand and adjust tagger.py for this kind of text.")

if __name__ == "__main__":
    main()
