Streamlitダッシュボードをローカルで起動する。

1. ポート8501で既存のStreamlitプロセスがあれば停止する
2. `uv run streamlit run apps/mahjong-dashboard/app.py --server.port 8501 --server.headless true` をバックグラウンドで実行する
3. `http://localhost:8501` で確認できることを伝える
