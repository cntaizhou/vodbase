"""外部语音合成（右键预设的第 5 个环节）：优先本机 GPT-SoVITS，失败时回落外部 TTS 模型。

目前接入的是火山引擎语音合成 v1 接口（POST {base}/api/v1/tts），只对本机配音失败、
并且管理员在「默认模型设置 → 外部语音合成」里选用了火山语音模型（如 Doubao-Seed-TTS-3.0）
且配置了火山密钥时才会调用。外部合成成功会把调用次数和字符数记入 usage_log，
失败则抛出明确原因，不编造配音。

接口说明（火山引擎语音技术 v1）：
- 地址：POST {base}/api/v1/tts，Header：Authorization: Bearer {access_token}
- 请求体：{"app": {"appid": "", "token": "access_token", "cluster": "volcano_tts"},
           "user": {"uid": "qianmu"},
           "audio": {"voice_type": "BV001_streaming", "encoding": "mp3", "speed_ratio": 1.0},
           "request": {"reqid": "<uuid>", "text": "...", "text_type": "plain", "operation": "query"}}
- 响应：{"code": 3000, "data": "<base64 音频>"}；code 非 3000 时为错误。
不同语音模型（Seed-TTS-3.0 / Seed-Audio）的调用参数可能不同，这里用通用 voice_type 配置项；
调用失败只回退说明，不会假装已经配音。
"""

from __future__ import annotations

import base64
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

from app.db import log_usage
from models.store import mask_key, provider_base, provider_keys, resolve_stage_override

DEFAULT_VOICE_TYPE = "BV001_streaming"
DEFAULT_CLUSTER = "volcano_tts"
SUPPORTED_PROVIDERS = ("volcengine",)


def _resolve_model(project_id: str = "", tier: str = "成片档") -> dict[str, Any] | None:
    model, _source = resolve_stage_override(
        "语音", tier, project_id, providers=SUPPORTED_PROVIDERS
    )
    return model


def configured_external_model(project_id: str = "") -> dict[str, Any] | None:
    """检查是否已有可用的外部语音合成预设：选了火山语音模型且服务商有密钥。"""
    model = _resolve_model(project_id, "成片档") or _resolve_model(project_id, "试看档")
    if not model:
        return None
    provider = str(model.get("provider") or "")
    if provider not in SUPPORTED_PROVIDERS:
        return None
    if not provider_keys(provider):
        return None
    return model


def _call_volc_tts(model: dict[str, Any], text: str, dest: Path, timeout: float = 120.0) -> dict[str, Any]:
    provider = "volcengine"
    keys = provider_keys(provider)
    if not keys:
        raise RuntimeError("火山引擎没有可用密钥，外部语音合成没有调用")
    call_id = str(model.get("call_id") or "").strip()
    if not call_id:
        raise RuntimeError(f"{model.get('id') or '语音模型'} 的调用 ID 待核对，未调用")
    base = provider_base(provider).rstrip("/")
    # 兼容已经带 /api/v1 的服务商地址
    url = base + ("/tts" if base.endswith("/api/v1") else "/api/v1/tts")
    reqid = uuid.uuid4().hex
    payload = {
        "app": {"appid": "", "token": keys[0], "cluster": DEFAULT_CLUSTER},
        "user": {"uid": "qianmu"},
        "audio": {"voice_type": DEFAULT_VOICE_TYPE, "encoding": "mp3", "speed_ratio": 1.0},
        "request": {"reqid": reqid, "text": text, "text_type": "plain", "operation": "query"},
    }
    started = time.time()
    last_error = ""
    for key in keys:
        payload["app"]["token"] = key
        try:
            with httpx.Client(timeout=timeout, trust_env=False) as client:
                res = client.post(url, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, json=payload)
            body: Any
            try:
                body = res.json()
            except Exception:  # noqa: BLE001
                body = {"code": res.status_code, "message": res.text[:200]}
            code = body.get("code") if isinstance(body, dict) else res.status_code
            if res.status_code >= 400 or code not in (3000, "3000", 0, "0"):
                last_error = str((body or {}).get("message") or f"HTTP {res.status_code}")[:200]
                continue
            data = body.get("data") if isinstance(body, dict) else ""
            raw = b""
            if isinstance(data, str) and data:
                raw = base64.b64decode(data)
            elif isinstance(body, dict) and body.get("audio"):
                raw = base64.b64decode(str(body["audio"]))
            if len(raw) < 500:
                last_error = "外部语音接口没有返回可用音频"
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
            return {
                "ok": True,
                "path": str(dest),
                "provider": provider,
                "model": model.get("id"),
                "call_id": call_id,
                "key_mask": mask_key(key),
                "elapsed_ms": int((time.time() - started) * 1000),
                "engine": "火山语音合成 v1",
            }
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)[:200]
            continue
    raise RuntimeError(last_error or "外部语音合成调用失败")


def synthesize_external(
    text: str,
    dest: Path,
    project_id: str = "",
    stage: str = "配音回落",
    tier: str = "成片档",
) -> dict[str, Any]:
    """外部语音合成；不调用 GPT-SoVITS。算不出来或未配置时抛出原因。"""
    model = _resolve_model(project_id, tier) or _resolve_model(project_id, "试看档")
    if not model:
        raise RuntimeError("未配置外部语音合成模型（默认模型设置 → 外部语音合成）")
    provider = str(model.get("provider") or "")
    if provider not in SUPPORTED_PROVIDERS:
        raise RuntimeError(f"外部语音合成暂只接入火山引擎，当前选的是 {provider}")
    if not provider_keys(provider):
        raise RuntimeError("外部语音合成所选服务商没有配置密钥")
    chars = len(str(text or ""))
    try:
        result = _call_volc_tts(model, text, dest)
    except Exception as exc:  # noqa: BLE001
        log_usage(
            project_id=project_id or None,
            provider=provider,
            model=model.get("id"),
            capability="语音",
            tier=tier,
            stage=stage,
            ok=False,
            detail=str(exc)[:240],
        )
        raise
    log_usage(
        project_id=project_id or None,
        provider=provider,
        model=model.get("id"),
        capability="语音",
        tier=tier,
        stage=stage,
        key_mask=result.get("key_mask"),
        elapsed_ms=result.get("elapsed_ms"),
        tokens_in=chars,
        ok=True,
        detail=f"外部语音合成；字符数 {chars}",
    )
    return result


def status(project_id: str = "") -> dict[str, Any]:
    model = configured_external_model(project_id)
    return {
        "configured": bool(model),
        "provider": str(model.get("provider")) if model else "",
        "model": model.get("id") if model else "",
        "name": model.get("name") if model else "",
        "note": "本机 GPT-SoVITS 仍是默认配音；外部语音合成仅在所选预设可用且本机配音失败时回落调用。",
    }
