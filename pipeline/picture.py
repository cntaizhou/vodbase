from __future__ import annotations

import math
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
YUNET_MODEL = Path(__file__).resolve().parent / "assets" / "face_detection_yunet_2023mar.onnx"
ORIENT_MODEL = Path(__file__).resolve().parent / "assets" / "image_orientation_small.onnx"
STILL_ATTEMPTS = 3
ORIENT_SIZE = 224
ORIENT_LABELS = (0, 90, 180, 270)
_DETECTOR = None
_DETECTOR_SIZE: tuple[int, int] | None = None
_ORIENT_NET = None


def builtin_image_model(preview: bool) -> dict[str, Any]:
    """内置默认出图模型：试看 Seedream 5.0 flash，成片 Seedream 5.5（不受全局默认 / 项目覆盖影响）。"""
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


def image_model(preview: bool, project_id: str | None = None) -> dict[str, Any]:
    """按 项目覆盖 → 全局默认（默认模型设置页） → 内置 Seedream 默认 选出图模型。"""
    from models.store import resolve_stage_override

    override, _source = resolve_stage_override(
        "图片",
        "试看档" if preview else "成片档",
        project_id,
        providers=("volcengine",),
    )
    if override:
        return override
    return builtin_image_model(preview)


TYPE_WORDS = re.compile(r"(微短剧|宣传广告|剧情影像|短剧|电影|电视剧|广告|品牌名|社媒视频)")


def normalize_aspect(aspect: str) -> str:
    return str(aspect or "16:9").replace("：", ":").replace("/", ":")


def is_vertical_aspect(aspect: str) -> bool:
    return normalize_aspect(aspect) in {"9:16", "3:4"}


def is_square_aspect(aspect: str) -> bool:
    return normalize_aspect(aspect) == "1:1"


PREVIEW_MAX_WIDTH = 1280
PREVIEW_MAX_HEIGHT = 720


def request_still_size(aspect: str, preview: bool) -> str:
    key = normalize_aspect(aspect)
    if key == "9:16":
        return "405x720" if preview else "1080x1920"
    if key == "3:4":
        return "540x720" if preview else "1080x1440"
    if key == "1:1":
        return "720x720" if preview else "1080x1080"
    if key == "4:3":
        return "960x720" if preview else "1440x1080"
    return "1280x720" if preview else "1920x1080"


def preview_size_ok(width: int, height: int) -> bool:
    return int(width) <= PREVIEW_MAX_WIDTH and int(height) <= PREVIEW_MAX_HEIGHT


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
    vertical = is_vertical_aspect(aspect)
    square = is_square_aspect(aspect)
    ratio = normalize_aspect(aspect)
    if vertical:
        frame = f"竖构图 {ratio} 电影静帧"
    elif square:
        frame = "方构图 1:1 电影静帧"
    else:
        frame = f"横构图 {ratio} 电影静帧"
    if kind in {"drama", "social"}:
        scene = visual if len(visual) >= 4 else "室内窗边，人物侧影和安静的生活物件，低亮度"
        upright = (
            "相机竖直握持，画面正立。人物头部朝画面上方，身体竖直站立或端坐。"
            "书架、门框、窗框、电线杆和桌腿保持竖直，桌面和地面保持水平，地面在画面下方。"
            "不要把横构图旋转后放进竖画面，不要人物侧躺，不要书架横倒，不要桌面侧立，不要街道横过来。"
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
            "确认过的字只由后期叠上，不要画进照片。"
            "不要画作品类型词，不要画品牌名。对白不要做成正脸口型特写。"
        )
    if kind == "graphic":
        scene = visual if len(visual) >= 4 else "浅色纸面上的主体物件，构图清楚"
        return (
            f"{frame}，平面海报或连环画画面。"
            f"画面内容：{scene}。"
            "主体要能认出来。分镜写了茶杯就要画出能看出是茶杯的器物，不要只画圆环或色块。"
            "纸面保持干净素面，没有笔迹、墨痕、印章或浅淡痕迹。"
            "画面里禁止出现任何文字、汉字、字母、数字、商标、logo、水印、角标或字幕。"
            "确认过的字只由后期叠上，不要画进图里。不要画作品类型词。"
        )
    scene = visual if len(visual) >= 4 else "桌面上一件主体物件，自然光，纸面素净"
    return (
        f"{frame}，写实商业摄影。"
        f"画面内容：{scene}。"
        "青绿、米白、浅金色调，自然光，浅景深，产品质感清楚。"
        "只画画面内容里写明的物件。画面内容没有写的包装盒、茶罐、吊牌、植物、文具不要加进来。"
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
    model = image_model(preview, project_id=pid)
    tier = "试看档" if preview else "成片档"
    vertical = is_vertical_aspect(aspect)
    square = is_square_aspect(aspect)
    size = request_still_size(aspect, preview)
    prompt = still_prompt(shot, brand, kind=kind, aspect=aspect)
    extra = str(shot.get("still_prompt_extra") or "").strip()
    if extra:
        prompt = f"{prompt}\n{extra}"
    target = shot_dir / "still.png"
    reference = str(shot.get("still_reference") or "").strip()
    last_reason = ""
    try:
        result: dict[str, Any] | None = None
        still_path: Path | None = None
        for _attempt in range(STILL_ATTEMPTS):
            try:
                result = _generate_with_size(model, prompt, target, size, image_path=reference or None)
            except Exception:
                if not reference:
                    raise
                result = _generate_with_size(model, prompt, target, size)
            try:
                still_path = _normalize_still(Path(result["path"]), target, vertical, preview=preview, square=square)
                inspect_still_for_packaging(still_path, vertical, preview=preview, square=square)
                break
            except RuntimeError as exc:
                last_reason = str(exc)
                still_path = None
                continue
        if still_path is None or result is None:
            raise RuntimeError(last_reason or "出图没有做成，需要重出")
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


def inspect_still_for_packaging(path: Path, vertical: bool, preview: bool = False, square: bool = False) -> None:
    from PIL import Image

    if not path.exists() or path.stat().st_size < 1000:
        raise RuntimeError("出图文件不完整，没有进入包装")
    with Image.open(path) as image:
        width, height = image.size
    if preview and not preview_size_ok(width, height):
        raise RuntimeError("试看画面超过 1280×720，没有进入包装")
    if square:
        if abs(width - height) > max(width, height) * 0.08:
            raise RuntimeError("出图不是方构图，没有进入包装，需要重出")
    elif vertical and width >= height:
        raise RuntimeError("出图是横画面，竖屏镜头没有进入包装，需要重出")
    elif (not vertical) and height >= width:
        raise RuntimeError("出图是竖画面，横屏镜头没有进入包装，需要重出")
    if vertical and still_is_sideways(path):
        raise RuntimeError("画面没有正立，不能靠旋转横图凑成画幅，需要重出")


def still_is_sideways(path: Path) -> bool:
    image = _read_bgr(path)
    angle, confidence = _predict_orientation(image)
    if confidence >= 0.50:
        return angle != 0
    faces = _detect_faces(image)
    if _sideways_faces(faces):
        return True
    if _trusted_upright_faces(faces):
        return False
    import cv2

    rotated_faces = _detect_faces(cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)) + _detect_faces(
        cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
    )
    return bool(_trusted_upright_faces(rotated_faces) or _upright_after_turn(rotated_faces))


def _normalize_still(source: Path, target: Path, vertical: bool, preview: bool = False, square: bool = False) -> Path:
    from PIL import Image

    if not source.exists() or source.stat().st_size < 1000:
        raise RuntimeError("出图文件不完整，没有做成画面")
    with Image.open(source) as image:
        width, height = image.size
        if preview and not preview_size_ok(width, height):
            raise RuntimeError("试看画面超过 1280×720，没有做成画面")
        if square:
            if abs(width - height) > max(width, height) * 0.08:
                raise RuntimeError("出图不是方构图，没有做成，需要重出")
        elif vertical and width >= height:
            raise RuntimeError("出图是横画面，竖屏镜头没有做成，需要重出")
        elif (not vertical) and height >= width:
            raise RuntimeError("出图是竖画面，横屏镜头没有做成，需要重出")
        converted = image.convert("RGB")
        converted.save(target, "PNG")
    if source.resolve() != target.resolve() and source.exists() and source.suffix.lower() != ".png":
        source.unlink(missing_ok=True)
    return target


def _generate_with_size(
    model: dict[str, Any],
    prompt: str,
    target: Path,
    size: str,
    image_path: str | None = None,
) -> dict[str, Any]:
    last: Exception | None = None
    for _attempt in range(2):
        try:
            return generate_image(
                "volcengine",
                model,
                prompt,
                str(target),
                size=size,
                timeout=180,
                image_path=image_path,
            )
        except ModelCallError as exc:
            last = exc
            continue
    raise last or ModelCallError("图片生成失败")


def _read_bgr(path: Path):
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("正立检查还没有准备好，画面没有进入包装") from exc
    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError("出图文件读不开，没有进入包装")
    return image


def _orientation_net():
    global _ORIENT_NET
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("正立检查还没有准备好，画面没有进入包装") from exc
    if not ORIENT_MODEL.exists():
        raise RuntimeError("正立检查模型不在，画面没有进入包装")
    if _ORIENT_NET is None:
        _ORIENT_NET = cv2.dnn.readNetFromONNX(str(ORIENT_MODEL))
    return _ORIENT_NET


def _predict_orientation(image) -> tuple[int, float]:
    import cv2
    import numpy as np

    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    height, width = rgb.shape[:2]
    scale = ORIENT_SIZE / max(height, width)
    new_h = max(1, int(round(height * scale)))
    new_w = max(1, int(round(width * scale)))
    resized = cv2.resize(rgb, (new_w, new_h), interpolation=cv2.INTER_CUBIC)
    canvas = np.full((ORIENT_SIZE, ORIENT_SIZE, 3), 128, dtype=np.uint8)
    top = (ORIENT_SIZE - new_h) // 2
    left = (ORIENT_SIZE - new_w) // 2
    canvas[top : top + new_h, left : left + new_w] = resized
    blob = np.transpose(canvas.astype(np.float32) / 255.0, (2, 0, 1))[None, ...]
    net = _orientation_net()
    net.setInput(blob)
    probs = np.asarray(net.forward(), dtype=np.float32).reshape(-1)
    if probs.size < 4:
        raise RuntimeError("正立检查没有给出结果，画面没有进入包装")
    if float(probs.min()) < 0 or abs(float(probs.sum()) - 1.0) > 0.08:
        shifted = np.exp(probs - float(probs.max()))
        probs = shifted / float(shifted.sum())
    index = int(np.argmax(probs))
    return ORIENT_LABELS[index], float(probs[index])


def _detector(width: int, height: int):
    global _DETECTOR, _DETECTOR_SIZE
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("正立检查还没有准备好，画面没有进入包装") from exc
    if not YUNET_MODEL.exists():
        raise RuntimeError("正立检查模型不在，画面没有进入包装")
    if _DETECTOR is None:
        _DETECTOR = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", (width, height), 0.55, 0.3, 5000)
        _DETECTOR_SIZE = (width, height)
    elif _DETECTOR_SIZE != (width, height):
        _DETECTOR.setInputSize((width, height))
        _DETECTOR_SIZE = (width, height)
    return _DETECTOR


def _detect_faces(image) -> list[dict[str, Any]]:
    height, width = image.shape[:2]
    detector = _detector(width, height)
    _ok, faces = detector.detect(image)
    if faces is None:
        return []
    found: list[dict[str, Any]] = []
    for face in faces:
        box_w = float(face[2])
        box_h = float(face[3])
        right_x, right_y = float(face[4]), float(face[5])
        left_x, left_y = float(face[6]), float(face[7])
        roll = math.degrees(math.atan2(left_y - right_y, left_x - right_x))
        eye_dx = abs(left_x - right_x)
        found.append(
            {
                "score": float(face[-1]),
                "roll": roll,
                "w": box_w,
                "h": box_h,
                "frontal": eye_dx >= 0.22 * max(box_w, 1.0),
            }
        )
    return found


def _trusted_upright_faces(faces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    trusted: list[dict[str, Any]] = []
    for face in faces:
        if face["w"] < 36 and face["h"] < 36:
            continue
        if face["frontal"]:
            if face["score"] >= 0.68 and abs(face["roll"]) <= 42:
                trusted.append(face)
            continue
        if face["score"] >= 0.75 and abs(face["roll"]) <= 50:
            trusted.append(face)
    return trusted


def _upright_after_turn(faces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for face in faces:
        if face["score"] < 0.55:
            continue
        if abs(face["roll"]) > 42:
            continue
        if face["frontal"] or face["score"] >= 0.55:
            found.append(face)
    return found


def _sideways_faces(faces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for face in faces:
        if face["score"] < 0.60:
            continue
        if face["frontal"] and abs(face["roll"]) >= 55:
            found.append(face)
        elif face["w"] > face["h"] * 1.2 and face["score"] >= 0.70:
            found.append(face)
    return found
