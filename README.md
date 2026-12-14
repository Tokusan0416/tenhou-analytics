# tenhou-analytics

天鳳（オンライン麻雀）の対局ログを解析し、BigQuery + dbt + Streamlit で麻雀の成績を分析する個人プロジェクト。

## 特徴

- **牌譜パーサー**: 天鳳のmjlogファイル（gzip圧縮XML）を完全にパースし、手牌追跡・シャンテン数計算まで実行
- **データウェアハウス**: BigQuery上にdbtで25モデルのディメンショナルモデルを構築（82テスト、ymlカバレッジ100%）
- **ダッシュボード**: Streamlitで13タブ・約30指標の成績分析ダッシュボードを提供
- **自然言語分析**: Claude APIで自然言語の質問をSQLに変換し、BigQuery上で即座に分析
- **CI/CD**: GitHub Actions + Workload Identity Federation + Cloud Run で完全自動デプロイ

## アーキテクチャ

```
mjlog → [tenhou-upload] → GCS → [tenhou-load] → BigQuery raw
                                                      ↓
                                                   [dbt] staging → intermediate → warehouse → marts
                                                      ↓                                        ↓
                                               [tenhou-ask]                              [Streamlit]
                                            自然言語SQL分析                           ダッシュボード
                                            (Claude API)                            (Cloud Run)
```

## 技術スタック

| カテゴリ | 技術 |
|---|---|
| 言語 | Python 3.12 |
| パッケージ管理 | uv |
| データウェアハウス | BigQuery |
| データモデリング | dbt-core |
| 可視化 | Streamlit + Plotly |
| LLM | Claude API（Anthropic SDK） |
| インフラ | GCP（Cloud Run, GCS, BigQuery） |
| CI/CD | GitHub Actions + Workload Identity Federation |
| コンテナ | Docker |
| Lint/Format | ruff |

## ダッシュボード

13タブ構成の分析ダッシュボード:

| タブ | 主な機能 |
|---|---|
| 総合 | KPI（順位/効率/攻撃/守備）、レーダーチャート、同帯プレイヤー比較 |
| 状況別分析 | アガリ/放銃種別、他家状況別、クロス分析ヒートマップ、流局詳細 |
| 手役分析 | 手役構成比（9指標）、推移チャート、役別アガリ詳細 |
| シャンテン分析 | 配牌シャンテン分布、巡目×シャンテン数ヒートマップ、待ち枚数分析 |
| 相関分析 | 指標間相関ヒートマップ、散布図、ローリング推移 |
| 推移 | 指標推移（日/月/年別）、効率推移、スタッツ一覧 |
| 東場/南場 | 場別スタッツ比較 |
| 親/子 | 親子別スタッツ比較 |
| 起家別 | 席順別スタッツ比較 |
| 局別 | 局番号別スタッツ比較 |
| 順位状況別 | 局開始時の順位別スタッツ比較 |
| 副露回数別 | 副露回数別スタッツ比較 |
| 対局履歴 | 累積ポイント/Rate/段位推移（日/月別）、天鳳ビューワーリンク |

### 主要指標

**対局レベル**: 平均順位、トップ率、連対率、ラス率、合計/平均ポイント

**局レベル**: アガリ率、放銃率、リーチ率、副露率、被ツモ率、局収支、攻撃効率、守備効率、総合効率

**手役**: ピンフ率、タンヤオ率、タンピン率、チートイ率、染め率、トイトイ率、リーチ率、役牌率、一発率

**詳細**: 副露和了率、リーチ後放銃率、親連チャン率、シャンテン戻し率、遠鳴き率

## dbtモデル構成

| レイヤー | モデル数 | 内容 |
|---|---|---|
| staging | 4 | rawテーブルの1:1変換 |
| intermediate | 10 | 副露/リーチ順序/アガリ巡目/手牌追跡/シャンテン戻し/遠鳴き/親連チャン/役展開 |
| warehouse | 7 | DIM（players, game_types, rounds）/ FCT（games, rounds, round_player_stats, tenpai_stats） |
| marts | 4 | player_stats, game_results, yaku_stats, benchmark_stats |

25モデル、82テスト、ymlカバレッジ100%。

## セットアップ

```bash
# 依存関係のインストール
uv sync

# GCP認証
gcloud auth application-default login
```

## 使い方

### 対局データの追加

```bash
# 1. mjlogファイルをGCSにアップロード
uv run tenhou-upload data/

# 2. GCSからBigQueryにロード（差分のみ、高速）
uv run tenhou-load --source gcs

# 3. dbtモデルを更新
cd dbt && uv run --group dbt dbt run --profiles-dir . && cd ..
```

### フルリフレッシュ（スキーマ変更時）

```bash
uv run tenhou-load --source gcs --refresh
cd dbt && uv run --group dbt dbt run --profiles-dir . --full-refresh && cd ..
```

### Streamlitダッシュボード

```bash
# ローカル
uv run streamlit run apps/mahjong-dashboard/app.py

# Docker
docker build --platform linux/amd64 -t mahjong-dashboard apps/mahjong-dashboard/
docker run -p 8080:8080 -v $HOME/.config/gcloud:/root/.config/gcloud:ro \
  -e GCP_PROJECT_ID=your-project-id mahjong-dashboard
```

### 自然言語分析

```bash
# 質問を引数で指定（デフォルト: Haiku）
uv run tenhou-ask "直近10戦の平均順位は？"

# Sonnetで高精度な分析
uv run tenhou-ask --model claude-sonnet-4-6 "先月と比べて今月改善された指標は？"

# 対話モード
uv run tenhou-ask
```

## CI/CD

GitHub Actionsで自動化。認証はWorkload Identity Federation（サービスアカウントキー不要）。

### PR時（ci.yml）

| ステップ | 内容 |
|---|---|
| ruff lint + format | Pythonコードの品質チェック |
| pytest | パーサー・アシスタントのユニットテスト |
| dbt ymlカバレッジ | 全モデルにymlが存在するかチェック |
| dbt compile | SQLの構文チェック |

### mainマージ時（deploy.yml）

| ジョブ | 内容 |
|---|---|
| lint-and-test | ruff + pytest |
| deploy | Docker build → Artifact Registry → Cloud Run |
| dbt-run | dbt run + dbt test |

## 設計方針

- **ビジネスロジックはDWH側に集約**: 判定ロジック（アガリ判定、手役判定等）はdbtのカラムとして定義。アプリは `mean()` / `sum()` / `count()` のみ
- **自然言語分析との統合**: dbtのカラムを直接SQLでクエリ可能にし、`tenhou-ask` からも同じ指標で分析可能
- **ymlカバレッジ100%**: 全モデルにdescription + not_nullテスト。CIで自動チェック

## コスト

全てGCPの無料枠 + 最小限の従量課金で運用:
- BigQuery: 無料枠（10GB / 1TB/月）
- Cloud Run: スケールtoゼロ
- Claude API: Haiku使用で月$1未満
