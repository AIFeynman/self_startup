"""第 10 课的计算器工具。verl 训练时通过 actor_rollout_ref.rollout.multi_turn.function_tool_path 加载这个文件，
本机课里用同一个函数 load_function_tools_from_path 加载，两边是同一份代码。不依赖课程其他模块（云端 rollout worker 里也能直接执行）。"""
import re

from verl.tools.function_tool import function_tool


@function_tool("calculator")
def calculator(expression: str) -> str:
    """Evaluate an arithmetic expression.

    Args:
        expression: An arithmetic expression using only numbers and + - * / ( ) . , e.g. "(16 - 3 - 4) * 2".
    """
    if not re.fullmatch(r"[\d\s+\-*/().]+", expression or ""):
        return "error: only numbers and + - * / ( ) are allowed"
    try:
        v = eval(expression, {"__builtins__": {}}, {})
    except Exception as e:
        return f"error: {type(e).__name__}"
    return str(round(v, 6)) if isinstance(v, float) else str(v)
