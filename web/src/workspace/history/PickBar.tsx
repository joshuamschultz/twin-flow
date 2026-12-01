// The navy bar of picked runs: a chip each, Clear, Compare. Announced politely.
import { pickBar } from "./filters";

export function PickBar(props: {
  picked: { id: string; label: string }[];
  onClear: () => void;
  onCompare: () => void;
}) {
  const bar = pickBar(props.picked.length);
  return (
    <div className="ws-pickbar" role="region" aria-label="Picked runs">
      <div className="ws-chips" aria-live="polite">
        <b>{bar.title}</b>
        {props.picked.map((p) => (
          <span key={p.id} className="ws-chip">
            {p.label}
          </span>
        ))}
        {bar.hint && <span className="ws-chip-hint">{bar.hint}</span>}
      </div>
      <div className="ws-rowx">
        <button type="button" className="ws-btn ghost" onClick={props.onClear}>
          Clear
        </button>
        <button
          type="button"
          className="ws-btn primary"
          disabled={!bar.can}
          onClick={props.onCompare}
        >
          {bar.button}
        </button>
      </div>
    </div>
  );
}
