import type { Scenario } from "./types";

export type MarkKind = "today" | "pick" | "ok" | "no" | "yours";

export function markKind(s: Scenario): MarkKind {
  if (s.kind === "today") return "today";
  if (s.kind === "custom") return "yours";
  if (s.tags.includes("pick")) return "pick";
  if (s.status !== "ok" || !s.qualifies.ok) return "no";
  return "ok";
}

export function Mark({ kind }: { kind: MarkKind }) {
  return (
    <span
      className={"tfp-mk" + (kind === "ok" ? "" : ` tfp-${kind}`)}
      aria-hidden="true"
    />
  );
}

const TAG_WORDS = {
  pick: "Pick",
  today: "Today",
  cheapest: "Cheapest",
  fastest: "Fastest",
  yours: "Yours",
} as const;

/** Tags after an option name. The pick does not also say cheapest or fastest. */
export function OptionTags({ s }: { s: Scenario }) {
  const tags = s.tags.filter(
    (t) => !((t === "fastest" || t === "cheapest") && s.tags.includes("pick")),
  );
  return (
    <>
      {tags.map((t) => (
        <span
          key={t}
          className={
            "tf-tag" +
            (t === "pick" ? " tf-pick" : t === "yours" ? " tfp-yours" : "")
          }
        >
          {TAG_WORDS[t]}
        </span>
      ))}
    </>
  );
}

/** "My mix 1 at 6 a month" for a mix run at a different volume. */
export function optionName(s: Scenario, jobsPerMonth: number): string {
  if (
    s.status === "ok" &&
    s.kind === "custom" &&
    Math.abs(s.volume_x - 1) > 1e-9
  )
    return `${s.label} at ${Math.round(s.volume_x * jobsPerMonth * 10) / 10} a month`;
  return s.label;
}
