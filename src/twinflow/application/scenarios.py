"""The only workspace adapter that knows capsule and simulation implementation details."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from twinflow.domain import registry
from twinflow.instrumentation import compute_kpis
from twinflow.instrumentation.aggregate import aggregate_kpis
from twinflow.instrumentation.sweep import orders_frame
from twinflow.plan.driver import RunDriver
from twinflow.scenario import CapsuleValidationError, ScenarioCapsule, import_legacy, schema
from twinflow.service.serialize import intervals_to_dict, manufacturing_result_details

if TYPE_CHECKING:
    from twinflow.engines.des import StateCapture
    from twinflow.state.economics import Economics
    from twinflow.state.issues import Issue


def capsule_schema() -> dict[str, Any]:
    return schema()


def validate_content(content: str) -> ScenarioCapsule:
    from twinflow.scenario import loads

    return validate_capsule(loads(content))


def load_capsule(path: Path, max_bytes: int) -> ScenarioCapsule:
    """A capsule file with the tables it names read from its folder, validated."""
    return validate_capsule(ScenarioCapsule.load(path, max_bytes=max_bytes))


def validate_capsule(capsule: ScenarioCapsule) -> ScenarioCapsule:
    """The capsule when it may run; raises with every issue otherwise."""
    issues = capsule.validate()
    if issues:
        raise CapsuleValidationError(issues)
    config = capsule.experiment.get("dispatch_policy")
    if config is not None:
        from twinflow.policy import configured_runtime

        if capsule.model.get("domain", "manufacturing") != "manufacturing":
            raise ValueError("dispatch_policy is supported only for manufacturing")
        configured_runtime(config, {item.location_id for item in capsule.compile().model.locations})
    return capsule


def example_capsule(model: Path, plan: Path) -> ScenarioCapsule:
    return import_legacy(model, plan)


def describe(capsule: ScenarioCapsule) -> dict[str, Any]:
    domain = capsule.model.get("domain", "manufacturing")
    if domain != "manufacturing":
        return describe_domain(capsule, str(domain))
    compiled = capsule.compile()
    nodes = [
        {
            "id": spec.location_id,
            "kind": "process",
            "label": spec.location_id,
            "capacity": spec.capacity,
            "skill": spec.labor_skill,
        }
        for spec in compiled.model.locations
    ]
    nodes += [
        {"id": f"stock:{stock.name}", "kind": "stock", "label": stock.name, "unit": stock.uom}
        for stock in compiled.model.stocks
    ]
    edges = [
        {"source": a, "target": b, "label": part}
        for part, steps in compiled.model.routing.items()
        for a, b in zip(steps, steps[1:], strict=False)
    ]
    return {
        "domain": "manufacturing",
        "nodes": nodes,
        "edges": edges,
        "orders": len(compiled.plan),
        "processes": len(compiled.model.locations),
        "stocks": len(compiled.model.stocks),
    }


def evaluate_capsule(
    data: dict[str, Any],
    out: Path,
    reps: int,
    seed: int,
    canceled: Callable[[], bool],
    *,
    piece_release: bool = False,
) -> dict[str, Any]:
    """Sequential bounded replications; no thread-global paths or nested CPU pools."""
    import time

    capsule = ScenarioCapsule.from_dict(data)
    domain = str(capsule.model.get("domain", "manufacturing"))
    if domain != "manufacturing":
        return evaluate_domain(capsule, domain, out, reps, seed, canceled)
    compiled = capsule.compile()
    capture, economics, capture_issues = _state_capture(capsule)
    per_rep = []
    outcomes = []
    policy_traces = []
    out.mkdir(parents=True, exist_ok=True)
    (out / "scenario.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    start = time.monotonic()
    for index in range(reps):
        if canceled():
            raise InterruptedError("Experiment canceled")
        remaining = 120 - (time.monotonic() - start)
        if remaining <= 0:
            raise TimeoutError("Experiment exceeded 120 second compute budget")
        from twinflow.policy import configured_runtime

        config = capsule.experiment.get("dispatch_policy")
        runtime = (
            configured_runtime(config, {item.location_id for item in compiled.model.locations})
            if config is not None
            else None
        )
        run = RunDriver(compiled.model).run(
            compiled.plan,
            seed=seed,
            replication_index=index,
            artifact_dir=out / f"rep-{index:04}",
            decision_runtime=runtime,
            piece_release=piece_release,
            max_sim_time=31_536_000,
            max_events=1_000_000,
            max_wall_seconds=min(remaining, 30),
            observers=() if capture is None else (capture.observer(economics),),
        )
        if runtime is not None:
            policy_traces.append(
                {"replication": index, "decisions": [asdict(row) for row in runtime.trace]}
            )
        kpi = compute_kpis(
            run.event_log_path,
            orders_frame(compiled.plan, compiled.model, run.event_log_path),
            run.horizon,
        )
        per_rep.append(kpi)
        outcomes.append(
            {
                "replication": index,
                "outcome": run.outcome,
                "termination_reason": run.termination_reason,
            }
        )
    aggregate = aggregate_kpis(per_rep)
    result = {
        "schema_version": "1.1",
        "domain": "manufacturing",
        "replications": reps,
        "seed": seed,
        "snapshot": capsule.snapshot,
        "assumptions": capsule.assumptions,
        "intervals": intervals_to_dict(aggregate),
        "outcomes": outcomes,
        "policy_traces": policy_traces,
        "metrics": {
            "on_time_pct": aggregate.on_time_pct.mean,
            "run_hours": sum(k.run_hours for k in per_rep) / reps,
            "setup_hours": sum(k.setup_hours for k in per_rep) / reps,
        },
        "per_replication": [
            {
                "on_time_pct": k.on_time_pct,
                "completion_by_order": k.completion_by_order,
                "wait_seconds_by_location": k.wait_seconds_by_location,
                "on_time_denominator": k.on_time_denominator,
                "censored_order_count": k.censored_order_count,
            }
            for k in per_rep
        ],
        **manufacturing_result_details(per_rep, aggregate),
        "validity": "provisional",
        "interpretation": (
            "Simulation outcomes conditional on model assumptions; not customer commitments."
        ),
    }
    if capture is not None:
        result["state_capture"] = {
            "every_hours": capture.every_hours,
            "decisions": capture.decisions,
            "files": ["moves.parquet", "states.parquet"],
            "issues": [asdict(issue) for issue in capture_issues],
        }
    (out / "result.json").write_text(
        json.dumps(result, indent=2, allow_nan=False), encoding="utf-8"
    )
    return result


def _state_capture(
    capsule: ScenarioCapsule,
) -> tuple[StateCapture | None, Economics | None, list[Issue]]:
    """The `experiment.state_capture` block and the model economics (T-248, REQ-197).

    Returns `(None, ...)` when the block is absent, so the run is unchanged. The capsule
    was validated by `compile()`, so the block parses here.
    """
    from twinflow.engines.des import parse_state_capture
    from twinflow.engines.des_ledger import des_economics

    if "state_capture" not in capsule.experiment:
        return None, None, []
    capture, _ = parse_state_capture(capsule.experiment["state_capture"])
    economics, issues = des_economics(capsule.model)
    return capture, economics, issues


def describe_domain(capsule: ScenarioCapsule, domain: str) -> dict[str, Any]:
    description: dict[str, Any] = dict(registry.describe(domain, capsule.model, capsule.snapshot))
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    if domain == "supply_chain":
        for item in capsule.model.get("items", []):
            nodes.append({"id": item["id"], "label": item["id"], "kind": item["kind"]})
        for bom in capsule.model.get("bom_revisions", []):
            for line in bom.get("lines", []):
                edges.append(
                    {
                        "source": line["item_id"],
                        "target": bom["assembly_item_id"],
                        "label": str(line["quantity"]) + " " + line["uom"],
                    }
                )
        count = len(capsule.snapshot.get("orders", []))
    else:
        for node in description.get("nodes", []):
            nodes.append({**node, "label": node["id"], "kind": "task", "skill": node.get("role")})
        for edge in description.get("edges", []):
            edges.append({"source": edge["from"], "target": edge["to"], "label": "requires"})
        count = len(capsule.snapshot.get("cases", []))
    return {
        "domain": domain,
        "nodes": nodes,
        "edges": edges,
        "orders": count,
        "processes": len(nodes),
        "stocks": len(capsule.snapshot.get("inventory", [])),
        "description": description,
    }


def evaluate_domain(
    capsule: ScenarioCapsule,
    domain: str,
    out: Path,
    reps: int,
    seed: int,
    canceled: Callable[[], bool],
) -> dict[str, Any]:
    import time

    out.mkdir(parents=True, exist_ok=True)
    (out / "scenario.json").write_text(json.dumps(capsule.to_dict(), indent=2), encoding="utf-8")
    samples: list[dict[str, Any]] = []
    started = time.monotonic()
    for index in range(reps):
        if canceled():
            raise InterruptedError("Experiment canceled")
        remaining = 120 - (time.monotonic() - started)
        if remaining <= 0:
            raise TimeoutError("Experiment exceeded 120 second compute budget")
        sample = registry.evaluate(
            domain,
            capsule.model,
            capsule.snapshot,
            seed=seed + index,
            artifact_dir=str(out / f"rep-{index:04}"),
            limits={
                **{
                    k: v
                    for k, v in registry.experiment_limits(domain, capsule.experiment).items()
                    if k != "replications"  # each call here is one replication
                },
                "replications": 1,
                "max_events": 1_000_000,
                "max_sim_time": 31_536_000,
                "max_wall_seconds": min(remaining, 30),
            },
        )
        if domain == "office":
            office_metrics = sample.get("metrics")
            horizon = sample.get("horizon")
            if not isinstance(office_metrics, dict) or not isinstance(horizon, (int, float)):
                raise ValueError("Office adapter returned invalid metrics or horizon")
            office_metrics["elapsed_simulation_seconds"] = float(horizon)
        samples.append(sample)
    keys = samples[0].get("metrics", {}).keys()
    metrics = {key: sum(float(sample["metrics"][key]) for sample in samples) / reps for key in keys}
    result = {
        "schema_version": "1.1",
        "domain": domain,
        "replications": reps,
        "seed": seed,
        "snapshot": capsule.snapshot,
        "assumptions": capsule.assumptions,
        "metrics": metrics,
        "intervals": {},
        "per_replication": samples,
        "outcomes": [
            {"replication": i, "outcome": s["status"], "termination_reason": None}
            for i, s in enumerate(samples)
        ],
        "validity": "provisional",
        "interpretation": "Outcomes conditional on supplied model assumptions; not commitments.",
    }
    (out / "result.json").write_text(
        json.dumps(result, indent=2, allow_nan=False), encoding="utf-8"
    )
    return result
