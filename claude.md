# CLAUDE.md

このファイルはClaude Codeへのガイダンスを提供する。

## プロジェクト概要

天鳳の対局ログ（mjlog）を解析し、BigQuery + dbtで麻雀の成績を分析する個人プロジェクト。

## 技術スタック

- **言語**: Python 3.12+
- **パッケージ管理**: uv
- **データウェアハウス**: BigQuery
- **データモデリング**: dbt-core
- **可視化**: Streamlit
- **LLM**: Claude API（Anthropic SDK）

## ディレクトリ構成

```
src/tenhou_analytics/parser/   # mjlogパーサー（gzip XML → 構造化データ）
src/tenhou_analytics/loader/   # BigQueryローダー
src/tenhou_analytics/assistant/ # 自然言語SQL分析（Claude API）
dbt/                           # dbtプロジェクト（staging/intermediate/warehouse/marts）
apps/mahjong-dashboard/        # Streamlitダッシュボード
data/                          # mjlogファイル（git管理外）
tests/                         # テスト
```

## mjlogフォーマット

- gzip圧縮されたXML
- 牌ID: 0-135の整数。`ID // 4` = 牌種（0-33）
- プレイヤー0-3に対応: ツモ=T/U/V/W、打牌=D/E/F/G
- 主要要素: GO(ゲーム種別), UN(プレイヤー情報), INIT(局初期状態), N(鳴き), AGARI(和了), RYUUKYOKU(流局)

## GCPプロジェクト

- プロジェクトID: `invertible-vine-477701-j8`（名前: tokusan-private-lab）
- リージョン: asia-northeast1

## BigQueryデータセット・テーブル設計

- `tenhou_raw`: Pythonローダーが書き込むrawデータ
  - `raw_games`: 対局メタ情報（プレイヤー、ルール、最終スコア）
  - `raw_rounds`: 局ごとの情報（局、本場、配牌、ドラ、和了/流局結果）
  - `raw_actions`: 巡目ごとのアクション（ツモ/打牌/鳴き）
  - `raw_hand_states`: 手牌状態（シャンテン数・待ち牌・待ち枚数）
- `tenhou_staging`: dbt staging層 + intermediate層（ビュー）
- `tenhou_warehouse`: DIM/FACTテーブル（ディメンショナルモデル）
  - `dim_players`: プレイヤーディメンション
  - `dim_game_types`: ゲーム種別ディメンション
  - `dim_rounds`: 局ディメンション（局ラベル・東場南場・オーラス）
  - `fct_games`: 対局×プレイヤーファクト（順位・ポイント・game_date・game_order）
  - `fct_rounds`: 局ファクト
  - `fct_round_player_stats`: プレイヤー×局ファクト（アガリ/放銃/被ツモ/横移動/副露/リーチ/順位状況/本場/供託/ダブロン対応）
  - `fct_tenpai_stats`: テンパイ情報ファクト（配牌シャンテン・テンパイ巡目・待ち枚数・局結果）
- `tenhou_marts`: レポート・可視化用の集計テーブル
  - `mart_player_stats`: プレイヤー別スタッツ集計
  - `mart_game_results`: 対局結果一覧（累積ポイント付き）
  - `mart_yaku_stats`: 役別アガリ集計（カテゴリ・門前副露判定付き）
  - `mart_benchmark_stats`: Rate帯50刻み×卓×段位別のベンチマーク統計

## GCSバケット

- `tenhou-log-raw`: mjlogファイルの保管先

## CLI

- `tenhou-upload data/` — mjlogファイルをGCSにアップロード（既存スキップ）
- `tenhou-load --source gcs` — GCSからBigQueryにロード（差分のみ、高速）
- `tenhou-load --source gcs --refresh` — rawテーブル全削除→全件再ロード
- `tenhou-load data/` — ローカルファイルから直接BigQueryにロード
- `--dry-run` — パースのみ実行
- `tenhou-ask "質問"` — 自然言語でBigQueryを分析（Claude API使用、デフォルト: Haiku）
- `tenhou-ask --model claude-sonnet-4-6 "質問"` — Sonnetで高精度分析（比較・示唆出し向け）
- `tenhou-ask --sql-only "質問"` — SQL生成のみ（実行しない）
- `tenhou-ask -v "質問"` — 生成SQLも表示

## パーサーの主要データモデル

- `Game`: 対局全体（game_id, players, rounds, final_scores/points, my_seat）
- `Round`: 局単位（round_number, honba, hands, actions, result, reach_players）
- `AgariResult`: 和了（winner, from_who, yaku, han, ten, fu, score_changes）
- `RyuukyokuResult`: 流局（reason, score_changes, tenpai_players）
- `Action`: アクション（type=draw/discard/chi/pon/kan/reach, player, tile, turn）
- `PlayerInfo`: プレイヤー（seat, name, dan, rate）

## 設計方針

### ビジネスロジックはDWH側に集約
- **判定ロジック**（何がアガリか、何がピンフか等）はdbtモデル（fct/int）のカラムとして定義
- **アプリ（Streamlit）は薄い集計層**：fctのboolean/数値カラムに対する `mean()` / `sum()` / `count()` のみ
- agari_yakuの文字列パースなどをアプリ側で行わない（has_pinfu等のbooleanカラムを使う）
- 自然言語SQL分析（tenhou-ask）からも同じカラムでクエリ可能にする

### dbtモデル管理
- 全モデルに `_model_name.yml` を用意（description + not_nullテスト）
- ymlのカラム定義はSQL SELECTと一致させる（幽霊カラムを作らない）
- intermediateモデルはビュー、warehouse/martsはテーブルとして実体化

### アプリ側のクエリ
- `SELECT *` ではなく必要カラムを明示
- アプリ側でBQクエリにJOINやCASE WHENを書かない（dbtモデルを参照するだけ）
- 日付はfctの `game_date` カラムを使用（`game_id.str[:8]` のパースをしない）

## コーディング規約

- Python: ruffでフォーマット・リント
- テスト: pytest
- 型ヒント: 使用する
- SQL: 予約語・関数は大文字、Leading comma、テーブルにはASエイリアス、GROUP BYはカラムごと改行、WITH内はインデント
- dbt: SQLFluffでリント（将来）

## 開発ワークフロー

- 作業完了時には必ずREADME.mdとclaude.mdを最新の状態に更新すること
- コミットは機能単位でまとめる
- dbtモデルの追加・編集時は必ず対応する `_model_name.yml` のメタデータ（description, テスト）も更新すること
- `persist_docs` 有効のため、dbt run時にBigQueryのテーブル/カラム説明に自動反映される

### PR前の必須チェック

1. **dbt ymlカバレッジ**: `python dbt/scripts/check_yml_coverage.py` を実行し、全モデルにymlがあることを確認（CIでも自動実行）
2. **アプリ側のロジック漏れ確認**: 新しいカラムや指標を追加した場合、以下を確認:
   - 判定ロジック（文字列パース、CASE WHEN等）がdbt側にあるか
   - アプリ側は `mean()` / `sum()` / `count()` のみか
   - アプリ側のBQクエリにJOINやビジネスロジックが含まれていないか

### ブランチ運用

- mainへの直接pushは禁止。必ず **feature/xxx ブランチを作成しPR経由でマージ** する
- CIが通ったことを確認してからセルフマージ
- Claude Codeでの作業時も同様：
  1. `git checkout -b feature/xxx` でブランチ作成
  2. 作業・コミット
  3. `git push -u origin feature/xxx` でpush
  4. `gh pr create` でPR作成
  5. CI通過を確認後、マージ

## 現在の開発状況

- [x] mjlogパーサー（constants.py, mjlog.py）
- [x] BigQueryローダー（bq_loader.py, cli.py）
- [x] GCS連携（gcs_loader.py, tenhou-upload CLI）
- [x] dbtプロジェクト（staging/intermediate/warehouse）
- [x] martsモデル（mart_player_stats, mart_game_results, mart_yaku_stats）
- [x] Streamlitアプリ（ローカル）— apps/mahjong-dashboard/
- [x] dbt schema.yml / テスト整備（persist_docs有効、57テスト、codegen導入）
- [x] Docker化
- [x] Cloud Runデプロイ（手動）
- [x] CI/CD（GitHub Actions: ruff + pytest + dbt compile + Cloud Runデプロイ）
- [x] dbt実行の自動化
- [x] テンパイ判定/シャンテン数（mahjongライブラリ、手牌追跡エンジン実装済み）
- [x] ダブロン対応（2人目の役・翻数・符・和了牌等を全レイヤーに保持）
- [x] Streamlitリファクタ（DWH側にビジネスロジック集約、アプリは薄い集計層）
- [x] 相関分析タブ追加（ヒートマップ・散布図・ローリング推移、対局別/日別/月別/年別切替）
- [x] 効率指標（攻撃効率/守備効率/総合効率）KPI・全タブ表・対局履歴に追加
- [x] 流局詳細・ロン/ツモ比率の可視化
- [x] 自然言語SQL分析（Claude API + tenhou-ask CLI）
- [x] 同帯プレイヤー比較機能を追加（Rate50刻み/段位帯ベンチマーク）
- [x] 手役分析タブ（9指標KPI + 推移 + 役別詳細）
- [x] 7指標追加（シャンテン戻し率/遠鳴き率/親連チャン率/副露和了率/リーチ後放銃率/ピンフ率/タンピン率）
- [x] 巡目×シャンテン数ヒートマップ
- [ ] Slack連携（自然言語分析をSlack経由で実行）
- [ ] 待ち形判定（面子分解ベースの正確な実装が必要、副露後の短い手牌への対応が課題）
- [ ] SHUFFLE（牌山生成）の実装
