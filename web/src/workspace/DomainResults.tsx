import { Card, StatusPill } from "../decision/primitives";
import type { ExperimentResult } from "./domains/types";

type Row = Record<string, unknown>;
const rows = (value: unknown): Row[] =>
  Array.isArray(value) ? (value as Row[]) : [];

/** What a domain's per-replication rows mean, for the shared outcome table. */
export interface OutcomeConfig {
  /** The list in each replication sample, like "cases" or "order_forecasts". */
  collection: string;
  question: string;
  sub: string;
  idColumn: string;
  /** A row that finished; only these count toward the quantiles. */
  finished: (row: Row) => boolean;
  /** The finish of a finished row as a number (simulation seconds or epoch ms). */
  value: (row: Row) => number;
  format: (value: number) => string;
  evidenceSummary: string;
  evidence: (sample: Row) => Row;
}

const rowId = (row: Row) => String(row.order_id ?? row.case_id);

export function DomainResults({
  result,
  outcome,
}: {
  result: ExperimentResult;
  outcome: OutcomeConfig;
}) {
  const samples = result.per_replication ?? [];
  const ids = [
    ...new Set(
      samples.flatMap((sample) => rows(sample[outcome.collection]).map(rowId)),
    ),
  ];
  return (
    <Card question={outcome.question} sub={outcome.sub}>
      <div className="ws-table-scroll">
        <table className="tf-table ws-table-left">
          <thead>
            <tr>
              <th>{outcome.idColumn}</th>
              <th>Completed</th>
              <th>Median</th>
              <th>P90</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {ids.map((id) => {
              const values = samples
                .flatMap((sample) =>
                  rows(sample[outcome.collection]).filter(
                    (row) => rowId(row) === id,
                  ),
                )
                .flatMap((row) => {
                  if (!outcome.finished(row)) return [];
                  const value = outcome.value(row);
                  return Number.isFinite(value) ? [value] : [];
                })
                .sort((a, b) => a - b);
              const estimable =
                values.length === samples.length && values.length > 0;
              const quantile = (p: number) =>
                estimable
                  ? outcome.format(values[Math.ceil(p * (values.length - 1))])
                  : "Not estimable";
              return (
                <tr key={id}>
                  <td>{id}</td>
                  <td>
                    {values.length} / {samples.length}
                  </td>
                  <td>{quantile(0.5)}</td>
                  <td>{quantile(0.9)}</td>
                  <td>
                    <StatusPill
                      kind={estimable ? "ok" : "risk"}
                      label={
                        estimable
                          ? "Completed in all runs"
                          : "Blocked / incomplete"
                      }
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <details className="ws-outcomes">
        <summary>{outcome.evidenceSummary}</summary>
        <pre>
          {JSON.stringify(
            samples.map((sample, index) => ({
              replication: index,
              ...outcome.evidence(sample),
            })),
            null,
            2,
          )}
        </pre>
      </details>
    </Card>
  );
}
