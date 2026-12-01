// "Before you compare": what is not like-for-like, and a link that starts the fixing run.
import type { Compare } from "../api";

type Mismatch = Compare["mismatches"][number];

export function MismatchCards(props: {
  mismatches: Mismatch[];
  busy: boolean;
  onRerun: (m: Mismatch) => void;
}) {
  const shown = props.mismatches.slice(0, 3);
  return (
    <div className="ws-watch">
      {shown.map((m) => (
        <div key={`${m.id}-${m.runs.join(",")}`} className={`ws-box ${m.tone}`}>
          <h3>{m.title}</h3>
          <p>{m.words}</p>
          {m.fix &&
            (m.rerun ? (
              <button
                type="button"
                className="ws-linkbtn"
                disabled={props.busy}
                onClick={() => props.onRerun(m)}
              >
                {m.fix}
              </button>
            ) : (
              <p className="ws-hint">{m.fix}</p>
            ))}
        </div>
      ))}
    </div>
  );
}
