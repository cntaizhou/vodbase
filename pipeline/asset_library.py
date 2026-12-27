from __future__ import annotations

import base64
import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Any

from app.db import log_op, now
from app.paths import ROOT
from app.runtime_ctx import current_account
from pipeline import project as proj

LIB_ROOT = ROOT / "library" / "library"
BUILTIN_CHARACTER_ROOT = ROOT / "library" / "characters"
CATEGORIES = {
    "brand": {"logo": "品牌标识", "color": "品牌主色", "font": "字体"},
    "material": {
        "character": "角色",
        "scene": "场景",
        "prop": "道具",
        "costume": "服装",
        "music": "音乐",
    },
}
FILE_EXT = {
    ".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif",
    ".wav", ".mp3", ".m4a", ".ogg", ".aac", ".flac",
    ".ttf", ".otf", ".woff", ".woff2",
}


def _folder(account: str | None = None) -> Path:
    path = LIB_ROOT / (account or current_account())
    path.mkdir(parents=True, exist_ok=True)
    (path / "files").mkdir(exist_ok=True)
    return path


def _index_path(account: str | None = None) -> Path:
    return _folder(account) / "index.json"


def _load(account: str | None = None) -> list[dict[str, Any]]:
    path = _index_path(account)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    items = data.get("items") if isinstance(data, dict) else data
    return items if isinstance(items, list) else []


def _save(items: list[dict[str, Any]], account: str | None = None) -> None:
    _index_path(account).write_text(json.dumps({"items": items, "updated_at": now()}, ensure_ascii=False, indent=2), encoding="utf-8")


def _url_for(account: str, file: str) -> str:
    if not file:
        return ""
    rel = f"library/library/{account}/files/{file}"
    return "/media/" + rel


def _public(item: dict[str, Any], account: str) -> dict[str, Any]:
    row = dict(item)
    row["url"] = _url_for(account, str(item.get("file") or ""))
    row["category_label"] = CATEGORIES.get(str(item.get("category") or ""), {}).get(str(item.get("kind") or ""), str(item.get("kind") or ""))
    return row


def _builtin_assets() -> list[dict[str, Any]]:
    """只读列出已有 library/characters 和 library/voices 里可复用的素材。"""
    items: list[dict[str, Any]] = []
    if BUILTIN_CHARACTER_ROOT.is_dir():
        for path in sorted(BUILTIN_CHARACTER_ROOT.rglob("*")):
            if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                rel = str(path.relative_to(ROOT)).replace("\\", "/")
                items.append(
                    {
                        "id": "builtin-" + path.stem,
                        "category": "material",
                        "kind": "character",
                        "name": path.stem,
                        "file": "",
                        "url": "/media/" + rel,
                        "client": "",
                        "tags": ["已有角色库"],
                        "note": "来自 library/characters，只读引用",
                        "readonly": True,
                    }
                )
    voices = ROOT / "library" / "voices"
    if voices.is_dir():
        for path in sorted(voices.glob("*.wav")) + sorted(voices.glob("*.mp3")):
            rel = str(path.relative_to(ROOT)).replace("\\", "/")
            items.append(
                {
                    "id": "builtin-voice-" + path.stem,
                    "category": "material",
                    "kind": "music",
                    "name": path.stem,
                    "file": "",
                    "url": "/media/" + rel,
                    "client": "",
                    "tags": ["已有音色库"],
                    "note": "来自 library/voices，只读引用",
                    "readonly": True,
                }
            )
    return items


def list_assets(category: str = "", kind: str = "", client: str = "", q: str = "", account: str | None = None) -> list[dict[str, Any]]:
    acc = account or current_account()
    items = [_public(item, acc) for item in _load(acc)]
    if category:
        items = [item for item in items if str(item.get("category")) == category]
    if kind:
        items = [item for item in items if str(item.get("kind")) == kind]
    if client:
        items = [item for item in items if str(item.get("client") or "") == client]
    if q:
        needle = q.strip().lower()
        items = [
            item
            for item in items
            if needle in f"{item.get('name', '')} {item.get('value', '')} {' '.join(item.get('tags') or [])} {item.get('note', '')}".lower()
        ]
    return items + [item for item in _builtin_assets() if (not category or item["category"] == category) and (not kind or item["kind"] == kind)]


def add_asset(body: dict[str, Any], account: str | None = None) -> dict[str, Any]:
    acc = account or current_account()
    category = str(body.get("category") or "material").strip()
    if category not in CATEGORIES:
        raise RuntimeError("资产分类只能是品牌或素材")
    kind = str(body.get("kind") or "").strip()
    if kind not in CATEGORIES[category]:
        raise RuntimeError(f"{'品牌' if category == 'brand' else '素材'}类型不对，可选：" + "、".join(CATEGORIES[category].values()))
    name = str(body.get("name") or "").strip()
    if not name:
        raise RuntimeError("请填写资产名称")
    value = str(body.get("value") or "").strip()
    if category == "brand" and kind == "color":
        match = value if value.startswith("#") else "#" + value
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", match):
            raise RuntimeError("品牌主色请填写 #RRGGBB 格式，例如 #1f4d3a")
        value = match.lower()
    item: dict[str, Any] = {
        "id": uuid.uuid4().hex[:10],
        "category": category,
        "kind": kind,
        "name": name,
        "value": value,
        "file": "",
        "client": str(body.get("client") or "").strip(),
        "project_id": str(body.get("project_id") or "").strip(),
        "tags": [str(t) for t in (body.get("tags") or []) if str(t).strip()],
        "note": str(body.get("note") or "").strip(),
        "created_at": now(),
        "account": acc,
    }
    raw = str(body.get("data") or "").strip()
    filename = str(body.get("filename") or "").strip()
    if raw:
        suffix = Path(filename).suffix.lower() if filename else ""
        if not suffix:
            suffix = ".png"
        if suffix not in FILE_EXT:
            raise RuntimeError("不支持这种文件格式")
        payload = raw
        if "," in payload and payload.lower().startswith("data:"):
            payload = payload.split(",", 1)[1]
        try:
            content = base64.b64decode(payload)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("文件数据读不出来") from exc
        if len(content) < 4:
            raise RuntimeError("文件内容不完整")
        safe = re.sub(r"[^\w\u4e00-\u9fff\-.]+", "_", Path(filename or f"{name}{suffix}").stem).strip("_") or "file"
        target_name = f"{item['id']}-{safe}{suffix}"
        (_folder(acc) / "files" / target_name).write_bytes(content)
        item["file"] = target_name
        if not value and category == "brand" and kind == "font":
            item["value"] = "字体文件：" + (filename or target_name)
    if category == "material" and kind in {"character", "scene", "prop", "costume", "music"} and not item["file"] and not value:
        # 允许先登记文字素材或从作品导入
        if not str(body.get("project_source") or "").strip():
            raise RuntimeError("请上传素材文件，或填写来自哪个作品的资产")
    if str(body.get("project_source") or "").strip():
        imported = _import_from_project(str(body.get("project_id") or ""), str(body.get("project_source")), item, acc)
        item = imported
    items = _load(acc)
    items.insert(0, item)
    _save(items, acc)
    log_op(project_id=item.get("project_id") or "", action="保存资产库素材", reason=f"{CATEGORIES[category][kind]}：{name}", target="资产库")
    return {"item": _public(item, acc), "items": list_assets(account=acc)}


def _import_from_project(pid: str, source: str, item: dict[str, Any], acc: str) -> dict[str, Any]:
    if not pid:
        raise RuntimeError("没有指定来源作品")
    view = proj.project_view(pid)
    folder = proj._dir(pid)
    rel = ""
    payload = view.get("payload") or {}
    if source == "character_look":
        rel = str((payload.get("character") or {}).get("look_file") or files_look(view))
    elif source.startswith("render:"):
        try:
            index = int(source.split(":", 1)[1])
        except ValueError:
            index = 0
        renders = (payload.get("character") or {}).get("renders") or []
        rel = str(renders[index]) if index < len(renders) else ""
    elif source.startswith("shot:"):
        shot_id = source.split(":", 1)[1]
        for name in ("still.png", "still.jpg"):
            candidate = folder / "shots" / shot_id / name
            if candidate.is_file():
                rel = str(candidate.relative_to(folder)).replace("\\", "/")
                break
    elif source.startswith("project_asset:"):
        asset_id = source.split(":", 1)[1]
        for row in payload.get("locked_assets") or []:
            if str(row.get("id")) == asset_id or str(row.get("name")) == asset_id:
                item["value"] = str(row.get("desc") or row.get("name") or "")
                item["note"] = f"来自作品 {pid} 的{row.get('kind') or '资产'}提示词"
                if "kind" not in item or item.get("kind") == "character":
                    mapping = {"character": "character", "scene": "scene", "prop": "prop"}
                    item["kind"] = mapping.get(str(row.get("kind") or ""), item.get("kind") or "prop")
                return item
    if not rel:
        raise RuntimeError("这部作品里没有找到可导入的素材")
    src = folder / rel
    if not src.is_file():
        raise RuntimeError("素材文件不存在")
    if src.stat().st_size > 200 * 1024 * 1024:
        raise RuntimeError("素材文件太大")
    suffix = src.suffix.lower() or ".png"
    safe_name = re.sub(r"[^\w\u4e00-\u9fff\-]+", "_", str(item["name"]))
    target_name = f"{item['id']}-{safe_name}-{src.stem}{suffix}"
    shutil.copy2(src, _folder(acc) / "files" / target_name)
    item["file"] = target_name
    item["project_id"] = pid
    if not item["value"]:
        item["note"] = (item["note"] or "") + f"（从作品 {pid} 导入）"
    return item


def files_look(view: dict[str, Any]) -> str:
    files = view.get("files") or {}
    rel = str(files.get("character_look") or "")
    if rel.startswith("/media/"):
        return rel.split("?", 1)[0][len("/media/"):]
    return ""


def delete_asset(asset_id: str, account: str | None = None) -> list[dict[str, Any]]:
    acc = account or current_account()
    items = _load(acc)
    target = next((item for item in items if str(item.get("id")) == asset_id), None)
    if not target:
        raise RuntimeError("找不到这个资产")
    if target.get("file"):
        path = _folder(acc) / "files" / str(target["file"])
        if path.exists():
            path.unlink()
    items = [item for item in items if str(item.get("id")) != asset_id]
    _save(items, acc)
    log_op(project_id=target.get("project_id") or "", action="删除资产库素材", reason=f"{target.get('name')}", target="资产库")
    return list_assets(account=acc)


def project_sources(pid: str) -> list[dict[str, Any]]:
    """列出可一键存入资产库的当前作品素材：定妆、三维图、分镜静帧、提示词资产。"""
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    items: list[dict[str, Any]] = []
    character = payload.get("character") or {}
    if character.get("look_file") or files_look(view):
        items.append({"source": "character_look", "name": "角色定妆", "kind": "character", "category": "material", "preview": files_look(view) or ""})
    for index, rel in enumerate(character.get("renders") or []):
        if rel:
            items.append({"source": f"render:{index}", "name": f"三维参考-{index + 1}", "kind": "character", "category": "material", "preview": str(rel)})
    for shot in payload.get("storyboard") or []:
        shot_id = str(shot.get("id") or "")
        if shot_id:
            items.append({"source": f"shot:{shot_id}", "name": f"镜头 {shot_id} 静帧", "kind": "scene", "category": "material", "preview": f"shots/{shot_id}/still.png"})
    for row in payload.get("locked_assets") or []:
        if isinstance(row, dict):
            kind = {"character": "character", "scene": "scene", "prop": "prop"}.get(str(row.get("kind") or ""), "prop")
            items.append({"source": f"project_asset:{row.get('id') or row.get('name')}", "name": f"{row.get('kind') or '资产'}：{row.get('name') or ''}", "kind": kind, "category": "material", "preview": ""})
    return items
