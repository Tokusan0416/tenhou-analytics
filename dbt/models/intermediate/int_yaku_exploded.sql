-- 役別アガリの展開（1行=1局×1プレイヤー×1役）
-- agari_yakuのカンマ区切り文字列をUNNESTで展開し、役名と翻数に分離
-- ドラ系（ドラ/裏ドラ/赤ドラ）は除外
-- 役牌・風牌のprefixを除去（「場風 東」→「東」、「役牌 白」→「白」等）
WITH
    exploded AS (
        SELECT
            rps.game_id
            ,rps.game_date
            ,rps.round_index
            ,rps.player_seat
            ,rps.player_name
            ,rps.is_me
            ,rps.is_dealer
            ,rps.is_naki
            ,rps.is_reach
            ,rps.agari_ten
            ,rps.agari_han
            ,SPLIT(yaku_entry, ':')[OFFSET(0)] AS yaku_name_raw
            ,CAST(SPLIT(yaku_entry, ':')[OFFSET(1)] AS INT64) AS han
        FROM
            {{ ref('fct_round_player_stats') }} AS rps
            ,UNNEST(SPLIT(rps.agari_yaku, ',')) AS yaku_entry
        WHERE
            rps.is_agari
            AND rps.agari_yaku IS NOT NULL
    )

SELECT
    game_id
    ,game_date
    ,round_index
    ,player_seat
    ,player_name
    ,is_me
    ,is_dealer
    ,is_naki
    ,is_reach
    ,agari_ten
    ,agari_han
    ,han
    -- prefix除去: 「場風 東」→「東」、「自風 南」→「南」、「役牌 白」→「白」
    ,CASE
        WHEN STARTS_WITH(yaku_name_raw, '場風 ') THEN SUBSTR(yaku_name_raw, 4)
        WHEN STARTS_WITH(yaku_name_raw, '自風 ') THEN SUBSTR(yaku_name_raw, 4)
        WHEN STARTS_WITH(yaku_name_raw, '役牌 ') THEN SUBSTR(yaku_name_raw, 4)
        ELSE yaku_name_raw
    END AS yaku_name
FROM
    exploded
WHERE
    yaku_name_raw NOT IN ('ドラ', '裏ドラ', '赤ドラ')
