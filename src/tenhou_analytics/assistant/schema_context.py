"""dbt schema.ymlからLLM用スキーマコンテキストを生成する。"""

from __future__ import annotations

from pathlib import Path

import yaml

# プロジェクトルートからの相対パス
_DBT_MODELS_DIR = Path(__file__).resolve().parents[3] / "dbt" / "models"

# LLMに渡すテーブル（marts + warehouse のFACT/DIM）
_SCHEMA_FILES = [
    "marts/_mart_player_stats.yml",
    "marts/_mart_game_results.yml",
    "marts/_mart_yaku_stats.yml",
    "warehouse/_fct_games.yml",
    "warehouse/_fct_rounds.yml",
    "warehouse/_fct_round_player_stats.yml",
    "warehouse/_fct_tenpai_stats.yml",
    "warehouse/_dim_players.yml",
    "warehouse/_dim_game_types.yml",
    "warehouse/_dim_rounds.yml",
]

# データセット名のマッピング
_DATASET_MAP = {
    "marts": "tenhou_marts",
    "warehouse": "tenhou_warehouse",
}


def _parse_schema_file(filepath: Path) -> list[dict]:
    """schema.ymlをパースしてモデル情報を返す。"""
    with open(filepath) as f:
        data = yaml.safe_load(f)
    return data.get("models", [])


def _format_model(model: dict, dataset: str) -> str:
    """1テーブル分のスキーマ情報をテキストに整形する。"""
    table_name = model["name"]
    description = model.get("description", "")
    full_name = f"{dataset}.{table_name}"

    lines = [f"## {full_name}", f"説明: {description}", "カラム:"]

    for col in model.get("columns", []):
        col_name = col["name"]
        col_desc = col.get("description", "")
        lines.append(f"  - {col_name}: {col_desc}")

    return "\n".join(lines)


def build_schema_context(dbt_models_dir: Path | None = None) -> str:
    """全テーブルのスキーマ情報をLLM用テキストとして生成する。"""
    models_dir = dbt_models_dir or _DBT_MODELS_DIR
    sections: list[str] = []

    for rel_path in _SCHEMA_FILES:
        filepath = models_dir / rel_path
        if not filepath.exists():
            continue

        # ディレクトリ名からデータセットを特定
        layer = Path(rel_path).parts[0]
        dataset = _DATASET_MAP.get(layer, f"tenhou_{layer}")

        for model in _parse_schema_file(filepath):
            sections.append(_format_model(model, dataset))

    return "\n\n".join(sections)
