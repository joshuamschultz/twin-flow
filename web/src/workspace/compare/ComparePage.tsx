// Compare: two to six runs side by side against one of them (DESIGN.md workspace-process
// 4.4). The headline, sentence, cards and metric list come from POST /compare; the pills
// are worked out here (deltas.ts), so a new compare-with run changes every one of them.
import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { EmptyState } from "../../decision/primitives";
import { compare as compareRuns, runsApi, type Compare } from "../api";
import { navigate, routeHref } from "../routes";
import { BaselinePicker } from "./BaselinePicker";
import { CompareTable } from "./CompareTable";
import { flaggedRuns } from "./deltas";
import { JobGrid } from "./JobGrid";
import { MetricBars } from "./MetricBars";
import { MismatchCards } from "./MismatchCards";

const going = (c: Compare | undefined) =>
  !!c?.runs.some((r) => r.status === "running" || r.status === "queued");

export function ComparePage(props: { ids: string[]; base: string | null }) {
  const { ids, base } = props;
  const enough = ids.length >= 2;
  const result = useQuery({
    queryKey: ["compare", ids, base],
    queryFn: () => compareRuns({ ids, ...(base ? { baseline: base } : {}) }),
    enabled: enough,
    placeholderData: keepPreviousData,
    refetchInterval: (q) => (going(q.state.data) ? 2000 : false),
  });
  const data = result.data;
  const head = useQuery({
    queryKey: ["run", data?.baseline],
    queryFn: () => runsApi.get(data!.baseline),
    enabled: !!data?.baseline,
    retry: false,
  });
  const rerun = useMutation({
    mutationFn: async (m: Compare["mismatches"][number]) => {
      const odd = await runsApi.get(m.rerun!.run);
      const group = await runsApi.submit(odd.project!, {
        ...(m.rerun!.body as Parameters<typeof runsApi.submit>[1]),
      });
      return { old: m.rerun!.run, made: group.jobs[group.jobs.length - 1].id };
    },
    onSuccess: ({ old, made }) =>
      navigate("compare", {
        ids: ids.map((id) => (id === old ? made : id)),
        base: base ?? undefined,
      }),
  });

  return (
    <section className="ws-page ws-tw ws-compare" aria-label="Compare">
      <a className="ws-back" href={routeHref("history")}>
        ← Run history
      </a>
      {!enough && (
        <div className="ws-hempty">
          <EmptyState
            title={
              ids.length === 1
                ? "Add one more run to compare."
                : "Tick two or more runs in Run history."
            }
            body={
              <p>
                <a href={routeHref("history")}>Open Run history</a>
              </p>
            }
          />
        </div>
      )}
      {(result.error || rerun.error) && (
        <div className="ws-error" role="alert">
          {result.error?.message || rerun.error?.message}
        </div>
      )}
      {enough && data && (
        <Comparison
          compare={data}
          project={head.data?.project_label ?? null}
          busy={rerun.isPending}
          onBase={(id) =>
            navigate("compare", { ids, base: id }, { replace: true })
          }
          onRerun={(m) => rerun.mutate(m)}
        />
      )}
    </section>
  );
}

function Comparison(props: {
  compare: Compare;
  project: string | null;
  busy: boolean;
  onBase: (id: string) => void;
  onRerun: (m: Compare["mismatches"][number]) => void;
}) {
  const { compare } = props;
  const base = compare.baseline;
  const blocked = compare.mismatches.some((m) => m.tone === "block");
  const allForecast = compare.runs.every((r) => r.request === "forecast");
  const baseLabel = compare.runs.find((r) => r.id === base)?.label ?? "";
  const unitCap = compare.units[0].toUpperCase() + compare.units.slice(1);
  return (
    <>
      <div className="ws-ph">
        <div>
          <span className="ws-eyebrow">
            COMPARE · {compare.runs.length} RUNS
            {props.project ? ` · ${props.project}` : ""}
          </span>
          <h1>{compare.headline}</h1>
          <p>{compare.sentence}</p>
        </div>
      </div>
      <BaselinePicker
        runs={compare.runs}
        value={base}
        onChange={props.onBase}
        onAdd={() => navigate("history")}
      />
      {compare.mismatches.length > 0 && (
        <section className="ws-cmp-sec" aria-labelledby="ws-before">
          <span className="ws-eyebrow ws-meta" id="ws-before">
            BEFORE YOU COMPARE · {compare.mismatches.length}
          </span>
          <MismatchCards
            mismatches={compare.mismatches}
            busy={props.busy}
            onRerun={props.onRerun}
          />
        </section>
      )}
      {!blocked && (
        <>
          <section className="ws-cmp-sec" aria-labelledby="ws-differ">
            <span className="ws-eyebrow ws-meta">SIDE BY SIDE</span>
            <h2 id="ws-differ">How do the runs differ?</h2>
            <p className="ws-sub">
              One row per number. Blue is better than "{baseLabel}". Orange is
              worse.
            </p>
            <CompareTable
              compare={compare}
              base={base}
              flagged={flaggedRuns(compare)}
            />
          </section>
          {compare.metrics.some((m) => m.chart) && (
            <section className="ws-cmp-sec" aria-labelledby="ws-gaps">
              <span className="ws-eyebrow ws-meta">IN PICTURES</span>
              <h2 id="ws-gaps">Where are the gaps biggest?</h2>
              <MetricBars compare={compare} base={base} />
            </section>
          )}
          {allForecast && compare.jobs && (
            <section className="ws-cmp-sec" aria-labelledby="ws-jobs">
              <span className="ws-eyebrow ws-meta">
                {compare.unit.toUpperCase()} BY {compare.unit.toUpperCase()}
              </span>
              <h2 id="ws-jobs">Which {compare.units} change?</h2>
              <p className="ws-sub">
                Only {compare.units} that differ between runs. A tinted cell
                differs from "{baseLabel}".
              </p>
              {compare.jobs.length ? (
                <JobGrid compare={compare} base={base} />
              ) : (
                <p className="ws-hint">
                  {unitCap} come out the same in every run.
                </p>
              )}
            </section>
          )}
        </>
      )}
    </>
  );
}
