"""小红书发帖封装：常驻浏览器 + Cookie 持久化。

核心设计：
- BrowserKeeper 维护一个常驻 playwright 浏览器，发完帖只关 page 不关 browser
- 每次发帖后自动保存 cookie，保持登录态
- cookie 有效性检查带缓存，避免频繁启动浏览器
"""
from __future__ import annotations

import asyncio
import threading
import time
from typing import List, Optional

import config
from playwright.async_api import async_playwright
from vendor.utils import set_init_script
from vendor.xhs_uploader import XiaoHongShuNote, cookie_auth, xhs_login

# cookie 有效性缓存（避免每次轮询都启动浏览器校验）
_cookie_cache: dict = {"valid": False, "checked_at": 0.0}
_COOKIE_CACHE_TTL = 300  # 5 分钟


def login_xhs() -> bool:
    """触发扫码登录，cookie 写入 COOKIE_FILE。"""
    result = asyncio.run(xhs_login(
        str(config.COOKIE_FILE), headless=False,
        chrome_path=config.CHROME_PATH or None,
    ))
    if result:
        _cookie_cache["valid"] = True
        _cookie_cache["checked_at"] = time.time()
    return result


def check_cookie() -> bool:
    """检查 cookie 是否有效（带缓存，避免频繁启动浏览器）。"""
    if not config.COOKIE_FILE.exists():
        _cookie_cache["valid"] = False
        return False

    now = time.time()
    if now - _cookie_cache["checked_at"] < _COOKIE_CACHE_TTL:
        return _cookie_cache["valid"]

    try:
        valid = asyncio.run(cookie_auth(
            str(config.COOKIE_FILE), headless=True,
            chrome_path=config.CHROME_PATH or None,
        ))
    except Exception:
        valid = False
    _cookie_cache["valid"] = valid
    _cookie_cache["checked_at"] = now
    return valid


class BrowserKeeper:
    """常驻浏览器单例。

    - 后台线程跑独立的 asyncio event loop（playwright 要求同一 loop）
    - 浏览器/context 一次创建反复复用，发完帖只关 page
    - 每次操作后自动 storage_state 保存 cookie
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._loop_thread: Optional[threading.Thread] = None
        self._playwright = None
        self._browser = None
        self._context = None
        self._ready = False

    def _ensure_loop(self):
        if self._loop and self._loop.is_running():
            return
        self._loop = asyncio.new_event_loop()

        def run_loop():
            asyncio.set_event_loop(self._loop)
            self._loop.run_forever()

        self._loop_thread = threading.Thread(target=run_loop, daemon=True)
        self._loop_thread.start()

    def _submit(self, coro):
        self._ensure_loop()
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result()

    async def _ensure_browser(self):
        if self._context is not None:
            try:
                if self._browser and self._browser.is_connected():
                    return
            except Exception:
                pass
        await self._close_internal()

        cookie_path = str(config.COOKIE_FILE)
        self._playwright = await async_playwright().start()
        launch_args = {"headless": config.HEADLESS}
        if config.CHROME_PATH:
            launch_args["executable_path"] = config.CHROME_PATH
        else:
            launch_args["channel"] = "chrome"
        self._browser = await self._playwright.chromium.launch(**launch_args)
        self._context = await self._browser.new_context(
            permissions=["geolocation"],
            storage_state=cookie_path,
        )
        self._context = await set_init_script(self._context)
        self._ready = True

    async def _save_cookie(self):
        if self._context is not None:
            try:
                await self._context.storage_state(path=str(config.COOKIE_FILE))
            except Exception:
                pass

    async def _close_internal(self):
        await self._save_cookie()
        for resource in (self._context, self._browser):
            try:
                if resource is not None:
                    await resource.close()
            except Exception:
                pass
        try:
            if self._playwright is not None:
                await self._playwright.stop()
        except Exception:
            pass
        self._context = None
        self._browser = None
        self._playwright = None
        self._ready = False

    def close(self):
        """主动关闭浏览器（会保存 cookie）。"""
        with self._lock:
            if self._loop and self._loop.is_running():
                try:
                    self._submit(self._close_internal())
                except Exception:
                    pass
                try:
                    self._loop.call_soon_threadsafe(self._loop.stop)
                except Exception:
                    pass
            self._loop = None
            self._loop_thread = None

    def is_alive(self) -> bool:
        return self._ready and self._context is not None

    def publish_note(self, title: str, content: str, tags: List[str], image_paths: List[str]) -> None:
        with self._lock:
            if not config.COOKIE_FILE.exists():
                raise RuntimeError(f"未找到登录态文件：{config.COOKIE_FILE}，请先登录小红书")
            self._submit(self._publish_async(title, content, tags, image_paths))

    async def _publish_async(self, title: str, content: str, tags: List[str], image_paths: List[str]):
        await self._ensure_browser()
        note = XiaoHongShuNote(
            image_paths=image_paths, note=content, tags=tags,
            title=title[:20], account_file=str(config.COOKIE_FILE),
            headless=config.HEADLESS,
        )
        note.validate_upload_args()
        page = await self._context.new_page()
        try:
            await note.upload_note_content(page)
            await self._save_cookie()
            # 发帖成功，刷新 cookie 缓存
            _cookie_cache["valid"] = True
            _cookie_cache["checked_at"] = time.time()
        finally:
            try:
                await page.close()
            except Exception:
                pass


_keeper = BrowserKeeper()


def publish_note(title: str, content: str, tags: List[str], image_paths: List[str]) -> None:
    """发布一条图文笔记，浏览器保持常驻。"""
    _keeper.publish_note(title, content, tags, image_paths)


def shutdown_browser():
    """关闭常驻浏览器（会保存 cookie）。"""
    _keeper.close()


def browser_alive() -> bool:
    return _keeper.is_alive()
