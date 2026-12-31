import asyncio
import json
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from playwright.async_api import (
    Browser,
    BrowserContext,
    CDPSession,
    Error as PlaywrightError,
    Page,
    Playwright,
    async_playwright,
)

DEFAULT_VIEWPORT = {"width": 1280, "height": 800}
DEVICE_SCALE_FACTOR = 2
MIN_WIDTH = 320
MIN_HEIGHT = 200
IMAGE_FORMAT = "jpeg"
JPEG_QUALITY = 92


class BrowserSession:
    def __init__(self, start_url: str) -> None:
        self.start_url = start_url
        self.playwright: Playwright | None = None
        self.browser: Browser | None = None
        self.context: BrowserContext | None = None
        self.page: Page | None = None
        self.cdp: CDPSession | None = None
        self.clients: set[WebSocket] = set()
        self.latest_frame: str | None = None

    async def start(self) -> None:
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(headless=True)
        self.context = await self.browser.new_context(
            viewport=DEFAULT_VIEWPORT,
            device_scale_factor=DEVICE_SCALE_FACTOR,
        )
        self.page = await self.context.new_page()
        self.cdp = await self.context.new_cdp_session(self.page)
        self.cdp.on("Page.screencastFrame", self._handle_frame)
        await self.cdp.send(
            "Page.startScreencast",
            {"format": IMAGE_FORMAT, "quality": JPEG_QUALITY},
        )

        await self.page.goto(self.start_url, wait_until="domcontentloaded")
        await self.ensure_logged_in(wait_for_login=True)

    async def ensure_logged_in(self, wait_for_login: bool = False) -> None:
        if not self.page:
            return
        login_button = self.page.get_by_role("button", name="Login")
        if wait_for_login:
            await login_button.wait_for(state="visible", timeout=15000)
        elif await login_button.count() == 0 or not await login_button.is_visible():
            return
        await login_button.click()
        await login_button.wait_for(state="hidden", timeout=15000)

    async def stop(self) -> None:
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    def _handle_frame(self, event: dict[str, Any]) -> None:
        asyncio.create_task(self._process_frame(event))

    async def _broadcast(self, payload: str) -> None:
        disconnected: list[WebSocket] = []
        for client in self.clients:
            try:
                await client.send_text(payload)
            except (WebSocketDisconnect, RuntimeError):
                disconnected.append(client)

        for client in disconnected:
            self.clients.discard(client)

    async def broadcast_cursor(
        self, x: float, y: float, visible: bool = True, clicking: bool = False
    ) -> None:
        await self._broadcast(
            json.dumps(
                {
                    "type": "cursor",
                    "x": x,
                    "y": y,
                    "visible": visible,
                    "clicking": clicking,
                }
            )
        )

    async def _process_frame(self, event: dict[str, Any]) -> None:
        if not self.cdp:
            return

        frame = event["data"]
        self.latest_frame = frame
        await self.cdp.send(
            "Page.screencastFrameAck", {"sessionId": event["sessionId"]}
        )
        await self._broadcast(frame)

    async def _handle_input(self, raw: str) -> None:
        if not self.page:
            return

        msg = json.loads(raw)
        kind = msg.get("type")

        try:
            if kind == "resize":
                width = max(MIN_WIDTH, int(msg["width"]))
                height = max(MIN_HEIGHT, int(msg["height"]))
                await self.page.set_viewport_size({"width": width, "height": height})
                print(f"[browser] resize {width}x{height}", flush=True)
                return

            if kind == "move":
                await self.page.mouse.move(float(msg["x"]), float(msg["y"]))
                return

            if kind == "click":
                x, y = float(msg["x"]), float(msg["y"])
                print(f"[browser] click ({x:.0f}, {y:.0f})", flush=True)
                await self.page.mouse.click(x, y)
                return

            if kind == "wheel":
                await self.page.mouse.move(float(msg["x"]), float(msg["y"]))
                await self.page.mouse.wheel(float(msg["deltaX"]), float(msg["deltaY"]))
                return

            if kind == "key":
                key = str(msg["key"])
                if len(key) == 1 and not key.isascii():
                    await self.page.keyboard.insert_text(key)
                else:
                    await self.page.keyboard.press(key)
        except PlaywrightError as exc:
            print(f"[browser] input error ({kind}): {exc}", flush=True)

    async def stream_to(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.clients.add(websocket)
        if self.latest_frame:
            await websocket.send_text(self.latest_frame)

        try:
            while True:
                raw = await websocket.receive_text()
                await self._handle_input(raw)
        except WebSocketDisconnect:
            self.clients.discard(websocket)
