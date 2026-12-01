// The draft on the server (D-189): form edits wait a moment, then go in one PUT. Every call
// goes through one queue, so the newest answer always wins and an undo never races an edit.
import { useCallback, useEffect, useRef, useState } from "react";
import { projectsApi, type SetupDraftEdit } from "../api";

export const DRAFT_WAIT = 500;

export function useDraft(
  projectId: string,
  onModel: (raw: unknown) => void,
  onError: (words: string) => void,
) {
  const pending = useRef(new Map<string, unknown>());
  const timer = useRef<number | undefined>(undefined);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const [busy, setBusy] = useState(0);
  const handlers = useRef({ onModel, onError });
  handlers.current = { onModel, onError };

  /** Run one call after the ones before it. */
  const run = useCallback(<T>(call: () => Promise<T>): Promise<void> => {
    setBusy((n) => n + 1);
    const next = queue.current.then(call).then(
      (raw) => handlers.current.onModel(raw),
      (failure: Error) => handlers.current.onError(failure.message),
    );
    queue.current = next.finally(() => setBusy((n) => n - 1));
    return queue.current as Promise<void>;
  }, []);

  const send = useCallback(
    (edit: SetupDraftEdit) =>
      run(() => projectsApi.setup.putDraft(projectId, edit)),
    [projectId, run],
  );

  /** Send the waiting edits now. Resolves when every call before it is done. */
  const flush = useCallback(() => {
    window.clearTimeout(timer.current);
    if (!pending.current.size) return queue.current as Promise<void>;
    const changes = [...pending.current].map(([path, value]) => ({
      path,
      value,
    }));
    pending.current.clear();
    return send({ changes });
  }, [send]);

  const edit = useCallback(
    (path: string, value: unknown) => {
      pending.current.set(path, value);
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => void flush(), DRAFT_WAIT);
    },
    [flush],
  );

  /** Forget a waiting edit (before an undo of the same path). */
  const forget = useCallback((path: string) => {
    pending.current.delete(path);
  }, []);

  // Leaving the page sends what is waiting: the draft lives on the server.
  const flushRef = useRef(flush);
  flushRef.current = flush;
  useEffect(() => () => void flushRef.current(), []);

  return { edit, flush, send, run, forget, busy: busy > 0 };
}
