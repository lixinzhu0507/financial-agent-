"""
main.py — 命令行入口

用法：
  python main.py "NVDA 和 AMD 哪个更值得投资？"
  python main.py --interactive
  python main.py --no-color "分析苹果公司的财务状况"
"""

import sys
import os
import argparse
import logging

# Windows 终端强制 UTF-8 输出，避免 GBK 编码错误
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# colorama：让 Windows CMD/PowerShell 正确渲染 ANSI 颜色码
try:
    from colorama import init as colorama_init
    colorama_init(autoreset=False, convert=True, strip=False)
except ImportError:
    pass  # 无 colorama 时降级为无色输出

# ── 路径设置（确保可以导入同级模块）──────────────────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

import agent as financial_agent


# ANSI 颜色
C_RESET   = "\033[0m"
C_BOLD    = "\033[1m"
C_CYAN    = "\033[96m"
C_GREEN   = "\033[92m"
C_YELLOW  = "\033[93m"
C_RED     = "\033[91m"
C_MAGENTA = "\033[95m"
C_DIM     = "\033[2m"

BANNER = f"""{C_CYAN}{C_BOLD}
╔══════════════════════════════════════════════════════╗
║          金融研究 Agent  —  由 DeepSeek 驱动          ║
║   Financial Research Agent powered by DeepSeek API  ║
╚══════════════════════════════════════════════════════╝
{C_RESET}"""

EXAMPLE_QUESTIONS = [
    "NVDA 和 AMD 哪个更值得投资？",
    "分析苹果公司（AAPL）的财务健康状况",
    "特斯拉（TSLA）当前估值是否合理？",
    "微软和谷歌的云业务竞争力对比",
    "英伟达近期股价走势及基本面分析",
]


def setup_logging(verbose: bool = False):
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        level=level,
    )


def check_api_key() -> bool:
    key = os.getenv("DEEPSEEK_API_KEY", "")
    if not key:
        print(f"{C_RED}✗ 未找到 DEEPSEEK_API_KEY 环境变量。{C_RESET}")
        print(f"  请在 .env 文件中设置：{C_YELLOW}DEEPSEEK_API_KEY=你的密钥{C_RESET}")
        print(f"  或在终端执行：{C_YELLOW}export DEEPSEEK_API_KEY=你的密钥{C_RESET}")
        return False
    masked = key[:8] + "..." + key[-4:] if len(key) > 12 else "****"
    print(f"{C_DIM}  API Key：{masked}{C_RESET}")
    return True


def run_single_query(question: str, verbose_agent: bool = True):
    """执行单次金融研究查询。"""
    print(f"\n{C_BOLD}研究问题：{C_RESET}{question}\n")
    print("─" * 60)

    try:
        report = financial_agent.run(question, verbose=verbose_agent)
        print(f"\n{'═' * 60}")
        print(f"{C_GREEN}{C_BOLD}[最终报告]{C_RESET}")
        print("═" * 60)
        print(report)
        print("═" * 60)
    except KeyboardInterrupt:
        print(f"\n{C_YELLOW}用户中断。{C_RESET}")
    except Exception as e:
        print(f"\n{C_RED}✗ 执行出错：{e}{C_RESET}")
        if os.getenv("DEBUG"):
            import traceback
            traceback.print_exc()


def run_interactive():
    """交互式对话模式。"""
    print(f"{C_CYAN}交互模式{C_RESET} — 输入金融研究问题，输入 {C_YELLOW}quit{C_RESET} 或 {C_YELLOW}exit{C_RESET} 退出\n")

    # 展示示例问题
    print(f"{C_DIM}示例问题：")
    for i, q in enumerate(EXAMPLE_QUESTIONS, 1):
        print(f"  {i}. {q}")
    print(f"{C_RESET}")

    session_count = 0

    while True:
        try:
            print()
            question = input(f"{C_CYAN}问题 > {C_RESET}").strip()

            if not question:
                continue

            if question.lower() in ("quit", "exit", "q", "bye", "退出"):
                print(f"\n{C_GREEN}感谢使用金融研究 Agent，再见！{C_RESET}\n")
                break

            # 支持数字选择示例问题
            if question.isdigit():
                idx = int(question) - 1
                if 0 <= idx < len(EXAMPLE_QUESTIONS):
                    question = EXAMPLE_QUESTIONS[idx]
                    print(f"  → {question}")

            session_count += 1
            print(f"\n{C_DIM}{'─' * 60}{C_RESET}")
            run_single_query(question)

        except KeyboardInterrupt:
            print(f"\n\n{C_YELLOW}（Ctrl+C 检测到。再次按 Ctrl+C 退出，或继续输入问题）{C_RESET}")
            try:
                input()
            except (KeyboardInterrupt, EOFError):
                print(f"\n{C_GREEN}再见！{C_RESET}\n")
                break
        except EOFError:
            print(f"\n{C_GREEN}再见！{C_RESET}\n")
            break


def main():
    parser = argparse.ArgumentParser(
        description="金融研究 Agent — 基于 DeepSeek API",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""示例：
  python main.py "NVDA 和 AMD 哪个更值得投资？"
  python main.py --interactive
  python main.py --debug "分析苹果公司财务状况"
        """,
    )

    parser.add_argument(
        "question",
        nargs="?",
        help="金融研究问题（不指定则进入交互模式）",
    )
    parser.add_argument(
        "--interactive", "-i",
        action="store_true",
        help="进入交互式对话模式",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="显示详细日志（DEBUG 级别）",
    )
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="安静模式，仅输出最终报告",
    )

    args = parser.parse_args()

    # 配置日志
    setup_logging(verbose=args.debug)

    # 打印 Banner（非安静模式）
    if not args.quiet:
        print(BANNER)

    # 检查 API Key
    if not check_api_key():
        sys.exit(1)

    verbose_agent = not args.quiet

    # 判断运行模式
    if args.interactive or not args.question:
        run_interactive()
    else:
        run_single_query(args.question, verbose_agent=verbose_agent)


if __name__ == "__main__":
    main()
