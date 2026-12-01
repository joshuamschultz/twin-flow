// One setup field: label, box, unit; "was 2" when changed, the plain message on a problem
// (DESIGN.md workspace-process 4.6). Percent and money boxes take "85%"/"0.85", "$34"/"34".
import { useEffect, useRef, useState } from "react";
import type { Field } from "../api";
import { fieldState, hasWas } from "./model";
import { parseValue, showValue, unitSuffix } from "./parse";

export type OnEdit = (path: string, value: unknown) => void;

/** The id of a field's box, so the check list can jump to it. */
export const fieldId = (path: string) =>
  `se-f-${path.replace(/[^a-z0-9]+/gi, "-")}`;

/** "was 2", "was 25 · 40 · 75". */
export function wasWords(field: Field): string {
  const was = field.was;
  return `was ${
    Array.isArray(was)
      ? was.map((v) => showValue(v, field.unit)).join(" · ")
      : showValue(was, field.unit)
  }`;
}

/** The text in a box: the reader's while they type, the server's otherwise. */
export function useNumberText(
  value: unknown,
  unit: string,
  onValue: (value: number) => void,
) {
  const [text, setText] = useState(showValue(value, unit));
  const [error, setError] = useState("");
  const typing = useRef(false);
  useEffect(() => {
    if (!typing.current) setText(showValue(value, unit));
  }, [value, unit]);
  return {
    text,
    error,
    onChange: (next: string) => {
      typing.current = true;
      setText(next);
      const parsed = parseValue(next, unit);
      setError(parsed.ok ? "" : parsed.words);
      if (parsed.ok) onValue(parsed.value);
    },
    onBlur: () => {
      typing.current = false;
    },
  };
}

export function FieldLabel(props: {
  field: Field;
  htmlFor?: string;
  edited: boolean;
  as?: "label" | "legend";
}) {
  const { field } = props;
  const guess = field.guess && !props.edited && field.was === undefined;
  const words = (
    <>
      {field.label}
      {guess && (
        <span className="ws-tag" title="This number is a guess.">
          Guess
        </span>
      )}
    </>
  );
  return props.as === "legend" ? (
    <legend className="lab">{words}</legend>
  ) : (
    <label className="lab" htmlFor={props.htmlFor}>
      {words}
    </label>
  );
}

/** Messages under a field: was, the server's problem, the reader's typing slip. */
export function FieldNotes(props: { field: Field; id: string; slip: string }) {
  const state = fieldState(props.field);
  return (
    <span id={`${props.id}-notes`} className="notes">
      {hasWas(props.field) && state !== "problem" && (
        <span className="was">{wasWords(props.field)}</span>
      )}
      {state === "problem" && (
        <span className="err">{props.field.problem}</span>
      )}
      {props.slip && <span className="err">{props.slip}</span>}
    </span>
  );
}

export function NumberField(props: {
  field: Field;
  edited: boolean;
  onEdit: OnEdit;
  onDone: () => void;
}) {
  const { field } = props;
  const id = fieldId(field.path);
  const state = fieldState(field);
  const box = useNumberText(field.value, field.unit, (value) =>
    props.onEdit(field.path, value),
  );
  const unit = unitSuffix(field.unit);
  return (
    <div className={`fld ${state}`}>
      <FieldLabel field={field} htmlFor={id} edited={props.edited} />
      <span className="box">
        <input
          id={id}
          className={`in${state === "problem" || box.error ? " bad" : ""}`}
          inputMode="decimal"
          value={box.text}
          disabled={field.locked}
          aria-invalid={state === "problem" || !!box.error || undefined}
          aria-describedby={`${id}-notes`}
          onChange={(e) => box.onChange(e.target.value)}
          onBlur={() => {
            box.onBlur();
            props.onDone();
          }}
        />
        {unit && <span className="u">{unit}</span>}
      </span>
      <FieldNotes field={field} id={id} slip={box.error} />
    </div>
  );
}

export function ChoiceField(props: {
  field: Field;
  edited: boolean;
  onEdit: OnEdit;
  onDone: () => void;
}) {
  const { field } = props;
  const id = fieldId(field.path);
  const choices = field.choices ?? [];
  const current =
    choices.find((c) => c.id === field.value || c.label === field.value)?.id ??
    String(field.value);
  return (
    <div className={`fld wide ${fieldState(field)}`}>
      <FieldLabel field={field} htmlFor={id} edited={props.edited} />
      <span className="box">
        <select
          id={id}
          className="in"
          value={current}
          disabled={field.locked}
          aria-describedby={`${id}-notes`}
          onChange={(e) => {
            props.onEdit(field.path, e.target.value);
            props.onDone();
          }}
        >
          {!choices.some((c) => c.id === current) && (
            <option value={current}>{current}</option>
          )}
          {choices.map((c) => (
            <option key={c.id} value={c.id}>
              {c.label}
            </option>
          ))}
        </select>
      </span>
      <FieldNotes field={field} id={id} slip="" />
    </div>
  );
}
