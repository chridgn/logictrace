from __future__ import annotations

import anthropic

from logictrace.tracer import ColumnHop
from logictrace.classifier import TransformationType


def build_prompt(table: str, column: str, hops: list[ColumnHop]) -> str:
    steps = ""
    for i, hop in enumerate(hops, 1):
        type_labels = ", ".join(t.value for t in hop.transformation_types)
        snippet = hop.sql_snippet or "(no SQL — raw source)"
        where = f"\n  WHERE filter: {hop.where_snippet}" if hop.where_snippet else ""
        steps += (
            f"\nStep {i}: {hop.model_name} ({hop.layer})\n"
            f"  Transformation: {type_labels}\n"
            f"  Input column: {hop.input_column}\n"
            f"  Output column: {hop.output_column}\n"
            f"  SQL: {snippet}"
            f"{where}\n"
        )

    return f"""You are explaining dbt transformation logic to a data engineer.

A column has been traced through a data pipeline from source to final model.
For each step, write one concise sentence explaining what happens to the column.
Then write a 2-3 sentence plain-English summary of the full transformation chain.

Column: {column}
Final model: {table}
{steps}
Format your response as:
Step 1: <one sentence>
Step 2: <one sentence>
...
Summary: <2-3 sentences>

Be specific. Mention filter values, cast types, and aggregation functions where present.
Do not repeat the SQL. Explain what it means in business terms."""


def explain_chain(table: str, column: str, hops: list[ColumnHop], api_key: str) -> None:
    prompt = build_prompt(table, column, hops)
    client = anthropic.Anthropic(api_key=api_key)
    with client.messages.stream(
        model="claude-haiku-4-5",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        for text in stream.text_stream:
            print(text, end="", flush=True)
    print()
