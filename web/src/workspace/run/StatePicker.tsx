// 2 · Start from: one row per load of open work, newest first, then "A normal month".
import type { ProjectState, Question } from "../api";
import { dayYear } from "./words";

export function StatePicker(props: {
  states: ProjectState[];
  value: string | null;
  request: Question;
  units: string;
  onChange: (id: string | null) => void;
}) {
  const forecast = props.request === "forecast";
  return (
    <div className="ws-box">
      <span className="ws-stepno">2 · Start from</span>
      <h3>Which numbers do we start from?</h3>
      <p className="ws-sub">Each load of open work is kept by its date.</p>
      <div role="radiogroup" aria-label="Start from">
        {props.states.map((s) => (
          <label key={s.id} className="ws-pickrow">
            <input
              type="radio"
              name="ws-start"
              checked={props.value === s.id}
              onChange={() => props.onChange(s.id)}
            />
            <b>{dayYear(s.as_of)}</b>
            {s.newest ? <span className="ws-tag pick">Newest</span> : <span />}
            <small>{s.words}</small>
          </label>
        ))}
        <label className="ws-pickrow" data-off={forecast || undefined}>
          <input
            type="radio"
            name="ws-start"
            checked={props.value === null}
            disabled={forecast}
            onChange={() => props.onChange(null)}
          />
          <b>A normal month</b>
          <span />
          <small>
            {forecast
              ? `No open work loaded. A forecast needs open ${props.units}, so this is off. Analysis and Improve can use it.`
              : "No open work loaded. The process runs as in a usual month."}
          </small>
        </label>
      </div>
    </div>
  );
}
