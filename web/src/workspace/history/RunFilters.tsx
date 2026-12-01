// Filters: project, question, numbers from, what-if, status. They live in the URL.
import { Segmented } from "../../decision/primitives";
import type { RunFacets } from "../api";
import { day } from "../projects/words";
import type { HistoryFilters } from "../routes";
import { countWords, setFilter } from "./filters";

const QUESTIONS = [
  { value: "", label: "All" },
  { value: "forecast", label: "Forecast" },
  { value: "analysis", label: "Analysis" },
  { value: "improve", label: "Improve" },
];

export function RunFilters(props: {
  filters: HistoryFilters;
  facets: RunFacets | undefined;
  count: number;
  more: boolean;
  onChange: (next: HistoryFilters) => void;
}) {
  const { filters, facets } = props;
  const set = (name: Parameters<typeof setFilter>[1], value: string) =>
    props.onChange(setFilter(filters, name, value));
  return (
    <div className="ws-filters" role="search" aria-label="Filter runs">
      <label className="ws-ctl">
        Project
        <select
          className="ws-in"
          value={filters.project ?? ""}
          onChange={(e) => set("project", e.target.value)}
        >
          <option value="">All projects</option>
          {facets?.projects?.map((p) => (
            <option key={p.id} value={p.id}>
              {p.label}
            </option>
          ))}
        </select>
      </label>
      <div className="ws-ctl">
        <span id="ws-filter-question">Question</span>
        <Segmented
          label="Question"
          options={QUESTIONS}
          value={filters.request ?? ""}
          onChange={(v) => set("request", v)}
        />
      </div>
      <label className="ws-ctl">
        Numbers from
        <select
          className="ws-in"
          value={filters.as_of ?? ""}
          onChange={(e) => set("as_of", e.target.value)}
        >
          <option value="">Any date</option>
          {facets?.as_of?.map((d) => (
            <option key={d ?? "none"} value={d ?? "none"}>
              {d ? `${day(d)}, ${d.slice(0, 4)}` : "A normal month"}
            </option>
          ))}
        </select>
      </label>
      <label className="ws-ctl">
        What-if
        <select
          className="ws-in"
          value={filters.whatif ?? ""}
          onChange={(e) => set("whatif", e.target.value)}
        >
          <option value="">Any, or none</option>
          <option value="none">No change</option>
          {facets?.whatifs?.map((w) => (
            <option key={w.id} value={w.id}>
              {w.label}
            </option>
          ))}
        </select>
      </label>
      <label className="ws-ctl">
        Status
        <select
          className="ws-in"
          value={filters.status ?? ""}
          onChange={(e) => set("status", e.target.value)}
        >
          <option value="">Any</option>
          <option value="done">Done</option>
          <option value="running">Running</option>
          <option value="failed">Did not finish</option>
        </select>
      </label>
      <span className="ws-count-line" role="status">
        {countWords(props.count)}
        {props.more ? " shown" : ""}
      </span>
    </div>
  );
}
