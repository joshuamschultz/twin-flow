# Write a custom engine

An engine is the world your twin plays. The built-in engines model a make-to-stock plant and a
job shop. If your world is not one of those, write your own in one Python file. The race, the
checker, the state maps and the reports then work on it with no change.

This page is the reference for the engine contract. For a first try, run the template:

```bash
twinflow new my-world --template custom-engine
twinflow extensions check my-world
twinflow policies race my-world --episodes 50
```

The template is a small bakery with two breads. Its files:

| File | What it is |
|---|---|
| `engines/bakery.py` | The world. About 60 lines. Copy it and change it. |
| `bakery.twin.yaml` | The capsule. `model.engine: bakery` picks the engine file. |
| `policies/bake_the_lowest.py` | A rule that bakes the bread that will run out first. |
| `README.md` | A short guide in plain words |

The source is `src/twinflow/templates/custom-engine/`.

## Where the engine lives

- Put one file in `engines/` in your project folder. The file name does not matter.
- The file holds a class named `Engine`.
- The file may set `NAME = "my_world"`. Without it, the file name (without `.py`) is the name.
  Each file needs its own name.
- The capsule picks the engine by name:

```yaml
model:
  domain: custom
  engine: bakery         # the NAME in engines/bakery.py
  horizon: 14
```

- `domain: custom` is required. A name that matches no engine file is an error. The message
  suggests a close name.
- A project file with the name of a built-in replaces the built-in.

## The contract

The code is `src/twinflow/engines/contract.py`. An engine class has this constructor and four
methods. The race and the checker call nothing else (except the optional `facts`).

| Member | Signature | What it does |
|---|---|---|
| `Engine(model)` | `model` is the `model:` block of the capsule, as a plain dict | Read your settings here. |
| `name` | a text attribute | The engine's name in messages |
| `start(seed, from_state=None)` | returns a `Snapshot` | Start an episode. The same seed must give the same dice. `from_state` is an optional saved snapshot to start from. |
| `actions(state)` | returns a non-empty tuple or list of action names (text) | What the player may do in this state |
| `step(action)` | returns a `Move` | Apply one action and move on |
| `done()` | returns `True` or `False` | Whether the episode is over |
| `facts()` | optional, returns a dict | Plain facts that policies can read. See [facts](#facts). |

One episode is: `start`, then `actions`, `step` and `done` in a loop. This is `run_episode`:

```python
state = engine.start(seed, from_state)
while not engine.done():
    action = decide(state)              # a policy picks one of engine.actions(state)
    move = engine.step(action)
    state = move.after
```

If a policy picks an action that `actions` did not offer, the run stops with an error that
names the action and the allowed list. A bad rule never runs silently.

Make your own randomness from the `seed` in `start`
(`numpy.random.default_rng(seed)`). Do not use global random numbers. A race gives every policy the
same seeds, so the same dice. That keeps the race fair.

## The records

The records are in `src/twinflow/state/records.py`. Every engine uses the same ones. Import them with
`from twinflow.state.records import Ledger, Move, Snapshot`.

### `Snapshot`: what the world looks like at one moment

| Field | Type | Meaning |
|---|---|---|
| `t` | number | Time |
| `period` | whole number | Step count |
| `stock` | name to number | Inventory for each thing |
| `setup` | name to thing id or `None` | What each machine is set up for |
| `queue` | name to whole number | Queue length at each place |
| `wip` | whole number | Work in progress |
| `open_orders` | whole number | Orders not yet filled |
| `labor` | name to whole number | People at each place |
| `extra` | name to number or text | Anything else your world needs |

Every number must be finite. A snapshot is read-only, and it has a `digest`: two equal snapshots
have the same digest. A bad field raises an error that names the field.

### `Move`: one step

| Field | Meaning |
|---|---|
| `index` | The step number |
| `before` | The `Snapshot` before the step |
| `action` | The action taken (text, or `None`) |
| `actor` | Who or what acted (text, or `None`) |
| `kind` | `period`, `decision` or `event` |
| `events` | Name to number: what happened, such as `demand.rye` or `sold.rye` |
| `after` | The `Snapshot` after the step |
| `ledger` | The dollars for this step |

### `Ledger`: dollars by cause

All six parts are positive numbers.

| Part | Meaning |
|---|---|
| `revenue` | Money in |
| `production` | Cost of making |
| `setup` | Cost of changeovers |
| `holding` | Cost of keeping stock |
| `lost_sales` | Cost of demand you could not fill |
| `late` | Cost of being late |

`ledger.total` is revenue less every cost. A race ranks policies by this, and it always shows the
dollars. Ledgers add up with `+`, and `sum()` works on them.

## Facts

`facts()` is optional. It returns a dict of plain facts about the world that do not change during
a run. Policies read them as `state.demand_rate`, `state.price` and so on. Use only these keys:

`products`, `family`, `abc`, `demand_rate`, `price`, `unit_cost`, `run_rate`, `max_storage`,
`holding_cost`, `lost_sale_cost`, `changeover`, `horizon`, `line`.

Any other key is an error. If you leave out `products`, the stock names of the first snapshot are
used. If you leave out `horizon`, the engine's `horizon` attribute is used.

## What the checker tests

`twinflow extensions check <project>` loads the engine and tests it. It:

1. Looks for the four methods. A missing one is named.
2. Builds the engine from the capsule's `model:` block.
3. Runs one short episode with random actions (up to `experiment.checker.samples`, 200 steps).
4. Tests each result: `start` returns a `Snapshot`, `actions` returns a non-empty list of text,
   `step` returns a `Move`, `done` returns `True` or `False`.

Each problem names the file and the line, and says how to fix it:

```text
error: engines/bakery.py line 14: Engine.done returned 'yes'. Fix: Make done() return True or False.
error: engines/bakery.py line 14: The Engine class has no done method. Fix: Add `def done(self, ...)` to the class; an engine needs start, actions, step, done.
```

A project with a broken engine does not open. The check also runs the policy files in the
project on states from the engine.

## Using it

| Command | What it does with a custom engine |
|---|---|
| `twinflow extensions check <project>` | Tests the engine and every extension file |
| `twinflow policies race <project> --episodes N` | Races the policies in `policies/`. Built-in policies are left out: they are written for make-to-stock twins. |
| `twinflow improve <project> --candidate FILE` | Tries a new policy against the ones you have |
| `twinflow states`, `twinflow markov` | Read the kept moves of a race |

Because a custom engine makes its own demand, a race gives each episode a start seed made from the
race seed. The capsule's own `experiment` block sets the seed and the race size. See
[the CLI reference](cli.md#twinflow-policies-listcheckrace-project).

Policies, rewards, views, features, demand files and observations are separate drop-in files.
They are in [Write a policy](how-to/write-a-policy.md) and
[Write a reward, view, feature or demand](how-to/write-a-reward-view-feature-or-demand.md).

## Rules for a good engine

- Make all randomness from `seed`. Same seed, same episode.
- Keep `actions(state)` small and always non-empty while `done()` is `False`.
- Put every dollar in the `Ledger`, split by cause. Do not hide cost in `events`.
- Do not change a `Snapshot`. Make a new one for each step.
- Keep each step fast. A race plays many episodes of your engine.
