dbtモデルをローカルで再ビルド・テストする。

1. `cd dbt && uv run --group dbt dbt run --profiles-dir .` を実行してモデルを更新
2. 完了したら結果サマリ（PASS/ERROR/SKIP）を表示
3. エラーがあれば詳細を確認する
