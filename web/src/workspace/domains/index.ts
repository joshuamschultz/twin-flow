/**
 * The workspace's per-domain views (TF-007 T-308). A new domain adds one entry here;
 * `ScenarioView`, `ExperimentView`, and the start page look it up and never branch.
 */
import { genericView } from "./generic";
import { manufacturingView } from "./manufacturing";
import { officeView } from "./office";
import { supplyChainView } from "./supplyChain";
import type { DomainView } from "./types";

export type { DomainView } from "./types";

const views: Record<string, DomainView> = Object.fromEntries(
  [manufacturingView, officeView, supplyChainView].map((view) => [
    view.id,
    view,
  ]),
);

/** The view of `domain`; no domain is manufacturing, an unknown one is generic. */
export function domainView(domain?: string | null): DomainView {
  return views[domain ?? "manufacturing"] ?? genericView;
}
