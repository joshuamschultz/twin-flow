# Customer onboarding

**The question: should an overseas team set up new accounts, or do the questions and the time zone cost more than they save?**

Bluebird Controls is an invented maker of control systems. It signs about 40 new customers a
month. A success manager runs the kickoff call. The customer sends their data. The onboarding
team sets up the account. A solutions engineer configures the devices. The success manager trains
the customer and checks that they go live.

The company is thinking about a team overseas, 10.5 hours ahead, to do the account setup at
$12 an hour. A question asked in the afternoon is answered the next morning. Is it worth it?

## What is in this folder

| File | What it is |
|---|---|
| `steps.csv` | The six steps, who does each, and how long. The customer step is outside. |
| `process.json` | The canvas made from the steps. |
| `twin.yaml` | The people, their rates, the overseas team, and the option to compare. |
| `state.yaml` | Where the new customers stand today, and the success manager who is out. |
| `data/open-onboardings.csv` | 15 customers in the middle of onboarding, each with its step and go-live date. |
| `whatifs/` | Three single questions: the overseas team asks more questions, a big sales month, customers are slow with data. |

The project was made with:

```
twinflow process new examples/process-twin/customer-onboarding --steps examples/process-twin/customer-onboarding/steps.csv --name "Customer onboarding" --per-month 40
```

After that, `twin.yaml` was edited by hand: real hours for each lane, the overseas team, and the option.

## 1. Check the folder

```
$ twinflow process check examples/process-twin/customer-onboarding
Ready to run. Office process, counted in jobs.
1 thing to check later:
  - twin.yaml resources.overseas_setup: The numbers for overseas_setup are guesses. Fix: You can run now. Check the numbers when you can.
6 key numbers are guesses. Run setup in the workspace or edit twin.yaml.
What-ifs: customer-slow-data, more-questions, sales-surge
```

The overseas numbers are guesses. Replace them with a real quote and a pilot.

## 2. When will the open customers go live?

```
$ twinflow process run examples/process-twin/customer-onboarding --question forecast --runs 3
1 of 15 open jobs may be late.
  On time: 14 of 15
  Likely late: 1
  Queue clears about 2026-12-18
  Most work waiting: success-manager
  Saved: examples/process-twin/customer-onboarding/runs/20261201-232027-forecast
```

14 of 15 open customers go live on time. The queue clears about December 18.

## 3. What does one onboarding cost?

```
$ twinflow process run examples/process-twin/customer-onboarding --question analysis --runs 3
One job costs $328 and takes 11 working days.
  Cost per job: $328
  Working days start to end: 11 (9 in 10 within 13)
  Busiest: solutions-engineer at 79%
  Saved: examples/process-twin/customer-onboarding/runs/20261201-232034-analysis
```

One onboarding costs about $328 and takes 11 working days. The solutions engineer is the busiest at 79%.

## 4. Is the overseas team worth it?

```
$ twinflow process run examples/process-twin/customer-onboarding --question improve --runs 3 --days 25
Use the overseas team sets up the account: $41.28 less per job, 0.6 days slower, nothing to pay back.
  Cost per job: $288
  Working days start to end: 11 (9 in 10 within 13)
  Gain a month vs today: $1,505
  Busiest: solutions-engineer at 74%
  Saved: examples/process-twin/customer-onboarding/runs/20261201-232044-improve
```

The overseas team saves $41 per customer and adds $1,505 a month. It makes a typical onboarding 0.6 days slower. The twin says use it.

## 5. What if the overseas team asks more questions?

`whatifs/more-questions.yaml` makes 6 setups in 10 come back with a question, not 3.

```
$ twinflow process run examples/process-twin/customer-onboarding --question improve --runs 3 --days 25 --whatif whatifs/more-questions.yaml
Use the overseas team sets up the account: $39.04 less per job, 0.8 days slower, nothing to pay back.
  Cost per job: $290
  Working days start to end: 12 (9 in 10 within 14)
  Gain a month vs today: $1,423
  Busiest: solutions-engineer at 74%
  Saved: examples/process-twin/customer-onboarding/runs/20261201-232051-improve-more-questions
```

```
$ twinflow process compare examples/process-twin/customer-onboarding/runs/*-improve examples/process-twin/customer-onboarding/runs/*-improve-more-questions
20261201-232044-improve costs the least: $288 per job.
               20261201-232044-improve                 20261201-232051-improve-more-questions  
               improve                                 improve                                 
Cost each      $288                                    $290                                    
Days, typical  11                                      12                                      
Days, 9 in 10  13                                      14                                      
Gain a month   $1,505                                  $1,423                                  
  20261201-232044-improve: Use the overseas team sets up the account: $41.28 less per job, 0.6 days slower, nothing to pay back.
  20261201-232051-improve-more-questions: Use the overseas team sets up the account: $39.04 less per job, 0.8 days slower, nothing to pay back.
```

Even with twice the questions, the overseas team still adds $1,423 a month. The price is one more working day. The risk is time, not cost.

## Try your own

- Put your own customers in `data/open-onboardings.csv`.
- Change `tz_offset_hours` and `question_rate` on `overseas_setup` to match your team.
- Try `whatifs/sales-surge.yaml` and `whatifs/customer-slow-data.yaml` with `--whatif`.
- Run `twinflow process run examples/process-twin/customer-onboarding --question improve` with no `--runs` for the full answer. It takes a few minutes.

All names and numbers here are invented. Runs write to `runs/`, which git ignores.