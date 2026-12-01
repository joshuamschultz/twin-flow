// 3 · Changes to try: "No change" always runs; each ticked change is its own run.
import type { ReactNode } from "react";
import type { WhatIf } from "../api";
import { KindTag } from "../KindTag";

/** An edit made in the number editor and not saved yet. It still runs. */
export type DraftRow = { label: string; count: number; ticked: boolean };

export function WhatIfPicker(props: {
  whatifs: WhatIf[];
  ticked: string[];
  draft: DraftRow | null;
  onToggle: (id: string) => void;
  onToggleDraft: () => void;
  /** Move buttons, when the order matters (stack on). */
  mover?: (id: string, index: number) => ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="ws-box">
      <span className="ws-stepno">3 · Changes to try</span>
      <h3>What do you want to test?</h3>
      <p className="ws-sub">
        Each change you tick is its own run. They all start from the same
        numbers, so you can compare them fairly.
      </p>
      <div role="group" aria-label="Changes to try">
        <label className="ws-pickrow" data-off>
          <input type="checkbox" checked disabled />
          <b>No change</b>
          <span className="ws-hint">Always runs</span>
          <small>
            Your setup as it is. Every change is measured against this.
          </small>
        </label>
        {props.whatifs.map((w, i) => (
          <label key={w.id} className="ws-pickrow">
            <input
              type="checkbox"
              checked={props.ticked.includes(w.id)}
              onChange={() => props.onToggle(w.id)}
            />
            <b>{w.label}</b>
            <span className="ws-rowx">
              {props.mover?.(w.id, i)}
              <KindTag kind="whatif" label={w.kind} />
            </span>
            <small>{w.does}</small>
          </label>
        ))}
        {props.draft && (
          <label className="ws-pickrow">
            <input
              type="checkbox"
              checked={props.draft.ticked}
              onChange={props.onToggleDraft}
            />
            <b>{props.draft.label}</b>
            <span className="ws-tag yours">New, not saved</span>
            <small>
              {props.draft.count === 1
                ? "1 number changed below."
                : `${props.draft.count} numbers changed below.`}
            </small>
          </label>
        )}
      </div>
      {props.children}
    </div>
  );
}
