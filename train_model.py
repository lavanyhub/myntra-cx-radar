"""Save Claude's 300 tags, train a simple model, and compare it fairly with the keyword rules.
Fair = the model is always tested on reviews it was NOT trained on (5-fold cross-validation),
and the rules were never tuned on these 300 reviews."""
import csv, sys
from collections import Counter
sys.path.insert(0, r"C:\Users\lavan\myntra-cx-radar")
from tagger import tag as rule_tag

T = {"d": "delivery", "r": "refund", "rp": "return_pickup", "w": "wrong_item", "q": "quality", "s": "support",
     "a": "app_issue", "p": "pricing_fees", "x": "dispute", "z": "size_fit", "o": "other"}
CODES = """
z d d o q rp d w o r      a r s rp d rp r r w p      d w d x d q d o d d      w rp a d d d d p s d      p d s rp d o d w o rp
o a w a d d d rp w d      s d q d d r r w a s       rp d d w a rp d w w r    d rp d a d d d o q w     d rp x a d rp o d a p
d p s d d x d d rp rp     o rp d d w d p d d d      d s rp rp w d rp d rp d  rp d r d a d d d d d     d p d w o w d a r s
rp w d d d d d d d o      p r d w d p a d rp r      d q w d o p p d w a      w r d d w d d w d s      d d d w d s rp d d w
s w r x a rp q q r s      d rp d d s d w d q d      r rp d x a q d q d q     d d r d d p d d rp w     w d d s rp a d d r d
a d x w s r a w rp rp     rp r d d w d x p o w      w d d q q o d a d p      d w a d rp d d w rp d    q w s d d d d d r d
"""
codes = CODES.split()
assert len(codes) == 300, len(codes)
labels = [T[c] for c in codes]

path = r"C:\Users\lavan\myntra-cx-radar\data\label_300.csv"
with open(path, encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))
for r, l in zip(rows, labels):
    r["claude_tag"] = l
with open(path, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

texts = [r["review"] for r in rows]
rules = [rule_tag(t) for t in texts]
print("Tag counts in the 300:", dict(Counter(labels).most_common()))
print(f"\nKeyword rules vs Claude's tags: {sum(a == b for a, b in zip(rules, labels))}/300 = {100*sum(a == b for a, b in zip(rules, labels))/300:.0f}%")

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline, make_union
from sklearn.model_selection import StratifiedKFold, cross_val_predict

model = make_pipeline(
    make_union(TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=1, sublinear_tf=True),
               TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True)),
    LogisticRegression(max_iter=3000, C=8, class_weight="balanced"))
# classes with fewer than 5 examples can't be split 5 ways: fold them into "other" for the model test only
cnt = Counter(labels)
y = [l if cnt[l] >= 5 else "other" for l in labels]
pred = cross_val_predict(model, texts, y, cv=StratifiedKFold(5, shuffle=True, random_state=0))
acc_m = sum(a == b for a, b in zip(pred, y)) / 300
acc_r = sum(a == b for a, b in zip([r if cnt.get(r, 0) >= 5 else "other" for r in rules], y)) / 300
print(f"Trained model (tested on unseen folds): {100*acc_m:.0f}%")
print(f"Keyword rules on the same labels:      {100*acc_r:.0f}%")

print("\nPer problem (share of that problem's reviews tagged right):")
print(f"{'problem':15} {'n':>4} {'rules':>6} {'model':>6}")
for t, n in Counter(y).most_common():
    idx = [i for i, l in enumerate(y) if l == t]
    rr = sum(([r if cnt.get(r, 0) >= 5 else "other" for r in rules][i] == t) for i in idx) / n
    mm = sum(pred[i] == t for i in idx) / n
    print(f"{t:15} {n:4} {100*rr:5.0f}% {100*mm:5.0f}%")

both = sum(1 for a, b, c in zip(rules, pred, y) if a != c and b == c)
print(f"\nReviews the model got right but the rules missed: {both}")
print(f"Reviews the rules got right but the model missed: {sum(1 for a, b, c in zip(rules, pred, y) if a == c and b != c)}")

# ---- hybrid: trust the model only when it is confident, else use the rules ----
import numpy as np
proba = cross_val_predict(model, texts, y, cv=StratifiedKFold(5, shuffle=True, random_state=0), method="predict_proba")
classes = sorted(set(y))
rules_y = [r if cnt.get(r, 0) >= 5 else "other" for r in rules]
print("\nHybrid (model when confident, rules otherwise), all tested on unseen folds:")
best = None
for th in [0.4, 0.5, 0.6, 0.7, 0.8]:
    hyb = [classes[int(np.argmax(p))] if p.max() >= th else r for p, r in zip(proba, rules_y)]
    acc = sum(a == b for a, b in zip(hyb, y)) / 300
    used = sum(p.max() >= th for p in proba)
    print(f"  confidence >= {th}: {100*acc:.0f}%  (model decides {used} of 300)")
    best = max(best or (0, th), (acc, th))
print(f"Best hybrid: {100*best[0]:.0f}% at confidence {best[1]}")
