// 4 · More settings: test runs, how far to look ahead (forecast only), seed.
import type { Question } from "../api";
import type { RunSettings as Settings } from "./newRun";

const AHEAD = [20, 40, 60, 90, 120, 180, 250];

export function RunSettings(props: {
  value: Settings;
  request: Question;
  line: string;
  suggestedDays: number;
  onChange: (next: Settings) => void;
}) {
  const { value, onChange } = props;
  const whole = (text: string) => (text.trim() === "" ? NaN : Number(text));
  const days = [...new Set([...AHEAD, props.suggestedDays])].sort(
    (a, b) => a - b,
  );
  return (
    <div className="ws-box">
      <details className="ws-more">
        <summary>
          More settings <span>{props.line}</span>
        </summary>
        <div className="ws-setgrid">
          <label className="ws-ctl">
            Test runs
            <input
              className="ws-in"
              inputMode="numeric"
              value={Number.isNaN(value.runs) ? "" : value.runs}
              onChange={(e) =>
                onChange({ ...value, runs: whole(e.target.value) })
              }
            />
            <span className="ws-hint">
              More test runs give a steadier answer and take longer.
            </span>
          </label>
          {props.request === "forecast" && (
            <label className="ws-ctl">
              How far to look ahead
              <select
                className="ws-in"
                value={value.horizon_days}
                onChange={(e) =>
                  onChange({ ...value, horizon_days: Number(e.target.value) })
                }
              >
                {days.map((d) => (
                  <option key={d} value={d}>
                    {d} working days
                  </option>
                ))}
              </select>
              <span className="ws-hint">
                Long enough for the slowest open work to finish.
              </span>
            </label>
          )}
          <label className="ws-ctl">
            Seed
            <input
              className="ws-in"
              inputMode="numeric"
              value={Number.isNaN(value.seed) ? "" : value.seed}
              onChange={(e) =>
                onChange({ ...value, seed: whole(e.target.value) })
              }
            />
            <span className="ws-hint">
              Keep the same number to get the same run again.
            </span>
          </label>
        </div>
      </details>
    </div>
  );
}
