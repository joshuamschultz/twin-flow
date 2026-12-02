// 1 · The question: three cards in one radio group (DESIGN.md workspace-process 4.2).
// Native radios, so arrow keys move between them.
import type { Question } from "../api";
import { KindTag } from "../KindTag";

export const QUESTIONS: {
  id: Question;
  title: string;
  gets: (unit: string, units: string) => string;
}[] = [
  {
    id: "forecast",
    title: "When will it be done?",
    gets: (_, units) =>
      `A finish date for every open ${units.replace(/s$/, "")}, who is likely late, and when the backlog is gone.`,
  },
  {
    id: "analysis",
    title: "Where do time and money go?",
    gets: (unit) =>
      `What one ${unit} costs, step by step, where it waits, and who is busy.`,
  },
  {
    id: "improve",
    title: "What should we change?",
    gets: () =>
      "Every option against today, the best one, what it saves, and when it pays back.",
  },
];

export function RequestPicker(props: {
  value: Question;
  unit: string;
  units: string;
  canForecast: boolean;
  onChange: (q: Question) => void;
}) {
  return (
    <div className="ws-box">
      <span className="ws-stepno">1 · The question</span>
      <div className="ws-asks" role="radiogroup" aria-label="The question">
        {QUESTIONS.map((q) => {
          const off = q.id === "forecast" && !props.canForecast;
          return (
            <label key={q.id} className="ws-ask" data-off={off || undefined}>
              <input
                type="radio"
                name="ws-question"
                value={q.id}
                checked={props.value === q.id}
                disabled={off}
                onChange={() => props.onChange(q.id)}
              />
              <KindTag kind={q.id} />
              <span className="ws-ask-q">{q.title}</span>
              <span className="ws-ask-p">
                {off
                  ? "Add open work to forecast. Drop a state file and an open-jobs table in Projects."
                  : q.gets(props.unit, props.units)}
              </span>
            </label>
          );
        })}
      </div>
    </div>
  );
}
