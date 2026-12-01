// FolderDrop: a folder, a zip, or one file (DESIGN.md workspace-process 4.1 and 6).
// The whole card takes a drop. Two real file inputs sit inside labels, so a keyboard or a
// screen reader can pick files without dragging: Enter on either opens the picker.
import { useState, type DragEvent } from "react";
import { fromDrop, fromInput, type Picked } from "./folder";

/** React does not know these attributes; the DOM does. */
const FOLDER_PICK = { webkitdirectory: "", directory: "" } as Record<
  string,
  string
>;
export const FOLDER_INPUT_ID = "ws-folder-input";

export function FolderDrop(props: {
  onPicked: (picked: Picked[]) => void;
  /** names being sent right now, one line each */
  sending: string[];
}) {
  const [over, setOver] = useState(false);
  const take = (picked: Picked[]) => picked.length && props.onPicked(picked);
  return (
    <section
      className={over ? "ws-drop over" : "ws-drop"}
      aria-label="Add files"
      onDragOver={(event: DragEvent) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event: DragEvent) => {
        event.preventDefault();
        setOver(false);
        void fromDrop(event.dataTransfer).then(take);
      }}
    >
      <svg
        width="34"
        height="34"
        viewBox="0 0 24 24"
        fill="none"
        stroke="var(--ba-link)"
        strokeWidth="1.5"
        strokeLinecap="round"
        aria-hidden="true"
      >
        <path d="M12 16V5M7 9l5-5 5 5M4 19h16" />
      </svg>
      <div className="ws-drop-text">
        <b>Drop a folder or a zip here</b>
        <span>
          Or drop one file to replace it. Setup files are YAML. Tables can be
          CSV, JSON or Excel.
        </span>
      </div>
      <div className="ws-btns">
        <label className="ws-btn ws-pick">
          Choose files
          <input
            type="file"
            multiple
            accept=".zip,.yaml,.yml,.json,.csv,.xlsx,.xls"
            onChange={(event) => {
              take(fromInput(event.target.files));
              event.target.value = "";
            }}
          />
        </label>
        <label className="ws-btn ws-pick">
          Choose a folder
          <input
            id={FOLDER_INPUT_ID}
            type="file"
            {...FOLDER_PICK}
            onChange={(event) => {
              take(fromInput(event.target.files));
              event.target.value = "";
            }}
          />
        </label>
      </div>
      {props.sending.length > 0 && (
        <ul className="ws-sending" aria-live="polite">
          {props.sending.map((name) => (
            <li key={name}>Sending {name}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
