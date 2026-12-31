"""What happy customers praise: one tag per 4-5 star review, checked top to bottom."""
import re

PRAISE = ["fast_delivery", "easy_returns", "quality", "price_offers", "variety", "app_experience", "support", "general"]
RULES = [
    ("fast_delivery", r"fast|quick|speedy|on time|before time|early deliver|timely|same day|next day|within \d+ (day|hour)|m-?now|delivery (is|was) (good|great|fast|awesome|nice)"),
    ("easy_returns", r"return|exchange|refund|replace"),
    ("quality", r"quality|original|genuine|authentic|fabric|material|comfortable|fitting|fits|perfect fit|true to size"),
    ("price_offers", r"price|offer|discount|sale\b|cheap|affordable|deal|value for money|budget|coupon|cashback|reasonable"),
    ("variety", r"collection|variety|options|range|brands?\b|choice|styl|trend|fashion|latest"),
    ("app_experience", r"\bapp\b.{0,20}(easy|smooth|fast|simple|user friendly|good interface)|easy to use|user friendly|interface|\bui\b|smooth"),
    ("support", r"customer (care|service|support)|support team|helpful|resolved|solved"),
]

def praise_tag(text):
    t = text.lower()
    for name, pat in RULES:
        if re.search(pat, t):
            return name
    return "general"
