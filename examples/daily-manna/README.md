<p align="center">
  <img src="images/header.png" alt="Daily Manna: a digital twin of a sourdough micro-bakery" width="100%">
</p>

# Daily Manna: a sourdough twin built from real production data

A digital twin of a one-person sourdough bakery. It is built from the **proof**
app's production database (Railway, read-only snapshot, 2026-12-11) and covers
the orders from Oct 2 to Dec 12, 2026.

The twin answers four questions:

1. Where does the bread actually wait?
2. When should each batch be mixed?
3. What breaks first if orders double?
4. What does one loaf really cost?

**Short answer:** the bottleneck is the clock, not the equipment. A batch takes
about 31 hours, and the baker works three short windows a day with Sunday off.
A better mix time for each drop day gets more loaves out on time, fresher, and
with much less over-proofed dough. It needs no new equipment.

| | Today's habit | Best mix rule |
|---|---:|---:|
| Loaves on time | 93.5% | **96.9%** |
| Loaves baked more than 24 h early | 17.4% | **9.4%** |
| Batches over-fermented | 46.0% | **10.2%** |
| Hands-on hours a week | 9.3 | 8.7 |

Typical week of 49 loaves, 20 runs each.

---

## Contents

- [The data](#the-data)
- [How the pieces fit](#how-the-pieces-fit)
- [The process model](#the-process-model)
- [Findings](#findings)
- [Optimization: when to mix](#optimization-when-to-mix)
- [Growth: what breaks at 2x](#growth-what-breaks-at-2x)
- [Money: cost per loaf](#money-cost-per-loaf)
- [The twinflow run viewer](#the-twinflow-run-viewer)
- [Assumptions](#assumptions)
- [Data problems found in the proof app](#data-problems-found-in-the-proof-app)
- [Run it](#run-it)

---

## The data

| Item | Value |
|---|---|
| Loaves sold | 442 (105 retail pre-order, 337 wholesale) |
| Revenue | $5,060 ($1,390 retail, $3,670 wholesale) |
| Wholesale accounts | Corner Cafe (207 loaves), Main Street Coffee (130) |
| Batches baked | 125 (3.3 loaves per batch on average) |
| Ingredient purchases | $859 |
| Best sellers | Original 197, Roasted Garlic Rosemary 79, Pumpkin 62, Jalapeño Cheddar 43 |
| Typical week now | 49 loaves: Sat 18, Wed 12, Tue 8, Mon 6, Fri 5 |

Customer and wholesaler names are replaced with example names. Retail
customers are stored as IDs only. No contact details or secrets are in `data/`.

<p align="center">
  <img src="images/demand-weekly.png" alt="Loaves sold per week, wholesale and retail" width="80%">
</p>

Wholesale is the steady base. Retail jumps around holidays: Thanksgiving week
had 36 retail loaves.

<p align="center">
  <img src="images/demand-by-day.png" alt="A typical week by delivery day" width="62%">
</p>

Saturday carries more than a third of the week. Thursday has no drops.

---

## How the pieces fit

```mermaid
flowchart LR
    DB[("proof app<br/>Postgres on Railway")] -->|"read-only export<br/>(railway ssh + psql)"| CSV["data/*.csv<br/>snapshot"]
    CSV --> B["build.py"]
    B --> M["model.yaml<br/>process + resources"]
    B --> P["plans/*.csv<br/>orders to bake"]
    B --> V["variants/*.yaml<br/>what-ifs"]
    M & P & V --> TF{{"twinflow run<br/>20 runs each"}}
    TF --> A["analyze.py<br/>scenarios + money"]
    TF --> S["mix_search.py<br/>best mix time"]
    A & S --> R["results/*.json, *.csv"]
    R --> C["charts.py"] --> I["images/*.png"]
```

| Script | What it does |
|---|---|
| `build.py` | Reads `data/`, writes the model, every plan and every what-if |
| `analyze.py` | Runs 21 scenarios, then works out on-time, freshness, over-ferment, waits and cost per loaf |
| `mix_search.py` | Tries 7 mix times for each drop day and keeps the best |
| `charts.py` | Draws the charts on this page from `results/` |
| `header.py` | Sets the title over the header art |

---

## The process model

Every bread uses the Original recipe's steps from the app. It is the only
recipe that has steps.

```mermaid
flowchart LR
    mix["Mix + 4 folds<br/>16 min · baker"] --> bulk["Bulk ferment<br/>15 h · clock"]
    bulk --> pre["Preshape<br/>10 min per 6 · baker"]
    pre --> rest["Bench rest<br/>30 min · clock"]
    rest --> shape["Shape<br/>10 min per 6 · baker"]
    shape --> proof["Cold proof<br/>12 h · fridge"]
    proof --> score["Score + load<br/>1 min · baker"]
    score --> bake["Bake<br/>35 min · oven"]
    bake --> cool["Cool<br/>2 h · rack"]
    cool --> pack["Package<br/>5 min per 6 · baker"]

    classDef hand fill:#f47230,color:#fff,stroke:#f47230
    classDef clock fill:#e8edf4,color:#191919,stroke:#c9d3df
    class mix,pre,shape,score,pack hand
    class bulk,rest,proof,bake,cool clock
```

Orange steps need the baker on shift. Gray steps run on the clock.

- One chain per bread. All breads share one baker, one bench, the bulk tubs, the garage fridge, two ovens and the cooling rack.
- Mix and bulk run once per batch. After `shape`, each loaf moves on its own.
- Baker hours are Mon-Sat 04:00-11:00, 13:00-15:00 and 18:00-20:00. They come from the times batches were started and finished in the app. The app's own setting (04:00-09:00) is a what-if.
- Ferments and hand work vary by +/-10% from run to run.

<p align="center">
  <img src="images/batch-clock.png" alt="One batch from mix to package" width="90%">
</p>

One batch takes about 31 hours from mix to bag. Only about one hour of that is
hands-on. So the question is never "is the baker busy?" It is "is the baker
there when the dough is ready?"

---

## Findings

### 1. Bread waits for the baker's hours, not for equipment

<p align="center">
  <img src="images/where-loaves-wait.png" alt="Hours batches spent queued, by what they waited for" width="80%">
</p>

In a typical week, batches spend 75 hours in total waiting for the baker. They
wait less than 1 hour for an oven. The fridge, the tubs and the rack never
cause a wait.

<p align="center">
  <img src="images/baker-hours.png" alt="Hands-on hours per week against hours on shift" width="80%">
</p>

The baker is not overloaded. Hands-on work is 9 hours a week today and 14 hours
at double volume, against 66 hours on shift. The waits come from timing: dough
finishes bulk at 3 AM, or a proof ends at noon between the windows.

### 2. The evening window carries the week

| Real Oct-Dec replay | On time |
|---|---:|
| Observed hours (04-11, 13-15, 18-20) | 82.0% |
| App setting only (04-09) | 31.6% |

| Typical week | On time |
|---|---:|
| All three windows | 93.5% |
| No 6-8 PM window | 38.3% |

The short evening window is where most dough gets shaped and put in the fridge.
Without it, on-time falls by more than half.

### 3. Monday and Tuesday drops are the hard ones

Sunday is off. A Monday drop has to be mixed on Friday or Saturday and wait
over the weekend. The week timeline shows this:

<p align="center">
  <img src="images/week-timeline.png" alt="Every batch in one week, mix to package" width="100%">
</p>

Each row is one batch. Orange ticks are hands-on steps. Bulk (gray) and cold
proof (light blue) run on the clock. A gap after a bar is a batch waiting for
the next shift. Monday and Tuesday batches sit in the fridge over Sunday.

### 4. Starter never ran out

Starter was modeled as a 6 kg jar that takes 10 h to refeed. No run, even at
2x, had a batch wait for starter.

---

## Optimization: when to mix

Today's habit is to mix at 4 AM two days before the bake. The twin tried 7 mix
times for each drop day:

| Days before the drop | Mix times tried |
|---|---|
| 3 days | 04:00, 13:00, 18:00 |
| 2 days | 04:00, 13:00, 18:00 |
| 1 day | 04:00 |

Each choice was scored on three things at once:

- **On time:** the loaf is packed before its due time.
- **Stale:** the loaf was baked more than 24 h before its due time.
- **Over-fermented:** the dough sat more than 2 h at room temperature after bulk ended, waiting for the baker to preshape.

Score = on-time % minus stale % minus over-ferment %. The over-ferment term
matters. A score without it finds "on time" plans where dough sits 19 hours on
the counter. No baker would use that dough.

<p align="center">
  <img src="images/mix-tradeoff.png" alt="On time, stale and over-ferment for each mix rule" width="100%">
</p>

Every single fixed rule gives up something. Mixing late (6 PM, two days out)
keeps bread fresh, but half the loaves are late. Mixing early (6 PM, three days
out) is on time, but 72% of loaves are a day old. The best rule picks a
different time for each drop day:

| Drop day | Mix |
|---|---|
| Monday | **Friday 6 PM** |
| Tuesday | **Saturday 4 AM** |
| Wednesday | **Monday 1 PM** |
| Friday | **Wednesday 6 PM** |
| Saturday | **Thursday 1 PM** |

| Typical week | Today's habit | Best rule |
|---|---:|---:|
| Loaves on time | 93.5% | **96.9%** |
| Late loaves (average) | 3.2 | 1.5 |
| Baked more than 24 h early | 17.4% | **9.4%** |
| Batches over-fermented | 46.0% | **10.2%** |

The plan files are `plans/typical-week-best-mix.csv`,
`plans/growth-1.5x-best-mix.csv` and `plans/growth-2x-best-mix.csv`.

---

## Growth: what breaks at 2x

The growth plans scale the typical week to 78 loaves (1.5x) and 98 loaves (2x).
All use the best mix rule.

<p align="center">
  <img src="images/growth-fixes.png" alt="On time at 2x volume with each fix" width="85%">
</p>

| Scenario | On time | Stale | Over-ferment | Hands-on h/wk |
|---|---:|---:|---:|---:|
| Today (49 loaves) | 96.9% | 9.4% | 10.2% | 8.7 |
| 1.5x (78 loaves) | 96.9% | 8.7% | 9.5% | 11.3 |
| 2x (98 loaves) | 87.6% | 8.3% | 10.9% | 13.3 |
| 2x + 3 loaves per oven | 90.2% | 8.3% | 10.9% | 13.3 |
| 2x + a third oven | 90.6% | 8.3% | 10.9% | 13.4 |
| 2x + a second baker | 88.9% | 8.4% | 10.7% | 13.4 |
| 2x + one long day 04-20 | 91.2% | 9.6% | 19.1% | 13.5 |
| 2x + Sunday 6-8 PM | 89.6% | 16.2% | 10.9% | 13.3 |
| 2x with a 24-banneton fridge | 82.6% | 8.3% | 10.9% | 13.3 |
| 2x without the evening window | 8.7% | 0.0% | 54.1% | 13.5 |

What this says:

- **1.5x fits with no change.** The best mix rule holds 96.9% on time.
- **At 2x, more oven room adds about 3 points.** It does not close the gap.
- **A second baker adds little.** Labor hours are not the limit. Being there at the right time is.
- **One long day (04-20) is on time but hurts the dough.** Over-ferment nearly doubles, because the gaps move instead of closing.
- **A small fridge is the one equipment change that hurts.** At 24 bannetons, Saturday's proofing loaves do not fit.
- **The evening window is still the thing that matters most.**

---

## Money: cost per loaf

<p align="center">
  <img src="images/cost-per-loaf.png" alt="Cost per loaf by bread: ingredients, labor, oven" width="85%">
</p>

| Per Original loaf | Value |
|---|---:|
| Ingredients + bag (purchase prices) | $1.35 |
| Labor (hands-on time from the twin x $20/h) | $3.80 |
| Oven power (3.5 kW average, preheat shared) | $0.17 |
| Oven wear ($4,000 over 8 years) | $0.38 |
| **All-in cost** | **$5.69** |
| Retail price / margin | $12.00 / $5.78 (after card fee) |
| Wholesale price / margin | $10.00 / $4.31 |

- Labor is the biggest cost, about two thirds of the total. Time saved at the bench is worth more than cheaper flour.
- Wholesale earns about $1.50 less per loaf than retail. It still makes 3 of every 4 loaves.
- Jalapeño Cheddar shows $4.89 of ingredients per loaf. That is likely a yield error in the app (see below), not a real cost.
- Card fees are estimated at 2.9% + $0.30, because the app records $0 for every order.

---

## The twinflow run viewer

Every `twinflow run` writes a `report.html` next to its results. These are from
the typical week with the best mix rule, 20 runs.

<p align="center">
  <img src="images/app-answer.png" alt="twinflow run viewer: the answer page" width="100%">
</p>

The first page answers one question: will my orders finish on time? Here, 98%
of orders do, with 0.3 late orders in a normal run.

<p align="center">
  <img src="images/app-orders-at-risk.png" alt="twinflow run viewer: orders at risk" width="100%">
</p>

The orders-at-risk page sorts every order by its chance of being late. The
Saturday batches are the most at risk, at 5% to 15%.

The viewer also shows how busy each step is. In this bakery every step is under
1% busy, so its choke-point page says "has room" everywhere. That is true for
the equipment. The real limit is when the baker is there, which the wait and
timeline charts above show.

---

## Assumptions

The app does not hold these numbers. All are in `ASSUMPTIONS` at the top of
`build.py`, except where noted.

| Assumption | Value | What-if |
|---|---|---|
| Loaves in the ovens at once | 4 (2 per oven) | `oven-2-slots`, `oven-6-slots`, `oven-8-slots` |
| Fridge bannetons | 48 | `fridge-24` |
| Bulk tubs | 14 (app lists 1 food bin) | none needed: tubs never queue |
| Starter on hand | 6 kg, 10 h to refeed | never ran out in any run |
| Ferment and hand-work spread | +/-10% | |
| Oven average draw | 3.5 kW (app: 10 kW nameplate) | |
| Over-ferment limit | 2 h at room temperature after bulk | `OVERFERMENT_GRACE_S` in `analyze.py` |
| Labor rate | $20/h (the bakery's own setting) | |

The 12 what-ifs in `variants/` are `oven-2-slots`, `oven-6-slots`,
`oven-8-slots`, `fridge-24`, `app-hours`, `no-evening`, `second-baker`,
`oven-6-second-baker`, `afternoon-13-17`, `evening-17-21`, `straight-04-20` and
`sunday-evening`.

---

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
- The app's work hours (04:00-09:00) do not match when work is really done.

---

## Run it

```bash
python examples/daily-manna/build.py               # data -> model.yaml, plans/, variants/
python examples/daily-manna/analyze.py --reps 20   # 21 scenarios + money -> results/
python examples/daily-manna/mix_search.py          # best mix time per drop day
python examples/daily-manna/charts.py              # results -> images/
twinflow run examples/daily-manna/model.yaml \
  --plan examples/daily-manna/plans/typical-week-best-mix.csv --reps 20 --orders
```

To refresh the data, re-export the CSVs in `data/` from the proof database
(read-only), then rerun the scripts in order.

| Plan | What it is |
|---|---|
| `replay.csv` | Every real batch, Oct 3 to Dec 12, with its real due time |
| `busy-week.csv` | The real week of Nov 9 (42-loaf Saturday) |
| `typical-week.csv` | One forward week from the last 6 weeks of orders |
| `growth-1.5x.csv`, `growth-2x.csv` | The typical week with more loaves |
| `*-mix-*.csv` | The same orders mixed at 1 PM, 6 PM, or 6 PM three days out |
| `*-best-mix.csv` | The same orders with the best mix rule |

### The header image

`header.py` sets the title over `images/header-art.jpg`. Make that art with
Nano Banana (the Gemini image model) and a key in `GEMINI_API_KEY` (here it is `GOOGLE_GEMINI_API_KEY`):

```bash
GEMINI_API_KEY="$GOOGLE_GEMINI_API_KEY" python ~/.claude/skills/generate-image/scripts/generate_image.py \
  "Wide cinematic photo of a rustic sourdough bakery bench at dawn: scored dark-crusted boules on linen, flour dust, a jar of bubbly starter, warm window light from the right, faint blueprint lines and glowing data points over the scene. Left half dark and empty for a title. No text." \
  --aspect 21:9 --size 2K -o examples/daily-manna/images/header-art.jpg
python examples/daily-manna/header.py
```

With no art file, `header.py` uses a plain warm gradient.
