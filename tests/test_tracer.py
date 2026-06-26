import pytest
from logictrace.manifest import load_manifest
from logictrace.tracer import (
    ColumnHop,
    trace_column,
    _find_select_expr,
    _find_source_column,
    _find_where_snippet,
    _infer_layer,
)

FIXTURE_PATH = "tests/fixtures/manifest.json"


@pytest.fixture
def manifest():
    return load_manifest(FIXTURE_PATH)


class TestInferLayer:
    def test_source(self):
        assert _infer_layer({}, is_source=True) == "source"

    def test_staging_by_schema(self):
        assert _infer_layer({"schema": "staging", "name": "stg_orders"}) == "staging"

    def test_staging_by_prefix(self):
        assert _infer_layer({"schema": "dbt", "name": "stg_customers"}) == "staging"

    def test_intermediate_by_schema(self):
        assert _infer_layer({"schema": "intermediate", "name": "something"}) == "intermediate"

    def test_intermediate_by_prefix(self):
        assert _infer_layer({"schema": "dbt", "name": "int_orders_cleaned"}) == "intermediate"

    def test_marts_fct(self):
        assert _infer_layer({"schema": "marts", "name": "fct_revenue"}) == "marts"

    def test_marts_dim(self):
        assert _infer_layer({"schema": "dbt", "name": "dim_customers"}) == "marts"


class TestFindSelectExpr:
    def test_finds_alias(self):
        sql = "SELECT CAST(sale_price AS DOUBLE) AS transaction_amount FROM raw"
        result = _find_select_expr(sql, "transaction_amount")
        assert result is not None
        assert "transaction_amount" in result.sql()

    def test_finds_bare_column(self):
        sql = "SELECT transaction_id, transaction_amount FROM stg"
        result = _find_select_expr(sql, "transaction_amount")
        assert result is not None

    def test_returns_none_for_missing_column(self):
        sql = "SELECT id, name FROM users"
        result = _find_select_expr(sql, "revenue")
        assert result is None

    def test_case_insensitive(self):
        sql = "SELECT SUM(amount) AS Revenue FROM orders"
        result = _find_select_expr(sql, "revenue")
        assert result is not None

    def test_aggregate_expression(self):
        sql = "SELECT SUM(transaction_amount) AS revenue FROM int_transactions"
        result = _find_select_expr(sql, "revenue")
        assert result is not None
        assert "SUM" in result.sql().upper()


class TestFindSourceColumn:
    def test_cast_expression(self):
        import sqlglot
        sql = "SELECT CAST(sale_price AS DOUBLE) AS transaction_amount FROM raw"
        expr = _find_select_expr(sql, "transaction_amount")
        assert _find_source_column(expr) == "sale_price"

    def test_aggregate(self):
        sql = "SELECT SUM(transaction_amount) AS revenue FROM int"
        expr = _find_select_expr(sql, "revenue")
        assert _find_source_column(expr) == "transaction_amount"

    def test_rename(self):
        sql = "SELECT id AS transaction_id FROM raw"
        expr = _find_select_expr(sql, "transaction_id")
        assert _find_source_column(expr) == "id"


class TestFindWhereSnippet:
    def test_finds_filter_on_column(self):
        sql = "SELECT transaction_amount FROM stg WHERE transaction_amount > 1000"
        result = _find_where_snippet(sql, "transaction_amount")
        assert result is not None
        assert "1000" in result

    def test_returns_none_when_column_not_in_where(self):
        sql = "SELECT amount FROM t WHERE status = 'active'"
        result = _find_where_snippet(sql, "amount")
        assert result is None

    def test_returns_none_when_no_where_clause(self):
        sql = "SELECT transaction_amount FROM stg"
        result = _find_where_snippet(sql, "transaction_amount")
        assert result is None


class TestTraceColumn:
    def test_full_chain_length(self, manifest):
        hops = trace_column(manifest, "fct_revenue_monthly", "revenue")
        assert len(hops) == 4

    def test_chain_order_source_to_final(self, manifest):
        hops = trace_column(manifest, "fct_revenue_monthly", "revenue")
        assert hops[0].layer == "source"
        assert hops[-1].layer == "marts"

    def test_source_hop(self, manifest):
        hops = trace_column(manifest, "fct_revenue_monthly", "revenue")
        source = hops[0]
        assert source.model_name == "raw_transactions"
        assert source.input_column == "sale_price"
        assert source.output_column == "sale_price"

    def test_staging_hop_cast(self, manifest):
        hops = trace_column(manifest, "fct_revenue_monthly", "revenue")
        staging = hops[1]
        assert staging.model_name == "stg_transactions"
        assert staging.input_column == "sale_price"
        assert staging.output_column == "transaction_amount"
        assert "CAST" in staging.sql_snippet.upper()

    def test_intermediate_hop_filter(self, manifest):
        hops = trace_column(manifest, "fct_revenue_monthly", "revenue")
        intermediate = hops[2]
        assert intermediate.model_name == "int_transactions_cleaned"
        assert intermediate.where_snippet is not None
        assert "1000" in intermediate.where_snippet

    def test_marts_hop_aggregate(self, manifest):
        hops = trace_column(manifest, "fct_revenue_monthly", "revenue")
        mart = hops[3]
        assert mart.model_name == "fct_revenue_monthly"
        assert mart.output_column == "revenue"
        assert "SUM" in mart.sql_snippet.upper()

    def test_raises_for_unknown_model(self, manifest):
        with pytest.raises(ValueError, match="not found in manifest"):
            trace_column(manifest, "nonexistent_model", "some_column")
