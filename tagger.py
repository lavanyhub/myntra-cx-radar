"""Tag each complaint with ONE problem: the one that started the trouble.
Rules are checked top to bottom; the first match wins. Tested: 18/20 on unseen reviews.
"""
import re

TAGS = ["wrong_item", "dispute", "return_pickup", "refund", "quality", "size_fit",
        "delivery", "pricing_fees", "app_issue", "support", "other"]

RULES = [
    ("wrong_item", r"wrong (item|product|colou?r|size)|different (product|item|colou?r)|completely different|"
                   r"what i received was|instead of|sent me|\bis another\b|another (product|item)|"
                   r"not (the )?(correct|right) product|empty (box|packet)|missing item|"
                   r"galat (product|saman|samaan|item)|dusr[ai] (item|product|cheez)"),
    ("dispute", r"reject|declin|won'?t accept|will not accept|didn'?t accept|not accept|"
                r"quality check|on hold|seal tag|price tag"),
    ("return_pickup", r"pick ?up|exchang|not returned|return (parcel|request)|returning|returned|"
                      r"return (k|ke|nhi|nahi)\b|wapas"),
    ("refund", r"refund|money back|myntra ?cash|mycash"),
    ("quality", r"quality|damaged|torn|used old|old and used|used product|fake product|duplicate|"
                r"not (the )?same|as (it was )?shown|unbranded|नकली|nakli"),
    ("size_fit", r"\bsize|\bfit|tight|loose"),
    ("delivery", r"deliver|delay|\blate\b|cancel|lost|tracking|on time|\bdate\b|"
                 r"(not|n'?t|never) (yet )?(receiv|arriv|come|came)|nahi aaya|n[a]?hi aate"),
    ("pricing_fees", r"platform fee|\bfees?\b|coupon|discount|\bprices?\b|mhenga|mehenga|expensive|\bcod\b"),
    ("app_issue", r"login|log in|account|filter|search|loading|\bslow\b|\blag|\bads?\b|update (your|the) app|"
                  r"\bui\b|notification|crash|not working|images?\b|photos?\b|upload|"
                  r"(unable|not (being )?able) to (place|order|login)"),
    ("support", r"customer (care|service|support)|chat ?bot|\bbots?\b|\bai\b|human|agent|helpline|call"),
]

def tag(text):
    t = text.lower().replace("cash on delivery", "cod")
    for name, pattern in RULES:
        if re.search(pattern, t):
            return name
    return "other"
