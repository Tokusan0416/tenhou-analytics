"""自然言語からSQLを生成し、BigQueryで実行・結果を要約する。"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone

import anthropic
from google.cloud import bigquery

from tenhou_analytics.assistant.schema_context import build_schema_context

DEFAULT_PROJECT = os.environ.get("GCP_PROJECT_ID", "invertible-vine-477701-j8")
DEFAULT_MODEL = "claude-haiku-4-5-20251001"
MAX_TOKENS_SQL = 4096
MAX_BYTES_BILLED = 1_000_000_000  # 1GB
MAX_RETRIES = 2

_SYSTEM_PROMPT = """\
あなたは麻雀成績分析のSQLアシスタントです。
ユーザーの質問に対して、BigQueryで実行可能なSQLを生成してください。

## 現在の日付（JST）
{today}

## ルール
- SELECT文のみ生成すること（INSERT/UPDATE/DELETE/DROP等は禁止）
- テーブル名はデータセット名付きで記述すること（例: tenhou_marts.mart_player_stats）
- BigQuery Standard SQLの構文を使用すること
- SQLのみを出力し、説明は不要。```sql ブロックで囲むこと
- 各テーブルのカラム一覧をよく確認し、存在するカラムのみ使用すること
- 日本語のカラム説明を参考に適切なカラムを選択すること

## SQL生成の注意点
- サブクエリやCTEで先に行を絞り込んでから集計すること（例: 直近N戦→サブクエリでLIMIT→外側でAVG）
- ORDER BYにはSELECTまたはGROUP BYに含まれるカラムのみ使用すること
- 集計関数と非集計カラムを混在させないこと

## テーブルの使い分け
- mart_game_results: 自分の対局結果一覧。既に自分のデータのみ（is_meフィルタ不要）。日付フィルタは game_date_jst（DATE型）を使用
- mart_player_stats: プレイヤー別の集計済みスタッツ。自分のデータは is_me = TRUE でフィルタ
- mart_yaku_stats: 役別のアガリ集計。自分のデータは is_me = TRUE でフィルタ
- fct_round_player_stats: 局×プレイヤーの詳細データ。自分のデータは is_me = TRUE でフィルタ
- 対局数・順位の集計には mart_game_results を優先的に使うこと
- 局単位の詳細分析には fct_round_player_stats を使うこと

## 麻雀指標の評価基準（比較・示唆を出す際に参照）
- avg_rank（平均順位）: 低いほど良い。2.50が損益分岐点
- agari_rate（アガリ率）: 高いほど良い。一般的に20-25%が目安
- houjuu_rate（放銃率）: 低いほど良い。一般的に12-15%が目安
- avg_agari_ten（平均アガリ打点）: 高いほど良い
- avg_houjuu_ten（平均放銃打点）: 低いほど良い
- reach_rate（リーチ率）: 高すぎても低すぎても良くない。バランス重視
- naki_rate（副露率）: スタイルによる。高いと攻撃的
- top_rate（トップ率）: 高いほど良い
- last_rate（ラス率）: 低いほど良い
- agari_houjuu_diff（アガリ-放銃差）: 大きいほど良い

## 利用可能なテーブル
{schema_context}
"""

_SUMMARIZE_PROMPT = """\
以下はユーザーの質問に対してBigQueryで実行したSQL結果です。
結果を簡潔に日本語で要約してください。数値は適切にフォーマットしてください。
比較や推移の場合は、良化・悪化の判断を含めてください（平均順位は低い方が良い、アガリ率は高い方が良い等）。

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


def generate_sql(
    question: str,
    *,
    model: str | None = None,
    messages: list[dict] | None = None,
) -> tuple[str, list[dict]]:
    """自然言語からSQLを生成する。

    Returns:
        (sql, messages): 生成されたSQLと会話履歴
    """
    client = anthropic.Anthropic()
    schema_context = build_schema_context()
    jst = timezone(timedelta(hours=9))
    today = datetime.now(jst).strftime("%Y-%m-%d")

    if messages is None:
        messages = [{"role": "user", "content": question}]

    response = client.messages.create(
        model=model or DEFAULT_MODEL,
        max_tokens=MAX_TOKENS_SQL,
        system=_SYSTEM_PROMPT.format(schema_context=schema_context, today=today),
        messages=messages,
    )

    # レスポンスが途切れていないかチェック
    raw_text = response.content[0].text
    if response.stop_reason == "max_tokens":
        raise ValueError("SQL生成が途中で切れました。質問をより具体的にしてください。")

    sql = _extract_sql(raw_text)
    _validate_sql(sql)

    # 会話履歴を更新（リトライ時に使う）
    updated_messages = [*messages, {"role": "assistant", "content": raw_text}]
    return sql, updated_messages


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

    BQエラー時はエラーメッセージをLLMにフィードバックしてリトライする。

    Returns:
        {"sql": str, "rows": list[dict], "summary": str}
    """
    sql, messages = generate_sql(question, model=model)

    for attempt in range(MAX_RETRIES + 1):
        if verbose:
            label = f" (リトライ {attempt})" if attempt > 0 else ""
            print(f"\n--- 生成SQL{label} ---\n{sql}\n")

        try:
            rows = execute_sql(sql, project=project)
            break
        except Exception as e:
            if attempt >= MAX_RETRIES:
                raise
            error_msg = str(e)
            if verbose:
                print(f"--- BQエラー: {error_msg} ---\n--- リトライ中... ---\n")

            # エラーをLLMにフィードバックして再生成
            messages.append(
                {
                    "role": "user",
                    "content": f"このSQLはBigQueryで以下のエラーになりました。修正してください。\n\nエラー: {error_msg}",
                }
            )
            sql, messages = generate_sql(question, model=model, messages=messages)

    if verbose:
        print(f"--- クエリ結果: {len(rows)} 行 ---\n")

    summary = summarize_result(question, sql, rows, model=model)

    return {"sql": sql, "rows": rows, "summary": summary}
