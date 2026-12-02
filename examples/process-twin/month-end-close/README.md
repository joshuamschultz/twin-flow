# Month-end close

**The question: will the books close by the deadline, and what breaks it?**

Lakeview Components is an invented parts maker. Every month it must reconcile about 90 accounts
and close the books by day 6. Two staff accountants pull each subledger and reconcile. Some
accounts need an adjusting entry. The senior accountant reviews. The controller signs off.

It is Monday, January 4. The December close has 21 accounts still open and the deadline is
Friday, January 8. The senior accountant is at a training day on January 5. The controller is
off site on January 6. Will it close in time?

## What is in this folder

| File | What it is |
|---|---|
| `steps.csv` | The five steps, who does each, and how long. |
| `process.json` | The canvas made from the steps. |
| `twin.yaml` | The people, their rates, a contract accountant, and the option to compare. |
| `state.yaml` | The date, the open accounts, and the table of days a lane is closed. |
| `data/open-accounts.csv` | 21 open accounts, each with its step, hours left, and the January 8 due date. |
| `data/calendar-exceptions.csv` | Days a lane is closed: who, from, to, reason. |
| `whatifs/` | Three single questions: a staff accountant is out, subledgers come late, an acquisition adds accounts. |

The project was made with:

```
twinflow process new examples/process-twin/month-end-close --steps examples/process-twin/month-end-close/steps.csv --name "Month-end close" --per-month 90
```

After that, `twin.yaml` was edited by hand: real hours for each lane and a contract accountant.

## 1. Check the folder

```
$ twinflow process check examples/process-twin/month-end-close
Ready to run. Office process, counted in jobs.
1 thing to check later:
  - twin.yaml resources.contract_accountant: The numbers for contract_accountant are guesses. Fix: You can run now. Check the numbers when you can.
6 key numbers are guesses. Run setup in the workspace or edit twin.yaml.
What-ifs: acquisition, late-subledgers, staff-out
```

The contract accountant numbers are guesses. Replace them with a real quote.

## 2. Will we close by January 8?

The forecast plays the open accounts forward. It knows the two days when a lane is closed.

```
$ twinflow process run examples/process-twin/month-end-close --question forecast --runs 3
All 21 open jobs look on time.
  On time: 21 of 21
  Queue clears about 2027-01-08
  Most work waiting: staff-accountant
  Saved: examples/process-twin/month-end-close/runs/20261201-231845-forecast
```

All 21 accounts look on time. The queue clears on January 8, the deadline day. There is no room to spare.

## 3. What does one account cost?

```
$ twinflow process run examples/process-twin/month-end-close --question analysis --runs 3
One job costs $140 and takes 3 working days.
  Cost per job: $140
  Working days start to end: 3 (9 in 10 within 4)
  Busiest: staff-accountant at 93%
  Note: The canvas lead time (2 working days) is the slowest path, through steps only some jobs take (Post an adjusting entry). Most jobs skip them, so the twin's typical job (3 days) can be faster.
  Saved: examples/process-twin/month-end-close/runs/20261201-231853-analysis
```

One account costs about $140 and the staff accountants are 93% busy in close week.

## 4. Would a contract accountant help?

```
$ twinflow process run examples/process-twin/month-end-close --question improve --runs 3 --days 25
Keep today's process: no change adds money and passes both checks.
  Cost per job: $140
  Working days start to end: 3 (9 in 10 within 4)
  Gain a month vs today: $0
  Busiest: staff-accountant at 92%
  Note: The canvas lead time (2 working days) is the slowest path, through steps only some jobs take (Post an adjusting entry). Most jobs skip them, so the twin's typical job (3 days) can be faster.
  Saved: examples/process-twin/month-end-close/runs/20261201-231902-improve
```

A contract accountant does not add money here. The close is a timing problem, not a cost problem.

## 5. What if a staff accountant is out?

`whatifs/staff-out.yaml` takes one of the two staff accountants away from January 5 to January 7. `whatifs/late-subledgers.yaml` makes each subledger take 1 to 3 days to land.

```
$ twinflow process run examples/process-twin/month-end-close --question forecast --runs 3 --whatif whatifs/staff-out.yaml
5 of 21 open jobs may be late.
  On time: 16 of 21
  Likely late: 5
  Queue clears about 2027-01-11
  Most work waiting: staff-accountant
  Saved: examples/process-twin/month-end-close/runs/20261201-231905-forecast-staff-out
```

```
$ twinflow process run examples/process-twin/month-end-close --question forecast --runs 3 --whatif whatifs/late-subledgers.yaml
All 21 open jobs look on time.
  On time: 21 of 21
  Queue clears about 2027-01-08
  Most work waiting: staff-accountant
  Saved: examples/process-twin/month-end-close/runs/20261201-231908-forecast-late-subledgers
```

One staff accountant out for three days puts 5 accounts at risk. Late subledgers change nothing here, because the first steps have slack.

## 6. Put the three forecasts side by side

```
$ twinflow process compare examples/process-twin/month-end-close/runs/*-forecast examples/process-twin/month-end-close/runs/*-forecast-staff-out examples/process-twin/month-end-close/runs/*-forecast-late-subledgers
20261201-231845-forecast has the fewest likely late: 0.
                    20261201-231845-forecast                  20261201-231905-forecast-staff-out        20261201-231908-forecast-late-subledgers  
                    forecast                                  forecast                                  forecast                                  
On time             100%                                      76%                                       100%                                      
Queue clears, days  4                                         5                                         4                                         
  20261201-231845-forecast: All 21 open jobs look on time.
  20261201-231905-forecast-staff-out: 5 of 21 open jobs may be late.
  20261201-231908-forecast-late-subledgers: All 21 open jobs look on time.
```

The on-time share drops from 100% to 76% when a staff accountant is out. Plan cover for that week.

## Try your own

- Put your own open accounts in `data/open-accounts.csv` and set each `due_date` to your deadline.
- Add your holidays and time off to `data/calendar-exceptions.csv`.
- Change `people` and `available` in `twin.yaml` to match your team in close week.
- Run `twinflow process run examples/process-twin/month-end-close --question improve` with no `--runs` for the full answer. It takes a few minutes.

All names and numbers here are invented. Runs write to `runs/`, which git ignores.