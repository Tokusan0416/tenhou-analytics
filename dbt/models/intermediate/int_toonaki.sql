-- 遠鳴き率の算出
-- 鳴き直後のshanten >= 3 の副露数 / 全副露数（局×プレイヤー単位）
-- 鳴き直後のshantenは、鳴きアクションの次のdiscard時点のshantenで近似
WITH
    naki_actions AS (
        SELECT
            a.game_id
            ,a.round_index
            ,a.player
            ,a.action_index
        FROM
            {{ ref('stg_actions') }} AS a
        WHERE
            a.action_type IN ('chi', 'pon', 'daiminkan')
    )

    ,naki_with_shanten AS (
        SELECT
            na.game_id
            ,na.round_index
            ,na.player
            ,hs.shanten AS shanten_after
        FROM
            naki_actions AS na
            INNER JOIN {{ ref('stg_hand_states') }} AS hs
                ON na.game_id = hs.game_id
                AND na.round_index = hs.round_index
                AND na.player = hs.player
                AND hs.action_type = 'discard'
                AND hs.action_index = (
                    SELECT MIN(h2.action_index)
                    FROM {{ ref('stg_hand_states') }} AS h2
                    WHERE h2.game_id = na.game_id
                        AND h2.round_index = na.round_index
                        AND h2.player = na.player
                        AND h2.action_type = 'discard'
                        AND h2.action_index > na.action_index
                )
    )

SELECT
    game_id
    ,round_index
    ,player
    ,COUNT(*) AS total_naki
    ,COUNTIF(shanten_after >= 3) AS toonaki_count
FROM
    naki_with_shanten
GROUP BY
    game_id
    ,round_index
    ,player
