// "Try your own mix": the builder panel of live mode (process-report/DESIGN.md 5).
// An <aside>, not a modal: the page stays live behind it.
import { useEffect, useMemo, useRef, useState } from "react";
import { usePage } from "../ctx";
import { OptionTags } from "../Marks";
import { byId, resourceLabel, stepMeta } from "../select";
import type { LiveMeta, ScenarioOk } from "../types";
import {
  capital,
  dollars,
  fasterSlower,
  lessMore,
  moreFewer,
  n1,
  plural,
  tone,
} from "../words";
import { changedFrom, MAX_MIXES, type Mix, type MixState } from "./mixes";

type Props = {
  meta: LiveMeta;
  state: MixState;
  onRun: (req: {
    label: string;
    based_on: string;
    assign: Record<string, string>;
    volume_x: number;
    include: ("break_even" | "volume_sweep")[];
  }) => void;
  onRemove: (id: string) => void;
  onClose: () => void;
};

function assignmentOf(s: ScenarioOk | undefined): Record<string, string> {
  return Object.fromEntries(
    (s?.steps ?? [])
      .filter((r) => r.present)
      .map((r) => [r.step, r.who.resource]),
  );
}

function RunResult({
  mix,
  onRemove,
}: {
  mix: Mix;
  onRemove: (id: string) => void;
}) {
  const { pick, unit } = usePage();
  const s = mix.scenario;
  const v = s.vs_today!;
  const [copied, setCopied] = useState(false);
  const gap = pick
    ? pick.summary.cost_per_job.mean - s.summary.cost_per_job.mean
    : 0;
  const sameVolume = Math.abs(s.volume_x - 1) < 1e-9;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(mix.twinYaml);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };
  let line;
  if (!s.qualifies.ok)
    line = (
      <p className="tfp-no">
        It would not be picked. {s.qualifies.reasons[0] ?? ""}
      </p>
    );
  else if (mix.beatsPick && sameVolume)
    line = (
      <p>
        <b>
          It beats the pick by {dollars(Math.max(0, gap))} per {unit}
        </b>{" "}
        and passes both checks. {s.payback?.words ?? ""}
      </p>
    );
  else
    line = (
      <p>
        {pick && gap < 0
          ? `The pick is still better by ${dollars(gap)} per ${unit}.`
          : "It passes both checks."}{" "}
        {sameVolume ? (s.payback?.words ?? "") : ""}
      </p>
    );
  return (
    <div className="tfp-result" aria-live="polite" data-testid="run-result">
      <div className="tf-eyebrow">
        Last run · {v.sure.runs} test runs · {n1(mix.seconds)} seconds
      </div>
      <h3>
        {s.label}
        <OptionTags s={s} />
      </h3>
      <div className="tfp-pills">
        <span className={`tf-pill tf-${tone(v.cost_per_job.mean)}`}>
          {lessMore(v.cost_per_job.mean)}
          {sameVolume ? "" : ` per ${unit}`}
        </span>
        <span className={`tf-pill tf-${tone(v.lead_days_p50.mean)}`}>
          {fasterSlower(v.lead_days_p50.mean)}
        </span>
        <span className={`tf-pill tf-${tone(v.escaped_per_100.mean)}`}>
          {moreFewer(v.escaped_per_100.mean)}
        </span>
      </div>
      {line}
      <div className="tfp-acts">
        <button type="button" className="tf-btn" onClick={copy}>
          {copied ? "Copied" : "Copy for twin.yaml"}
        </button>
        <button type="button" className="tf-btn" onClick={() => onRemove(s.id)}>
          Remove
        </button>
      </div>
    </div>
  );
}

export function ScenarioBuilder({
  meta,
  state,
  onRun,
  onRemove,
  onClose,
}: Props) {
  const { model, all, pick, today: t, units } = usePage();
  const heading = useRef<HTMLHeadingElement>(null);
  const startDefault = pick?.id ?? meta.start_from[0]?.id ?? "today";
  const [name, setName] = useState(`My mix ${state.mixes.length + 1}`);
  const [basedOn, setBasedOn] = useState(startDefault);
  const [volume, setVolume] = useState(1);
  const base = useMemo(
    () => assignmentOf(byId(all, basedOn) as ScenarioOk),
    [all, basedOn],
  );
  const [assign, setAssign] = useState<Record<string, string>>(base);
  const [ran, setRan] = useState<Record<string, string> | null>(null);
  const todayOf = useMemo(() => assignmentOf(t), [t]);
  const last = state.mixes[state.mixes.length - 1];

  useEffect(() => {
    heading.current?.focus();
  }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  useEffect(() => {
    if (!state.running && !state.error && last)
      setName(`My mix ${state.mixes.length + 1}`);
  }, [state.running, state.error, state.mixes.length, last]);

  const reference = ran ?? base;
  const pending = Object.keys(assign).filter((k) => assign[k] !== reference[k]);
  const volumeChanged = ran === null && Math.abs(volume - 1) > 1e-9;
  const npend = pending.length + (volumeChanged ? 1 : 0);
  const jobs = meta.volume.jobs_per_month;
  const goal = model.economics.target_jobs_per_month;
  const realJobs = Math.round(volume * jobs * 100) / 100;
  const jobsNote =
    Math.abs(volume - 1) < 1e-9
      ? " (today)"
      : goal && Math.abs(realJobs - goal) < 1e-6
        ? " (your goal)"
        : "";
  const issueStep =
    state.error && state.error !== "network" ? state.error.step : undefined;
  const full = state.mixes.length >= MAX_MIXES;

  const run = () => {
    onRun({
      label: name.trim() || `My mix ${state.mixes.length + 1}`,
      based_on: basedOn,
      assign: changedFrom(base, assign),
      volume_x: volume,
      include: ["break_even"],
    });
    setRan(assign);
  };
  const scale = [
    meta.volume.min_x,
    1,
    goal ? goal / jobs : null,
    meta.volume.max_x,
  ].filter(
    (x, i, a): x is number =>
      x !== null &&
      x >= meta.volume.min_x &&
      x <= meta.volume.max_x &&
      a.indexOf(x) === i,
  );
  return (
    <aside
      className="tfp-drawer"
      aria-label="Try your own mix"
      data-testid="builder"
    >
      <header>
        <div className="tfp-r">
          <h2 ref={heading} tabIndex={-1}>
            Try your own mix
          </h2>
          <button
            type="button"
            className="tf-btn"
            onClick={onClose}
            aria-label="Close builder"
          >
            Close
          </button>
        </div>
        <p>Pick who does each step. Press Run. Your mix joins every chart.</p>
        <p>Mixes live in this tab only. Copy the ones you want to keep.</p>
      </header>
      <div className="tfp-body">
        {last && <RunResult mix={last} onRemove={onRemove} />}
        <div className="tfp-fld2">
          <div className="tfp-fld">
            <label htmlFor="tfp-name">Name</label>
            <input
              id="tfp-name"
              type="text"
              value={name}
              disabled={state.running}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div className="tfp-fld">
            <label htmlFor="tfp-base">Start from</label>
            <select
              id="tfp-base"
              value={basedOn}
              disabled={state.running}
              onChange={(e) => {
                setBasedOn(e.target.value);
                setAssign(
                  assignmentOf(byId(all, e.target.value) as ScenarioOk),
                );
                setRan(null);
              }}
            >
              {meta.start_from.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="tfp-fld">
          <label htmlFor="tfp-vol">
            {capital(units)} a month{" "}
            <b>
              {n1(realJobs)}
              {jobsNote}
            </b>
          </label>
          <input
            id="tfp-vol"
            type="range"
            min={meta.volume.min_x}
            max={meta.volume.max_x}
            step={meta.volume.step_x}
            value={volume}
            disabled={state.running}
            aria-valuetext={`${n1(realJobs)} ${units} a month${jobsNote}`}
            onChange={(e) => {
              setVolume(Number(e.target.value));
              setRan(null);
            }}
          />
          <div className="tfp-scale" aria-hidden="true">
            {scale.map((x) => (
              <span key={x}>
                {n1(x * jobs)}
                {x === 1
                  ? " today"
                  : goal && Math.abs(x * jobs - goal) < 1e-6
                    ? " goal"
                    : ""}
              </span>
            ))}
          </div>
        </div>
        {model.phases.map((p) => {
          const steps = meta.steps.filter(
            (s) => stepMeta(model, s.id).phase === p.id,
          );
          if (!steps.length) return null;
          return (
            <div key={p.id}>
              <div className="tfp-sb-phase">{p.name}</div>
              {steps.map((st) => {
                const m = stepMeta(model, st.id);
                const was = todayOf[st.id];
                if (st.locked || st.can_use.length === 0)
                  return (
                    <div className="tfp-sb-row tfp-locked" key={st.id}>
                      <div className="tfp-nm">
                        {m.label}
                        <small>{st.locked ?? "This step cannot change."}</small>
                      </div>
                      <div className="tfp-lock">
                        <span aria-hidden="true">🔒 </span>
                        {resourceLabel(model, was ?? "")}
                      </div>
                    </div>
                  );
                const cur = assign[st.id] ?? was;
                const isPending = pending.includes(st.id);
                const changed = cur !== was;
                const warn = st.warn[cur];
                const noAgent =
                  m.work === "hands" &&
                  !st.can_use.some(
                    (r) =>
                      model.resources.find((x) => x.id === r)?.kind === "agent",
                  );
                const status = isPending
                  ? "Changed, not run yet"
                  : warn
                    ? warn
                    : changed
                      ? `Was: ${resourceLabel(model, was)}`
                      : noAgent
                        ? "Hands-on work. No AI agent."
                        : "";
                return (
                  <div
                    key={st.id}
                    className={
                      "tfp-sb-row" +
                      (isPending
                        ? " tfp-pending"
                        : changed
                          ? " tfp-changed"
                          : "") +
                      (issueStep === st.id ? " tfp-bad" : "")
                    }
                    data-step={st.id}
                  >
                    <div className="tfp-nm">
                      {m.label}
                      {status && <small>{status}</small>}
                    </div>
                    <select
                      aria-label={`Who does: ${m.label}`}
                      value={cur}
                      disabled={state.running}
                      onChange={(e) =>
                        setAssign({ ...assign, [st.id]: e.target.value })
                      }
                    >
                      {st.can_use.map((r) => (
                        <option key={r} value={r}>
                          {resourceLabel(model, r)}
                          {r === was ? " (today)" : ""}
                        </option>
                      ))}
                    </select>
                  </div>
                );
              })}
            </div>
          );
        })}
      </div>
      <footer>
        {state.error && (
          <p className="tfp-issue" role="alert">
            {state.error === "network"
              ? "The run did not finish. Nothing changed. Try again."
              : state.error.words}
          </p>
        )}
        <div className="tfp-r">
          <span style={{ flex: 1 }}>
            {state.running ? (
              <>Running {meta.max_runs} test runs…</>
            ) : npend ? (
              <b style={{ color: "var(--tf-loss-text)" }}>
                {npend} {plural(npend, "change")} not run yet.
              </b>
            ) : (
              "No changes since the last run."
            )}{" "}
            About {meta.typical_seconds} seconds.
          </span>
          <button
            type="button"
            className="tf-btn"
            disabled={state.running}
            onClick={() => {
              setAssign(base);
              setVolume(1);
              setRan(null);
            }}
          >
            Reset
          </button>
          <button
            type="button"
            className="tf-btn tf-primary"
            disabled={state.running || full}
            onClick={run}
            title={
              full
                ? `You can keep ${MAX_MIXES} mixes. Remove one first.`
                : undefined
            }
          >
            {state.running ? "Running…" : "Run"}
          </button>
        </div>
        {state.running && (
          <div className="tfp-progress" aria-hidden="true">
            <i />
          </div>
        )}
        {full && !state.running && (
          <p className="tfp-note">
            You can keep {MAX_MIXES} mixes. Remove one to run another.
          </p>
        )}
      </footer>
    </aside>
  );
}
