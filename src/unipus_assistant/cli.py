from __future__ import annotations

import argparse
import asyncio
from typing import Any

from loguru import logger
from rich.console import Console
from rich.table import Table

from .answer_cache import AnswerCache
from .answering_service import AnsweringService
from .browser import BrowserConfig, BrowserCore, wait_for_enter
from .db import CacheDB
from .paths import cache_db_path, captures_dir, storage_state_path
from .utils import (
    CaptureConfig,
    attach_response_capture,
    classify_url,
    load_captures,
    score_capture,
    summarize_content,
    summarize_submit,
    summarize_user_module,
)


console = Console()


async def cmd_login(url: str) -> int:
    """登录命令函数，打开浏览器并保存登录状态"""
    core = BrowserCore(BrowserConfig(headless=False), storage_state_path())
    await core.start()
    try:
        await core.page.goto(url, wait_until="domcontentloaded")
        console.print("\n[bold]请在打开的浏览器中完成登录（靶场：*.unipus.cn）[/bold]")
        await wait_for_enter("登录完成后按 Enter 保存会话并退出... ")
        await core.save_storage_state(storage_state_path())
        return 0
    finally:
        await core.stop()


async def cmd_capture(url: str) -> int:
    """捕获命令函数，捕获JSON响应数据并保存到磁盘和数据库"""
    db = CacheDB(cache_db_path())
    core = BrowserCore(BrowserConfig(headless=False), storage_state_path())
    await core.start()
    try:
        await attach_response_capture(
            core.page,
            CaptureConfig(),
            captures_dir(),
            db=db,
        )
        await core.page.goto(url, wait_until="domcontentloaded")
        console.print("\n[bold]已开启网络 JSON 响应捕获[/bold]")
        console.print("- 将自动把 *.unipus.cn 的 JSON 响应保存到 data/captures")
        console.print("- 同时写入 data/cache.sqlite3 的 captured_responses 表")
        await wait_for_enter("需要结束捕获时按 Enter（会保存会话并退出）... ")
        await core.save_storage_state(storage_state_path())
        console.print(f"\n已捕获响应总数：{db.count_responses()}")
        return 0
    finally:
        db.close()
        await core.stop()


async def cmd_auto_answer(url: str) -> int:
    """自动答题命令函数，启动智能答题模式"""
    cache = AnswerCache(cache_db_path())
    core = BrowserCore(BrowserConfig(headless=False), storage_state_path())
    await core.start()
    try:
        service = AnsweringService(core.page, cache)
        await service.start_capture()

        await core.page.goto(url, wait_until="domcontentloaded")
        console.print("\n[bold green]自动答题模式已启动[/bold green]")
        console.print(f"- 已缓存答案数量: {cache.count_answers()}")
        console.print("- 请手动导航到题目页面")
        console.print("- 程序将自动捕获答案并缓存")
        console.print("\n[yellow]提示: 这是一个演示模式，需要手动触发答题流程[/yellow]")

        await wait_for_enter("\n按 Enter 结束并保存会话... ")
        await core.save_storage_state(storage_state_path())
        console.print(f"\n[bold]最终缓存答案数量: {cache.count_answers()}[/bold]")
        return 0
    finally:
        cache.close()
        await core.stop()


def cmd_analyze(top: int) -> int:
    items = load_captures(captures_dir())
    scored = [score_capture(it) for it in items]
    scored.sort(key=lambda s: (s.score, s.item.path.stat().st_mtime), reverse=True)

    table = Table(title="Capture Analysis (top scored)")
    table.add_column("Score", justify="right")
    table.add_column("Type")
    table.add_column("Method")
    table.add_column("Reason")
    table.add_column("URL")

    details_table = Table(title="Summaries")
    details_table.add_column("Type")
    details_table.add_column("File")
    details_table.add_column("Summary")

    for s in scored[: max(1, top)]:
        ctype = classify_url(s.item.url)
        table.add_row(str(s.score), ctype, s.item.method or "", s.reason, s.item.url)

        summary: dict[str, Any] = {}
        if ctype == "submit":
            summary = summarize_submit(s.item)
        elif ctype == "user_module":
            summary = summarize_user_module(s.item)
        elif ctype == "content":
            summary = summarize_content(s.item)
        else:
            summary = {}

        if summary:
            details_table.add_row(ctype, s.item.path.name, str(summary))

    console.print(table)
    if details_table.row_count:
        console.print("\n")
        console.print(details_table)

    console.print("\n提示：优先关注包含 review/report/analysis/solution 等关键词的 URL，以及 submit 的 request.post_data（用于理解提交结构）。")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数解析器"""
    p = argparse.ArgumentParser(prog="unipus-assistant")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_login = sub.add_parser("login", help="open browser to login and save storage_state")
    p_login.add_argument("--url", default="https://uai.unipus.cn/", help="start url")

    p_cap = sub.add_parser("capture", help="capture *.unipus.cn JSON responses and save to disk/db")
    p_cap.add_argument("--url", default="https://uai.unipus.cn/", help="start url")

    p_auto = sub.add_parser("auto-answer", help="auto-answer mode with intelligent caching")
    p_auto.add_argument("--url", default="https://uai.unipus.cn/", help="start url")

    p_an = sub.add_parser("analyze", help="offline analyze data/captures and print scored endpoints")
    p_an.add_argument("--top", type=int, default=30, help="how many top results to show")

    return p


def main() -> None:
    """主函数，程序入口点"""
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.cmd == "login":
            raise SystemExit(asyncio.run(cmd_login(args.url)))
        if args.cmd == "capture":
            raise SystemExit(asyncio.run(cmd_capture(args.url)))
        if args.cmd == "auto-answer":
            raise SystemExit(asyncio.run(cmd_auto_answer(args.url)))
        if args.cmd == "analyze":
            raise SystemExit(cmd_analyze(args.top))
        raise SystemExit(2)
    except KeyboardInterrupt:
        logger.info("Interrupted")
        raise SystemExit(130)
