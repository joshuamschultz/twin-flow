// The file view: the same draft as text (DESIGN.md workspace-process 4.6, D-190).
// A plain textarea with a line gutter, and a marked read layer: `+` new, `−` gone, `!` to
// fix. Three signs, so colour is never alone. No editor library.
import { useEffect, useRef, useState } from "react";
import { Segmented } from "../../decision/primitives";
import type { Issue, SetupModel } from "../api";
import { fileRows } from "./model";

type Mode = "marked" | "plain";
const SIGN_WORDS = {
  add: "new line",
  del: "gone",
  err: "needs a fix",
} as const;
const WAIT = 700;

export const lineId = (file: string, line: number) =>
  `se-line-${file.replace(/[^a-z0-9]+/gi, "-")}-${line}`;

export function SetupFile(props: {
  model: SetupModel;
  path: string;
  /** A line to show, from the check list. */
  line: number | null;
  onText: (path: string, text: string) => void;
  onDone: () => void;
}) {
  const file = props.model.files.find((f) => f.path === props.path);
  const issues = props.model.issues.filter((i) => i.file === props.path);
  const marked = !!file?.marks.length || issues.length > 0;
  const [mode, setMode] = useState<Mode>(marked ? "marked" : "plain");
  if (!file) return <p className="ws-hint">This setup has no {props.path}.</p>;
  const fix = issues.filter((i) => i.level === "problem");
  return (
    <section className="ws-box ws-se-file" aria-labelledby="se-file-title">
      <h3 id="se-file-title" className="ws-mono">
        {file.path}
      </h3>
      <p className="ws-sub">
        The same draft as the form. A change here shows in the form, and the
        other way round.
      </p>
      <Segmented<Mode>
        label="How to show the file"
        options={[
          { value: "marked", label: "With changes marked" },
          { value: "plain", label: "Plain" },
        ]}
        value={mode}
        onChange={setMode}
      />
      {mode === "marked" ? (
        <MarkedLayer
          path={file.path}
          text={file.text}
          marks={file.marks}
          issues={issues}
          line={props.line}
          basedOn={props.model.based_on.label}
        />
      ) : (
        <TextBox
          path={file.path}
          text={file.text}
          line={props.line}
          onText={(text) => props.onText(file.path, text)}
          onDone={props.onDone}
        />
      )}
      {fix.length > 0 && (
        <div className="ws-se-msg" role="status">
          {fix.map((issue, i) => (
            <p key={i}>
              <b>
                Line {issue.line}: {issue.words}
              </b>{" "}
              {issue.fix}
            </p>
          ))}
        </div>
      )}
      <p className="ws-hint">
        {mode === "marked"
          ? "Choose Plain to type in the file. "
          : "The check runs when you stop typing. "}
        If the file cannot be read at all, the form is locked until the file is
        fixed. The message names the line.
      </p>
    </section>
  );
}

function MarkedLayer(props: {
  path: string;
  text: string;
  marks: SetupModel["files"][number]["marks"];
  issues: Issue[];
  line: number | null;
  basedOn: string;
}) {
  const rows = fileRows(props.text, props.marks, props.issues);
  useEffect(() => {
    if (props.line)
      document
        .getElementById(lineId(props.path, props.line))
        ?.scrollIntoView({ block: "center" });
  }, [props.line, props.path]);
  return (
    <>
      <ul className="ws-se-legend" aria-label="What the signs mean">
        <li className="add">+ New line</li>
        <li className="del">− Line in {props.basedOn}, now gone</li>
        <li className="err">! Needs a fix</li>
      </ul>
      <div
        className="ws-code"
        role="region"
        aria-label={`${props.path} with changes marked`}
        tabIndex={0}
      >
        {rows.map((row, i) => (
          <div
            key={i}
            id={row.no ? lineId(props.path, row.no) : undefined}
            className={`cl ${row.kind}${row.no === props.line ? " here" : ""}`}
          >
            <span className="no">{row.no ?? ""}</span>
            <span className="sg" aria-hidden="true">
              {row.sign}
            </span>
            <span className="tx">
              {row.kind && (
                <span className="ws-sr">{SIGN_WORDS[row.kind]}: </span>
              )}
              {row.text || " "}
            </span>
          </div>
        ))}
      </div>
    </>
  );
}

function TextBox(props: {
  path: string;
  text: string;
  line: number | null;
  onText: (text: string) => void;
  onDone: () => void;
}) {
  const [text, setText] = useState(props.text);
  const typing = useRef(false);
  const timer = useRef<number | undefined>(undefined);
  const box = useRef<HTMLTextAreaElement>(null);
  const gutter = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!typing.current) setText(props.text);
  }, [props.text]);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const latest = useRef(props.text);
  latest.current = props.text;
  useEffect(() => {
    const area = box.current;
    if (!props.line || !area) return;
    const at = latest.current
      .split("\n")
      .slice(0, props.line - 1)
      .join("\n");
    area.focus();
    area.setSelectionRange(at.length + 1, at.length + 1);
  }, [props.line]);
  const send = (next: string) => {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => props.onText(next), WAIT);
  };
  const lines = text.split("\n").length;
  return (
    <div className="ws-se-edit">
      <div className="gut" ref={gutter} aria-hidden="true">
        {Array.from({ length: lines }, (_, i) => (
          <span key={i}>{i + 1}</span>
        ))}
      </div>
      <textarea
        ref={box}
        aria-label={`${props.path}, the text`}
        spellCheck={false}
        wrap="off"
        rows={Math.max(lines, 8)}
        value={text}
        onChange={(e) => {
          typing.current = true;
          setText(e.target.value);
          send(e.target.value);
        }}
        onScroll={(e) => {
          if (gutter.current)
            gutter.current.scrollTop = e.currentTarget.scrollTop;
        }}
        onBlur={() => {
          typing.current = false;
          if (text !== props.text) {
            window.clearTimeout(timer.current);
            props.onText(text);
          }
          props.onDone();
        }}
      />
    </div>
  );
}
