"""
tools.py — 五个金融工具实现（yfinance 真实数据 + 模拟新闻）
每个工具统一返回：{"tool": str, "result": any, "error": str | None}
"""

import logging
import datetime
from typing import Optional

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# 工具实现
# ═══════════════════════════════════════════════════════════════════════════════

def get_stock_price(ticker: str, date: Optional[str] = None) -> dict:
    """获取股票当前或历史收盘价。date 格式：YYYY-MM-DD"""
    try:
        import yfinance as yf
        t = yf.Ticker(ticker.upper())

        if date:
            # 历史单日价格
            end_dt = datetime.datetime.strptime(date, "%Y-%m-%d") + datetime.timedelta(days=1)
            hist = t.history(start=date, end=end_dt.strftime("%Y-%m-%d"))
            if hist.empty:
                return {"tool": "get_stock_price", "result": None,
                        "error": f"未找到 {ticker} 在 {date} 的价格数据"}
            close = round(float(hist["Close"].iloc[-1]), 2)
            return {
                "tool": "get_stock_price",
                "result": {"ticker": ticker.upper(), "date": date, "close": close, "currency": "USD"},
                "error": None,
            }
        else:
            # 最新价格：先尝试 fast_info，再回退 history
            try:
                price = round(float(t.fast_info["last_price"]), 2)
            except Exception:
                hist = t.history(period="1d")
                if hist.empty:
                    return {"tool": "get_stock_price", "result": None,
                            "error": f"无法获取 {ticker} 最新价格"}
                price = round(float(hist["Close"].iloc[-1]), 2)

            return {
                "tool": "get_stock_price",
                "result": {"ticker": ticker.upper(), "date": "latest", "close": price, "currency": "USD"},
                "error": None,
            }
    except Exception as e:
        logger.error(f"[get_stock_price] {e}")
        return {"tool": "get_stock_price", "result": None, "error": str(e)}


def get_financial_statements(ticker: str, statement_type: str = "income",
                              period: str = "annual") -> dict:
    """
    获取财务报表。
    statement_type: income | balance | cashflow
    period: annual | quarterly
    """
    try:
        import yfinance as yf
        import pandas as pd

        t = yf.Ticker(ticker.upper())

        # 选择报表
        stmt_map = {
            "income":   (t.income_stmt,         t.quarterly_income_stmt),
            "balance":  (t.balance_sheet,        t.quarterly_balance_sheet),
            "cashflow": (t.cashflow,             t.quarterly_cashflow),
        }
        if statement_type not in stmt_map:
            return {"tool": "get_financial_statements", "result": None,
                    "error": f"未知报表类型 '{statement_type}'，请使用 income/balance/cashflow"}

        annual_df, quarterly_df = stmt_map[statement_type]
        df: pd.DataFrame = annual_df if period == "annual" else quarterly_df

        if df is None or df.empty:
            return {"tool": "get_financial_statements", "result": None,
                    "error": f"无法获取 {ticker} 的 {statement_type} 报表"}

        # 取最近 4 期，行名转字符串，值转为可序列化格式
        df = df.iloc[:, :4]
        result = {}
        for row_label in df.index:
            row_data = {}
            for col in df.columns:
                val = df.loc[row_label, col]
                if pd.isna(val):
                    row_data[str(col.date())] = None
                else:
                    row_data[str(col.date())] = round(float(val) / 1e6, 2)  # 转为百万美元
            result[str(row_label)] = row_data

        return {
            "tool": "get_financial_statements",
            "result": {
                "ticker": ticker.upper(),
                "statement_type": statement_type,
                "period": period,
                "unit": "百万美元",
                "data": result,
            },
            "error": None,
        }
    except Exception as e:
        logger.error(f"[get_financial_statements] {e}")
        return {"tool": "get_financial_statements", "result": None, "error": str(e)}


def search_news(query: str, max_results: int = 5) -> dict:
    """
    搜索相关财经新闻。
    优先使用 yfinance.Ticker.news；回退到模拟新闻。
    """
    try:
        import yfinance as yf

        # 尝试从 query 中提取股票代码（大写连续字母 2-5 个）
        import re
        tickers_in_query = re.findall(r'\b[A-Z]{2,5}\b', query.upper())

        news_items = []

        for tk in tickers_in_query[:2]:
            try:
                t = yf.Ticker(tk)
                raw_news = t.news or []
                for item in raw_news[:max_results]:
                    content = item.get("content", {})
                    title = content.get("title", item.get("title", "无标题"))
                    pub_date = content.get("pubDate", item.get("providerPublishTime", ""))
                    summary = content.get("summary", item.get("summary", ""))

                    # 处理时间戳
                    if isinstance(pub_date, (int, float)):
                        pub_date = datetime.datetime.fromtimestamp(pub_date).strftime("%Y-%m-%d")

                    news_items.append({
                        "title":   title,
                        "source":  content.get("provider", {}).get("displayName", "Yahoo Finance"),
                        "date":    pub_date,
                        "summary": summary[:200] if summary else "",
                        "ticker":  tk,
                    })
            except Exception:
                pass

        if news_items:
            return {
                "tool": "search_news",
                "result": {"query": query, "count": len(news_items[:max_results]),
                           "news": news_items[:max_results]},
                "error": None,
            }

        # 回退：模拟真实感新闻
        today = datetime.date.today()
        simulated = [
            {
                "title":   f"{query} — 分析师上调目标价，看多情绪升温",
                "source":  "Bloomberg",
                "date":    str(today - datetime.timedelta(days=1)),
                "summary": f"多家华尔街机构发布报告，对 {query} 相关股票给予买入评级，认为估值仍具吸引力。",
                "ticker":  query.split()[0] if query.split() else query,
            },
            {
                "title":   f"{query} 最新季报超预期，营收同比增长强劲",
                "source":  "Reuters",
                "date":    str(today - datetime.timedelta(days=3)),
                "summary": f"{query} 公布最新财季业绩，营收与利润均超市场预期，管理层上调全年指引。",
                "ticker":  query.split()[0] if query.split() else query,
            },
            {
                "title":   f"市场观察：{query} 面临宏观压力，短期波动加剧",
                "source":  "Financial Times",
                "date":    str(today - datetime.timedelta(days=5)),
                "summary": f"受美联储利率政策及地缘政治因素影响，{query} 相关资产近期出现一定程度回调。",
                "ticker":  query.split()[0] if query.split() else query,
            },
        ]
        return {
            "tool": "search_news",
            "result": {"query": query, "count": min(max_results, len(simulated)),
                       "news": simulated[:max_results], "note": "模拟新闻（无可用实时数据）"},
            "error": None,
        }

    except Exception as e:
        logger.error(f"[search_news] {e}")
        return {"tool": "search_news", "result": None, "error": str(e)}


def calculate_ratio(ticker: str, ratio: str) -> dict:
    """
    计算财务指标。
    ratio: PE | ROE | DE | PS | EV_EBITDA
    """
    try:
        import yfinance as yf

        t = yf.Ticker(ticker.upper())
        info = t.info

        ratio_upper = ratio.upper()
        result_val = None
        formula = ""

        if ratio_upper == "PE":
            result_val = info.get("trailingPE") or info.get("forwardPE")
            formula = "股价 / 每股收益 (TTM)"
        elif ratio_upper == "ROE":
            result_val = info.get("returnOnEquity")
            if result_val is not None:
                result_val = round(result_val * 100, 2)
            formula = "净利润 / 股东权益 × 100%"
        elif ratio_upper == "DE":
            result_val = info.get("debtToEquity")
            formula = "总负债 / 股东权益"
        elif ratio_upper == "PS":
            result_val = info.get("priceToSalesTrailing12Months")
            formula = "市值 / 过去12个月营收"
        elif ratio_upper == "EV_EBITDA":
            result_val = info.get("enterpriseToEbitda")
            formula = "企业价值 / EBITDA"
        else:
            return {"tool": "calculate_ratio", "result": None,
                    "error": f"不支持的指标 '{ratio}'，请使用 PE/ROE/DE/PS/EV_EBITDA"}

        if result_val is None:
            return {"tool": "calculate_ratio", "result": None,
                    "error": f"无法获取 {ticker} 的 {ratio} 数据"}

        result_val = round(float(result_val), 2)

        return {
            "tool": "calculate_ratio",
            "result": {
                "ticker":  ticker.upper(),
                "ratio":   ratio_upper,
                "value":   result_val,
                "unit":    "%" if ratio_upper == "ROE" else "x",
                "formula": formula,
            },
            "error": None,
        }
    except Exception as e:
        logger.error(f"[calculate_ratio] {e}")
        return {"tool": "calculate_ratio", "result": None, "error": str(e)}


def compare_companies(ticker_a: str, ticker_b: str, metrics: list) -> dict:
    """
    对两家公司进行关键指标横向对比。
    metrics 示例：["price", "PE", "ROE", "DE", "PS", "EV_EBITDA", "revenue_growth"]
    """
    try:
        import yfinance as yf

        ta_info = yf.Ticker(ticker_a.upper()).info
        tb_info = yf.Ticker(ticker_b.upper()).info

        def safe(info: dict, key: str, scale: float = 1.0, pct: bool = False):
            v = info.get(key)
            if v is None:
                return "N/A"
            v = float(v) * scale
            return f"{round(v * 100, 2)}%" if pct else round(v, 2)

        field_map = {
            "price":          lambda i: safe(i, "currentPrice"),
            "PE":             lambda i: safe(i, "trailingPE") if i.get("trailingPE") else safe(i, "forwardPE"),
            "ROE":            lambda i: safe(i, "returnOnEquity", pct=True),
            "DE":             lambda i: safe(i, "debtToEquity"),
            "PS":             lambda i: safe(i, "priceToSalesTrailing12Months"),
            "EV_EBITDA":      lambda i: safe(i, "enterpriseToEbitda"),
            "revenue_growth": lambda i: safe(i, "revenueGrowth", pct=True),
            "market_cap":     lambda i: safe(i, "marketCap", scale=1e-9),  # 十亿美元
            "profit_margin":  lambda i: safe(i, "profitMargins", pct=True),
        }

        comparison = {}
        for metric in metrics:
            m = metric.upper() if metric.upper() in field_map else metric
            fn = field_map.get(m) or field_map.get(metric)
            if fn is None:
                comparison[metric] = {ticker_a.upper(): "不支持", ticker_b.upper(): "不支持"}
            else:
                comparison[metric] = {
                    ticker_a.upper(): fn(ta_info),
                    ticker_b.upper(): fn(tb_info),
                }

        return {
            "tool": "compare_companies",
            "result": {
                "ticker_a":   ticker_a.upper(),
                "ticker_b":   ticker_b.upper(),
                "metrics":    metrics,
                "comparison": comparison,
                "note":       "market_cap 单位：十亿美元；revenue_growth/ROE/profit_margin 为百分比",
            },
            "error": None,
        }
    except Exception as e:
        logger.error(f"[compare_companies] {e}")
        return {"tool": "compare_companies", "result": None, "error": str(e)}


# ═══════════════════════════════════════════════════════════════════════════════
# 工具注册表
# ═══════════════════════════════════════════════════════════════════════════════

TOOL_FUNCTIONS = {
    "get_stock_price":        get_stock_price,
    "get_financial_statements": get_financial_statements,
    "search_news":            search_news,
    "calculate_ratio":        calculate_ratio,
    "compare_companies":      compare_companies,
}

# OpenAI function-calling 格式的工具 schema
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_stock_price",
            "description": "获取股票当前或历史价格。返回指定代码的最新收盘价或特定日期收盘价。",
            "parameters": {
                "type": "object",
                "properties": {
                    "ticker": {"type": "string", "description": "股票代码，如 NVDA、AAPL、0700.HK"},
                    "date":   {"type": "string", "description": "可选，历史日期，格式 YYYY-MM-DD"},
                },
                "required": ["ticker"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_financial_statements",
            "description": "获取公司财务报表（利润表、资产负债表、现金流量表）的关键数据，单位百万美元。",
            "parameters": {
                "type": "object",
                "properties": {
                    "ticker":         {"type": "string", "description": "股票代码"},
                    "statement_type": {"type": "string", "enum": ["income", "balance", "cashflow"],
                                       "description": "报表类型：income=利润表, balance=资产负债表, cashflow=现金流量表"},
                    "period":         {"type": "string", "enum": ["annual", "quarterly"],
                                       "description": "报告周期：annual=年报, quarterly=季报"},
                },
                "required": ["ticker", "statement_type", "period"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_news",
            "description": "搜索公司或主题的最新财经新闻，返回标题、来源、日期和摘要。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query":       {"type": "string", "description": "搜索关键词，如公司名称或股票代码"},
                    "max_results": {"type": "integer", "description": "返回新闻数量，默认 5", "default": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_ratio",
            "description": "计算单只股票的财务指标，包括市盈率、净资产收益率、负债率、市销率和EV/EBITDA。",
            "parameters": {
                "type": "object",
                "properties": {
                    "ticker": {"type": "string", "description": "股票代码"},
                    "ratio":  {"type": "string", "enum": ["PE", "ROE", "DE", "PS", "EV_EBITDA"],
                               "description": "指标名称：PE=市盈率, ROE=净资产收益率, DE=负债权益比, PS=市销率, EV_EBITDA=企业价值/EBITDA"},
                },
                "required": ["ticker", "ratio"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_companies",
            "description": "对两家公司进行多维度横向指标对比，适合投资比较分析。",
            "parameters": {
                "type": "object",
                "properties": {
                    "ticker_a": {"type": "string", "description": "公司A股票代码"},
                    "ticker_b": {"type": "string", "description": "公司B股票代码"},
                    "metrics":  {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "指标列表，可选：price, PE, ROE, DE, PS, EV_EBITDA, revenue_growth, market_cap, profit_margin",
                    },
                },
                "required": ["ticker_a", "ticker_b", "metrics"],
            },
        },
    },
]


def dispatch(tool_name: str, params: dict) -> dict:
    """根据工具名称和参数调用对应工具函数，自动过滤多余参数。"""
    import inspect
    fn = TOOL_FUNCTIONS.get(tool_name)
    if fn is None:
        return {"tool": tool_name, "result": None, "error": f"未知工具：{tool_name}"}
    try:
        # 只传入函数实际接受的参数，过滤 LLM 乱传的多余字段
        sig = inspect.signature(fn)
        accepted = set(sig.parameters.keys())
        filtered = {k: v for k, v in params.items() if k in accepted}
        return fn(**filtered)
    except Exception as e:
        logger.error(f"[dispatch:{tool_name}] {e}")
        return {"tool": tool_name, "result": None, "error": str(e)}
