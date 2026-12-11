#!/usr/bin/env python3
"""dbtモデルのymlカバレッジチェック。

各SQLモデルに対応するymlファイルが存在するかを検証する。

Usage:
    python dbt/scripts/check_yml_coverage.py

終了コード:
    0: 全モデルにymlあり
    1: ymlが欠けているモデルあり
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

DBT_MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
LAYERS = ["staging", "intermediate", "warehouse", "marts"]


def main() -> int:
    errors: list[str] = []
    total = 0

    for layer in LAYERS:
        layer_dir = DBT_MODELS_DIR / layer
        if not layer_dir.exists():
            continue

        for sql_file in sorted(layer_dir.glob("*.sql")):
            model_name = sql_file.stem
            total += 1
            yml_path = layer_dir / f"_{model_name}.yml"

            # ymlの存在チェック
            if not yml_path.exists():
                errors.append(f"[{layer}] {model_name}: ymlファイルが存在しません")
                continue

            # ymlの中身チェック（model定義があるか）
            with open(yml_path) as f:
                data = yaml.safe_load(f)

            if not data or "models" not in data:
                errors.append(
                    f"[{layer}] {model_name}: ymlにmodels定義がありません"
                )
                continue

            model_found = False
            for model in data["models"]:
                if model.get("name") == model_name:
                    model_found = True
                    columns = model.get("columns", [])
                    if not columns:
                        errors.append(
                            f"[{layer}] {model_name}: ymlにカラム定義がありません"
                        )
                    break

            if not model_found:
                errors.append(
                    f"[{layer}] {model_name}: ymlにモデル '{model_name}' の定義がありません"
                )

    if errors:
        print("ERRORS:")
        for e in errors:
            print(f"  ❌ {e}")
        print(f"\n{total}モデル中{len(errors)}件に問題があります")
        return 1

    print(f"✅ 全{total}モデルのymlカバレッジOK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
