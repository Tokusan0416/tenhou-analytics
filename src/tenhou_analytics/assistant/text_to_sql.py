"""自然言語からSQLを生成し、BigQueryで実行・結果を要約する。"""

from __future__ import annotations

import os
import re

import anthropic
from google.cloud import bigquery

from tenhou_analytics.assistant.schema_context import build_schema_context

DEFAULT_PROJECT = os.environ.get("GCP_PROJECT_ID", "invertible-vine-477701-j8")
DEFAULT_MODEL = "claude-haiku-4-5-20251001"
MAX_BYTES_BILLED = 1_000_000_000  # 1GB

_SYSTEM_PROMPT = """\
あなたは麻雀成績分析のSQLアシスタントです。
ユーザーの質問に対して、BigQueryで実行可能なSQLを生成してください。

## ルール
- SELECT文のみ生成すること（INSERT/UPDATE/DELETE/DROP等は禁止）
- テーブル名はデータセット名付きで記述すること（例: tenhou_marts.mart_player_stats）
- BigQuery Standard SQLの構文を使用すること
- SQLのみを出力し、説明は不要。```sql ブロックで囲むこと
- 自分のデータを分析する場合は is_me = TRUE でフィルタすること
- 日本語のカラム説明を参考に適切なカラムを選択すること

## 利用可能なテーブル
{schema_context}
"""

_SUMMARIZE_PROMPT = """\
以下はユーザーの質問に対してBigQueryで実行したSQL結果です。
結果を簡潔に日本語で要約してください。数値は適切にフォーマットしてください。

## ユーザーの質問
{question}

## 実行したSQL
```sql
{sql}
```

## クエリ結果
{result}
"""


def _extract_sql(text: str) -> str:
    """LLMレスポンスからSQLを抽出する。"""
    match = re.search(r"```sql\s*(.*?)\s*```", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()


def _validate_sql(sql: str) -> None:
    """SELECT文のみ許可する安全チェック。"""
    normalized = sql.strip().upper()
    if not normalized.startswith("SELECT") and not normalized.startswith("WITH"):
        raise ValueError("SELECT/WITH文以外は実行できません")

    forbidden = [
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "CREATE",
        "ALTER",
        "TRUNCATE",
        "MERGE",
    ]
    for keyword in forbidden:
        if re.search(rf"\b{keyword}\b", normalized):
            raise ValueError(f"{keyword}文は実行できません")


def _format_query_result(rows: list[dict], max_rows: int = 50) -> str:
    """クエリ結果をテキストに整形する。"""
    if not rows:
        return "(結果なし)"

    headers = list(rows[0].keys())
    lines = [" | ".join(headers)]
    lines.append(" | ".join("---" for _ in headers))

    for row in rows[:max_rows]:
        values = [str(row.get(h, "")) for h in headers]
        lines.append(" | ".join(values))

    if len(rows) > max_rows:
        lines.append(f"... 他 {len(rows) - max_rows} 行")

    return "\n".join(lines)


def generate_sql(question: str, *, model: str | None = None) -> str:
    """自然言語からSQLを生成する。"""
    client = anthropic.Anthropic()
    schema_context = build_schema_context()

    response = client.messages.create(
        model=model or DEFAULT_MODEL,
        max_tokens=1024,
        system=_SYSTEM_PROMPT.format(schema_context=schema_context),
        messages=[{"role": "user", "content": question}],
    )

    raw_text = response.content[0].text
    sql = _extract_sql(raw_text)
    _validate_sql(sql)
    return sql


def execute_sql(sql: str, *, project: str | None = None) -> list[dict]:
    """BigQueryでSQLを実行し結果を返す。"""
    bq_client = bigquery.Client(project=project or DEFAULT_PROJECT)
    job_config = bigquery.QueryJobConfig(
        maximum_bytes_billed=MAX_BYTES_BILLED,
    )
    query_job = bq_client.query(sql, job_config=job_config)
    results = query_job.result()
    return [dict(row) for row in results]


def summarize_result(
    question: str,
    sql: str,
    rows: list[dict],
    *,
    model: str | None = None,
) -> str:
    """クエリ結果を自然言語で要約する。"""
    client = anthropic.Anthropic()
    result_text = _format_query_result(rows)

    response = client.messages.create(
        model=model or DEFAULT_MODEL,
        max_tokens=1024,
        messages=[
            {
                "role": "user",
                "content": _SUMMARIZE_PROMPT.format(
                    question=question,
                    sql=sql,
                    result=result_text,
                ),
            },
        ],
    )

    return response.content[0].text


def ask(
    question: str,
    *,
    project: str | None = None,
    model: str | None = None,
    verbose: bool = False,
) -> dict:
    """質問 → SQL生成 → 実行 → 要約 の一連のパイプラインを実行する。

    Returns:
        {"sql": str, "rows": list[dict], "summary": str}
    """
    sql = generate_sql(question, model=model)

    if verbose:
        print(f"\n--- 生成SQL ---\n{sql}\n")

    rows = execute_sql(sql, project=project)

    if verbose:
        print(f"--- クエリ結果: {len(rows)} 行 ---\n")

    summary = summarize_result(question, sql, rows, model=model)

    return {"sql": sql, "rows": rows, "summary": summary}
