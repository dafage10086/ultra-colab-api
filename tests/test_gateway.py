"""Automated tests for Ultra eligibility detection, auth guard, and OpenAI /v1 gateway."""
from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.colab_engine import ColabEngine
from app.config import AppConfig
from app.google_auth import GoogleAuthManager, evaluate_ultra_eligibility
from app.main import create_app
from app.openai_gateway import align_h3_frames


def test_ultra_eligibility_detection():
    # Ultra account: 30 TB Drive + A100 + CU balance
    ultra = evaluate_ultra_eligibility(
        {"storageQuota": {"limit": str(30 * (1024 ** 4)), "usage": str(100 * (1024 ** 3))}},
        {"eligible_gpus": ["A100", "L4"], "balance": 500.0},
    )
    assert ultra["eligible"] is True
    assert ultra["tier"] == "ultra"

    # Standard free account: 15 GB Drive + no A100 + 0 CU
    free = evaluate_ultra_eligibility(
        {"storageQuota": {"limit": str(15 * (1024 ** 3)), "usage": str(5 * (1024 ** 3))}},
        {"eligible_gpus": ["T4"], "balance": 0},
    )
    assert free["eligible"] is False
    assert free["tier"] == "non_ultra"
    assert len(free["reasons"]) >= 2


def test_h3_frame_alignment():
    assert align_h3_frames(5) == 124
    assert align_h3_frames(15) == 362
    assert (align_h3_frames(10) - 5) % 17 == 0


def test_openai_v1_routes_and_auth(tmp_path: Path):
    cfg = AppConfig(tmp_path / "config.json")
    auth = GoogleAuthManager(cfg, token_path=tmp_path / "token.json")
    eng = ColabEngine(auth, state_path=tmp_path / "runtime.json")
    eng.state["status"] = "ready"

    async def fake_img(**kw):
        return "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="

    async def fake_chat(**kw):
        return "Ultra 算力接口测试成功！"

    eng.generate_image_b64 = fake_img
    eng.generate_chat = fake_chat

    app = create_app(cfg, auth, eng)
    with TestClient(app) as client:
        # 1. Index HTML loads
        assert client.get("/").status_code == 200

        # 2. Unauthorized /v1/models rejected
        assert client.get("/v1/models").status_code == 401

        hdr = {"Authorization": f"Bearer {cfg.api_key}"}

        # 3. Authorized /v1/models returns image, video, chat models
        r_m = client.get("/v1/models", headers=hdr)
        assert r_m.status_code == 200
        ids = [x["id"] for x in r_m.json()["data"]]
        assert {"flux-3-fast", "flux-3-pro", "minimax-h3-video", "qwen-ultra-chat"}.issubset(set(ids))

        # 4. /v1/images/generations
        r_img = client.post("/v1/images/generations", headers=hdr, json={"model": "flux-3-fast", "prompt": "a cat"})
        assert r_img.status_code == 200
        assert r_img.json()["data"][0]["b64_json"].startswith("iVBOR")

        # 5. /v1/videos + polling
        r_vid = client.post("/v1/videos", headers=hdr, json={"model": "minimax-h3-video", "prompt": "sunset", "seconds": 15})
        assert r_vid.status_code == 200
        vid_id = r_vid.json()["id"]
        assert r_vid.json()["frames"] == 362
        r_poll = client.get(f"/v1/videos/{vid_id}", headers=hdr)
        assert r_poll.status_code == 200

        # 6. /v1/chat/completions
        r_chat = client.post("/v1/chat/completions", headers=hdr, json={"model": "qwen-ultra-chat", "messages": [{"role": "user", "content": "hi"}]})
        assert r_chat.status_code == 200
        assert r_chat.json()["choices"][0]["message"]["content"] == "Ultra 算力接口测试成功！"

        # 7. Rotate API key invalidates old key
        old_key = cfg.api_key
        r_rot = client.post("/api/key/rotate")
        assert r_rot.status_code == 200
        new_key = r_rot.json()["api_key"]
        assert new_key != old_key
        assert client.get("/v1/models", headers={"Authorization": f"Bearer {old_key}"}).status_code == 401
        assert client.get("/v1/models", headers={"Authorization": f"Bearer {new_key}"}).status_code == 200
