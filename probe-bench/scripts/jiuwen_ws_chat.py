# Drive one chat turn through JiuwenSwarm's WebChannel WebSocket (workswarm >= 0.2.5;
# older builds serve the same chat over Web HTTP on 19002, see jiuwen_chat.py).
# Envelope: request  {"type": "req", "id": ..., "method": ..., "params": {...}, "is_stream": true}
#          response {"type": "res", "id": ..., "ok": true, "payload": {...}}
#          event    {"type": "event", "event": "chat.final", "payload": {...}}
# Env: JIUWEN_WS (default ws://127.0.0.1:19000/ws), JIUWEN_QUERY (default "reply with exactly: pong").
# Run with the host venv's python (it ships the `websockets` package).
import asyncio
import json
import os
import uuid

import websockets

URL = os.environ.get("JIUWEN_WS", "ws://127.0.0.1:19000/ws")
QUERY = os.environ.get("JIUWEN_QUERY", "reply with exactly: pong")


async def call(ws, method: str, params: dict, timeout: float = 30) -> dict:
    rid = uuid.uuid4().hex[:8]
    await ws.send(json.dumps({"type": "req", "id": rid, "method": method, "params": params}))
    while True:
        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout))
        if msg.get("type") == "res" and msg.get("id") == rid:
            return msg


def short(value, limit: int = 260) -> str:
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "..."


async def main() -> int:
    async with websockets.connect(URL, max_size=None) as ws:
        try:
            print("server hello:", short(await asyncio.wait_for(ws.recv(), 5)))
        except asyncio.TimeoutError:
            print("server hello: (none)")
        print("connection.status:", short(await call(ws, "connection.status", {})))
        created = await call(ws, "session.create", {})
        print("session.create:", short(created, 400))
        payload = created.get("payload") if isinstance(created.get("payload"), dict) else {}
        session_id = payload.get("session_id") or payload.get("id")
        if not session_id:
            print("no session id; stopping")
            return 1

        rid = uuid.uuid4().hex[:8]
        params = {"session_id": session_id, "content": QUERY, "mode": "agent"}
        await ws.send(
            json.dumps(
                {"type": "req", "id": rid, "method": "chat.send", "params": params, "is_stream": True}
            )
        )
        seen: list[str] = []
        while True:
            try:
                msg = json.loads(await asyncio.wait_for(ws.recv(), 180))
            except asyncio.TimeoutError:
                print("timed out waiting for the turn to finish; events:", seen)
                return 1
            if msg.get("type") == "res" and msg.get("id") == rid:
                print("chat.send response:", short(msg, 400))
                if not msg.get("ok", True):
                    return 1
                continue
            event = msg.get("event") or msg.get("method")
            if event and event not in seen:
                seen.append(event)
            if event in ("chat.final", "chat.error"):
                print(f"{event}:", short(msg.get("payload") or msg, 500))
                return 0
    return 0


raise SystemExit(asyncio.run(main()))
