-- 遠鳴き率の算出
-- 鳴き直後のshanten >= 3 の副露数 / 全副露数（局×プレイヤー単位）
-- 鳴き直後のshantenは、鳴きアクションの次のdiscard時点のshantenで近似
WITH
    naki_actions AS (
        SELECT
            a.game_id
            ,a.round_index
            ,a.player
            ,a.action_index AS naki_index
        FROM
            {{ ref('stg_actions') }} AS a
        WHERE
            a.action_type IN ('chi', 'pon', 'daiminkan')
    )

    -- 各鳴きアクションに対して、直後のdiscardのshantenを紐付け
    ,naki_next_discard AS (
        SELECT
            na.game_id
            ,na.round_index
            ,na.player
            ,na.naki_index
            ,hs.shanten AS shanten_after
            ,ROW_NUMBER() OVER (
                PARTITION BY na.game_id, na.round_index, na.player, na.naki_index
                ORDER BY hs.action_index
            ) AS rn
        FROM
            naki_actions AS na
            INNER JOIN {{ ref('stg_hand_states') }} AS hs
                ON na.game_id = hs.game_id
                AND na.round_index = hs.round_index
                AND na.player = hs.player
                AND hs.action_type = 'discard'
                AND hs.action_index > na.naki_index
    )

SELECT
    game_id
    ,round_index
    ,player
    ,COUNT(*) AS total_naki
    ,COUNTIF(shanten_after >= 3) AS toonaki_count
FROM
    naki_next_discard
WHERE
    rn = 1
GROUP BY
    game_id
    ,round_index
    ,player
