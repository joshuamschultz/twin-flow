// A read-only look at one file: the first 20 rows of a table, or the text of a YAML file.
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { projectsApi } from "../api";

export function FilePreview(props: {
  projectId: string;
  path: string;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const preview = useQuery({
    queryKey: ["preview", props.projectId, props.path],
    queryFn: () => projectsApi.preview(props.projectId, props.path),
  });
  useEffect(() => {
    const node = dialog.current;
    if (node && !node.open) node.showModal();
  }, []);
  const data = preview.data;
  return (
    <dialog
      ref={dialog}
      className="ws-preview"
      aria-labelledby="ws-preview-title"
      onClose={props.onClose}
      onClick={(event) => {
        if (event.target === dialog.current) dialog.current?.close();
      }}
    >
      <div className="ws-box-head">
        <div>
          <h3 id="ws-preview-title">{props.path}</h3>
          <p className="ws-hint">Read only. To change it, replace the file.</p>
        </div>
        <button
          type="button"
          className="ws-btn sm"
          onClick={() => dialog.current?.close()}
        >
          Close
        </button>
      </div>
      {preview.isLoading && <p className="ws-hint">Opening the file.</p>}
      {preview.error && (
        <p role="alert" className="ws-loss">
          {preview.error.message}
        </p>
      )}
      {data?.text !== undefined && data.text !== null ? (
        <pre className="ws-preview-text" tabIndex={0}>
          {data.text}
        </pre>
      ) : (
        data?.columns && (
          <>
            <p className="ws-hint">
              First {data.rows?.length ?? 0} of{" "}
              {data.total_rows ?? data.rows?.length ?? 0} rows
            </p>
            <div
              className="ws-rowpeek"
              role="region"
              aria-label={`The first rows of ${props.path}`}
              tabIndex={0}
            >
              <table>
                <thead>
                  <tr>
                    {data.columns.map((column) => (
                      <th scope="col" key={column}>
                        {column}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.rows?.map((row, i) => (
                    <tr key={i}>
                      {row.map((cell, j) => (
                        <td key={j}>{cell === null ? "" : String(cell)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )
      )}
    </dialog>
  );
}
