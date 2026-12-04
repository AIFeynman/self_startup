"""假的 agy --input-format stream-json：每行一条 {"event":"user",...}，回 init / agent_response / result，usage 按进程累计（和真 agy 一样）。
回答 = 「答:」+ 最后一段（--- 之后）；ECHO 原样回整条消息；FAIL 这一轮出错；DIE 退出进程；SLOW 晚点答。"""
import json
import sys
import time
import uuid

conv, tin, tcache, turn = str(uuid.uuid4()), 0, 0, 0


def send(o):
    sys.stdout.write(json.dumps(o, ensure_ascii=False) + "\n")
    sys.stdout.flush()


for line in sys.stdin:
    m = json.loads(line)
    text = m["message"]["content"][0]["text"]
    if "DIE" in text:
        sys.exit(3)
    if "SLOW" in text:
        time.sleep(0.4)
    if turn == 0:
        send({"event": "init", "conversation_id": conv})
    turn += 1
    tin, tcache = tin + (1000 if turn == 1 else 100), tcache + (0 if turn == 1 else 900)
    u = {"input_tokens": tin, "output_tokens": 3 * turn, "thinking_tokens": 0, "cache_read_tokens": tcache}
    if "FAIL" in text:
        send({"event": "result", "result": {"conversation_id": conv, "status": "ERROR", "response": "", "error": "boom", "usage": u}})
        continue
    ans = text if "ECHO" in text else "答:" + text.rsplit("---\n\n", 1)[-1]
    send({"event": "step_update", "step_update": {"conversation_id": conv, "step_index": 1, "state": "ACTIVE", "step_type": "agent_response", "text_delta": ans}})
    send({"event": "step_update", "step_update": {"conversation_id": conv, "step_index": 1, "state": "DONE", "step_type": "agent_response", "text_delta": ""}})
    send({"event": "result", "result": {"conversation_id": conv, "status": "SUCCESS", "response": ans, "usage": u}})
