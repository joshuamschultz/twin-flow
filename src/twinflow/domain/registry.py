"""Small registry shared by capsule and application layers."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

# `domain: custom` names an engine file (TF-006, REQ-223). It is user code, so only the CLI
# and in-process Python run it (D-139); the registry says so in plain words.
CUSTOM_DOMAIN = "custom"
CUSTOM_ENGINE_MESSAGE = (
    "custom engines run from the command line or Python, not through this service: "
    "a custom engine is code in the project's engines/ folder"
)


@dataclass(frozen=True)
class DomainIssue:
    path: str
    message: str
    severity: str = "error"
    suggestion: str | None = None


class DomainAdapter(Protocol):
    """What every domain provides.

    Optional methods, looked up by the registry with defaults (T-308):
    `describe_graph(model, snapshot, description) -> {nodes, edges, orders}` and
    `finish_replication(sample) -> None`. `experiment_keys` and `validate_experiment`
    are optional too.
    """

    domain: str
    capabilities: frozenset[str]

    def validate(
        self, model: Mapping[str, Any], snapshot: Mapping[str, Any]
    ) -> list[DomainIssue]: ...
    def describe(
        self, model: Mapping[str, Any], snapshot: Mapping[str, Any]
    ) -> dict[str, object]: ...
    def evaluate(
        self,
        model: Mapping[str, Any],
        snapshot: Mapping[str, Any],
        *,
        seed: int = 0,
        artifact_dir: str | None = None,
        limits: Mapping[str, Any] | None = None,
    ) -> dict[str, object]: ...


def default_graph(
    model: Mapping[str, Any], snapshot: Mapping[str, Any], description: Mapping[str, Any]
) -> dict[str, Any]:
    """The workspace graph of a domain without its own `describe_graph` (T-308).

    Tasks come from `description["nodes"]` and prerequisites from `description["edges"]`;
    the demand is the snapshot's `cases`.
    """
    nodes = [
        {**node, "label": node["id"], "kind": "task", "skill": node.get("role")}
        for node in description.get("nodes", [])
    ]
    edges = [
        {"source": edge["from"], "target": edge["to"], "label": "requires"}
        for edge in description.get("edges", [])
    ]
    return {"nodes": nodes, "edges": edges, "orders": len(snapshot.get("cases", []))}


class DomainRegistry:
    """Explicitly registered adapters; no dynamic imports or agent framework."""

    def __init__(self) -> None:
        self._adapters: dict[str, DomainAdapter] = {}

    def register(self, adapter: DomainAdapter) -> None:
        if not adapter.domain or adapter.domain in self._adapters:
            raise ValueError(f"domain already registered: {adapter.domain!r}")
        self._adapters[adapter.domain] = adapter

    def get(self, domain: str) -> DomainAdapter:
        if domain == CUSTOM_DOMAIN and domain not in self._adapters:
            raise KeyError(CUSTOM_ENGINE_MESSAGE)
        try:
            return self._adapters[domain]
        except KeyError as exc:
            raise KeyError(f"unsupported domain: {domain}") from exc

    def validate(
        self, domain: str, model: Mapping[str, Any], snapshot: Mapping[str, Any]
    ) -> list[DomainIssue]:
        return self.get(domain).validate(model, snapshot)

    def describe(
        self, domain: str, model: Mapping[str, Any], snapshot: Mapping[str, Any]
    ) -> dict[str, object]:
        return self.get(domain).describe(model, snapshot)

    def evaluate(
        self, domain: str, model: Mapping[str, Any], snapshot: Mapping[str, Any], **kwargs: Any
    ) -> dict[str, object]:
        return self.get(domain).evaluate(model, snapshot, **kwargs)

    def describe_graph(
        self,
        domain: str,
        model: Mapping[str, Any],
        snapshot: Mapping[str, Any],
        description: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Workspace nodes, edges, and demand count: the adapter's `describe_graph`, if any.

        Optional hook (T-308): an adapter without it gets `default_graph`.
        """
        hook = getattr(self.get(domain), "describe_graph", None)
        if hook is None:
            return default_graph(model, snapshot, description)
        return dict(hook(model, snapshot, description))

    def finish_replication(self, domain: str, sample: dict[str, Any]) -> None:
        """Let the adapter complete one replication's sample in place (optional hook)."""
        hook = getattr(self.get(domain), "finish_replication", None)
        if hook is not None:
            hook(sample)

    def experiment_limits(self, domain: str, experiment: Mapping[str, Any]) -> dict[str, Any]:
        """The experiment keys this domain's adapter asks for (`experiment_keys`), as limits.

        An adapter opts in with an `experiment_keys` attribute (for example `policy`); the
        others receive nothing extra, so their behavior does not change.
        """
        wanted: frozenset[str] = getattr(self.get(domain), "experiment_keys", frozenset())
        return {key: experiment[key] for key in sorted(wanted) if key in experiment}

    def capabilities(self) -> dict[str, frozenset[str]]:
        return {name: adapter.capabilities for name, adapter in self._adapters.items()}


registry = DomainRegistry()
