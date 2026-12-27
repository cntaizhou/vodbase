"""AI 生视频模型调用：火山方舟 Seedance、联通元景视频、Vidu。

只负责把一个镜头的提示词（和可选首帧）交给已启用的视频模型，轮询任务直到返回视频，
下载后按镜头画幅、帧率和时长裁成可拼接的片段。调用失败时按候选顺序回落，最终由调用方
决定走首帧加缓慢推拉（HyperFrames 包装）。不在这里改任何确认状态。
"""

from __future__ import annotations

import base64
import time
from pathlib import Path
from typing import Any

import httpx

from app.db import log_usage
from models.catalog import unicom_call_id
from models.client import ModelCallError
from models.store import mask_key, pick_models, provider_base, provider_keys

VIDEO_PROVIDERS = ("unicom", "volcengine", "vidu")
POLL_INTERVAL = 4.0
DEFAULT_TIMEOUT = 360.0


def _call_id(model: dict[str, Any]) -> str:
    provider = str(model.get("provider") or "")
    if provider == "unicom":
        return unicom_call_id(str(model.get("id") or model.get("call_id") or ""), model.get("capabilities") or ["视频"])
    return str(model.get("call_id") or model.get("id") or "")


def video_model_candidates(preview: bool, project_id: str | None = None) -> list[dict[str, Any]]:
    tier = "试看档" if preview else "成片档"
    ranked = pick_models("视频", tier, project_id=project_id)
    if not ranked:
        ranked = pick_models("视频", "成片档" if preview else "试看档", project_id=project_id)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for model in ranked:
        provider = str(model.get("provider") or "")
        if provider not in VIDEO_PROVIDERS:
            continue
        if not model.get("enabled", True):
            continue
        if not provider_keys(provider):
            continue
        call_id = _call_id(model)
        if not call_id or model["id"] in seen:
            continue
        seen.add(model["id"])
        out.append({**model, "_call_id": call_id})
    return out


def video_prompt(shot: dict[str, Any], payload: dict[str, Any], kind: str = "promo") -> str:
    visual = str(shot.get("visual") or "").strip()
    camera = str(shot.get("camera") or "").strip()
    style = str(payload.get("style") or "").strip()
    art = payload.get("art_style") or {}
    parts = [visual]
    if camera:
        parts.append(f"运镜：{camera}")
    if style:
        parts.append(f"风格：{style}")
    if art.get("prompt_template"):
        parts.append(f"画风参考：{str(art.get('prompt_template'))[:200]}")
    parts.append("画面保持正立，不要出现任何文字、汉字、字母、数字、商标、logo 或水印。")
    return "。".join(part for part in parts if part)


def _image_data_url(path: Path | None) -> str:
    if not path or not path.is_file():
        return ""
    suffix = path.suffix.lower()
    mime = "image/jpeg" if suffix in {".jpg", ".jpeg"} else "image/png"
    raw = path.read_bytes()
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _find_video_url(data: Any) -> str:
    """从各家返回里找出可下载的视频地址。"""
    if isinstance(data, str):
        value = data.strip()
        if value.startswith("http") and (".mp4" in value or "video" in value or "cdn" in value):
            return value
        return ""
    if isinstance(data, dict):
        for key in ("video_url", "url", "download_url", "result_url"):
            value = data.get(key)
            if isinstance(value, str) and value.startswith("http"):
                return value
        for value in data.values():
            found = _find_video_url(value)
            if found:
                return found
    if isinstance(data, list):
        for item in data:
            found = _find_video_url(item)
            if found:
                return found
    return ""


def _task_id(data: dict[str, Any]) -> str:
    for key in ("task_id", "id", "taskId"):
        value = data.get(key)
        if isinstance(value, str) and value:
            return value
    for key in ("data", "result"):
        nested = data.get(key)
        if isinstance(nested, dict):
            found = _task_id(nested)
            if found:
                return found
    return ""


def _error_text(data: Any) -> str:
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err.get("code") or "")
        if err:
            return str(err)
        for key in ("message", "reason", "detail", "fail_reason"):
            if data.get(key):
                return str(data.get(key))
    return ""


def _submit(provider: str, base: str, headers: dict[str, str], call_id: str, prompt: str, image: str) -> str:
    with httpx.Client(timeout=60) as client:
        if provider == "unicom":
            res = client.post(
                base + "/v1/video/generations",
                headers=headers,
                json={"model": call_id, "prompt": prompt},
            )
        elif provider == "volcengine":
            content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
            if image:
                content.append({"type": "image_url", "image_url": {"url": image}})
            res = client.post(
                base + "/contents/generations/tasks",
                headers=headers,
                json={"model": call_id, "content": content},
            )
        elif provider == "vidu":
            path = "/ent/v2/img2video" if image else "/ent/v2/text2video"
            body: dict[str, Any] = {"model": call_id, "prompt": prompt}
            if image:
                body["images"] = [image]
            res = client.post(base + path, headers=headers, json=body)
        else:
            raise ModelCallError(f"未实现的视频服务商 {provider}")
        if res.status_code >= 400:
            raise ModelCallError(f"视频提交失败 HTTP {res.status_code}: {res.text[:220]}")
        data = res.json()
    task_id = _task_id(data)
    if not task_id:
        raise ModelCallError("视频接口没有返回任务号")
    return task_id


def _iter_nodes(data: Any):
    yield data
    if isinstance(data, dict):
        for key in ("data", "result", "output", "outputs"):
            if key in data and isinstance(data[key], (dict, list)):
                yield from _iter_nodes(data[key])
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, (dict, list)):
                yield from _iter_nodes(item)


def _status_of(data: Any) -> str:
    for node in _iter_nodes(data):
        if isinstance(node, dict):
            value = node.get("status") or node.get("state")
            if isinstance(value, str) and value.strip():
                return value.strip().lower()
    return ""


def _poll(provider: str, base: str, headers: dict[str, str], task_id: str, timeout: float) -> str:
    deadline = time.time() + timeout
    last = ""
    with httpx.Client(timeout=45) as client:
        while time.time() < deadline:
            if provider == "unicom":
                url = f"{base}/v1/video/generations/{task_id}"
            elif provider == "volcengine":
                url = f"{base}/contents/generations/tasks/{task_id}"
            elif provider == "vidu":
                url = f"{base}/ent/v2/tasks/{task_id}/creations"
            else:
                raise ModelCallError(f"未实现的视频服务商 {provider}")
            res = client.get(url, headers=headers)
            if res.status_code >= 400:
                last = f"HTTP {res.status_code}: {res.text[:160]}"
                time.sleep(POLL_INTERVAL)
                continue
            data = res.json()
            status = _status_of(data)
            if status:
                last = status
            if status in {"completed", "succeeded", "success", "done", "finished", "finish"}:
                if provider == "vidu":
                    url_video = _find_video_url(data.get("creations") or data)
                else:
                    url_video = _find_video_url(data)
                if url_video:
                    return url_video
            if status in {"failed", "error", "fail", "canceled", "cancelled"}:
                raise ModelCallError(_error_text(data) or "视频生成失败")
            # 有些接口完成后不返回 status，只返回可直接下载的地址
            if not status and provider == "unicom":
                url_video = _find_video_url(data)
                if url_video:
                    return url_video
            time.sleep(POLL_INTERVAL)
    raise ModelCallError(f"等待视频任务超时（{int(timeout)} 秒），最后状态：{last or '未知'}")


def _download(url: str, dest: Path, timeout: float = 180.0) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        with client.stream("GET", url) as res:
            res.raise_for_status()
            with dest.open("wb") as handle:
                for chunk in res.iter_bytes():
                    handle.write(chunk)
    if not dest.is_file() or dest.stat().st_size < 2000:
        raise ModelCallError("下载到的视频文件太小")


def _headers(provider: str, key: str) -> dict[str, str]:
    if provider == "vidu":
        return {"Authorization": f"Token {key}", "Content-Type": "application/json"}
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _normalize(raw: Path, dest: Path, seconds: float, width: int, height: int, fps: int) -> None:
    from pipeline.assemble import fit_clip_duration
    from pipeline.delivery import fit_existing_clip

    fitted = raw.with_name(raw.stem + "-fit.mp4")
    fit_existing_clip(raw, fitted, width, height, fps)
    fit_clip_duration(fitted, dest, seconds, fps=fps)
    try:
        fitted.unlink(missing_ok=True)
    except OSError:
        pass


def generate_shot_video_clip(
    pid: str,
    shot: dict[str, Any],
    preview: bool,
    shot_dir: Path,
    *,
    still_path: Path | None,
    seconds: float,
    width: int,
    height: int,
    fps: int,
    output: Path,
    payload: dict[str, Any] | None = None,
    kind: str = "promo",
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """按候选视频模型顺序生成这一镜的视频片段并裁成镜头规格。全部失败时抛出错误。"""
    candidates = video_model_candidates(preview, project_id=pid)
    if not candidates:
        raise ModelCallError("没有可用的视频模型：请先在模型管理里为视频模型配置服务商密钥并启用")
    prompt = video_prompt(shot, payload or {}, kind=kind)
    image = _image_data_url(still_path)
    errors: list[str] = []
    for model in candidates:
        provider = str(model.get("provider") or "")
        call_id = str(model.get("_call_id") or _call_id(model))
        base = provider_base(provider).rstrip("/")
        keys = provider_keys(provider)
        for key in keys:
            raw = shot_dir / f"video-raw-{provider}.mp4"
            started = time.time()
            try:
                task_id = _submit(provider, base, _headers(provider, key), call_id, prompt, image)
                url = _poll(provider, base, _headers(provider, key), task_id, timeout)
                _download(url, raw)
                _normalize(raw, output, seconds, width, height, fps)
                try:
                    raw.unlink(missing_ok=True)
                except OSError:
                    pass
                tier = "试看档" if preview else "成片档"
                log_usage(
                    project_id=pid,
                    provider=provider,
                    model=model.get("id"),
                    capability="视频",
                    tier=tier,
                    stage="preview" if preview else "generate",
                    key_mask=mask_key(key),
                    elapsed_ms=int((time.time() - started) * 1000),
                    seconds=seconds,
                    ok=True,
                    detail=f"call_id={call_id}",
                )
                return {
                    "ok": True,
                    "provider": provider,
                    "model": model.get("id"),
                    "call_id": call_id,
                    "key_mask": mask_key(key),
                    "task_id": task_id,
                    "elapsed_ms": int((time.time() - started) * 1000),
                    "path": str(output),
                }
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{provider}/{model.get('id')}: {str(exc)[:160]}")
                try:
                    raw.unlink(missing_ok=True)
                except OSError:
                    pass
                continue
    if candidates:
        first = candidates[0]
        log_usage(
            project_id=pid,
            provider=str(first.get("provider") or ""),
            model=first.get("id"),
            capability="视频",
            tier="试看档" if preview else "成片档",
            stage="preview" if preview else "generate",
            ok=False,
            detail=("；".join(errors[-2:]) or "视频模型调用失败")[:300],
        )
    raise ModelCallError("视频模型都没有成功：" + "；".join(errors[-3:]) if errors else "视频模型调用失败")
