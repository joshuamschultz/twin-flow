// A small tag with a coloured square and its word (DESIGN.md workspace-process 2 and 5).
// File kinds on the Projects page, and the question tags (Forecast, Analysis, Improve).
// The colour is never the only signal: the tag always carries its word.
export type Kind =
  | "config"
  | "canvas"
  | "state"
  | "table"
  | "whatif"
  | "other"
  | "forecast"
  | "analysis"
  | "improve";

export const KIND_WORDS: Record<Kind, string> = {
  config: "Setup",
  canvas: "Process map",
  state: "Where things stand",
  table: "Table",
  whatif: "What-if",
  other: "Other file",
  forecast: "Forecast",
  analysis: "Analysis",
  improve: "Improve",
};

export function KindTag(props: { kind: string; label?: string }) {
  const word = props.label ?? KIND_WORDS[props.kind as Kind] ?? props.kind;
  return <span className={`ws-kind ${props.kind}`}>{word}</span>;
}
