"""CLIエントリポイント。

mjlogファイルのGCSアップロード・BigQueryロード・自然言語分析を行う。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from tenhou_analytics.loader.bq_loader import (
    DEFAULT_PROJECT,
    delete_all_raw_tables,
    load_game_to_bigquery,
)
from tenhou_analytics.loader.gcs_loader import (
    load_from_gcs,
    upload_to_gcs,
)
from tenhou_analytics.parser.mjlog import parse_mjlog


def main_upload() -> None:
    """tenhou-upload: ローカルのmjlogファイルをGCSにアップロード。"""
    parser = argparse.ArgumentParser(
        description="mjlogファイルをGCSにアップロード",
    )
    parser.add_argument(
        "paths",
        nargs="+",
        help="mjlogファイルまたはディレクトリのパス",
    )
    parser.add_argument(
        "--bucket",
        default="tenhou-log-raw",
        help="GCSバケット名",
    )

    args = parser.parse_args()

    files = _collect_mjlog_files(args.paths)
    if not files:
        print("No mjlog files found.", file=sys.stderr)
        sys.exit(1)

    print(f"Found {len(files)} mjlog file(s)")

    uploaded = 0
    skipped = 0
    for filepath in files:
        if upload_to_gcs(filepath, bucket_name=args.bucket):
            print(f"  Uploaded: {filepath.name}")
            uploaded += 1
        else:
            print(f"  Skipped (already exists): {filepath.name}")
            skipped += 1

    print(f"Done. Uploaded: {uploaded}, Skipped: {skipped}")


def main_load() -> None:
    """tenhou-load: mjlogファイルをパースしてBigQueryにロード。"""
    parser = argparse.ArgumentParser(
        description="mjlogファイルをパースしてBigQueryにロード",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="mjlogファイルまたはディレクトリのパス（--source gcs 時は不要）",
    )
    parser.add_argument(
        "--source",
        choices=["local", "gcs"],
        default="local",
        help="データソース（default: local）",
    )
    parser.add_argument(
        "--bucket",
        default="tenhou-log-raw",
        help="GCSバケット名（--source gcs 時に使用）",
    )
    parser.add_argument(
        "--project",
        default=DEFAULT_PROJECT,
        help="GCPプロジェクトID（環境変数 GCP_PROJECT_ID でも設定可）",
    )
    parser.add_argument(
        "--dataset",
        default="tenhou_raw",
        help="BigQueryデータセット名",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="パースのみ実行しBigQueryにはロードしない",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="rawテーブルを全削除してから全件ロード（フルリフレッシュ）",
    )

    args = parser.parse_args()

    if args.source == "gcs":
        _load_from_gcs(args)
    else:
        _load_from_local(args)


def _load_from_local(args: argparse.Namespace) -> None:
    """ローカルファイルからBigQueryにロード。"""
    if not args.paths:
        print("Error: paths required for local source.", file=sys.stderr)
        sys.exit(1)

    files = _collect_mjlog_files(args.paths)
    if not files:
        print("No mjlog files found.", file=sys.stderr)
        sys.exit(1)

    print(f"Found {len(files)} mjlog file(s)")

    for filepath in files:
        game = parse_mjlog(filepath)
        my_player = game.players[game.my_seat]
        print(
            f"  {filepath.name}: {my_player.name} (seat {game.my_seat}), "
            f"{len(game.rounds)} rounds, {game.final_points[game.my_seat]:+.1f}pt"
        )

        if not args.dry_run:
            result = load_game_to_bigquery(
                game,
                project=args.project,
                dataset=args.dataset,
            )
            if result["raw_games"] > 0:
                print(f"    -> Loaded: {result}")
            else:
                print("    -> Skipped (already exists)")

    print("Done.")


def _load_from_gcs(args: argparse.Namespace) -> None:
    """GCSからBigQueryにロード。"""
    if args.refresh:
        print("Full refresh: deleting all raw tables...")
        delete_all_raw_tables(project=args.project, dataset=args.dataset)
        print("Done. Reloading all files.")

    print(f"Loading from GCS bucket: {args.bucket}")

    results = load_from_gcs(
        bucket_name=args.bucket,
        project=args.project,
        dataset=args.dataset,
        dry_run=args.dry_run,
    )

    if not results:
        print("No mjlog files found in GCS.")
        return

    for r in results:
        status = r["status"]
        if status == "skipped":
            print(f"  {r['file']}: skipped")
        else:
            print(
                f"  {r['file']}: {r['player']}, "
                f"{r['rounds']} rounds, {r['point']:+.1f}pt -> {status}"
            )

    loaded = sum(1 for r in results if r["status"] == "loaded")
    skipped = sum(1 for r in results if r["status"] == "skipped")
    print(f"Done. Loaded: {loaded}, Skipped: {skipped}")


def _collect_mjlog_files(paths: list[str]) -> list[Path]:
    """パスリストからmjlogファイルを収集。"""
    files: list[Path] = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            files.extend(sorted(path.glob("*.mjlog")))
        elif path.is_file() and path.suffix == ".mjlog":
            files.append(path)
        else:
            print(f"Skipping: {p}", file=sys.stderr)
    return files


def main_ask() -> None:
    """tenhou-ask: 自然言語で麻雀成績を分析。"""
    parser = argparse.ArgumentParser(
        description="自然言語で麻雀成績を分析",
    )
    parser.add_argument(
        "question",
        nargs="?",
        help="分析したい内容（例: 直近10戦の平均順位は？）",
    )
    parser.add_argument(
        "--project",
        default=DEFAULT_PROJECT,
        help="GCPプロジェクトID",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Claude APIのモデル名（default: claude-haiku-4-5-20251001, 高精度: claude-sonnet-4-6）",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="生成SQLとクエリ結果行数を表示",
    )
    parser.add_argument(
        "--sql-only",
        action="store_true",
        help="SQL生成のみ（実行しない）",
    )

    args = parser.parse_args()

    if not args.question:
        args.question = input("質問を入力してください: ")
        if not args.question.strip():
            print("質問が入力されていません。", file=sys.stderr)
            sys.exit(1)

    from tenhou_analytics.assistant.text_to_sql import ask, generate_sql

    if args.sql_only:
        sql = generate_sql(args.question, model=args.model)
        print(sql)
        return

    try:
        result = ask(
            args.question,
            project=args.project,
            model=args.model,
            verbose=args.verbose,
        )
    except ValueError as e:
        print(f"エラー: {e}", file=sys.stderr)
        sys.exit(1)

    print(result["summary"])


if __name__ == "__main__":
    main_load()
