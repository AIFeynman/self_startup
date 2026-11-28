"""把 verl 控制台日志里的 "step:12 - ..." 改写成 "(12/60) step:12 - ..."，ss.train_live 靠 (当前/总数) 识别训练步。
用法：python -m verl.trainer.main_ppo ... 2>&1 | python -u step_tag.py 60"""
import re
import sys

total = sys.argv[1] if len(sys.argv) > 1 else "?"
for line in sys.stdin:
    m = re.search(r"\bstep:(\d+) - ", line)
    sys.stdout.write(f"({m[1]}/{total}) {line}" if m else line)
    sys.stdout.flush()
