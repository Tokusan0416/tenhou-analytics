-- ベンチマーク統計（Rate帯×卓別の全プレイヤー集計）
-- 自分の成績と他プレイヤーの平均を比較するための基準値を提供
WITH
    round_with_rate AS (
        SELECT
            rps.game_id
            ,rps.round_index
            ,rps.player_seat
            ,rps.player_name
            ,rps.is_me
            ,rps.lobby
            ,g.rate
            ,g.dan
            -- Rate帯（50刻み）
            ,CAST(FLOOR(g.rate / 50) * 50 AS INT64) AS rate_band
            -- 段位帯
            ,CASE
                WHEN g.dan <= 9 THEN '級位'
                WHEN g.dan <= 12 THEN '初段〜三段'
                WHEN g.dan <= 15 THEN '四段〜六段'
                ELSE '七段以上'
            END AS dan_band
            -- 局指標
            ,rps.is_agari
            ,rps.agari_ten
            ,rps.is_houjuu
            ,rps.houjuu_ten
            ,rps.is_reach
            ,rps.is_first_reach
            ,rps.is_naki
            ,rps.is_hi_tsumo
            ,rps.score_change
        FROM
            {{ ref('fct_round_player_stats') }} AS rps
            INNER JOIN {{ ref('fct_games') }} AS g
                ON rps.game_id = g.game_id AND rps.player_seat = g.seat
    )

SELECT
    lobby
    ,rate_band
    ,dan_band
    ,COUNT(DISTINCT player_name) AS num_players
    ,COUNT(*) AS total_rounds
    ,ROUND(AVG(CASE WHEN is_agari THEN 1.0 ELSE 0 END) * 100, 2) AS agari_rate
    ,ROUND(AVG(IF(is_agari, agari_ten, NULL)), 0) AS avg_agari_ten
    ,ROUND(AVG(CASE WHEN is_houjuu THEN 1.0 ELSE 0 END) * 100, 2) AS houjuu_rate
    ,ROUND(AVG(IF(is_houjuu, houjuu_ten, NULL)), 0) AS avg_houjuu_ten
    ,ROUND(AVG(CASE WHEN is_reach THEN 1.0 ELSE 0 END) * 100, 2) AS reach_rate
    ,ROUND(AVG(CASE WHEN is_first_reach THEN 1.0 ELSE 0 END) * 100, 2) AS first_reach_rate
    ,ROUND(AVG(CASE WHEN is_naki THEN 1.0 ELSE 0 END) * 100, 2) AS naki_rate
    ,ROUND(AVG(CASE WHEN is_hi_tsumo THEN 1.0 ELSE 0 END) * 100, 2) AS hi_tsumo_rate
    ,ROUND(AVG(score_change), 1) AS avg_score_change
    -- 効率指標
    ,ROUND(
        AVG(CASE WHEN is_agari THEN 1.0 ELSE 0 END)
        * AVG(IF(is_agari, agari_ten, NULL))
    , 2) AS attack_efficiency
    ,ROUND(
        AVG(CASE WHEN is_houjuu THEN 1.0 ELSE 0 END)
        * AVG(IF(is_houjuu, houjuu_ten, NULL))
    , 2) AS defense_efficiency
FROM
    round_with_rate
GROUP BY
    lobby
    ,rate_band
    ,dan_band
HAVING
    total_rounds >= 10
