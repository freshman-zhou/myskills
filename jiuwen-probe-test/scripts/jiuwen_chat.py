# Drive one turn through JiuwenSwarm's Gateway Web HTTP API (the real app path):
# health -> create a session -> one chat completion (SSE) -> history.
# Env: JIUWEN_BASE (default http://127.0.0.1:19000, the WebChannel HTTP port),
#      JIUWEN_QUERY (default "reply with exactly: pong").
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("JIUWEN_BASE", "http://127.0.0.1:19000").rstrip("/")
QUERY = os.environ.get("JIUWEN_QUERY", "reply with exactly: pong")


def call(method: str, path: str, body=None, accept: str = "application/json", timeout: int = 120):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", "Accept": accept},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


status, text = call("GET", "/api/v1/health")
print(f"health {status}: {text[:200]}")
if status != 200:
    sys.exit("gateway not reachable")

status, text = call("POST", "/api/v1/sessions", {})
try:
    session_id = str(json.loads(text).get("data", {}).get("session_id") or "")
except ValueError:
    session_id = ""
print(f"session.create {status}: {session_id or text[:300]}")
if not session_id:
    sys.exit("no session_id")

status, text = call(
    "POST",
    "/api/v1/chat/completions",
    {"session_id": session_id, "query": QUERY, "enable_streaming": True},
    accept="text/event-stream",
    timeout=600,
)
print(f"chat.completions {status} ({len(text)} chars of SSE)")
print(text[:1500])

status, text = call("GET", f"/api/v1/sessions/{session_id}/history")
print(f"history {status}: {text[:600]}")
