"""
executor.py — 根据规划步骤调用 LLM 选择工具，再由 dispatch 执行
"""

import json
import logging
from config import call_llm
from tools import TOOL_SCHEMAS, dispatch

logger = logging.getLogger(__name__)


def execute_step(step: dict, context: list) -> dict:
    """
    执行单个研究步骤：
    1. 构造消息，让 LLM 通过 tool_choice 选择并填充工具参数
    2. 解析 tool_calls，调用 dispatch 执行实际工具
    3. 工具失败时记录错误，不崩溃

    返回结构：
    {
        "step":      int,
        "goal":      str,
        "tool_used": str,
        "params":    dict,
        "result":    any,
        "error":     str | None,
    }
    """
    step_num  = step.get("step", "?")
    goal      = step.get("goal") or step.get("description") or step.get("objective") or ""
    hint_tool = step.get("tool", "")
    hint_params = step.get("params", {})

    # 构建上下文摘要（避免 token 过多）
    context_summary = _summarize_context(context)

    system_msg = (
        "你是一名金融数据分析师。根据当前研究步骤目标，选择合适的工具并填写参数来收集所需数据。"
        "只调用一次工具。如果已有足够数据无需再调工具，可直接回答。"
    )

    user_content = f"""当前研究步骤：
目标：{goal}
建议工具：{hint_tool}
建议参数：{json.dumps(hint_params, ensure_ascii=False)}

已收集的上下文：
{context_summary}

请调用合适的工具收集数据。"""

    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user",   "content": user_content},
    ]

    try:
        response = call_llm(messages, tools=TOOL_SCHEMAS, tool_choice="auto", temperature=0.1)
        msg = response.choices[0].message

        # ── 有 tool_calls ──────────────────────────────────────────────────
        if msg.tool_calls:
            tc = msg.tool_calls[0]
            tool_name = tc.function.name
            try:
                params = json.loads(tc.function.arguments)
            except json.JSONDecodeError:
                params = hint_params  # 回退到建议参数

            tool_result = dispatch(tool_name, params)

            return {
                "step":      step_num,
                "goal":      goal,
                "tool_used": tool_name,
                "params":    params,
                "result":    tool_result.get("result"),
                "error":     tool_result.get("error"),
            }

        # ── LLM 直接回复（无工具调用）────────────────────────────────────
        direct_answer = msg.content or "（无工具调用，LLM 直接回复）"

        # 若有建议工具，尝试用建议参数直接执行
        if hint_tool and hint_params:
            logger.info(f"[Executor] 步骤 {step_num}：LLM 未调用工具，使用建议参数直接执行 {hint_tool}")
            tool_result = dispatch(hint_tool, hint_params)
            return {
                "step":      step_num,
                "goal":      goal,
                "tool_used": hint_tool,
                "params":    hint_params,
                "result":    tool_result.get("result"),
                "error":     tool_result.get("error"),
            }

        return {
            "step":      step_num,
            "goal":      goal,
            "tool_used": "none",
            "params":    {},
            "result":    direct_answer,
            "error":     None,
        }

    except Exception as e:
        logger.error(f"[Executor] 步骤 {step_num} 执行失败：{e}")

        # 尝试用建议参数兜底
        if hint_tool and hint_params:
            try:
                tool_result = dispatch(hint_tool, hint_params)
                return {
                    "step":      step_num,
                    "goal":      goal,
                    "tool_used": hint_tool,
                    "params":    hint_params,
                    "result":    tool_result.get("result"),
                    "error":     tool_result.get("error"),
                }
            except Exception as e2:
                logger.error(f"[Executor] 兜底执行也失败：{e2}")

        return {
            "step":      step_num,
            "goal":      goal,
            "tool_used": hint_tool or "unknown",
            "params":    hint_params,
            "result":    None,
            "error":     str(e),
        }


def _summarize_context(context: list, max_items: int = 8) -> str:
    """将已执行结果压缩为简短摘要，避免 token 过量。"""
    if not context:
        return "（暂无）"

    lines = []
    for item in context[-max_items:]:
        tool   = item.get("tool_used", "?")
        goal   = item.get("goal", "")
        err    = item.get("error")
        result = item.get("result")
        params = item.get("params", {})

        if err:
            lines.append(f"- [{tool}] ❌ {err}")
        elif result is not None:
            result_str = json.dumps(result, ensure_ascii=False)
            # 对 compare_companies 保留更多内容（含两家公司数据）
            limit = 800 if tool == "compare_companies" else 400
            if len(result_str) > limit:
                result_str = result_str[:limit] + "..."
            param_str = ", ".join(f"{k}={v}" for k, v in params.items()) if params else ""
            lines.append(f"- [{tool}({param_str})] {goal} → {result_str}")
        else:
            lines.append(f"- [{tool}] {goal} → 无数据")

    return "\n".join(lines)
