新しい対局データをdata/からGCS経由でBigQueryにロードし、dbtモデルを更新する。

1. `uv run tenhou-upload data/` でdata/内のmjlogファイルをGCSにアップロード
2. `uv run tenhou-load --source gcs` でGCSからBigQueryにロード（差分のみ）
3. `cd dbt && uv run --group dbt dbt run --profiles-dir .` でdbtモデルを更新
4. 各ステップの結果を表示する
