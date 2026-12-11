# Daily Manna: a sourdough twin built from real production data

A digital twin of a one-person sourdough bakery, built from the **proof** app's
production database (Railway, read-only snapshot, 2026-12-11). It covers the
10 weeks from Oct 2 to Dec 12, 2026.

## What is in the data

| Item | Value |
|---|---|
| Loaves sold | 442 (105 retail pre-order, 337 wholesale) |
| Revenue | $5,060 ($1,390 retail, $3,670 wholesale) |
| Wholesale accounts | Corner Cafe (207 loaves), Main Street Coffee (130) |
| Batches baked | 125 (3.3 loaves per batch on average) |
| Ingredient purchases | $859 |
| Best sellers | Original 197, Roasted Garlic Rosemary 79, Pumpkin 62, Jalapeño Cheddar 43 |
| Typical week now | 49 loaves: Sat 18, Wed 12, Tue 8, Mon 6, Fri 5 |

## How the twin works

- One chain per bread. All breads share one baker, one bench, the bulk tubs, the garage fridge, two ovens and the cooling rack.
- Every bread uses the Original recipe's process from the app. It is the only recipe with steps:
  mix 12 min + 4 coil folds, bulk 15 h, preshape, rest 30 min, shape, cold proof 12 h, score, bake 35 min, cool 2 h, package.
- Mix and bulk run once per batch. After `shape`, each loaf moves on its own.
- Waits (bulk, proof, bake, cool) run on the clock. Hands-on steps need the baker on shift.
- Baker hours: Mon-Sat 04:00-11:00, 13:00-15:00 and 18:00-20:00. These come from the times batches were started and finished in the app. The app's own setting (04:00-09:00) is a what-if.

## What the twin found

**1. The clock is the bottleneck, not the ovens, the fridge or your hours.**
The process takes about 28 hours from mix to oven. The work must land inside three short windows, and Sunday is off.

- Hands-on work is about 9 hours a week now, and about 14 hours at twice the volume.
- Ovens almost never have a queue, even at twice the volume (under 3 hours of waiting in a week).
- A 48-banneton fridge is enough. A 24-banneton fridge starts to cause late loaves at twice the volume.
- The 6 PM to 8 PM window matters most. Without it, on-time falls from 93% to 38%.
- With only the app's 4 AM to 9 AM day, the real Oct-Dec orders come out 32% on time.

**2. When you mix decides whether bread is on time and fresh.**
A loaf baked more than 24 hours before it is due counts as stale here.

| Mix rule (typical week) | On time | Baked over 24 h early |
|---|---|---|
| 4 AM, two days before (today's rule in the twin) | 93.5% | 17% |
| 6 PM, three days before | 99.4% | 72% |
| **Best rule per drop day (below)** | **98.5%** | **2%** |

The best rule:

| Drop day | Mix |
|---|---|
| Saturday | Thursday 1 PM |
| Friday | Wednesday 1 PM |
| Wednesday | Monday 1 PM |
| Tuesday | Monday 4 AM |
| Monday | Friday 6 PM |

**3. Monday drop-offs are the weak spot.**
Sunday is off, so Monday bread is either baked Saturday or late. At twice the volume, about half of Monday's loaves are late. A Sunday 6 PM to 8 PM hour does not fix it. A short Sunday morning, or moving the Monday drop to Tuesday, would.

**4. Twice today's volume still fits with one baker.**
With the best mix rule, 2x volume is 93% on time. A third oven or a second baker adds only 1 to 2 points, because the limit is timing.

**5. Money per loaf** (labor at the app's $20/hour, hands-on time only):

| Bread | Ingredients | All-in cost | Retail margin | Wholesale margin |
|---|---|---|---|---|
| Original | $1.35 | $5.69 | $5.78 at $12 | $4.31 at $10 |
| Roasted Garlic Rosemary | $2.26 | $6.60 | $5.87 at $13 | $5.40 at $12 |
| Cinnamon Sugar | $2.30 | $6.64 | $7.83 at $15 | $5.36 at $12 |
| Jalapeño Cheddar | $4.89 | $9.23 | $2.24 at $12 | $2.77 at $12 |

- Labor is the largest cost: about $3.80 a loaf. Oven power and wear add about $0.55.
- Each batch costs about 16 minutes of fixed hands-on time (mix and folds), whatever its size. The app shows 30 single-loaf Jalapeño Cheddar batches.
- Card fees: the app records $0 on all 51 paid orders. The twin assumes 2.9% + $0.30 (about $0.53 a retail loaf).

## Numbers the app does not hold (assumptions)

All are in `ASSUMPTIONS` at the top of `build.py`. Each has a what-if.

| Assumption | Value | What-if |
|---|---|---|
| Loaves in the ovens at once | 4 (2 per oven) | `oven-2-slots`, `oven-6-slots`, `oven-8-slots` |
| Fridge bannetons | 48 | `fridge-24` |
| Bulk tubs | 14 (app lists 1 food bin) | none needed: tubs never queue |
| Starter on hand | 6 kg, 10 h to refeed | never ran out in any run |
| Ferment and hand-work spread | +/-10% | |
| Oven average draw | 3.5 kW (app: 10 kW nameplate) | |

## Data problems found in the proof app

- Jalapeño Cheddar and Honey & Oat yield "1 loaf" from 1,000 g flour. Original makes 6 from 3,000 g, so these are likely 2 loaves. Their ingredient cost per loaf may be double the real figure.
- Roasted Garlic Rosemary yields 4 from 3,000 g flour, the same dough as 6 Original loaves.
- The Original recipe has no water line.
- On-hand stock is negative for flour, salt, cheddar, bread bags, sugar and cinnamon.
- Average cost is negative for rosemary, cheddar and maple syrup. The twin uses purchase prices instead.
- Equipment has no capacity set. The food bin count is 1.
- Only the Original recipe has process steps.
- Stripe fees are $0 on every paid order.
- Some batches are due the day before their bake date.

## Run it

```bash
python examples/daily-manna/build.py              # data -> model.yaml, plans/, variants/
python examples/daily-manna/analyze.py --reps 20  # all scenarios + money -> results/
python examples/daily-manna/mix_search.py         # best mix time per drop day
twinflow run examples/daily-manna/model.yaml --plan examples/daily-manna/plans/typical-week.csv --reps 20 --orders
```

To refresh the data, re-export the CSVs in `data/` from the proof database (read-only), then rerun `build.py`.

| Plan | What it is |
|---|---|
| `replay.csv` | Every real batch, Oct 3 to Dec 12, with its real due time |
| `busy-week.csv` | The real week of Nov 9 (42-loaf Saturday) |
| `typical-week.csv` | One forward week from the last 6 weeks of orders |
| `growth-1.5x.csv`, `growth-2x.csv` | The typical week with more loaves |
| `*-mix-*.csv`, `*-best-mix.csv` | The same orders mixed at other times |
