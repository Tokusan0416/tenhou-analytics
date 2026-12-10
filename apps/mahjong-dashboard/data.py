"""データロード・スタッツ計算。"""

from __future__ import annotations

import pandas as pd
import streamlit as st
from config import PROJECT_ID
from google.cloud import bigquery


@st.cache_resource
def get_bq_client() -> bigquery.Client:
    return bigquery.Client(project=PROJECT_ID)


@st.cache_data(ttl=300)
def query_df(sql: str):
    return get_bq_client().query(sql).to_dataframe()


def load_round_player_stats():
    return query_df("""
        SELECT
            game_id, round_index, round_number, player_seat, lobby
            ,is_dealer, result_type, rank_at_start
            ,is_agari, is_tsumo, agari_ten, agari_han, agari_yaku, agari_type, agari_turn
            ,is_houjuu, houjuu_ten, houjuu_turn, houjuu_to_type
            ,is_hi_tsumo, hi_tsumo_ten, is_yoko_ido
            ,is_reach, is_first_reach, is_naki, naki_count
            ,dora_count, ura_dora_count, aka_dora_count, score_change
            ,opponents_reach_count, opponents_naki_count
            ,is_renchan
            ,shanten_modori_total, shanten_modori_count
            ,toonaki_total, toonaki_count
        FROM `tenhou_warehouse.fct_round_player_stats`
        WHERE is_me
        ORDER BY game_id, round_index
    """)


def load_all_round_player_stats():
    return query_df("""
        SELECT player_name, is_me, is_agari, agari_ten, is_houjuu, houjuu_ten,
               is_reach, is_naki, score_change
        FROM `tenhou_warehouse.fct_round_player_stats`
    """)


def load_game_results():
    return query_df("""
        SELECT
            game_id, game_date_jst, game_order, seat, lobby
            ,dan, rate, final_rank, final_score, final_point
            ,agari_count, houjuu_count, reach_count, naki_count, num_rounds
            ,opponent1_name, opponent2_name, opponent3_name
            ,cumulative_point
        FROM `tenhou_marts.mart_game_results`
        ORDER BY game_order
    """)


def load_tenpai_stats():
    """テンパイ情報（配牌シャンテン・待ち形等）。"""
    return query_df("""
        SELECT
            game_id, round_index
            ,haipai_shanten, reached_tenpai, tenpai_turn
            ,tenpai_wait_count, tenpai_wait_count_visible
            ,is_agari, agari_ten, is_houjuu, houjuu_ten
            ,is_reach, is_naki, score_change
        FROM `tenhou_warehouse.fct_tenpai_stats`
        WHERE is_me
    """)


def load_hand_states_by_turn():
    """巡目別のシャンテン数データ（自分のみ）。dbt int_hand_states_turnを参照。"""
    return query_df("""
        SELECT
            ht.game_id
            ,ht.round_index
            ,ht.action_index
            ,ht.shanten
            ,ht.is_tenpai
            ,ht.action_type
            ,ht.turn
        FROM `tenhou_staging.int_hand_states_turn` AS ht
        INNER JOIN `tenhou_warehouse.fct_games` AS g
            ON ht.game_id = g.game_id AND ht.player = g.seat
        WHERE g.is_me
        ORDER BY ht.game_id, ht.round_index, ht.action_index
    """)


def load_yaku_detail():
    return query_df("""
        SELECT rps.game_id, rps.round_index, rps.round_number,
               rps.is_dealer, rps.rank_at_start, rps.is_naki, rps.agari_yaku,
               rps.agari_ten, rps.agari_han
        FROM `tenhou_warehouse.fct_round_player_stats` AS rps
        WHERE rps.is_me AND rps.is_agari AND rps.agari_yaku IS NOT NULL
    """)


# ==============================
# 相関分析用スタッツ集計
# ==============================


def build_correlation_stats(
    rounds: pd.DataFrame,
    games: pd.DataFrame,
    unit: str = "対局別",
) -> pd.DataFrame:
    """相関分析用にスタッツを集約する。

    unit: "対局別" / "日別" / "月別" / "年別"
    """
    if rounds.empty:
        return pd.DataFrame()

    r = rounds.copy()
    r["_date"] = pd.to_datetime(r["game_id"].str[:8], format="%Y%m%d")

    if unit == "対局別":
        group_col = "game_id"
    elif unit == "日別":
        r["_period"] = r["_date"].dt.strftime("%Y-%m-%d")
        group_col = "_period"
    elif unit == "月別":
        r["_period"] = r["_date"].dt.strftime("%Y-%m")
        group_col = "_period"
    else:  # 年別
        r["_period"] = r["_date"].dt.strftime("%Y")
        group_col = "_period"

    g = r.groupby(group_col).agg(
        num_rounds=("round_index", "size"),
        agari_rate=("is_agari", "mean"),
        houjuu_rate=("is_houjuu", "mean"),
        reach_rate=("is_reach", "mean"),
        first_reach_rate=("is_first_reach", "mean"),
        naki_rate=("is_naki", "mean"),
        hi_tsumo_rate=("is_hi_tsumo", "mean"),
        avg_score_change=("score_change", "mean"),
    )
    agari = r[r["is_agari"]].groupby(group_col)["agari_ten"].mean()
    houjuu = r[r["is_houjuu"]].groupby(group_col)["houjuu_ten"].mean()
    g["avg_agari_ten"] = agari
    g["avg_houjuu_ten"] = houjuu

    # リーチ時アガリ率
    reach_r = r[r["is_reach"]]
    if not reach_r.empty:
        reach_agari = reach_r.groupby(group_col).agg(
            _reach_n=("is_agari", "size"),
            _reach_agari_n=("is_agari", "sum"),
        )
        reach_agari["reach_agari_rate"] = (
            reach_agari["_reach_agari_n"] / reach_agari["_reach_n"] * 100
        )
        g["reach_agari_rate"] = reach_agari["reach_agari_rate"]

    # 流局率
    g["ryuukyoku_rate"] = r.groupby(group_col)["result_type"].apply(
        lambda x: (x == "ryuukyoku").mean() * 100
    )

    rate_cols = [
        "agari_rate",
        "houjuu_rate",
        "reach_rate",
        "first_reach_rate",
        "naki_rate",
        "hi_tsumo_rate",
    ]
    for col in rate_cols:
        g[col] = g[col] * 100

    # 効率指標
    g["attack_efficiency"] = g["agari_rate"] / 100 * g["avg_agari_ten"].fillna(0)
    g["defense_efficiency"] = g["houjuu_rate"] / 100 * g["avg_houjuu_ten"].fillna(0)
    g["total_efficiency"] = g["attack_efficiency"] - g["defense_efficiency"]

    # 順位情報（対局別のみ直接join、期間別はgamesから集約）
    if not games.empty and "final_rank" in games.columns:
        gm = games.copy()
        if unit == "対局別":
            rank_info = gm.set_index("game_id")[["final_rank", "final_point"]]
            g = g.join(rank_info, how="left")
            # 対局別ではトップ率/ラス率は0or100なので意味がないが、
            # 整合性のためカラムを追加
            g["top_rate"] = (g["final_rank"] == 1).astype(float) * 100
            g["last_rate"] = (g["final_rank"] == 4).astype(float) * 100
        else:
            gm["_date"] = pd.to_datetime(gm["game_date_jst"])
            if unit == "日別":
                gm["_period"] = gm["_date"].dt.strftime("%Y-%m-%d")
            elif unit == "月別":
                gm["_period"] = gm["_date"].dt.strftime("%Y-%m")
            else:
                gm["_period"] = gm["_date"].dt.strftime("%Y")
            rank_agg = gm.groupby("_period").agg(
                final_rank=("final_rank", "mean"),
                final_point=("final_point", "sum"),
                top_rate=("final_rank", lambda x: (x == 1).mean() * 100),
                last_rate=("final_rank", lambda x: (x == 4).mean() * 100),
            )
            g = g.join(rank_agg, how="left")

    return g.reset_index()


# ==============================
# スタッツ計算
# ==============================


def _yaku_rate(df: pd.DataFrame, yaku_name: str, agari_n: int) -> float:
    """アガリ中の特定役の出現率（%）。"""
    if agari_n == 0:
        return 0.0
    agari = df[df["is_agari"]]
    has_yaku = agari["agari_yaku"].fillna("").str.contains(yaku_name).sum()
    return has_yaku / agari_n * 100


def _multi_yaku_rate(df: pd.DataFrame, yaku_names: list[str], agari_n: int) -> float:
    """アガリ中の複数役同時出現率（%）。"""
    if agari_n == 0:
        return 0.0
    agari = df[df["is_agari"]]
    yaku = agari["agari_yaku"].fillna("")
    mask = yaku.str.contains(yaku_names[0])
    for name in yaku_names[1:]:
        mask = mask & yaku.str.contains(name)
    return mask.sum() / agari_n * 100


def _some_yaku_rate(df: pd.DataFrame, yaku_names: list[str], agari_n: int) -> float:
    """アガリ中のいずれかの役の出現率（%）。"""
    if agari_n == 0:
        return 0.0
    agari = df[df["is_agari"]]
    yaku = agari["agari_yaku"].fillna("")
    mask = yaku.str.contains(yaku_names[0])
    for name in yaku_names[1:]:
        mask = mask | yaku.str.contains(name)
    return mask.sum() / agari_n * 100


def calc_stats(df: pd.DataFrame) -> dict | None:
    if df.empty:
        return None
    n = len(df)
    agari_n = int(df["is_agari"].sum())
    houjuu_n = int(df["is_houjuu"].sum())
    reach_n = int(df["is_reach"].sum())
    naki_n = int(df["is_naki"].sum())
    return {
        "total_rounds": n,
        "agari_count": agari_n,
        "houjuu_count": houjuu_n,
        "reach_count": reach_n,
        "naki_count": naki_n,
        "avg_score_change": df["score_change"].mean(),
        "agari_rate": agari_n / n * 100,
        "avg_agari_ten": df.loc[df["is_agari"], "agari_ten"].mean() if agari_n else 0,
        "avg_naki_agari_ten": df.loc[df["is_naki"] & df["is_agari"], "agari_ten"].mean()
        if (df["is_naki"] & df["is_agari"]).any()
        else 0,
        "avg_agari_turn": df.loc[df["is_agari"], "agari_turn"].mean() if agari_n else 0,
        "houjuu_rate": houjuu_n / n * 100,
        "avg_houjuu_ten": df.loc[df["is_houjuu"], "houjuu_ten"].mean()
        if houjuu_n
        else 0,
        "reach_rate": reach_n / n * 100,
        "first_reach_rate": df["is_first_reach"].sum() / n * 100,
        "reach_agari_count": int((df["is_reach"] & df["is_agari"]).sum()),
        "reach_agari_rate": (df["is_reach"] & df["is_agari"]).sum() / reach_n * 100
        if reach_n
        else 0,
        "naki_rate": naki_n / n * 100,
        "avg_dora_count": df.loc[df["is_agari"], "dora_count"].fillna(0).mean()
        if agari_n
        else 0,
        "avg_ryuukyoku_score_change": df.loc[
            df["result_type"] == "ryuukyoku", "score_change"
        ].mean()
        if (df["result_type"] == "ryuukyoku").any()
        else 0,
        "hi_tsumo_rate": df["is_hi_tsumo"].sum() / n * 100,
        "avg_hi_tsumo_ten": df.loc[df["is_hi_tsumo"], "hi_tsumo_ten"].mean()
        if df["is_hi_tsumo"].any()
        else 0,
        # ロン/ツモ比率
        "tsumo_count": int(df["is_tsumo"].sum()) if "is_tsumo" in df.columns else 0,
        "ron_count": int((df["is_agari"] & ~df["is_tsumo"].fillna(False)).sum())
        if "is_tsumo" in df.columns
        else agari_n,
        # 効率指標
        "attack_efficiency": (agari_n / n)
        * (df.loc[df["is_agari"], "agari_ten"].mean() if agari_n else 0),
        "defense_efficiency": (houjuu_n / n)
        * (df.loc[df["is_houjuu"], "houjuu_ten"].mean() if houjuu_n else 0),
        # 手役率（アガリ中の割合）
        "pinfu_rate": _yaku_rate(df, "平和", agari_n),
        "tanyao_rate": _yaku_rate(df, "断么九", agari_n),
        "tanpin_rate": _multi_yaku_rate(df, ["断么九", "平和"], agari_n),
        "chiitoi_rate": _yaku_rate(df, "七対子", agari_n),
        "some_rate": _some_yaku_rate(df, ["混一色", "清一色"], agari_n),
        "toitoi_rate": _yaku_rate(df, "対々和", agari_n),
        # 副露和了率（副露した局でアガった割合）
        "naki_agari_rate": (df["is_naki"] & df["is_agari"]).sum() / naki_n * 100
        if naki_n
        else 0,
        # リーチ後放銃率
        "reach_houjuu_rate": (df["is_reach"] & df["is_houjuu"]).sum() / reach_n * 100
        if reach_n
        else 0,
        # 親連チャン率（is_dealerかつis_renchanの割合）
        "dealer_renchan_rate": df.loc[df["is_dealer"], "is_renchan"].mean() * 100
        if "is_renchan" in df.columns and df["is_dealer"].any()
        else 0,
        # シャンテン戻し率
        "shanten_modori_rate": df["shanten_modori_count"].sum()
        / df["shanten_modori_total"].sum()
        * 100
        if "shanten_modori_total" in df.columns and df["shanten_modori_total"].sum() > 0
        else 0,
        # 遠鳴き率
        "toonaki_rate": df["toonaki_count"].sum() / df["toonaki_total"].sum() * 100
        if "toonaki_total" in df.columns and df["toonaki_total"].sum() > 0
        else 0,
    }


def calc_game_stats(games: pd.DataFrame) -> dict | None:
    if games.empty:
        return None
    n = len(games)
    return {
        "total_games": n,
        "avg_rank": games["final_rank"].mean(),
        "total_point": games["final_point"].sum(),
        "avg_point": games["final_point"].mean(),
        "top_count": int((games["final_rank"] == 1).sum()),
        "top_rate": (games["final_rank"] == 1).mean() * 100,
        "rentai_count": int((games["final_rank"] <= 2).sum()),
        "rentai_rate": (games["final_rank"] <= 2).mean() * 100,
        "last_count": int((games["final_rank"] == 4).sum()),
        "last_rate": (games["final_rank"] == 4).mean() * 100,
        "rank_counts": games["final_rank"].value_counts().sort_index().to_dict(),
    }


def stats_to_row(label: str, s: dict, gs: dict | None = None) -> dict:
    row = {"": label, "局数": s["total_rounds"]}
    if gs:
        row["対局数"] = gs["total_games"]
        row["合計pt"] = f"{gs['total_point']:+.1f}"
        row["平均pt"] = f"{gs['avg_point']:+.1f}"
        row["平均順位"] = f"{gs['avg_rank']:.2f}"
        row["トップ率"] = f"{gs['top_rate']:.2f}%"
        row["トップ回数"] = gs["top_count"]
        row["連対率"] = f"{gs['rentai_rate']:.2f}%"
        row["連対回数"] = gs["rentai_count"]
        row["ラス率"] = f"{gs['last_rate']:.2f}%"
        row["ラス回数"] = gs["last_count"]
    row["アガリ率"] = f"{s['agari_rate']:.2f}%"
    row["アガリ回数"] = s["agari_count"]
    row["アガリ打点"] = f"{int(s['avg_agari_ten']):,}"
    row["放銃率"] = f"{s['houjuu_rate']:.2f}%"
    row["放銃回数"] = s["houjuu_count"]
    row["放銃打点"] = f"{int(s['avg_houjuu_ten']):,}"
    row["リーチ率"] = f"{s['reach_rate']:.2f}%"
    row["リーチ回数"] = s["reach_count"]
    row["リーチ時アガリ率"] = f"{s['reach_agari_rate']:.2f}%"
    row["リーチ時アガリ回数"] = s["reach_agari_count"]
    row["副露率"] = f"{s['naki_rate']:.2f}%"
    row["副露回数"] = s["naki_count"]
    row["被ツモ率"] = f"{s['hi_tsumo_rate']:.2f}%"
    row["局収支"] = f"{s['avg_score_change']:+.1f}"
    row["攻撃効率"] = f"{s['attack_efficiency']:.2f}"
    row["守備効率"] = f"{s['defense_efficiency']:.2f}"
    row["総合効率"] = f"{s['attack_efficiency'] - s['defense_efficiency']:+.2f}"
    row["ピンフ率"] = f"{s['pinfu_rate']:.2f}%"
    row["タンヤオ率"] = f"{s['tanyao_rate']:.2f}%"
    row["タンピン率"] = f"{s['tanpin_rate']:.2f}%"
    row["チートイ率"] = f"{s['chiitoi_rate']:.2f}%"
    row["染め率"] = f"{s['some_rate']:.2f}%"
    row["トイトイ率"] = f"{s['toitoi_rate']:.2f}%"
    row["副露和了率"] = f"{s['naki_agari_rate']:.2f}%"
    row["リーチ後放銃率"] = f"{s['reach_houjuu_rate']:.2f}%"
    row["親連チャン率"] = f"{s['dealer_renchan_rate']:.2f}%"
    row["シャンテン戻し率"] = f"{s['shanten_modori_rate']:.2f}%"
    row["遠鳴き率"] = f"{s['toonaki_rate']:.2f}%"
    return row


def calc_tenpai_group_stats(
    df: pd.DataFrame,
    group_col: str,
    label_col: str | None = None,
    label_suffix: str = "",
    count_label: str = "テンパイ回数",
    extra_fn: callable | None = None,
) -> list[dict]:
    """DataFrameをgroup_colでグループ化し、共通指標を計算。

    is_agari, is_houjuu, agari_ten, score_change を使って集計する。
    extra_fn(subset, n) を渡すと追加カラムのdictを返せる。
    """
    rows = []
    for val in sorted(df[group_col].unique()):
        subset = df[df[group_col] == val]
        if subset.empty:
            continue
        n = len(subset)
        agari_s = subset[subset["is_agari"]]
        houjuu_s = subset[subset["is_houjuu"]]
        row: dict = {}
        col_label = label_col or group_col
        row[col_label] = f"{int(val)}{label_suffix}" if label_suffix else str(val)
        row[count_label] = n
        # 追加カラム（ラベルと回数の直後に挿入）
        if extra_fn:
            row.update(extra_fn(subset, n))
        row["アガリ率"] = f"{len(agari_s) / n * 100:.2f}%"
        row["アガリ回数"] = len(agari_s)
        row["アガリ打点"] = (
            f"{int(agari_s['agari_ten'].mean()):,}" if not agari_s.empty else "-"
        )
        row["放銃率"] = f"{len(houjuu_s) / n * 100:.2f}%"
        row["放銃回数"] = len(houjuu_s)
        row["局収支"] = f"{subset['score_change'].mean():+.1f}"
        rows.append(row)
    return rows


def process_yaku_data(
    yaku_detail: pd.DataFrame, filtered_rounds: pd.DataFrame
) -> pd.DataFrame:
    """役名×翻数で集計。"""
    if filtered_rounds.empty or yaku_detail.empty:
        return pd.DataFrame()
    filtered = yaku_detail.merge(
        filtered_rounds[["game_id", "round_index"]].drop_duplicates(),
        on=["game_id", "round_index"],
        how="inner",
    )
    if filtered.empty:
        return pd.DataFrame()

    rows = []
    for _, r in filtered.iterrows():
        for entry in str(r["agari_yaku"]).split(","):
            parts = entry.rsplit(":", 1)
            if len(parts) != 2:
                continue
            name_raw, han_str = parts[0], parts[1]
            if name_raw in ("ドラ", "裏ドラ", "赤ドラ"):
                continue
            for prefix in ("場風 ", "自風 ", "役牌 "):
                if name_raw.startswith(prefix):
                    name_raw = name_raw[len(prefix) :]
                    break
            rows.append(
                {
                    "yaku_name": name_raw,
                    "han": int(han_str),
                    "agari_ten": r.get("agari_ten", 0),
                }
            )

    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    return (
        df.groupby(["yaku_name", "han"])
        .agg(
            count=("agari_ten", "size"),
            avg_ten=("agari_ten", "mean"),
        )
        .reset_index()
        .sort_values("count", ascending=False)
    )


def grouped_stats_table(
    df: pd.DataFrame, group_col: str, games: pd.DataFrame | None = None, label_fn=None
) -> pd.DataFrame:
    rows = []
    for val in sorted(df[group_col].unique()):
        subset = df[df[group_col] == val]
        s = calc_stats(subset)
        if not s:
            continue
        label = label_fn(val) if label_fn else str(val)
        gs = None
        if games is not None:
            if group_col in games.columns:
                gs = calc_game_stats(games[games[group_col] == val])
            else:
                game_ids = subset["game_id"].unique()
                gs = calc_game_stats(games[games["game_id"].isin(game_ids)])
        rows.append(stats_to_row(label, s, gs))
    return pd.DataFrame(rows)


def build_trend_table(
    rounds: pd.DataFrame, games: pd.DataFrame, period: str
) -> pd.DataFrame | None:
    """期間別のスタッツ一覧テーブル。"""
    rounds = rounds.copy()
    rounds["date"] = pd.to_datetime(rounds["game_id"].str[:8], format="%Y%m%d")
    fmt = {"日別": "%m/%d", "月別": "%Y-%m", "年別": "%Y"}[period]
    rounds["period"] = rounds["date"].dt.strftime(fmt)

    games = games.copy()
    if "game_date_jst" in games.columns:
        games["date"] = pd.to_datetime(games["game_date_jst"])
        games["period"] = games["date"].dt.strftime(fmt)

    rows = []
    for p in sorted(rounds["period"].unique()):
        s = calc_stats(rounds[rounds["period"] == p])
        if not s:
            continue
        gs = (
            calc_game_stats(games[games["period"] == p])
            if "period" in games.columns
            else None
        )
        rows.append(stats_to_row(p, s, gs))
    return pd.DataFrame(rows) if rows else None
