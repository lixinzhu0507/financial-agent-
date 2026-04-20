"""
planner.py — 将用户金融问题拆解为 3-5 个有序研究步骤
"""

import json
import re
import logging
from config import call_llm

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一名专业的金融研究规划师。收到用户的金融问题后，将其拆解为 3-5 个具体、有序的研究步骤。

每个步骤必须说明：
1. 需要收集什么数据（goal）
2. 使用哪个工具（tool）
3. 为什么需要这一步（reason）
4. 工具调用参数建议（params）

可用工具：
- get_stock_price：获取股票当前或历史价格
- get_financial_statements：获取利润表/资产负债表/现金流量表
- search_news：搜索最新财经新闻
- calculate_ratio：计算 PE/ROE/DE/PS/EV_EBITDA 等财务指标
- compare_companies：对两家公司进行横向多维度对比

输出格式：严格的 JSON 列表，例如：
[
  {
    "step": 1,
    "goal": "获取 NVDA 当前股价",
    "tool": "get_stock_price",
    "reason": "建立估值基础，了解当前市场定价",
    "params": {"ticker": "NVDA"}
  },
  ...
]

只输出 JSON，不要有任何其他文字。"""


def plan(question: str) -> list[dict]:
    """
    将用户问题拆解为研究步骤列表。
    失败时返回单步默认计划。
    """
    messages = [
        {"role": "system",  "content": SYSTEM_PROMPT},
        {"role": "user",    "content": f"请为以下金融问题制定研究计划：\n\n{question}"},
    ]

    try:
        response = call_llm(messages, temperature=0.2)
        raw = response.choices[0].message.content.strip()

        # 提取 JSON 列表
        steps = _parse_json_list(raw)
        if steps:
            return steps

        logger.warning("[Planner] JSON 解析失败，使用默认单步计划")
    except Exception as e:
        logger.error(f"[Planner] LLM 调用失败：{e}")

    # 回退：默认单步计划
    return [
        {
            "step": 1,
            "goal": f"搜索关于「{question}」的财经新闻",
            "tool": "search_news",
            "reason": "获取基本信息作为分析起点",
            "params": {"query": question, "max_results": 5},
        }
    ]


def _parse_json_list(text: str) -> list:
    """从文本中提取 JSON 列表，支持 markdown 代码块。"""
    # 去除 markdown 代码块
    text = re.sub(r"```(?:json)?\s*", "", text)
    text = re.sub(r"```", "", text)
    text = text.strip()

    # 尝试直接解析
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return data
    except json.JSONDecodeError:
        pass

    # 尝试提取第一个 [...] 块
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group())
            if isinstance(data, list):
                return data
        except json.JSONDecodeError:
            pass

    return []
