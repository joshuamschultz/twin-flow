# Build a supply-chain twin

![Two warehouses joined by a line of light, with a stock level marked on the near one](../images/headers/how-to-build-a-supply-chain-twin.webp)

This guide answers one question. Where should we set our reorder point so we do not run out, and we do not hold too much?

## What this does

It takes a floor that uses resin, with two stocks in a chain (a warehouse and a working stock). You change the reorder point and read how often the working stock ran empty.

## Before you start

- You did [Model your floor](model-your-floor.md).
- The folder `examples/supply-chain/` has the model. It is explained in [Supply chain and inventory](../supply-chain.md).
- The folder `docs/how-to/files/supply-chain/` has a busier plan, a sweep and a report script.

## Steps

1. Read the four settings that make a supply chain. They are in `examples/supply-chain/model.yaml`.

   ```yaml
   stocks:
     - {name: bulk_resin, uom: kg, initial: 500, reorder_point: 180, refill_to: 800, lead_time: 4000}
     - {name: resin, uom: kg, initial: 300, reorder_point: 130, refill_to: 450, lead_time: 1200, supplier: bulk_resin}
   locations:
     - name: mold
       material: {stock: resin, qty: 15, uom: kg}
   ```

   - `reorder_point`: when the level falls below this, place an order.
   - `refill_to`: the order brings the level back up to this.
   - `lead_time`: seconds from the order to the delivery.
   - `supplier: bulk_resin`: `resin` orders from the warehouse, not from outside. This is two echelons (two levels).
   - `material`: each firing of `mold` takes 15 kg of `resin`.

2. Check the model.

   ```bash
   twinflow validate examples/supply-chain/model.yaml
   ```

   You will see no output. That means it is valid.

3. Run it with the busy plan. It has 60 orders.

   ```bash
   twinflow run examples/supply-chain/model.yaml --plan docs/how-to/files/supply-chain/busy-plan.csv --reps 20
   ```

   You will see:

   ```
   run 2026-12-02T03-48-46Z-e825f506
     orders:   60/60 complete  |  on-time 47 (78%)  |  late 13 (rep 1 of 20)
     makespan: 3.4 h
   ```

4. Read the inventory numbers. Use the run ID your run printed.

   ```bash
   python docs/how-to/files/supply-chain/stock-report.py runs/2026-12-02T03-48-46Z-e825f506
   ```

   You will see:

   ```
   20 replications, mean per replication
     bulk_resin  average level 388.52  stockout hours 0.00  orders placed 2.00
     resin       average level 182.65  stockout hours 0.00  orders placed 3.00
   ```

   The script reads `inventory.parquet` with `compute_inventory_kpis`. It gives the average level, the hours the stock sat empty (a stockout), and the orders placed.

5. Change the reorder point of `resin`. The sweep file tries 20, 130 and 250 kg.

   ```bash
   twinflow balance examples/supply-chain/model.yaml --plan docs/how-to/files/supply-chain/busy-plan.csv --sweep docs/how-to/files/supply-chain/reorder-sweep.json --reps 20
   ```

   You will see:

   ```
     point        on_time_pct  busy_hours  levers
     ------------ ----------- -----------  ------
     point-0000          60.8         3.3  stocks[resin].reorder_point=20
     point-0001          81.2         3.3  stocks[resin].reorder_point=130
     point-0002          81.2         3.3  stocks[resin].reorder_point=250
   ```

   Run `stock-report.py` on each point folder (`runs/<sweep id>/sweep_point=point-0000`, and so on):

   | Reorder point | On time | `resin` average level | `resin` stockout hours |
   |---|---|---|---|
   | 20 kg | 60.8% | 182.30 | 0.67 |
   | 130 kg | 81.2% | 182.65 | 0.00 |
   | 250 kg | 81.2% | 226.47 | 0.00 |

## What you get

A reorder point of 20 kg is too low. The working stock sits empty for 0.67 hours per run, and on-time drops by 20 points. A reorder point of 250 kg holds 44 kg more on average and gains nothing over 130 kg. Pick 130 kg, or a point between 20 and 130 if you want to try.

To search for the best point by cost, use [Optimizing](../optimizing.md) with `InventoryHoldingCost` and `StockoutPenalty`. See [Supply chain and inventory](../supply-chain.md#6-inventory-economics-and-optimization).

## If something goes wrong

- **The stock never runs out**: the plan is too light. Use `busy-plan.csv`, or raise `qty`.
- **A cycle error**: a stock cannot name itself, or a loop of stocks, as `supplier`.
- **Two orders at once**: this cannot happen. Each stock has one order in transit at a time.

## Next

For plants joined by carriers, see the network example in `examples/supply-chain-network/`. For a floor with a quality check, see [Model a quality check](model-a-quality-check-and-escapes.md).
