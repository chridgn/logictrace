from __future__ import annotations

from rich.console import Console
from rich.rule import Rule
from rich.text import Text
from rich.padding import Padding

from logictrace.tracer import ColumnHop
from logictrace.classifier import TransformationType

console = Console()

_LAYER_COLORS = {
    "source": "dim",
    "staging": "cyan",
    "intermediate": "yellow",
    "marts": "green",
    "unknown": "white",
}

_TYPE_BULLETS = {
    TransformationType.SOURCE: "Field origin",
    TransformationType.RENAME: "Renamed",
    TransformationType.CAST: "Cast",
    TransformationType.FILTER: "Filtered",
    TransformationType.AGGREGATE: "Aggregated",
    TransformationType.EXPRESSION: "Expression applied",
    TransformationType.JOIN: "Joined from",
    TransformationType.PASSTHROUGH: "Passed through",
}


def _layer_badge(layer: str) -> Text:
    color = _LAYER_COLORS.get(layer, "white")
    return Text(f"[{layer}]", style=f"bold {color}")


def _render_hop(step: int, hop: ColumnHop) -> None:
    badge = _layer_badge(hop.layer)
    header = Text(f"Step {step} · {hop.model_name} ")
    header.append_text(badge)
    console.print(header)

    for t in hop.transformation_types:
        label = _TYPE_BULLETS.get(t, t.value)
        if t == TransformationType.SOURCE:
            console.print(f"  Field origin: [bold]{hop.output_column}[/bold]")
            console.print("  No transformations at this layer.")
        elif t == TransformationType.PASSTHROUGH:
            console.print(f"  Passed through as [bold]{hop.output_column}[/bold]")
        elif t == TransformationType.FILTER:
            if hop.where_snippet:
                console.print(f"  → Filtered: [dim]{hop.where_snippet}[/dim]")
        else:
            detail = f"[bold]{hop.input_column}[/bold] → [bold]{hop.output_column}[/bold]"
            console.print(f"  → {label}: {detail}")

    if hop.sql_snippet and hop.layer != "source":
        file_ref = hop.file_path or hop.model_name
        line_ref = f":{hop.line_number}" if hop.line_number else ""
        console.print(f"  [dim]┌─ {file_ref}{line_ref}[/dim]")
        for line in hop.sql_snippet.splitlines():
            console.print(f"  [dim]│[/dim]  {line}")


def render(table: str, column: str, hops: list[ColumnHop]) -> None:
    console.print()
    console.print(f"[bold]Tracing:[/bold] {table}.[bold cyan]{column}[/bold cyan]")
    console.rule()
    console.print()

    for i, hop in enumerate(hops, 1):
        _render_hop(i, hop)
        console.print()

    console.rule()
    console.print()
    console.print("[bold]Summary[/bold]")
