from __future__ import annotations

import base64
import json
import uuid
from pathlib import Path
from typing import Any

from app.db import now
from app.paths import ROOT
from app.runtime_ctx import current_account

WM_ROOT = ROOT / "watermarks"
TEXT_KIND = "text"
IMAGE_KIND = "image"
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def _folder(account: str | None = None) -> Path:
    path = WM_ROOT / (account or current_account())
    path.mkdir(parents=True, exist_ok=True)
    return path


def _index_path(account: str | None = None) -> Path:
    return _folder(account) / "index.json"


def load(account: str | None = None) -> dict[str, Any]:
    path = _index_path(account)
    if not path.exists():
        return {"items": [], "selected": ""}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"items": [], "selected": ""}
    items = data.get("items") if isinstance(data, dict) else []
    if not isinstance(items, list):
        items = []
    return {"items": items, "selected": str(data.get("selected") or "") if isinstance(data, dict) else ""}


def _save(data: dict[str, Any], account: str | None = None) -> None:
    _index_path(account).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def public_payload(account: str | None = None) -> dict[str, Any]:
    data = load(account)
    folder = _folder(account)
    items = []
    for item in data["items"]:
        row = dict(item)
        if row.get("file"):
            row["exists"] = (folder / str(row["file"])).is_file()
        items.append(row)
    return {"items": items, "selected": data.get("selected") or ""}


def add(name: str, kind: str, text: str = "", image: str = "", account: str | None = None) -> dict[str, Any]:
    display = str(name or "").strip()
    if kind == TEXT_KIND:
        content = str(text or "").strip()
        if not content:
            raise RuntimeError("请填写水印文字")
        if not display:
            display = content[:16]
        item = {"id": uuid.uuid4().hex[:10], "name": display, "kind": TEXT_KIND, "text": content, "created_at": now()}
    elif kind == IMAGE_KIND:
        raw = str(image or "").strip()
        if not raw:
            raise RuntimeError("请选择水印图片")
        suffix = ".png"
        if "," in raw and raw.lower().startswith("data:"):
            header, raw = raw.split(",", 1)
            lowered = header.lower()
            if "jpeg" in lowered or "jpg" in lowered:
                suffix = ".jpg"
            elif "webp" in lowered:
                suffix = ".webp"
        try:
            content = base64.b64decode(raw)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("水印图片数据读不出来") from exc
        if len(content) < 100:
            raise RuntimeError("水印图片内容不完整")
        if suffix not in IMAGE_EXT:
            suffix = ".png"
        wm_id = uuid.uuid4().hex[:10]
        filename = f"wm-{wm_id}{suffix}"
        (_folder(account) / filename).write_bytes(content)
        item = {
            "id": wm_id,
            "name": display or "图片水印",
            "kind": IMAGE_KIND,
            "file": filename,
            "created_at": now(),
        }
    else:
        raise RuntimeError("水印只能是文字或图片")
    data = load(account)
    data["items"] = [*data["items"], item]
    if not data.get("selected"):
        data["selected"] = item["id"]
    _save(data, account)
    return public_payload(account)


def select(wm_id: str, account: str | None = None) -> dict[str, Any]:
    data = load(account)
    target = str(wm_id or "").strip()
    if target and not any(str(item.get("id")) == target for item in data["items"]):
        raise RuntimeError("找不到这个水印")
    data["selected"] = target
    _save(data, account)
    return public_payload(account)


def delete(wm_id: str, account: str | None = None) -> dict[str, Any]:
    data = load(account)
    target = str(wm_id or "").strip()
    removed = next((item for item in data["items"] if str(item.get("id")) == target), None)
    if not removed:
        raise RuntimeError("找不到这个水印")
    if removed.get("file"):
        path = _folder(account) / str(removed["file"])
        if path.exists():
            path.unlink()
    data["items"] = [item for item in data["items"] if str(item.get("id")) != target]
    if data.get("selected") == target:
        data["selected"] = ""
    _save(data, account)
    return public_payload(account)


def resolve(wm_id: str = "", account: str | None = None) -> dict[str, Any] | None:
    """按编号取水印；编号为空时取当前账号选定的水印。"""
    data = load(account)
    target = str(wm_id or "").strip() or str(data.get("selected") or "")
    if not target:
        return None
    item = next((row for row in data["items"] if str(row.get("id")) == target), None)
    if not item:
        return None
    if item.get("kind") == TEXT_KIND:
        text = str(item.get("text") or "").strip()
        if not text:
            return None
        return {"id": item["id"], "kind": TEXT_KIND, "name": str(item.get("name") or text), "text": text}
    rel = str(item.get("file") or "")
    path = _folder(account) / rel
    if not rel or not path.is_file():
        return None
    return {"id": item["id"], "kind": IMAGE_KIND, "name": str(item.get("name") or "图片水印"), "path": str(path)}
