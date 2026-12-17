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


def coverage(question, sources, evidence, factual_ids):
    """An exhaustive request cannot finish on a known subset of the table."""
    if not (re.search(r"\b(?:all|every|each|entire|complete|exhaustive|comprehensive)\b", question, re.I)
            and re.search(r"\b(?:rows?|records?|entries|pages?|tables?)\b", question, re.I)):
        return None
    expected = set()
    pending = set()
    uncertain = False
    observed_pages = set()
    for identifier, source in sources.items():
        meta = source.get("metadata", {})
        if not isinstance(meta, dict) or not isinstance(meta.get("html_table_rows", {}), dict):
            uncertain = True
            continue
        if not meta.get("html_table_rows") and not meta.get("unresolved_tables"):
            continue
        uncertain |= bool(meta.get("extraction_truncated") or meta.get("unresolved_tables") or meta.get("unresolved_next_table"))
        if following := meta.get("next_table_source"):
            if not isinstance(following, str):
                uncertain = True
            else:
                pending.add(following)
        for number, count in meta.get("html_table_rows", {}).items():
            if not re.fullmatch(r"[1-8]", str(number)) or type(count) is not int or not 2 <= count <= MAX_ROWS:
                uncertain = True
                continue
            observed_pages.add(identifier)
            expected.update((identifier, f"html:table-{number}:row-{row}") for row in range(2, count + 1))
    pending -= observed_pages
    if not expected and not uncertain:
        return None
    covered = {(evidence[i]["source_id"], evidence[i].get("location")) for i in factual_ids}
    return {"observed_rows": len(expected), "cited_rows": len(expected & covered), "pending_pages": len(pending),
            "complete": not (uncertain or pending or expected - covered)}
