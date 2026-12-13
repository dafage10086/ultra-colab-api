"""Local configuration, API key management, and data directory helpers."""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import sys
import threading
from typing import Any


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def static_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "app" / "static"
    return Path(__file__).resolve().parent / "static"


def data_dir() -> Path:
    override = (os.environ.get("ULTRA_COLAB_DATA_DIR") or "").strip()
    base = Path(override) if override else (app_root() / "data")
    base.mkdir(parents=True, exist_ok=True)
    return base


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


class AppConfig:
    """Thread-safe local config persisted in data/config.json (never committed)."""

    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "config.json")
        self._lock = threading.RLock()
        self._data = self._load_or_init()

    def _load_or_init(self) -> dict[str, Any]:
        seed: dict[str, Any] = {}
        example = app_root() / "config.json"
        if example.is_file() and example.resolve() != self.path.resolve():
            try:
                seed = json.loads(example.read_text(encoding="utf-8"))
            except Exception:
                seed = {}

        saved: dict[str, Any] = {}
        if self.path.is_file():
            try:
                saved = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:
                saved = {}

        merged: dict[str, Any] = {
            "host": saved.get("host") or seed.get("host") or os.environ.get("ULTRA_COLAB_HOST") or "127.0.0.1",
            "port": int(saved.get("port") or seed.get("port") or os.environ.get("ULTRA_COLAB_PORT") or 8790),
            "api_key": saved.get("api_key") or os.environ.get("ULTRA_COLAB_API_KEY") or f"sk-ultra-{secrets.token_urlsafe(20)}",
            "oauth": {
                "client_id": (saved.get("oauth") or {}).get("client_id")
                or (seed.get("oauth") or {}).get("client_id")
                or os.environ.get("ULTRA_COLAB_CLIENT_ID")
                or "",
                "client_secret": (saved.get("oauth") or {}).get("client_secret")
                or (seed.get("oauth") or {}).get("client_secret")
                or os.environ.get("ULTRA_COLAB_CLIENT_SECRET")
                or "",
            },
            "brand": {
                "app_title": (saved.get("brand") or {}).get("app_title")
                or (seed.get("brand") or {}).get("app_title")
                or "Ultra Colab API · 官方算力一键转接口",
                "fallback_api_label": (saved.get("brand") or {}).get("fallback_api_label")
                or (seed.get("brand") or {}).get("fallback_api_label")
                or os.environ.get("ULTRA_FALLBACK_API_LABEL")
                or "",
                "fallback_api_url": (saved.get("brand") or {}).get("fallback_api_url")
                or (seed.get("brand") or {}).get("fallback_api_url")
                or os.environ.get("ULTRA_FALLBACK_API_URL")
                or "",
                "community_label": (saved.get("brand") or {}).get("community_label")
                or (seed.get("brand") or {}).get("community_label")
                or os.environ.get("ULTRA_COMMUNITY_LABEL")
                or "",
                "community_url": (saved.get("brand") or {}).get("community_url")
                or (seed.get("brand") or {}).get("community_url")
                or os.environ.get("ULTRA_COMMUNITY_URL")
                or "",
            },
        }
        _atomic_write_json(self.path, merged)
        return merged

    @property
    def host(self) -> str:
        with self._lock:
            return str(self._data["host"])

    @property
    def port(self) -> int:
        with self._lock:
            return int(self._data["port"])

    @property
    def api_key(self) -> str:
        with self._lock:
            return str(self._data["api_key"])

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def oauth_credentials(self) -> tuple[str, str]:
        with self._lock:
            oa = self._data.get("oauth") or {}
            return str(oa.get("client_id") or "").strip(), str(oa.get("client_secret") or "").strip()

    def set_oauth_credentials(self, client_id: str, client_secret: str) -> None:
        with self._lock:
            self._data["oauth"] = {
                "client_id": client_id.strip(),
                "client_secret": client_secret.strip(),
            }
            _atomic_write_json(self.path, self._data)

    def rotate_api_key(self) -> str:
        with self._lock:
            new_key = f"sk-ultra-{secrets.token_urlsafe(20)}"
            self._data["api_key"] = new_key
            _atomic_write_json(self.path, self._data)
            return new_key

    def verify_api_key(self, candidate: str) -> bool:
        if not candidate:
            return False
        return secrets.compare_digest(candidate.strip(), self.api_key)

    def brand_view(self) -> dict[str, str]:
        with self._lock:
            return dict(self._data.get("brand") or {})
