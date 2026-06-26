from __future__ import annotations

import typer
from typing import Optional
from pathlib import Path

app = typer.Typer(
    name="logictrace",
    help="Trace a dbt column through medallion layers with LLM-generated explanations.",
    add_completion=False,
)


@app.command("auth")
def auth_cmd():
    """Store your Anthropic API key for future runs."""
    from logictrace.auth import save_api_key, CONFIG_PATH

    key = typer.prompt("Anthropic API key", hide_input=True)
    save_api_key(key)
    typer.echo(f"API key saved to {CONFIG_PATH}")


@app.command("trace")
def trace_cmd(
    table: str = typer.Option(..., "--table", "-t", help="dbt model name (e.g. fct_revenue_monthly)"),
    column: str = typer.Option(..., "--column", "-c", help="Column to trace"),
    manifest: str = typer.Option(
        "./target/manifest.json",
        "--manifest",
        "-m",
        help="Path to dbt manifest.json",
    ),
):
    """Trace a column from its final model back to its source and explain the logic."""
    from logictrace.auth import get_api_key
    from logictrace.manifest import load_manifest
    from logictrace.tracer import trace_column
    from logictrace.classifier import classify_all
    from logictrace.llm import explain_chain
    from logictrace.formatter import render

    try:
        manifest_data = load_manifest(manifest)
    except FileNotFoundError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1)

    try:
        hops = trace_column(manifest_data, table, column)
    except ValueError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1)

    classify_all(hops)
    render(table, column, hops)
    explain_chain(table, column, hops, api_key=get_api_key())
