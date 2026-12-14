# アーキテクチャ

## データパイプライン

```
mjlogファイル（gzip XML）
    ↓ tenhou-upload
GCS（tenhou-log-raw）
    ↓ tenhou-load --source gcs
BigQuery（tenhou_raw）
    ├── raw_games        # 対局メタ（プレイヤー、ルール、最終スコア）
    ├── raw_rounds       # 局情報（配牌、ドラ、和了/流局結果）
    ├── raw_actions      # 全アクション（ツモ/打牌/鳴き/リーチ）
    └── raw_hand_states  # 手牌状態（シャンテン数、待ち牌、待ち枚数）
    ↓ dbt run
BigQuery（tenhou_staging → tenhou_warehouse → tenhou_marts）
    ↓
Streamlit Dashboard（Cloud Run）  /  tenhou-ask（Claude API）
```

## dbtレイヤー構成

### staging（4モデル）

rawテーブルの1:1変換。型変換とカラム名の整理。

| モデル | 内容 |
|---|---|
| `stg_games` | 対局メタ情報 |
| `stg_rounds` | 局情報（ダブロン対応含む） |
| `stg_actions` | 全アクション |
| `stg_hand_states` | 手牌状態 |

### intermediate（10モデル）

ビューとして実体化。局単位・巡目単位の中間加工。

| モデル | 内容 |
|---|---|
| `int_round_reach_order` | リーチ順序・先制リーチ判定 |
| `int_round_agari_turn` | アガリ巡目算出 |
| `int_round_naki_flags` | 副露フラグ・副露回数 |
| `int_game_order` | 対局の時系列順序 |
| `int_hand_states_turn` | 打牌巡目付き手牌状態（is_me付き） |
| `int_hand_states_with_result` | 巡目別手牌状態+局結果（ヒートマップ用） |
| `int_dealer_renchan` | 親連チャン判定 |
| `int_shanten_modori` | シャンテン戻し判定（リーチ後除外） |
| `int_toonaki` | 遠鳴き判定（鳴き直後shanten≥3） |
| `int_yaku_exploded` | 役別アガリ展開（1行=1局×1役、prefix除去済み） |

### warehouse（7モデル）

テーブルとして実体化。ディメンショナルモデル。

| モデル | 粒度 | 主要カラム |
|---|---|---|
| `dim_players` | プレイヤー | 名前、最高段位、最高Rate |
| `dim_game_types` | ゲーム種別 | 四麻/三麻、東風/東南、赤あり/なし |
| `dim_rounds` | 局番号 | 局ラベル、風、オーラス判定 |
| `fct_games` | 対局×プレイヤー | 順位、ポイント、Rate、段位、game_date |
| `fct_rounds` | 局 | 結果、和了情報、ダブロン情報 |
| `fct_round_player_stats` | 局×プレイヤー | **全スタッツの算出基盤**（約60カラム） |
| `fct_tenpai_stats` | 局×プレイヤー | 配牌シャンテン、テンパイ巡目、待ち枚数 |

#### fct_round_player_stats の主要カラム

**基本**: game_id, game_date, round_index, player_seat, is_me, is_dealer, lobby, wind

**アガリ**: is_agari, is_tsumo, agari_ten, agari_han, agari_fu, agari_yaku, agari_type, agari_turn, agari_rank

**放銃**: is_houjuu, houjuu_ten, houjuu_han, houjuu_turn, houjuu_to_type

**守備**: is_hi_tsumo, hi_tsumo_ten, is_yoko_ido

**リーチ/副露**: is_reach, is_first_reach, is_naki, naki_count

**ドラ**: dora_count, ura_dora_count, aka_dora_count

**手役フラグ**: has_pinfu, has_tanyao, has_chiitoi, has_some, has_toitoi, has_reach_yaku, has_yakuhai, has_ippatsu

**詳細**: is_renchan, shanten_modori_total/count, toonaki_total/count, is_tenpai, rank_at_start

**他家**: opponents_reach_count, opponents_naki_count

### marts（4モデル）

テーブルとして実体化。レポート・可視化用の集計。

| モデル | 内容 |
|---|---|
| `mart_player_stats` | プレイヤー別スタッツ集計 |
| `mart_game_results` | 対局結果一覧（累積ポイント・Rate推移付き） |
| `mart_yaku_stats` | 役別アガリ回数集計（カテゴリ・門前副露判定） |
| `mart_benchmark_stats` | Rate帯50刻み×卓×段位別のベンチマーク統計 |

## 指標定義

### 効率指標

| 指標 | 定義 |
|---|---|
| 攻撃効率 | アガリ率 × アガリ打点 |
| 守備効率 | 放銃率 × 放銃打点 |
| 総合効率 | 攻撃効率 − 守備効率 |

### 手役率（アガリ中の割合）

fct_round_player_stats のbooleanカラム（has_pinfu等）から `mean()` で算出。

### 牌効率指標

| 指標 | 定義 | dbtモデル |
|---|---|---|
| シャンテン戻し率 | shanten悪化打牌数 / 全打牌数（リーチ後除外） | int_shanten_modori |
| 遠鳴き率 | 鳴き直後shanten≥3の副露数 / 全副露数 | int_toonaki |
| 親連チャン率 | 親番で連荘した割合 | int_dealer_renchan |

## Streamlit ダッシュボード構成

### データフロー

```
load_round_player_stats() → rounds（fct_round_player_stats、自分のみ）
    ↓
calc_stats(rounds)  → 全指標を算出（mean/sum/countのみ）
    ↓
stats_to_row()      → 比較テーブル行に変換
    ↓
grouped_stats_table() → グループ別テーブル（東南/親子/局別等）
```

### 設計原則

1. **アプリは薄い集計層**: fctのカラムに対する `mean()` / `sum()` / `count()` のみ
2. **BQクエリにロジックを書かない**: JOINやCASE WHENはdbt側
3. **日付はfctのgame_dateを使用**: `game_id.str[:8]` のパースはしない
4. **フィルタはpandasで**: サイドバーの期間/卓フィルタはアプリ側でDataFrameをフィルタ

## CI/CD

### PR時（ci.yml）

1. ruff lint + format check
2. pytest
3. dbt ymlカバレッジチェック（`check_yml_coverage.py`）
4. dbt compile

### mainマージ時（deploy.yml）

1. lint + test
2. Docker build → Artifact Registry → Cloud Run デプロイ
3. dbt run + dbt test
