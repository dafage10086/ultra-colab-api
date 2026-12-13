"""FastAPI entrypoint & desktop browser auto-launcher for Ultra Colab API."""
from __future__ import annotations

import os
from pathlib import Path
import threading
import time
from typing import Any
import webbrowser

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
import httpx
import uvicorn

from app import __version__
from app.colab_engine import ColabEngine
from app.config import AppConfig, static_root
from app.google_auth import GoogleAuthManager
from app.openai_gateway import CATALOG_MODELS, build_openai_router


def create_app(config: AppConfig | None = None, auth: GoogleAuthManager | None = None, engine: ColabEngine | None = None) -> FastAPI:
    cfg = config or AppConfig()
    ga = auth or GoogleAuthManager(cfg)
    eng = engine or ColabEngine(ga)

    app = FastAPI(title="Ultra Colab API", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(build_openai_router(cfg, eng))

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__, "base_url": cfg.base_url}

    @app.get("/api/status")
    async def api_status(check_google: bool = False) -> dict[str, Any]:
        cid, _ = cfg.oauth_credentials()
        google_info = await ga.check_status_and_ultra() if check_google else {"connected": bool(ga.load_token()), "user": None, "ultra": None}
        return {
            "version": __version__,
            "base_url": cfg.base_url,
            "api_key": cfg.api_key,
            "oauth_configured": bool(cid),
            "google": google_info,
            "runtime": eng.snapshot(),
            "models": CATALOG_MODELS,
            "brand": cfg.brand_view(),
        }

    @app.post("/api/oauth/config")
    async def set_oauth_config(payload: dict[str, Any]) -> JSONResponse:
        cid = str(payload.get("client_id") or "").strip()
        csec = str(payload.get("client_secret") or "").strip()
        if not cid:
            return JSONResponse({"error": "Client ID 不能为空"}, status_code=400)
        cfg.set_oauth_credentials(cid, csec)
        return JSONResponse({"ok": True, "oauth_configured": True})

    @app.post("/api/oauth/start")
    async def oauth_start(request: Request) -> JSONResponse:
        redirect_uri = f"http://127.0.0.1:{cfg.port}/api/oauth/callback"
        try:
            res = ga.build_auth_url(redirect_uri=redirect_uri)
            return JSONResponse({"ok": True, **res})
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.get("/api/oauth/callback")
    async def oauth_callback(code: str = "", state: str = "", error: str = "") -> HTMLResponse:
        if error:
            return HTMLResponse(f"<h3>Google 授权已取消：{error}</h3><p>可以关闭此页面返回控制台。</p>", status_code=400)
        try:
            await ga.exchange_code(code=code, state=state)
            return HTMLResponse(
                "<!doctype html><html><meta charset='utf-8'><body style='font-family:sans-serif;text-align:center;padding:60px'>"
                "<h2>✅ Google 账号连接成功！</h2><p>正在返回 Ultra Colab API 控制台并自动检测 Ultra 资格…</p>"
                "<script>setTimeout(()=>location.href='/',1000)</script></body></html>"
            )
        except Exception as exc:
            return HTMLResponse(f"<h3>授权失败</h3><pre>{exc}</pre><a href='/'>返回控制台</a>", status_code=400)

    @app.post("/api/oauth/logout")
    async def oauth_logout() -> dict[str, Any]:
        ga.clear_token()
        return {"ok": True}

    @app.post("/api/runtime/start")
    async def runtime_start(payload: dict[str, Any]) -> JSONResponse:
        gpu = str((payload or {}).get("gpu") or "A100")
        high_ram = bool((payload or {}).get("high_ram", True))
        modes = (payload or {}).get("modes") or ["image", "video"]
        try:
            snap = await eng.start(gpu=gpu, high_ram=high_ram, modes=modes)
            return JSONResponse({"ok": True, "runtime": snap})
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc), "runtime": eng.snapshot()}, status_code=502)

    @app.post("/api/runtime/stop")
    async def runtime_stop() -> dict[str, Any]:
        snap = await eng.stop()
        return {"ok": True, "runtime": snap}

    @app.post("/api/key/rotate")
    async def rotate_key() -> dict[str, Any]:
        return {"ok": True, "api_key": cfg.rotate_api_key()}

    @app.get("/api/network/check")
    async def network_check() -> dict[str, Any]:
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get("https://colab.research.google.com/robots.txt")
                ok = r.status_code < 500
        except Exception as exc:
            return {"ok": False, "latency_ms": int((time.monotonic() - t0) * 1000), "error": str(exc)}
        return {"ok": ok, "latency_ms": int((time.monotonic() - t0) * 1000)}

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(static_root() / "index.html")

    return app


def run_desktop() -> None:
    cfg = AppConfig()
    app = create_app(cfg)
    url = f"http://127.0.0.1:{cfg.port}"

    if os.environ.get("ULTRA_NO_BROWSER") != "1":
        def _open():
            time.sleep(1.2)
            try:
                webbrowser.open(url)
            except Exception:
                pass
        threading.Thread(target=_open, daemon=True).start()

    print("=" * 60)
    print(f"  Ultra Colab API v{__version__} 已启动")
    print(f"  控制台地址: {url}")
    print(f"  OpenAI 接口: {cfg.base_url}")
    print("  提示: 本工具专为 Google AI Ultra 订阅用户激活官方赠送算力")
    print("=" * 60)
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level="warning")


if __name__ == "__main__":
    run_desktop()
