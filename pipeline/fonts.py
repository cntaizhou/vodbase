from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any

from app.paths import FONTS

FAMILIES: list[dict[str, Any]] = [
    {
        "id": "source-han-sans",
        "name": "思源黑体 Source Han Sans",
        "folder": "source-han-sans",
        "files": {"regular": "SourceHanSansCN-Regular.otf", "bold": "SourceHanSansCN-Bold.otf"},
        "css_family": "Source Han Sans CN",
        "license_file": "LICENSE.txt",
        "notice_file": "NOTICE.txt",
        "license": "SIL Open Font License 1.1",
        "uses": "中文正文、字幕和界面默认字体",
        "purposes": ["body", "caption", "subtitle", "ui", "default", "watermark"],
        "source": "https://github.com/adobe-fonts/source-han-sans",
    },
    {
        "id": "source-han-serif",
        "name": "思源宋体 Source Han Serif",
        "folder": "source-han-serif",
        "files": {"regular": "SourceHanSerifCN-Regular.otf", "bold": "SourceHanSerifCN-Bold.otf"},
        "css_family": "Source Han Serif CN",
        "license_file": "LICENSE.txt",
        "notice_file": "NOTICE.txt",
        "license": "SIL Open Font License 1.1",
        "uses": "标题、海报和书面正文",
        "purposes": ["title", "poster", "prose", "book"],
        "source": "https://github.com/adobe-fonts/source-han-serif",
    },
    {
        "id": "lxgw-wenkai-lite",
        "name": "霞鹜文楷轻便版 LXGW WenKai Lite",
        "folder": "lxgw-wenkai-lite",
        "files": {"regular": "LXGWWenKaiLite-Regular.ttf", "bold": "LXGWWenKaiLite-Regular.ttf"},
        "css_family": "LXGW WenKai Lite",
        "license_file": "OFL.txt",
        "notice_file": "NOTICE.txt",
        "license": "SIL Open Font License 1.1",
        "uses": "连环画旁白、文艺字幕。不太适合大段正文",
        "purposes": ["comic_narration", "literary_subtitle"],
        "source": "https://github.com/lxgw/LxgwWenKai-Lite",
    },
    {
        "id": "smiley-sans",
        "name": "得意黑 Smiley Sans",
        "folder": "smiley-sans",
        "files": {"regular": "SmileySans-Oblique.ttf", "bold": "SmileySans-Oblique.ttf"},
        "css_family": "Smiley Sans",
        "license_file": "LICENSE",
        "notice_file": "NOTICE.txt",
        "license": "SIL Open Font License 1.1",
        "uses": "广告标题、视频标题、文字动效。不适合正文",
        "purposes": ["ad_title", "video_title", "text_motion"],
        "source": "https://github.com/atelier-anchor/smiley-sans",
    },
    {
        "id": "zcool-qingke-huangyou",
        "name": "站酷庆科黄油体 ZCOOL QingKe HuangYou",
        "folder": "zcool-qingke-huangyou",
        "files": {
            "regular": "ZCOOLQingKeHuangYou-Regular.ttf",
            "bold": "ZCOOLQingKeHuangYou-Regular.ttf",
        },
        "css_family": "ZCOOL QingKe HuangYou",
        "license_file": "OFL.txt",
        "notice_file": "NOTICE.txt",
        "license": "SIL Open Font License 1.1",
        "uses": "海报展示标题（只有一个字重）",
        "purposes": ["poster_display_title", "poster_title"],
        "source": "https://github.com/googlefonts/zcool-qingke-huangyou",
    },
    {
        "id": "inter",
        "name": "Inter",
        "folder": "inter",
        "files": {"regular": "Inter-Regular.ttf", "bold": "Inter-Bold.ttf"},
        "css_family": "Inter",
        "license_file": "LICENSE.txt",
        "notice_file": "NOTICE.txt",
        "license": "SIL Open Font License 1.1",
        "uses": "英文和数字。不含汉字，中文仍用中文字体",
        "purposes": ["latin", "number", "english"],
        "source": "https://rsms.me/inter/",
    },
]

BY_ID = {item["id"]: item for item in FAMILIES}
PURPOSE_MAP = {purpose: item["id"] for item in FAMILIES for purpose in item["purposes"]}
LOCAL_ONLY_NAMES = ("阿里巴巴普惠体", "MiSans", "OPPO Sans")


LOCAL_FAMILIES: list[dict[str, Any]] = [
    {
        "id": "alibaba-puhuiti",
        "name": "阿里巴巴普惠体",
        "license": "可商用（本机安装使用，字体文件不随千幕软件再分发）",
        "source": "https://www.alibabafonts.com/#/font",
        "match": ("puhuiti", "alibabapuhui"),
        "css_family": "Alibaba PuHuiTi 2.0",
        "note": "本机已安装时界面和导出可以改用；不放进 assets/fonts/，不提交 Git，不随安装包分发。",
    },
    {
        "id": "misans",
        "name": "MiSans",
        "license": "可商用（本机安装使用，字体文件不随千幕软件再分发）",
        "source": "https://hyperos.mi.com/font/",
        "match": ("misans", "misansvf"),
        "css_family": "MiSans",
        "note": "本机已安装时界面和导出可以改用；不放进 assets/fonts/，不提交 Git，不随安装包分发。",
    },
    {
        "id": "oppo-sans",
        "name": "OPPO Sans",
        "license": "可商用（本机安装使用，字体文件不随千幕软件再分发）",
        "source": "https://www.coloros.com/brand/font",
        "match": ("opposans",),
        "css_family": "OPPO Sans",
        "note": "本机已安装时界面和导出可以改用；不放进 assets/fonts/，不提交 Git，不随安装包分发。",
    },
]


def _local_font_dirs() -> list[Path]:
    dirs: list[Path] = []
    if sys.platform.startswith("win"):
        windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
        dirs.append(Path(windir) / "Fonts")
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            dirs.append(Path(local_app) / "Microsoft" / "Windows" / "Fonts")
    else:
        dirs.extend(
            [
                Path("/usr/share/fonts"),
                Path("/usr/local/share/fonts"),
                Path.home() / ".fonts",
                Path.home() / ".local" / "share" / "fonts",
            ]
        )
    return [d for d in dirs if d.is_dir()]


def _local_font_files() -> list[Path]:
    found: list[Path] = []
    for folder in _local_font_dirs():
        try:
            for path in folder.rglob("*"):
                if path.is_file() and path.suffix.lower() in {".ttf", ".otf", ".ttc", ".otc"}:
                    found.append(path)
        except Exception:  # noqa: BLE001
            continue
    return found


def local_font_status() -> list[dict[str, Any]]:
    """检测本机是否安装了阿里巴巴普惠体、MiSans、OPPO Sans（只看文件名，不复制文件）。"""
    files = _local_font_files()
    rows = []
    for spec in LOCAL_FAMILIES:
        matched = []
        for path in files:
            name = re.sub(r"[\s_\-]", "", path.name.lower())
            if any(key in name for key in spec["match"]):
                matched.append(path.name)
        rows.append(
            {
                "id": spec["id"],
                "name": spec["name"],
                "license": spec["license"],
                "source": spec["source"],
                "note": spec["note"],
                "installed": bool(matched),
                "files": sorted(set(matched))[:8],
            }
        )
    return rows


def local_font_path(family_id: str) -> Path | None:
    spec = next((item for item in LOCAL_FAMILIES if item["id"] == family_id), None)
    if not spec:
        return None
    for path in _local_font_files():
        name = re.sub(r"[\s_\-]", "", path.name.lower())
        if any(key in name for key in spec["match"]):
            return path
    return None


LOCAL_BY_ID = {item["id"]: item for item in LOCAL_FAMILIES}
LOCAL_PURPOSE_ORDER: dict[str, tuple[str, ...]] = {
    "body": ("misans", "alibaba-puhuiti", "oppo-sans"),
    "caption": ("misans", "alibaba-puhuiti", "oppo-sans"),
    "subtitle": ("misans", "alibaba-puhuiti", "oppo-sans"),
    "ui": ("misans", "alibaba-puhuiti", "oppo-sans"),
    "default": ("misans", "alibaba-puhuiti", "oppo-sans"),
    "watermark": ("misans", "alibaba-puhuiti", "oppo-sans"),
    "title": ("alibaba-puhuiti", "misans", "oppo-sans"),
    "video_title": ("alibaba-puhuiti", "oppo-sans", "misans"),
    "ad_title": ("alibaba-puhuiti", "oppo-sans", "misans"),
    "text_motion": ("alibaba-puhuiti", "oppo-sans", "misans"),
    "poster_display_title": ("alibaba-puhuiti", "oppo-sans", "misans"),
    "poster_title": ("alibaba-puhuiti", "oppo-sans", "misans"),
}


def local_family_for(purpose: str = "body", text: str = "", kind: str = "") -> str:
    """本机已装三套字体时按用途优先用本机字体；纯英文数字仍用自带 Inter。"""
    if text and not has_cjk(text) and has_latin(text):
        return ""
    resolved = purpose_for(kind, purpose)
    for family_id in LOCAL_PURPOSE_ORDER.get(resolved, ("misans", "alibaba-puhuiti", "oppo-sans")):
        if local_font_path(family_id):
            return family_id
    return ""


def local_css_family_for(path: Path | None) -> str:
    if not path:
        return ""
    name = re.sub(r"[\s_\-]", "", Path(path).name.lower())
    for spec in LOCAL_FAMILIES:
        if any(key in name for key in spec["match"]):
            return str(spec.get("css_family") or "")
    return ""


def _font_path(family_id: str, bold: bool = False) -> Path | None:
    item = BY_ID.get(family_id)
    if not item:
        return None
    files = item["files"]
    name = files["bold"] if bold else files["regular"]
    candidate = FONTS / item["folder"] / name
    if candidate.is_file():
        return candidate
    fallback = FONTS / item["folder"] / files["regular"]
    return fallback if fallback.is_file() else None


def has_font(family_id: str) -> bool:
    return _font_path(family_id) is not None


def has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in str(text or ""))


def has_latin(text: str) -> bool:
    return bool(re.search(r"[A-Za-z0-9]", str(text or "")))


def purpose_for(kind: str = "", context: str = "") -> str:
    """按用途自动决定字体，不把字体选择交给用户。"""
    ctx = str(context or "").lower()
    if ctx in PURPOSE_MAP:
        return ctx
    work = str(kind or "").lower()
    if ctx == "cover_title":
        return {"promo": "video_title", "social": "video_title", "graphic": "poster_display_title"}.get(work, "title")
    if work in {"promo", "social"}:
        return "video_title"
    if work == "graphic":
        return "poster_display_title"
    if work in {"drama", "anime"}:
        return "title"
    return "body"


def family_for(purpose: str = "body", text: str = "", kind: str = "") -> str:
    purpose = purpose_for(kind, purpose)
    # 纯英文或数字（不含汉字）统一用 Inter；中英混排以中文字体为主。
    if text and not has_cjk(text) and has_latin(text) and has_font("inter"):
        return "inter"
    family_id = PURPOSE_MAP.get(purpose, "source-han-sans")
    if has_font(family_id):
        return family_id
    for fallback in ("source-han-sans", "source-han-serif"):
        if has_font(fallback):
            return fallback
    return "source-han-sans"


def font_path(purpose: str = "body", bold: bool = False, text: str = "", kind: str = "") -> Path:
    local_id = local_family_for(purpose, text=text, kind=kind)
    if local_id:
        local_file = local_font_path(local_id)
        if local_file:
            return local_file
    family_id = family_for(purpose, text=text, kind=kind)
    path = _font_path(family_id, bold=bold)
    if path:
        return path
    # 最后兜底：思源黑体旧位置或其他可用字体
    for fallback in ("source-han-sans", "source-han-serif", "lxgw-wenkai-lite", "smiley-sans", "zcool-qingke-huangyou", "inter"):
        candidate = _font_path(fallback, bold=bold)
        if candidate:
            return candidate
    raise FileNotFoundError("缺少自带字体，请检查 assets/fonts/")


def font_family_css(purpose: str = "body", text: str = "", kind: str = "") -> str:
    local_id = local_family_for(purpose, text=text, kind=kind)
    if local_id and LOCAL_BY_ID.get(local_id):
        return str(LOCAL_BY_ID[local_id].get("css_family") or "")
    family_id = family_for(purpose)
    return str(BY_ID[family_id]["css_family"])


def register_payload() -> dict[str, Any]:
    items = []
    for item in FAMILIES:
        folder = FONTS / item["folder"]
        files = {key: (folder / name).name for key, name in item["files"].items()}
        license_path = folder / item["license_file"]
        notice_path = folder / item["notice_file"]
        items.append(
            {
                "id": item["id"],
                "name": item["name"],
                "license": item["license"],
                "uses": item["uses"],
                "purposes": item["purposes"],
                "source": item["source"],
                "installed": has_font(item["id"]),
                "files": files,
                "license_file": item["license_file"],
                "license_exists": license_path.is_file(),
                "notice_file": item["notice_file"],
                "notice_exists": notice_path.is_file(),
                "license_text": license_path.read_text(encoding="utf-8", errors="ignore") if license_path.is_file() else "",
                "notice_text": notice_path.read_text(encoding="utf-8", errors="ignore") if notice_path.is_file() else "",
            }
        )
    active_local = {purpose: local_family_for(purpose) for purpose in ("body", "video_title", "poster_display_title", "caption")}
    return {
        "items": items,
        "local_only": list(LOCAL_ONLY_NAMES),
        "local_only_status": local_font_status(),
        "active_local": {key: (LOCAL_BY_ID.get(value) or {}).get("name", "") if value else "" for key, value in active_local.items()},
        "note": "自带 6 套字体均为 SIL Open Font License 1.1，可商用、可随软件分发，字体本身不能单独出售；每套附带自己的版权声明和许可证全文。阿里巴巴普惠体、MiSans、OPPO Sans 不随千幕分发，不放进项目；检测到本机已安装时可以在界面和导出中使用。",
    }


def all_font_files() -> list[Path]:
    files: list[Path] = []
    for item in FAMILIES:
        folder = FONTS / item["folder"]
        if folder.is_dir():
            for path in sorted(folder.iterdir()):
                if path.is_file() and path.suffix.lower() in {".otf", ".ttf", ".woff2", ".woff"}:
                    files.append(path)
    return files


def license_summary(used_families: list[str] | None = None) -> list[str]:
    ids = used_families or [item["id"] for item in FAMILIES if has_font(item["id"])]
    lines = []
    for family_id in ids:
        item = BY_ID.get(family_id)
        if not item:
            continue
        lines.append(f"{item['name']}：{item['license']}（可商用、可随千幕分发，字体本身不能单独出售）")
    if not lines:
        lines.append("自带字体：没有核对到可用的自带字体，未写成已可商用")
    lines.append("阿里巴巴普惠体、MiSans、OPPO Sans 只使用本机已安装版本，不随千幕软件再分发。")
    for item in local_font_status():
        if item["installed"]:
            lines.append(f"{item['name']}：本机已安装，可商用；字体文件没有随千幕软件再分发。")
    return lines
