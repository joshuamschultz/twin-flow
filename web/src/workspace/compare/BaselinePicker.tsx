// "Compare with [No change (Dec 1)]": every pill and the headline follow this pick.
import type { Compare } from "../api";
import { day } from "../projects/words";

export function BaselinePicker(props: {
  runs: Compare["runs"];
  value: string;
  onChange: (id: string) => void;
  onAdd: () => void;
}) {
  return (
    <div className="ws-cmp-ctl">
      <label className="ws-ctl">
        Compare with
        <select
          className="ws-in"
          value={props.value}
          onChange={(e) => props.onChange(e.target.value)}
        >
          {props.runs.map((r) => (
            <option key={r.id} value={r.id}>
              {r.state_as_of ? `${r.label} (${day(r.state_as_of)})` : r.label}
            </option>
          ))}
        </select>
      </label>
      <button type="button" className="ws-btn" onClick={props.onAdd}>
        Add a run
      </button>
      <span className="ws-hint">
        Every difference below is against the run you pick here.
      </span>
    </div>
  );
}
