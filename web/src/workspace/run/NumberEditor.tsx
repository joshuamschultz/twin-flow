// "Change a number": the key numbers in groups, a Try box each, saved as a what-if in
// process words (`lanes[engineer].people: 2`). It never writes setup files.
import { useState } from "react";
import type { KeyNumber } from "../api";
import { formatValue, matchRow, parseTry } from "./numbers";

export function NumberEditor(props: {
  groups: { group: string; rows: KeyNumber[] }[];
  edits: Record<string, string>;
  /** The server's 422 words, by path ("" for none). */
  serverErrors: Record<string, string>;
  name: string;
  canSave: boolean;
  saving: boolean;
  open: boolean;
  onEdit: (path: string, text: string) => void;
  onName: (name: string) => void;
  onSave: () => void;
}) {
  const [all, setAll] = useState(false);
  const [search, setSearch] = useState("");
  const total = props.groups.reduce((n, g) => n + g.rows.length, 0);
  const groups = props.groups
    .map((g) => ({
      group: g.group,
      rows: g.rows.filter((r) => (all ? matchRow(r, search) : r.key !== false)),
    }))
    .filter((g) => g.rows.length);
  return (
    <details className="ws-more" open={props.open || undefined}>
      <summary>
        Change a number{" "}
        <span>{props.groups.map((g) => g.group.toLowerCase()).join(", ")}</span>
      </summary>
      <p className="ws-hint" style={{ marginTop: 8 }}>
        Type a new value next to any number. It is saved as a what-if. Your
        setup files do not change.
      </p>
      {all && (
        <label className="ws-ctl" style={{ marginTop: 10 }}>
          Find a number
          <input
            className="ws-in"
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
      )}
      <div className="ws-kn head" aria-hidden="true">
        <span className="ws-kn-group">Number</span>
        <span className="ws-kn-group ws-right">In your setup</span>
        <span />
        <span className="ws-kn-group ws-right">Try</span>
      </div>
      {groups.map((g) => (
        <div key={g.group} role="group" aria-label={g.group}>
          <div className="ws-kn-group">{g.group}</div>
          {g.rows.map((row) => {
            const text = props.edits[row.path] ?? "";
            const parsed = parseTry(row, text);
            const error =
              (parsed && "error" in parsed ? parsed.error : "") ||
              props.serverErrors[row.path];
            const id = `kn-${row.path.replace(/[^\w-]/g, "_")}`;
            return (
              <div className="ws-kn" key={row.path}>
                <div className="nm">
                  <b>{row.label}</b>
                  {row.guess && <span className="ws-tag guess">Guess</span>}
                  <small>{row.what}</small>
                </div>
                <div className="was">{formatValue(row, row.value)}</div>
                <div className="arrow" aria-hidden="true">
                  →
                </div>
                <input
                  className={
                    "ws-in num" + (error ? " bad" : parsed ? " changed" : "")
                  }
                  aria-label={`New value for ${row.label}, ${row.what}`}
                  aria-invalid={error ? true : undefined}
                  aria-describedby={error ? `${id}-err` : undefined}
                  placeholder="same"
                  value={text}
                  onChange={(e) => props.onEdit(row.path, e.target.value)}
                />
                {error && (
                  <span className="ws-kn-err" id={`${id}-err`}>
                    {error}
                  </span>
                )}
              </div>
            );
          })}
        </div>
      ))}
      {total > 0 && (
        <button
          type="button"
          className="ws-btn sm"
          style={{ marginTop: 10 }}
          onClick={() => setAll(!all)}
        >
          {all ? "Show the key numbers" : `Show all ${total} numbers`}
        </button>
      )}
      <div className="ws-namebar">
        <label className="ws-ctl">
          Name this change
          <input
            className="ws-in"
            value={props.name}
            onChange={(e) => props.onName(e.target.value)}
          />
        </label>
        <button
          type="button"
          className="ws-btn"
          disabled={!props.canSave || props.saving}
          onClick={props.onSave}
        >
          Save as a what-if
        </button>
        <span className="ws-hint">
          Saved to whatifs/ in the project, so you can use it again.
        </span>
        {props.serverErrors[""] && (
          <span className="ws-kn-err" role="alert">
            {props.serverErrors[""]}
          </span>
        )}
      </div>
    </details>
  );
}
