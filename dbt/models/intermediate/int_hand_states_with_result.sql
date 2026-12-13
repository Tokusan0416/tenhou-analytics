-- 巡目別手牌状態に局の結果を付与
-- 1行=1巡目×1プレイヤー（discardアクション時点）
-- シャンテン分析のヒートマップ等で使用
SELECT
    ht.game_id
    ,ht.round_index
    ,ht.player
    ,ht.is_me
    ,ht.turn
    ,ht.shanten
    ,ht.is_tenpai
    ,rps.game_date
    ,rps.is_agari
    ,rps.is_houjuu
    ,rps.score_change
    ,rps.agari_ten
    ,rps.houjuu_ten
    ,rps.is_reach
    ,rps.is_naki
    ,rps.is_dealer
FROM
    {{ ref('int_hand_states_turn') }} AS ht
    INNER JOIN {{ ref('fct_round_player_stats') }} AS rps
        ON ht.game_id = rps.game_id
        AND ht.round_index = rps.round_index
        AND ht.player = rps.player_seat
