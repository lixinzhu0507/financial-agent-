"""
reflector.py — 自我检查与答案质量评估
"""

import json
import re
import logging
from config import call_llm, CONFIDENCE_THRESHOLD

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一名严格的金融研究质量审核员。

根据原始问题和已收集的所有数据，评估以下四点，并以 JSON 格式输出：

1. complete（bool）：问题是否已得到充分回答？
2. confidence（float，0.0–1.0）：答案的置信度
3. missing（str）：还缺少哪些关键信息（如已完整则填 "无"）
4. summary（str）：当前数据的简要总结（2–3 句话）

评判标准：
- 数据必须有具体数字支撑，不能只有定性描述
- 若进行公司比较，两家公司的核心指标都需覆盖
- 若问题涉及投资建议，需有估值数据和近期新闻
- 置信度 >= 0.8 表示答案已充分

输出格式（只输出 JSON，不要其他文字）：
{
  "complete": true,
  "confidence": 0.85,
  "missing": "无",
  "summary": "已收集 NVDA 和 AMD 的股价、PE、ROE 数据，并搜索了近期新闻，数据基本完整。"
}"""


def reflect(question: str, context: list) -> dict:
    """
    审核当前研究结果是否充分回答了原始问题。
    返回：{"complete": bool, "confidence": float, "missing": str, "summary": str}
    """
    context_text = _format_context(context)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",   "content": (
            f"原始问题：{question}\n\n"
            f"已收集的数据：\n{context_text}\n\n"
            f"请评估数据完整性并输出 JSON。"
        )},
    ]

    try:
        response = call_llm(messages, temperature=0.1)
        raw = response.choices[0].message.content.strip()
        result = _parse_json_object(raw)
        if result and _validate_reflection(result):
            return result
        logger.warning(f"[Reflector] JSON 解析失败，使用默认评估。原始输出：{raw[:200]}")
    except Exception as e:
        logger.error(f"[Reflector] LLM 调用失败：{e}")

    # 回退：基于数据量给出保守估计
    return _fallback_reflection(context)


def _format_context(context: list) -> str:
    """将执行上下文格式化为可读文本。"""
    if not context:
        return "（尚无数据）"

    parts = []
    for item in context:
        tool   = item.get("tool_used", "unknown")
        goal   = item.get("goal", "")
        result = item.get("result")
        error  = item.get("error")

        if error:
            parts.append(f"[{tool}] {goal}\n  ❌ 错误：{error}")
        elif result is not None:
            result_str = json.dumps(result, ensure_ascii=False, indent=None)
            # compare_companies 含两家公司全量数据，给更大空间
            limit = 1200 if tool == "compare_companies" else 600
            if len(result_str) > limit:
                result_str = result_str[:limit] + "...(已截断)"
            parts.append(f"[{tool}] {goal}\n  ✓ 结果：{result_str}")
        else:
            parts.append(f"[{tool}] {goal}\n  ○ 无结果")

    return "\n\n".join(parts)


def _parse_json_object(text: str) -> dict:
    """从文本中提取 JSON 对象。"""
    # 去除 markdown 代码块
    text = re.sub(r"```(?:json)?\s*", "", text)
    text = re.sub(r"```", "", text).strip()

    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass

    # 提取第一个 {...} 块
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group())
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

    return {}


def _validate_reflection(data: dict) -> bool:
    """验证反思结果格式是否正确。"""
    required = {"complete", "confidence", "missing", "summary"}
    if not required.issubset(data.keys()):
        return False
    if not isinstance(data["complete"], bool):
        return False
    try:
        conf = float(data["confidence"])
        if not (0.0 <= conf <= 1.0):
            return False
    except (TypeError, ValueError):
        return False
    return True


def _fallback_reflection(context: list) -> dict:
    """当 LLM 调用失败时，基于已有数据量给出保守评估。"""
    successful = [c for c in context if c.get("result") and not c.get("error")]
    count = len(successful)

    if count == 0:
        return {"complete": False, "confidence": 0.0,
                "missing": "尚未收集到任何有效数据", "summary": "数据收集尚未开始或全部失败。"}
    elif count < 2:
        return {"complete": False, "confidence": 0.3,
                "missing": "需要更多数据支撑分析", "summary": f"已成功收集 {count} 项数据，尚需补充。"}
    elif count < 4:
        return {"complete": False, "confidence": 0.55,
                "missing": "可补充更多财务指标或新闻", "summary": f"已成功收集 {count} 项数据，基本分析具备，但可进一步完善。"}
    else:
        return {"complete": True, "confidence": CONFIDENCE_THRESHOLD,
                "missing": "无", "summary": f"已成功收集 {count} 项数据，分析较为充分。"}
