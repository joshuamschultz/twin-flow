import { usePage } from "./ctx";
import { resourceLabel } from "./select";
import type { Kind } from "./types";
import { KIND_LABEL } from "./words";

/** A small shape plus the resource name. Shape and colour both carry the kind. */
export function WhoChip({ resource, kind }: { resource: string; kind: Kind }) {
  const { model } = usePage();
  return <KindChip kind={kind} label={resourceLabel(model, resource)} />;
}

export function KindChip({ kind, label }: { kind: Kind; label?: string }) {
  return (
    <span className={`tfp-who tfp-k-${kind}`} title={KIND_LABEL[kind]}>
      <i aria-hidden="true" />
      {label ?? KIND_LABEL[kind]}
    </span>
  );
}
