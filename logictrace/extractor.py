from __future__ import annotations

import sqlglot
import sqlglot.expressions as exp

from logictrace.tracer import ColumnHop
from logictrace.classifier import TransformationType


def extract_display_snippet(hop: ColumnHop, model_sql: str = "") -> str:
    """
    Return a short, displayable SQL snippet (1-5 lines) for a hop.
    Merges the select expression with WHERE/GROUP BY when relevant.
    """
    if hop.layer == "source" or not hop.sql_snippet:
        return ""

    parts: list[str] = [hop.sql_snippet]

    if hop.where_snippet:
        parts.append(hop.where_snippet)

    if TransformationType.AGGREGATE in hop.transformation_types and model_sql:
        group_by = _extract_group_by(model_sql)
        if group_by:
            parts.append(group_by)

    return "\n".join(parts)


def _extract_group_by(sql: str) -> str | None:
    try:
        ast = sqlglot.parse_one(sql)
    except Exception:
        return None
    group = ast.find(exp.Group)
    if group is None:
        return None
    return group.sql()
