-- シャンテン戻し率の算出
-- shanten悪化打牌数 / 全打牌数（リーチ後除く）を局×プレイヤー単位で集約
WITH
    discard_with_prev AS (
        SELECT
            hs.game_id
            ,hs.round_index
            ,hs.player
            ,hs.action_index
            ,hs.shanten
            ,LAG(hs.shanten) OVER (
                PARTITION BY hs.game_id, hs.round_index, hs.player
                ORDER BY hs.action_index
            ) AS prev_shanten
        FROM
            {{ ref('stg_hand_states') }} AS hs
        WHERE
            hs.action_type = 'discard'
    )

    ,reach_actions AS (
        SELECT
            game_id
            ,round_index
            ,player
            ,MIN(action_index) AS reach_index
        FROM
            {{ ref('stg_actions') }}
        WHERE
            action_type = 'reach'
        GROUP BY
            game_id
            ,round_index
            ,player
    )

SELECT
    d.game_id
    ,d.round_index
    ,d.player
    ,COUNT(*) AS total_discards
    ,COUNTIF(d.shanten > d.prev_shanten) AS modori_count
FROM
    discard_with_prev AS d
    LEFT JOIN reach_actions AS ra
        ON d.game_id = ra.game_id
        AND d.round_index = ra.round_index
        AND d.player = ra.player
WHERE
    d.prev_shanten IS NOT NULL
    AND (ra.reach_index IS NULL OR d.action_index < ra.reach_index)
GROUP BY
    d.game_id
    ,d.round_index
    ,d.player
