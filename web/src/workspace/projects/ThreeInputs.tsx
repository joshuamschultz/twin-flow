// The three inputs of every run, taught once (4.1, ThreeInputs). After this viewer's first
// import it folds to one line with a "What are these?" button; the choice is per viewer.
import { useState } from "react";
import { KindTag } from "../KindTag";

const KEY = "tf-three-inputs-folded";

export function foldThreeInputs() {
  try {
    localStorage.setItem(KEY, "1");
  } catch {
    // private window: it stays open
  }
}

function readFolded() {
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function ThreeInputs() {
  const [folded, setFolded] = useState(readFolded);
  if (folded)
    return (
      <p className="ws-three-line">
        Every run is a setup, where things stand, and a what-if.{" "}
        <button
          type="button"
          className="ws-linkbtn"
          aria-expanded="false"
          onClick={() => setFolded(false)}
        >
          What are these?
        </button>
      </p>
    );
  return (
    <section className="ws-three" aria-label="What a run is made of">
      <div>
        <KindTag kind="config" />
        <b>How the work runs</b>
        <p>
          Steps, people, pay rates, times. It stays the same from run to run.
        </p>
      </div>
      <div>
        <KindTag kind="state" />
        <b>Today's open work</b>
        <p>Open orders, who is out, what is down. New each time you load.</p>
      </div>
      <div>
        <KindTag kind="whatif" />
        <b>A change to try</b>
        <p>A named change for one question. It never edits your setup.</p>
      </div>
    </section>
  );
}
