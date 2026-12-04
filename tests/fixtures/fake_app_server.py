"""假的 codex app-server：按 JSON-RPC 回 initialize / thread/start / turn/start。
回答 = baseInstructions 里的前缀 + 问题；问题里有 SLOW 就晚一点答（测并发不串）；FAIL 让这一轮失败；DIE 直接退出进程。"""
import json
import sys
import threading
import time

lock = threading.Lock()
threads = {}


def send(o):
    with lock:
        sys.stdout.write(json.dumps(o) + "\n")
        sys.stdout.flush()


def turn(tid, text):
    if "SLOW" in text:
        time.sleep(0.5)
    if "DIE" in text:
        sys.stdout.flush()
        import os
        os._exit(3)
    send({"jsonrpc": "2.0", "method": "turn/started", "params": {"threadId": tid}})
    if "FAIL" in text:
        send({"jsonrpc": "2.0", "method": "turn/completed", "params": {"threadId": tid, "turn": {"status": "failed", "error": {"message": "boom"}}}})
        return
    ans = threads[tid]["base"][:2] + (json.dumps(threads[tid], ensure_ascii=False) if text == "ECHO" else text)
    send({"jsonrpc": "2.0", "method": "item/completed", "params": {"threadId": tid, "item": {"type": "agentMessage", "text": ans}}})
    send({"jsonrpc": "2.0", "method": "thread/tokenUsage/updated",
          "params": {"threadId": tid, "tokenUsage": {"total": {"inputTokens": 100, "cachedInputTokens": 40, "outputTokens": 7}}}})
    send({"jsonrpc": "2.0", "method": "turn/completed", "params": {"threadId": tid, "turn": {"status": "completed"}}})


n = 0
for line in sys.stdin:
    m = json.loads(line)
    meth, i, p = m.get("method"), m.get("id"), m.get("params") or {}
    if meth == "initialize":
        send({"jsonrpc": "2.0", "id": i, "result": {}})
    elif meth == "thread/start":
        n += 1
        tid = f"t{n}"
        threads[tid] = {"model": p.get("model"), "base": p.get("baseInstructions", ""), "web": p["config"]["web_search"],
                        "sandbox": p.get("sandbox"), "ephemeral": p.get("ephemeral")}
        send({"jsonrpc": "2.0", "id": i, "result": {"thread": {"id": tid}}})
    elif meth == "turn/start":
        send({"jsonrpc": "2.0", "id": i, "result": {}})
        threading.Thread(target=turn, args=(p["threadId"], p["input"][0]["text"])).start()
