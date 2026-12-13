"""天鳳成績ダッシュボード - メインレイアウト。"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from charts import (
    CORRELATION_METRICS,
    grouped_bar_chart,
    render_agari_context_table,
    render_agari_type_chart,
    render_correlation_heatmap,
    render_cross_analysis_heatmap,
    render_cumulative_point_chart,
    render_dan_chart,
    render_han_distribution,
    render_houjuu_type_chart,
    render_kpi_metrics,
    render_opponents_situation_chart,
    render_outcome_waterfall,
    render_radar_chart,
    render_rank_distribution,
    render_rate_chart,
    render_round_score_bar,
    render_scatter_with_trend,
    render_score_donut,
    render_trend_chart,
)
from config import (
    AGARI_DONUT_COLORS,
    COLORS,
    HOUJUU_DONUT_COLORS,
    RANK_COLORS,
    WIND_COLORS,
    round_label,
)
from data import (
    build_correlation_stats,
    build_trend_table,
    calc_game_stats,
    calc_stats,
    calc_tenpai_group_stats,
    grouped_stats_table,
    load_all_round_player_stats,
    load_benchmark_stats,
    load_game_results,
    load_hand_states_by_turn,
    load_hand_states_with_result,
    load_round_player_stats,
    load_tenpai_stats,
    load_yaku_detail,
    process_yaku_data,
)

SEAT_LABELS = {0: "東家(起家)", 1: "南家", 2: "西家", 3: "北家"}


def main():
    st.set_page_config(page_title="天鳳成績ダッシュボード", layout="wide")
    st.title("天鳳成績ダッシュボード")

    rounds_raw = load_round_player_stats()
    all_rounds = load_all_round_player_stats()
    games = load_game_results()
    yaku_detail = load_yaku_detail()
    tenpai_data = load_tenpai_stats()
    hand_states = load_hand_states_by_turn()
    hand_states_result = load_hand_states_with_result()
    benchmark = load_benchmark_stats()

    if rounds_raw.empty:
        st.warning("データがありません。mjlogファイルをロードしてください。")
        return

    # 日付カラムを事前追加
    rounds_raw = rounds_raw.copy()
    rounds_raw["_date"] = pd.to_datetime(rounds_raw["game_date"])
    games = games.copy()
    if "game_date_jst" in games.columns:
        games["_date"] = pd.to_datetime(games["game_date_jst"])
    else:
        games["_date"] = pd.to_datetime(games["game_date_jst"])

    # ===== サイドバー =====
    st.sidebar.header("フィルタ")

    # 期間切り替え
    today = rounds_raw["_date"].max().date()
    period_options = ["ALL", "今日", "今週", "今月", "今年", "直近7日", "直近30日"]
    selected_period = st.sidebar.radio("期間", period_options, horizontal=False)

    def _filter_by_period(df, date_col, period, ref_date):
        """期間でフィルタし、(当期df, 前期df)を返す。"""
        if period == "ALL":
            return df, pd.DataFrame()
        elif period == "今日":
            cur = df[df[date_col].dt.date == ref_date]
            prev_date = ref_date - pd.Timedelta(days=1)
            prev = df[df[date_col].dt.date == prev_date]
        elif period == "今週":
            week_start = ref_date - pd.Timedelta(days=ref_date.weekday())
            cur = df[df[date_col].dt.date >= week_start]
            prev_start = week_start - pd.Timedelta(days=7)
            prev = df[
                (df[date_col].dt.date >= prev_start)
                & (df[date_col].dt.date < week_start)
            ]
        elif period == "今月":
            cur = df[df[date_col].dt.to_period("M") == pd.Period(ref_date, "M")]
            prev_month = pd.Period(ref_date, "M") - 1
            prev = df[df[date_col].dt.to_period("M") == prev_month]
        elif period == "今年":
            cur = df[df[date_col].dt.year == ref_date.year]
            prev = df[df[date_col].dt.year == ref_date.year - 1]
        elif period == "直近7日":
            start = ref_date - pd.Timedelta(days=6)
            cur = df[df[date_col].dt.date >= start]
            prev_start = start - pd.Timedelta(days=7)
            prev = df[
                (df[date_col].dt.date >= prev_start) & (df[date_col].dt.date < start)
            ]
        elif period == "直近30日":
            start = ref_date - pd.Timedelta(days=29)
            cur = df[df[date_col].dt.date >= start]
            prev_start = start - pd.Timedelta(days=30)
            prev = df[
                (df[date_col].dt.date >= prev_start) & (df[date_col].dt.date < start)
            ]
        else:
            return df, pd.DataFrame()
        return cur, prev

    rounds, prev_rounds = _filter_by_period(rounds_raw, "_date", selected_period, today)
    filtered_games, prev_games = _filter_by_period(
        games, "_date", selected_period, today
    )

    # 卓フィルタ
    if "lobby" in rounds.columns:
        lobbies = sorted(rounds_raw["lobby"].dropna().unique())
        if len(lobbies) > 1:
            selected_lobby = st.sidebar.multiselect(
                "卓", options=lobbies, default=lobbies
            )
            rounds = rounds[rounds["lobby"].isin(selected_lobby)]
            filtered_games = (
                filtered_games[filtered_games["lobby"].isin(selected_lobby)]
                if "lobby" in filtered_games.columns
                else filtered_games
            )
            prev_rounds = (
                prev_rounds[prev_rounds["lobby"].isin(selected_lobby)]
                if not prev_rounds.empty and "lobby" in prev_rounds.columns
                else prev_rounds
            )
            prev_games = (
                prev_games[prev_games["lobby"].isin(selected_lobby)]
                if not prev_games.empty and "lobby" in prev_games.columns
                else prev_games
            )

    if rounds.empty:
        st.warning("選択した期間にデータがありません。")
        return

    stats = calc_stats(rounds)
    game_stats = calc_game_stats(filtered_games)

    # 前回同比
    prev_stats = calc_stats(prev_rounds) if not prev_rounds.empty else None
    prev_game_stats = calc_game_stats(prev_games) if not prev_games.empty else None

    # サイドバー情報
    period_label = selected_period if selected_period != "ALL" else "全期間"
    st.sidebar.metric(
        "対象", f"{game_stats['total_games']}戦 / {stats['total_rounds']}局"
    )
    if prev_stats:
        st.sidebar.caption(
            f"比較: {period_label}の前回同期間 ({prev_stats['total_rounds']}局)"
        )

    # ===== KPI =====
    render_kpi_metrics(stats, game_stats, prev_stats, prev_game_stats)

    # ===== タブ =====
    (
        tab_overview,
        tab_context,
        tab_yaku,
        tab_shanten,
        tab_correlation,
        tab_trend,
        tab_wind,
        tab_dealer,
        tab_seat,
        tab_round,
        tab_rank,
        tab_naki,
        tab_history,
    ) = st.tabs(
        [
            "総合",
            "状況別分析",
            "手役分析",
            "シャンテン分析",
            "相関分析",
            "推移",
            "東場/南場",
            "親/子",
            "起家別",
            "局別",
            "順位状況別",
            "副露回数別",
            "対局履歴",
        ]
    )

    # --- 総合タブ ---
    with tab_overview:
        col_rank_dist, col_radar = st.columns([1, 1])
        with col_rank_dist:
            st.subheader("順位分布")
            render_rank_distribution(game_stats)
        with col_radar:
            st.subheader("スタッツレーダー")
            st.plotly_chart(
                render_radar_chart(stats, all_rounds), use_container_width=True
            )

        st.divider()

        # 詳細スタッツ
        c1, c2, c3 = st.columns(3)
        with c1:
            st.subheader("攻撃")
            st.metric("アガリ打点", f"{int(stats['avg_agari_ten']):,}")
            st.metric("副露アガリ打点", f"{int(stats['avg_naki_agari_ten']):,}")
            st.metric("アガリ巡目", f"{stats['avg_agari_turn']:.1f}")
            st.metric("平均ドラ", f"{stats['avg_dora_count']:.2f}")
            tsumo_n = stats["tsumo_count"]
            ron_n = stats["ron_count"]
            agari_total = tsumo_n + ron_n
            if agari_total > 0:
                st.metric(
                    "ツモ/ロン比率",
                    f"{tsumo_n}:{ron_n}",
                    delta=f"ツモ率 {tsumo_n / agari_total * 100:.1f}%",
                    delta_color="off",
                )
        with c2:
            st.subheader("守備")
            st.metric("放銃打点", f"{int(stats['avg_houjuu_ten']):,}")
            st.metric("被ツモ率", f"{stats['hi_tsumo_rate']:.2f}%")
            st.metric("被ツモ打点", f"{int(stats['avg_hi_tsumo_ten']):,}")
        with c3:
            st.subheader("その他")
            st.metric("先制リーチ率", f"{stats['first_reach_rate']:.2f}%")
            st.metric("流局平得", f"{stats['avg_ryuukyoku_score_change']:+.1f}")
            st.metric("局収支", f"{stats['avg_score_change']:+.1f}")

        st.divider()

        # 詳細指標
        st.subheader("詳細指標")
        d1, d2, d3 = st.columns(3)
        d1.metric("副露和了率", f"{stats['naki_agari_rate']:.2f}%")
        d1.metric("リーチ後放銃率", f"{stats['reach_houjuu_rate']:.2f}%")
        d2.metric("親連チャン率", f"{stats['dealer_renchan_rate']:.2f}%")
        d2.metric("シャンテン戻し率", f"{stats['shanten_modori_rate']:.2f}%")
        d3.metric("遠鳴き率", f"{stats['toonaki_rate']:.2f}%")

        st.divider()

        # ベンチマーク比較
        st.subheader("同帯プレイヤーとの比較")
        if not benchmark.empty and game_stats:
            # 自分の現在Rate帯を算出
            my_rate = (
                filtered_games["rate"].iloc[-1]
                if "rate" in filtered_games.columns and not filtered_games.empty
                else None
            )
            my_lobby = (
                rounds["lobby"].mode().iloc[0]
                if "lobby" in rounds.columns and not rounds["lobby"].mode().empty
                else None
            )

            bench_axis = st.radio(
                "比較軸",
                ["Rate帯（50刻み）", "段位帯"],
                horizontal=True,
                key="bench_axis",
            )

            if bench_axis == "Rate帯（50刻み）":
                bench_col = "rate_band"
                bench_filtered = (
                    benchmark[benchmark["lobby"] == my_lobby] if my_lobby else benchmark
                )
                if my_rate is not None:
                    my_band = int(my_rate // 50 * 50)
                    st.caption(
                        f"あなたのRate帯: R{my_band}~{my_band + 49}（{my_lobby}）"
                    )
                else:
                    my_band = None
            else:
                bench_col = "dan_band"
                bench_filtered = (
                    benchmark[benchmark["lobby"] == my_lobby] if my_lobby else benchmark
                )
                my_band = None

            if not bench_filtered.empty:
                bench_metrics = {
                    "agari_rate": ("アガリ率", f"{stats['agari_rate']:.2f}%", "%"),
                    "avg_agari_ten": (
                        "アガリ打点",
                        f"{int(stats['avg_agari_ten']):,}",
                        "",
                    ),
                    "houjuu_rate": ("放銃率", f"{stats['houjuu_rate']:.2f}%", "%"),
                    "avg_houjuu_ten": (
                        "放銃打点",
                        f"{int(stats['avg_houjuu_ten']):,}",
                        "",
                    ),
                    "reach_rate": ("リーチ率", f"{stats['reach_rate']:.2f}%", "%"),
                    "naki_rate": ("副露率", f"{stats['naki_rate']:.2f}%", "%"),
                    "attack_efficiency": (
                        "攻撃効率",
                        f"{stats['attack_efficiency']:.2f}",
                        "",
                    ),
                    "defense_efficiency": (
                        "守備効率",
                        f"{stats['defense_efficiency']:.2f}",
                        "",
                    ),
                }

                # 帯別の集計（同一帯のベンチマーク行を平均）
                bench_agg = (
                    bench_filtered.groupby(bench_col)
                    .agg(
                        total_rounds=("total_rounds", "sum"),
                        num_players=("num_players", "sum"),
                        **{
                            k: (
                                k,
                                lambda x, col=k: (
                                    (
                                        x * bench_filtered.loc[x.index, "total_rounds"]
                                    ).sum()
                                    / bench_filtered.loc[x.index, "total_rounds"].sum()
                                    if bench_filtered.loc[x.index, "total_rounds"].sum()
                                    > 0
                                    else 0
                                ),
                            )
                            for k in bench_metrics
                        },
                    )
                    .reset_index()
                )

                # テーブル表示
                rows = []
                for _, brow in bench_agg.sort_values(bench_col).iterrows():
                    if bench_col == "rate_band":
                        band_val = int(brow[bench_col])
                        band_label = f"R{band_val}~{band_val + 49}"
                    else:
                        band_label = brow[bench_col]
                    row = {
                        "帯": band_label,
                        "人数": int(brow["num_players"]),
                        "局数": int(brow["total_rounds"]),
                    }
                    for k, (label, _, suffix) in bench_metrics.items():
                        val = brow[k]
                        if suffix == "%":
                            row[label] = f"{val:.2f}%"
                        elif k in ("avg_agari_ten", "avg_houjuu_ten"):
                            row[label] = f"{int(val):,}" if pd.notna(val) else "-"
                        else:
                            row[label] = f"{val:.2f}"
                    rows.append(row)

                # 自分の行を追加
                my_row = {"帯": "自分", "人数": 1, "局数": stats["total_rounds"]}
                for k, (label, my_val, _) in bench_metrics.items():
                    my_row[label] = my_val
                rows.append(my_row)

                st.dataframe(
                    pd.DataFrame(rows), use_container_width=True, hide_index=True
                )

        st.divider()

        # 打点分布セクション（独立した1行）
        st.subheader("打点分布")
        dist_col1, _dist_col2, _dist_col3 = st.columns([1, 1, 1])
        with dist_col1:
            dealer_filter = st.radio(
                "親/子", ["全体", "親", "子"], horizontal=True, key="score_dealer"
            )
            dist_mode = st.radio(
                "表示", ["打点別", "翻数別"], horizontal=True, key="dist_mode"
            )
        r_filtered = (
            rounds
            if dealer_filter == "全体"
            else rounds[rounds["is_dealer"]]
            if dealer_filter == "親"
            else rounds[~rounds["is_dealer"]]
        )

        dist_a, dist_b = st.columns(2)
        han_colors = [
            "#C8D8E8",
            "#A8C8D8",
            "#88B8C8",
            "#68A8B8",
            "#489898",
            "#288878",
            "#187858",
            "#084838",
        ]
        with dist_a:
            if dist_mode == "打点別":
                fig = render_score_donut(
                    r_filtered[r_filtered["is_agari"]],
                    "agari_ten",
                    "アガリ打点分布",
                    AGARI_DONUT_COLORS,
                )
            else:
                fig = render_han_distribution(
                    r_filtered[r_filtered["is_agari"]],
                    "agari_han",
                    "アガリ翻数分布",
                    han_colors,
                )
            if fig:
                st.plotly_chart(fig, use_container_width=True)
        with dist_b:
            if dist_mode == "打点別":
                fig = render_score_donut(
                    r_filtered[r_filtered["is_houjuu"]],
                    "houjuu_ten",
                    "放銃打点分布",
                    HOUJUU_DONUT_COLORS,
                )
            else:
                fig = render_han_distribution(
                    r_filtered[r_filtered["is_houjuu"]],
                    "houjuu_han",
                    "放銃翻数分布",
                    HOUJUU_DONUT_COLORS,
                )
            if fig:
                st.plotly_chart(fig, use_container_width=True)

        st.divider()

        # 局別平均収支
        st.subheader("局別平均収支")
        st.plotly_chart(render_round_score_bar(rounds), use_container_width=True)

    # --- 状況別分析タブ ---
    with tab_context:
        # ウォーターフォール
        st.subheader("局結末別の収支内訳")
        fig = render_outcome_waterfall(rounds)
        if fig:
            st.plotly_chart(fig, use_container_width=True)

        st.divider()

        # アガリ種別 + 放銃種別
        col_agari_type, col_houjuu_type = st.columns(2)
        with col_agari_type:
            st.subheader("アガリ種別")
            fig = render_agari_type_chart(rounds)
            if fig:
                st.plotly_chart(fig, use_container_width=True)
            agari_data = rounds[rounds["is_agari"]].copy()
            if not agari_data.empty and "agari_type" in agari_data.columns:
                type_rows = []
                for at in ["リーチ", "ダマ", "副露"]:
                    subset = agari_data[agari_data["agari_type"] == at]
                    if subset.empty:
                        continue
                    type_rows.append(
                        {
                            "種別": at,
                            "回数": len(subset),
                            "割合": f"{len(subset) / len(agari_data) * 100:.2f}%",
                            "平均打点": f"{int(subset['agari_ten'].mean()):,}",
                            "最高打点": f"{int(subset['agari_ten'].max()):,}",
                            "平均巡目": f"{subset['agari_turn'].mean():.1f}"
                            if subset["agari_turn"].notna().any()
                            else "-",
                        }
                    )
                if type_rows:
                    st.dataframe(
                        pd.DataFrame(type_rows),
                        use_container_width=True,
                        hide_index=True,
                    )

        with col_houjuu_type:
            st.subheader("放銃種別")
            fig = render_houjuu_type_chart(rounds)
            if fig:
                st.plotly_chart(fig, use_container_width=True)
            houjuu_data = rounds[rounds["is_houjuu"]].copy()
            if not houjuu_data.empty and "houjuu_to_type" in houjuu_data.columns:
                h_rows = []
                for ht in ["リーチ", "ダマ", "副露"]:
                    subset = houjuu_data[houjuu_data["houjuu_to_type"] == ht]
                    if subset.empty:
                        continue
                    h_rows.append(
                        {
                            "放銃先": ht,
                            "回数": len(subset),
                            "割合": f"{len(subset) / len(houjuu_data) * 100:.2f}%",
                            "平均打点": f"{int(subset['houjuu_ten'].mean()):,}",
                            "最高打点": f"{int(subset['houjuu_ten'].max()):,}",
                            "平均巡目": f"{subset['houjuu_turn'].mean():.1f}"
                            if subset["houjuu_turn"].notna().any()
                            else "-",
                        }
                    )
                if h_rows:
                    st.dataframe(
                        pd.DataFrame(h_rows), use_container_width=True, hide_index=True
                    )

        st.divider()

        # 他家状況別
        st.subheader("他家状況別")
        col_opp_r, col_opp_n = st.columns(2)
        with col_opp_r:
            st.caption("他家リーチ数別")
            fig = render_opponents_situation_chart(rounds)
            if fig:
                st.plotly_chart(fig, use_container_width=True)
        with col_opp_n:
            st.caption("他家副露数別")
            fig = render_opponents_situation_chart(
                rounds, col="opponents_naki_count", label="他家副露"
            )
            if fig:
                st.plotly_chart(fig, use_container_width=True)

        st.divider()

        # クロス分析
        st.subheader("クロス分析")
        col_axis1, col_axis2, col_metric = st.columns(3)
        with col_axis1:
            row_axis = st.selectbox(
                "行軸（自分の状況）",
                [
                    "ALL",
                    "親/子",
                    "リーチ/ダマ/副露",
                    "ツモ/出アガリ",
                    "副露回数",
                ],
            )
        with col_axis2:
            col_axis = st.selectbox(
                "列軸",
                [
                    "ALL",
                    "ツモ/出アガリ",
                    "リーチ/ダマ/副露",
                    "他家リーチ数",
                    "他家副露数",
                ],
            )
        with col_metric:
            metric = st.selectbox(
                "指標",
                [
                    "アガリ率",
                    "放銃率",
                    "局収支",
                    "アガリ打点",
                ],
            )

        fig, cross_df = render_cross_analysis_heatmap(
            rounds, row_axis, col_axis, metric
        )
        if fig:
            st.plotly_chart(fig, use_container_width=True)
        if cross_df is not None:
            st.dataframe(cross_df, use_container_width=True, hide_index=True)

        st.divider()

        st.subheader("状況別スタッツ一覧")
        context_table = render_agari_context_table(rounds)
        if context_table is not None:
            st.dataframe(context_table, use_container_width=True, hide_index=True)

        st.divider()

        # 流局詳細
        st.subheader("流局詳細")
        ryuukyoku = rounds[rounds["result_type"] == "ryuukyoku"]
        if ryuukyoku.empty:
            st.info("流局データがありません。")
        else:
            ryuu_n = len(ryuukyoku)
            total_n = len(rounds)

            # 流局率と全体サマリ
            col_r1, col_r2, col_r3 = st.columns(3)
            col_r1.metric(
                "流局率",
                f"{ryuu_n / total_n * 100:.2f}%",
                delta=f"{ryuu_n}回 / {total_n}局",
                delta_color="off",
            )
            col_r2.metric("流局時収支", f"{ryuukyoku['score_change'].mean():+.1f}")

            # テンパイ/不聴の内訳（fctのis_tenpaiカラムを使用）
            tenpai_ryuu = ryuukyoku[ryuukyoku["is_tenpai"].fillna(False)]
            noten_ryuu = ryuukyoku[~ryuukyoku["is_tenpai"].fillna(False)]
            tenpai_rate = len(tenpai_ryuu) / ryuu_n * 100 if ryuu_n else 0
            col_r3.metric(
                "流局時聴牌率",
                f"{tenpai_rate:.2f}%",
                delta=f"{len(tenpai_ryuu)}回 / {ryuu_n}回",
                delta_color="off",
            )

            # 聴牌/不聴別の収支
            ryuu_rows = []
            if not tenpai_ryuu.empty:
                ryuu_rows.append(
                    {
                        "状態": "聴牌",
                        "回数": len(tenpai_ryuu),
                        "割合": f"{len(tenpai_ryuu) / ryuu_n * 100:.2f}%",
                        "平均収支": f"{tenpai_ryuu['score_change'].mean():+.1f}",
                    }
                )
            if not noten_ryuu.empty:
                ryuu_rows.append(
                    {
                        "状態": "不聴",
                        "回数": len(noten_ryuu),
                        "割合": f"{len(noten_ryuu) / ryuu_n * 100:.2f}%",
                        "平均収支": f"{noten_ryuu['score_change'].mean():+.1f}",
                    }
                )

            # 流局時の状態別（リーチ/ダマ/副露）
            for label, subset in [
                ("リーチ", ryuukyoku[ryuukyoku["is_reach"]]),
                ("ダマ", ryuukyoku[~ryuukyoku["is_reach"] & ~ryuukyoku["is_naki"]]),
                ("副露", ryuukyoku[ryuukyoku["is_naki"]]),
            ]:
                if subset.empty:
                    continue
                ryuu_rows.append(
                    {
                        "状態": label,
                        "回数": len(subset),
                        "割合": f"{len(subset) / ryuu_n * 100:.2f}%",
                        "平均収支": f"{subset['score_change'].mean():+.1f}",
                    }
                )
            if ryuu_rows:
                st.dataframe(
                    pd.DataFrame(ryuu_rows), use_container_width=True, hide_index=True
                )

    # --- 手役分析タブ ---
    with tab_yaku:
        yaku_metrics = {
            "pinfu_rate": "ピンフ率",
            "tanyao_rate": "タンヤオ率",
            "tanpin_rate": "タンピン率",
            "chiitoi_rate": "チートイ率",
            "some_rate": "染め率",
            "toitoi_rate": "トイトイ率",
            "reach_yaku_rate": "リーチ率",
            "yakuhai_rate": "役牌率",
            "ippatsu_rate": "一発率",
        }

        # フィルタ
        yaku_filter = st.radio(
            "アガリ種別",
            ["ALL", "リーチ", "ダマ", "副露"],
            horizontal=True,
            key="yaku_filter",
        )
        if yaku_filter == "リーチ":
            yaku_rounds = rounds[rounds["is_reach"]]
        elif yaku_filter == "ダマ":
            yaku_rounds = rounds[~rounds["is_reach"] & ~rounds["is_naki"]]
        elif yaku_filter == "副露":
            yaku_rounds = rounds[rounds["is_naki"]]
        else:
            yaku_rounds = rounds

        yaku_stats = calc_stats(yaku_rounds) if not yaku_rounds.empty else None

        # 全体サマリ
        st.subheader("手役構成比（アガリ中）")
        if yaku_stats:
            yaku_cols = st.columns(len(yaku_metrics))
            for col, (key, label) in zip(yaku_cols, yaku_metrics.items()):
                col.metric(label, f"{yaku_stats[key]:.2f}%")

        st.divider()

        # 日別/月別/年別の推移
        st.subheader("手役率の推移")
        yaku_period = st.radio(
            "集計単位",
            ["日別", "月別", "年別"],
            horizontal=True,
            key="yaku_period",
        )
        r_yaku = yaku_rounds.copy()
        r_yaku["_date"] = pd.to_datetime(r_yaku["game_date"])
        fmt = {"日別": "%m/%d", "月別": "%Y-%m", "年別": "%Y"}[yaku_period]
        r_yaku["_period"] = r_yaku["_date"].dt.strftime(fmt)

        yaku_trend = []
        for p in sorted(r_yaku["_period"].unique()):
            subset = r_yaku[r_yaku["_period"] == p]
            s = calc_stats(subset)
            if s:
                row = {"期間": p}
                for key, label in yaku_metrics.items():
                    row[label] = s[key]
                row["アガリ率"] = s["agari_rate"]
                row["平均打点"] = s["avg_agari_ten"]
                row["攻撃効率"] = s["attack_efficiency"]
                yaku_trend.append(row)

        if yaku_trend:
            yaku_df = pd.DataFrame(yaku_trend)
            fig = go.Figure()
            yaku_colors = [
                COLORS["primary"],
                COLORS["secondary"],
                COLORS["positive"],
                COLORS["purple"],
                COLORS["negative"],
                COLORS["brown"],
            ]
            for i, (key, label) in enumerate(yaku_metrics.items()):
                if label in yaku_df.columns:
                    fig.add_trace(
                        go.Scatter(
                            x=yaku_df["期間"],
                            y=yaku_df[label],
                            mode="lines+markers",
                            name=label,
                            line={"color": yaku_colors[i % len(yaku_colors)]},
                            marker={"size": 5},
                        )
                    )
            fig.update_layout(
                yaxis_title="%",
                height=400,
                margin={"t": 30, "b": 50},
                legend={
                    "orientation": "h",
                    "yanchor": "bottom",
                    "y": 1.02,
                    "xanchor": "right",
                    "x": 1,
                },
            )
            st.plotly_chart(fig, use_container_width=True)

            # テーブル
            st.divider()
            st.subheader(f"手役率一覧（{yaku_period}）")
            yaku_table_filter = st.radio(
                "アガリ種別",
                ["ALL", "リーチ", "ダマ", "副露"],
                horizontal=True,
                key="yaku_table_filter",
            )
            if yaku_table_filter == "ALL":
                r_yaku_tbl = r_yaku
            elif yaku_table_filter == "リーチ":
                r_yaku_tbl = r_yaku[r_yaku["is_reach"]]
            elif yaku_table_filter == "ダマ":
                r_yaku_tbl = r_yaku[~r_yaku["is_reach"] & ~r_yaku["is_naki"]]
            else:
                r_yaku_tbl = r_yaku[r_yaku["is_naki"]]

            tbl_rows = []
            for p in sorted(r_yaku_tbl["_period"].unique()):
                subset = r_yaku_tbl[r_yaku_tbl["_period"] == p]
                s = calc_stats(subset)
                if s:
                    row = {"期間": p}
                    for key, label in yaku_metrics.items():
                        row[label] = f"{s[key]:.2f}%"
                    row["アガリ率"] = f"{s['agari_rate']:.2f}%"
                    row["平均打点"] = (
                        f"{int(s['avg_agari_ten']):,}"
                        if s["avg_agari_ten"] > 0
                        else "-"
                    )
                    row["攻撃効率"] = f"{s['attack_efficiency']:.2f}"
                    tbl_rows.append(row)
            if tbl_rows:
                st.dataframe(
                    pd.DataFrame(tbl_rows),
                    use_container_width=True,
                    hide_index=True,
                )

        st.divider()

        # 既存の役別アガリ（総合タブから移動検討だが、まずは両方に置く）
        st.subheader("役別アガリ詳細")
        yaku_dealer = st.radio(
            "親/子", ["全体", "親", "子"], horizontal=True, key="yaku_tab_dealer"
        )
        r_yd = (
            rounds
            if yaku_dealer == "全体"
            else rounds[rounds["is_dealer"]]
            if yaku_dealer == "親"
            else rounds[~rounds["is_dealer"]]
        )
        yaku_processed = process_yaku_data(yaku_detail, r_yd)
        total_agari = int(r_yd["is_agari"].sum())
        if not yaku_processed.empty:
            yd = yaku_processed.copy()
            yd["役名"] = yd.apply(
                lambda r: f"{r['yaku_name']}({int(r['han'])}翻)", axis=1
            )
            yd["％"] = (
                (yd["count"] / total_agari * 100).round(2) if total_agari > 0 else 0
            )
            yd["平均打点"] = yd["avg_ten"].apply(
                lambda x: f"{int(x):,}" if pd.notna(x) else "-"
            )
            yd = yd.rename(columns={"count": "回数"})
            st.dataframe(
                yd[["役名", "回数", "％", "平均打点"]],
                use_container_width=True,
                hide_index=True,
            )

    # --- シャンテン分析タブ ---
    with tab_shanten:
        # フィルタ済みgame_idでテンパイデータ・手牌データを絞り込み
        filtered_game_ids = rounds["game_id"].unique()
        tenpai_filtered = tenpai_data[tenpai_data["game_id"].isin(filtered_game_ids)]
        hand_states_filtered = (
            hand_states[hand_states["game_id"].isin(filtered_game_ids)]
            if not hand_states.empty
            else hand_states
        )

        if tenpai_filtered.empty:
            st.info("テンパイデータがありません。")
        else:
            # 配牌シャンテン分布
            st.subheader("配牌シャンテン数分布")
            sh_counts = tenpai_filtered["haipai_shanten"].value_counts().sort_index()
            fig = go.Figure(
                data=[
                    go.Bar(
                        x=[f"{int(s)}シャンテン" for s in sh_counts.index],
                        y=sh_counts.values,
                        marker_color=COLORS["primary"],
                        text=[f"{v}局" for v in sh_counts.values],
                        textposition="auto",
                    )
                ]
            )
            fig.update_layout(yaxis_title="局数", height=350, margin={"t": 30, "b": 50})
            st.plotly_chart(fig, use_container_width=True)

            st.divider()

            # 配牌シャンテン別スタッツ
            st.subheader("配牌シャンテン別スタッツ")

            def _haipai_extra(subset, n):
                tenpai_s = subset[subset["reached_tenpai"]]
                reach_s = subset[subset["is_reach"]]
                reach_agari_s = subset[subset["is_reach"] & subset["is_agari"]]
                return {
                    "テンパイ率": f"{len(tenpai_s) / n * 100:.2f}%",
                    "テンパイ回数": len(tenpai_s),
                    "リーチ率": f"{len(reach_s) / n * 100:.2f}%",
                    "リーチ時アガリ率": f"{len(reach_agari_s) / len(reach_s) * 100:.2f}%"
                    if len(reach_s) > 0
                    else "-",
                    "リーチ時アガリ回数": len(reach_agari_s),
                }

            sh_rows = calc_tenpai_group_stats(
                tenpai_filtered,
                "haipai_shanten",
                "配牌シャンテン",
                "シャンテン",
                count_label="局数",
                extra_fn=_haipai_extra,
            )
            if sh_rows:
                st.dataframe(
                    pd.DataFrame(sh_rows), use_container_width=True, hide_index=True
                )

            st.divider()

            # 巡目別テンパイ率 + 平均シャンテン推移
            if not hand_states_filtered.empty:
                st.subheader("巡目別シャンテン推移・テンパイ率")
                # 巡目ごとの集計
                hs = hand_states_filtered[
                    hand_states_filtered["action_type"] == "discard"
                ].copy()
                if not hs.empty:
                    max_turn = min(int(hs["turn"].max()), 18)
                    turn_data = []
                    for t in range(1, max_turn + 1):
                        t_data = hs[hs["turn"] == t]
                        if t_data.empty:
                            continue
                        # その巡目までにテンパイしたか（累積）
                        cum_tenpai = (
                            hs[hs["turn"] <= t]
                            .groupby(["game_id", "round_index"])
                            .agg(ever_tenpai=("is_tenpai", "max"))
                            .reset_index()
                        )
                        turn_data.append(
                            {
                                "巡目": t,
                                "平均シャンテン": t_data["shanten"].mean(),
                                "テンパイ率": t_data["is_tenpai"].mean() * 100,
                                "累積テンパイ率": cum_tenpai["ever_tenpai"].mean()
                                * 100,
                                "局数": len(t_data),
                            }
                        )

                    if turn_data:
                        tdf = pd.DataFrame(turn_data)
                        col_sh_chart, col_tp_chart = st.columns(2)

                        with col_sh_chart:
                            st.caption("巡目別 平均シャンテン数")
                            fig = go.Figure()
                            fig.add_trace(
                                go.Scatter(
                                    x=tdf["巡目"],
                                    y=tdf["平均シャンテン"],
                                    mode="lines+markers",
                                    line={"color": COLORS["primary"], "width": 2},
                                    marker={"size": 6},
                                    hovertemplate="巡目%{x}<br>平均シャンテン: %{y:.2f}<extra></extra>",
                                )
                            )
                            fig.add_hline(
                                y=0,
                                line_dash="dash",
                                line_color=COLORS["positive"],
                                opacity=0.5,
                                annotation_text="テンパイ",
                                annotation_position="top left",
                            )
                            fig.update_layout(
                                xaxis_title="巡目",
                                yaxis_title="平均シャンテン数",
                                height=350,
                                margin={"t": 30, "b": 50},
                            )
                            st.plotly_chart(fig, use_container_width=True)

                        with col_tp_chart:
                            st.caption("巡目別 累積テンパイ到達率")
                            fig = go.Figure()
                            fig.add_trace(
                                go.Scatter(
                                    x=tdf["巡目"],
                                    y=tdf["累積テンパイ率"],
                                    mode="lines+markers",
                                    line={"color": COLORS["positive"], "width": 2},
                                    marker={"size": 6},
                                    name="累積テンパイ率",
                                    hovertemplate="巡目%{x}<br>累積テンパイ率: %{y:.1f}%<extra></extra>",
                                )
                            )
                            fig.add_trace(
                                go.Scatter(
                                    x=tdf["巡目"],
                                    y=tdf["テンパイ率"],
                                    mode="lines+markers",
                                    line={
                                        "color": COLORS["secondary"],
                                        "width": 1,
                                        "dash": "dot",
                                    },
                                    marker={"size": 4},
                                    name="その巡目テンパイ率",
                                    hovertemplate="巡目%{x}<br>テンパイ率: %{y:.1f}%<extra></extra>",
                                )
                            )
                            fig.update_layout(
                                xaxis_title="巡目",
                                yaxis_title="%",
                                height=350,
                                margin={"t": 30, "b": 50},
                                legend={
                                    "orientation": "h",
                                    "yanchor": "bottom",
                                    "y": 1.02,
                                    "xanchor": "right",
                                    "x": 1,
                                },
                            )
                            st.plotly_chart(fig, use_container_width=True)

            st.divider()

            # テンパイ巡目別アガリ率・放銃率
            st.subheader("テンパイ巡目別 アガリ率・放銃率")
            tenpai_reached = tenpai_filtered[tenpai_filtered["reached_tenpai"]].copy()
            if not tenpai_reached.empty and "tenpai_turn" in tenpai_reached.columns:

                def _tenpai_turn_extra(subset, n):
                    reach_s = subset[subset["is_reach"]]
                    reach_agari_s = subset[subset["is_reach"] & subset["is_agari"]]
                    return {
                        "リーチ率": f"{len(reach_s) / n * 100:.2f}%",
                        "リーチ時アガリ率": f"{len(reach_agari_s) / len(reach_s) * 100:.2f}%"
                        if len(reach_s) > 0
                        else "-",
                        "リーチ時アガリ回数": len(reach_agari_s),
                    }

                tb_rows = calc_tenpai_group_stats(
                    tenpai_reached,
                    "tenpai_turn",
                    "初回テンパイ巡目",
                    label_suffix="巡",
                    extra_fn=_tenpai_turn_extra,
                )
                if tb_rows:
                    st.dataframe(
                        pd.DataFrame(tb_rows), use_container_width=True, hide_index=True
                    )

            st.divider()

            # 巡目×シャンテン数ヒートマップ
            st.subheader("巡目×シャンテン数 ヒートマップ")
            hs_r = (
                hand_states_result[
                    hand_states_result["game_id"].isin(filtered_game_ids)
                ].copy()
                if not hand_states_result.empty
                else pd.DataFrame()
            )

            if not hs_r.empty:
                hm_filter = st.radio(
                    "フィルタ",
                    ["ALL", "リーチ局", "ダマ局", "副露局"],
                    horizontal=True,
                    key="hm_filter",
                )
                if hm_filter == "リーチ局":
                    hs_r = hs_r[hs_r["is_reach"]]
                elif hm_filter == "ダマ局":
                    hs_r = hs_r[~hs_r["is_reach"] & ~hs_r["is_naki"]]
                elif hm_filter == "副露局":
                    hs_r = hs_r[hs_r["is_naki"]]

                hm_metric = st.selectbox(
                    "指標",
                    ["アガリ率", "放銃率", "局収支", "アガリ打点"],
                    key="hm_metric",
                )
                metric_fn = {
                    "アガリ率": lambda df: df["is_agari"].mean() * 100,
                    "放銃率": lambda df: df["is_houjuu"].mean() * 100,
                    "局収支": lambda df: df["score_change"].mean(),
                    "アガリ打点": lambda df: (
                        df.loc[df["is_agari"], "agari_ten"].mean()
                        if df["is_agari"].any()
                        else None
                    ),
                }

                # ピボット集計
                max_turn = min(int(hs_r["turn"].max()), 18) if not hs_r.empty else 0
                max_shanten = (
                    min(int(hs_r["shanten"].max()), 6) if not hs_r.empty else 0
                )
                hm_data = []
                for t in range(1, max_turn + 1):
                    for s in range(max_shanten + 1):
                        subset = hs_r[(hs_r["turn"] == t) & (hs_r["shanten"] == s)]
                        if len(subset) >= 3:
                            val = metric_fn[hm_metric](subset)
                            hm_data.append(
                                {
                                    "巡目": t,
                                    "シャンテン": s,
                                    "value": val,
                                    "n": len(subset),
                                }
                            )

                if hm_data:
                    hm_df = pd.DataFrame(hm_data)
                    pivot = hm_df.pivot(
                        index="シャンテン", columns="巡目", values="value"
                    )
                    pivot_n = hm_df.pivot(
                        index="シャンテン", columns="巡目", values="n"
                    )

                    # テキスト表示
                    if hm_metric in ("アガリ率", "放銃率"):
                        text = [
                            [
                                f"{v:.1f}%\n({int(pivot_n.loc[s, t])}局)"
                                if pd.notna(v)
                                else ""
                                for t, v in row.items()
                            ]
                            for s, row in pivot.iterrows()
                        ]
                    elif hm_metric == "局収支":
                        text = [
                            [
                                f"{v:+.0f}\n({int(pivot_n.loc[s, t])}局)"
                                if pd.notna(v)
                                else ""
                                for t, v in row.items()
                            ]
                            for s, row in pivot.iterrows()
                        ]
                    else:
                        text = [
                            [
                                f"{int(v):,}\n({int(pivot_n.loc[s, t])}局)"
                                if pd.notna(v)
                                else ""
                                for t, v in row.items()
                            ]
                            for s, row in pivot.iterrows()
                        ]

                    colorscale = (
                        [
                            [0, COLORS["negative"]],
                            [0.5, "#ffffff"],
                            [1, COLORS["positive"]],
                        ]
                        if hm_metric == "局収支"
                        else [[0, "#ffffff"], [1, COLORS["positive"]]]
                        if hm_metric in ("アガリ率", "アガリ打点")
                        else [[0, "#ffffff"], [1, COLORS["negative"]]]
                    )

                    fig = go.Figure(
                        data=go.Heatmap(
                            z=pivot.values,
                            x=[f"{c}巡" for c in pivot.columns],
                            y=[f"{s}シャンテン" for s in pivot.index],
                            colorscale=colorscale,
                            zmid=0 if hm_metric == "局収支" else None,
                            text=text,
                            texttemplate="%{text}",
                            textfont={"size": 9},
                            hovertemplate="巡目: %{x}<br>シャンテン: %{y}<br>値: %{z:.1f}<extra></extra>",
                        )
                    )
                    fig.update_layout(
                        height=max(300, len(pivot) * 60 + 80),
                        margin={"t": 30, "b": 50},
                    )
                    st.plotly_chart(fig, use_container_width=True)

            st.divider()

            # 待ち枚数分析
            st.subheader("テンパイ時の待ち枚数分析")
            if (
                not tenpai_reached.empty
                and "tenpai_wait_count" in tenpai_reached.columns
            ):
                wait_group = st.radio(
                    "グループ",
                    ["ALL", "リーチ", "ダマ", "副露"],
                    horizontal=True,
                    key="wait_count_group",
                )
                wr = tenpai_reached.copy()
                if wait_group == "リーチ":
                    wr = wr[wr["is_reach"]]
                elif wait_group == "ダマ":
                    wr = wr[~wr["is_reach"] & ~wr["is_naki"]]
                elif wait_group == "副露":
                    wr = wr[wr["is_naki"]]

                if not wr.empty:
                    has_visible = "tenpai_wait_count_visible" in wr.columns

                    # 山残り枚数別スタッツ
                    st.caption("山残り枚数別")
                    wc_rows = calc_tenpai_group_stats(
                        wr, "tenpai_wait_count", "山残り枚数", "枚"
                    )
                    if wc_rows:
                        st.dataframe(
                            pd.DataFrame(wc_rows),
                            use_container_width=True,
                            hide_index=True,
                        )

                    # 見た目枚数別スタッツ
                    if has_visible:
                        st.caption("見た目枚数別")
                        wv_rows = calc_tenpai_group_stats(
                            wr, "tenpai_wait_count_visible", "見た目枚数", "枚"
                        )
                        if wv_rows:
                            st.dataframe(
                                pd.DataFrame(wv_rows),
                                use_container_width=True,
                                hide_index=True,
                            )

                    # テンパイ巡目 × 山残り枚数 のクロステーブル
                    st.caption("テンパイ巡目 × 山残り枚数")
                    wr_cross = wr.copy()
                    wr_cross["巡目帯"] = pd.cut(
                        wr_cross["tenpai_turn"],
                        bins=[0, 6, 12, 18, 100],
                        labels=["1-6巡", "7-12巡", "13-18巡", "19巡以降"],
                    )
                    wr_cross["枚数帯"] = pd.cut(
                        wr_cross["tenpai_wait_count"],
                        bins=[-1, 2, 5, 8, 100],
                        labels=["1-2枚", "3-5枚", "6-8枚", "9枚以上"],
                    )
                    cross_rows = []
                    for turn_bin in ["1-6巡", "7-12巡", "13-18巡", "19巡以降"]:
                        for count_bin in ["1-2枚", "3-5枚", "6-8枚", "9枚以上"]:
                            subset = wr_cross[
                                (wr_cross["巡目帯"] == turn_bin)
                                & (wr_cross["枚数帯"] == count_bin)
                            ]
                            if len(subset) < 2:
                                continue
                            n = len(subset)
                            agari_s = subset[subset["is_agari"]]
                            cross_rows.append(
                                {
                                    "巡目": turn_bin,
                                    "山残り枚数": count_bin,
                                    "テンパイ回数": n,
                                    "アガリ率": f"{len(agari_s) / n * 100:.2f}%",
                                    "アガリ回数": len(agari_s),
                                    "局収支": f"{subset['score_change'].mean():+.1f}",
                                }
                            )
                    if cross_rows:
                        st.dataframe(
                            pd.DataFrame(cross_rows),
                            use_container_width=True,
                            hide_index=True,
                        )

    # --- 相関分析タブ ---
    with tab_correlation:
        st.subheader("指標間の相関分析")

        corr_unit = st.radio(
            "集計単位",
            ["対局別", "日別", "月別", "年別"],
            horizontal=True,
            key="corr_unit",
        )
        corr_data = build_correlation_stats(rounds, filtered_games, corr_unit)

        if corr_data.empty or len(corr_data) < 5:
            st.info(
                f"相関分析には5データ点以上が必要です（現在: {len(corr_data)}点）。"
            )
        else:
            # ソート（対局別はgame_id、期間別は_period）
            sort_col = "game_id" if "game_id" in corr_data.columns else "_period"
            corr_sorted = corr_data.sort_values(sort_col)

            # ローリング平均
            window = st.slider(
                "ローリング平均の窓幅",
                min_value=3,
                max_value=min(20, len(corr_sorted)),
                value=min(10, len(corr_sorted)),
                key="rolling_window",
            )
            numeric_cols = [c for c in CORRELATION_METRICS if c in corr_sorted.columns]
            rolling_df = (
                corr_sorted[numeric_cols].rolling(window, min_periods=window).mean()
            )

            # 相関ヒートマップ
            unit_label = {"対局別": "対局", "日別": "日", "月別": "月", "年別": "年"}[
                corr_unit
            ]
            st.caption(
                f"{unit_label}ごとの各指標間の相関係数（ピアソン） — {len(corr_data)}データ点"
            )
            fig = render_correlation_heatmap(corr_data)
            if fig:
                st.plotly_chart(fig, use_container_width=True)

            st.divider()

            # 散布図
            st.subheader("散布図")
            metric_options = {
                v: k for k, v in CORRELATION_METRICS.items() if k in corr_data.columns
            }
            col_x, col_y = st.columns(2)
            with col_x:
                x_label = st.selectbox(
                    "X軸",
                    list(metric_options.keys()),
                    index=list(metric_options.keys()).index("アガリ率")
                    if "アガリ率" in metric_options
                    else 0,
                )
            with col_y:
                y_label = st.selectbox(
                    "Y軸",
                    list(metric_options.keys()),
                    index=list(metric_options.keys()).index("平均順位")
                    if "平均順位" in metric_options
                    else 0,
                )
            x_col = metric_options[x_label]
            y_col = metric_options[y_label]

            fig = render_scatter_with_trend(corr_sorted, x_col, y_col)
            if fig:
                st.plotly_chart(fig, use_container_width=True)

            st.divider()

            # ローリング推移
            st.subheader("ローリング平均の推移")
            trend_metric_label = st.selectbox(
                "指標",
                [
                    v
                    for k, v in CORRELATION_METRICS.items()
                    if k in corr_data.columns and k != "final_rank"
                ],
                key="rolling_trend_metric",
            )
            trend_metric_col = {v: k for k, v in CORRELATION_METRICS.items()}[
                trend_metric_label
            ]

            if trend_metric_col in rolling_df.columns:
                fig = go.Figure()
                fig.add_trace(
                    go.Scatter(
                        x=list(range(1, len(corr_sorted) + 1)),
                        y=corr_sorted[trend_metric_col],
                        mode="markers",
                        marker={"size": 6, "color": COLORS["neutral"], "opacity": 0.4},
                        name=f"{unit_label}ごと",
                    )
                )
                fig.add_trace(
                    go.Scatter(
                        x=list(range(1, len(rolling_df) + 1)),
                        y=rolling_df[trend_metric_col],
                        mode="lines",
                        line={"color": COLORS["primary"], "width": 2.5},
                        name=f"{window}{unit_label}ローリング平均",
                    )
                )
                fig.update_layout(
                    xaxis_title=f"{unit_label}数",
                    yaxis_title=trend_metric_label,
                    height=350,
                    margin={"t": 30, "b": 50},
                    legend={
                        "orientation": "h",
                        "yanchor": "bottom",
                        "y": 1.02,
                        "xanchor": "right",
                        "x": 1,
                    },
                )
                st.plotly_chart(fig, use_container_width=True)

    # --- 推移タブ ---
    with tab_trend:
        period = st.radio("集計単位", ["日別", "月別", "年別"], horizontal=True)

        # 1行目: 指標推移（アガリ率/放銃率/リーチ率/副露率）
        st.subheader(f"指標推移（{period}）")
        fig = render_trend_chart(rounds, filtered_games, period)
        if fig:
            st.plotly_chart(fig, use_container_width=True)

        st.divider()

        # 3行目: 効率の推移
        trend_corr = build_correlation_stats(rounds, filtered_games, period)
        if not trend_corr.empty and "attack_efficiency" in trend_corr.columns:
            st.subheader(f"効率の推移（{period}）")
            sort_col = "_period" if "_period" in trend_corr.columns else "game_id"
            tc = trend_corr.sort_values(sort_col)
            x_labels = tc[sort_col].tolist()

            fig = go.Figure()
            eff_traces = [
                ("attack_efficiency", "攻撃効率", COLORS["positive"], "solid"),
                ("defense_efficiency", "守備効率", COLORS["negative"], "solid"),
                ("total_efficiency", "総合効率", COLORS["primary"], "dot"),
            ]
            for col_name, label, color, dash in eff_traces:
                if col_name in tc.columns:
                    fig.add_trace(
                        go.Scatter(
                            x=x_labels,
                            y=tc[col_name],
                            mode="lines+markers",
                            line={"color": color, "width": 2, "dash": dash},
                            marker={"size": 5},
                            name=label,
                        )
                    )
            fig.update_layout(
                yaxis_title="効率",
                height=350,
                margin={"t": 30, "b": 50},
                legend={
                    "orientation": "h",
                    "yanchor": "bottom",
                    "y": 1.02,
                    "xanchor": "right",
                    "x": 1,
                },
            )
            st.plotly_chart(fig, use_container_width=True)

        st.divider()

        # スタッツ一覧
        st.subheader(f"スタッツ一覧（{period}）")
        trend_table = build_trend_table(rounds, filtered_games, period)
        if trend_table is not None:
            st.dataframe(trend_table, use_container_width=True, hide_index=True)

    # --- 東場/南場タブ ---
    with tab_wind:
        rw = rounds.copy()
        rw["wind_group"] = rw["wind"]
        st.subheader("場別スタッツ比較")
        st.dataframe(
            grouped_stats_table(rw, "wind_group"),
            use_container_width=True,
            hide_index=True,
        )
        fig = grouped_bar_chart(
            rw,
            "wind_group",
            ["agari_rate", "houjuu_rate", "reach_rate", "naki_rate", "hi_tsumo_rate"],
            colors=WIND_COLORS,
        )
        st.plotly_chart(fig, use_container_width=True)

    # --- 親/子タブ ---
    with tab_dealer:
        rd = rounds.copy()
        rd["dealer_group"] = rd["is_dealer"].apply(lambda x: "親" if x else "子")
        st.subheader("親 vs 子 スタッツ比較")
        st.dataframe(
            grouped_stats_table(rd, "dealer_group"),
            use_container_width=True,
            hide_index=True,
        )
        fig = grouped_bar_chart(
            rd,
            "dealer_group",
            ["agari_rate", "houjuu_rate", "reach_rate", "naki_rate", "hi_tsumo_rate"],
            colors=[COLORS["positive"], COLORS["primary"]],
        )
        st.plotly_chart(fig, use_container_width=True)

    # --- 起家別タブ ---
    with tab_seat:
        rs = rounds.copy()
        rs["seat_label"] = rs["player_seat"].map(SEAT_LABELS)
        # 対局成績をseat別に集計するためgamesにもseat情報を付与
        fg_seat = filtered_games.copy()
        if "seat" in fg_seat.columns:
            fg_seat["player_seat"] = fg_seat["seat"]
        st.subheader("起家別（東南西北）スタッツ比較")
        st.dataframe(
            grouped_stats_table(
                rs,
                "player_seat",
                games=fg_seat if "player_seat" in fg_seat.columns else None,
                label_fn=lambda x: SEAT_LABELS.get(x, str(x)),
            ),
            use_container_width=True,
            hide_index=True,
        )
        fig = grouped_bar_chart(
            rs,
            "player_seat",
            ["agari_rate", "houjuu_rate", "reach_rate", "naki_rate"],
            label_fn=lambda x: SEAT_LABELS.get(x, str(x)),
            colors=RANK_COLORS,
        )
        st.plotly_chart(fig, use_container_width=True)

    # --- 局別タブ ---
    with tab_round:
        st.subheader("局別スタッツ比較")
        st.dataframe(
            grouped_stats_table(rounds, "round_number", label_fn=round_label),
            use_container_width=True,
            hide_index=True,
        )
        fig = grouped_bar_chart(
            rounds,
            "round_number",
            ["agari_rate", "houjuu_rate", "reach_rate", "naki_rate"],
            label_fn=round_label,
            colors=[
                COLORS["primary"],
                COLORS["secondary"],
                COLORS["positive"],
                COLORS["negative"],
                COLORS["purple"],
                COLORS["brown"],
                COLORS["pink"],
                COLORS["neutral"],
                "#bcbd22",
            ],
        )
        st.plotly_chart(fig, use_container_width=True)

    # --- 順位状況別タブ ---
    with tab_rank:
        st.subheader("局開始時の順位別スタッツ比較")
        st.dataframe(
            grouped_stats_table(
                rounds, "rank_at_start", label_fn=lambda x: f"{int(x)}位"
            ),
            use_container_width=True,
            hide_index=True,
        )
        fig = grouped_bar_chart(
            rounds,
            "rank_at_start",
            ["agari_rate", "houjuu_rate", "reach_rate", "naki_rate"],
            label_fn=lambda x: f"{int(x)}位",
            colors=RANK_COLORS,
        )
        st.plotly_chart(fig, use_container_width=True)

    # --- 副露回数別タブ ---
    with tab_naki:
        rn = rounds.copy()
        rn["naki_group"] = rn["naki_count"].clip(upper=4).apply(lambda x: f"{int(x)}回")
        st.subheader("副露回数別スタッツ比較")
        st.dataframe(
            grouped_stats_table(rn, "naki_group"),
            use_container_width=True,
            hide_index=True,
        )
        fig = grouped_bar_chart(
            rn,
            "naki_group",
            ["agari_rate", "houjuu_rate", "hi_tsumo_rate"],
            colors=[
                COLORS["neutral"],
                COLORS["primary"],
                COLORS["secondary"],
                COLORS["negative"],
            ],
        )
        st.plotly_chart(fig, use_container_width=True)

    # --- 対局履歴タブ ---
    with tab_history:
        history_unit = st.radio(
            "表示単位",
            ["対局別", "日別", "月別"],
            horizontal=True,
            key="history_unit",
        )

        if history_unit == "対局別":
            # 対局単位: 既存のチャート
            st.subheader("累積ポイント推移")
            st.plotly_chart(
                render_cumulative_point_chart(filtered_games),
                use_container_width=True,
            )

            col_rate, col_dan = st.columns(2)
            with col_rate:
                st.subheader("Rate推移")
                st.plotly_chart(
                    render_rate_chart(filtered_games), use_container_width=True
                )
            with col_dan:
                st.subheader("段位推移")
                st.plotly_chart(
                    render_dan_chart(filtered_games), use_container_width=True
                )
        else:
            # 日別/月別: 期間集約チャート
            gm = filtered_games.copy()
            if "game_date_jst" in gm.columns:
                gm["_date"] = pd.to_datetime(gm["game_date_jst"])
                fmt = "%m/%d" if history_unit == "日別" else "%Y-%m"
                gm["_period"] = gm["_date"].dt.strftime(fmt)
                agg = (
                    gm.sort_values("game_order")
                    .groupby("_period", sort=False)
                    .agg(
                        avg_rank=("final_rank", "mean"),
                        total_point=("final_point", "sum"),
                        last_rate=("rate", "last"),
                        last_dan=("dan", "last"),
                        games=("final_rank", "count"),
                    )
                    .reset_index()
                )
                agg["cumulative_point"] = agg["total_point"].cumsum()

                # 累積ポイント
                st.subheader(f"累積ポイント推移（{history_unit}）")
                fig = go.Figure()
                fig.add_trace(
                    go.Bar(
                        x=agg["_period"],
                        y=agg["total_point"],
                        marker_color=[
                            COLORS["positive"] if v >= 0 else COLORS["negative"]
                            for v in agg["total_point"]
                        ],
                        name="期間ポイント",
                        hovertemplate="%{x}<br>ポイント: %{y:+.1f}<br>対局数: %{customdata}<extra></extra>",
                        customdata=agg["games"],
                    )
                )
                fig.add_trace(
                    go.Scatter(
                        x=agg["_period"],
                        y=agg["cumulative_point"],
                        mode="lines+markers",
                        line={"color": COLORS["primary"], "width": 2},
                        marker={"size": 6},
                        name="累積",
                        yaxis="y2",
                    )
                )
                fig.add_hline(
                    y=0,
                    line_dash="dash",
                    line_color=COLORS["neutral"],
                    opacity=0.3,
                )
                fig.update_layout(
                    yaxis={"title": "期間ポイント"},
                    yaxis2={
                        "title": "累積ポイント",
                        "overlaying": "y",
                        "side": "right",
                    },
                    height=350,
                    margin={"t": 30, "b": 50},
                    legend={
                        "orientation": "h",
                        "yanchor": "bottom",
                        "y": 1.02,
                        "xanchor": "right",
                        "x": 1,
                    },
                )
                st.plotly_chart(fig, use_container_width=True)

                # 平均順位
                st.divider()
                st.subheader(f"平均順位推移（{history_unit}）")
                fig = go.Figure(
                    data=[
                        go.Bar(
                            x=agg["_period"],
                            y=agg["avg_rank"],
                            marker_color=[
                                COLORS["positive"] if v <= 2.5 else COLORS["negative"]
                                for v in agg["avg_rank"]
                            ],
                            text=[f"{v:.2f}" for v in agg["avg_rank"]],
                            textposition="auto",
                            hovertemplate="平均順位: %{y:.2f}<br>対局数: %{customdata}<extra></extra>",
                            customdata=agg["games"],
                        )
                    ]
                )
                fig.add_hline(
                    y=2.5,
                    line_dash="dash",
                    line_color=COLORS["neutral"],
                    opacity=0.5,
                )
                fig.update_layout(
                    yaxis_title="平均順位",
                    yaxis={"autorange": "reversed"},
                    height=300,
                    margin={"t": 30, "b": 50},
                )
                st.plotly_chart(fig, use_container_width=True)

                # Rate/段位
                st.divider()
                col_rate, col_dan = st.columns(2)
                with col_rate:
                    st.subheader(f"Rate推移（{history_unit}）")
                    fig = go.Figure(
                        data=[
                            go.Scatter(
                                x=agg["_period"],
                                y=agg["last_rate"],
                                mode="lines+markers",
                                line={"color": COLORS["secondary"], "width": 2},
                                marker={"size": 6},
                            )
                        ]
                    )
                    fig.update_layout(
                        yaxis_title="Rate",
                        height=300,
                        margin={"t": 30, "b": 50},
                    )
                    st.plotly_chart(fig, use_container_width=True)
                with col_dan:
                    DAN_LABELS_CHART = {
                        0: "新人",
                        1: "９級",
                        2: "８級",
                        3: "７級",
                        4: "６級",
                        5: "５級",
                        6: "４級",
                        7: "３級",
                        8: "２級",
                        9: "１級",
                        10: "初段",
                        11: "二段",
                        12: "三段",
                        13: "四段",
                        14: "五段",
                        15: "六段",
                        16: "七段",
                        17: "八段",
                        18: "九段",
                        19: "十段",
                        20: "天鳳",
                    }
                    st.subheader(f"段位推移（{history_unit}）")
                    fig = go.Figure(
                        data=[
                            go.Scatter(
                                x=agg["_period"],
                                y=agg["last_dan"],
                                mode="lines+markers",
                                line={"color": COLORS["purple"], "width": 2},
                                marker={"size": 6},
                                text=[
                                    DAN_LABELS_CHART.get(d, str(d))
                                    for d in agg["last_dan"]
                                ],
                                hovertemplate="%{x}<br>段位: %{text}<extra></extra>",
                            )
                        ]
                    )
                    dan_vals = sorted(agg["last_dan"].unique())
                    fig.update_layout(
                        yaxis_title="段位",
                        yaxis={
                            "tickmode": "array",
                            "tickvals": dan_vals,
                            "ticktext": [
                                DAN_LABELS_CHART.get(d, str(d)) for d in dan_vals
                            ],
                        },
                        height=300,
                        margin={"t": 30, "b": 50},
                    )
                    st.plotly_chart(fig, use_container_width=True)

        st.divider()

        st.subheader("対局結果一覧")
        DAN_LABELS = {
            0: "新人",
            1: "９級",
            2: "８級",
            3: "７級",
            4: "６級",
            5: "５級",
            6: "４級",
            7: "３級",
            8: "２級",
            9: "１級",
            10: "初段",
            11: "二段",
            12: "三段",
            13: "四段",
            14: "五段",
            15: "六段",
            16: "七段",
            17: "八段",
            18: "九段",
            19: "十段",
            20: "天鳳",
        }
        display_cols = [
            "game_id",
            "game_date_jst",
            "seat",
            "dan",
            "rate",
            "final_rank",
            "final_score",
            "final_point",
            "agari_count",
            "houjuu_count",
            "reach_count",
            "naki_count",
            "num_rounds",
            "opponent1_name",
            "opponent2_name",
            "opponent3_name",
            "cumulative_point",
        ]
        available = [c for c in display_cols if c in filtered_games.columns]
        ddf = filtered_games[available].copy()

        # 天鳳ビューワーリンクを生成（seat変換前に）
        if "game_id" in ddf.columns and "seat" in ddf.columns:
            ddf["牌譜"] = ddf.apply(
                lambda r: (
                    f"https://tenhou.net/4/?log={r['game_id']}&tw={int(r['seat'])}"
                ),
                axis=1,
            )

        if "seat" in ddf.columns:
            ddf["seat"] = ddf["seat"].map(SEAT_LABELS)
        if "dan" in ddf.columns:
            ddf["dan"] = ddf["dan"].map(DAN_LABELS)

        # 対局ごとの効率指標をjoin
        per_game = build_correlation_stats(rounds, filtered_games, "対局別")
        if not per_game.empty and "game_id" in per_game.columns:
            eff_cols = per_game[
                [
                    "game_id",
                    "attack_efficiency",
                    "defense_efficiency",
                    "total_efficiency",
                ]
            ].copy()
            eff_cols = eff_cols.rename(
                columns={
                    "attack_efficiency": "攻撃効率",
                    "defense_efficiency": "守備効率",
                    "total_efficiency": "総合効率",
                }
            )
            for col in ["攻撃効率", "守備効率", "総合効率"]:
                if col in eff_cols.columns:
                    eff_cols[col] = eff_cols[col].apply(
                        lambda v: f"{v:.2f}" if pd.notna(v) else "-"
                    )
            ddf = ddf.merge(eff_cols, on="game_id", how="left")

        ddf = ddf.rename(
            columns={
                "game_date_jst": "日付",
                "seat": "席",
                "dan": "段位",
                "rate": "R",
                "final_rank": "順位",
                "final_score": "最終点数",
                "final_point": "ポイント",
                "agari_count": "アガリ",
                "houjuu_count": "放銃",
                "reach_count": "立直",
                "naki_count": "副露",
                "num_rounds": "局数",
                "opponent1_name": "対戦者1",
                "opponent2_name": "対戦者2",
                "opponent3_name": "対戦者3",
                "cumulative_point": "累積pt",
            }
        )
        # game_idは表示不要、牌譜カラムを最後に
        if "game_id" in ddf.columns:
            ddf = ddf.drop(columns=["game_id"])
        if "牌譜" in ddf.columns:
            cols = [c for c in ddf.columns if c != "牌譜"] + ["牌譜"]
            ddf = ddf[cols]
        st.dataframe(
            ddf,
            use_container_width=True,
            hide_index=True,
            column_config={
                "牌譜": st.column_config.LinkColumn("牌譜", display_text="▶"),
            },
        )


if __name__ == "__main__":
    main()
