"""COMP-017 ModelValidator, the only safety net, run before any plan exists.

Checks run in order: schema, graph, expression, unit, field-combination; reports every
failure rather than stopping at the first. Each failure names the offending config path
(D-055, ".claude/decisions-log.md").

Inspects the RAW `model.yaml` parse tree directly, never calls
`LocationCompiler.compile()`: so a config broken enough to crash the compiler (e.g. an
`emits` entry with no `qty` and no `scrap` block) surfaces as a `ValidationError` naming
the offending path, never as an uncaught exception (D-007: fail closed on malformed
input). Per-location checks are wrapped so one broken location can never suppress the
checks run on any other location.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from datetime import time as clock_time
from typing import Any, cast
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from twinflow.model.distributions import build_draw, build_noise
from twinflow.model.expressions import ExpressionError, ExpressionSandbox
from twinflow.model.loader import RawModel
from twinflow.policy import DISPATCH_NAMES
from twinflow.primitives.calendar import parse_clock, parse_day
from twinflow.primitives.part import PartTypeRegistry

RawLocation = dict[str, Any]
RawRoutingEntry = dict[str, Any]

# A Location config is schema-valid only once every one of these keys is present.
# Locations missing any of them are excluded from every later phase (graph, expression,
# unit, field-combination) rather than crashing those phases on a missing key.
_REQUIRED_LOCATION_FIELDS = (
    "name",
    "consumes",
    "emits",
    "setup_key",
    "time_model",
    "machine",
    "labor_skill",
)


@dataclass(frozen=True)
class ValidationError:
    """One validation failure, naming the offending config path."""

    path: str
    message: str


class ModelValidator:
    """RawModel -> list[ValidationError]. Runs before any plan exists (D-055)."""

    def __init__(self, registry: PartTypeRegistry, sandbox: ExpressionSandbox) -> None:
        self._registry = registry
        self._sandbox = sandbox

    def validate(self, raw_model: RawModel) -> list[ValidationError]:
        """Run schema -> graph -> expression -> unit -> field-combination checks.

        Every failure is reported; the pass never stops at the first. Empty list
        means the model may run.
        """
        data = raw_model.data
        errors: list[ValidationError] = []

        raw_locations = cast(list[RawLocation], data.get("locations", []))
        indexed_locations = list(enumerate(raw_locations))
        schema_errors, valid_locations = _schema_check_locations(indexed_locations)
        errors.extend(schema_errors)

        locations_by_name = {loc["name"]: loc for _, loc in valid_locations}

        errors.extend(_graph_checks(data, locations_by_name))

        errors.extend(_release_checks(data))
        errors.extend(_calendar_checks(data))
        errors.extend(_draws_checks(data))
        errors.extend(_carry_attrs_checks(data))
        errors.extend(_defect_checks(data, locations_by_name))

        for idx, loc in valid_locations:
            try:
                errors.extend(self._expression_checks(idx, loc))
                errors.extend(_time_model_checks(idx, loc))
                errors.extend(_capacity_checks(idx, loc))
                errors.extend(_unit_checks(idx, loc))
                errors.extend(_field_combination_checks(idx, loc))
                errors.extend(_dispatch_checks(idx, loc))
                errors.extend(_shift_crossing_checks(idx, loc))
            except Exception as exc:  # noqa: BLE001 -- per-location isolation (D-007)
                errors.append(
                    ValidationError(
                        path=f"locations[{idx}]",
                        message=f"unexpected error validating location {loc.get('name')!r}: {exc}",
                    )
                )

        return errors

    def _expression_checks(self, idx: int, loc: RawLocation) -> list[ValidationError]:
        """D-055 expression check: an `attribute_scaled` `scale` naming an
        attribute not declared on `consumes[0]`'s part type is illegal."""
        time_model = loc.get("time_model")
        if not isinstance(time_model, dict) or time_model.get("kind") != "attribute_scaled":
            return []
        scale_expr = time_model.get("scale")
        if not isinstance(scale_expr, str):
            return []

        consumes = loc.get("consumes") or []
        if not consumes:
            return []  # field-combination phase reports "consumes nothing" instead

        part = consumes[0]["thing"]
        path = f"locations[{idx}].time_model.scale"
        try:
            allowed_names = set(self._registry.attributes(part))
        except KeyError:
            return []  # unknown part type is a schema/graph concern, not this check

        try:
            self._sandbox.compile(scale_expr, path, allowed_names)
        except ExpressionError as exc:
            return [ValidationError(path=path, message=str(exc))]
        return []


def _schema_check_locations(
    indexed_locations: list[tuple[int, RawLocation]],
) -> tuple[list[ValidationError], list[tuple[int, RawLocation]]]:
    """Split `locations` into schema errors and locations safe for later phases."""
    errors: list[ValidationError] = []
    valid: list[tuple[int, RawLocation]] = []
    for idx, loc in indexed_locations:
        missing = [field for field in _REQUIRED_LOCATION_FIELDS if field not in loc]
        if missing:
            errors.append(
                ValidationError(
                    path=f"locations[{idx}]",
                    message=f"missing required field(s): {', '.join(missing)}",
                )
            )
            continue
        valid.append((idx, loc))
    return errors, valid


def _produced_things(loc: RawLocation) -> set[str]:
    """Every `thing` a location produces: its `emits` plus its `scrap` output."""
    things = {emit["thing"] for emit in loc.get("emits", [])}
    scrap = loc.get("scrap")
    if scrap is not None:
        things.add(scrap["thing"])
    return things


def _consumed_things(loc: RawLocation) -> set[str]:
    """Every `thing` a location consumes."""
    return {item["thing"] for item in loc.get("consumes", [])}


def _graph_checks(
    data: dict[str, Any], locations_by_name: dict[str, RawLocation]
) -> list[ValidationError]:
    """D-055 graph checks: reachability, missing references, orphan stock, and
    the unbounded rework/scrap-destination cycle rule."""
    errors: list[ValidationError] = []

    machine_names = {m["name"] for m in cast(list[dict[str, Any]], data.get("machines", []))}
    labor_pools = cast(dict[str, Any], data.get("labor", {})).get("pools", [])
    declared_skills = {skill for pool in labor_pools for skill in pool.get("skills", [])}

    # Per-location reference checks (machine, labor_skill), path uses the location's
    # own index in the original `locations` list.
    errors.extend(_location_reference_checks(data, machine_names, declared_skills))
    errors.extend(_shared_machine_checks(data))

    errors.extend(_orphan_stock_checks(data, locations_by_name))
    errors.extend(_output_stock_destination_checks(data))
    errors.extend(_quality_gate_and_material_checks(data, locations_by_name))
    errors.extend(_next_and_join_checks(data, locations_by_name))
    errors.extend(_supplier_checks(data))

    routing = cast(list[RawRoutingEntry], data.get("routing", []))
    model_max_rework = data.get("max_rework")
    for r_idx, entry in enumerate(routing):
        errors.extend(_routing_entry_checks(r_idx, entry, locations_by_name, model_max_rework))

    return errors


def _shared_machine_checks(data: dict[str, Any]) -> list[ValidationError]:
    """Reject conflicting physical-resource declarations across recipe locations."""

    seen: dict[str, tuple[int, object]] = {}
    errors: list[ValidationError] = []
    for index, location in enumerate(cast(list[RawLocation], data.get("locations", []))):
        machine = location.get("machine")
        if not isinstance(machine, str):
            continue
        signature = (location.get("capacity", 1), location.get("breakdown"))
        prior = seen.setdefault(machine, signature)
        if prior != signature:
            errors.append(
                ValidationError(
                    path=f"locations[{index}].machine",
                    message=(
                        f"locations sharing machine {machine!r} must declare identical "
                        "capacity and breakdown"
                    ),
                )
            )
    return errors


def _location_reference_checks(
    data: dict[str, Any], machine_names: set[str], declared_skills: set[str]
) -> list[ValidationError]:
    errors: list[ValidationError] = []
    raw_locations = cast(list[RawLocation], data.get("locations", []))
    for idx, loc in enumerate(raw_locations):
        if "machine" in loc and loc["machine"] not in machine_names:
            errors.append(
                ValidationError(
                    path=f"locations[{idx}].machine",
                    message=f"machine {loc['machine']!r} is not declared in top-level machines",
                )
            )
        if (
            "labor_skill" in loc
            and loc["labor_skill"] is not None  # null = a labor-free step (G4)
            and loc["labor_skill"] not in declared_skills
        ):
            errors.append(
                ValidationError(
                    path=f"locations[{idx}].labor_skill",
                    message=(
                        f"labor_skill {loc['labor_skill']!r} is not declared in any labor pool"
                    ),
                )
            )
    return errors


_VALID_DISPATCH = frozenset(DISPATCH_NAMES)
_VALID_RELEASE = frozenset({"plan", "conwip", "wip_cap"})
_VALID_SHIFT_CROSSING = frozenset({"pause", "finish_unattended", "overtime"})


def _shift_crossing_checks(idx: int, loc: RawLocation) -> list[ValidationError]:
    crossing = loc.get("shift_crossing")
    if crossing is None or crossing in _VALID_SHIFT_CROSSING:
        return []
    return [
        ValidationError(
            path=f"locations[{idx}].shift_crossing",
            message=(
                f"unknown shift crossing {crossing!r}; expected {sorted(_VALID_SHIFT_CROSSING)}"
            ),
        )
    ]


def _budget_checks(pool: dict[str, Any], path: str) -> list[ValidationError]:
    """`budget: {share, period}`: share above 0 and at most 1, period on-shift seconds > 0."""
    budget = pool.get("budget")
    if budget is None:
        return []
    if not isinstance(budget, dict):
        return [ValidationError(path=path, message="budget must be {share, period}")]
    errors = []
    share, period = budget.get("share"), budget.get("period")
    if not isinstance(share, int | float) or isinstance(share, bool) or not 0 < share <= 1:
        errors.append(
            ValidationError(path=f"{path}.share", message="share must be above 0 and at most 1")
        )
    if not isinstance(period, int | float) or isinstance(period, bool) or period <= 0:
        errors.append(
            ValidationError(path=f"{path}.period", message="period must be seconds above 0")
        )
    return errors


def _calendar_checks(data: dict[str, Any]) -> list[ValidationError]:
    """Validate timezone-aware labor calendars before compilation."""
    errors: list[ValidationError] = []
    pools = cast(dict[str, Any], data.get("labor", {})).get("pools", [])
    for pool_index, pool in enumerate(pools):
        errors.extend(_budget_checks(pool, f"labor.pools[{pool_index}].budget"))
        calendar = pool.get("calendar")
        if calendar is None:
            continue
        path = f"labor.pools[{pool_index}].calendar"
        if not isinstance(calendar, dict):
            errors.append(ValidationError(path=path, message="calendar must be a mapping"))
            continue
        timezone = calendar.get("timezone")
        origin = calendar.get("origin")
        weekly = calendar.get("weekly")
        try:
            zone = ZoneInfo(str(timezone))
        except ZoneInfoNotFoundError:
            errors.append(ValidationError(path=f"{path}.timezone", message="unknown IANA timezone"))
            zone = None
        try:
            parsed_origin = datetime.fromisoformat(str(origin))
            if parsed_origin.tzinfo is None:
                raise ValueError("origin must include a UTC offset")
            if zone is not None:
                zone_offset = parsed_origin.astimezone(zone).utcoffset()
                if parsed_origin.utcoffset() != zone_offset:
                    raise ValueError("origin offset does not match timezone at that instant")
        except ValueError as exc:
            errors.append(ValidationError(path=f"{path}.origin", message=str(exc)))
        if not isinstance(weekly, list) or not weekly:
            errors.append(
                ValidationError(path=f"{path}.weekly", message="weekly must be non-empty")
            )
            continue
        seen: dict[int, list[tuple[clock_time, clock_time]]] = {}
        for item_index, item in enumerate(weekly):
            item_path = f"{path}.weekly[{item_index}]"
            try:
                days = [parse_day(str(day)) for day in item["days"]]
                start = parse_clock(str(item["start"]))
                end = parse_clock(str(item["end"]))
                if start == end:
                    raise ValueError("start and end must differ")
                for day in days:
                    seen.setdefault(day, []).append((start, end))
            except (KeyError, TypeError, ValueError) as exc:
                errors.append(ValidationError(path=item_path, message=str(exc)))
        for day, intervals in seen.items():
            ordinary = sorted((start, end) for start, end in intervals if start < end)
            if any(left[1] > right[0] for left, right in zip(ordinary, ordinary[1:], strict=False)):
                errors.append(
                    ValidationError(
                        path=f"{path}.weekly", message=f"overlapping intervals on weekday {day}"
                    )
                )
        for item_index, item in enumerate(calendar.get("exceptions", [])):
            item_path = f"{path}.exceptions[{item_index}]"
            try:
                datetime.fromisoformat(str(item["date"]))
                closed = bool(item.get("closed", False))
                if not closed:
                    parse_clock(str(item["start"]))
                    parse_clock(str(item["end"]))
            except (KeyError, TypeError, ValueError) as exc:
                errors.append(ValidationError(path=item_path, message=str(exc)))
    return errors


def _dispatch_checks(idx: int, loc: RawLocation) -> list[ValidationError]:
    """A declared `dispatch` must be one of the four active-control rules (A1)."""
    dispatch = loc.get("dispatch")
    if dispatch is not None and dispatch not in _VALID_DISPATCH:
        return [
            ValidationError(
                path=f"locations[{idx}].dispatch",
                message=(
                    f"unknown dispatch rule {dispatch!r}; expected one of {sorted(_VALID_DISPATCH)}"
                ),
            )
        ]
    return []


_VALID_DRAWS = ("stream", "keyed")


def _draws_checks(data: dict[str, Any]) -> list[ValidationError]:
    """`defaults.draws` picks the random-draw mode (D-168): `stream` or `keyed`."""
    defaults = data.get("defaults")
    if not isinstance(defaults, dict) or "draws" not in defaults:
        return []
    if defaults["draws"] in _VALID_DRAWS:
        return []
    return [
        ValidationError(
            path="defaults.draws",
            message=(
                f"draws is {defaults['draws']!r}; write `keyed` (the same job gets the same "
                "draws in every scenario) or `stream` (the default)."
            ),
        )
    ]


def _carry_attrs_checks(data: dict[str, Any]) -> list[ValidationError]:
    """`carry_attrs` (G6) is a list of attribute names that travel through steps."""
    if "carry_attrs" not in data:
        return []
    names = data["carry_attrs"]
    if isinstance(names, list) and all(isinstance(n, str) and n for n in names):
        return []
    return [
        ValidationError(
            path="carry_attrs",
            message="carry_attrs must be a list of attribute names, for example [won].",
        )
    ]


def _is_chance(value: object) -> bool:
    return _is_number(value, positive=False) and float(cast(float, value)) <= 1.0


def _defect_checks(
    data: dict[str, Any], locations_by_name: dict[str, RawLocation]
) -> list[ValidationError]:
    """E2 checks (D-166): `defect` rules, a gate's `detect`, and `finds_escapes`."""
    errors: list[ValidationError] = []
    stock_names = {s["name"] for s in cast(list[dict[str, Any]], data.get("stocks", []))}
    for idx, loc in enumerate(cast(list[RawLocation], data.get("locations", []))):
        path = f"locations[{idx}]"
        if "defect" in loc:
            raw = loc["defect"]
            rules = raw if isinstance(raw, list) else [raw]
            for r_idx, rule in enumerate(rules):
                rule_path = (
                    f"{path}.defect" if not isinstance(raw, list) else f"{path}.defect[{r_idx}]"
                )
                errors.extend(_defect_rule_errors(rule_path, rule))
        if "finds_escapes" in loc and not isinstance(loc["finds_escapes"], bool):
            errors.append(
                ValidationError(
                    path=f"{path}.finds_escapes",
                    message=f"finds_escapes is {loc['finds_escapes']!r}; write true or false.",
                )
            )
        gate = loc.get("quality_gate")
        if isinstance(gate, dict) and "detect" in gate:
            errors.extend(
                _detect_errors(
                    f"{path}.quality_gate.detect", gate["detect"], locations_by_name, stock_names
                )
            )
    return errors


def _defect_rule_errors(path: str, rule: object) -> list[ValidationError]:
    if not isinstance(rule, dict):
        return [
            ValidationError(path=path, message="defect must look like {rate: 0.05, tag: dent}.")
        ]
    errors: list[ValidationError] = []
    if not _is_chance(rule.get("rate")):
        errors.append(
            ValidationError(
                path=f"{path}.rate",
                message=f"rate is {rule.get('rate')!r}; it must be a chance from 0 to 1.",
            )
        )
    tag = rule.get("tag")
    if not isinstance(tag, str) or not tag or "," in tag:
        errors.append(
            ValidationError(
                path=f"{path}.tag",
                message="tag must be a short name with no commas, for example wrong_price.",
            )
        )
    return errors


def _detect_errors(
    path: str, detect: object, locations_by_name: dict[str, RawLocation], stock_names: set[str]
) -> list[ValidationError]:
    if not isinstance(detect, dict):
        return [
            ValidationError(
                path=path,
                message="detect must look like {tags: [dent], catch_rate: 0.9, route: fix}.",
            )
        ]
    errors: list[ValidationError] = []
    tags = detect.get("tags")
    if not isinstance(tags, list) or not tags or not all(isinstance(t, str) and t for t in tags):
        errors.append(
            ValidationError(
                path=f"{path}.tags", message="tags must list the defect tags to look for."
            )
        )
    if not _is_chance(detect.get("catch_rate")):
        errors.append(
            ValidationError(
                path=f"{path}.catch_rate",
                message=(
                    f"catch_rate is {detect.get('catch_rate')!r}; it must be a chance from 0 to 1."
                ),
            )
        )
    if "route" not in detect:
        errors.append(
            ValidationError(
                path=f"{path}.route",
                message="route is missing. Fix: name the rework location, a stock, or null.",
            )
        )
    else:
        route = detect["route"]
        if route is not None and route not in locations_by_name and route not in stock_names:
            errors.append(
                ValidationError(
                    path=f"{path}.route",
                    message=f"{route!r} is not a declared location or stock.",
                )
            )
    return errors


def _release_checks(data: dict[str, Any]) -> list[ValidationError]:
    """A declared model-level `release` policy (A2) must be valid, and a capped
    policy (`conwip`/`wip_cap`) must declare a positive `wip_cap`."""
    raw = data.get("release")
    if raw is None:
        return []
    errors: list[ValidationError] = []
    policy = raw.get("policy", "plan")
    if policy not in _VALID_RELEASE:
        errors.append(
            ValidationError(
                path="release.policy",
                message=(
                    f"unknown release policy {policy!r}; expected one of {sorted(_VALID_RELEASE)}"
                ),
            )
        )
    if policy in ("conwip", "wip_cap"):
        wip_cap = raw.get("wip_cap")
        if wip_cap is None or not isinstance(wip_cap, int) or wip_cap < 1:
            errors.append(
                ValidationError(
                    path="release.wip_cap",
                    message=f"release policy {policy!r} requires a positive integer wip_cap",
                )
            )
    return errors


def _supplier_checks(data: dict[str, Any]) -> list[ValidationError]:
    """Supply-chain graph checks: `lead_time >= 0`, every `supplier` names a declared
    stock, and the supplier chain has no cycle (which would make an echelon its own
    upstream and never terminate at an external source)."""
    errors: list[ValidationError] = []
    stocks = cast(list[dict[str, Any]], data.get("stocks", []))
    declared = {stock["name"] for stock in stocks}
    supplier_of: dict[str, str] = {}

    for idx, stock in enumerate(stocks):
        if float(stock.get("lead_time", 0.0)) < 0.0:
            errors.append(
                ValidationError(
                    path=f"stocks[{idx}].lead_time",
                    message=f"lead_time must be >= 0, got {stock['lead_time']!r}",
                )
            )
        supplier = stock.get("supplier")
        if supplier is None:
            continue
        if supplier not in declared:
            errors.append(
                ValidationError(
                    path=f"stocks[{idx}].supplier",
                    message=f"supplier {supplier!r} is not a declared stock",
                )
            )
        else:
            supplier_of[str(stock["name"])] = str(supplier)

    for idx, stock in enumerate(stocks):
        if _has_supplier_cycle(str(stock["name"]), supplier_of):
            errors.append(
                ValidationError(
                    path=f"stocks[{idx}].supplier",
                    message=f"supplier chain from stock {stock['name']!r} forms a cycle",
                )
            )
    return errors


def _has_supplier_cycle(start: str, supplier_of: dict[str, str]) -> bool:
    """True if following `supplier` edges from `start` revisits a node."""
    seen: set[str] = set()
    current: str | None = start
    while current is not None:
        if current in seen:
            return True
        seen.add(current)
        current = supplier_of.get(current)
    return False


def _orphan_stock_checks(
    data: dict[str, Any], locations_by_name: dict[str, RawLocation]
) -> list[ValidationError]:
    errors: list[ValidationError] = []
    referenced: set[str] = set()
    for loc in locations_by_name.values():
        referenced |= _consumed_things(loc)
        referenced |= _produced_things(loc)
        # A stock can also be referenced as a secondary `material` requirement or
        # as a `quality_gate` branch destination, not only via consumes/emits.
        material = loc.get("material")
        if isinstance(material, dict) and material.get("stock") is not None:
            referenced.add(str(material["stock"]))
        gate = loc.get("quality_gate")
        if isinstance(gate, dict):
            for branch in gate.get("branches") or []:
                if branch.get("to") is not None:
                    referenced.add(str(branch["to"]))
            detect = gate.get("detect")
            if isinstance(detect, dict) and detect.get("route") is not None:
                referenced.add(str(detect["route"]))
        for edge in loc.get("next") or []:
            if isinstance(edge, dict):
                referenced |= {str(edge[k]) for k in ("to", "else") if edge.get(k) is not None}

    stocks = cast(list[dict[str, Any]], data.get("stocks", []))
    # A stock named as another stock's upstream `supplier` is referenced, not an orphan.
    for stock in stocks:
        if stock.get("supplier") is not None:
            referenced.add(str(stock["supplier"]))

    for idx, stock in enumerate(stocks):
        if stock["name"] not in referenced:
            errors.append(
                ValidationError(
                    path=f"stocks[{idx}]",
                    message=f"stock {stock['name']!r} is never consumed or produced (orphan)",
                )
            )
    return errors


def _output_stock_destination_checks(data: dict[str, Any]) -> list[ValidationError]:
    """A location's `output_stocks[<thing>]` value must name a stock declared in
    the top-level `stocks[*].name` set (D-055 graph check)."""
    errors: list[ValidationError] = []
    declared_stock_names = {
        stock["name"] for stock in cast(list[dict[str, Any]], data.get("stocks", []))
    }

    raw_locations = cast(list[RawLocation], data.get("locations", []))
    for idx, loc in enumerate(raw_locations):
        output_stocks = cast(dict[str, str], loc.get("output_stocks") or {})
        for thing, stock_name in output_stocks.items():
            if stock_name not in declared_stock_names:
                errors.append(
                    ValidationError(
                        path=f"locations[{idx}].output_stocks.{thing}",
                        message=(
                            f"output_stocks names stock {stock_name!r}, which is not "
                            f"declared in top-level stocks"
                        ),
                    )
                )
    return errors


def _quality_gate_and_material_checks(
    data: dict[str, Any], locations_by_name: dict[str, RawLocation]
) -> list[ValidationError]:
    """Tier 0 graph checks: a probabilistic `quality_gate`'s branch probabilities
    must sum to 1.0 and every branch `to` must name a declared location or stock
    (or be null); a `material` requirement's `stock` must be a declared stock."""
    errors: list[ValidationError] = []
    declared_stock_names = {
        stock["name"] for stock in cast(list[dict[str, Any]], data.get("stocks", []))
    }
    raw_locations = cast(list[RawLocation], data.get("locations", []))
    for idx, loc in enumerate(raw_locations):
        gate = loc.get("quality_gate")
        if isinstance(gate, dict):
            branches = gate.get("branches") or []
            try:
                total = sum(float(branch.get("prob", 0.0)) for branch in branches)
            except (TypeError, ValueError):
                total = float("nan")
            if not branches or abs(total - 1.0) > 1e-6:
                errors.append(
                    ValidationError(
                        path=f"locations[{idx}].quality_gate",
                        message=f"branch probabilities must sum to 1.0, got {total}",
                    )
                )
            for b_idx, branch in enumerate(branches):
                target = branch.get("to")
                if (
                    target is not None
                    and target not in locations_by_name
                    and target not in declared_stock_names
                ):
                    errors.append(
                        ValidationError(
                            path=f"locations[{idx}].quality_gate.branches[{b_idx}].to",
                            message=(
                                f"names unknown target {target!r} "
                                f"(not a declared location or stock)"
                            ),
                        )
                    )

        material = loc.get("material")
        if isinstance(material, dict) and material.get("stock") not in declared_stock_names:
            errors.append(
                ValidationError(
                    path=f"locations[{idx}].material.stock",
                    message=(
                        f"names stock {material.get('stock')!r}, which is not "
                        f"declared in top-level stocks"
                    ),
                )
            )
    return errors


def _next_and_join_checks(
    data: dict[str, Any], locations_by_name: dict[str, RawLocation]
) -> list[ValidationError]:
    """G2/G3 checks: every `next` edge names a real target that takes the routed
    thing, a `prob` is a chance from 0 to 1, `next` and a `quality_gate` never route
    the same output, and a `join` names how many inputs (2 or more) and a key."""
    errors: list[ValidationError] = []
    stock_names = {s["name"] for s in cast(list[dict[str, Any]], data.get("stocks", []))}
    for idx, loc in enumerate(cast(list[RawLocation], data.get("locations", []))):
        errors.extend(_next_checks(idx, loc, locations_by_name, stock_names))
        errors.extend(_join_checks(idx, loc))
    return errors


def _next_target_error(
    path: str,
    target: object,
    thing: str | None,
    locations_by_name: dict[str, RawLocation],
    stock_names: set[str],
) -> ValidationError | None:
    if target is None or target in stock_names:
        return None
    if target not in locations_by_name:
        return ValidationError(
            path=path,
            message=f"{target!r} is not a declared location or stock. Fix: name one, or null.",
        )
    if thing is not None and thing not in _consumed_things(locations_by_name[str(target)]):
        return ValidationError(
            path=path,
            message=(
                f"location {target!r} does not consume {thing!r}, the thing `next` sends. "
                f"Fix: add {thing!r} to its consumes."
            ),
        )
    return None


def _next_checks(
    idx: int, loc: RawLocation, locations_by_name: dict[str, RawLocation], stock_names: set[str]
) -> list[ValidationError]:
    if "next" not in loc:
        return []
    path = f"locations[{idx}].next"
    edges = loc["next"]
    if not isinstance(edges, list) or not edges or not all(isinstance(e, dict) for e in edges):
        return [
            ValidationError(
                path=path,
                message="next must be a list of edges like {to: pack}. Fix: write at least one.",
            )
        ]
    emits = loc.get("emits") or []
    thing = str(emits[0]["thing"]) if emits and isinstance(emits[0], dict) else None
    errors: list[ValidationError] = []
    for e_idx, edge in enumerate(edges):
        if "to" not in edge:
            errors.append(
                ValidationError(
                    path=f"{path}[{e_idx}]",
                    message="edge has no `to`. Fix: name a location, a stock, or null.",
                )
            )
        for key in ("to", "else"):
            error = _next_target_error(
                f"{path}[{e_idx}].{key}", edge.get(key), thing, locations_by_name, stock_names
            )
            if error is not None:
                errors.append(error)
        if "prob" in edge and not (
            _is_number(edge["prob"], positive=False) and float(edge["prob"]) <= 1.0
        ):
            errors.append(
                ValidationError(
                    path=f"{path}[{e_idx}].prob",
                    message=f"prob is {edge['prob']!r}; it must be a chance from 0 to 1.",
                )
            )
        if "else" in edge and "prob" not in edge:
            errors.append(
                ValidationError(
                    path=f"{path}[{e_idx}].else",
                    message="else needs a prob on the same edge. Fix: add prob, or drop else.",
                )
            )
    gate = loc.get("quality_gate")
    if isinstance(gate, dict) and (gate.get("thing") or thing) == thing:
        errors.append(
            ValidationError(
                path=path,
                message=(
                    "next and quality_gate both route the same output. Fix: keep one, or "
                    "point the gate at another thing."
                ),
            )
        )
    return errors


def _join_checks(idx: int, loc: RawLocation) -> list[ValidationError]:
    if "join" not in loc:
        return []
    path = f"locations[{idx}].join"
    join = loc["join"]
    if not isinstance(join, dict):
        return [ValidationError(path=path, message="join must look like {inputs: 2}.")]
    errors: list[ValidationError] = []
    inputs = join.get("inputs")
    if isinstance(inputs, bool) or not isinstance(inputs, int) or inputs < 2:
        errors.append(
            ValidationError(
                path=f"{path}.inputs",
                message=f"inputs is {inputs!r}; a join waits for 2 or more branches of a job.",
            )
        )
    if "key" in join and (not isinstance(join["key"], str) or not join["key"]):
        errors.append(
            ValidationError(
                path=f"{path}.key",
                message="key must name the job attribute to match on, for example lot_id.",
            )
        )
    if "batch_size" in loc:
        errors.append(
            ValidationError(
                path=path, message="a join cannot also have a batch_size. Fix: drop one."
            )
        )
    return errors


def _routing_entry_checks(
    r_idx: int,
    entry: RawRoutingEntry,
    locations_by_name: dict[str, RawLocation],
    model_max_rework: Any,
) -> list[ValidationError]:
    errors: list[ValidationError] = []
    steps = entry.get("steps", [])
    finished_part = entry.get("part")

    visited: set[str] = set()
    for s_idx, step in enumerate(steps):
        if step not in locations_by_name:
            errors.append(
                ValidationError(
                    path=f"routing[{r_idx}].steps[{s_idx}]",
                    message=f"step names location {step!r}, which is not declared",
                )
            )
            continue

        if step in visited:
            loc = locations_by_name[step]
            bound = loc.get("max_rework", model_max_rework)
            if bound is None:
                errors.append(
                    ValidationError(
                        path=f"routing[{r_idx}].steps[{s_idx}]",
                        message=(
                            f"step closes an unbounded rework/scrap-destination cycle back "
                            f"to {step!r} with no declared max_rework bound"
                        ),
                    )
                )
        visited.add(step)

    last_step = steps[-1] if steps else None
    last_loc = locations_by_name.get(last_step) if last_step is not None else None
    if last_loc is not None and finished_part not in _produced_things(last_loc):
        errors.append(
            ValidationError(
                path=f"routing[{r_idx}]",
                message=(
                    f"routing never reaches the finished part {finished_part!r}: "
                    f"last step {last_step!r} does not emit or scrap it"
                ),
            )
        )

    return errors


def _basis_uom(loc: RawLocation) -> str | None:
    consumes = loc.get("consumes") or []
    if not consumes:
        return None
    return str(consumes[0]["uom"])


def _capacity_checks(idx: int, loc: RawLocation) -> list[ValidationError]:
    """A declared `capacity` (parallel machines at the center, COMP-030) must be a
    positive integer. Absent means one machine."""
    if "capacity" not in loc:
        return []
    capacity = loc["capacity"]
    ok = isinstance(capacity, int) and not isinstance(capacity, bool) and capacity >= 1
    if ok:
        return []
    return [
        ValidationError(
            path=f"locations[{idx}].capacity",
            message=f"capacity must be a positive integer, got {capacity!r}",
        )
    ]


# (field, must be above 0). Seconds and rates are plain numbers; strings like "slow" fail.
# `seconds: 0` is a pass-through step (G4, TF-007), so seconds may be 0.
_NUMERIC_TIME_FIELDS = (("rate", True), ("seconds", False), ("load", False), ("unload", False))


def _is_number(value: object, positive: bool) -> bool:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    return value > 0 if positive else value >= 0


def _time_model_checks(idx: int, loc: RawLocation) -> list[ValidationError]:
    """Pre-flight the declared cycle-time variation (COMP-038): a `cv` must be a
    non-negative number, and a `distribution` must name a known shape with valid
    params. Reuses the compiler's own builders so the rules live in one place."""
    time_model = loc.get("time_model")
    if not isinstance(time_model, dict):
        return []

    errors: list[ValidationError] = []
    path = f"locations[{idx}].time_model"

    for key, positive in _NUMERIC_TIME_FIELDS:
        if key in time_model and not _is_number(time_model[key], positive):
            kind = "a number above 0" if positive else "a number of 0 or more"
            errors.append(
                ValidationError(
                    path=f"{path}.{key}",
                    message=f"{key} is {time_model[key]!r}; it must be {kind}. "
                    f"Fix: write {key}: with a plain number, for example {key}: "
                    f"{'0.5' if positive else '0'}.",
                )
            )

    if "cv" in time_model:
        try:
            build_noise(float(time_model["cv"]))
        except (ValueError, TypeError) as exc:
            errors.append(ValidationError(path=f"{path}.cv", message=str(exc)))

    if time_model.get("kind") == "distribution":
        spec = {k: v for k, v in time_model.items() if k not in {"kind", "load", "unload"}}
        try:
            build_draw(spec)
        except (ValueError, TypeError, KeyError) as exc:
            errors.append(ValidationError(path=path, message=f"invalid distribution: {exc}"))

    return errors


def _unit_checks(idx: int, loc: RawLocation) -> list[ValidationError]:
    """D-055 rule 3: a uom-changing emit that omits its own `qty` is illegal."""
    basis_uom = _basis_uom(loc)
    if basis_uom is None:
        return []  # field-combination phase reports "consumes nothing" instead

    errors: list[ValidationError] = []
    for e_idx, emit in enumerate(loc.get("emits", [])):
        uom_changed = emit.get("uom") != basis_uom
        omits_qty = emit.get("qty") is None
        if uom_changed and omits_qty:
            errors.append(
                ValidationError(
                    path=f"locations[{idx}].emits[{e_idx}]",
                    message=(
                        f"emit uom {emit.get('uom')!r} differs from the basis uom "
                        f"{basis_uom!r} but omits its own qty"
                    ),
                )
            )
    return errors


def _field_combination_checks(idx: int, loc: RawLocation) -> list[ValidationError]:
    """D-055 rules 1 and 2: consumes-nothing, produces-nothing, and a `scrap`
    block paired with anything other than exactly one bare emit."""
    errors: list[ValidationError] = []

    consumes = loc.get("consumes") or []
    emits = loc.get("emits") or []
    scrap = loc.get("scrap")

    if not consumes:
        errors.append(
            ValidationError(
                path=f"locations[{idx}]",
                message="location consumes nothing: at least one consumes entry is required",
            )
        )

    if not emits and scrap is None:
        errors.append(
            ValidationError(
                path=f"locations[{idx}]",
                message="location produces nothing: at least one emit or a scrap block is required",
            )
        )

    if scrap is not None:
        bare_emit_count = sum(1 for emit in emits if emit.get("qty") is None)
        if bare_emit_count != 1:
            errors.append(
                ValidationError(
                    path=f"locations[{idx}].emits",
                    message=(
                        f"scrap is present so exactly one emit must be bare (the "
                        f"remainder); found {bare_emit_count}"
                    ),
                )
            )

    return errors
