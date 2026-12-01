"""Config-first settings for the process twin (TF-007 REQ-263, D-176, D-179).

Every default number lives in `process-defaults.yaml` (package data). A project file of the
same name next to `twin.yaml` overrides it key by key. `AnalysisSettings` is the typed view
of its `analysis:` block; analysis, sweeps and the writer read nothing else.

`config_digest` names the resolved config (canvas, twin.yaml, defaults) so a result says
which config made it. State and what-ifs never change these objects (D-179).
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from twinflow.model.loader import parse_document

DEFAULTS_FILE = "process-defaults.yaml"
PACKAGE_DEFAULTS = Path(__file__).parent / DEFAULTS_FILE


def _merge(base: Mapping[str, Any], over: Mapping[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in over.items():
        if isinstance(value, Mapping) and isinstance(out.get(key), Mapping):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def _read(path: Path) -> dict[str, Any]:
    raw = parse_document(path.read_bytes()) or {}
    if not isinstance(raw, Mapping):
        raise ValueError(f"{path.name} must be a mapping of settings")
    return dict(raw)


@cache
def _package_defaults() -> dict[str, Any]:
    return _read(PACKAGE_DEFAULTS)


def load_defaults(project_dir: str | Path | None = None) -> dict[str, Any]:
    """The package defaults with the project's `process-defaults.yaml` laid over them."""
    data = _package_defaults()
    if project_dir is not None:
        local = Path(project_dir) / DEFAULTS_FILE
        if local.is_file():
            data = _merge(data, _read(local))
    copy: dict[str, Any] = json.loads(json.dumps(data))  # callers never touch the cache
    return copy


# name -> (path under `analysis:`, check, plain rule)
_SHARE = (lambda v: 0 < v < 1, "between 0 and 1")
_POSITIVE = (lambda v: v > 0, "above 0")
_COUNT = (lambda v: isinstance(v, int) and v >= 1, "a whole number of 1 or more")
_FIELDS: dict[str, tuple[tuple[str, ...], tuple[Any, str]]] = {
    "confidence": (("confidence",), _SHARE),
    "warmup_count_by": (
        ("warmup", "count_by"),
        (lambda v: v in ("arrival", "finish"), "arrival or finish"),
    ),
    "count_open_jobs": (
        ("warmup", "count_open_jobs"),
        (lambda v: isinstance(v, bool), "true or false"),
    ),
    "break_even_replications": (("break_even", "replications"), _COUNT),
    "sweep_replications": (("sweep", "replications"), _COUNT),
    "slower_limit": (("verdict", "slower_limit"), (lambda v: v >= 0, "0 or more")),
    "escape_limit": (("verdict", "escape_limit"), (lambda v: v >= 0, "0 or more")),
    "search_top": (("break_even", "search_top"), (lambda v: 0 < v <= 1, "above 0, at most 1")),
    "search_runs": (("break_even", "runs"), (lambda v: isinstance(v, int) and v >= 3, "3 or more")),
    "volume_xs": (("sweep", "volume_xs"), (lambda v: len(v) > 0 and min(v) > 0, "positive")),
    "busy_limit": (("sweep", "busy_limit"), _POSITIVE),
    "busy_cap": (("sweep", "busy_cap"), _POSITIVE),
    "late_chance": (("forecast", "late_chance"), _SHARE),
    "late_list_max": (("forecast", "late_list_max"), _COUNT),
    "near_full": (("words", "near_full"), _SHARE),
    "mostly_guesses": (("words", "mostly_guesses"), _SHARE),
    "cautions_max": (("words", "cautions_max"), _COUNT),
    "summary_max": (("words", "summary_max"), _COUNT),
    "top_n": (("portfolio", "top_n"), _COUNT),
    "changes_max": (("portfolio", "changes_max"), _COUNT),
    "almost_full": (("portfolio", "almost_full"), _SHARE),
}


@dataclass(frozen=True)
class AnalysisSettings:
    """The `analysis:` block of process-defaults.yaml. Field docs live in that file."""

    confidence: float
    warmup_count_by: str
    count_open_jobs: bool
    break_even_replications: int
    sweep_replications: int
    slower_limit: float
    escape_limit: float
    search_top: float
    search_runs: int
    volume_xs: tuple[float, ...]
    busy_limit: float
    busy_cap: float
    late_chance: float
    late_list_max: int
    near_full: float
    mostly_guesses: float
    cautions_max: int
    summary_max: int
    top_n: int
    changes_max: int
    almost_full: float

    @classmethod
    def from_block(cls, block: Mapping[str, Any]) -> AnalysisSettings:
        values: dict[str, Any] = {}
        for name, (path, (ok, rule)) in _FIELDS.items():
            node: Any = block
            for key in path:
                if not isinstance(node, Mapping) or key not in node:
                    raise ValueError(f"analysis.{'.'.join(path)} is missing from {DEFAULTS_FILE}")
                node = node[key]
            value = tuple(node) if isinstance(node, list) else node
            try:
                good = bool(ok(value))
            except TypeError:
                good = False
            if not good:
                raise ValueError(f"analysis.{'.'.join(path)} must be {rule}, not {node!r}")
            values[name] = value
        return cls(**values)

    @classmethod
    def default(cls) -> AnalysisSettings:
        return _default_settings()


@cache
def _default_settings() -> AnalysisSettings:
    return AnalysisSettings.from_block(_package_defaults()["analysis"])


def load_analysis_settings(project_dir: str | Path | None = None) -> AnalysisSettings:
    """Analysis settings for a project folder (package defaults when it has none)."""
    if project_dir is None:
        return AnalysisSettings.default()
    return AnalysisSettings.from_block(load_defaults(project_dir).get("analysis") or {})


# --- config digest -------------------------------------------------------------------------------


def _plain(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        out = {f.name: _plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
        kind = getattr(type(value), "kind", None)
        if isinstance(kind, str):
            out["kind"] = kind
        return out
    if isinstance(value, Mapping):
        return {str(k): _plain(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, list | tuple | set | frozenset):
        items = [_plain(v) for v in value]
        return sorted(items, key=json.dumps) if isinstance(value, set | frozenset) else items
    return value


def config_digest(*parts: Any) -> str:
    """A stable 16-hex name for resolved config objects (canvas, overlay, settings)."""
    text = json.dumps([_plain(p) for p in parts], sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:16]
