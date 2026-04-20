"""
agent.py — 核心六步 Agent 循环
PLAN → EXECUTE → AGGREGATE → REFLECT → REFINE → OUTPUT
"""

import json
import logging
from config import call_llm, MAX_ITERATIONS, CONFIDENCE_THRESHOLD
import planner
import executor
import reflector

logger = logging.getLogger(__name__)

# ANSI 颜色码
C_RESET  = "\033[0m"
C_BOLD   = "\033[1m"
C_CYAN   = "\033[96m"
C_GREEN  = "\033[92m"
C_YELLOW = "\033[93m"
C_RED    = "\033[91m"
C_BLUE   = "\033[94m"
C_MAGENTA = "\033[95m"


# ═══════════════════════════════════════════════════════════════════════════════
# 主循环
# ═══════════════════════════════════════════════════════════════════════════════

def run(question: str, verbose: bool = True) -> str:
    """
    执行完整的金融研究 Agent 循环，返回 Markdown 格式报告。

    六步循环：
    1. PLAN     — 将问题拆解为 3-5 个研究步骤
    2. EXECUTE  — 逐步调用工具收集数据
    3. AGGREGATE — 汇总所有工具结果（context 本身即聚合）
    4. REFLECT  — 评估数据完整性与置信度
    5. REFINE   — 若不充分，生成补充步骤并回到 EXECUTE
    6. OUTPUT   — 生成结构化 Markdown 报告
    """

    # ── 1. PLAN ────────────────────────────────────────────────────────────
    _print_header("[规划] 将问题拆解为研究步骤...", C_CYAN, verbose)

    steps = planner.plan(question)

    for s in steps:
        _print(f"  步骤{s['step']}：{s['goal']}  ({s.get('tool', '?')})", C_BLUE, verbose)

    context: list[dict] = []
    reflection: dict = {}

    # ── 主迭代循环 ──────────────────────────────────────────────────────────
    for iteration in range(1, MAX_ITERATIONS + 1):
        if iteration > 1:
            _print_header(f"\n[精炼] 第 {iteration} 轮补充研究...", C_YELLOW, verbose)

        # ── 2. EXECUTE ────────────────────────────────────────────────────
        _print_header(f"\n[执行] 开始执行 {len(steps)} 个研究步骤", C_CYAN, verbose)

        for step in steps:
            step_num = step.get("step", "?")
            goal     = step.get("goal") or step.get("description") or step.get("objective") or ""
            tool     = step.get("tool", "?")

            _print(f"\n  [{step_num}] {goal}", C_BLUE, verbose)
            _print(f"       → 调用 {tool}...", "", verbose)

            result = executor.execute_step(step, context)
            context.append(result)

            # 打印执行结果
            if result.get("error"):
                _print(f"       ✗ 错误：{result['error']}", C_RED, verbose)
            else:
                summary = _result_summary(result)
                _print(f"       ✓ {summary}", C_GREEN, verbose)

        # ── 3. AGGREGATE（context 本身即聚合，无需额外操作）───────────────

        # ── 4. REFLECT ────────────────────────────────────────────────────
        _print_header("\n[反思] 检查答案完整性...", C_MAGENTA, verbose)

        reflection = reflector.reflect(question, context)
        conf       = reflection.get("confidence", 0.0)
        complete   = reflection.get("complete", False)
        missing    = reflection.get("missing", "")
        summary    = reflection.get("summary", "")

        conf_color = C_GREEN if conf >= CONFIDENCE_THRESHOLD else C_YELLOW
        _print(f"  置信度：{conf_color}{conf:.2f}{C_RESET}  完整：{'✓' if complete else '✗'}", "", verbose)
        if summary:
            _print(f"  摘要：{summary}", "", verbose)

        # ── 5. REFINE 或提前退出 ──────────────────────────────────────────
        if complete and conf >= CONFIDENCE_THRESHOLD:
            _print(f"\n  {C_GREEN}✓ 数据已充分，停止迭代（第 {iteration} 轮）{C_RESET}", "", verbose)
            break

        if iteration < MAX_ITERATIONS:
            if missing and missing != "无":
                _print(f"\n  缺少信息：{missing}", C_YELLOW, verbose)
                steps = _generate_followup_steps(question, missing, context, iteration)
                if not steps:
                    _print("  无法生成补充步骤，终止循环。", C_YELLOW, verbose)
                    break
            else:
                _print("  数据尚不充分，但未发现明确缺口，终止循环。", C_YELLOW, verbose)
                break
        else:
            _print(f"\n  已达最大迭代次数 {MAX_ITERATIONS}，终止循环。", C_YELLOW, verbose)

    # ── 6. OUTPUT ─────────────────────────────────────────────────────────
    _print_header("\n[生成报告] 正在生成最终分析报告...", C_CYAN, verbose)
    report = _generate_report(question, context, reflection)
    return report


# ═══════════════════════════════════════════════════════════════════════════════
# 补充步骤生成
# ═══════════════════════════════════════════════════════════════════════════════

def _generate_followup_steps(question: str, missing: str, context: list, iteration: int) -> list[dict]:
    """让 LLM 根据缺失信息生成 1-3 个补充研究步骤。"""
    from tools import TOOL_FUNCTIONS

    already_done = [c.get("goal", "") for c in context]
    tools_available = list(TOOL_FUNCTIONS.keys())

    messages = [
        {"role": "system", "content": (
            "你是金融研究规划师。根据已完成的研究和缺失信息，生成 1-3 个补充研究步骤。"
            "步骤格式与之前相同，以 JSON 列表输出，不要其他文字。"
            f"可用工具：{tools_available}"
        )},
        {"role": "user", "content": (
            f"原始问题：{question}\n"
            f"已完成步骤：{json.dumps(already_done, ensure_ascii=False)}\n"
            f"缺少信息：{missing}\n"
            f"当前是第 {iteration} 轮迭代。\n"
            "请生成补充研究步骤："
        )},
    ]

    try:
        response = call_llm(messages, temperature=0.2)
        raw = response.choices[0].message.content.strip()

        import re
        raw = re.sub(r"```(?:json)?\s*", "", raw)
        raw = re.sub(r"```", "", raw).strip()

        steps = json.loads(raw) if raw.startswith("[") else []
        if not steps:
            match = re.search(r"\[.*\]", raw, re.DOTALL)
            if match:
                steps = json.loads(match.group())

        # 重新编号
        for i, s in enumerate(steps, start=len(context) + 1):
            s["step"] = i

        return steps[:3]  # 最多 3 个补充步骤
    except Exception as e:
        logger.error(f"[Agent] 补充步骤生成失败：{e}")
        return []


# ═══════════════════════════════════════════════════════════════════════════════
# 报告生成
# ═══════════════════════════════════════════════════════════════════════════════

def _generate_report(question: str, context: list, reflection: dict) -> str:
    """调用 LLM 生成结构化 Markdown 研究报告。"""
    conf    = reflection.get("confidence", 0.0)
    summary = reflection.get("summary", "")

    # 构建数据摘要
    data_parts = []
    sources    = []

    for item in context:
        tool   = item.get("tool_used", "unknown")
        params = item.get("params", {})
        result = item.get("result")
        error  = item.get("error")

        if error:
            data_parts.append(f"[{tool}] ❌ {error}")
        elif result is not None:
            result_str = json.dumps(result, ensure_ascii=False)
            data_parts.append(f"[{tool}({_params_str(params)})] {result_str}")
            sources.append(f"- `{tool}({_params_str(params)})`")

    data_text = "\n".join(data_parts)
    sources_text = "\n".join(sources) if sources else "- 无成功调用"

    messages = [
        {"role": "system", "content": (
            "你是一名专业的金融研究分析师。根据收集到的数据，为用户提供详细、有洞见的金融研究报告。"
            "报告必须：\n"
            "1. 以 Markdown 格式输出\n"
            "2. 所有结论必须有数据支撑，引用具体数字\n"
            "3. 保持客观，指出风险与不确定性\n"
            "4. 语言清晰，适合投资者阅读\n"
            "报告结构：执行摘要、核心发现（带数据）、数据来源、置信度说明、免责声明"
        )},
        {"role": "user", "content": (
            f"研究问题：{question}\n\n"
            f"已收集数据：\n{data_text}\n\n"
            f"研究摘要：{summary}\n"
            f"置信度：{conf:.2f}\n\n"
            f"数据来源列表：\n{sources_text}\n\n"
            "请生成完整的金融研究报告（Markdown 格式）："
        )},
    ]

    try:
        response = call_llm(messages, temperature=0.4)
        llm_report = response.choices[0].message.content.strip()
    except Exception as e:
        logger.error(f"[Agent] 报告生成失败：{e}")
        llm_report = f"*报告生成失败：{e}*\n\n**已收集数据摘要：**\n{data_text}"

    # 追加数据来源和免责声明（防止 LLM 遗漏）
    if "免责声明" not in llm_report and "不构成投资建议" not in llm_report:
        llm_report += "\n\n---\n*本报告由 AI 生成，不构成投资建议。*"

    if "数据来源" not in llm_report:
        llm_report += f"\n\n## 数据来源\n{sources_text}"

    if "置信度" not in llm_report:
        llm_report += f"\n\n## 置信度\n{conf:.2f} / 1.0"

    return llm_report


# ═══════════════════════════════════════════════════════════════════════════════
# 辅助函数
# ═══════════════════════════════════════════════════════════════════════════════

def _result_summary(result: dict) -> str:
    """生成执行结果的单行摘要。"""
    tool    = result.get("tool_used", "?")
    data    = result.get("result")
    params  = result.get("params", {})

    if data is None:
        return f"{tool} → 无数据"

    # 针对不同工具生成友好摘要
    if tool == "get_stock_price" and isinstance(data, dict):
        ticker = data.get("ticker", "?")
        price  = data.get("close", "?")
        return f"{ticker}：${price}"

    if tool == "calculate_ratio" and isinstance(data, dict):
        ratio  = data.get("ratio", "?")
        value  = data.get("value", "?")
        unit   = data.get("unit", "x")
        ticker = data.get("ticker", "?")
        return f"{ticker} {ratio}：{value}{unit}"

    if tool == "compare_companies" and isinstance(data, dict):
        a = data.get("ticker_a", "?")
        b = data.get("ticker_b", "?")
        n = len(data.get("comparison", {}))
        return f"{a} vs {b}：{n} 项指标对比完成"

    if tool == "search_news" and isinstance(data, dict):
        count = data.get("count", 0)
        return f"找到 {count} 条新闻"

    if tool == "get_financial_statements" and isinstance(data, dict):
        stmt_type = data.get("statement_type", "?")
        period    = data.get("period", "?")
        rows      = len(data.get("data", {}))
        return f"{stmt_type} ({period})：{rows} 行数据"

    # 通用摘要
    raw = json.dumps(data, ensure_ascii=False)
    return raw[:120] + ("..." if len(raw) > 120 else "")


def _params_str(params: dict) -> str:
    """将参数字典格式化为简短字符串。"""
    if not params:
        return ""
    parts = [f"{k}={v!r}" for k, v in params.items()]
    s = ", ".join(parts)
    return s[:60] + ("..." if len(s) > 60 else "")


def _print(msg: str, color: str = "", verbose: bool = True):
    if verbose:
        print(f"{color}{msg}{C_RESET}" if color else msg)


def _print_header(msg: str, color: str = C_CYAN, verbose: bool = True):
    if verbose:
        print(f"\n{color}{C_BOLD}{msg}{C_RESET}")
