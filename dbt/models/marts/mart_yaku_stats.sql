-- 役別のアガリ回数集計
-- int_yaku_explodedを参照（役名正規化・ドラ系除外済み）
WITH
    yaku_with_category AS (
        SELECT
            player_name
            ,is_me
            ,is_naki
            ,yaku_name
            ,han
            -- 役のカテゴリ
            ,CASE
                WHEN yaku_name IN ('東', '南', '西', '北')
                    THEN CASE
                        WHEN yaku_name = yaku_name THEN '風牌'
                        ELSE '風牌'
                    END
                WHEN yaku_name IN ('白', '發', '中') THEN '三元牌'
                WHEN yaku_name IN ('立直', '一発', '門前清自摸和', '平和', '一盃口', '二盃口', '七対子') THEN '門前系'
                WHEN yaku_name IN ('断么九', '三色同順', '一気通貫', '混全帯么九', '純全帯么九', '混一色', '清一色', '対々和', '三暗刻', '混老頭', '小三元', '三色同刻') THEN 'その他'
                ELSE 'その他'
            END AS yaku_category
            -- 門前/副露の判定（副露で翻数が下がる役）
            ,CASE
                WHEN yaku_name IN ('三色同順', '一気通貫', '混全帯么九', '純全帯么九', '混一色', '清一色')
                    THEN CASE WHEN is_naki THEN '副露' ELSE '門前' END
                ELSE NULL
            END AS menzen_furo
        FROM
            {{ ref('int_yaku_exploded') }}
    )

SELECT
    player_name
    ,is_me
    ,yaku_name
    ,yaku_category
    ,menzen_furo
    ,COUNT(*) AS yaku_count
    ,ROUND(AVG(han), 1) AS avg_han
    ,MIN(han) AS min_han
    ,MAX(han) AS max_han
FROM
    yaku_with_category
GROUP BY
    player_name
    ,is_me
    ,yaku_name
    ,yaku_category
    ,menzen_furo
ORDER BY
    player_name
    ,yaku_count DESC
