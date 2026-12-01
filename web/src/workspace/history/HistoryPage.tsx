// Run history: find a run, read its answer without opening it, pick runs to compare
// (DESIGN.md workspace-process 4.3). Filters live in the URL; the list polls while any
// run is going.
import { useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { EmptyState } from "../../decision/primitives";
import { runsApi, type RunRow } from "../api";
import { navigate, type HistoryFilters } from "../routes";
import {
  changeLabel,
  filtersFromParams,
  needsPolling,
  togglePick,
} from "./filters";
import { PickBar } from "./PickBar";
import { RunFilters } from "./RunFilters";
import { RunTable } from "./RunTable";

const PAGE = 50;

export function HistoryPage(props: { filters: HistoryFilters }) {
  const filters = filtersFromParams(props.filters);
  const [picked, setPicked] = useState<RunRow[]>([]);
  const facets = useQuery({
    queryKey: ["run-facets", filters.project ?? ""],
    queryFn: () => runsApi.facets(filters.project),
    retry: false,
  });
  const runs = useInfiniteQuery({
    queryKey: ["runs", filters],
    queryFn: ({ pageParam }) =>
      runsApi.list({ ...filters, limit: PAGE, before: pageParam || undefined }),
    initialPageParam: "",
    getNextPageParam: (last) => last.next ?? undefined,
    refetchInterval: (query) =>
      needsPolling(query.state.data?.pages.flatMap((p) => p.rows) ?? [])
        ? 2000
        : false,
  });
  const rows = runs.data?.pages.flatMap((p) => p.rows) ?? [];
  const stop = useMutation({
    mutationFn: runsApi.cancel,
    onSettled: () => void runs.refetch(),
  });
  const filtered = Object.keys(filters).length > 0;
  const pickedIds = picked.map((p) => p.id);
  const pick = (id: string) => {
    const ids = togglePick(pickedIds, id);
    const known = [...picked, ...rows];
    setPicked(ids.map((i) => known.find((r) => r.id === i)!));
  };

  return (
    <section className="ws-page ws-tw" aria-label="Run history">
      <div className="ws-ph">
        <div>
          <span className="ws-eyebrow">RUN HISTORY</span>
          <h1>Every run, and what it said.</h1>
          <p>
            The sentence is the answer. Tick two or more runs to see them side
            by side.
          </p>
        </div>
        <button
          type="button"
          className="ws-btn primary"
          onClick={() =>
            navigate(
              "new-run",
              filters.project ? { project: filters.project } : {},
            )
          }
        >
          New run
        </button>
      </div>
      <RunFilters
        filters={filters}
        facets={facets.data}
        count={rows.length}
        more={runs.hasNextPage}
        onChange={(next) => navigate("history", next, { replace: true })}
      />
      {(runs.error || stop.error) && (
        <div className="ws-error" role="alert">
          {runs.error?.message || stop.error?.message}
        </div>
      )}
      {picked.length > 0 && (
        <PickBar
          picked={picked.map((r) => ({ id: r.id, label: changeLabel(r) }))}
          onClear={() => setPicked([])}
          onCompare={() =>
            navigate("compare", {
              ids: pickedIds,
              base:
                picked.find((r) => !r.whatif)?.id ??
                [...picked].sort((a, b) =>
                  a.created_at.localeCompare(b.created_at),
                )[0].id,
            })
          }
        />
      )}
      {runs.isSuccess && !rows.length ? (
        <div className="ws-hempty">
          {filtered ? (
            <EmptyState
              title="No runs match."
              body={
                <button
                  type="button"
                  className="ws-linkbtn"
                  onClick={() => navigate("history", {}, { replace: true })}
                >
                  Clear the filters.
                </button>
              }
            />
          ) : (
            <EmptyState
              title="No runs yet."
              body={
                <button
                  type="button"
                  className="ws-btn primary"
                  onClick={() => navigate("new-run")}
                >
                  New run
                </button>
              }
            />
          )}
        </div>
      ) : (
        rows.length > 0 && (
          <RunTable
            rows={rows}
            picked={pickedIds}
            onPick={pick}
            onStop={(id) => stop.mutate(id)}
          />
        )
      )}
      {runs.hasNextPage && (
        <button
          type="button"
          className="ws-btn ws-more-runs"
          disabled={runs.isFetchingNextPage}
          onClick={() => void runs.fetchNextPage()}
        >
          Show older runs
        </button>
      )}
    </section>
  );
}
