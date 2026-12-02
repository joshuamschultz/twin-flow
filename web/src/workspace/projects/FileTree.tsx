// What is in the folder? One row per file, grouped under data/ and whatifs/ (4.1).
// The facts line ("9 rows · sheet Open") is the fastest proof the right file went in.
import { useRef, useState } from "react";
import type { ProjectFile, ProjectIssue } from "../api";
import { KindTag } from "../KindTag";
import { fileCheck } from "./words";

/** Top-level files first, then each folder in first-seen order. */
export function groupFiles(files: ProjectFile[]): [string, ProjectFile[]][] {
  const groups = new Map<string, ProjectFile[]>([["", []]]);
  for (const file of files) {
    const cut = file.path.lastIndexOf("/");
    const dir = cut < 0 ? "" : file.path.slice(0, cut + 1);
    groups.set(dir, [...(groups.get(dir) ?? []), file]);
  }
  return [...groups.entries()].filter(([, list]) => list.length);
}

export function FileTree(props: {
  files: ProjectFile[];
  issues: ProjectIssue[];
  checking: boolean;
  onPreview: (path: string) => void;
  onReplace: (path: string, file: File) => void;
}) {
  const picker = useRef<HTMLInputElement>(null);
  const [target, setTarget] = useState("");
  const n = props.files.length;
  return (
    <section className="ws-box" aria-labelledby="ws-tree-title">
      <h3 id="ws-tree-title">What is in the folder?</h3>
      <p className="ws-sub">
        {n} {n === 1 ? "file" : "files"}. Each one has a kind. The check reads
        every file each time one changes.
      </p>
      <input
        ref={picker}
        type="file"
        hidden
        aria-hidden="true"
        tabIndex={-1}
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file && target) props.onReplace(target, file);
          event.target.value = "";
        }}
      />
      <table className="ws-ftable" aria-labelledby="ws-tree-title">
        <thead>
          <tr>
            <th scope="col">File, and what is in it</th>
            <th scope="col">Kind</th>
            <th scope="col">Check</th>
            <th scope="col">
              <span className="ws-sr">Replace</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {groupFiles(props.files).map(([dir, files]) => [
            dir && (
              <tr key={dir} className="ws-dir">
                <th scope="colgroup" colSpan={4}>
                  {dir}
                </th>
              </tr>
            ),
            ...files.map((file) => {
              const name = file.path.slice(dir.length);
              const check = fileCheck(file, props.issues, props.checking);
              return (
                <tr
                  key={file.path}
                  className={dir ? "ws-in" : undefined}
                  onClick={(event) => {
                    if ((event.target as HTMLElement).closest("button")) return;
                    props.onPreview(file.path);
                  }}
                >
                  <td>
                    <button
                      type="button"
                      className="ws-fname"
                      aria-label={`Preview ${name}`}
                      onClick={() => props.onPreview(file.path)}
                    >
                      {name}
                    </button>
                    {file.changed && <span className="ws-newtag">NEW</span>}
                    <span className="ws-facts">{file.facts}</span>
                  </td>
                  <td>
                    <KindTag kind={file.kind} />
                  </td>
                  <td>
                    <span className={`ws-st ${check.tone}`}>{check.word}</span>
                  </td>
                  <td>
                    <button
                      type="button"
                      className="ws-btn sm"
                      aria-label={`Replace ${file.path}`}
                      onClick={() => {
                        setTarget(file.path);
                        picker.current?.click();
                      }}
                    >
                      Replace
                    </button>
                  </td>
                </tr>
              );
            }),
          ])}
        </tbody>
      </table>
    </section>
  );
}
