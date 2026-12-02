// Save the draft as the next setup, or throw it away (DESIGN.md workspace-process 4.6).
import type { SetupModel } from "../api";
import { saveState } from "./model";

export const SAVE_ID = "se-save";

export function SaveSetup(props: {
  model: SetupModel;
  note: string;
  saving: boolean;
  onNote: (note: string) => void;
  onSave: () => void;
  onDrop: () => void;
}) {
  const { model } = props;
  const state = saveState(model);
  return (
    <section className="ws-box ws-se-save" id={SAVE_ID} aria-label="Save">
      <label className="ws-se-note">
        What changed, and why (optional)
        <input
          className="in"
          value={props.note}
          onChange={(e) => props.onNote(e.target.value)}
        />
      </label>
      <button
        type="button"
        className="ws-btn primary ws-se-savebtn"
        disabled={!state.can || props.saving}
        aria-describedby="se-save-words"
        onClick={props.onSave}
      >
        {props.saving ? "Saving" : `Save as ${model.next_label}`}
      </button>
      <p id="se-save-words" className="ws-hint">
        {state.words}
      </p>
      <button
        type="button"
        className="ws-btn"
        disabled={!model.has_draft || props.saving}
        onClick={props.onDrop}
      >
        Throw away the draft
      </button>
    </section>
  );
}
