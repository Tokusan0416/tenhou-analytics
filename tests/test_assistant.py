"""assistantモジュールのテスト。"""

from __future__ import annotations

from pathlib import Path

import pytest

from tenhou_analytics.assistant.schema_context import (
    _format_model,
    _parse_schema_file,
    build_schema_context,
)
from tenhou_analytics.assistant.text_to_sql import (
    _extract_sql,
    _format_query_result,
    _validate_sql,
)

# --- schema_context ---


class TestBuildSchemaContext:
    """build_schema_contextのテスト。"""

    def test_build_schema_context_returns_string(self) -> None:
        """実際のdbt schema.ymlを読んでテキストを生成できる。"""
        result = build_schema_context()
        assert isinstance(result, str)
        assert "mart_player_stats" in result
        assert "mart_game_results" in result

    def test_build_schema_context_contains_columns(self) -> None:
        """カラム情報が含まれる。"""
        result = build_schema_context()
        assert "avg_rank" in result
        assert "平均順位" in result

    def test_build_schema_context_missing_dir(self, tmp_path: Path) -> None:
        """存在しないディレクトリでは空文字列を返す。"""
        result = build_schema_context(dbt_models_dir=tmp_path / "nonexistent")
        assert result == ""


class TestFormatModel:
    """_format_modelのテスト。"""

    def test_format_model(self) -> None:
        model = {
            "name": "test_table",
            "description": "テストテーブル",
            "columns": [
                {"name": "col1", "description": "カラム1"},
                {"name": "col2", "description": "カラム2"},
            ],
        }
        result = _format_model(model, "test_dataset")
        assert "test_dataset.test_table" in result
        assert "テストテーブル" in result
        assert "col1: カラム1" in result


class TestParseSchemaFile:
    """_parse_schema_fileのテスト。"""

    def test_parse_schema_file(self, tmp_path: Path) -> None:
        yml_content = """
version: 2
models:
- name: my_model
  description: テスト
  columns:
  - name: id
    description: ID
"""
        filepath = tmp_path / "test.yml"
        filepath.write_text(yml_content)
        models = _parse_schema_file(filepath)
        assert len(models) == 1
        assert models[0]["name"] == "my_model"


# --- text_to_sql ---


class TestExtractSql:
    """_extract_sqlのテスト。"""

    def test_extract_from_code_block(self) -> None:
        text = "以下がSQLです。\n```sql\nSELECT * FROM t\n```\n説明です。"
        assert _extract_sql(text) == "SELECT * FROM t"

    def test_extract_plain_text(self) -> None:
        text = "SELECT * FROM t"
        assert _extract_sql(text) == "SELECT * FROM t"


class TestValidateSql:
    """_validate_sqlのテスト。"""

    def test_select_ok(self) -> None:
        _validate_sql("SELECT * FROM t")

    def test_with_ok(self) -> None:
        _validate_sql("WITH cte AS (SELECT 1) SELECT * FROM cte")

    def test_insert_rejected(self) -> None:
        with pytest.raises(ValueError):
            _validate_sql("INSERT INTO t VALUES (1)")

    def test_drop_rejected(self) -> None:
        with pytest.raises(ValueError):
            _validate_sql("DROP TABLE t")

    def test_delete_rejected(self) -> None:
        with pytest.raises(ValueError):
            _validate_sql("DELETE FROM t")

    def test_forbidden_in_subquery(self) -> None:
        """SELECT文内に危険なキーワードが含まれる場合も拒否。"""
        with pytest.raises(ValueError, match="DROP"):
            _validate_sql("SELECT * FROM t; DROP TABLE t")

    def test_non_select_rejected(self) -> None:
        with pytest.raises(ValueError, match="SELECT/WITH文以外"):
            _validate_sql("CALL some_procedure()")


class TestFormatQueryResult:
    """_format_query_resultのテスト。"""

    def test_empty_rows(self) -> None:
        assert _format_query_result([]) == "(結果なし)"

    def test_format_rows(self) -> None:
        rows = [{"name": "Alice", "score": 100}, {"name": "Bob", "score": 200}]
        result = _format_query_result(rows)
        assert "name | score" in result
        assert "Alice | 100" in result
        assert "Bob | 200" in result

    def test_max_rows_truncation(self) -> None:
        rows = [{"id": i} for i in range(100)]
        result = _format_query_result(rows, max_rows=10)
        assert "他 90 行" in result
