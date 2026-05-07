"""小红书图文上传 + 扫码登录（精简版）。"""
from __future__ import annotations

import asyncio
import os
import platform
from pathlib import Path

from playwright.async_api import Page, async_playwright

from vendor.utils import set_init_script, validate_image_file, xhs_logger

XHS_LOGIN_URL = "https://creator.xiaohongshu.com/login"
XHS_PUBLISH_NOTE_URL = "https://creator.xiaohongshu.com/publish/publish?from=homepage&target=image"
XHS_PUBLISH_VIDEO_URL = "https://creator.xiaohongshu.com/publish/publish?from=homepage&target=video"
XHS_SUCCESS_PATTERN = "https://creator.xiaohongshu.com/publish/success?**"
LOGIN_BOX = "div[class*='login-box']"

# macOS 用 Meta 键，其他系统用 Control
_SELECT_ALL = "Meta+KeyA" if platform.system() == "Darwin" else "Control+KeyA"

MAX_PUBLISH_RETRIES = 30


def _launch_args(headless: bool, chrome_path: str | None = None) -> dict:
    """构造浏览器启动参数。"""
    args: dict = {"headless": headless}
    if chrome_path:
        args["executable_path"] = chrome_path
    else:
        args["channel"] = "chrome"
    args["args"] = ["--disable-blink-features=AutomationControlled",
                   "--disable-dev-shm-usage", "--no-sandbox", "--disable-setuid-sandbox"]
    return args


async def cookie_auth(account_file: str, headless: bool = True,
                      chrome_path: str | None = None) -> bool:
    """校验 cookie 是否有效。"""
    if not os.path.exists(account_file):
        return False
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(**_launch_args(headless, chrome_path))
        try:
            ctx = await browser.new_context(storage_state=account_file,ignore_https_errors=True)
            ctx = await set_init_script(ctx)
            page = await ctx.new_page()
            await page.goto(XHS_PUBLISH_VIDEO_URL)
            await page.wait_for_timeout(3000)
            if page.url.startswith(XHS_LOGIN_URL):
                return False
            try:
                box = page.locator(LOGIN_BOX).first
                if await box.count() and await box.is_visible():
                    return False
            except Exception:
                pass
            xhs_logger.success("cookie 有效")
            return True
        except Exception:
            return False
        finally:
            await browser.close()


async def xhs_login(account_file: str, headless: bool = False,
                     max_wait: int = 120, chrome_path: str | None = None) -> bool:
    """扫码登录，成功后保存 cookie。"""
    account_path = Path(account_file)
    account_path.parent.mkdir(parents=True, exist_ok=True)

    if account_path.exists() and await cookie_auth(account_file, headless=True, chrome_path=chrome_path):
        xhs_logger.success("现有 cookie 有效，无需重新登录")
        return True

    xhs_logger.info("打开浏览器登录小红书…")
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(**_launch_args(headless, chrome_path))
        #browser = await pw.chromium.launch(headless=False)
        ctx = await browser.new_context()
        ctx = await set_init_script(ctx)
        try:
            page = await ctx.new_page()
            await page.goto(XHS_LOGIN_URL)
            xhs_logger.info("请扫码登录…")
            elapsed = 0
            while elapsed < max_wait:
                await asyncio.sleep(2)
                elapsed += 2
                if not page.url.startswith(XHS_LOGIN_URL):
                    break
                try:
                    box = page.locator(LOGIN_BOX).first
                    if await box.count() and await box.is_visible():
                        continue
                except Exception:
                    continue
                break

            await asyncio.sleep(2)
            await ctx.storage_state(path=account_file)
            if await cookie_auth(account_file, headless=True, chrome_path=chrome_path):
                xhs_logger.success("登录成功")
                return True
            xhs_logger.warning("登录完成但 cookie 校验失败")
            return False
        finally:
            await ctx.close()
            await browser.close()


class XiaoHongShuNote:
    """图文笔记上传器。"""

    def __init__(self, image_paths: list[str], note: str, tags: list[str],
                 title: str, account_file: str, headless: bool = False):
        self.image_paths = image_paths
        self.desc = note or ""
        self.tags = tags or []
        self.title = (title or self.desc[:20]).strip()
        self.account_file = str(account_file)
        self.headless = headless

    def validate_upload_args(self):
        if not os.path.exists(self.account_file):
            raise RuntimeError(f"cookie 不存在，请先登录: {self.account_file}")
        if not self.image_paths or not self.title:
            raise ValueError("图片和标题不能为空")
        if isinstance(self.image_paths, (str, Path)):
            self.image_paths = [self.image_paths]
        self.image_paths = [str(validate_image_file(p)) for p in self.image_paths]

    async def upload_note_content(self, page: Page) -> None:
        """在已有 page 上传图文。调用方管理浏览器生命周期。"""
        xhs_logger.info(f"开始发帖，{len(self.image_paths)} 张图")
        await page.goto(XHS_PUBLISH_NOTE_URL)
        await page.wait_for_url(XHS_PUBLISH_NOTE_URL)

        # 上传图片
        upload = page.locator('input[type="file"][accept*="image"]').first
        if not await upload.count():
            upload = page.locator("div[class^='upload-content'] input[class='upload-input']").first
        await upload.wait_for(state="attached", timeout=30000)
        await upload.set_input_files(self.image_paths)

        # 等图片上传完
        while True:
            try:
                await page.locator('input[placeholder*="填写标题"]').first.wait_for(
                    state="visible", timeout=3000)
                break
            except Exception:
                await asyncio.sleep(1)

        # 填标题
        await page.locator('input[placeholder*="填写标题"]').fill(self.title[:20])

        # 填正文
        if self.desc:
            area = page.locator('p[data-placeholder*="输入正文描述"]')
            await area.click()
            await page.keyboard.press(_SELECT_ALL)
            await page.keyboard.press("Delete")
            await page.keyboard.type(self.desc)
            await page.keyboard.press("Enter")

        # 填标签
        if self.tags:
            if not self.desc:
                await page.locator('p[data-placeholder*="输入正文描述"]').click()
            await page.keyboard.type("#" + self.tags[0], delay=30)
            try:
                container = page.locator('#creator-editor-topic-container')
                await container.wait_for(state="visible", timeout=3000)
                await container.locator('.item').first.click()
            except Exception:
                xhs_logger.warning("话题选择失败，跳过")

        # 发布（限制最大重试次数防止死循环）
        for _ in range(MAX_PUBLISH_RETRIES):
            try:
                await page.locator('button:has-text("发布")').click()
                await page.wait_for_url(XHS_SUCCESS_PATTERN, timeout=3000)
                xhs_logger.success("发布成功！")
                return
            except Exception:
                await asyncio.sleep(0.5)

        raise RuntimeError(f"发布失败：重试 {MAX_PUBLISH_RETRIES} 次后仍未成功")
