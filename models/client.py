from __future__ import annotations

import base64
import json
import time
from pathlib import Path
from typing import Any

import httpx

from models.catalog import unicom_call_id
from models.store import mask_key, provider_base, provider_keys


class ModelCallError(RuntimeError):
    pass


def _headers(provider: str, key: str) -> dict[str, str]:
    if provider == "vidu":
        return {"Authorization": f"Token {key}", "Content-Type": "application/json"}
    if provider == "google":
        return {"x-goog-api-key": key, "Content-Type": "application/json"}
    if provider == "anthropic":
        return {
            "Authorization": f"Bearer {key}",
            "anthropic-version": "2026-10-21",
            "content-type": "application/json",
        }
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _usage_from_response(provider: str, data: dict[str, Any]) -> tuple[int, int]:
    """从各家响应里取输入 / 输出 token 数；取不到或格式不同就记 0（只记调用次数）。"""
    if not isinstance(data, dict):
        return 0, 0
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    if provider in {"unicom", "deepseek", "volcengine", "openai"} or usage.get("prompt_tokens") is not None:
        try:
            return int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
        except (TypeError, ValueError):
            return 0, 0
    if provider == "anthropic":
        try:
            return int(usage.get("input_tokens") or 0), int(usage.get("output_tokens") or 0)
        except (TypeError, ValueError):
            return 0, 0
    if provider == "google":
        meta = data.get("usageMetadata") if isinstance(data.get("usageMetadata"), dict) else {}
        try:
            return int(meta.get("promptTokenCount") or 0), int(meta.get("candidatesTokenCount") or 0)
        except (TypeError, ValueError):
            return 0, 0
    return 0, 0


def chat(provider: str, model: dict[str, Any], messages: list[dict[str, Any]], timeout: float = 90) -> dict[str, Any]:
    keys = provider_keys(provider)
    if not keys:
        raise ModelCallError(f"{provider} 没有可用密钥")
    call_id = model.get("call_id") or ""
    if provider == "unicom":
        call_id = unicom_call_id(model.get("id") or model.get("call_id") or "", model.get("capabilities"))
    if not call_id:
        raise ModelCallError(f"{model['id']} 的调用 ID 待核对，未调用")
    last_error = ""
    started = time.time()
    for key in keys:
        try:
            out = _chat_once(provider, call_id, key, messages, timeout)
            if isinstance(out, dict):
                text = str(out.get("text") or "")
                tokens_in = int(out.get("tokens_in") or 0)
                tokens_out = int(out.get("tokens_out") or 0)
            else:
                text = str(out or "")
                tokens_in = tokens_out = 0
            return {
                "ok": True,
                "text": text,
                "provider": provider,
                "model": model["id"],
                "call_id": call_id,
                "key_mask": mask_key(key),
                "elapsed_ms": int((time.time() - started) * 1000),
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
            }
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            continue
    raise ModelCallError(last_error or "调用失败")


def _message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(str(item.get("text") or ""))
        return "".join(parts)
    return str(content or "")


def _split_data_url(url: str) -> tuple[str, str] | None:
    value = str(url or "")
    if not value.startswith("data:") or "," not in value:
        return None
    header, data = value.split(",", 1)
    mime = header[5:].split(";")[0] or "image/png"
    return mime, data


def _anthropic_content(content: Any) -> Any:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return _message_text(content)
    parts: list[dict[str, Any]] = []
    for item in content:
        if isinstance(item, str):
            if item:
                parts.append({"type": "text", "text": item})
            continue
        if not isinstance(item, dict):
            continue
        if item.get("type") == "image_url" or item.get("image_url"):
            url = item.get("image_url")
            if isinstance(url, dict):
                url = url.get("url")
            parsed = _split_data_url(str(url or ""))
            if parsed:
                mime, data = parsed
                parts.append({"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}})
            continue
        text = str(item.get("text") or "")
        if text:
            parts.append({"type": "text", "text": text})
    return parts or ""


def _google_parts(content: Any) -> list[dict[str, Any]]:
    if isinstance(content, str):
        return [{"text": content}]
    if not isinstance(content, list):
        return [{"text": _message_text(content)}]
    parts: list[dict[str, Any]] = []
    for item in content:
        if isinstance(item, str):
            if item:
                parts.append({"text": item})
            continue
        if not isinstance(item, dict):
            continue
        if item.get("type") == "image_url" or item.get("image_url"):
            url = item.get("image_url")
            if isinstance(url, dict):
                url = url.get("url")
            parsed = _split_data_url(str(url or ""))
            if parsed:
                mime, data = parsed
                parts.append({"inline_data": {"mime_type": mime, "data": data}})
            continue
        text = str(item.get("text") or "")
        if text:
            parts.append({"text": text})
    return parts or [{"text": ""}]


def _chat_once(provider: str, call_id: str, key: str, messages: list[dict[str, Any]], timeout: float) -> str:
    base = provider_base(provider).rstrip("/")
    with httpx.Client(timeout=timeout) as client:
        if provider in {"unicom", "deepseek", "volcengine", "openai"}:
            path = "/v1/chat/completions" if provider == "unicom" else "/chat/completions"
            if provider == "openai" and not base.endswith("/v1"):
                path = "/v1/chat/completions"
            url = base + path if not (provider == "openai" and base.endswith("/v1") and path.startswith("/v1")) else base + "/chat/completions"
            if provider == "unicom":
                url = base + "/v1/chat/completions"
            elif provider == "openai":
                url = (base if base.endswith("/v1") else base + "/v1") + "/chat/completions"
            else:
                url = base + "/chat/completions"
            payload = {"model": call_id, "messages": messages, "temperature": 0.7}
            res = client.post(url, headers=_headers(provider, key), json=payload)
            res.raise_for_status()
            data = res.json()
            tokens_in, tokens_out = _usage_from_response(provider, data)
            return {"text": _message_text(data["choices"][0]["message"].get("content")), "tokens_in": tokens_in, "tokens_out": tokens_out}
        if provider == "anthropic":
            url = base + "/v1/messages"
            system = ""
            converted = []
            for msg in messages:
                if msg["role"] == "system":
                    system = _message_text(msg.get("content"))
                else:
                    converted.append({"role": msg["role"], "content": _anthropic_content(msg.get("content"))})
            payload = {"model": call_id, "max_tokens": 4000, "system": system, "messages": converted}
            res = client.post(url, headers=_headers(provider, key), json=payload)
            res.raise_for_status()
            data = res.json()
            tokens_in, tokens_out = _usage_from_response(provider, data)
            return {"text": "".join(part.get("text", "") for part in data.get("content", [])), "tokens_in": tokens_in, "tokens_out": tokens_out}
        if provider == "google":
            url = f"{base}/v1beta/models/{call_id}:generateContent"
            contents = []
            system = ""
            for msg in messages:
                if msg["role"] == "system":
                    system = _message_text(msg.get("content"))
                else:
                    contents.append({"role": "user" if msg["role"] == "user" else "model", "parts": _google_parts(msg.get("content"))})
            payload: dict[str, Any] = {"contents": contents}
            if system:
                payload["systemInstruction"] = {"parts": [{"text": system}]}
            res = client.post(url, headers=_headers(provider, key), json=payload)
            res.raise_for_status()
            data = res.json()
            parts = data["candidates"][0]["content"]["parts"]
            tokens_in, tokens_out = _usage_from_response(provider, data)
            return {"text": "".join(p.get("text", "") for p in parts), "tokens_in": tokens_in, "tokens_out": tokens_out}
    raise ModelCallError(f"未实现的服务商 {provider}")


def list_unicom_models() -> dict[str, Any]:
    keys = provider_keys("unicom")
    if not keys:
        return {"ok": False, "reason": "没有联通密钥"}
    base = provider_base("unicom").rstrip("/")
    last = ""
    for key in keys:
        try:
            with httpx.Client(timeout=30) as client:
                res = client.get(base + "/v1/models", headers=_headers("unicom", key))
                res.raise_for_status()
                return {"ok": True, "data": res.json(), "key_mask": mask_key(key)}
        except Exception as exc:  # noqa: BLE001
            last = str(exc)
    return {"ok": False, "reason": last}


def check_unicom_text() -> dict[str, Any]:
    keys = provider_keys("unicom")
    if not keys:
        return {"ok": False, "called": False, "reason": "本机没有联通密钥，没有真实调用"}
    try:
        result = chat(
            "unicom",
            {"id": "deepseek-v4-flash", "call_id": "deepseek-v4-flash"},
            [{"role": "user", "content": "只回复：通"}],
            timeout=40,
        )
        return {"ok": True, "called": True, "reply": result["text"][:80], "call_id": result["call_id"]}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "called": True, "reason": str(exc)}


def check_unicom_video() -> dict[str, Any]:
    keys = provider_keys("unicom")
    if not keys:
        return {"ok": False, "called": False, "reason": "本机没有联通密钥，没有真实调用"}
    base = provider_base("unicom").rstrip("/")
    model = unicom_call_id("extb-prod-b/doubao-seedance-2-0-mini-260615-s", ["视频"])
    last = ""
    for key in keys:
        try:
            with httpx.Client(timeout=40) as client:
                res = client.post(
                    base + "/v1/video/generations",
                    headers=_headers("unicom", key),
                    json={"model": model, "prompt": "一片平静的湖面，日光缓慢移动。"},
                )
                body = res.text[:500]
                if res.status_code >= 400:
                    last = f"HTTP {res.status_code}: {body}"
                    continue
                data = res.json()
                return {
                    "ok": True,
                    "called": True,
                    "task_id": data.get("task_id") or data.get("id"),
                    "status": data.get("status"),
                    "call_id": model,
                }
        except Exception as exc:  # noqa: BLE001
            last = str(exc)
    return {"ok": False, "called": True, "reason": last or "联通视频调用失败", "call_id": model}


def generate_image(
    provider: str,
    model: dict[str, Any],
    prompt: str,
    output: str,
    size: str = "1920x1080",
    timeout: float = 120,
    image_path: str | None = None,
) -> dict[str, Any]:
    if provider != "volcengine":
        raise ModelCallError("图片只走火山 Seedream，没有调用其他服务商")
    keys = provider_keys(provider)
    if not keys:
        raise ModelCallError("火山引擎没有可用密钥，图片没有生成")
    call_id = model.get("call_id") or ""
    if not call_id:
        raise ModelCallError(f"{model.get('id') or '图片模型'} 的调用 ID 待核对，未调用")
    last_error = ""
    started = time.time()
    for key in keys:
        try:
            path = _image_once(call_id, key, prompt, output, size, timeout, image_path=image_path)
            return {
                "ok": True,
                "provider": provider,
                "model": model["id"],
                "call_id": call_id,
                "key_mask": mask_key(key),
                "elapsed_ms": int((time.time() - started) * 1000),
                "path": path,
            }
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            continue
    name = str(model.get("name") or model.get("id") or "图片模型")
    raise ModelCallError(_safe_image_error(last_error) or f"{name}（{call_id}）图片生成失败")


def _safe_image_error(text: str) -> str:
    value = text or ""
    for key in provider_keys("volcengine"):
        if key:
            value = value.replace(key, "***")
    return value[:240]


def _image_once(
    call_id: str,
    key: str,
    prompt: str,
    output: str,
    size: str,
    timeout: float,
    image_path: str | None = None,
) -> str:
    base = provider_base("volcengine").rstrip("/")
    url = base + "/images/generations"
    payload = {
        "model": call_id,
        "prompt": prompt,
        "size": size,
        "response_format": "url",
        "watermark": False,
    }
    if image_path:
        raw = Path(image_path).read_bytes()
        payload["image"] = "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
    with httpx.Client(timeout=timeout) as client:
        res = client.post(url, headers=_headers("volcengine", key), json=payload)
        if res.status_code >= 400:
            detail = ""
            try:
                body = res.json()
                detail = str((body.get("error") or {}).get("message") or body.get("message") or "")
            except Exception:  # noqa: BLE001
                detail = res.text[:180]
            raise ModelCallError(_safe_image_error(detail) or f"火山图片接口返回 {res.status_code}")
        data = res.json()
        items = data.get("data") or []
        if not items:
            raise ModelCallError("火山图片接口没有返回图片")
        item = items[0]
        raw = b""
        if item.get("b64_json"):
            raw = base64.b64decode(item["b64_json"])
        elif item.get("url"):
            pic = client.get(item["url"], timeout=timeout)
            pic.raise_for_status()
            raw = pic.content
        if len(raw) < 1000:
            raise ModelCallError("火山图片下载结果太小，这一张没有做成")
        dest = Path(output)
        if raw[:8] == b"\x89PNG\r\n\x1a\n":
            dest = dest.with_suffix(".png")
        elif raw[:2] == b"\xff\xd8":
            dest = dest.with_suffix(".jpg")
        elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            dest = dest.with_suffix(".webp")
        dest.write_bytes(raw)
        return str(dest)


def dump_safe(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False)


def test_provider(provider_id: str, generate: bool = False) -> dict[str, Any]:
    """服务商测试连接：文本做一次很短的对话；其余只查地址、密钥和模型列表，不默认真正生成。"""
    from models.store import effective_models

    keys = provider_keys(provider_id)
    base = provider_base(provider_id).rstrip("/")
    if not keys:
        return {
            "ok": False,
            "provider": provider_id,
            "called": False,
            "method": "none",
            "reason": "本机没有填写该服务商密钥，没有真实调用",
        }
    mask = mask_key(keys[0])
    if not (base.startswith("http://") or base.startswith("https://")):
        return {"ok": False, "provider": provider_id, "called": False, "method": "address-check", "reason": "服务商地址要以 http:// 或 https:// 开头", "key_mask": mask}

    text_model = next(
        (
            m
            for m in effective_models()
            if m.get("provider") == provider_id
            and m.get("enabled", True)
            and "文本推理" in (m.get("capabilities") or [])
            and (m.get("call_id") or m.get("id"))
        ),
        None,
    )
    if text_model and not generate:
        try:
            result = chat(
                provider_id,
                {"id": text_model.get("id"), "call_id": text_model.get("call_id") or text_model.get("id"), "capabilities": text_model.get("capabilities") or []},
                [{"role": "user", "content": "只回复：通"}],
                timeout=40,
            )
            return {
                "ok": True,
                "provider": provider_id,
                "called": True,
                "method": "text-chat",
                "model": text_model.get("id"),
                "call_id": result.get("call_id") or "",
                "reply": str(result.get("text") or "")[:60],
                "key_mask": result.get("key_mask") or mask,
                "detail": "文本接口已调通（一次很短的对话测试）",
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "provider": provider_id,
                "called": True,
                "method": "text-chat",
                "model": text_model.get("id"),
                "reason": str(exc)[:240],
                "detail": "文本接口测试没有通过",
            }

    # 非文本服务商（例如 Vidu / 火山图片）：不默认真正生成；用户明确点「生成测试」才真正调用一次
    if generate:
        image_candidates = [
            m
            for m in effective_models()
            if m.get("provider") == provider_id
            and m.get("enabled", True)
            and "图片" in (m.get("capabilities") or [])
            and (m.get("call_id") or m.get("id"))
        ]
        # 生成测试优先用试看档（更便宜）的图片模型
        image_candidates.sort(key=lambda m: 0 if "试看档" in (m.get("tiers") or []) else 1)
        image_model = image_candidates[0] if image_candidates else None
        if provider_id == "volcengine" and image_model:
            from app.paths import RUNTIME

            out_dir = RUNTIME / "tmp"
            out_dir.mkdir(parents=True, exist_ok=True)
            out = out_dir / "provider-generate-test"
            try:
                result = generate_image(
                    provider_id,
                    image_model,
                    "一张简洁的米白色纸面，中间放一只深色茶杯，画面不要文字。",
                    str(out),
                    size="1024x1024",
                    timeout=120,
                )
                return {
                    "ok": True,
                    "provider": provider_id,
                    "called": True,
                    "method": "generate-image",
                    "model": image_model.get("id"),
                    "call_id": result.get("call_id") or "",
                    "path": result.get("path") or "",
                    "elapsed_ms": result.get("elapsed_ms"),
                    "key_mask": result.get("key_mask") or mask,
                    "detail": "图片生成测试已完成（会按图片模型计费一次）",
                }
            except Exception as exc:  # noqa: BLE001
                return {
                    "ok": False,
                    "provider": provider_id,
                    "called": True,
                    "method": "generate-image",
                    "model": image_model.get("id"),
                    "reason": str(exc)[:240],
                    "detail": "图片生成测试没有通过",
                }
        return {
            "ok": True,
            "provider": provider_id,
            "called": False,
            "method": "generate-skipped",
            "detail": "该服务商本机没有可用的图片模型可做安全的生成测试；请在分镜预览、正式生成或时间线使用视频/语音模型",
            "key_mask": mask,
        }
    try:
        with httpx.Client(timeout=20) as client:
            res = client.get(base)
        return {
            "ok": res.status_code < 500,
            "provider": provider_id,
            "called": False,
            "method": "address-check",
            "detail": f"地址可访问（HTTP {res.status_code}），只检查了地址和密钥，没有真正生成",
            "key_mask": mask,
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "provider": provider_id, "called": False, "method": "address-check", "reason": str(exc)[:240], "key_mask": mask}
