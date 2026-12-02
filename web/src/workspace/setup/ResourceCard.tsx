// One card per role, machine or helper (DESIGN.md workspace-process 4.6). The fields are
// drawn from the model: no field list lives in the web app.
import { useState } from "react";
import type { Field, SetupKind, SetupModel } from "../api";
import { KIND_LABEL } from "../../process/words";
import { cardState, usedBy } from "./model";
import { ChoiceField, NumberField, type OnEdit } from "./NumberField";
import { RangeField } from "./RangeField";

type Item = SetupModel["groups"][number]["items"][number];

/** The word on a kind tag. Staff are "your people", as the group says. */
export const kindWord = (kind: SetupKind) =>
  kind === "staff"
    ? "Your people"
    : ((KIND_LABEL as Record<string, string>)[kind] ?? kind);

export type FieldProps = {
  edited: Set<string>;
  onEdit: OnEdit;
  onDone: () => void;
};

export function FieldInput(props: { field: Field } & FieldProps) {
  const { field } = props;
  const common = {
    field,
    edited: props.edited.has(field.path),
    onEdit: props.onEdit,
    onDone: props.onDone,
  };
  if (Array.isArray(field.value)) return <RangeField {...common} />;
  if (field.unit === "choice" || field.choices)
    return <ChoiceField {...common} />;
  return <NumberField {...common} />;
}

export function ResourceCard(props: { item: Item } & FieldProps) {
  const { item } = props;
  const title = `se-item-${item.id}`;
  return (
    <article
      className={`ws-res ${cardState(item.fields)}`}
      aria-labelledby={title}
    >
      <div className="ws-res-head">
        <h3 id={title}>{item.label}</h3>
        <span className={`ws-kind k-${item.kind}`}>{kindWord(item.kind)}</span>
        <span className="used">{usedBy(item.used_by)}</span>
      </div>
      {item.source && (
        <p className="ws-res-src">
          These numbers come from <b>{item.source}</b>. Replace the table to
          change them.
        </p>
      )}
      <div className="ws-flds">
        {item.fields.map((field) => (
          <FieldInput key={field.path} field={field} {...props} />
        ))}
      </div>
    </article>
  );
}

const ADD_WORDS: Record<string, string> = {
  roles: "Add a role",
  machines: "Add a machine",
  helpers: "Add a helper",
};

/** `Add a role` and friends: pick a kind (helpers have four), name it, add it. */
export function AddItem(props: {
  group: SetupModel["groups"][number];
  onAdd: (item: { kind: SetupKind; id: string; label: string }) => void;
}) {
  const { group } = props;
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState(group.can_add[0] ?? "");
  const [name, setName] = useState("");
  if (!group.can_add.length) return null;
  const words = ADD_WORDS[group.id] ?? "Add";
  const formId = `se-add-${group.id}`;
  const add = () => {
    const label = name.trim();
    if (!label) return;
    const id = label
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_|_$/g, "");
    props.onAdd({ kind, id, label });
    setName("");
    setOpen(false);
  };
  return (
    <div className="ws-se-add">
      <button
        type="button"
        className="ws-btn sm"
        aria-expanded={open}
        aria-controls={formId}
        onClick={() => setOpen(!open)}
      >
        {words}
      </button>
      {open && (
        <form
          id={formId}
          className="ws-se-addform"
          aria-label={words}
          onSubmit={(e) => {
            e.preventDefault();
            add();
          }}
        >
          {group.can_add.length > 1 && (
            <fieldset>
              <legend>What kind</legend>
              {group.can_add.map((k) => (
                <label key={k}>
                  <input
                    type="radio"
                    name={`${formId}-kind`}
                    checked={kind === k}
                    onChange={() => setKind(k)}
                  />
                  {kindWord(k)}
                </label>
              ))}
            </fieldset>
          )}
          <label>
            Name
            <input
              className="in"
              value={name}
              autoFocus
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <p className="ws-hint">
            It starts from the usual numbers, each marked Guess.
          </p>
          <div className="ws-btns">
            <button type="submit" className="ws-btn sm primary">
              Add
            </button>
            <button
              type="button"
              className="ws-btn sm"
              onClick={() => setOpen(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
