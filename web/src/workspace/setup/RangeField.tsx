// A low, likely, high triple (DESIGN.md workspace-process 4.6). Each box sends the whole
// triple with its own number in place.
import { useEffect, useRef, useState } from "react";
import type { Field } from "../api";
import { fieldState } from "./model";
import {
  FieldLabel,
  FieldNotes,
  fieldId,
  useNumberText,
  type OnEdit,
} from "./NumberField";
import { unitSuffix } from "./parse";

export const RANGE_WORDS = ["low", "likely", "high"] as const;
type Triple = [number, number, number];

function OneBox(props: {
  value: number;
  unit: string;
  label: string;
  id?: string;
  bad?: boolean;
  disabled?: boolean;
  describedBy?: string;
  onValue: (n: number) => void;
  onSlip: (words: string) => void;
  onDone: () => void;
}) {
  const box = useNumberText(props.value, props.unit, props.onValue);
  const { onSlip } = props;
  useEffect(() => onSlip(box.error), [box.error, onSlip]);
  return (
    <input
      id={props.id}
      className={`in s${props.bad || box.error ? " bad" : ""}`}
      inputMode="decimal"
      aria-label={props.label}
      aria-describedby={props.describedBy}
      aria-invalid={props.bad || !!box.error || undefined}
      value={box.text}
      disabled={props.disabled}
      onChange={(e) => box.onChange(e.target.value)}
      onBlur={() => {
        box.onBlur();
        props.onDone();
      }}
    />
  );
}

/** Three boxes for one triple. `name` is what a screen reader hears before "low". */
export function TripleBoxes(props: {
  value: Triple;
  unit: string;
  name: string;
  id?: string;
  disabled?: boolean;
  bad?: boolean;
  describedBy?: string;
  onValue: (value: Triple) => void;
  onSlip?: (words: string) => void;
  onDone: () => void;
}) {
  const latest = useRef<Triple>([...props.value]);
  latest.current = [...props.value];
  const [slips, setSlips] = useState(["", "", ""]);
  const first = slips.find(Boolean) ?? "";
  const { onSlip } = props;
  useEffect(() => onSlip?.(first), [first, onSlip]);
  const slipAt = useRef(
    [0, 1, 2].map(
      (at) => (words: string) =>
        setSlips((old) =>
          old[at] === words ? old : old.map((w, i) => (i === at ? words : w)),
        ),
    ),
  );
  return (
    <>
      {RANGE_WORDS.map((word, at) => (
        <OneBox
          key={word}
          id={at === 0 ? props.id : undefined}
          value={props.value[at]}
          unit={props.unit}
          label={`${props.name}, ${word}`}
          bad={props.bad}
          disabled={props.disabled}
          describedBy={props.describedBy}
          onValue={(n) => {
            const next = [...latest.current] as Triple;
            next[at] = n;
            latest.current = next;
            props.onValue(next);
          }}
          onSlip={slipAt.current[at]}
          onDone={props.onDone}
        />
      ))}
    </>
  );
}

export function RangeField(props: {
  field: Field;
  edited: boolean;
  onEdit: OnEdit;
  onDone: () => void;
}) {
  const { field } = props;
  const id = fieldId(field.path);
  const state = fieldState(field);
  const unit = unitSuffix(field.unit);
  const [slip, setSlip] = useState("");
  return (
    <fieldset className={`fld ${state}`}>
      <FieldLabel field={field} as="legend" edited={props.edited} />
      <span className="tri-lab" aria-hidden="true">
        {RANGE_WORDS.map((w) => (
          <span key={w}>{w}</span>
        ))}
      </span>
      <span className="box">
        <TripleBoxes
          id={id}
          value={field.value as Triple}
          unit={field.unit}
          name={field.label}
          disabled={field.locked}
          bad={state === "problem"}
          describedBy={`${id}-notes`}
          onValue={(next) => props.onEdit(field.path, next)}
          onSlip={setSlip}
          onDone={props.onDone}
        />
        {unit && <span className="u">{unit}</span>}
      </span>
      <FieldNotes field={field} id={id} slip={slip} />
    </fieldset>
  );
}
