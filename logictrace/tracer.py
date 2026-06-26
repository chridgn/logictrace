from __future__ import annotations

import sqlglot
import sqlglot.expressions as exp
from dataclasses import dataclass, field

from logictrace.manifest import get_node, get_parents


@dataclass
class ColumnHop:
    model_name: str
    file_path: str
    layer: str
    input_column: str   # column name in the parent / source
    output_column: str  # column name at this model
    sql_snippet: str
    line_number: int
    where_snippet: str | None = None
    transformation_types: list = field(default_factory=list)


# ── helpers ───────────────────────────────────────────────────────────────────

def _infer_layer(node: dict, is_source: bool = False) -> str:
    if is_source:
        return "source"
    schema = node.get("schema", "").lower()
    name = node.get("name", "").lower()
    if "staging" in schema or name.startswith("stg_"):
        return "staging"
    if "intermediate" in schema or name.startswith("int_"):
        return "intermediate"
    if "marts" in schema or name.startswith("fct_") or name.startswith("dim_"):
        return "marts"
    return "unknown"


def _get_sql(node: dict) -> str:
    return node.get("compiled_code") or node.get("compiled_sql") or ""


def _find_select_expr(sql: str, column_name: str) -> exp.Expression | None:
    """Return the SELECT expression whose alias (or bare name) matches column_name."""
    try:
        ast = sqlglot.parse_one(sql)
    except Exception:
        return None

    for sel in ast.selects:
        alias = sel.alias
        if alias and alias.lower() == column_name.lower():
            return sel
        # bare column reference with no alias
        if not alias and isinstance(sel, exp.Column):
            if sel.name.lower() == column_name.lower():
                return sel

    return None


def _find_source_column(select_expr: exp.Expression) -> str | None:
    """Extract the deepest/first Column node from a SELECT expression."""
    inner = select_expr.this if isinstance(select_expr, exp.Alias) else select_expr
    columns = list(inner.find_all(exp.Column))
    if columns:
        return columns[0].name
    return None


def _find_where_snippet(sql: str, column_name: str) -> str | None:
    """Return the WHERE clause text if it references column_name."""
    try:
        ast = sqlglot.parse_one(sql)
    except Exception:
        return None
    where = ast.find(exp.Where)
    if where is None:
        return None
    cols_in_where = {c.name.lower() for c in where.find_all(exp.Column)}
    if column_name.lower() in cols_in_where:
        return where.sql()
    return None


def _get_line_number(sql: str, snippet: str) -> int:
    """Return the 1-based line number where snippet first appears in sql."""
    needle = snippet.strip()[:30].lower()
    for i, line in enumerate(sql.splitlines(), 1):
        if needle in line.lower():
            return i
    return 0


# ── traversal ─────────────────────────────────────────────────────────────────

def trace_column(manifest: dict, model_name: str, column_name: str) -> list[ColumnHop]:
    """
    Build an ordered list of ColumnHop from source → final model.
    Raises ValueError if the starting model is not found in the manifest.
    """
    hops: list[ColumnHop] = []
    _trace_recursive(manifest, model_name, column_name, hops)
    hops.reverse()
    return hops


def _trace_recursive(
    manifest: dict,
    model_name: str,
    column_name: str,
    hops: list[ColumnHop],
) -> None:
    node = get_node(manifest, model_name)
    sql = _get_sql(node)
    file_path = node.get("original_file_path", "")
    layer = _infer_layer(node)

    select_expr = _find_select_expr(sql, column_name) if sql else None

    if select_expr is not None:
        input_column = _find_source_column(select_expr) or column_name
        snippet = select_expr.sql()
        line_number = _get_line_number(sql, snippet)
    else:
        # column passes through with the same name (e.g. SELECT *)
        input_column = column_name
        snippet = column_name
        line_number = 0

    where_snippet = _find_where_snippet(sql, column_name) if sql else None

    hops.append(ColumnHop(
        model_name=model_name,
        file_path=file_path,
        layer=layer,
        input_column=input_column,
        output_column=column_name,
        sql_snippet=snippet,
        line_number=line_number,
        where_snippet=where_snippet,
    ))

    parents = get_parents(manifest, node)
    if not parents:
        return

    parent = parents[0]
    parent_name = parent["name"]
    is_source = parent.get("unique_id", "").startswith("source.")

    if is_source:
        hops.append(ColumnHop(
            model_name=parent_name,
            file_path=parent.get("original_file_path", ""),
            layer="source",
            input_column=input_column,
            output_column=input_column,
            sql_snippet="",
            line_number=0,
            where_snippet=None,
        ))
    else:
        _trace_recursive(manifest, parent_name, input_column, hops)
