from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from loguru import logger
from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright


@dataclass
class BrowserConfig:
    """
    浏览器配置数据类
    
    Attributes:
        headless: 是否以无头模式运行浏览器
        slow_mo_ms: 每个操作的延迟毫秒数
    """
    headless: bool = False
    slow_mo_ms: int = 0


class BrowserCore:
    """
    浏览器核心类，用于管理浏览器实例的生命周期
    """

    def __init__(self, cfg: BrowserConfig, storage_state: Optional[Path]):
        """
        初始化浏览器核心实例
        
        Args:
            cfg: 浏览器配置对象
            storage_state: 存储状态文件路径，用于保存和恢复浏览器会话
        """
        self._cfg = cfg
        self._storage_state = storage_state
        self._pw: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None

    @property
    def page(self) -> Page:
        """
        获取当前页面对象
        
        Returns:
            当前页面对象
            
        Raises:
            RuntimeError: 当浏览器未启动时抛出异常
        """
        if not self._page:
            raise RuntimeError("Browser not started")
        return self._page

    async def start(self) -> None:
        """
        启动浏览器并创建新的页面上下文
        """
        # 初始化Playwright
        self._pw = await async_playwright().start()
        
        # 启动Chromium浏览器
        self._browser = await self._pw.chromium.launch(
            headless=self._cfg.headless,
            slow_mo=self._cfg.slow_mo_ms,
            args=[
                "--disable-blink-features=AutomationControlled",
            ],
        )

        # 处理存储状态文件
        storage_state = str(self._storage_state) if self._storage_state and self._storage_state.exists() else None
        
        # 创建浏览器上下文和页面
        self._context = await self._browser.new_context(storage_state=storage_state)
        self._page = await self._context.new_page()

    async def stop(self) -> None:
        """
        关闭浏览器并清理资源
        """
        try:
            if self._context:
                await self._context.close()
        finally:
            self._context = None
            self._page = None

        try:
            if self._browser:
                await self._browser.close()
        finally:
            self._browser = None

        try:
            if self._pw:
                await self._pw.stop()
        finally:
            self._pw = None

    async def save_storage_state(self, path: Path) -> None:
        """
        保存浏览器存储状态到指定路径
        
        Args:
            path: 存储状态文件的保存路径
        """
        if not self._context:
            raise RuntimeError("Browser not started")
        path.parent.mkdir(parents=True, exist_ok=True)
        await self._context.storage_state(path=str(path))
        logger.info("Saved storage_state to {}", path)


async def wait_for_enter(prompt: str = "Press Enter to continue...") -> None:
    """
    等待用户按回车键继续执行
    
    Args:
        prompt: 提示用户的信息，默认为"Press Enter to continue..."
    """
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, lambda: input(prompt))