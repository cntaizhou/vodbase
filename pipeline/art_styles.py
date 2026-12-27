from __future__ import annotations

import base64
import json
import re
import uuid
from pathlib import Path
from typing import Any

from app.db import log_op, now
from app.paths import ROOT
from app.runtime_ctx import current_account
from pipeline import project as proj

STYLE_ROOT = ROOT / "data" / "art_styles"
PREVIEW_DIR = STYLE_ROOT / "previews"
MEDIA_LABELS = {
    "handdrawn": "手绘",
    "ink": "水墨",
    "cel": "赛璐璐",
    "miniature": "布偶微缩",
    "vinyl": "3D潮玩",
    "picturebook": "绘本",
    "papercut": "纸艺拼贴",
    "film": "胶片摄影",
}

BUILTIN_STYLES: list[dict[str, Any]] = [
    {
        "id": "hand-line-wash",
        "name": "暖纸手绘淡彩",
        "medium": "handdrawn",
        "tags": ["手绘", "淡彩", "温暖"],
        "palette": {"primary": "#d8c3a5", "secondary": "#7a6a58", "accent": "#c45a3c"},
        "material_light": "粗糙水彩纸底带轻微颗粒，铅笔细线勾边，半透明淡彩叠色；左上方柔和自然光，右下方短而淡的影子。",
        "prompt_template": "暖纸手绘淡彩风格，{subject}，粗糙纸纹颗粒，铅笔细线与半透明水彩叠色，暖米色为主，少量砖红点缀，左上方柔光，边缘留白，克制安静。",
        "motion": "镜头缓慢横移 2 秒，画面元素以手绘笔触逐笔显现，影子轻微呼吸感，不做快速转场。",
        "negative": "高饱和霓虹色、金属反光、照片写实、文字、水印、多手多指、画面倾斜。",
    },
    {
        "id": "ink-empty-space",
        "name": "留白墨韵山水",
        "medium": "ink",
        "tags": ["水墨", "留白", "东方"],
        "palette": {"primary": "#f4f1ea", "secondary": "#2b2b2b", "accent": "#7f8c7a"},
        "material_light": "宣纸浅米底，墨色从焦墨到淡墨分五层过渡，纸面保留大面积留白；漫射天光，无硬阴影，轮廓用枯笔轻扫。",
        "prompt_template": "留白墨韵风格，{subject}，宣纸浅米底色，焦墨浓淡五层渐变，枯笔勾线，大面积空白，雾气质感，沉静克制，无鲜艳彩色。",
        "motion": "固定机位加极缓推近 3 秒，墨迹像被水慢慢晕开，雾气轻移，留白处保持干净。",
        "negative": "照片质感、鲜艳色块、卡通大眼、文字、印章、杂乱笔触、画面歪斜。",
    },
    {
        "id": "cel-bright-edge",
        "name": "清透赛璐璐",
        "medium": "cel",
        "tags": ["赛璐璐", "动画", "干净"],
        "palette": {"primary": "#8fc7d6", "secondary": "#f2c66d", "accent": "#e2645a"},
        "material_light": "平涂色块加清晰深色描边，两层光影硬边分明；晴天侧逆光，轮廓带一圈很细的亮边，背景简洁。",
        "prompt_template": "清透赛璐璐动画风格，{subject}，平涂色块和清晰深色描边，两层硬边阴影，青蓝与暖黄对比，细亮轮廓光，背景简洁干净。",
        "motion": "轻微均匀推镜，角色与物件保持两帧一次的节拍感，头发与衣角有轻幅度摆动，硬切换镜。",
        "negative": "厚重描边、写实皮肤纹理、照片、3D 渲染、画面模糊、文字、水印。",
    },
    {
        "id": "felt-miniature",
        "name": "暖灯布偶微缩",
        "medium": "miniature",
        "tags": ["微缩", "布偶", "手工"],
        "palette": {"primary": "#c98f6b", "secondary": "#e8d6b8", "accent": "#5b7f6e"},
        "material_light": "毛毡与棉布拼缝质感，可见针脚和绒毛，桌面微缩搭景，浅景深；暖色台灯从一侧打来，阴影柔软偏短。",
        "prompt_template": "暖灯布偶微缩场景，{subject}，毛毡棉布拼缝和可见针脚，桌面微缩道具，浅景深，暖台灯侧光，柔软短影，手工温度。",
        "motion": "镜头在微缩场景中缓慢滑移 2 到 3 秒，焦点从前景移到主体，布偶轻微点头，不用大幅转场。",
        "negative": "真实人手、照片写实、塑料高光、锐利金属、文字、水印、画面塌陷。",
    },
    {
        "id": "toy-glossy",
        "name": "圆润搪胶潮玩",
        "medium": "vinyl",
        "tags": ["3D", "潮玩", "圆润"],
        "palette": {"primary": "#f2a65a", "secondary": "#fbf3e4", "accent": "#3f7d6a"},
        "material_light": "哑光搪胶表面带柔和高光，夸张头身比和圆润倒角；影棚三灯布光，底部柔和反射，背景为浅米渐变。",
        "prompt_template": "圆润搪胶潮玩风格，{subject}，大头短身比例，圆角造型，哑光搪胶材质和柔和高光，影棚三灯，浅米渐变背景，干净可爱。",
        "motion": "主体缓慢 360 度旋转或小幅上下浮动，高光沿轮廓滑动，背景缓慢明暗变化，节奏轻快。",
        "negative": "写实皮肤、复杂花纹、暗黑背景、文字、品牌标识、多余肢体、反光刺眼。",
    },
    {
        "id": "paper-cut-layers",
        "name": "层叠纸艺拼贴",
        "medium": "papercut",
        "tags": ["纸艺", "拼贴", "层级"],
        "palette": {"primary": "#e8dcc6", "secondary": "#8a9a7b", "accent": "#d97b54"},
        "material_light": "多层旧纸裁剪叠放，每层边缘投下清晰但短小的阴影；斜上方柔光，纸张纤维和切口毛边可见，色彩偏暖旧。",
        "prompt_template": "层叠纸艺拼贴风格，{subject}，多层旧纸剪裁叠放，纸纤维和切口毛边可见，层间短阴影，暖米与苔绿配色，少量陶土橙点缀。",
        "motion": "纸层依次轻轻抬起 1 到 2 度再落下，镜头缓慢平移展示层次，不用闪烁。",
        "negative": "真实照片、立体渲染、强烈渐变、文字、水印、杂乱堆叠。",
    },
    {
        "id": "picturebook-gouache",
        "name": "柔粉绘本水粉",
        "medium": "picturebook",
        "tags": ["绘本", "水粉", "柔和"],
        "palette": {"primary": "#f6e7d8", "secondary": "#9bb7a5", "accent": "#e59a8b"},
        "material_light": "厚涂水粉有轻微笔刷肌理，轮廓圆润，颜色像被牛奶冲淡；晨间薄雾光，阴影边缘很软，整体低对比。",
        "prompt_template": "柔粉绘本水粉风格，{subject}，厚涂水粉笔刷肌理，圆润轮廓，低饱和牛奶色调，柔粉与薄荷绿，晨间薄雾光，低对比柔和。",
        "motion": "画面像翻页一样轻推切换，角色缓慢眨眼或转身，环境粒子轻飘，时长 2 到 3 秒一镜。",
        "negative": "高对比、锐利线条、写实照片、暗色恐怖、文字、水印。",
    },
    {
        "id": "film-halation",
        "name": "暖调轻胶片",
        "medium": "film",
        "tags": ["胶片", "暖调", "颗粒"],
        "palette": {"primary": "#d9b99b", "secondary": "#4f5d52", "accent": "#b5523b"},
        "material_light": "细颗粒与轻微漏光，高光处有柔和光晕，暗部偏绿；黄昏侧光穿过窗格，墙上留下柔边格影，画面边缘略暗。",
        "prompt_template": "暖调轻胶片摄影风格，{subject}，细颗粒与轻微漏光，高光柔晕，暗部偏绿，黄昏窗格侧光，柔边光影，画面边缘轻暗角。",
        "motion": "固定机位加极慢呼吸感推拉，光斑缓慢移动，颗粒轻微跳动，避免剧烈摇晃。",
        "negative": "数码锐化过度、HDR、过曝白块、文字、水印、畸变。",
    },
]


def _folder(account: str) -> Path:
    path = STYLE_ROOT / account
    path.mkdir(parents=True, exist_ok=True)
    return path


def _custom_path(account: str) -> Path:
    return _folder(account) / "custom.json"


def _load_custom(account: str) -> list[dict[str, Any]]:
    path = _custom_path(account)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    items = data.get("items") if isinstance(data, dict) else data
    return items if isinstance(items, list) else []


def _save_custom(items: list[dict[str, Any]], account: str) -> None:
    _custom_path(account).write_text(json.dumps({"items": items, "updated_at": now()}, ensure_ascii=False, indent=2), encoding="utf-8")


def ensure_preview(style: dict[str, Any]) -> str:
    """由千幕用本机 Pillow 生成原创色板预览图（不拷贝外部图片）。"""
    from PIL import Image, ImageDraw, ImageFont

    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    target = PREVIEW_DIR / f"{style['id']}.png"
    if target.is_file():
        return str(target.relative_to(ROOT)).replace("\\", "/")
    palette = style.get("palette") or {}
    primary = str(palette.get("primary") or "#f4f1ea")
    secondary = str(palette.get("secondary") or "#1f4d3a")
    accent = str(palette.get("accent") or "#b08900")

    def rgb(hex_value: str) -> tuple[int, int, int]:
        value = hex_value.lstrip("#")
        if len(value) != 6:
            return (244, 241, 234)
        return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]

    image = Image.new("RGB", (360, 200), rgb(primary))
    draw = ImageDraw.Draw(image)
    # 抽象构图：色块 + 圆 + 斜线，只表达色板和媒介气质
    draw.rectangle([0, 130, 360, 200], fill=rgb(secondary))
    draw.ellipse([210, 26, 320, 136], fill=rgb(accent))
    draw.polygon([(24, 130), (96, 48), (168, 130)], fill=rgb(secondary))
    medium = str(style.get("medium") or "handdrawn")
    if medium == "ink":
        draw.line([(190, 130), (340, 62)], fill=rgb(secondary), width=3)
    elif medium == "papercut":
        for offset in range(0, 140, 18):
            draw.polygon([(30 + offset, 120), (60 + offset, 96), (90 + offset, 120)], fill=rgb(accent))
    elif medium == "cel":
        draw.line([(0, 0), (360, 200)], fill=rgb(accent), width=2)
    font_path = ROOT / "assets" / "fonts" / "source-han-sans" / "SourceHanSansCN-Bold.otf"
    font = ImageFont.truetype(str(font_path), 18) if font_path.exists() else ImageFont.load_default()
    label = str(style.get("name") or "画风预设")
    draw.rectangle([12, 12, 12 + min(300, len(label) * 20 + 20), 42], fill=rgb(secondary))
    draw.text((20, 17), label, fill=(255, 255, 255), font=font)
    image.save(target, "PNG")
    return str(target.relative_to(ROOT)).replace("\\", "/")


def _public(style: dict[str, Any], account: str) -> dict[str, Any]:
    row = dict(style)
    row["medium_label"] = MEDIA_LABELS.get(str(style.get("medium") or ""), str(style.get("medium") or ""))
    preview = ""
    custom_preview = _folder(account) / "previews" / f"{style.get('id')}.png"
    builtin_preview = PREVIEW_DIR / f"{style.get('id')}.png"
    if style.get("custom") and custom_preview.is_file():
        rel = str(custom_preview.relative_to(ROOT)).replace("\\", "/")
        preview = "/media/" + rel
    else:
        try:
            rel = ensure_preview(style)
            preview = "/media/" + rel
        except Exception:  # noqa: BLE001
            preview = ""
    row["preview_url"] = preview
    return row


def list_styles(medium: str = "", tag: str = "", q: str = "", account: str | None = None) -> dict[str, Any]:
    acc = account or current_account()
    styles = []
    for item in BUILTIN_STYLES:
        row = dict(item)
        row["custom"] = False
        styles.append(row)
    for item in _load_custom(acc):
        row = dict(item)
        row["custom"] = True
        styles.append(row)
    needle = q.strip().lower()
    result = []
    for item in styles:
        if medium and item.get("medium") != medium:
            continue
        if tag and tag not in (item.get("tags") or []):
            continue
        if needle and needle not in f"{item.get('name')} {' '.join(item.get('tags') or [])} {item.get('material_light')} {item.get('prompt_template')}".lower():
            continue
        result.append(_public(item, acc))
    return {
        "items": result,
        "media": [{"id": key, "name": value} for key, value in MEDIA_LABELS.items()],
        "tags": sorted({tag for item in styles for tag in (item.get("tags") or [])}),
    }


def get_style(style_id: str, account: str | None = None) -> dict[str, Any]:
    acc = account or current_account()
    for item in BUILTIN_STYLES:
        if item["id"] == style_id:
            return _public({**item, "custom": False}, acc)
    for item in _load_custom(acc):
        if item["id"] == style_id:
            return _public({**item, "custom": True}, acc)
    raise RuntimeError("找不到这个画风预设")


def save_custom(body: dict[str, Any], account: str) -> dict[str, Any]:
    acc = account or current_account()
    name = str(body.get("name") or "").strip()
    if not name:
        raise RuntimeError("请填写画风名称")
    medium = str(body.get("medium") or "handdrawn")
    if medium not in MEDIA_LABELS:
        raise RuntimeError("媒介分类不对")
    palette_raw = body.get("palette") or {}
    palette = {}
    for key in ("primary", "secondary", "accent"):
        value = str(palette_raw.get(key) or "").strip()
        if value and not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise RuntimeError("色板请填写 #RRGGBB，例如 #1f4d3a")
        palette[key] = value
    item = {
        "id": str(body.get("id") or f"custom-{uuid.uuid4().hex[:8]}"),
        "name": name,
        "medium": medium,
        "tags": [str(t) for t in (body.get("tags") or []) if str(t).strip()],
        "palette": palette,
        "material_light": str(body.get("material_light") or "").strip(),
        "prompt_template": str(body.get("prompt_template") or "").strip(),
        "motion": str(body.get("motion") or "").strip(),
        "negative": str(body.get("negative") or "").strip(),
        "custom": True,
        "updated_at": now(),
    }
    if not item["prompt_template"]:
        item["prompt_template"] = f"{name}风格，{{subject}}，{item['material_light']}。"
    preview = str(body.get("preview_data") or "").strip()
    if preview:
        if "," in preview and preview.lower().startswith("data:"):
            preview = preview.split(",", 1)[1]
        try:
            content = base64.b64decode(preview)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("预览图读不出来") from exc
        previews = _folder(acc) / "previews"
        previews.mkdir(parents=True, exist_ok=True)
        (previews / f"{item['id']}.png").write_bytes(content)
    items = _load_custom(acc)
    items = [row for row in items if str(row.get("id")) != item["id"]]
    items.insert(0, item)
    _save_custom(items, acc)
    return _public(item, acc)


def delete_custom(style_id: str, account: str) -> None:
    acc = account or current_account()
    items = _load_custom(acc)
    if not any(str(row.get("id")) == style_id for row in items):
        raise RuntimeError("只能删除自己保存的画风预设")
    items = [row for row in items if str(row.get("id")) != style_id]
    _save_custom(items, acc)
    preview = _folder(acc) / "previews" / f"{style_id}.png"
    if preview.exists():
        preview.unlink()


def render_prompt(style: dict[str, Any], subject: str) -> str:
    template = str(style.get("prompt_template") or "")
    text = subject.strip() or "画面主体"
    if "{subject}" in template:
        return template.replace("{subject}", text)
    return f"{template}，主体：{text}"


def apply_style(pid: str, style_id: str, account: str | None = None) -> dict[str, Any]:
    acc = account or current_account()
    style = get_style(style_id, acc)
    row = proj._payload(pid)
    payload = row["payload"]
    record = {
        "id": style["id"],
        "name": style["name"],
        "medium": style.get("medium"),
        "medium_label": style.get("medium_label"),
        "tags": style.get("tags") or [],
        "palette": style.get("palette") or {},
        "material_light": style.get("material_light") or "",
        "prompt_template": style.get("prompt_template") or "",
        "motion": style.get("motion") or "",
        "negative": style.get("negative") or "",
        "applied_at": now(),
    }
    payload["art_style"] = record
    shots = [dict(item) for item in (payload.get("storyboard") or [])]
    for shot in shots:
        subject = str(shot.get("visual") or "")
        text = render_prompt(style, subject)
        if "still_prompt_base" not in shot:
            shot["still_prompt_base"] = str(shot.get("still_prompt_extra") or "").strip()
        base = str(shot.get("still_prompt_base") or "").strip()
        marker = f"画风预设「{style['name']}」："
        caution = "画面不要出现任何文字、汉字、字母、数字、商标、logo、水印或字幕。"
        new_extra = f"{marker}{text}。负面：{style.get('negative') or '无'}。{caution}"
        shot["still_prompt_extra"] = (base + " " + new_extra).strip()
        shot["style_name"] = style["name"]
        shot["style_prompt"] = text
        shot["style_motion"] = style.get("motion") or ""
    if shots:
        payload["storyboard"] = shots
        folder = proj._dir(pid)
        (folder / "分镜.json").write_text(json.dumps(shots, ensure_ascii=False, indent=2), encoding="utf-8")
        md = ["# 分镜", ""]
        for shot in shots:
            md.append(f"## {shot.get('id')} · {shot.get('visual', '')}")
            md.append(f"- 时长：{shot.get('duration')} 秒")
            md.append(f"- 画面：{shot.get('visual')}")
            if shot.get("style_name"):
                md.append(f"- 画风：{shot.get('style_name')}")
            md.append("")
        (folder / "分镜.md").write_text("\n".join(md), encoding="utf-8")
    folder = proj._dir(pid)
    lines = [
        "# 画风预设",
        "",
        f"预设：{style['name']}（{style.get('medium_label') or style.get('medium')}）",
        f"应用时间：{record['applied_at']}",
        "",
        "## 色板",
        f"- 主色：{(style.get('palette') or {}).get('primary') or '未填'}",
        f"- 辅色：{(style.get('palette') or {}).get('secondary') or '未填'}",
        f"- 点缀色：{(style.get('palette') or {}).get('accent') or '未填'}",
        "",
        "## 材质与光影",
        str(style.get("material_light") or "未填"),
        "",
        "## 通用风格提示词模板",
        str(style.get("prompt_template") or ""),
        "",
        "## 视频动态建议",
        str(style.get("motion") or "未填"),
        "",
        "## 负面提示词",
        str(style.get("negative") or "未填"),
    ]
    (folder / "画风预设.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    proj._persist(row, payload, row.get("step") or "assets", row.get("status") or "已套用画风预设")
    log_op(project_id=pid, action="套用画风预设", reason=f"{style['name']}（{style.get('medium_label') or style.get('medium')}）", target="数字资产台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "套用画风预设", style["name"], "数字资产台")
    return {"art_style": record, "project": proj.project_view(pid)}
