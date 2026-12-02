// Tables: replace one, add one, download a blank template (DESIGN.md 4.6, D-191).
// The tag on each row says what a replace makes: a new setup, or new numbers.
import { useRef, useState } from "react";
import type { SetupModel } from "../api";
import { ADDABLE_TABLES, FEEDS_WORDS, fileName, templateHref } from "./tables";

/** A button that opens a file picker; the picker itself is hidden. */
function PickFile(props: {
  label: string;
  words: string;
  busy: boolean;
  onFile: (file: File) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <button
        type="button"
        className="ws-btn sm"
        aria-label={props.label}
        disabled={props.busy}
        onClick={() => input.current?.click()}
      >
        {props.words}
      </button>
      <input
        ref={input}
        type="file"
        hidden
        accept=".csv,.xlsx,.xls"
        tabIndex={-1}
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) props.onFile(file);
          e.target.value = "";
        }}
      />
    </>
  );
}

export function SetupTables(props: {
  tables: SetupModel["tables"];
  nextLabel: string;
  busy: string | null;
  onPut: (path: string, file: File) => void;
}) {
  const [adding, setAdding] = useState(false);
  const have = new Set(props.tables.map((t) => t.table));
  const missing = ADDABLE_TABLES.filter((t) => !have.has(t.table));
  return (
    <section className="ws-se-group" aria-labelledby="se-tables">
      <div className="ws-grp">
        <h2 id="se-tables" tabIndex={-1}>
          Tables · {props.tables.length}
        </h2>
        <button
          type="button"
          className="ws-btn sm"
          aria-expanded={adding}
          aria-controls="se-add-table"
          onClick={() => setAdding(!adding)}
        >
          Add a table
        </button>
      </div>
      <div className="ws-se-tables">
        <ul>
          {props.tables.map((t) => (
            <li key={t.path} className="ws-se-table">
              <div className="nm">
                <b>{fileName(t.path)}</b>
                <small>{t.facts}</small>
              </div>
              <span
                className={`ws-kind ${t.feeds === "setup" ? "config" : "state"}`}
              >
                {FEEDS_WORDS[t.feeds]}
              </span>
              <PickFile
                label={`Replace ${fileName(t.path)}`}
                words={props.busy === t.path ? "Sending" : "Replace"}
                busy={!!props.busy}
                onFile={(file) => props.onPut(t.path, file)}
              />
            </li>
          ))}
        </ul>
        {adding && (
          <div id="se-add-table" className="ws-se-addtable">
            <h3>Add a table</h3>
            {missing.length ? (
              <ul>
                {missing.map((t) => (
                  <li key={t.table} className="ws-se-table">
                    <div className="nm">
                      <b>{t.label}</b>
                      <small>{fileName(t.path)}</small>
                    </div>
                    <span
                      className={`ws-kind ${t.feeds === "setup" ? "config" : "state"}`}
                    >
                      {FEEDS_WORDS[t.feeds]}
                    </span>
                    <span className="ws-btns">
                      <a
                        className="ws-btn sm"
                        href={templateHref(t)}
                        download={fileName(t.path)}
                        aria-label={`Blank template for the ${t.label.toLowerCase()}`}
                      >
                        Blank template
                      </a>
                      <PickFile
                        label={`Add the ${t.label.toLowerCase()}`}
                        words={props.busy === t.path ? "Sending" : "Add"}
                        busy={!!props.busy}
                        onFile={(file) => props.onPut(t.path, file)}
                      />
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="ws-hint">
                Every kind of table is here. Replace one instead.
              </p>
            )}
          </div>
        )}
        <p className="ws-hint">
          A table that is part of the setup makes {props.nextLabel} when you
          replace it. Open work and days off are new numbers, not a new setup.
        </p>
      </div>
    </section>
  );
}
