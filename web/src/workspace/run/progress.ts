// The RunProgress card's words (DESIGN.md workspace-process 4.2). Pure: polled jobs → card.
import type { RunJob } from "../api";

export type RowState = "done" | "running" | "waiting" | "failed" | "stopped";
export type ProgressRow = {
  id: string;
  label: string;
  state: RowState;
  words?: string;
  fix?: string;
};
export type ProgressCard = {
  title: string;
  current: { label: string; percent: number; line: string } | null;
  rows: ProgressRow[];
  finished: boolean;
  open: { id: string; words: string } | null;
  compare: { ids: string[]; words: string } | null;
};

const STATE: Record<RunJob["status"], RowState> = {
  done: "done",
  running: "running",
  queued: "waiting",
  failed: "failed",
  cancelled: "stopped",
};
const OPEN: Record<string, string> = {
  forecast: "Open the forecast",
  analysis: "Open the analysis",
  improve: "Open the improve run",
};

export const runLabel = (job: RunJob) => job.whatif?.label ?? "No change";

export function etaWords(seconds: number | null): string {
  if (seconds === null) return "";
  if (seconds < 60)
    return `about ${Math.max(5, Math.round(seconds / 5) * 5)} seconds left`;
  const minutes = Math.round(seconds / 60);
  return `about ${minutes} ${minutes === 1 ? "minute" : "minutes"} left`;
}

export function progressCard(jobs: RunJob[]): ProgressCard {
  const rows: ProgressRow[] = jobs.map((job) => ({
    id: job.id,
    label: runLabel(job),
    state: STATE[job.status] ?? "waiting",
    ...(job.problem ? { words: job.problem.words, fix: job.problem.fix } : {}),
  }));
  const n = jobs.length;
  const done = jobs.filter((j) => j.status === "done");
  const at = jobs.findIndex((j) => j.status === "running");
  const finished = rows.every((r) => !["running", "waiting"].includes(r.state));
  let current: ProgressCard["current"] = null;
  if (at >= 0) {
    const p = jobs[at].progress;
    current = {
      label: runLabel(jobs[at]),
      percent: p && p.of ? Math.round((p.done / p.of) * 100) : 0,
      line: p
        ? [`${p.done} of ${p.of} test runs`, etaWords(p.eta_seconds)]
            .filter(Boolean)
            .join(" · ")
        : "Running",
    };
  }
  const title = finished
    ? done.length === n
      ? n === 1
        ? "The run is done"
        : `All ${n} runs done`
      : `${done.length} of ${n} runs done`
    : at >= 0
      ? `Running ${at + 1} of ${n}`
      : "Waiting to start";
  const first = done[0];
  return {
    title,
    current,
    rows,
    finished,
    open:
      finished && first
        ? { id: first.id, words: OPEN[first.request ?? ""] ?? "Open the run" }
        : null,
    compare:
      finished && done.length >= 2
        ? { ids: done.map((j) => j.id), words: `Compare all ${done.length}` }
        : null,
  };
}
