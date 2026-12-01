// Steps: who does each one, hands-on minutes, days waiting, right first time
// (DESIGN.md workspace-process 4.6). Steps are not added, removed or reordered here.
import { useEffect, useState } from "react";
import type { SetupModel } from "../api";
import { useNumberText, wasWords, type OnEdit } from "./NumberField";
import { kindWord } from "./ResourceCard";
import { TripleBoxes } from "./RangeField";

type Step = SetupModel["steps"][number];
const FIRST = 5;

function Cell(props: {
  value: number;
  unit: string;
  label: string;
  path: string;
  onEdit: OnEdit;
  onDone: () => void;
  onSlip: (words: string) => void;
}) {
  const box = useNumberText(props.value, props.unit, (n) =>
    props.onEdit(props.path, n),
  );
  const { onSlip } = props;
  useEffect(() => onSlip(box.error), [box.error, onSlip]);
  return (
    <input
      className={`in${box.error ? " bad" : ""}`}
      inputMode="decimal"
      aria-label={props.label}
      aria-invalid={!!box.error || undefined}
      value={box.text}
      onChange={(e) => box.onChange(e.target.value)}
      onBlur={() => {
        box.onBlur();
        props.onDone();
      }}
    />
  );
}

function StepRow(props: { step: Step; onEdit: OnEdit; onDone: () => void }) {
  const { step } = props;
  const [slip, setSlip] = useState("");
  const path = (name: string) => `steps[${step.id}].${name}`;
  const pick =
    step.can_use.find((c) => c.label === step.who || c.id === step.who) ?? null;
  const sub = [
    step.with && `With ${step.with}`,
    step.batch !== undefined && `batch of ${step.batch}`,
  ]
    .filter(Boolean)
    .join(" · ");
  const id = `se-step-${step.id}`;
  const notes = [
    pick?.warn,
    step.locked,
    ...Object.values(step.problems ?? {}),
    slip,
  ].filter(Boolean) as string[];
  const name = step.label;
  return (
    <div
      role="group"
      aria-labelledby={id}
      className={`ws-stp${step.who_was ? " touched" : ""}${step.problems ? " broken" : ""}`}
    >
      <div className="nm">
        <b id={id}>{name}</b>
        {sub && <small>{sub}</small>}
      </div>
      <div className="who">
        <select
          className="in"
          aria-label={`${name}: who does it`}
          value={pick?.id ?? step.who}
          disabled={!!step.locked}
          onChange={(e) => {
            props.onEdit(path("who"), e.target.value);
            props.onDone();
          }}
        >
          {!pick && <option value={step.who}>{step.who}</option>}
          {step.can_use.map((c) => (
            <option key={c.id} value={c.id}>
              {c.label} ({kindWord(c.kind)})
            </option>
          ))}
        </select>
        {step.who_was && (
          <span className="was">
            {wasWords({
              path: path("who"),
              label: "",
              value: step.who,
              unit: "choice",
              was: step.who_was,
            })}
          </span>
        )}
      </div>
      <div className="tri">
        <TripleBoxes
          value={step.touch}
          unit="minutes"
          name={`${name}: hands-on minutes`}
          onValue={(next) => props.onEdit(path("touch"), next)}
          onSlip={setSlip}
          onDone={props.onDone}
        />
      </div>
      <Cell
        value={step.wait_days}
        unit="days"
        label={`${name}: days waiting`}
        path={path("wait_days")}
        onEdit={props.onEdit}
        onDone={props.onDone}
        onSlip={setSlip}
      />
      <Cell
        value={step.fpy}
        unit="share"
        label={`${name}: right first time`}
        path={path("fpy")}
        onEdit={props.onEdit}
        onDone={props.onDone}
        onSlip={setSlip}
      />
      {notes.length > 0 && (
        <ul className="notes">
          {notes.map((note, i) => (
            <li key={i}>{note}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function StepRows(props: {
  steps: Step[];
  total?: number;
  onEdit: OnEdit;
  onDone: () => void;
}) {
  const [all, setAll] = useState(false);
  const [find, setFind] = useState("");
  const total = Math.max(props.total ?? 0, props.steps.length);
  const shown = all
    ? props.steps.filter((s) =>
        s.label.toLowerCase().includes(find.trim().toLowerCase()),
      )
    : props.steps.slice(0, FIRST);
  return (
    <div className="ws-steps">
      <div className="ws-stp head" aria-hidden="true">
        <span>Step</span>
        <span className="who">Who does it</span>
        <span>
          Hands-on minutes
          <br />
          low · likely · high
        </span>
        <span>Days waiting</span>
        <span>Right first time</span>
      </div>
      {shown.map((step) => (
        <StepRow
          key={step.id}
          step={step}
          onEdit={props.onEdit}
          onDone={props.onDone}
        />
      ))}
      {all && !shown.length && (
        <p className="ws-hint ws-steps-none">No step has that name.</p>
      )}
      <div className="ws-steps-foot">
        {!all && total > FIRST && (
          <button
            type="button"
            className="ws-btn sm"
            onClick={() => setAll(true)}
          >
            Show all {total} steps
          </button>
        )}
        {all && (
          <label className="ws-steps-find">
            Find a step
            <input
              className="in"
              type="search"
              value={find}
              autoFocus
              onChange={(e) => setFind(e.target.value)}
            />
          </label>
        )}
      </div>
    </div>
  );
}
