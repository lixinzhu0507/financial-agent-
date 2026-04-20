"""
config.py — DeepSeek API 客户端配置与 LLM 调用封装
"""

import os
import time
import logging
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

# ── 常量 ────────────────────────────────────────────────────────────────────
MODEL               = "deepseek-chat"
MAX_ITERATIONS      = 5
CONFIDENCE_THRESHOLD = 0.8
MAX_RETRIES         = 3

# ── 客户端 ──────────────────────────────────────────────────────────────────
client = OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY", ""),
    base_url="https://api.deepseek.com",
)

logger = logging.getLogger(__name__)


# ── LLM 调用（含 429 重试） ──────────────────────────────────────────────────
def call_llm(messages: list, tools: list = None, tool_choice: str = "auto",
             temperature: float = 0.3) -> object:
    """
    调用 DeepSeek LLM，遇到 429 限流时指数退避重试，最多 MAX_RETRIES 次。
    返回 ChatCompletion 对象。
    """
    kwargs = dict(
        model=MODEL,
        messages=messages,
        temperature=temperature,
    )
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = tool_choice

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(**kwargs)
            return response
        except Exception as e:
            status = getattr(e, "status_code", None)
            if status == 429 and attempt < MAX_RETRIES:
                wait = 2 ** (attempt - 1)          # 1s, 2s, 4s
                logger.warning(f"[API 429] 限流，{wait}s 后重试（第 {attempt}/{MAX_RETRIES} 次）")
                time.sleep(wait)
            else:
                logger.error(f"[API 错误] {e}")
                raise
