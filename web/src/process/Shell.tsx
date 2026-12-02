// The standard page frame (docs/design/DESIGN.md 0.1) for the process pages, with two
// additions the shared Page does not have: a slot at the end of the section bar for the
// "Compare today with" picker, and a class on the root when the builder is open.
import { useContext, useEffect, useState, type ReactNode } from "react";
import {
  MainLandmark,
  scrollToSection,
  SectionLink,
} from "../decision/primitives";
import { TooltipHost } from "../decision/Tooltip";
import { readParams, setViewParam, ShellContext } from "../decision/viewState";

export type SectionRef = { id: string; label: string };

function useActiveSection(sections: SectionRef[]): string {
  const [active, setActive] = useState(sections[0]?.id ?? "");
  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const e of entries) if (e.isIntersecting) setActive(e.target.id);
      },
      { rootMargin: "-110px 0px -65% 0px" },
    );
    for (const s of sections) {
      const el = document.getElementById(s.id);
      if (el) observer.observe(el);
    }
    return () => observer.disconnect();
  }, [sections]);
  return active;
}

function currentTheme(): "light" | "dark" {
  const set = document.documentElement.dataset.theme;
  if (set === "light" || set === "dark") return set;
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

function ThemeToggle() {
  const shell = useContext(ShellContext);
  const [, redraw] = useState(0);
  const flip = () => {
    const next = currentTheme() === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    if (shell === "offline") setViewParam(shell, "theme", next);
    redraw((n) => n + 1);
  };
  return (
    <button
      type="button"
      className="tf-btn"
      onClick={flip}
      aria-label="Switch light or dark theme"
    >
      Light / dark
    </button>
  );
}

export function ProcessShell(props: {
  view: string;
  crumb: ReactNode;
  sections: SectionRef[];
  actions?: ReactNode;
  barEnd?: ReactNode;
  footer?: ReactNode;
  builderOpen?: boolean;
  aside?: ReactNode;
  /** False inside the workspace: its run header holds the crumb and the actions. */
  topRow?: boolean;
  children: ReactNode;
}) {
  const shell = useContext(ShellContext);
  const active = useActiveSection(props.sections);
  useEffect(() => {
    const tab = readParams(
      shell === "offline" ? window.location.hash : window.location.search,
    ).tab;
    if (tab && tab !== props.sections[0]?.id) scrollToSection(tab);
  }, [shell, props.sections]);
  return (
    <TooltipHost>
      <div
        className={"tf-root" + (props.builderOpen ? " tfp-builder-open" : "")}
        data-view={props.view}
      >
        <div className="tfp-shift">
          <header className="tf-top">
            {props.topRow !== false && (
              <div className="tf-wrap tf-top-row">
                {shell === "offline" && (
                  <span className="tf-brand">
                    twinflow<i>.</i>
                  </span>
                )}
                <span className="tf-crumb">{props.crumb}</span>
                <span className="tf-spacer" />
                <ThemeToggle />
                <button
                  type="button"
                  className="tf-btn"
                  onClick={() => window.print()}
                >
                  Print
                </button>
                {props.actions}
              </div>
            )}
            <div className="tf-wrap tfp-bar-row">
              <nav className="tf-tabs" aria-label="Sections">
                {props.sections.map((s) => (
                  <SectionLink key={s.id} to={s.id} current={s.id === active}>
                    {s.label}
                  </SectionLink>
                ))}
              </nav>
              {props.barEnd}
            </div>
          </header>
          {/* the workspace page owns the one main landmark; the offline file has none */}
          <MainLandmark shell={shell} className="tf-main">
            {props.children}
          </MainLandmark>
          {props.footer && (
            <footer className="tf-wrap tf-footer">{props.footer}</footer>
          )}
        </div>
        {props.aside}
      </div>
    </TooltipHost>
  );
}
