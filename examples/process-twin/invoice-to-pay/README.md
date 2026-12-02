# Invoice to pay

**The question: would an AI agent that keys and matches invoices save money, or just move the mistakes?**

Harbor Ridge Pump Co. is an invented pump maker. It pays about 220 supplier invoices a month.
One clerk keys each invoice and checks it against the purchase order and the receiving
record (the "3-way match"). A mismatch goes to the AP lead. A department manager approves.
The controller releases the payment.

The company wants to know if an AI agent can do the keying and the match. The agent costs
$500 a month plus 40 cents a run. It gets some invoices wrong, and a wrong payment is
expensive to claw back.

## What is in this folder

| File | What it is |
|---|---|
| `steps.csv` | The seven steps, who does each, and how long. This started the project. |
| `process.json` | The canvas made from the steps, with each step marked as `computer` or `brain` work so an agent may take it. |
| `twin.yaml` | The people, their rates, the AI agent, and the option to compare. |
| `state.yaml` | Where the invoices stand today: the date, and the clerk who is out. |
| `data/open-invoices.csv` | 16 open invoices from the AP screen, each with its step and due date. |
| `whatifs/` | Two single questions: the clerk is out next week, and the agent gets better. |

The project was made with:

```
twinflow process new examples/process-twin/invoice-to-pay --steps examples/process-twin/invoice-to-pay/steps.csv --name "Invoice to pay" --per-month 220
```

After that, `twin.yaml` was edited by hand: real hours for each lane, the agent, and the option.

## 1. Check the folder

```
$ twinflow process check examples/process-twin/invoice-to-pay
Ready to run. Office process, counted in jobs.
1 thing to check later:
  - twin.yaml resources.invoice_agent: The numbers for invoice_agent are guesses. Fix: You can run now. Check the numbers when you can.
9 key numbers are guesses. Run setup in the workspace or edit twin.yaml.
What-ifs: agent-gets-better, clerk-out
```

The agent numbers are guesses. Replace them with the vendor quote and a real test.

## 2. When will today's invoices be paid?

```
$ twinflow process run examples/process-twin/invoice-to-pay --question forecast --runs 3
All 16 open jobs look on time.
  On time: 16 of 16
  Queue clears about 2026-12-08
  Most work waiting: ap-clerk
  Saved: examples/process-twin/invoice-to-pay/runs/20261201-232201-forecast
```

All 16 open invoices look on time. The clerk is out December 2 to 4, but the due dates leave room.

## 3. What does one invoice cost?

```
$ twinflow process run examples/process-twin/invoice-to-pay --question analysis --runs 3
One job costs $40 and takes 4 working days.
  Cost per job: $40
  Working days start to end: 4 (9 in 10 within 6)
  Busiest: ap-clerk at 83%
  Note: The run looked at 30 working days so each run has enough jobs.
  Note: The canvas lead time (4 working days) is the slowest path, through steps only some jobs take (Fix a mismatch). Most jobs skip them, so the twin's typical job (4 days) can be faster.
  Saved: examples/process-twin/invoice-to-pay/runs/20261201-232211-analysis
```

## 4. Is the agent worth it?

```
$ twinflow process run examples/process-twin/invoice-to-pay --question improve --runs 3 --days 25
Keep today's process: no change adds money and passes both checks.
  Cost per job: $40
  Working days start to end: 4 (9 in 10 within 6)
  Gain a month vs today: $0
  Busiest: ap-clerk at 84%
  Note: The canvas lead time (4 working days) is the slowest path, through steps only some jobs take (Fix a mismatch). Most jobs skip them, so the twin's typical job (4 days) can be faster.
  Saved: examples/process-twin/invoice-to-pay/runs/20261201-232231-improve
```

The answer today is no. At 4 mistakes in 100 the agent adds no money and lets more wrong payments through. The $500 a month does not come back. The twin also says where the line is:

```
$ twinflow process sweep examples/process-twin/invoice-to-pay --errors --runs 2
2 helper steps tested.
  agent-keys-and-matches: key-the-invoice by invoice_agent still pays with up to 1% mistakes (now 4%).
  agent-keys-and-matches: match-to-po-and-receipt by invoice_agent still pays with up to 2% mistakes (now 4%).
  Saved: examples/process-twin/invoice-to-pay/runs/20261201-232250-sweep-errors
```

Keying pays only if the agent makes about 1 mistake in 100 or fewer. The match step pays up to about 2 in 100. The agent is at 4 today.

## 5. What if the agent gets better?

`whatifs/agent-gets-better.yaml` sets the agent to 1 mistake in 100.

```
$ twinflow process run examples/process-twin/invoice-to-pay --question improve --runs 3 --days 25 --whatif whatifs/agent-gets-better.yaml
Use AI agent keys and matches, the clerk reviews: $1.26 less per job, 0.1 days faster, nothing to pay back.
  Cost per job: $39
  Working days start to end: 4 (9 in 10 within 6)
  Gain a month vs today: $287
  Busiest: ap-lead at 89%
  Note: The canvas lead time (4 working days) is the slowest path, through steps only some jobs take (Fix a mismatch). Most jobs skip them, so the twin's typical job (4 days) can be faster.
  Saved: examples/process-twin/invoice-to-pay/runs/20261201-232309-improve-agent-gets-better
```

Now the agent adds $287 a month and passes both checks. The agent's mistake rate is the number to measure first.

## 6. What if the clerk is out next week?

`whatifs/clerk-out.yaml` takes the one clerk away from December 7 to December 11. Run it
against the same state, then put the two forecasts side by side.

```
$ twinflow process run examples/process-twin/invoice-to-pay --question forecast --runs 3 --whatif whatifs/clerk-out.yaml
6 of 16 open jobs may be late.
  On time: 10 of 16
  Likely late: 6
  Queue clears about 2026-12-15
  Most work waiting: ap-clerk
  Saved: examples/process-twin/invoice-to-pay/runs/20261201-232312-forecast-clerk-out
```

```
$ twinflow process compare examples/process-twin/invoice-to-pay/runs/*-forecast examples/process-twin/invoice-to-pay/runs/*-forecast-clerk-out
20261201-232201-forecast has the fewest likely late: 0.
                    20261201-232201-forecast            20261201-232312-forecast-clerk-out  
                    forecast                            forecast                            
On time             100%                                62%                                 
Queue clears, days  5                                   10                                  
  20261201-232201-forecast: All 16 open jobs look on time.
  20261201-232312-forecast-clerk-out: 6 of 16 open jobs may be late.
```

One week without the clerk takes the on-time share from 100% to 62%. A back-up person, or the agent, is worth planning for.

## Try your own

- Open `data/open-invoices.csv` and put in your own open invoices.
- Change `rate`, `people` and `available` in `twin.yaml` to match your team.
- Change `error_rate` on `invoice_agent` to what a test of your invoices shows.
- Run `twinflow process run examples/process-twin/invoice-to-pay --question improve` with no
  `--runs` for the full answer. It takes a few minutes.

All names and numbers here are invented. Runs write to `runs/`, which git ignores.
