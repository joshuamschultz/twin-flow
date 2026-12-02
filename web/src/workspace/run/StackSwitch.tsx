// "Run the ticked changes together as one run" (D-183a). The conflict note is the
// server's sentence (POST /whatifs/conflicts), read out politely when it changes.
import type { WhatIfConflict } from "../api";

export function StackSwitch(props: {
  on: boolean;
  count: number;
  conflicts: WhatIfConflict[];
  onChange: (on: boolean) => void;
}) {
  const n =
    props.count >= 2
      ? `the ${props.count} ticked changes`
      : "the ticked changes";
  return (
    <div className="ws-switchrow">
      <button
        type="button"
        id="ws-stack-switch"
        className="ws-switch"
        role="switch"
        aria-checked={props.on}
        aria-labelledby="ws-stack-label"
        onClick={() => props.onChange(!props.on)}
      />
      <label id="ws-stack-label" htmlFor="ws-stack-switch">
        Run the ticked changes together as one run
      </label>
      <small>
        Off: each change is its own run. On: {n} are applied one after the
        other, in the order shown, and run once next to "No change".
      </small>
      <div className="ws-conflicts" aria-live="polite">
        {props.on && props.conflicts.map((c) => <p key={c.path}>{c.words}</p>)}
      </div>
    </div>
  );
}
