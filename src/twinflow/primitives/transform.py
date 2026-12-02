"""COMP-010 Transform, the one conversion contract: bundles in -> bundles out.

Absorbs the former Transform/Split/Assemble/Batch/Yield archetypes (D-043).
Remainders and scrap are ordinary output bundles, never special cases.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from twinflow.primitives.bundle import AttrValue, Bundle
from twinflow.primitives.part import PartTypeRegistry

QtyFn = Callable[[list[Bundle]], float]
AttrFn = Callable[[list[Bundle]], AttrValue]

# Flow attributes carried from a firing's basis input to every output bundle so an
# order's due date / priority survives each transform and stays visible to the
# dispatch rule at the NEXT work center. Only these keys are carried (never a part
# type's own domain attributes); a spec's own `attrs` fn for the same key overrides.
_FLOW_ATTRS = ("due_date", "priority", "order_id", "lot_id", "schedule_piece_id")


@dataclass(frozen=True)
class OutputSpec:
    """One output bundle a Transform produces: part type, uom, and the callables
    that compute its qty and (optionally) its attributes from the inputs."""

    thing: str
    uom: str
    qty: QtyFn
    attrs: Mapping[str, AttrFn] = field(default_factory=dict)


@dataclass(frozen=True)
class TransformSpec:
    """A compiled transform: an ordered list of output specs. Output bundles are
    produced in this same order, a remainder or scrap bundle is just another
    entry in the list, never a distinguished special case (D-043)."""

    outputs: list[OutputSpec]
    carry: tuple[str, ...] = ()
    """Extra attribute names that travel like the flow attrs (G6, `carry_attrs`).
    `defects` is the union of every input's tags (D-166); others come from the basis."""


class Transform:
    """Applies a compiled TransformSpec to a list of input Bundles.

    One code path serves every shape in structure.md's primitives table
    (cut, pour, transform, assemble, scrap, bin), the shape lives entirely
    in how many OutputSpecs the spec declares, never in a branch here (D-043).
    """

    def __init__(self, spec: TransformSpec) -> None:
        self._spec = spec

    def apply(self, inputs: list[Bundle], registry: PartTypeRegistry) -> list[Bundle]:
        """Produce one new Bundle per output spec, in order.

        Each output's qty and attrs callables receive the full `inputs` list.
        Inputs are never mutated; a new list is always returned.
        """
        del registry  # not yet consulted; kept for the Layer 2 compiler's contract
        carried = self._carried_flow_attrs(inputs)
        carried.update(_carried_declared_attrs(inputs, getattr(self._spec, "carry", ())))
        outputs: list[Bundle] = []
        for output in self._spec.outputs:
            attrs: dict[str, AttrValue] = dict(carried)
            attrs.update({name: attr_fn(inputs) for name, attr_fn in output.attrs.items()})
            outputs.append(
                Bundle(qty=output.qty(inputs), thing=output.thing, uom=output.uom, attrs=attrs)
            )
        return outputs

    @staticmethod
    def _carried_flow_attrs(inputs: list[Bundle]) -> dict[str, AttrValue]:
        """The flow attributes (`due_date`/`priority`/`order_id`) present on the basis
        input, to be inherited by every output. Empty when the input carries none, so a
        floor that never stamps them behaves exactly as before."""
        if not inputs:
            return {}
        basis = inputs[0]
        return {key: basis.attrs[key] for key in _FLOW_ATTRS if key in basis.attrs}


DEFECTS_ATTR = "defects"


def defect_tags(bundles: list[Bundle]) -> set[str]:
    """Every defect tag the bundles carry (`defects` is a comma-joined string)."""
    tags: set[str] = set()
    for bundle in bundles:
        value = bundle.attrs.get(DEFECTS_ATTR)
        if isinstance(value, str) and value:
            tags.update(value.split(","))
    return tags


def _carried_declared_attrs(inputs: list[Bundle], carry: tuple[str, ...]) -> dict[str, AttrValue]:
    if not inputs or not carry:
        return {}
    basis = inputs[0]
    carried: dict[str, AttrValue] = {}
    for key in carry:
        if key == DEFECTS_ATTR:
            if any(DEFECTS_ATTR in bundle.attrs for bundle in inputs):
                carried[key] = ",".join(sorted(defect_tags(inputs)))
        elif key in basis.attrs:
            carried[key] = basis.attrs[key]
    return carried
