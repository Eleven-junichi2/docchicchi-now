from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, time
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

app = FastAPI(title="どっちっち・なう")
tz = ZoneInfo("Asia/Tokyo")

QUESTIONS = [
        {
                "id": "morning-breakfast",
                "start": time(7, 0),
                "end": time(11, 0),
                "title": "朝食は？",
                "left": "パン",
                "right": "ご飯",
        },
        {
                "id": "lunch-mood",
                "start": time(11, 0),
                "end": time(14, 0),
                "title": "ランチの気分は？",
                "left": "ガッツリ肉",
                "right": "ヘルシー魚",
        },
        {
                "id": "night-bath",
                "start": time(19, 0),
                "end": time(23, 0),
                "title": "一日の終わりは？",
                "left": "お風呂派",
                "right": "シャワー派",
        },
]

votes: dict[str, dict[str, int]] = {
        q["id"]: {"left": 0, "right": 0} for q in QUESTIONS
}
voted_users: dict[str, set[str]] = {q["id"]: set() for q in QUESTIONS}
broadcast_event = asyncio.Event()


class VoteRequest(BaseModel):
        question_id: str
        side: str
        voter_id: str | None = None


def now_jst() -> datetime:
        return datetime.now(tz)


def current_question_id(current: datetime | None = None) -> str | None:
        current = current or now_jst()
        current_time = current.time()
        for q in QUESTIONS:
                if q["start"] <= current_time < q["end"]:
                        return q["id"]
        return None


def get_question(question_id: str) -> dict | None:
        for q in QUESTIONS:
                if q["id"] == question_id:
                        return q
        return None


def ratio(question_id: str) -> dict[str, float]:
        left = votes[question_id]["left"]
        right = votes[question_id]["right"]
        total = left + right
        if total == 0:
                return {"left": 50.0, "right": 50.0, "total": 0}
        return {
                "left": round(left / total * 100, 1),
                "right": round(right / total * 100, 1),
                "total": total,
        }


def scoreboard(question_id: str) -> dict:
        question = get_question(question_id)
        if question is None:
                raise HTTPException(status_code=404, detail="Question not found")
        stats = ratio(question_id)
        return {
                "question": question,
                "votes": votes[question_id],
                "ratio": stats,
                "trend": "left" if stats["left"] > stats["right"] else "right",
        }


def archive_payload() -> list[dict]:
        items = []
        for q in QUESTIONS:
                stat = ratio(q["id"])
                winner = "引き分け"
                if stat["left"] > stat["right"]:
                        winner = q["left"]
                elif stat["right"] > stat["left"]:
                        winner = q["right"]
                items.append(
                        {
                                "id": q["id"],
                                "title": q["title"],
                                "left": q["left"],
                                "right": q["right"],
                                "ratio": stat,
                                "winner": winner,
                        }
                )
        return items


def user_key(request: Request, voter_id: str | None) -> str:
        base = voter_id.strip() if voter_id else ""
        if base:
                return base
        host = request.client.host if request.client else "unknown"
        return f"ip:{host}"


INDEX_HTML = """
<!doctype html>
<html lang="ja">
<head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>どっちっち・なう</title>
    <style>
        :root {
            --left: #2563eb;
            --right: #ef4444;
            --bg1: #0f172a;
            --bg2: #111827;
            --text: #f8fafc;
        }
        * { box-sizing: border-box; }
        body {
            margin: 0;
            min-height: 100vh;
            color: var(--text);
            font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
            background:
                linear-gradient(90deg, color-mix(in oklab, var(--left), transparent 70%) 0 var(--left-r,50%), color-mix(in oklab, var(--right), transparent 70%) var(--left-r,50%) 100%),
                radial-gradient(1200px 600px at 50% -10%, #334155, var(--bg1));
            transition: background 0.35s ease;
        }
        .wrap { max-width: 980px; margin: 0 auto; padding: 28px 16px 56px; }
        .top { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
        .title { margin: 0; font-size: 1.1rem; opacity: .9; }
        a { color: #bfdbfe; text-decoration: none; }
        .card {
            margin-top: 18px;
            background: rgba(15, 23, 42, 0.55);
            backdrop-filter: blur(6px);
            border: 1px solid rgba(148, 163, 184, 0.25);
            border-radius: 18px;
            padding: 20px;
        }
        h2 { margin: 4px 0 16px; font-size: 1.7rem; }
        .meta { font-size: .92rem; opacity: .9; margin-bottom: 8px; }
        .buttons { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
        button {
            border: none; border-radius: 14px; padding: 22px 14px;
            color: white; font-size: 1.15rem; font-weight: 700; cursor: pointer;
            transition: transform .12s ease, filter .2s ease;
        }
        button:active { transform: scale(1.04); }
        button[disabled] { opacity: .55; cursor: not-allowed; }
        .left { background: linear-gradient(140deg, #3b82f6, #1d4ed8); }
        .right { background: linear-gradient(140deg, #f87171, #dc2626); }
        .bar { margin-top: 16px; height: 30px; border-radius: 999px; overflow: hidden; display: flex; background: #334155; }
        .bar > div { display:flex; align-items:center; justify-content:center; font-weight: 700; font-size:.9rem; }
        .bar-left { background: var(--left); width: 50%; }
        .bar-right { background: var(--right); width: 50%; }
        .trend { margin-top: 12px; font-size: .95rem; }
        .pulse { animation: pop .24s ease; }
        @keyframes pop {
            0% { transform: scale(1); }
            45% { transform: scale(1.07); }
            100% { transform: scale(1); }
        }
        .notice { margin-top: 14px; opacity: .95; font-size: .9rem; }
        .down { margin-top: 10px; font-size: 0.85rem; opacity: .75; }
    </style>
</head>
<body>
    <main class="wrap">
        <div class="top">
            <h1 class="title">どっちっち・なう / 二択ローテーション投票</h1>
            <a href="/archive">アーカイブを見る</a>
        </div>
        <section class="card">
            <div id="meta" class="meta"></div>
            <h2 id="question">読み込み中...</h2>
            <div class="buttons">
                <button id="leftBtn" class="left"></button>
                <button id="rightBtn" class="right"></button>
            </div>
            <div id="bar" class="bar">
                <div id="barLeft" class="bar-left">50%</div>
                <div id="barRight" class="bar-right">50%</div>
            </div>
            <div id="trend" class="trend"></div>
            <div id="notice" class="notice"></div>
            <div id="countdown" class="down"></div>
        </section>
    </main>

    <script>
        const uidKey = "docchicchi_voter_id";
        let current = null;
        let votedSet = new Set(JSON.parse(localStorage.getItem("docchicchi_voted") || "[]"));

        function uuidv4() {
            return ([1e7]+-1e3+-4e3+-8e3+-1e11).replace(/[018]/g, c =>
                (c ^ crypto.getRandomValues(new Uint8Array(1))[0] & 15 >> c / 4).toString(16)
            );
        }

        function voterId() {
            let id = localStorage.getItem(uidKey);
            if (!id) {
                id = uuidv4();
                localStorage.setItem(uidKey, id);
            }
            return id;
        }

        function saveVoted(questionId) {
            votedSet.add(questionId);
            localStorage.setItem("docchicchi_voted", JSON.stringify([...votedSet]));
        }

        function updateCountdown(end) {
            const el = document.getElementById("countdown");
            const timer = setInterval(() => {
                const now = new Date();
                const endDate = new Date(end);
                const diff = endDate - now;
                if (diff <= 0) {
                    clearInterval(timer);
                    el.textContent = "次の問いへ切替中...";
                    return;
                }
                const m = Math.floor(diff / 60000);
                const s = Math.floor((diff % 60000) / 1000);
                el.textContent = `この問いの終了まで ${m}分${String(s).padStart(2, "0")}秒`;
            }, 1000);
        }

        function render(payload) {
            const q = payload.question;
            current = payload;

            document.getElementById("meta").textContent = `${q.start} - ${q.end} / 現在開催中`;
            document.getElementById("question").textContent = q.title;
            document.getElementById("leftBtn").textContent = q.left;
            document.getElementById("rightBtn").textContent = q.right;

            const l = payload.ratio.left;
            const r = payload.ratio.right;
            const barLeft = document.getElementById("barLeft");
            const barRight = document.getElementById("barRight");
            barLeft.style.width = `${l}%`;
            barRight.style.width = `${r}%`;
            barLeft.textContent = `${l}%`;
            barRight.textContent = `${r}%`;
            document.body.style.setProperty("--left-r", `${l}%`);

            const trendText = l === r ? "勢いは拮抗中" : (payload.trend === "left" ? `${q.left} が優勢` : `${q.right} が優勢`);
            document.getElementById("trend").textContent = `${trendText} / 総投票数 ${payload.ratio.total}`;

            const already = votedSet.has(q.id);
            document.getElementById("leftBtn").disabled = already;
            document.getElementById("rightBtn").disabled = already;
            document.getElementById("notice").textContent = already ? "この問いには投票済みです。次のローテーションを待ってください。" : "どちらかをタップして投票";

            const now = new Date();
            const [eh, em] = q.end.split(":").map(Number);
            const end = new Date(now.getFullYear(), now.getMonth(), now.getDate(), eh, em, 0);
            updateCountdown(end.toISOString());
        }

        async function loadCurrent() {
            const res = await fetch("/api/current");
            if (!res.ok) {
                document.getElementById("question").textContent = "現在開催中の問いはありません";
                document.getElementById("notice").textContent = "07:00-11:00 / 11:00-14:00 / 19:00-23:00 に開催";
                document.getElementById("leftBtn").disabled = true;
                document.getElementById("rightBtn").disabled = true;
                return;
            }
            render(await res.json());
        }

        async function vote(side) {
            if (!current) return;
            const res = await fetch("/api/vote", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({
                    question_id: current.question.id,
                    side,
                    voter_id: voterId()
                })
            });
            if (res.ok) {
                saveVoted(current.question.id);
                document.getElementById("bar").classList.remove("pulse");
                void document.getElementById("bar").offsetWidth;
                document.getElementById("bar").classList.add("pulse");
            }
        }

        document.getElementById("leftBtn").onclick = () => vote("left");
        document.getElementById("rightBtn").onclick = () => vote("right");

        loadCurrent();
        const es = new EventSource("/api/stream");
        es.onmessage = (event) => {
            const data = JSON.parse(event.data);
            if (data.type === "current" && data.payload) {
                render(data.payload);
            }
        };
    </script>
</body>
</html>
"""


ARCHIVE_HTML = """
<!doctype html>
<html lang="ja">
<head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>どっちっち・なう / アーカイブ</title>
    <style>
        body {
            margin: 0;
            background: #0f172a;
            color: #e2e8f0;
            font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
        }
        .wrap { max-width: 980px; margin: 0 auto; padding: 28px 16px 40px; }
        .top { display:flex; justify-content:space-between; align-items:center; }
        a { color: #93c5fd; text-decoration: none; }
        .grid { display:grid; gap: 12px; margin-top: 14px; }
        .item {
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 12px;
            padding: 14px;
        }
        .winner { color: #facc15; font-weight: 700; }
        .rate { margin-top: 6px; opacity: .9; }
    </style>
</head>
<body>
    <main class="wrap">
        <div class="top">
            <h1>アーカイブ</h1>
            <a href="/">メイン画面へ</a>
        </div>
        <div id="list" class="grid"></div>
    </main>
    <script>
        async function loadArchive() {
            const res = await fetch("/api/archive");
            const data = await res.json();
            const list = document.getElementById("list");
            list.innerHTML = "";
            data.items.forEach(item => {
                const div = document.createElement("div");
                div.className = "item";
                div.innerHTML = `
                    <h3>${item.title}</h3>
                    <div>${item.left} vs ${item.right}</div>
                    <div class="rate">${item.left}: ${item.ratio.left}% / ${item.right}: ${item.ratio.right}%（計${item.ratio.total}票）</div>
                    <div class="winner">勝敗: ${item.winner}</div>
                `;
                list.appendChild(div);
            });
        }
        loadArchive();
    </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
        return HTMLResponse(content=INDEX_HTML)


@app.get("/archive", response_class=HTMLResponse)
async def archive_page() -> HTMLResponse:
        return HTMLResponse(content=ARCHIVE_HTML)


@app.get("/api/current")
async def api_current() -> dict:
        question_id = current_question_id()
        if question_id is None:
                raise HTTPException(status_code=404, detail="No active question")
        payload = scoreboard(question_id)
        payload["question"] = {
                **payload["question"],
                "start": payload["question"]["start"].strftime("%H:%M"),
                "end": payload["question"]["end"].strftime("%H:%M"),
        }
        return payload


@app.post("/api/vote")
async def api_vote(body: VoteRequest, request: Request) -> dict:
        current_id = current_question_id()
        if current_id is None:
                raise HTTPException(status_code=400, detail="No active question now")
        if body.question_id != current_id:
                raise HTTPException(status_code=400, detail="Question already rotated")
        if body.side not in {"left", "right"}:
                raise HTTPException(status_code=400, detail="Invalid side")

        key = user_key(request, body.voter_id)
        if key in voted_users[current_id]:
                raise HTTPException(status_code=409, detail="Already voted")

        voted_users[current_id].add(key)
        votes[current_id][body.side] += 1
        broadcast_event.set()
        return {"ok": True, "score": scoreboard(current_id)}


@app.get("/api/archive")
async def api_archive() -> dict:
        return {"items": archive_payload()}


@app.get("/api/stream")
async def api_stream() -> StreamingResponse:
        async def event_generator():
                previous_id = None
                while True:
                        active_id = current_question_id()
                        if active_id is not None:
                                payload = scoreboard(active_id)
                                payload["question"] = {
                                        **payload["question"],
                                        "start": payload["question"]["start"].strftime("%H:%M"),
                                        "end": payload["question"]["end"].strftime("%H:%M"),
                                }
                                yield f"data: {json.dumps({'type': 'current', 'payload': payload}, ensure_ascii=False)}\n\n"
                        elif previous_id is not None:
                                yield "data: {\"type\": \"current\", \"payload\": null}\n\n"
                        previous_id = active_id

                        try:
                                await asyncio.wait_for(broadcast_event.wait(), timeout=2.0)
                                broadcast_event.clear()
                        except TimeoutError:
                                pass

        return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.get("/api/health")
async def api_health() -> dict:
        return {"status": "ok", "server_time": now_jst().isoformat(), "session": str(uuid.uuid4())}
