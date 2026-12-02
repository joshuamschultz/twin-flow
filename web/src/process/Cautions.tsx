// Before you decide: up to three cautions under the hero (DESIGN.md 4.2).
import { SectionLink } from "../decision/primitives";

type Caution = {
  id: string;
  tone: "warn" | "info";
  title: string;
  body: string;
  section: string;
};

export function Cautions({
  cautions,
  eyebrow = "Before you decide",
}: {
  cautions: Caution[];
  eyebrow?: string;
}) {
  const shown = cautions.slice(0, 3);
  if (!shown.length) return null;
  return (
    <div className="tf-wrap" id="cautions" data-section="cautions">
      <h2 className="tf-sr">{eyebrow}</h2>
      <div className="tf-watch">
        {shown.map((c, i) => (
          <div
            className={"tf-card" + (c.tone === "info" ? " tfp-info" : "")}
            key={c.id}
            data-caution={c.id}
          >
            <div className="tf-eyebrow">
              {eyebrow} · {i + 1}
            </div>
            <h3>{c.title}</h3>
            <p>{c.body}</p>
            <SectionLink to={c.section} className="tfp-watch-link">
              See the detail
            </SectionLink>
          </div>
        ))}
      </div>
    </div>
  );
}
