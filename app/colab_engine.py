"""Colab A100/L4 runtime lifecycle, Jupyter execution, and ComfyUI/LLM bootstrapper."""
from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime
import json
from pathlib import Path
import time
from typing import Any
from urllib.parse import quote
import uuid

import httpx
import websockets

from app.config import data_dir
from app.google_auth import COLAB_TUNNEL_BASE, GoogleAuthManager, _strip_xssi

COMFY_BOOTSTRAP_SCRIPT = r"""
import os, subprocess, sys, time, urllib.request
from pathlib import Path

MODES = __MODES_JSON__
ROOT = Path('/content/UltraColabStudio')
COMFY = ROOT / 'ComfyUI'
DRIVE_CACHE = Path('/content/drive/MyDrive/UltraColabModels')
ROOT.mkdir(parents=True, exist_ok=True)

def run(cmd, cwd=None):
    print('>>', ' '.join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)

if not COMFY.exists():
    run(['git', 'clone', '--depth', '1', 'https://github.com/comfyanonymous/ComfyUI.git', str(COMFY)])
    run([sys.executable, '-m', 'pip', 'install', '-q', '-r', str(COMFY / 'requirements.txt'), 'huggingface_hub'])

os.environ['HF_XET_HIGH_PERFORMANCE'] = '1'
from huggingface_hub import hf_hub_download

MODELS = []
if 'image' in MODES:
    MODELS.extend([
        ('ml-resources/flux-3-image-klein-comfy', 'diffusion_models/flux3-image-klein-base-bf16.safetensors', 'diffusion_models', 'flux3-image-klein-base-bf16.safetensors'),
        ('ml-resources/flux-3-image-klein-comfy', 'text_encoders/qwen3vl_4b_bf16.safetensors', 'text_encoders', 'qwen3vl_4b_bf16.safetensors'),
        ('ml-resources/flux-3-image-klein-comfy', 'vae/flux2-vae.safetensors', 'vae', 'flux2-vae.safetensors'),
    ])
if 'video' in MODES:
    MODELS.extend([
        ('Comfy-Org/MiniMax-H3', 'diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors', 'diffusion_models', 'minimax_h3_fl2va_pruned_int8_convrot.safetensors'),
        ('Comfy-Org/MiniMax-H3', 'text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors', 'text_encoders', 'qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors'),
        ('Comfy-Org/MiniMax-H3', 'vae/minimax_h3_video_vae_fp16.safetensors', 'vae', 'minimax_h3_video_vae_fp16.safetensors'),
        ('Comfy-Org/MiniMax-H3', 'vae/minimax_h3_audio_vae_fp32.safetensors', 'vae', 'minimax_h3_audio_vae_fp32.safetensors'),
        ('lightx2v/Minimax-h3-Turbo', 'minimax_h3_fl2v_turbo_8step_v1.2_768p_comfyui_bf16.safetensors', 'loras', 'minimax_h3_fl2v_turbo_8step_v1.2_768p_comfyui_bf16.safetensors'),
    ])

for repo_id, repo_path, sub, fname in MODELS:
    dst = COMFY / 'models' / sub / fname
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.stat().st_size > 10_000_000:
        print(f'MODEL_CACHED: {fname}', flush=True)
        continue
    drive_file = DRIVE_CACHE / sub / fname
    if drive_file.exists() and drive_file.stat().st_size > 10_000_000:
        dst.symlink_to(drive_file)
        print(f'MODEL_LINKED_DRIVE: {fname}', flush=True)
        continue
    print(f'DOWNLOADING: {repo_id}/{repo_path}', flush=True)
    p = hf_hub_download(repo_id=repo_id, filename=repo_path, token=False)
    dst.symlink_to(Path(p))
    print(f'MODEL_READY: {fname}', flush=True)

# Start ComfyUI on 127.0.0.1:8188 if not already alive
alive = False
try:
    alive = urllib.request.urlopen('http://127.0.0.1:8188/system_stats', timeout=2).status == 200
except Exception:
    alive = False

if not alive:
    log_f = open(ROOT / 'comfy.log', 'ab')
    subprocess.Popen(
        [sys.executable, str(COMFY / 'main.py'), '--listen', '127.0.0.1', '--port', '8188', '--disable-auto-launch'],
        cwd=str(COMFY),
        stdout=log_f,
        stderr=log_f,
        start_new_session=True,
    )
    for _ in range(60):
        try:
            if urllib.request.urlopen('http://127.0.0.1:8188/system_stats', timeout=2).status == 200:
                alive = True
                break
        except Exception:
            time.sleep(1.5)

print('COMFY_READY=' + str(alive), flush=True)
"""


class ColabEngine:
    """Manages a single Google AI Ultra Colab runtime and proxies requests to it."""

    def __init__(self, auth: GoogleAuthManager, state_path: Path | None = None):
        self.auth = auth
        self.state_path = state_path or (data_dir() / "runtime_state.json")
        self._lock = asyncio.Lock()
        self._logs: deque[dict[str, str]] = deque(maxlen=100)
        self.state: dict[str, Any] = self._load_state()

    def _load_state(self) -> dict[str, Any]:
        if self.state_path.is_file():
            try:
                doc = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(doc, dict):
                    return doc
            except Exception:
                pass
        return {"status": "off", "endpoint": "", "gpu": "", "modes": [], "started_at": None}

    def _save_state(self, **patch: Any) -> None:
        self.state.update(patch)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.state_path)

    def _log(self, level: str, message: str) -> None:
        self._logs.append({"time": datetime.now().strftime("%H:%M:%S"), "level": level, "message": message[:400]})

    def snapshot(self) -> dict[str, Any]:
        started = self.state.get("started_at")
        uptime_sec = int(time.time() - started) if (self.state.get("status") == "ready" and started) else 0
        return {
            "status": self.state.get("status", "off"),
            "endpoint": self.state.get("endpoint", ""),
            "gpu": self.state.get("gpu", ""),
            "modes": self.state.get("modes") or [],
            "uptime_seconds": uptime_sec,
            "logs": list(self._logs)[-30:],
        }

    async def _tun_request(self, method: str, path: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> Any:
        token = await self.auth.get_valid_access_token()
        req_headers = {
            "Authorization": f"Bearer {token}",
            "X-Colab-Client-Agent": "colab-cli",
            **(headers or {}),
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.request(method, f"{COLAB_TUNNEL_BASE}{path}", params=params, headers=req_headers)
            resp.raise_for_status()
            return json.loads(_strip_xssi(resp.text)) if resp.text.strip() else {}

    async def _list_assignments(self) -> list[dict[str, Any]]:
        data = await self._tun_request("GET", "/tun/m/assignments")
        return data if isinstance(data, list) else (data.get("assignments") or [])

    async def _ensure_proxy(self) -> tuple[str, str]:
        if self.state.get("proxy_token") and float(self.state.get("proxy_expires_at") or 0) > time.time() + 120:
            return str(self.state["proxy_url"]), str(self.state["proxy_token"])
        ep = self.state.get("endpoint")
        if not ep:
            raise RuntimeError("Colab 实例尚未启动，请先点击「一键启动算力」")
        rows = await self._list_assignments()
        matched = next((r for r in rows if r.get("endpoint") == ep), None)
        if not matched:
            self._save_state(status="off", endpoint="", proxy_url="", proxy_token="")
            raise RuntimeError("Colab 实例已回收，请重新点击「一键启动算力」")
        p = matched.get("runtimeProxyInfo") or {}
        self._save_state(
            proxy_url=str(p["url"]).rstrip("/"),
            proxy_token=str(p["token"]),
            proxy_expires_at=time.time() + int(p.get("tokenExpiresInSeconds") or 3600),
        )
        return str(self.state["proxy_url"]), str(self.state["proxy_token"])

    async def start(self, *, gpu: str = "A100", high_ram: bool = True, modes: list[str] | None = None) -> dict[str, Any]:
        async with self._lock:
            selected_modes = modes or ["image", "video"]
            self._save_state(status="starting", gpu=gpu.upper(), modes=selected_modes)
            self._log("info", f"正在向 Google AI Ultra 申请 {gpu.upper()} 算力实例…")

            try:
                # 1. Reuse existing active assignment if present
                existing = await self._list_assignments()
                assigned = existing[0] if existing else None

                if assigned is None:
                    params: dict[str, Any] = {"nbh": "ultra-colab-api", "variant": "GPU", "accelerator": gpu.upper()}
                    if high_ram:
                        params["shape"] = "hm"
                    first = await self._tun_request("GET", "/tun/m/assign", params=params)
                    if isinstance(first, dict) and first.get("endpoint"):
                        assigned = first
                    else:
                        xsrf = (first or {}).get("token") if isinstance(first, dict) else ""
                        assigned = await self._tun_request(
                            "POST",
                            "/tun/m/assign",
                            params=params,
                            headers={"X-Goog-Colab-Token": str(xsrf)} if xsrf else {},
                        )

                if not isinstance(assigned, dict) or not assigned.get("endpoint"):
                    raise RuntimeError("未能分配到 Colab GPU 实例，请确认账号已开通 Google AI Ultra 且有可用 CU")

                p = assigned.get("runtimeProxyInfo") or {}
                self._save_state(
                    endpoint=assigned["endpoint"],
                    proxy_url=str(p["url"]).rstrip("/"),
                    proxy_token=str(p["token"]),
                    proxy_expires_at=time.time() + int(p.get("tokenExpiresInSeconds") or 3600),
                )
                self._log("ok", f"已成功领到官方 GPU 实例: {assigned['endpoint']}")

                # 2. Bootstrap ComfyUI + public ungated models inside Colab runtime
                self._log("info", f"正在自动部署 ComfyUI 并同步模型 ({', '.join(selected_modes)})…")
                boot_code = COMFY_BOOTSTRAP_SCRIPT.replace("__MODES_JSON__", json.dumps(selected_modes))
                out = await self.execute_python(boot_code, timeout=600.0)
                if "COMFY_READY=True" not in out:
                    self._log("warn", f"ComfyUI 初始化输出: {out[-200:]}")
                self._save_state(status="ready", started_at=time.time())
                self._log("ok", "云端引擎已就绪！本地 OpenAI /v1 接口现在可以直接调用了。")
                return self.snapshot()
            except Exception as exc:
                self._save_state(status="error")
                self._log("error", f"启动失败: {exc}")
                raise

    async def stop(self) -> dict[str, Any]:
        async with self._lock:
            ep = self.state.get("endpoint")
            if ep:
                try:
                    await self._tun_request("POST", "/tun/m/unassign/" + quote(str(ep), safe=""))
                    self._log("ok", f"已安全释放 Colab 实例 {ep}，停止消耗官方算力！")
                except Exception as exc:
                    self._log("warn", f"释放实例提示: {exc}")
            self._save_state(status="off", endpoint="", proxy_url="", proxy_token="", kernel_id="", started_at=None)
            return self.snapshot()

    async def execute_python(self, code: str, *, timeout: float = 120.0) -> str:
        proxy_url, proxy_token = await self._ensure_proxy()
        params = {"colab-runtime-proxy-token": proxy_token, "authuser": "0"}
        headers = {"X-Colab-Client-Agent": "colab-cli", "X-Colab-Runtime-Proxy-Token": proxy_token}

        kernel_id = self.state.get("kernel_id")
        async with httpx.AsyncClient(timeout=20.0) as client:
            if not kernel_id:
                r = await client.post(f"{proxy_url}/api/kernels", json={"name": "python3"}, params=params, headers=headers)
                r.raise_for_status()
                kernel_id = r.json()["id"]
                self._save_state(kernel_id=kernel_id)

        ws_url = proxy_url.replace("https://", "wss://").replace("http://", "ws://")
        ws_url = f"{ws_url}/api/kernels/{quote(str(kernel_id), safe='')}/channels?colab-runtime-proxy-token={quote(proxy_token, safe='')}&authuser=0"
        msg_id = uuid.uuid4().hex
        req_msg = {
            "header": {
                "msg_id": msg_id,
                "username": "ultra",
                "session": uuid.uuid4().hex,
                "msg_type": "execute_request",
                "version": "5.3",
            },
            "parent_header": {},
            "metadata": {},
            "content": {
                "code": code,
                "silent": False,
                "store_history": False,
                "user_expressions": {},
                "allow_stdin": False,
            },
            "channel": "shell",
        }
        outputs: list[str] = []
        async with websockets.connect(ws_url, additional_headers=headers, open_timeout=20) as ws:
            await ws.send(json.dumps(req_msg))
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                raw = await asyncio.wait_for(ws.recv(), timeout=max(1.0, deadline - time.monotonic()))
                msg = json.loads(raw)
                if (msg.get("parent_header") or {}).get("msg_id") != msg_id:
                    continue
                mtype = msg.get("msg_type")
                content = msg.get("content") or {}
                if mtype == "stream":
                    outputs.append(str(content.get("text") or ""))
                elif mtype == "error":
                    raise RuntimeError(f"Colab 执行报错: {content.get('ename')}: {content.get('evalue')}")
                elif mtype == "execute_reply":
                    break
        return "".join(outputs)

    async def generate_image_b64(self, *, prompt: str, model: str, width: int = 1024, height: int = 1024, steps: int = 8) -> str:
        """Run a ComfyUI FLUX3 generation inside Colab and return PNG base64."""
        if self.state.get("status") != "ready":
            raise RuntimeError("Colab 显卡尚未开机：请先在网页控制台完成第 2 步「一键启动算力」")
        remote_code = f"""
import base64, json, time, urllib.request
from pathlib import Path

wf = {{
  "1": {{"class_type": "UNETLoader", "inputs": {{"unet_name": "flux3-image-klein-base-bf16.safetensors", "weight_dtype": "default"}}}},
  "2": {{"class_type": "CLIPLoader", "inputs": {{"clip_name": "qwen3vl_4b_bf16.safetensors", "type": "flux3"}}}},
  "3": {{"class_type": "VAELoader", "inputs": {{"vae_name": "flux2-vae.safetensors"}}}},
  "4": {{"class_type": "CLIPTextEncode", "inputs": {{"text": {json.dumps(prompt)}, "clip": ["2", 0]}}}},
  "5": {{"class_type": "CLIPTextEncode", "inputs": {{"text": "", "clip": ["2", 0]}}}},
  "6": {{"class_type": "EmptyFlux2LatentImage", "inputs": {{"width": {int(width)}, "height": {int(height)}, "batch_size": 1}}}},
  "7": {{"class_type": "KSampler", "inputs": {{"model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0], "seed": {int(time.time()) % 2147483647}, "steps": {int(steps)}, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}}}},
  "8": {{"class_type": "VAEDecode", "inputs": {{"samples": ["7", 0], "vae": ["3", 0]}}}},
  "9": {{"class_type": "SaveImage", "inputs": {{"images": ["8", 0], "filename_prefix": "ultra_api"}}}}
}}
req = urllib.request.Request("http://127.0.0.1:8188/prompt", data=json.dumps({{"prompt": wf}}).encode(), headers={{"Content-Type": "application/json"}})
pid = json.loads(urllib.request.urlopen(req, timeout=15).read())["prompt_id"]
for _ in range(180):
    hist = json.loads(urllib.request.urlopen(f"http://127.0.0.1:8188/history/{{pid}}", timeout=10).read())
    if pid in hist:
        img_info = hist[pid]["outputs"]["9"]["images"][0]
        p = Path("/content/UltraColabStudio/ComfyUI/output") / img_info.get("subfolder", "") / img_info["filename"]
        print("B64_START:" + base64.b64encode(p.read_bytes()).decode("ascii") + ":B64_END")
        break
    time.sleep(1)
"""
        out = await self.execute_python(remote_code, timeout=200.0)
        if "B64_START:" not in out or ":B64_END" not in out:
            raise RuntimeError(f"云端生图未返回结果，请确认 FLUX3 模型已同步到云端: {out[-200:]}")
        return out.split("B64_START:", 1)[1].split(":B64_END", 1)[0].strip()

    async def generate_chat(self, *, messages: list[dict[str, Any]], model: str) -> str:
        """Forward chat request to local OpenAI-compatible LLM server on Colab (:18080)."""
        if self.state.get("status") != "ready":
            raise RuntimeError("Colab 显卡尚未开机：请先在网页控制台完成第 2 步「一键启动算力」")
        remote_code = f"""
import json, urllib.request
payload = {{"model": {json.dumps(model)}, "messages": {json.dumps(messages, ensure_ascii=False)}, "stream": False}}
req = urllib.request.Request("http://127.0.0.1:18080/v1/chat/completions", data=json.dumps(payload).encode("utf-8"), headers={{"Content-Type": "application/json"}})
resp = json.loads(urllib.request.urlopen(req, timeout=120).read().decode("utf-8"))
print("CHAT_START:" + json.dumps(resp["choices"][0]["message"]["content"], ensure_ascii=False) + ":CHAT_END")
"""
        out = await self.execute_python(remote_code, timeout=140.0)
        if "CHAT_START:" not in out or ":CHAT_END" not in out:
            raise RuntimeError("云端大模型服务 (:18080) 未启动，请在开机选项勾选「AI 对话写文」")
        return json.loads(out.split("CHAT_START:", 1)[1].split(":CHAT_END", 1)[0])
