from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image

from app.db import log_usage
from app.paths import ROOT, RUNTIME, SKILLS
from pipeline.picture import image_model

SKILL_3D = SKILLS / "character-3d"
SKILL_RIG = SKILLS / "character-rig-craft"
BUILD_SCRIPT = Path(__file__).resolve().parent / "blender" / "build_character.py"
LIBRARY = ROOT / "library"
LOOK_WORDS = ("人物", "角色", "女主", "男主", "女生", "男生", "她", "他", "姑娘", "青年", "孩子", "演员")


def blender_executable() -> Path | None:
    portable = RUNTIME / "blender" / "blender.exe"
    if portable.is_file():
        return portable
    found = shutil.which("blender")
    if found:
        return Path(found)
    return None


def skill_docs() -> dict[str, str]:
    docs = {}
    for path in (
        SKILL_3D / "SKILL.md",
        SKILL_3D / "references" / "tools.md",
        SKILL_3D / "references" / "modeling.md",
        SKILL_3D / "references" / "hair.md",
        SKILL_RIG / "SKILL.md",
        SKILL_RIG / "references" / "rig-skinning.md",
        SKILL_RIG / "references" / "corrective-deformation.md",
        SKILL_RIG / "references" / "qa-animation.md",
        SKILL_RIG / "references" / "tools.md",
    ):
        if path.is_file():
            docs[str(path.relative_to(ROOT)).replace("\\", "/")] = path.read_text(encoding="utf-8", errors="ignore")[:400]
    return docs


def needs_character_assets(kind: str, payload: dict[str, Any]) -> bool:
    if payload.get("existing_media"):
        return False
    if kind in {"drama", "animation"}:
        return True
    text = " ".join(
        str(payload.get(key) or "")
        for key in ("script", "plan", "idea", "style")
    )
    return any(word in text for word in LOOK_WORDS)


def character_waiting(payload: dict[str, Any]) -> str:
    info = payload.get("character") or {}
    if not info.get("needed"):
        return ""
    if info.get("mode") == "2d":
        return ""
    if info.get("head_ready") and not info.get("head_confirmed"):
        return "head"
    if info.get("body_ready") and not info.get("body_confirmed"):
        return "body"
    return ""


def characters_ready(payload: dict[str, Any]) -> bool:
    info = payload.get("character") or {}
    if not info.get("needed"):
        return True
    if info.get("mode") == "2d" and info.get("look_file"):
        return True
    return bool(info.get("head_confirmed") and info.get("body_confirmed"))


def character_reference(pid: str, payload: dict[str, Any]) -> str:
    info = payload.get("character") or {}
    folder = ROOT / "projects" / "local" / pid
    for rel in (
        info.get("body_front"),
        info.get("head_front"),
        info.get("look_file"),
    ):
        if rel and (folder / rel).is_file():
            return str(folder / rel)
    return ""


def _project_dir(pid: str) -> Path:
    path = ROOT / "projects" / "local" / pid
    path.mkdir(parents=True, exist_ok=True)
    return path


def _rel(pid: str, path: Path) -> str:
    return str(path.relative_to(_project_dir(pid))).replace("\\", "/")


def _read_skills() -> list[str]:
    read = []
    for path in (
        SKILL_3D / "SKILL.md",
        SKILL_3D / "references" / "tools.md",
        SKILL_3D / "references" / "modeling.md",
        SKILL_3D / "references" / "hair.md",
        SKILL_RIG / "SKILL.md",
        SKILL_RIG / "references" / "rig-skinning.md",
        SKILL_RIG / "references" / "corrective-deformation.md",
        SKILL_RIG / "references" / "qa-animation.md",
    ):
        if not path.is_file():
            raise RuntimeError(f"还没有找到技能说明 {path.name}")
        text = path.read_text(encoding="utf-8", errors="ignore")
        if len(text.strip()) < 40:
            raise RuntimeError(f"技能说明不完整：{path.name}")
        read.append(str(path.relative_to(ROOT)).replace("\\", "/"))
    return read


def _save_png(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as image:
        rgb = image.convert("RGB")
        width, height = rgb.size
        if max(width, height) > 1280 or min(width, height) > 720:
            scale = min(1280 / max(width, height), 720 / min(width, height))
            rgb = rgb.resize((max(1, int(width * scale)), max(1, int(height * scale))))
        rgb.save(dest, "PNG")
    if src.resolve() != dest.resolve() and src.exists() and src.suffix.lower() != ".png":
        src.unlink(missing_ok=True)


def _row_background(pixels, width: int, y: int) -> tuple[float, float, float]:
    samples = [pixels[x, y] for x in list(range(0, 18)) + list(range(width - 18, width))]
    return tuple(sum(item[i] for item in samples) / len(samples) for i in range(3))


def _is_figure(rgb: tuple[int, int, int], bg: tuple[float, float, float]) -> bool:
    dist = sum(abs(rgb[i] - bg[i]) for i in range(3))
    chroma = max(rgb) - min(rgb)
    if sum(rgb) < 230:
        return True
    if chroma > 20 and dist > 36:
        return True
    return dist > 96


def _is_background(rgb: tuple[int, int, int], bg: tuple[float, float, float]) -> bool:
    return not _is_figure(rgb, bg)


def _sample_look(path: Path) -> dict[str, Any]:
    image = Image.open(path).convert("RGB")
    width, height = image.size
    pixels = image.load()
    xs: list[int] = []
    ys: list[int] = []
    mid = width // 2
    for y in range(0, height, 2):
        bg = _row_background(pixels, width, y)
        runs: list[tuple[int, int]] = []
        start = None
        for x in range(0, width, 2):
            if _is_figure(pixels[x, y], bg):
                if start is None:
                    start = x
            elif start is not None:
                runs.append((start, x - 2))
                start = None
        if start is not None:
            runs.append((start, width - 1))
        chosen = None
        best = None
        for left, right in runs:
            if right - left < 8:
                continue
            center = (left + right) / 2
            # 只取靠近画面中线的那段，避免把边上的阴影算进人物。
            if abs(center - mid) > width * 0.28 and not (left <= mid <= right):
                continue
            score = abs(center - mid)
            if best is None or score < best:
                best = score
                chosen = (left, right)
        if chosen:
            xs.extend([chosen[0], chosen[1]])
            ys.append(y)
    if xs:
        pad_x = max(6, int(width * 0.02))
        pad_y = max(4, int(height * 0.008))
        box = (
            max(0, min(xs) - pad_x),
            max(0, min(ys) - pad_y),
            min(width - 1, max(xs) + pad_x),
            min(height - 1, max(ys) + pad_y),
        )
    else:
        box = (int(width * 0.28), int(height * 0.04), int(width * 0.72), int(height * 0.96))
    x0, y0, x1, y1 = box
    pw, ph = max(1, x1 - x0), max(1, y1 - y0)

    def avg(
        rx0: float,
        ry0: float,
        rx1: float,
        ry1: float,
        *,
        skin_only: bool = False,
        dark_only: bool = False,
    ) -> tuple[float, float, float]:
        total = [0, 0, 0]
        count = 0
        for y in range(int(y0 + ph * ry0), int(y0 + ph * ry1), 2):
            bg = _row_background(pixels, width, min(height - 1, max(0, y)))
            for x in range(int(x0 + pw * rx0), int(x0 + pw * rx1), 2):
                if not (0 <= x < width and 0 <= y < height):
                    continue
                rgb = pixels[x, y]
                if _is_background(rgb, bg):
                    continue
                if skin_only and not (rgb[0] > rgb[1] > rgb[2] - 8 and rgb[0] > 110):
                    continue
                if dark_only and sum(rgb) > 280:
                    continue
                total[0] += rgb[0]
                total[1] += rgb[1]
                total[2] += rgb[2]
                count += 1
        if not count:
            return (0.72, 0.58, 0.48)
        return tuple(round(v / count / 255.0, 4) for v in total)  # type: ignore[return-value]

    look = {
        "hair": avg(0.22, 0.00, 0.78, 0.18, dark_only=True),
        "skin": avg(0.30, 0.08, 0.70, 0.26, skin_only=True),
        "cloth": avg(0.18, 0.28, 0.82, 0.52),
        "pants": avg(0.28, 0.58, 0.72, 0.88),
        "shoe": avg(0.28, 0.90, 0.72, 1.00, dark_only=True),
        "width_scale": round(max(0.88, min(1.12, (pw / max(ph, 1)) / 0.32)), 3),
        "height_scale": 1.0,
        "source_size": [width, height],
        "person_box": [x0 / width, y0 / height, (x1 + 1) / width, (y1 + 1) / height],
    }
    if sum(look["hair"]) > 1.6:
        look["hair"] = (0.10, 0.08, 0.07)
    if look["skin"][0] < 0.45:
        look["skin"] = (0.82, 0.64, 0.52)
    return look


def _write_projection(src: Path, dest: Path, look: dict[str, Any]) -> Path:
    image = Image.open(src).convert("RGB")
    width, height = image.size
    pixels = image.load()
    fill = {
        "hair": tuple(int(v * 255) for v in look.get("hair") or (0.1, 0.08, 0.07)),
        "skin": tuple(int(v * 255) for v in look.get("skin") or (0.82, 0.64, 0.52)),
        "cloth": tuple(int(v * 255) for v in look.get("cloth") or (0.2, 0.24, 0.34)),
        "pants": tuple(int(v * 255) for v in look.get("pants") or (0.12, 0.12, 0.13)),
        "shoe": tuple(int(v * 255) for v in look.get("shoe") or (0.1, 0.1, 0.1)),
    }
    box = look.get("person_box") or [0.28, 0.04, 0.72, 0.96]
    x0, y0, x1, y1 = int(box[0] * width), int(box[1] * height), int(box[2] * width), int(box[3] * height)
    ph = max(1, y1 - y0)
    out = image.copy()
    dest_px = out.load()
    for y in range(height):
        bg = _row_background(pixels, width, y)
        rel = (y - y0) / ph
        if rel < 0.18:
            band = fill["hair"]
        elif rel < 0.28:
            band = fill["skin"]
        elif rel < 0.55:
            band = fill["cloth"]
        elif rel < 0.92:
            band = fill["pants"]
        else:
            band = fill["shoe"]
        for x in range(width):
            inside = x0 <= x <= x1 and y0 <= y <= y1
            if (not inside) or _is_background(pixels[x, y], bg):
                dest_px[x, y] = band
    dest.parent.mkdir(parents=True, exist_ok=True)
    out.save(dest, "PNG")
    return dest


def _look_prompt(payload: dict[str, Any], kind: str, aspect: str) -> str:
    text = str(payload.get("script") or payload.get("idea") or "一位年轻人")
    brief = " ".join(text.split())[:180]
    vertical = str(aspect).replace("：", ":") in {"9:16", "9/16"}
    frame = "竖构图 9:16" if vertical else "横构图 16:9"
    upright = "相机竖直，画面正立，人物头部朝画面上方，身体竖直站立。" if vertical else "画面正立，人物竖直站立。"
    style = "写实剧情定妆" if kind == "drama" else "角色定妆"
    return (
        f"{frame}，{style}立绘。{upright}"
        f"单人全身，正面站立，双手自然下垂，干净浅灰背景。"
        f"角色依据：{brief}。"
        "五官、发型、衣服颜色要清楚，方便后面做三维角色。"
        "画面里禁止出现任何文字、汉字、字母、数字、商标、logo、水印或字幕。"
        "衣服和背景保持空白，不要印字。"
    )


def _generate_look(pid: str, payload: dict[str, Any], kind: str, dest: Path) -> dict[str, Any]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    model = image_model(True)
    aspect = str(payload.get("aspect") or ("9:16" if kind == "drama" else "16:9"))
    # 接口要求画面面积至少 921600。竖屏用 720x1280，横屏用 1280x720，都属于 720p。
    size = "720x1280" if str(aspect).replace("：", ":") in {"9:16", "9/16"} else "1280x720"
    prompt = _look_prompt(payload, kind, aspect)
    from models.client import generate_image

    result = generate_image(model["provider"], model, prompt, str(dest), size=size, timeout=120)
    saved = Path(result.get("path") or dest)
    _save_png(saved if saved.is_file() else dest, dest)
    log_usage(
        project_id=pid,
        provider=model["provider"],
        model=model["id"],
        capability="图片",
        tier="试看档",
        stage="character-look",
        key_mask=result.get("key_mask"),
        elapsed_ms=result.get("elapsed_ms"),
        ok=True,
        detail=f"call_id={result.get('call_id')}",
    )
    _save_png(dest, dest)
    return {"path": dest, "model": model["id"], "size": size}


def _write_continuity(folder: Path, payload: dict[str, Any], info: dict[str, Any]) -> None:
    look = info.get("look_note") or "角色外形按定妆图锁定。"
    lines = [
        "# 视觉设定",
        "",
        "角色与场景按确认稿锁定。画面不出现品牌字和作品类型词。",
        "",
        f"- 角色定妆：{info.get('look_file') or '尚未出图'}",
        f"- 连戏锁：{look}",
        f"- 角色参考：{'三维多角度渲染图' if info.get('mode') == '3d' else '二维定妆图'}",
    ]
    if info.get("fallback_note"):
        lines.append(f"- 备用：{info['fallback_note']}")
    (folder / "视觉设定.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    payload["continuity_lock"] = look


def _copy_library(pid: str, folder: Path, info: dict[str, Any]) -> str:
    dest = LIBRARY / "characters" / pid
    dest.mkdir(parents=True, exist_ok=True)
    copied = []
    for rel in [info.get("look_file"), *(info.get("renders") or [])]:
        if not rel:
            continue
        src = folder / rel
        if src.is_file():
            target = dest / src.name
            shutil.copy2(src, target)
            copied.append(target.name)
    meta = {
        "project_id": pid,
        "mode": info.get("mode"),
        "look": info.get("look_file"),
        "renders": info.get("renders") or [],
        "blend": info.get("blend_file") or "",
        "files": copied,
    }
    (dest / "角色.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(dest.relative_to(ROOT)).replace("\\", "/")


def _run_blender(args: list[str], timeout: int = 180) -> dict[str, Any]:
    exe = blender_executable()
    if not exe:
        raise RuntimeError("本机没有找到 Blender")
    cmd = [
        str(exe),
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        "--python-exit-code",
        "1",
        *args,
    ]
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env)
    payload: dict[str, Any] = {}
    for line in (proc.stdout or "").splitlines():
        if line.startswith("QIANMU_3D "):
            payload = json.loads(line[len("QIANMU_3D ") :])
    if proc.returncode != 0 or not payload.get("ok"):
        detail = (proc.stderr or proc.stdout or "Blender 没有完成")[-400:]
        raise RuntimeError(detail)
    return payload


def _run_rig_check(blend: Path, out_dir: Path) -> dict[str, Any]:
    exe = blender_executable()
    scan = SKILL_RIG / "scripts" / "bl_scan.py"
    check = SKILL_RIG / "scripts" / "bl_check.py"
    notes = []
    if not exe or not blend.is_file():
        return {"ok": False, "note": "没有工程可检查"}
    out_dir.mkdir(parents=True, exist_ok=True)
    for script, extra in (
        (check, ["list"]),
        (scan, ["scan", "--shots", "4", "--out", str(out_dir / "scan")]),
    ):
        if not script.is_file():
            notes.append(f"缺少 {script.name}")
            continue
        cmd = [str(exe), "-b", str(blend), "--python", str(script), "--", *extra]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        notes.append(f"{script.name} 退出码 {proc.returncode}")
    return {"ok": True, "note": "；".join(notes)}


def _fallback(info: dict[str, Any], reason: str) -> dict[str, Any]:
    info["mode"] = "2d"
    info["needed"] = True
    info["head_ready"] = False
    info["body_ready"] = False
    info["head_confirmed"] = False
    info["body_confirmed"] = False
    info["fallback_note"] = f"三维没有做成，已改用原来的二维定妆和连戏锁。原因：{reason}"
    info["ready_for_shots"] = True
    return info


def prepare_characters(pid: str, payload: dict[str, Any], kind: str, look_path: str = "", force_2d: bool = False) -> dict[str, Any]:
    folder = _project_dir(pid)
    info = dict(payload.get("character") or {})
    needed = needs_character_assets(kind, payload)
    info["needed"] = needed
    if not needed:
        info["mode"] = "skip"
        info["ready_for_shots"] = True
        payload["character"] = info
        return payload

    char_dir = folder / "角色"
    char_dir.mkdir(parents=True, exist_ok=True)
    look_file = char_dir / "定妆.png"
    if look_path:
        src = Path(look_path)
        if not src.is_file():
            raise RuntimeError("指定的定妆图不存在")
        _save_png(src, look_file)
    elif not look_file.is_file():
        _generate_look(pid, payload, kind, look_file)
    info["look_file"] = _rel(pid, look_file)
    info["look_note"] = "同一角色的发型、服装和五官按定妆图锁定，后续镜头反复沿用。"
    info["skills_read"] = _read_skills() if (SKILL_3D / "SKILL.md").is_file() else []

    free = shutil.disk_usage(ROOT).free
    if free < 1_000_000_000:
        payload["character"] = _fallback(info, f"磁盘剩余空间不够做三维，还剩 {free // (1024 * 1024)} MB")
        _write_continuity(folder, payload, payload["character"])
        payload["character"]["library"] = _copy_library(pid, folder, payload["character"])
        return payload

    blender = None if force_2d else blender_executable()
    if not blender:
        payload["character"] = _fallback(info, "没有 Blender" if not force_2d else "这次按二维路线试跑")
        _write_continuity(folder, payload, payload["character"])
        payload["character"]["library"] = _copy_library(pid, folder, payload["character"])
        return payload

    try:
        look_info = _sample_look(look_file)
        look_info["projection"] = str(_write_projection(look_file, char_dir / "定妆投影.png", look_info))
        cfg_path = char_dir / "建模参数.json"
        blend_path = char_dir / "角色.blend"
        cfg = {
            "look": str(look_file),
            "out": str(char_dir),
            "blend": str(blend_path),
            "stage": "head",
            "look_info": look_info,
        }
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        built = _run_blender(["--python", str(BUILD_SCRIPT), "--", str(cfg_path)])
        renders = []
        for name in ("头部-正面.png", "头部-四分之三.png", "头部-侧面.png"):
            path = char_dir / name
            if not path.is_file():
                raise RuntimeError(f"头部渲染图没有生成：{name}")
            renders.append(_rel(pid, path))
        info.update(
            {
                "mode": "3d",
                "look_info": look_info,
                "blend_file": _rel(pid, blend_path),
                "head_ready": True,
                "head_confirmed": bool(info.get("head_confirmed")),
                "body_ready": False,
                "body_confirmed": False,
                "head_front": renders[0],
                "renders": renders,
                "blender": str(blender),
                "build": {"bones": built.get("bones"), "meshes": built.get("meshes")},
                "ready_for_shots": False,
                "fallback_note": "",
            }
        )
        payload["character"] = info
        _write_continuity(folder, payload, info)
        return payload
    except Exception as exc:  # noqa: BLE001
        payload["character"] = _fallback(info, str(exc)[:180])
        _write_continuity(folder, payload, payload["character"])
        payload["character"]["library"] = _copy_library(pid, folder, payload["character"])
        return payload


def confirm_head(pid: str, payload: dict[str, Any]) -> dict[str, Any]:
    info = dict(payload.get("character") or {})
    if info.get("mode") != "3d" or not info.get("head_ready"):
        raise RuntimeError("还没有头部渲染图可以确认")
    info["head_confirmed"] = True
    folder = _project_dir(pid)
    char_dir = folder / "角色"
    look_file = folder / str(info.get("look_file") or "角色/定妆.png")
    look_info = info.get("look_info") or _sample_look(look_file)
    if not look_info.get("projection") or not Path(str(look_info.get("projection"))).is_file():
        look_info["projection"] = str(_write_projection(look_file, char_dir / "定妆投影.png", look_info))
    cfg_path = char_dir / "建模参数.json"
    blend_path = char_dir / "角色.blend"
    cfg = {
        "look": str(look_file),
        "out": str(char_dir),
        "blend": str(blend_path),
        "stage": "body",
        "look_info": look_info,
    }
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        built = _run_blender(["--python", str(BUILD_SCRIPT), "--", str(cfg_path)], timeout=240)
        rig = _run_rig_check(blend_path, char_dir / "绑定检查")
        renders = list(info.get("renders") or [])
        for name in ("全身-正面.png", "全身-侧面.png", "全身-背面.png", "全身-四分之三.png", "动画检查-抬臂.png", "动画检查-屈膝.png"):
            path = char_dir / name
            if name.startswith("全身-") and not path.is_file():
                raise RuntimeError(f"全身渲染图没有生成：{name}")
            if path.is_file():
                rel = _rel(pid, path)
                if rel not in renders:
                    renders.append(rel)
        info.update(
            {
                "body_ready": True,
                "body_confirmed": False,
                "body_front": "角色/全身-正面.png",
                "renders": renders,
                "rig_check": rig,
                "build": {"bones": built.get("bones"), "meshes": built.get("meshes"), "actions": built.get("actions")},
            }
        )
        payload["character"] = info
        _write_continuity(folder, payload, info)
        return payload
    except Exception as exc:  # noqa: BLE001
        payload["character"] = _fallback(info, str(exc)[:180])
        _write_continuity(folder, payload, payload["character"])
        payload["character"]["library"] = _copy_library(pid, folder, payload["character"])
        return payload


def confirm_body(pid: str, payload: dict[str, Any]) -> dict[str, Any]:
    info = dict(payload.get("character") or {})
    if info.get("mode") == "2d":
        info["ready_for_shots"] = True
        payload["character"] = info
        return payload
    if not info.get("head_confirmed"):
        raise RuntimeError("请先确认头部渲染图")
    if not info.get("body_ready"):
        raise RuntimeError("还没有全身渲染图可以确认")
    info["body_confirmed"] = True
    info["ready_for_shots"] = True
    folder = _project_dir(pid)
    info["library"] = _copy_library(pid, folder, info)
    payload["character"] = info
    _write_continuity(folder, payload, info)
    return payload


def ensure_for_shots(pid: str, payload: dict[str, Any], kind: str) -> dict[str, Any]:
    info = payload.get("character") or {}
    if not info.get("needed") and needs_character_assets(kind, payload) and not info.get("look_file"):
        payload = prepare_characters(pid, payload, kind)
        info = payload.get("character") or {}
    waiting = character_waiting(payload)
    if waiting == "head":
        raise RuntimeError("请先确认头部渲染图")
    if waiting == "body":
        raise RuntimeError("请先确认全身渲染图")
    if needs_character_assets(kind, payload) and not characters_ready(payload):
        payload = prepare_characters(pid, payload, kind)
        waiting = character_waiting(payload)
        if waiting == "head":
            raise RuntimeError("请先确认头部渲染图")
        if waiting == "body":
            raise RuntimeError("请先确认全身渲染图")
    return payload
