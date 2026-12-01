/// <reference types="vite/client" />
// Entry of the offline and served process template. Picks the page by `view`, and a
// process view by its question (views.tsx), the same entry the workspace uses.
import React from "react";
import ReactDOM from "react-dom/client";
import "../index.css";
import "../decision/tokens.css";
import "../decision/fonts/fonts.css";
import "../decision/decision.css";
import "../report/report.css";
import "./process.css";
import { applyThemeFromUrl } from "../decision/Page";
import { ProcessApp, readModel } from "./ProcessApp";

async function devModel() {
  // The dev server has no data inlined. ?data=portfolio|forecast picks another example.
  const which = new URLSearchParams(window.location.search).get("data");
  const mod =
    which === "portfolio"
      ? await import("../../../docs/design/process-report/example.portfolio.json")
      : which === "forecast"
        ? await import("../../../docs/design/workspace-process/example.forecast.json")
        : await import("../../../docs/design/process-report/example.process-results.json");
  return mod.default as unknown as Record<string, unknown>;
}

applyThemeFromUrl();
const root = ReactDOM.createRoot(document.getElementById("root")!);
const inline = readModel(document);
const start = async () => {
  const model = inline ?? (import.meta.env.DEV ? await devModel() : null);
  root.render(
    <React.StrictMode>
      <ProcessApp model={model} />
    </React.StrictMode>,
  );
};
void start();
