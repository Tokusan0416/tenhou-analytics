-- 親連チャン判定
-- 親番の局で、次の局も同じプレイヤーが親かどうか
WITH
    dealer_rounds AS (
        SELECT
            game_id
            ,round_index
            ,dealer
            ,LEAD(dealer) OVER (
                PARTITION BY game_id
                ORDER BY round_index
            ) AS next_dealer
        FROM
            {{ ref('fct_rounds') }}
    )

SELECT
    game_id
    ,round_index
    ,dealer AS player
    ,next_dealer IS NOT NULL AND next_dealer = dealer AS is_renchan
FROM
    dealer_rounds
