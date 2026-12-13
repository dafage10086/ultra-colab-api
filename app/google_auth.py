"""Google OAuth2 (Drive + Colab) and Google AI Ultra eligibility detection."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx

from app.config import AppConfig, data_dir

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
DRIVE_ABOUT_URL = "https://www.googleapis.com/drive/v3/about"
COLAB_TUNNEL_BASE = "https://colab.research.google.com"

SCOPES = [
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/colaboratory",
]

# Google AI Ultra includes high-tier GPUs (A100/H100) and large Drive storage (>= 10 TB; Ultra is 30 TB).
ULTRA_DRIVE_THRESHOLD_BYTES = 10 * (1024 ** 4)  # 10 TiB
ULTRA_GPU_MARKERS = {"A100", "H100", "A100_80GB", "L4"}


def _strip_xssi(text: str) -> str:
    if text.startswith(")]}'"):
        nl = text.find("\n")
        return text[nl + 1 :] if nl >= 0 else text[4:]
    return text


def evaluate_ultra_eligibility(drive_info: dict[str, Any] | None, colab_info: dict[str, Any] | None) -> dict[str, Any]:
    """Determine whether the signed-in Google account appears to have Google AI Ultra benefits."""
    limit_bytes = int(((drive_info or {}).get("storageQuota") or {}).get("limit") or 0)
    usage_bytes = int(((drive_info or {}).get("storageQuota") or {}).get("usage") or 0)
    free_bytes = max(0, limit_bytes - usage_bytes) if limit_bytes else 0

    eligible_gpus = [str(g).upper() for g in ((colab_info or {}).get("eligible_gpus") or [])]
    cu_balance = (colab_info or {}).get("balance")

    has_ultra_drive = limit_bytes >= ULTRA_DRIVE_THRESHOLD_BYTES
    has_a100_class = any("A100" in g or "H100" in g for g in eligible_gpus)
    has_cu = isinstance(cu_balance, (int, float)) and cu_balance > 0

    # Strict-yet-helpful Ultra classification:
    # Ultra gives 30TB Drive + A100/high CU; if either 30TB Drive or A100+CU is confirmed, mark eligible.
    is_ultra = bool(has_ultra_drive or (has_a100_class and has_cu))

    reasons: list[str] = []
    if is_ultra:
        if has_ultra_drive:
            reasons.append(f"云盘总容量 {limit_bytes / (1024 ** 4):.1f} TB（符合 Ultra 超大云盘）")
        if has_a100_class:
            reasons.append(f"Colab 支持旗舰显卡: {', '.join(eligible_gpus)}")
        if has_cu:
            reasons.append(f"当前可用官方算力单元: {cu_balance:.1f} CU")
    else:
        if limit_bytes and not has_ultra_drive:
            reasons.append(f"当前云盘容量仅 {limit_bytes / (1024 ** 3):.0f} GB（Ultra 官方为 30 TB，普通 15 GB 存不下 20 GB+ 大模型）")
        if not has_a100_class:
            reasons.append("当前账号未检测到 A100 旗舰显卡配额")
        if not has_cu:
            reasons.append("当前账号可用 Colab 算力单元（CU）为 0")

    return {
        "eligible": is_ultra,
        "tier": "ultra" if is_ultra else "non_ultra",
        "drive_total_gb": round(limit_bytes / (1024 ** 3), 1) if limit_bytes else 0.0,
        "drive_free_gb": round(free_bytes / (1024 ** 3), 1) if free_bytes else 0.0,
        "eligible_gpus": eligible_gpus,
        "cu_balance": cu_balance,
        "reasons": reasons,
    }


class GoogleAuthManager:
    """Handles browser OAuth2 PKCE flow, token persistence, refresh, and Ultra check."""

    def __init__(self, config: AppConfig, token_path: Path | None = None):
        self.config = config
        self.token_path = token_path or (data_dir() / "google_token.json")
        self._pending_states: dict[str, dict[str, str]] = {}

    def load_token(self) -> dict[str, Any] | None:
        if not self.token_path.is_file():
            return None
        try:
            doc = json.loads(self.token_path.read_text(encoding="utf-8"))
            return doc if isinstance(doc, dict) and doc.get("access_token") else None
        except Exception:
            return None

    def save_token(self, token: dict[str, Any]) -> None:
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.token_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(token, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.token_path)

    def clear_token(self) -> None:
        self.token_path.unlink(missing_ok=True)

    def build_auth_url(self, redirect_uri: str) -> dict[str, str]:
        client_id, _ = self.config.oauth_credentials()
        if not client_id:
            raise ValueError("请先填写你的 Google OAuth Client ID（支持环境变量 ULTRA_COLAB_CLIENT_ID 或界面设置）")
        state = secrets.token_urlsafe(24)
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
        self._pending_states[state] = {
            "verifier": verifier,
            "redirect_uri": redirect_uri,
            "created_at": str(time.time()),
        }
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        return {"auth_url": f"{GOOGLE_AUTH_URL}?{urlencode(params)}", "state": state}

    async def exchange_code(self, code: str, state: str) -> dict[str, Any]:
        pending = self._pending_states.pop(state, None)
        if not pending:
            raise ValueError("登录状态已过期，请重新点击「连接 Google Ultra 账号」")
        client_id, client_secret = self.config.oauth_credentials()
        form = {
            "client_id": client_id,
            "code": code,
            "code_verifier": pending["verifier"],
            "grant_type": "authorization_code",
            "redirect_uri": pending["redirect_uri"],
        }
        if client_secret:
            form["client_secret"] = client_secret

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(GOOGLE_TOKEN_URL, data=form)
            if resp.status_code != 200:
                raise RuntimeError(f"Google 授权换取令牌失败 (HTTP {resp.status_code}): {resp.text[:240]}")
            tok = resp.json()

        tok["expires_at"] = time.time() + int(tok.get("expires_in", 3600))
        self.save_token(tok)
        return tok

    async def get_valid_access_token(self) -> str:
        tok = self.load_token()
        if not tok:
            raise RuntimeError("尚未连接 Google 账号，请先完成第 1 步登录")
        if float(tok.get("expires_at") or 0) > time.time() + 90:
            return str(tok["access_token"])

        refresh = tok.get("refresh_token")
        if not refresh:
            raise RuntimeError("Google 登录已过期且无刷新令牌，请重新登录一次")

        client_id, client_secret = self.config.oauth_credentials()
        form = {
            "client_id": client_id,
            "refresh_token": refresh,
            "grant_type": "refresh_token",
        }
        if client_secret:
            form["client_secret"] = client_secret

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(GOOGLE_TOKEN_URL, data=form)
            if resp.status_code != 200:
                raise RuntimeError(f"刷新 Google 令牌失败 (HTTP {resp.status_code})，请重新登录")
            refreshed = resp.json()

        tok["access_token"] = refreshed["access_token"]
        tok["expires_at"] = time.time() + int(refreshed.get("expires_in", 3600))
        self.save_token(tok)
        return str(tok["access_token"])

    async def fetch_drive_about(self, access_token: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                DRIVE_ABOUT_URL,
                params={"fields": "user(displayName,emailAddress),storageQuota(limit,usage)"},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            resp.raise_for_status()
            return resp.json()

    async def fetch_colab_ccu(self, access_token: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{COLAB_TUNNEL_BASE}/tun/m/ccu-info",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "X-Colab-Client-Agent": "colab-cli",
                },
            )
            resp.raise_for_status()
            raw = json.loads(_strip_xssi(resp.text))
            if isinstance(raw, list):
                raw = dict(
                    zip(
                        (
                            "currentBalance",
                            "consumptionRateHourly",
                            "assignmentsCount",
                            "eligibleGpus",
                            "unused4",
                            "unused5",
                            "eligibleTpus",
                        ),
                        raw,
                    )
                )
            return {
                "balance": raw.get("currentBalance"),
                "consumption_rate": raw.get("consumptionRateHourly"),
                "assignments_count": raw.get("assignmentsCount"),
                "eligible_gpus": [str(g).upper() for g in (raw.get("eligibleGpus") or [])],
            }

    async def check_status_and_ultra(self) -> dict[str, Any]:
        tok = self.load_token()
        if not tok:
            return {"connected": False, "user": None, "ultra": None}
        try:
            access = await self.get_valid_access_token()
            drive_info = await self.fetch_drive_about(access)
            colab_info = await self.fetch_colab_ccu(access)
            ultra = evaluate_ultra_eligibility(drive_info, colab_info)
            return {
                "connected": True,
                "user": drive_info.get("user") or {},
                "ultra": ultra,
            }
        except Exception as exc:
            return {"connected": False, "error": str(exc), "user": None, "ultra": None}
