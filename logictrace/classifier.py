from __future__ import annotations

from enum import Enum

import sqlglot
import sqlglot.expressions as exp

from logictrace.tracer import ColumnHop


class TransformationType(Enum):
    SOURCE = "SOURCE"
    RENAME = "RENAME"
    CAST = "CAST"
    FILTER = "FILTER"
    AGGREGATE = "AGGREGATE"
    EXPRESSION = "EXPRESSION"
    JOIN = "JOIN"
    PASSTHROUGH = "PASSTHROUGH"


_AGGREGATE_FUNCS = {
    exp.Sum, exp.Count, exp.Avg, exp.Max, exp.Min,
    exp.ArrayAgg, exp.GroupConcat,
}


def classify(hop: ColumnHop) -> list[TransformationType]:
    if hop.layer == "source":
        return [TransformationType.SOURCE]

    types: list[TransformationType] = []

    if hop.where_snippet:
        types.append(TransformationType.FILTER)

    snippet = hop.sql_snippet.strip()
    if not snippet or snippet == hop.output_column:
        # bare passthrough — no select expr found
        if not types:
            types.append(TransformationType.PASSTHROUGH)
        return types

    try:
        expr = sqlglot.parse_one(snippet)
    except Exception:
        if not types:
            types.append(TransformationType.PASSTHROUGH)
        return types

    # unwrap alias to get the actual expression
    inner = expr.this if isinstance(expr, exp.Alias) else expr

    has_alias = isinstance(expr, exp.Alias)
    renamed = has_alias and (expr.alias.lower() != hop.input_column.lower())

    # check node types in order of specificity
    if any(isinstance(inner, agg) for agg in _AGGREGATE_FUNCS):
        types.append(TransformationType.AGGREGATE)
        if renamed:
            types.append(TransformationType.RENAME)
    elif isinstance(inner, exp.Cast):
        types.append(TransformationType.CAST)
        if renamed:
            types.append(TransformationType.RENAME)
    elif isinstance(inner, exp.Column):
        if renamed:
            types.append(TransformationType.RENAME)
        else:
            types.append(TransformationType.PASSTHROUGH)
    else:
        # arithmetic, CASE WHEN, string functions, etc.
        types.append(TransformationType.EXPRESSION)
        if renamed:
            types.append(TransformationType.RENAME)

    return types if types else [TransformationType.PASSTHROUGH]


def classify_all(hops: list[ColumnHop]) -> list[ColumnHop]:
    """Mutates each hop's transformation_types in place and returns the list."""
    for hop in hops:
        hop.transformation_types = classify(hop)
    return hops
