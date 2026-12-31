"""Dispute desk: weigh the evidence, suggest a decision, a person approves it, every decision is logged.
Run:  python disputes/desk.py          (answer the questions for one case)
      python disputes/desk.py --test   (run the built-in example cases)
The policy is a proposal written from 256 real rejected-return complaints, not Myntra's real policy.
"""
import csv, os, sys
from datetime import datetime

LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "decisions_log.csv")

def decide(c):
    """Return (decision, reason, next_step). Never auto-rejects a customer."""
    claim, scan = c["claim"], c.get("dispatch_scan", "none")
    photo, proof = c.get("packing_photo", "none"), c.get("customer_proof", "none")
    if c.get("past_disputes_90d", 0) >= 3:
        return ("HUMAN REVIEW", "Customer has 3+ disputes in 90 days, so no automatic outcome.",
                "Senior agent checks order history before deciding.")
    if claim == "return_rejected_tag":
        if c.get("tag_at_dispatch") != "yes":
            return ("OVERTURN REJECTION", "No proof the tag was attached when the item left the warehouse, "
                    "so the customer cannot be blamed for a missing tag.", "Book the return pickup again; flag the seller.")
        return ("HUMAN REVIEW", "Packing record shows the tag was attached; customer says it was not.",
                "Compare the packing photo with the customer's photo.")
    if claim == "not_delivered":
        if c.get("delivery_proof") == "otp":
            return ("HUMAN REVIEW", "Delivery was confirmed with the customer's OTP.", "Call the customer and the courier.")
        if c.get("delivery_proof") == "photo":
            return ("ASK CUSTOMER", "Courier has a doorstep photo only.", "Send the photo to the customer to confirm.")
        return ("APPROVE REFUND", "No proof of delivery at all.", "Refund now; open a courier investigation.")
    # wrong_item, damaged, missing_item
    if scan == "mismatch":
        return ("APPROVE REPLACEMENT OR REFUND", "Warehouse scan shows a different item was packed.",
                "Replace or refund; log a warehouse error against the packing station.")
    if photo == "shows_problem":
        return ("APPROVE REPLACEMENT OR REFUND", "Our own packing photo shows the problem.", "Replace or refund; log a packing error.")
    if photo == "shows_correct" and proof == "none":
        return ("ASK CUSTOMER", "Packing photo shows the correct item and the customer has sent no proof.",
                "Ask for an unboxing photo or video within 48 hours.")
    if photo == "shows_correct":
        if c.get("order_value", 0) <= 1000 and c.get("past_disputes_90d", 0) == 0:
            return ("APPROVE AS GOODWILL", "Evidence conflicts, but the order is small and the customer has no past disputes.",
                    "Approve, and send both photos to the courier team to check for tampering in transit.")
        return ("HUMAN REVIEW", "Packing photo and customer proof disagree.", "Check courier handovers and parcel weight.")
    if proof != "none":
        return ("APPROVE REPLACEMENT OR REFUND", "We have no packing record and the customer has proof.",
                "Approve; this warehouse needs packing photos.")
    return ("ASK CUSTOMER", "No evidence on either side.", "Ask for an unboxing photo or video within 48 hours.")

MESSAGES = {
    "APPROVE REPLACEMENT OR REFUND": "We’re sorry, this was our mistake. We’ve approved your replacement or refund. You don’t need to do anything else.",
    "APPROVE AS GOODWILL": "We’re sorry for the trouble. We’ve approved your replacement or refund and are checking what went wrong in delivery.",
    "APPROVE REFUND": "We couldn’t confirm your delivery, so we’ve refunded you. It should reach your account within 2–5 working days.",
    "OVERTURN REJECTION": "We reviewed your return and should not have rejected it. A new pickup is booked and your refund will follow.",
    "ASK CUSTOMER": "To sort this out quickly, please reply with a photo or video of the item and packaging within 48 hours.",
    "HUMAN REVIEW": "A senior team member is reviewing your case and will reply within 24 hours.",
}

def log(case, decision, reason, approved, note):
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "order", "claim", "suggested", "reason", "approved", "agent_note"])
        w.writerow([datetime.now().isoformat(timespec="seconds"), case.get("order", ""), case["claim"],
                    decision, reason, approved, note])

def ask(q, options):
    while True:
        a = input(f"{q} [{'/'.join(options)}]: ").strip().lower()
        if a in options:
            return a

def interactive():
    c = {"order": input("Order ID: ").strip()}
    c["claim"] = ask("Claim", ["wrong_item", "damaged", "missing_item", "not_delivered", "return_rejected_tag"])
    c["dispatch_scan"] = ask("Warehouse scan at packing", ["match", "mismatch", "none"])
    c["packing_photo"] = ask("Packing photo", ["shows_correct", "shows_problem", "none"])
    c["customer_proof"] = ask("Customer proof", ["video", "photo", "none"])
    c["delivery_proof"] = ask("Delivery proof", ["otp", "photo", "none"])
    c["tag_at_dispatch"] = ask("Tag attached at dispatch", ["yes", "no", "unknown"])
    c["order_value"] = int(input("Order value in rupees: ") or 0)
    c["past_disputes_90d"] = int(input("Customer's disputes in last 90 days: ") or 0)
    decision, reason, step = decide(c)
    print(f"\nSuggested: {decision}\nWhy: {reason}\nNext step: {step}\nDraft message: {MESSAGES[decision]}")
    ok = ask("Approve this decision?", ["y", "n"])
    note = input("Note (required if you change the decision): ").strip() if ok == "n" else ""
    log(c, decision, reason, ok == "y", note)
    print(f"Logged to {LOG}")

TESTS = [
    ("Wrong kurta, scan shows mismatch", dict(claim="wrong_item", dispatch_scan="mismatch", customer_proof="video", order_value=1650)),
    ("Wrong item, packing photo correct, customer has video", dict(claim="wrong_item", dispatch_scan="match", packing_photo="shows_correct", customer_proof="video", order_value=1650)),
    ("Same, small order", dict(claim="wrong_item", dispatch_scan="match", packing_photo="shows_correct", customer_proof="video", order_value=474)),
    ("Return refused for missing tag, no packing record", dict(claim="return_rejected_tag", customer_proof="photo", tag_at_dispatch="unknown")),
    ("Marked delivered, no proof", dict(claim="not_delivered", delivery_proof="none")),
    ("Serial disputer", dict(claim="damaged", packing_photo="shows_correct", customer_proof="photo", past_disputes_90d=4)),
]

if __name__ == "__main__":
    if "--test" in sys.argv:
        for name, c in TESTS:
            d, r, s = decide(c)
            print(f"- {name}\n    -> {d}: {r}")
    else:
        interactive()
