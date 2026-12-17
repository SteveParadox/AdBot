"""Read small, explicitly headed HTML tables as aligned observations."""

from itertools import islice
import re


MAX_TABLES = 8
MAX_ROWS = 160
MAX_COLUMNS = 12
MAX_CELL = 160
_EXCLUDED = {"script", "style", "template", "form", "input", "select", "button", "textarea", "dialog", "noscript"}
_INVISIBLE = re.compile(r"(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse))", re.I)


def _excluded(node):
    if not isinstance(node.tag, str):
        return False  # Comments contribute no text.
    return (node.tag in _EXCLUDED or "hidden" in node.attrib or "inert" in node.attrib
            or node.get("aria-hidden", "").lower() == "true"
            or node.get("contenteditable", "false").lower() != "false"
            or _INVISIBLE.search(node.get("style", "")))


def _rows(table, remaining):
    if any(parent.tag == "table" or _excluded(parent) for parent in table.iterancestors()):
        return []
    rows = []
    for row in table.iter("tr"):
        # Do not infer coordinates across merged cells, nested tables or
        # multi-level headers. A body value is never its own header.
        cells = [node for node in row if node.tag in {"td", "th"}]
        if not cells or len(cells) > MAX_COLUMNS or rows and len(cells) != len(rows[0]):
            return []
        if not rows and not all(cell.tag == "th" for cell in cells):
            return []
        if rows and all(cell.tag == "th" for cell in cells):
            return []
        if (_excluded(row) or _excluded(row.getparent()) or _excluded(table)
                or any(c.get("rowspan", "1") != "1" or c.get("colspan", "1") != "1" for c in cells)):
            return []
        values = []
        for cell in cells:
            if any(index > 64 or node.tag == "table" or _excluded(node)
                   for index, node in enumerate(cell.iter())):
                return []
            value = " ".join(cell.text_content().split())
            if not value or len(value) > MAX_CELL:
                return []
            values.append(value)
        if not rows and len({v.casefold() for v in values}) != len(values):
            return []
        rows.append(values)
        if len(rows) > remaining:
            break
    return rows


def html_rows(tree, metadata):
    """Coordinates remain relative to the source markup, never flattened prose."""
    observed = []
    for index, table in enumerate(islice(tree.iter("table"), MAX_TABLES + 1), 1):
        remaining = MAX_ROWS - len(observed)
        if index > MAX_TABLES or remaining < 2:
            metadata["extraction_truncated"] = True
            break
        rows = _rows(table, remaining)
        if len(rows) < 2:
            metadata["unresolved_tables"] = metadata.get("unresolved_tables", 0) + 1
            continue
        if len(rows) > remaining:
            metadata["extraction_truncated"] = True
        metadata.setdefault("html_table_rows", {})[str(index)] = min(remaining, len(rows))
        observed.extend({"table": index, "row": position, "cells": cells}
                        for position, cells in enumerate(rows[:remaining], 1))
    return observed
