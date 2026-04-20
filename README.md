# 金融研究 Agent

基于 DeepSeek API 构建的金融研究 Agent，参考 Dexter 设计思路：将复杂金融问题拆解为结构化研究步骤，调用真实数据工具执行，自我检查，并迭代优化答案。

所有 Agent 逻辑从零实现，不依赖任何 Agent 框架（无 LangChain、AutoGen 等）。

## 核心架构

```
用户问题
   │
   ▼
[1. PLAN]  planner.py
   将问题拆解为 3-5 个有序研究步骤
   │
   ▼
[2. EXECUTE]  executor.py
   LLM 选择工具 → tools.py 执行（yfinance 真实数据）
   │
   ▼
[3. AGGREGATE]
   汇总所有工具返回结果
   │
   ▼
[4. REFLECT]  reflector.py
   评估完整性与置信度（0.0–1.0）
   │
   ├─ 置信度 ≥ 0.8 → [6. OUTPUT]
   │
   └─ 置信度 < 0.8 → [5. REFINE] 生成补充步骤 → 回到 EXECUTE
                      （最多 5 次迭代）
   │
   ▼
[6. OUTPUT]  agent.py
   生成 Markdown 格式研究报告
```

## 可用工具

| 工具 | 说明 | 数据来源 |
|------|------|----------|
| `get_stock_price` | 获取当前/历史股价 | yfinance |
| `get_financial_statements` | 利润表/资产负债表/现金流量表 | yfinance |
| `search_news` | 搜索最新财经新闻 | yfinance + 模拟 |
| `calculate_ratio` | PE/ROE/DE/PS/EV_EBITDA | yfinance |
| `compare_companies` | 两家公司横向指标对比 | yfinance |

## 安装

```bash
# 1. 克隆/进入项目目录
cd financial_agent

# 2. 安装依赖
pip install -r requirements.txt

# 3. 配置 API Key
cp .env.example .env
# 编辑 .env，填入你的 DeepSeek API Key
# 获取地址：https://platform.deepseek.com/api_keys
```

## 使用

### 单次查询
```bash
python main.py "NVDA 和 AMD 哪个更值得投资？"
python main.py "分析苹果公司的财务健康状况"
python main.py "特斯拉当前估值是否合理？"
```

### 交互模式
```bash
python main.py --interactive
python main.py -i
```

### 其他选项
```bash
python main.py --quiet "问题"    # 仅输出最终报告
python main.py --debug "问题"    # 显示详细日志
python main.py --help
```

## 运行示例

```
╔══════════════════════════════════════════════════════╗
║          金融研究 Agent  —  由 DeepSeek 驱动          ║
╚══════════════════════════════════════════════════════╝

研究问题：NVDA 和 AMD 哪个更值得投资？

[规划] 将问题拆解为研究步骤...
  步骤1：获取 NVDA 和 AMD 当前股价  (get_stock_price)
  步骤2：对比两家公司市盈率  (calculate_ratio)
  步骤3：横向综合指标对比  (compare_companies)
  步骤4：搜索近期相关新闻  (search_news)

[执行] 开始执行 4 个研究步骤
  [1] 获取 NVDA 当前股价
       → 调用 get_stock_price...
       ✓ NVDA：$875.40
  [2] 计算 NVDA 市盈率 (PE)
       → 调用 calculate_ratio...
       ✓ NVDA PE：65.2x
  ...

[反思] 检查答案完整性...
  置信度：0.87  完整：✓
  ✓ 数据已充分，停止迭代（第 1 轮）

[生成报告] 正在生成最终分析报告...
```

## 项目文件

```
financial_agent/
├── main.py        # 命令行入口
├── agent.py       # 核心六步 Agent 循环
├── planner.py     # 问题拆解规划器
├── tools.py       # 五个工具实现 + OpenAI 格式 Schema
├── executor.py    # 工具调度与执行
├── reflector.py   # 自我检查与置信度评估
├── config.py      # DeepSeek 客户端 + LLM 调用封装
├── requirements.txt
├── .env.example
└── README.md
```

## 错误处理

- **API 429 限流**：指数退避重试 3 次（1s → 2s → 4s）
- **工具调用失败**：记录错误日志，Agent 继续运行，LLM 决定是否使用替代方案
- **JSON 解析失败**：正则提取后重试，失败则使用默认值
- **无数据**：返回友好提示，不崩溃

## 免责声明

本工具由 AI 生成研究报告，所有输出仅供参考，**不构成投资建议**。投资有风险，决策需谨慎。
