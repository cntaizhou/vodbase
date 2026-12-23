from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.db import log_usage
from app.errors import has_chinese
from models.catalog import catalog_models
from models.client import ModelCallError, generate_image
from models.store import provider_keys

PREVIEW_MODEL_ID = "Doubao-Seedream-5.0-flash"
FINAL_MODEL_ID = "Doubao-Seedream-5.5"
PREVIEW_CALL_ID = "doubao-seedream-5-0-flash-260915"
FINAL_CALL_ID = "doubao-seedream-5-5-261028"
QUOTE = re.compile(r"[“\"「『]([^”\"」』]+)[”\"」』]")
TEXT_HINT = re.compile(r"(完整)?[“\"「『]?[^，。；]{1,12}[”\"」』]?(三|四|两|二)?字[^，。；]*")


def image_model(preview: bool) -> dict[str, Any]:
    wanted = PREVIEW_MODEL_ID if preview else FINAL_MODEL_ID
    expected = PREVIEW_CALL_ID if preview else FINAL_CALL_ID
    for model in catalog_models():
        if model["id"] != wanted:
            continue
        if model.get("provider") != "volcengine" or model.get("call_id") != expected:
            raise RuntimeError(f"{wanted} 的调用名和需求文档不一致，没有出图")
        if "图片" not in (model.get("capabilities") or []):
            raise RuntimeError(f"{wanted} 不是图片模型，没有出图")
        return model
    raise RuntimeError(f"预置清单里没有 {wanted}，没有出图")


TYPE_WORDS = re.compile(r"(微短剧|宣传广告|剧情影像|短剧|电影|电视剧|广告|品牌名)")


def still_prompt(shot: dict[str, Any], brand: str = "", kind: str = "promo", aspect: str = "16:9") -> str:
    visual = str(shot.get("visual") or "")
    visual = QUOTE.sub("", visual)
    visual = TEXT_HINT.sub("", visual)
    visual = TYPE_WORDS.sub("", visual)
    if brand:
        visual = visual.replace(brand, "")
    title = str(shot.get("screen_title") or shot.get("subtitle") or "").strip()
    if title:
        visual = visual.replace(title, "")
    visual = re.sub(r"(角标|画面文字|行动号召|广告|品牌名|标题|字幕|文字|汉字|字母|数字|商标|可读|定格|片名|片头|片尾|海报)[^，。；]*", "", visual)
    visual = visual.replace("字", "")
    visual = re.sub(r"[，。；、\s]+", "，", visual).strip("，")
    vertical = str(aspect).replace("：", ":") in {"9:16", "9/16"}
    frame = "竖构图 9:16 电影静帧" if vertical else "横构图 16:9 电影静帧"
    if kind == "drama":
        scene = visual if len(visual) >= 4 else "室内窗边，人物侧影和安静的生活物件，低亮度"
        upright = (
            "相机竖直握持，画面正立。人物头部朝画面上方，身体竖直站立或端坐。"
            "书架、门框、窗框和桌腿保持竖直，桌面保持水平。"
            "不要把横构图旋转后放进竖画面，不要人物侧躺，不要书架横倒，不要桌面侧立。"
            if vertical
            else ""
        )
        return (
            f"{frame}，写实剧情摄影。{upright}"
            f"画面内容：{scene}。"
            "低亮度、低饱和度，侧逆光或轮廓光，浅景深，胶片颗粒。"
            "包装、招牌、屏幕、纸面、墙面和衣物都保持空白，不要印字。"
            "信纸、信封、白纸和纸面必须是干净素面，没有笔迹、墨痕、横线、格子、模糊字迹、印章或任何书写痕迹。"
            "画面里禁止出现任何文字、汉字、字母、数字、商标、logo、水印、角标、印章、题字或字幕。"
            "不要画作品类型词，不要画品牌名。对白不要做成正脸口型特写。"
        )
    scene = visual if len(visual) >= 4 else "湖面、茶汤和清亮日光，素面茶罐与茶杯"
    return (
        f"{frame}，写实商业摄影。"
        f"画面内容：{scene}。"
        "青绿、米白、浅金色调，自然光，浅景深，产品质感清楚。"
        "包装盒、茶罐、标签、杯身、纸面和画面各处都保持空白，不要印字。"
        "画面里禁止出现任何文字、汉字、字母、数字、商标、logo、水印、角标、印章、题字或字幕。"
        "品牌名只由后期叠字呈现，不要画进照片。不要画作品类型词。"
    )


def chinese_image_error(model: dict[str, Any], exc: BaseException | str) -> str:
    name = str(model.get("name") or model.get("id") or "图片模型")
    call_id = str(model.get("call_id") or "")
    raw = str(exc or "").strip()
    raw = _redact(raw)
    if has_chinese(raw):
        detail = re.sub(r"\s+", " ", raw)[:160]
        return f"{name}（{call_id}）出图失败：{detail}"
    if "401" in raw or "unauthorized" in raw.lower() or "invalid" in raw.lower() and "key" in raw.lower():
        return f"{name}（{call_id}）出图失败：火山密钥无效或没有权限。"
    if "429" in raw or "quota" in raw.lower() or "rate" in raw.lower():
        return f"{name}（{call_id}）出图失败：火山接口暂时限流，请稍后再试。"
    if "timeout" in raw.lower() or "timed out" in raw.lower():
        return f"{name}（{call_id}）出图失败：等待超时。"
    return f"{name}（{call_id}）出图失败。请检查火山密钥和模型开通情况后重试。"


def _redact(text: str) -> str:
    value = text or ""
    for key in provider_keys("volcengine"):
        if key:
            value = value.replace(key, "***")
    value = re.sub(r"(Bearer\s+)\S+", r"\1***", value, flags=re.I)
    return value


def make_shot_still(
    pid: str,
    shot: dict[str, Any],
    preview: bool,
    shot_dir: Path,
    brand: str = "",
    kind: str = "promo",
    aspect: str = "16:9",
) -> dict[str, Any]:
    model = image_model(preview)
    tier = "试看档" if preview else "成片档"
    vertical = str(aspect).replace("：", ":") in {"9:16", "9/16"}
    if vertical:
        size = "800x1424" if preview else "1080x1920"
    else:
        size = "1424x800" if preview else "1920x1080"
    fallback_size = "1K" if preview else "2K"
    prompt = still_prompt(shot, brand, kind=kind, aspect=aspect)
    extra = str(shot.get("still_prompt_extra") or "").strip()
    if extra:
        prompt = f"{prompt}{extra}"
    target = shot_dir / "still.png"
    try:
        result = _generate_with_size(model, prompt, target, size, fallback_size)
        still_path = _normalize_still(Path(result["path"]), target, vertical)
        result["path"] = str(still_path)
        log_usage(
            project_id=pid,
            provider=model["provider"],
            model=model["id"],
            capability="图片",
            tier=tier,
            stage="preview" if preview else "generate",
            key_mask=result.get("key_mask"),
            elapsed_ms=result.get("elapsed_ms"),
            ok=True,
            detail=f"call_id={result.get('call_id')}",
        )
        return {
            "ok": True,
            "path": Path(result["path"]),
            "model": model["id"],
            "call_id": model["call_id"],
            "tier": tier,
        }
    except Exception as exc:  # noqa: BLE001
        message = chinese_image_error(model, exc)
        log_usage(
            project_id=pid,
            provider=model["provider"],
            model=model["id"],
            capability="图片",
            tier=tier,
            stage="preview" if preview else "generate",
            ok=False,
            detail=message[:300],
        )
        raise RuntimeError(message) from exc


def _normalize_still(source: Path, target: Path, vertical: bool) -> Path:
    from PIL import Image

    if not source.exists() or source.stat().st_size < 1000:
        raise RuntimeError("出图文件不完整，没有做成画面")
    with Image.open(source) as image:
        width, height = image.size
        if vertical and width > height:
            raise RuntimeError("出图是横画面，竖屏镜头没有做成")
        if (not vertical) and height > width:
            raise RuntimeError("出图是竖画面，横屏镜头没有做成")
        converted = image.convert("RGB")
        converted.save(target, "PNG")
    if source.resolve() != target.resolve() and source.exists() and source.suffix.lower() != ".png":
        source.unlink(missing_ok=True)
    return target


def _generate_with_size(model: dict[str, Any], prompt: str, target: Path, size: str, fallback_size: str) -> dict[str, Any]:
    last: Exception | None = None
    for current in (size, fallback_size):
        try:
            return generate_image("volcengine", model, prompt, str(target), size=current, timeout=180)
        except ModelCallError as exc:
            last = exc
            continue
    raise last or ModelCallError("图片生成失败")
