// What do I need to fix? One row per issue, problems first: where, what, how (4.1).
// The words are the server's. A table issue can open a RowPeek of the rows around it.
import type { ProjectIssue } from "../api";
import { checkCount, issueWhere, sortIssues } from "./words";

export function RowPeek({ issue }: { issue: ProjectIssue }) {
  const peek = issue.peek;
  if (!peek) return null;
  return (
    <div
      className="ws-rowpeek"
      role="region"
      aria-label={`The rows around row ${issue.row} of ${issue.file}`}
      tabIndex={0}
    >
      <table>
        <thead>
          <tr>
            <th scope="col">row</th>
            {peek.columns.map((column) => (
              <th scope="col" key={column}>
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {peek.rows.map((row) => (
            <tr key={row.row}>
              <td>{row.row}</td>
              {row.cells.map((cell, i) => (
                <td
                  key={i}
                  className={
                    row.row === issue.row && peek.columns[i] === peek.bad_column
                      ? "bad"
                      : undefined
                  }
                >
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function IssueRow({ issue }: { issue: ProjectIssue }) {
  const { file, at } = issueWhere(issue);
  const problem = issue.level === "problem";
  return (
    <li className={`ws-issue ${problem ? "problem" : "warning"}`}>
      <span
        className="ws-issue-ic"
        role="img"
        aria-label={problem ? "To fix:" : "To know:"}
      >
        {problem ? "!" : "i"}
      </span>
      <div>
        <div className="ws-issue-where">
          <b>{file}</b>
          {at && ` · ${at}`}
        </div>
        <div className="ws-issue-words">{issue.words}</div>
        <div className="ws-issue-fix">{issue.fix}</div>
      </div>
      <RowPeek issue={issue} />
    </li>
  );
}

export function CheckResults(props: {
  issues: ProjectIssue[];
  onRecheck: () => void;
  checking: boolean;
}) {
  const count = checkCount(props.issues);
  return (
    <section className="ws-box" aria-labelledby="ws-check-title">
      <div className="ws-box-head">
        <div>
          <h3 id="ws-check-title">What do I need to fix?</h3>
          <p className="ws-sub" aria-live="polite">
            <b
              className={
                props.issues.some((i) => i.level === "problem")
                  ? "ws-loss"
                  : undefined
              }
            >
              {count.lead}
            </b>
            {count.rest}
          </p>
        </div>
        <button
          type="button"
          className="ws-btn sm"
          disabled={props.checking}
          onClick={props.onRecheck}
        >
          {props.checking ? "Checking" : "Check again"}
        </button>
      </div>
      {props.issues.length > 0 && (
        <ul className="ws-issues">
          {sortIssues(props.issues).map((issue, i) => (
            <IssueRow key={i} issue={issue} />
          ))}
        </ul>
      )}
    </section>
  );
}
