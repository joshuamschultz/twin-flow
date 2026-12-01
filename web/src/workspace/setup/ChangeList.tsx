// The plain diff: one row per change, the thing, then "People: 2 → 3" (DESIGN.md 4.6).
// With `onUndo` it is the draft's list; without, a read-only list between two setups.
// The words are the server's (`Change.words`).
import type { Change, Issue } from "../api";
import { plural } from "./model";

export function ChangeRows(props: {
  changes: Change[];
  onUndo?: (change: Change) => void;
  empty?: string;
}) {
  if (!props.changes.length)
    return <p className="ws-hint">{props.empty ?? "Nothing changed."}</p>;
  return (
    <ul className="ws-chgs">
      {props.changes.map((change) => (
        <li
          key={change.path}
          className={`ws-chg${change.problem ? " bad" : ""}`}
        >
          <span className="g">{change.group}</span>
          <span className="w">
            {change.words}
            {change.problem && <span className="ws-sr"> (to fix)</span>}
          </span>
          {props.onUndo && (
            <button
              type="button"
              className="ws-linkbtn undo"
              aria-label={`Undo ${change.group}: ${change.words}`}
              onClick={() => props.onUndo!(change)}
            >
              Undo
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}

export function ChangeList(props: {
  nextLabel: string;
  basedOn: string;
  changes: Change[];
  onUndo: (change: Change) => void;
}) {
  const n = props.changes.length;
  return (
    <section className="ws-box" aria-labelledby="se-changes-title">
      <h3 id="se-changes-title">What changes in {props.nextLabel}</h3>
      <p className="ws-sub" aria-live="polite">
        {n
          ? `${plural(n, "change")} from ${props.basedOn}. Kept as a draft until you save.`
          : "Nothing changed yet."}
      </p>
      {n > 0 && <ChangeRows changes={props.changes} onUndo={props.onUndo} />}
    </section>
  );
}

const things = (n: number, what: string) => `${plural(n, "thing")} ${what}`;

/** Things to fix and things to know, each naming the thing, the file and the line. A click
 *  jumps to the field (form) or the line (file). */
export function SetupCheck(props: {
  issues: Issue[];
  onJump: (issue: Issue) => void;
}) {
  const fix = props.issues.filter((i) => i.level === "problem");
  const know = props.issues.filter((i) => i.level !== "problem");
  return (
    <section className="ws-box" aria-labelledby="se-check-title">
      <h3 id="se-check-title">Check</h3>
      <p className="ws-sub" aria-live="polite">
        {fix.length ? (
          <>
            <b className="ws-loss">{things(fix.length, "to fix")}</b> before you
            can save.
          </>
        ) : (
          "Nothing to fix."
        )}
        {know.length > 0 && ` ${things(know.length, "to know")}.`}
      </p>
      {props.issues.length > 0 && (
        <ul className="ws-issues">
          {[...fix, ...know].map((issue, i) => {
            const problem = issue.level === "problem";
            return (
              <li
                key={i}
                className={`ws-issue ${problem ? "problem" : "warning"}`}
              >
                <span
                  className="ws-issue-ic"
                  role="img"
                  aria-label={problem ? "To fix:" : "To know:"}
                >
                  {problem ? "!" : "i"}
                </span>
                <div>
                  <button
                    type="button"
                    className="ws-se-jump"
                    onClick={() => props.onJump(issue)}
                  >
                    <b>{issue.group}</b> · {issue.file} line {issue.line}
                  </button>
                  <div className="ws-issue-words">{issue.words}</div>
                  {issue.fix && <div className="ws-issue-fix">{issue.fix}</div>}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
