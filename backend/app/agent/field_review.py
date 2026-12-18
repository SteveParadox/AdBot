"""Scope contradictory short fields to their observed record and label."""

from dataclasses import dataclass
from functools import cached_property
import re

from ..research.integrity import NUMBER, adjacent_field_conflict, invalid_calendar_field, quantities
from ..research.measurement_frame import canonical_quantity, field_measurement
from ..research.requirements import normalized
from ..research.table_fields import TableField


_LABEL = re.compile(r"^([^:]{1,60}):\s+(\S.*)$")


@dataclass(frozen=True)
class Observation:
    quote: str
    heading: str
    step: int
    url: str
    cells: tuple[str, str] | None = None

    @classmethod
    def snapshot(cls, row):
        if row.get("extraction_method") != "rendered_dom":
            return None
        owner = row.get("heading") or row.get("source_title") or ""
        cells = None
        if table := TableField.read(row):
            # Compare a column across the same row subject or a property
            # across snapshots of the same owner. An inherited section
            # heading such as "Specifications" is shared by many owners.
            if table.owner:
                owner, cells = table.owner, (table.label, table.value)
            elif table.header:
                owner, cells = table.label, (table.header, table.value)
        return cls(row["quote"], normalized(owner), row.get("step_id"), row.get("url"), cells)

    @cached_property
    def field(self):
        if self.cells:
            label, raw = self.cells
        elif len(self.quote) <= 320 and (pair := _LABEL.fullmatch(self.quote)):
            label, raw = pair.groups()
        else:
            return None
        value = normalized(raw).rstrip(".")
        if value:
            # A suffix or model identifier is part of the literal value.
            # Normalize amounts only when the whole field is a measurement.
            # Keep SI prefixes case-sensitive during numerical comparison.
            literal = raw.strip().removesuffix(".")
            if NUMBER.fullmatch(literal) and (amount := quantities(literal)):
                value = frozenset(canonical_quantity(unit, number) for unit, number in amount)
            return normalized(label), value
        return None

    @cached_property
    def measurement(self):
        if self.field:
            label, amount = self.field
            if isinstance(amount, frozenset) and len(amount) == 1:
                return field_measurement(self.heading, label, next(iter(amount)))

    def disagrees(self, other):
        """Compare the same property with compatible explicit denominators."""
        if not self.field or not other.field or self.field[0] != other.field[0]:
            return False
        if self.measurement and other.measurement:
            if self.measurement == other.measurement:
                return False
            left = self.measurement[1].partition("/")[2]
            right = other.measurement[1].partition("/")[2]
            if left and right and left != right:
                return False
        return self.field[1] != other.field[1]


class FieldReview:
    def __init__(self, rows, assertions):
        self.rows = {key: observed for key, row in rows.items() if (observed := Observation.snapshot(row))}
        self.references = {item.number: item.references for item in assertions}

    def measurement(self, key):
        if row := self.rows.get(key):
            return row.measurement

    def reconcile(self, number, text, contrary, checkpoint):
        """A changed field under another heading is not a conflict.

        Other observed statements, including adverse correction labels,
        remain counterevidence even if not selected by the proposer.
        """
        refs = self.references.get(number, ())
        fields = {key: self.rows[key] for key in refs if key in self.rows and self.rows[key].field}
        direct = [row for row in fields.values() if row.quote == text]
        if direct and all(row.heading for row in direct):
            for key in tuple(contrary):
                other = self.rows.get(key)
                if other and other.heading and other.field and all(
                        other.field[0] == row.field[0] and other.heading != row.heading for row in direct):
                    del contrary[key]
        for key, target in fields.items():
            if checkpoint:
                checkpoint()
            if len(contrary) >= 4:
                return contrary
            if invalid_calendar_field(target.quote):
                contrary[key] = "invalid_calendar_date"
                continue
            for other_key, other in self.rows.items():
                if other_key == key or other.heading != target.heading:
                    continue
                local = (target.url and target.step and target.url == other.url and target.step == other.step)
                if not target.heading and not local:
                    continue
                if target.disagrees(other):
                    contrary[other_key] = "different_value"
                elif local and adjacent_field_conflict(target.quote, other.quote):
                    contrary[other_key] = "invalid_record"
                if len(contrary) >= 4:
                    return contrary
        return contrary
