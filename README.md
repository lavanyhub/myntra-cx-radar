# Myntra CX Radar

Finds what makes Myntra customers angry, spots unusual weeks early, and suggests fixes, using **7,204 real Google Play complaints** (1–3 stars, 10 Sept to 31 Dec 2026).

Built as a portfolio project for the Myntra Business Analyst Intern (Customer Experience) role. Not affiliated with Myntra.

**Live public dashboard:** https://lavanyhub.github.io/myntra-cx-radar/ · **Packing check:** https://lavanyhub.github.io/myntra-cx-radar/packing-check.html

Updated every night at 9 PM India time by GitHub Actions (`.github/workflows/daily.yml` → `cloud_run.py`). The public version keeps only text-free data (`data_public/events.csv`: date, rating, problem, sub-reasons), never the review texts.

## Use it with your own data

Everything runs on one computer; nothing is uploaded. Two ways in:

**1. Complaint text** (support tickets, chats, survey comments), any column names:
```
python import_data.py --file tickets.csv --date-col created_at --text-col description --rating-col csat --name tickets
```
Builds `workspaces/tickets/dashboard.html` with tags, weekly spikes and the live view. The keyword rules were written for app reviews, so tag ~50 rows by hand first and adjust `tagger.py` for ticket wording.

**2. Orders and returns: Returns Radar** ([demo](https://lavanyhub.github.io/myntra-cx-radar/returns-radar.html)). One row per order; `order_date` and `returned` are required, and `return_date`, `return_reason`, `brand`, `warehouse`, `courier`, `city`, `category`, `payment` add breakdowns. Rename columns with `--map`:
```
python returns_radar.py --file orders.csv --map created_at:order_date,brand_name:brand,is_returned:returned
```
- **Fair comparison:** only returns within 2 days of the order are counted, for orders at least 2 days old, so recent orders aren't flattered by returns that haven't arrived yet.
- **Alerts per segment:** last 3 order days vs the 28 before, z ≥ 3, 15+ returns and 1.3× the usual rate, with the return reason that rose most and the number of extra returns.
- **No double counting:** a weaker alert is re-tested without the orders of stronger alerts; if the rise disappears it is marked "explained".

**Demo check.** `demo/generate_demo_orders.py` makes 94,127 **fake** orders (invented brands, not Myntra data) with two planted problems. The radar found both on its own: brand *Northwind Denim* (17.9% vs 10.7%, mostly size and fit) and warehouse *WH-Nagpur* (11.7% vs 8.1%, mostly wrong items). A third alert, courier *Ekart*, was correctly marked as explained by those two (z fell from 3.1 to 0.4).

## Rules or a trained model?

Tested on 300 more reviews that the rules were never tuned on (`train_model.py`, 5-fold cross-validation, labels by Claude):

| Tagger | Accuracy |
|---|---|
| Keyword rules | 70% |
| Trained model (TF-IDF + logistic regression) | 66% |
| Hybrid: model when confident, rules otherwise | 72% |

The model is far better on delivery (93% vs 79%) but weak on small groups like rejected returns and quality, which have too few examples. The hybrid's 2-point gain is about 6 reviews, too small to trust, so the rules stay. More labelled examples of the small groups is the next step.

## What's real and what's a prototype

| Part | Status |
|---|---|
| Complaint data, tagging, weekly trends, spike alerts, dashboard | **Real data** |
| Daily run that collects new reviews and alerts on Telegram | **Working**, runs on real new reviews |
| Dispute desk (`disputes/desk.py`) | **Prototype**: the policy is designed from 256 real rejected-return complaints, but real Myntra decisions aren't available to test it against |
| Packing check (`wrong_item/checker.html`) | **Prototype**: real barcode scan and colour check with a webcam, on test orders |

## Main findings

1. **Myntra-side cancellations cause about 13% of all complaints.** They show up as a delivery complaint, then often a refund complaint.
2. **A wrong item often ends in a rejected return.** 14% of wrong-item complaints say the return was then refused; 38% of rejected returns are about missing tags.
3. **Exchanges fail more than returns.** 45% of pickup complaints are about exchanges.
4. **Delivery complaints jumped** from about 25% of complaints in late September to 37–41% from mid-October (festive season) and stayed there.

Full write-up with evidence and recommendations: see the project doc.

## How it works

```
Google Play reviews -> clean (no names, masked numbers) -> tag one problem each (keyword rules)
  -> weekly share per problem -> flag unusual weeks -> explain the spike -> alert + dashboard
```

**Why keyword rules, not AI, for tagging.** On 20 unseen reviews: rules matched hand tags 18/20 in under 1 ms each; llama3.1 8B 17/20 at 6.3 s each; llama3.2 3B 14/20. Same accuracy, thousands of times faster.

**Why no AI in the alerts by default.** gemma3:1b summaries were vague or wrong (it called a login spike "crashes"). Alerts instead show which sub-reason rose and real customer quotes. Turn gemma on with `CX_AI=1`.

**Live check (last 3 days).** Each problem's share in the last 3 days is compared with the 28 days before using a two-proportion z-score. Alert = z ≥ 2.5 with 10+ complaints; Watch = z ≥ 1.5. This catches a rise within days instead of waiting for the week to end. The dashboard's Live section shows these scores and complaints per day, and reloads itself every 30 minutes.

**Spike rule.** A week is flagged when a problem's share beats its own earlier average + 2 standard deviations, with 20+ complaints. With about 140 checks, a few flags happen by chance, so every alert is read before acting. Of 4 historical flags, 3 were real and 1 was noise.

## Run it

```
pip install google-play-scraper
python run_daily.py            # collect new reviews, tag, find spikes, alert, rebuild dashboard
python run_daily.py --offline  # rebuild from saved data only
python disputes/desk.py --test # dispute policy on 6 example cases
```

Open `outputs/dashboard.html` and `wrong_item/checker.html` in a browser.

**Telegram alerts:** create a bot with @BotFather, then set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` before running. Without them the alert is saved to `outputs/latest_alert.txt`.

## Files

| File | What it does |
|---|---|
| `tagger.py` | One tag per complaint, rules checked in priority order |
| `store.py` | Load, save, collect new reviews |
| `analysis.py` | Weekly trend, spike detection, spike explanation, breakdowns |
| `dashboard.py`, `dashboard_template.html` | Builds the dashboard page |
| `run_daily.py` | The daily pipeline |
| `helpers.py` | Optional gemma summaries, Telegram |
| `disputes/desk.py` | Evidence-based dispute decisions with human approval and a log |
| `wrong_item/checker.html` | Barcode and colour check before shipping, saves packing photos |

## Limits

- Reviews show what made people angry enough to write, not how often each problem happens. Size and fit is under 1% of complaints though it's a common return reason.
- No order, brand, SKU or city data, so causes come from what customers wrote.
- Tagging accuracy is roughly 65–90% depending on the sample.
- Raw review text is not published here; Google Play's terms limit reuse.


## Delivery Radar (prototype on fake data)

Live page: https://lavanyhub.github.io/myntra-cx-radar/delivery-radar.html

Delivery is the biggest complaint group in the real reviews (about 37% of Myntra's complaints in December 2026). Inside it: cancelled by Myntra 29%, late or date pushed back 29%, agent behaviour or no call 14%, marked delivered but not received 10%. Delivery Radar has one check per problem, and ranks them by money, not by count:

| Check | Finds | Money angle |
|---|---|---|
| Stuck parcels | No new scan for 1.5x longer than usual on that hub and courier (+6 h); grouped by hub, says if the hub or one courier is the cause | Each saved parcel avoids two-way shipping, a support contact and a lost order |
| False "delivered" | Agents whose delivery scans are > 500 m from the address and later get "never received" claims | Refunds with GPS proof can be charged back to the courier |
| Fake "not reachable" | Agents marking "not reachable" with no call logged, or the customer replying "No, nobody tried" | A trip Myntra paid for that didn't happen, and orders that went back to the warehouse |
| Seller cancellations | Sellers cancelling at 2x their usual rate (z >= 3) | Lost margin plus wasted marketing on the cancelled order |

Costs (shipping per trip, support contact, margin...) are editable on the page; they are guesses, not Myntra's numbers.

**The data is fake.** `demo/generate_shipments.py` makes ~90,000 invented orders with four planted problems (HUB-Lucknow stuck from 29 Dec; agents SW-PUN-03/07 false deliveries; NL-DEL-04/09 fake attempts; Urban Loom and Kavya Ethnic cancelling). The radar finds all four and raises no other alerts.

Run it on your own export: `python delivery_radar.py --file shipments.csv --name mydata` (column list on the page).


## Brand Returns Desk (prototype on fake data)

Live page: https://lavanyhub.github.io/myntra-cx-radar/brand-returns.html

Follows a return spike from detection to a checked fix:

1. **Baseline and daily spikes:** return % by brand and business type against the platform and the category, plus a log of every spike.
2. **Evidence pack per brand:** drill-down by style, size, city, pincode, new or repeat customer, payment and warehouse. A cause is named only if one style holds at least half of the extra returns and the brand is no longer a spike without it. Serial returners and warehouse errors are kept apart from brand problems.
3. **Action tracker and before/after:** each fix is compared with similar brands over the same days, and flagged if the problem comes back.

**The data is fake.** Planted: a live size-chart error, a fixed size-chart error, a catalogue mismatch that comes back, a warehouse packing error and 35 serial returners. All of them are found (34 of the 35 customers), plus one false alarm, Pebble Steps, where it names no cause.

**Tested on fresh data:** `python demo/stress_test.py 12` makes 12 new datasets it was not tuned on. It found 48 of 48 planted spikes with the right cause, and the bad warehouse 12 of 12 times. It also raised 25 false alarms (about 2 per dataset), 2 of them with a wrong cause named. The planted problems are large; in simulation the brand rule catches 93% of 8-point jumps but only 45% of 4-point ones.

**What testing changed:** the first version missed a problem hidden in one style of a normal-looking brand, so styles are now checked separately with a stricter threshold. A fresh dataset then showed a chance blip getting a confident cause, so the return reason must now have jumped too.

Run: `python demo/generate_demo_orders.py`, then `python brand_desk.py --demo`, or `python brand_desk.py --file orders.csv --actions brand_actions.csv`.
