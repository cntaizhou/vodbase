"""按作品类型区分制作流程：分步骤条与分工作台导航都从这里取。

六类（含社媒视频）各有自己的步骤与可用分台：
- promo / social：文案或脚本 → 分镜试看 → 确认预览 → 正式生成 → 配音字幕 → 看成片 → 导出
- drama / anime：在 promo 的基础上加角色定妆、预演台与三维资产台
- graphic（海报 / 连环画）：文案或脚本 → 画面预览 → 确认预览 → 正式出图 → 确认成图 → 导出，不经过配音、字幕、时间线
- three（立体内容）：资产说明 → 三维生成 → 3D 预览 → 确认成片 → 导出，不经过分镜台、配音字幕台与时间线
"""

from __future__ import annotations

from typing import Any

BASE_STATIONS: list[dict[str, Any]] = [
    {"id": "home", "code": "W0", "name": "主工作台", "next": "writer", "group": "overview"},
    {"id": "writer", "code": "W1", "name": "编剧台", "next": "assets", "group": "prewrite"},
    {"id": "assets", "code": "W2", "name": "数字资产台", "next": "character", "group": "prewrite"},
    {"id": "character", "code": "W3", "name": "三维资产台", "next": "previs", "group": "prewrite"},
    {"id": "previs", "code": "W12", "name": "预演台", "next": "storyboard", "group": "prewrite"},
    {"id": "storyboard", "code": "W4", "name": "分镜台", "next": "director", "group": "prewrite"},
    {"id": "director", "code": "W5", "name": "导演拍摄台", "next": "generate", "group": "prewrite"},
    {"id": "canvas", "code": "W6", "name": "画布台", "next": "generate", "group": "produce"},
    {"id": "generate", "code": "W7", "name": "画面生成台", "next": "code", "group": "produce"},
    {"id": "code", "code": "W13", "name": "代码动画台", "next": "voice", "group": "produce"},
    {"id": "voice", "code": "W8", "name": "配音字幕台", "next": "timeline", "group": "post"},
    {"id": "timeline", "code": "W9", "name": "剪辑时间线台", "next": "export", "group": "post"},
    {"id": "export", "code": "W10", "name": "导出台", "next": "publish", "group": "post"},
    {"id": "publish", "code": "W14", "name": "海外发布", "next": "", "group": "post"},
    {"id": "capabilities", "code": "W11", "name": "能力库与我的流程", "next": "writer", "group": "flow"},
]

STATIONS = BASE_STATIONS
_STATION_BY_ID = {str(item["id"]): dict(item) for item in BASE_STATIONS}

# 每类作品可用的分台顺序，以及按类型覆盖的显示名
KIND_STATIONS: dict[str, list[tuple[str, str]]] = {
    "graphic": [
        ("home", ""),
        ("writer", "文案/脚本台"),
        ("assets", "素材台"),
        ("storyboard", "画面与版式台"),
        ("generate", "出图台"),
        ("export", "导出台"),
        ("capabilities", ""),
    ],
    "three": [
        ("home", ""),
        ("writer", "资产说明台"),
        ("assets", "参考素材台"),
        ("character", "三维资产台"),
        ("generate", "3D 展示台"),
        ("export", "导出台"),
        ("capabilities", ""),
    ],
    "promo": [
        ("home", ""),
        ("writer", ""),
        ("assets", ""),
        ("storyboard", ""),
        ("director", ""),
        ("canvas", ""),
        ("generate", ""),
        ("code", ""),
        ("voice", ""),
        ("timeline", ""),
        ("export", ""),
        ("capabilities", ""),
    ],
    "social": [
        ("home", ""),
        ("writer", ""),
        ("assets", ""),
        ("storyboard", ""),
        ("director", ""),
        ("generate", ""),
        ("code", ""),
        ("voice", ""),
        ("timeline", ""),
        ("export", ""),
        ("capabilities", ""),
    ],
    "drama": [
        ("home", ""),
        ("writer", ""),
        ("assets", ""),
        ("character", ""),
        ("previs", ""),
        ("storyboard", ""),
        ("director", ""),
        ("canvas", ""),
        ("generate", ""),
        ("code", ""),
        ("voice", ""),
        ("timeline", ""),
        ("export", ""),
        ("capabilities", ""),
    ],
    "anime": [
        ("home", ""),
        ("writer", ""),
        ("assets", ""),
        ("character", ""),
        ("previs", ""),
        ("storyboard", ""),
        ("director", ""),
        ("canvas", ""),
        ("generate", ""),
        ("code", ""),
        ("voice", ""),
        ("timeline", ""),
        ("export", ""),
        ("capabilities", ""),
    ],
}
KIND_STATIONS["animation"] = KIND_STATIONS["anime"]


def normalize_kind(kind: str, subtype: str = "") -> str:
    value = str(kind or "promo").strip()
    if value == "animation":
        return "anime"
    if value in KIND_STATIONS:
        return value
    if value == "audio":
        return "promo"
    return "promo"


def stations_for(kind: str, subtype: str = "") -> list[dict[str, Any]]:
    """返回这部作品可用分台（带组别与按流程串好的下一步）。"""
    key = normalize_kind(kind, subtype)
    order = KIND_STATIONS.get(key) or KIND_STATIONS["promo"]
    result: list[dict[str, Any]] = []
    for index, (station_id, label) in enumerate(order):
        base = _STATION_BY_ID.get(station_id)
        if not base:
            continue
        next_id = order[index + 1][0] if index + 1 < len(order) else ""
        row = dict(base)
        row["name"] = label or str(base.get("name") or station_id)
        row["next"] = next_id
        row["kind"] = key
        result.append(row)
    return result


def station_for(kind: str, station_id: str, subtype: str = "") -> dict[str, Any]:
    items = stations_for(kind, subtype)
    for item in items:
        if item["id"] == station_id:
            return item
    return items[0] if items else dict(BASE_STATIONS[0])


def _step(step_id: str, name: str, station: str) -> dict[str, Any]:
    return {"id": step_id, "name": name, "station": station}


def steps_for(kind: str, subtype: str = "") -> list[dict[str, Any]]:
    """返回这类作品的制作步骤（id 与前端 step.* 文案对应，name 作兜底）。"""
    key = normalize_kind(kind, subtype)
    if key == "graphic":
        script_id = "scriptComic" if str(subtype or "") == "连环画" else "scriptCopy"
        script_name = "确认脚本" if str(subtype or "") == "连环画" else "确认文案"
        return [
            _step("start", "开始与策划", "writer"),
            _step(script_id, script_name, "writer"),
            _step("previewImage", "画面预览", "storyboard"),
            _step("confirmPreviewImage", "确认画面预览", "storyboard"),
            _step("generateImage", "正式出图", "generate"),
            _step("confirmImage", "确认成图", "generate"),
            _step("export", "导出", "export"),
        ]
    if key == "three":
        return [
            _step("start", "开始与策划", "writer"),
            _step("scriptAsset", "确认资产说明", "writer"),
            _step("assetBuild", "三维生成", "character"),
            _step("preview3d", "3D 预览", "generate"),
            _step("confirmPreview3d", "确认 3D 预览", "generate"),
            _step("confirmAsset", "确认成片", "generate"),
            _step("export", "导出", "export"),
        ]
    video = [
        _step("start", "开始与策划", "writer"),
        _step("script", "确认剧本", "writer"),
    ]
    if key in {"drama", "anime"}:
        video.append(_step("character", "角色定妆", "character"))
    video.extend(
        [
            _step("storyboard", "分镜和试看", "storyboard"),
            _step("preview", "确认预览", "storyboard"),
            _step("generate", "正式生成", "generate"),
            _step("voice", "配音与字幕", "voice"),
            _step("proofread", "字幕校对", "voice"),
            _step("film", "看成片", "timeline"),
            _step("export", "导出", "export"),
        ]
    )
    return video

def confirmed_status(kind: str, subtype: str = "") -> str:
    key = normalize_kind(kind, subtype)
    if key == "graphic":
        return "已确认脚本" if str(subtype or "") == "连环画" else "已确认文案"
    if key == "three":
        return "已确认资产说明"
    return "已确认剧本"


def pending_status(kind: str, subtype: str = "", reconfirm: bool = False) -> str:
    key = normalize_kind(kind, subtype)
    if key == "graphic":
        word = "脚本" if str(subtype or "") == "连环画" else "文案"
        return f"待重新确认{word}" if reconfirm else f"待确认{word}"
    if key == "three":
        return "待重新确认资产说明" if reconfirm else "待确认资产说明"
    return "待重新确认剧本" if reconfirm else "待确认剧本"

def display_status(kind: str, subtype: str, status: str) -> str:
    """把旧作品里保存的「剧本」类状态按类型显示成文案、脚本或资产说明。"""
    key = normalize_kind(kind, subtype)
    text = str(status or "")
    if not text:
        return text
    word = "剧本"
    if key == "graphic":
        word = "脚本" if str(subtype or "") == "连环画" else "文案"
    elif key == "three":
        word = "资产说明"
    else:
        return text
    if "剧本" in text:
        return text.replace("剧本", word)
    return text
