from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware
import httpx
from playwright.async_api import Error as PlaywrightError

from browser import BrowserSession
from config import settings
from crm import run_tool
from realtime import create_client_secret

browser_session = BrowserSession(start_url=settings.espocrm_url)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await browser_session.start()
    yield
    await browser_session.stop()


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/session")
async def create_voice_session() -> dict[str, Any]:
    try:
        return await create_client_secret()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        ) from exc


@app.post("/api/tools/{tool_name}")
async def execute_tool(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    if not browser_session.page:
        raise HTTPException(status_code=503, detail="Browser session is not ready.")
    print(f"[tool] {tool_name} {args}", flush=True)
    try:
        await browser_session.ensure_logged_in()
        return await run_tool(
            browser_session.page,
            tool_name,
            args,
            on_cursor=browser_session.broadcast_cursor,
        )
    except (PlaywrightError, ValueError) as exc:
        print(f"[tool] error in {tool_name}: {exc}", flush=True)
        return {"error": str(exc)}


@app.websocket("/ws/screen")
async def ws_screen(websocket: WebSocket) -> None:
    await browser_session.stream_to(websocket)
