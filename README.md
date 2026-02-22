# docchicchi-now
どっちっち・なう（二択ローテーション投票）プロトタイプ

`docs/requirements.md` に基づいた FastAPI プロトタイプです。

## 実装済み機能

- 時間帯で問いが切り替わるローテーション（朝・昼・晩）
- ログイン不要の二択投票（同一問いに対して1人1票）
- 投票比率の即時反映
- SSE（Server-Sent Events）によるリアルタイム更新
- メイン画面（投票 + 比率グラフ + トレンド表示）
- アーカイブ画面（過去問いの勝敗一覧）

## 起動方法

```bash
uv run fastapi dev main.py
```

または:

```bash
python -m uvicorn main:app --reload
```

ブラウザで以下へアクセス:

- メイン: `http://127.0.0.1:8000/`
- アーカイブ: `http://127.0.0.1:8000/archive`

## 備考

- データはメモリ保持のため、サーバー再起動でリセットされます。
- 重複投票判定は `voter_id`（フロントの localStorage 生成ID）または IP を利用します。