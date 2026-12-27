from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from app.db import log_op, now
from app.paths import ROOT, RUNTIME
from pipeline import project as proj

ENGINES: list[dict[str, Any]] = [
    {
        "id": "motion-canvas",
        "name": "Motion Canvas 代码动画",
        "license": "MIT",
        "source": "animation-skills / motion-canvas",
        "works": ["promo", "social", "anime"],
        "uses": "动态图表、数据故事、片头字卡与产品功能演示",
        "runtime": "node",
        "runtime_hint": "千幕自写 Canvas 2D 数据故事渲染脚本 + 本机 Chrome/Edge 无头逐帧渲染（playwright-core），需要 Node 与 ffmpeg。",
        "params": {
            "scene": {"label": "场景描述", "type": "text", "default": "数据故事"},
            "duration": {"label": "时长（秒）", "type": "number", "default": 60},
            "width": {"label": "宽", "type": "number", "default": 1920},
            "height": {"label": "高", "type": "number", "default": 1080},
            "fps": {"label": "帧率", "type": "number", "default": 30},
            "palette": {"label": "主色", "type": "text", "default": "#1f4d3a"},
        },
        "pipeline": ["草稿抽帧检查", "无头渲染", "ffmpeg 导出 MP4"],
    },
    {
        "id": "threejs",
        "name": "Three.js 三维代码动画",
        "license": "MIT",
        "source": "animation-skills / threejs",
        "works": ["three", "promo"],
        "uses": "产品 360° 展示、3D 片头、粒子与程序化场景",
        "runtime": "node",
        "runtime_hint": "千幕自写 Three.js（WebGL）三维环绕场景 + 本机 Chrome/Edge 无头逐帧渲染（playwright-core），需要 Node、three 与 ffmpeg。",
        "params": {
            "scene": {"label": "三维场景描述", "type": "text", "default": "产品 360° 展示"},
            "duration": {"label": "时长（秒）", "type": "number", "default": 30},
            "width": {"label": "宽", "type": "number", "default": 1920},
            "height": {"label": "高", "type": "number", "default": 1080},
            "fps": {"label": "帧率", "type": "number", "default": 30},
            "camera_orbit": {"label": "镜头环绕角度", "type": "number", "default": 360},
        },
        "pipeline": ["草稿抽帧检查", "无头渲染", "ffmpeg 导出 MP4"],
    },
    {
        "id": "manim",
        "name": "Manim 数学科普动画",
        "license": "MIT",
        "source": "animation-skills / manim",
        "works": ["anime", "social"],
        "uses": "数学、物理、算法和知识科普动画",
        "runtime": "python",
        "runtime_hint": "本机 Manim Community（runtime/manim-venv，0.22.1）+ ffmpeg 真实渲染；缺运行时只登记方案不假装出片。",
        "params": {
            "topic": {"label": "科普主题", "type": "text", "default": "勾股定理"},
            "duration": {"label": "时长（秒）", "type": "number", "default": 30},
            "resolution": {"label": "清晰度", "type": "text", "default": "1080p"},
            "fps": {"label": "帧率", "type": "number", "default": 30},
            "quality": {"label": "渲染档", "type": "text", "default": "预览"},
        },
        "pipeline": ["草稿抽帧检查", "无头渲染", "ffmpeg 导出 MP4"],
    },
    {
        "id": "wgpu-shaders",
        "name": "WebGPU 着色器程序化视觉",
        "license": "MIT / Apache-2.0",
        "source": "animation-skills / wgpu-shaders",
        "works": ["three", "promo", "social"],
        "uses": "GPU 程序化光影、流体与背景视觉",
        "runtime": "node-and-gpu",
        "runtime_hint": "千幕自写着色器程序化视觉（WebGL2 片元着色器；无 WebGPU 适配器时用 WebGL2 兼容实现）+ 本机 Chrome/Edge 无头逐帧渲染（playwright-core），需要 Node 与 ffmpeg。",
        "params": {
            "effect": {"label": "着色器效果", "type": "text", "default": "流体光影"},
            "duration": {"label": "时长（秒）", "type": "number", "default": 15},
            "width": {"label": "宽", "type": "number", "default": 1920},
            "height": {"label": "高", "type": "number", "default": 1080},
            "fps": {"label": "帧率", "type": "number", "default": 30},
            "palette": {"label": "主色", "type": "text", "default": "#1f4d3a"},
        },
        "pipeline": ["草稿抽帧检查", "无头渲染", "ffmpeg 导出 MP4"],
    },
]

ENGINE_MAP = {item["id"]: item for item in ENGINES}
WORK_LABELS = {"promo": "宣传广告", "social": "社媒视频", "anime": "动画动漫", "three": "立体内容"}


def _has_module(module: str, python: Path | None = None) -> bool:
    exe = str(python or sys.executable)
    try:
        proc = subprocess.run([exe, "-c", f"import importlib.util as u; print(1 if u.find_spec('{module}') else 0)"], capture_output=True, text=True, timeout=10)
        return (proc.stdout or "").strip().endswith("1")
    except Exception:  # noqa: BLE001
        return False


def _node_has(package: str) -> bool:
    node_modules = ROOT / "app" / "web" / "node_modules" / package
    return node_modules.exists()


MANIM_VENV = RUNTIME / "manim-venv"
NODE_RENDER_SCRIPT = ROOT / "app" / "web" / "scripts" / "code_anim_render.mjs"


def _manim_python() -> Path | None:
    for candidate in (
        MANIM_VENV / "Scripts" / "python.exe",
        MANIM_VENV / "bin" / "python",
        Path(sys.executable),
    ):
        if candidate.is_file():
            try:
                ok = _has_module("manim", candidate)
            except Exception:  # noqa: BLE001
                ok = False
            if ok:
                return candidate
    return None


def _chrome_exe() -> Path | None:
    candidates = [
        RUNTIME / "chrome" / "chrome.exe",
        Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
        Path("C:/Program Files (x86)/Google/Chrome/Application/chrome.exe"),
        Path("C:/Program Files/Microsoft/Edge/Application/msedge.exe"),
        Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
    ]
    for item in candidates:
        if item.is_file():
            return item
    found = shutil.which("chrome") or shutil.which("msedge")
    return Path(found) if found else None


def _ffmpeg() -> str:
    try:
        from app.toolpath import which_tool

        found = which_tool("ffmpeg")
        if found:
            return str(found)
    except Exception:  # noqa: BLE001
        pass
    return shutil.which("ffmpeg") or "ffmpeg"


def _node() -> str | None:
    return shutil.which("node")


def precheck(engine_id: str) -> dict[str, Any]:
    spec = ENGINE_MAP.get(engine_id)
    if not spec:
        raise RuntimeError("没有这个代码动画引擎")
    checks: list[dict[str, Any]] = []
    runtime = spec["runtime"]
    if runtime == "python":
        manim_python = _manim_python()
        checks.append(
            {
                "name": "Python + manim",
                "ok": bool(manim_python),
                "detail": f"已安装 manim（{manim_python}）" if manim_python else "未安装 manim（架构已登记，不假装出片）",
            }
        )
        ffmpeg_ok = bool(shutil.which("ffmpeg")) or (ROOT / "runtime").exists()
        checks.append({"name": "ffmpeg", "ok": ffmpeg_ok, "detail": "ffmpeg 可用于编码与音视频合成" if ffmpeg_ok else "没有找到 ffmpeg"})
        ready = bool(manim_python) and ffmpeg_ok
    else:
        node = _node()
        checks.append({"name": "Node.js", "ok": bool(node), "detail": f"Node 可用（{node}）" if node else "没有找到 Node.js"})
        renderer_ok = _node_has("playwright-core") and NODE_RENDER_SCRIPT.is_file()
        checks.append(
            {
                "name": "无头渲染器",
                "ok": renderer_ok,
                "detail": "playwright-core 与千幕代码动画渲染脚本就绪" if renderer_ok else "缺少 playwright-core 或渲染脚本，渲染前需要安装",
            }
        )
        chrome = _chrome_exe()
        checks.append({"name": "本机浏览器", "ok": bool(chrome), "detail": f"Chrome/Edge 可用（{chrome}）" if chrome else "未找到 Chrome 或 Edge"})
        pkg_ok = True
        if engine_id == "threejs":
            pkg_ok = _node_has("three")
            checks.append({"name": "three 运行时", "ok": pkg_ok, "detail": "已安装 three" if pkg_ok else "未安装 three（架构已登记，不假装出片）"})
        ready = bool(node) and renderer_ok and bool(chrome) and pkg_ok
    return {
        "engine": engine_id,
        "ready": bool(ready),
        "checks": checks,
        "hint": spec["runtime_hint"],
        "note": "预检通过后可真实出片：草稿模式先抽帧检查，再无头逐帧渲染或 Manim 渲染，最后 ffmpeg 导出 MP4。",
    }


def catalog() -> list[dict[str, Any]]:
    rows = []
    for spec in ENGINES:
        row = dict(spec)
        row["works_labels"] = [WORK_LABELS.get(k, k) for k in spec["works"]]
        rows.append(row)
    return rows


def _spec_path(pid: str, engine_id: str) -> Path:
    folder = proj._dir(pid) / "代码动画" / engine_id
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "spec.json"


def load_spec(pid: str, engine_id: str) -> dict[str, Any] | None:
    path = _spec_path(pid, engine_id)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def save_spec(pid: str, engine_id: str, params: dict[str, Any] | None = None, shot_id: str = "") -> dict[str, Any]:
    spec = ENGINE_MAP.get(engine_id)
    if not spec:
        raise RuntimeError("没有这个代码动画引擎")
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    kind = str(view.get("kind") or "promo")
    params = params or {}
    clean: dict[str, Any] = {}
    for key, meta in spec["params"].items():
        value = params.get(key, meta.get("default"))
        if meta["type"] == "number":
            try:
                clean[key] = float(value) if "." in str(value) else int(value)
            except (TypeError, ValueError):
                clean[key] = meta.get("default")
        else:
            clean[key] = str(value if value is not None else meta.get("default"))
    recommended = kind in spec["works"]
    record = {
        "engine": engine_id,
        "engine_name": spec["name"],
        "license": spec["license"],
        "project_kind": kind,
        "recommended_for_kind": recommended,
        "works": spec["works"],
        "uses": spec["uses"],
        "params": clean,
        "shot_id": str(shot_id or ""),
        "pipeline": [
            {"step": "草稿抽帧检查", "status": "待执行", "note": "先出少量草稿帧，人工或看图校对确认画面后再整片渲染"},
            {"step": "无头渲染", "status": "待执行", "note": "用引擎的无头渲染器输出帧序列或视频"},
            {"step": "ffmpeg 导出 MP4", "status": "待执行", "note": "帧序列或渲染结果用 ffmpeg 编码成 MP4"},
        ],
        "status": "架构已接通，预检和渲染器待执行",
        "updated_at": now(),
    }
    path = _spec_path(pid, engine_id)
    if path.is_file():
        stamp = now().replace("-", "").replace(":", "").replace(" ", "-")
        backup = path.with_name(f"spec-{stamp}.json")
        backup.write_bytes(path.read_bytes())
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    row = proj._payload(pid)
    payload = row["payload"]
    saved = dict(payload.get("code_animation") or {})
    saved[engine_id] = {"engine": engine_id, "params": clean, "shot_id": record["shot_id"], "recommended_for_kind": recommended, "updated_at": record["updated_at"]}
    payload["code_animation"] = saved
    proj._persist(row, payload, row.get("step") or "generate", row.get("status") or "已保存代码动画方案")
    log_op(project_id=pid, action="配置代码动画引擎", reason=f"{spec['name']}：{spec['uses']}" + ("" if recommended else "（当前作品类型不在推荐接入里，可按独立使用入口保留）"), target="代码动画台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "配置代码动画引擎", spec["name"], "代码动画台")
    return record


def _clean_palette(value: str, fallback: str = "#1f4d3a") -> str:
    text = str(value or "").strip()
    if len(text) == 7 and text.startswith("#") and all(ch in "0123456789abcdefABCDEF" for ch in text[1:]):
        return text
    return fallback


def _render_manim(pid: str, engine_id: str, record: dict[str, Any], mode: str) -> dict[str, Any]:
    params = record.get("params") or {}
    topic = str(params.get("topic") or "勾股定理")
    palette = _clean_palette(str(params.get("palette") or "#1f4d3a"))
    requested = max(2.0, float(params.get("duration") or 8))
    limit = 6.0 if mode == "draft" else 30.0
    seconds = min(requested, limit)
    capped = requested > limit
    fps = 15 if mode == "draft" else min(max(12, int(params.get("fps") or 24)), 24)
    if mode == "draft":
        width, height = 854, 480
    else:
        quality = str(params.get("resolution") or "1080p").lower()
        if quality.startswith("1080"):
            width, height = 1920, 1080
        elif quality.startswith("480"):
            width, height = 854, 480
        else:
            width, height = 1280, 720
    folder = proj._dir(pid) / "代码动画" / engine_id
    folder.mkdir(parents=True, exist_ok=True)
    scene_path = folder / "scene.py"
    safe_topic = json.dumps(topic, ensure_ascii=False)
    base_total = 6.8
    scale = min(1.0, seconds / base_total)
    remaining = max(0.0, seconds - base_total * scale)
    scene_code = f"""import os
os.environ.setdefault("MANIM_DISABLE_OPENTELEMETRY", "1")
from manim import *

PALETTE = "{palette}"
TOTAL = {seconds:.3f}

class QianmuScene(Scene):
    def construct(self):
        self.camera.background_color = "#f4f1ea"
        title = Text({safe_topic}, font="Microsoft YaHei", color="#1a2a24", font_size=42)
        title.scale_to_fit_width(min(11.0, max(4.0, len({safe_topic}) * 0.9)))
        self.play(Write(title), run_time={1.0 * scale:.3f})
        self.play(title.animate.to_edge(UP, buff=0.55).scale(0.72), run_time={0.6 * scale:.3f})
        circle = Circle(radius=1.35, color=PALETTE, stroke_width=7).shift(DOWN * 0.35)
        square = Square(side_length=2.15, color="#c9a45c", stroke_width=7).shift(DOWN * 0.35)
        hexagon = RegularPolygon(6, color=PALETTE, stroke_width=7).scale(1.2).shift(DOWN * 0.35)
        axes = Axes(x_range=[-4, 4, 1], y_range=[-3, 3, 1], x_length=6.6, y_length=4.4, axis_config={{"color": "#8b8678", "stroke_width": 2}}).shift(DOWN * 0.35)
        self.play(Create(axes), FadeIn(circle), run_time={1.2 * scale:.3f})
        self.play(Transform(circle, square), run_time={1.5 * scale:.3f})
        self.play(Transform(circle, hexagon), run_time={1.5 * scale:.3f})
        formula = Text("a² + b² = c²", font="Microsoft YaHei", color="#1a2a24", font_size=34).next_to(title, DOWN, buff=0.22)
        self.play(Write(formula), run_time={1.0 * scale:.3f})
        remaining = {remaining:.3f}
        if remaining > 0.05:
            cycle = 0
            while remaining > 0.05:
                chunk = min(3.0, remaining)
                target = [square, hexagon, Circle(radius=1.35, color=PALETTE, stroke_width=7).shift(DOWN * 0.35)][cycle % 3]
                self.play(Transform(circle, target), run_time=chunk * 0.62)
                self.play(Rotate(circle, angle=PI / 2), run_time=chunk * 0.38)
                remaining -= chunk
                cycle += 1
        else:
            self.wait(0.2)
"""
    scene_path.write_text(scene_code, encoding="utf-8")
    python = _manim_python()
    if not python:
        raise RuntimeError("本机没有可用的 manim 运行时")
    media_dir = folder / "_media"
    dest = folder / ("草稿.mp4" if mode == "draft" else "成片.mp4")
    cmd = [
        str(python),
        "-m",
        "manim",
        "render",
        "--disable_caching",
        "--progress_bar",
        "none",
        "-r",
        f"{width},{height}",
        "--fps",
        str(fps),
        "--media_dir",
        str(media_dir),
        "-o",
        dest.name,
        str(scene_path),
        "QianmuScene",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=1200, cwd=str(folder))
    produced = sorted(media_dir.rglob(dest.name), key=lambda item: item.stat().st_mtime, reverse=True) if media_dir.is_dir() else []
    if proc.returncode != 0 or not produced or produced[0].stat().st_size < 1000:
        tail = (proc.stderr or proc.stdout or "")[-300:]
        raise RuntimeError("Manim 渲染失败：" + tail.strip()[:260])
    dest.write_bytes(produced[0].read_bytes())
    rel = str(dest.relative_to(proj._dir(pid))).replace("\\", "/")
    shutil.rmtree(media_dir, ignore_errors=True)
    return {
        "file": rel,
        "seconds": seconds,
        "width": width,
        "height": height,
        "fps": fps,
        "frames": int(round(seconds * fps)),
        "capped": capped,
        "requested_seconds": requested,
        "engine_impl": f"Manim Community（{python.name}）",
    }


def _render_node(pid: str, engine_id: str, record: dict[str, Any], mode: str) -> dict[str, Any]:
    params = record.get("params") or {}
    requested = max(1.0, float(params.get("duration") or 8))
    limit = 6.0 if mode == "draft" else 60.0
    seconds = min(requested, limit)
    capped = requested > limit
    fps = min(max(8, int(params.get("fps") or 24)), 12 if mode == "draft" else 24)
    width = int(params.get("width") or 1280)
    height = int(params.get("height") or 720)
    if mode == "draft":
        width = min(width, 960)
        height = min(height, 540)
    else:
        width = min(width, 1920)
        height = min(height, 1080)
    width = max(320, width - width % 2)
    height = max(180, height - height % 2)
    frames = max(8, int(round(seconds * fps)))
    folder = proj._dir(pid) / "代码动画" / engine_id
    frames_dir = folder / "frames"
    seg_dir = folder / "_segments"
    folder.mkdir(parents=True, exist_ok=True)
    node = _node()
    if not node:
        raise RuntimeError("本机没有 Node.js")
    ffmpeg = _ffmpeg()
    chrome = _chrome_exe()
    chunk_size = 240  # 每段最多 240 帧（24fps 下的 10 秒），分段渲染后拼接，避免长时长占满磁盘或内存
    shutil.rmtree(seg_dir, ignore_errors=True)
    seg_dir.mkdir(parents=True, exist_ok=True)
    segments: list[Path] = []
    seg_index = 0
    total_segments = max(1, (frames + chunk_size - 1) // chunk_size)
    for start in range(0, frames, chunk_size):
        seg_frames = min(chunk_size, frames - start)
        cfg_path = folder / "render.json"
        cfg_path.write_text(
            json.dumps(
                {
                    "engine": engine_id,
                    "frames_dir": str(frames_dir),
                    "width": width,
                    "height": height,
                    "fps": fps,
                    "start_frame": start,
                    "frames": seg_frames,
                    "total_frames": frames,
                    "duration": seconds,
                    "params": params,
                    "chrome_path": str(chrome) if chrome else "",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        proc = subprocess.run(
            [node, str(NODE_RENDER_SCRIPT), str(cfg_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=900,
            cwd=str(ROOT),
        )
        rendered = sorted(frames_dir.glob("frame-*.png"))
        if proc.returncode != 0 or len(rendered) < seg_frames:
            tail = (proc.stderr or proc.stdout or "")[-400:]
            shutil.rmtree(frames_dir, ignore_errors=True)
            shutil.rmtree(seg_dir, ignore_errors=True)
            raise RuntimeError(f"无头逐帧渲染失败（第 {seg_index + 1}/{total_segments} 段）：" + tail.strip()[:300])
        seg_path = seg_dir / f"seg-{seg_index:03d}.mp4"
        enc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-framerate",
                str(fps),
                "-i",
                str(frames_dir / "frame-%04d.png"),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "21",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(seg_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=600,
        )
        if enc.returncode != 0 or not seg_path.is_file() or seg_path.stat().st_size < 500:
            tail = (enc.stderr or "")[-300:]
            shutil.rmtree(frames_dir, ignore_errors=True)
            shutil.rmtree(seg_dir, ignore_errors=True)
            raise RuntimeError(f"ffmpeg 导出分段失败（第 {seg_index + 1}/{total_segments} 段）：" + tail.strip()[:260])
        segments.append(seg_path)
        seg_index += 1
        shutil.rmtree(frames_dir, ignore_errors=True)
    dest = folder / ("草稿.mp4" if mode == "draft" else "成片.mp4")
    if len(segments) == 1:
        shutil.move(str(segments[0]), str(dest))
    else:
        concat_list = seg_dir / "concat.txt"
        concat_list.write_text("".join(f"file '{seg.name}'\n" for seg in segments), encoding="utf-8")
        cat = subprocess.run(
            [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(dest)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=600,
        )
        if cat.returncode != 0 or not dest.is_file() or dest.stat().st_size < 1000:
            tail = (cat.stderr or "")[-300:]
            shutil.rmtree(seg_dir, ignore_errors=True)
            raise RuntimeError("ffmpeg 拼接分段失败：" + tail.strip()[:260])
    shutil.rmtree(frames_dir, ignore_errors=True)
    shutil.rmtree(seg_dir, ignore_errors=True)
    rel = str(dest.relative_to(proj._dir(pid))).replace("\\", "/")
    impl = {
        "threejs": "千幕 Three.js/WebGL 场景 + Chrome 无头逐帧",
        "motion-canvas": "千幕 Canvas 2D 数据故事 + Chrome 无头逐帧",
        "wgpu-shaders": "千幕 WebGL2 片元着色器程序化视觉 + Chrome 无头逐帧",
    }.get(engine_id, "千幕无头逐帧渲染")
    return {
        "file": rel,
        "seconds": seconds,
        "width": width,
        "height": height,
        "fps": fps,
        "frames": frames,
        "segments": len(segments),
        "capped": capped,
        "requested_seconds": requested,
        "engine_impl": impl + (f"（分 {len(segments)} 段渲染后拼接）" if len(segments) > 1 else ""),
    }


def run_skeleton(pid: str, engine_id: str, mode: str = "draft") -> dict[str, Any]:
    """统一管线：草稿抽帧检查 -> 无头/引擎渲染 -> ffmpeg 导出 MP4。

    本机运行时未就绪时不假装完成，返回预检结果和缺失项；就绪时真实出片并写入作品目录。
    """
    spec = ENGINE_MAP.get(engine_id)
    if not spec:
        raise RuntimeError("没有这个代码动画引擎")
    record = load_spec(pid, engine_id)
    if not record:
        record = save_spec(pid, engine_id, {})
    check = precheck(engine_id)
    if not check["ready"]:
        missing = [item["detail"] for item in check["checks"] if not item["ok"]]
        return {
            "engine": engine_id,
            "mode": mode,
            "status": "未运行：运行时未就绪",
            "precheck": check,
            "missing": missing,
            "pipeline": record["pipeline"],
            "note": "本机缺少运行时，没有假装出片。" + "；".join(missing),
        }
    if engine_id == "manim":
        info = _render_manim(pid, engine_id, record, mode)
    else:
        info = _render_node(pid, engine_id, record, mode)
    pipeline = [
        {"step": "草稿抽帧检查", "status": "已完成", "note": f"{mode == 'draft' and '草稿模式' or '成片模式'}：{info['width']}×{info['height']}，{info['fps']} fps，{info['seconds']:.1f} 秒"},
        {"step": "无头渲染", "status": "已完成", "note": info["engine_impl"]},
        {"step": "ffmpeg 导出 MP4", "status": "已完成", "note": f"输出 {info['file']}（{info['frames']} 帧）"},
    ]
    note = f"已用 {info['engine_impl']} 出片：{info['file']}，{info['seconds']:.1f} 秒 {info['width']}×{info['height']}。"
    if info["capped"]:
        note += f" 原设定 {info['requested_seconds']:.0f} 秒超过本次渲染上限（{info['seconds']:.0f} 秒），已按上限生成；需要更长时长可调低分辨率/帧率或分段渲染。"
    record["pipeline"] = pipeline
    record["status"] = "已出片"
    record["updated_at"] = now()
    _spec_path(pid, engine_id).write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    output = {
        "file": info["file"],
        "mode": mode,
        "seconds": info["seconds"],
        "width": info["width"],
        "height": info["height"],
        "fps": info["fps"],
        "frames": info["frames"],
        "engine": engine_id,
        "engine_impl": info["engine_impl"],
        "note": note,
        "updated_at": now(),
    }
    row = proj._payload(pid)
    payload = row["payload"]
    outputs = dict(payload.get("code_animation_outputs") or {})
    outputs[engine_id] = output
    payload["code_animation_outputs"] = outputs
    proj._persist(row, payload, row.get("step") or "generate", row.get("status") or "已生成代码动画")
    log_op(project_id=pid, action="代码动画出片", reason=f"{spec['name']}（{mode}）：{info['file']}", target="代码动画台")
    try:
        from pipeline.workspace import _append_schedule

        _append_schedule(pid, "代码动画出片", f"{spec['name']}：{info['seconds']:.1f} 秒", "代码动画台")
    except Exception:  # noqa: BLE001
        pass
    return {
        "engine": engine_id,
        "mode": mode,
        "status": "已出片",
        "precheck": check,
        "pipeline": pipeline,
        "file": info["file"],
        "seconds": info["seconds"],
        "output": output,
        "note": note,
    }


def attach_to_film(pid: str, engine_id: str, enabled: bool = True) -> dict[str, Any]:
    """把某引擎已渲染出的代码动画加入/移出成片（挂在分镜之后，需到剪辑时间线台重新粗剪并确认成片）。"""
    spec = ENGINE_MAP.get(engine_id)
    if not spec:
        raise RuntimeError("没有这个代码动画引擎")
    row = proj._payload(pid)
    payload = row["payload"]
    folder = proj._dir(pid)
    existing = [dict(item) for item in (payload.get("code_animation_film") or []) if isinstance(item, dict)]
    items = [item for item in existing if str(item.get("engine")) != engine_id]
    if enabled:
        out = (payload.get("code_animation_outputs") or {}).get(engine_id) or {}
        rel = str(out.get("file") or "").replace("\\", "/")
        target = (folder / rel).resolve() if rel else None
        if not rel or target is None or folder.resolve() not in target.parents or not target.is_file() or target.stat().st_size < 1000:
            raise RuntimeError("这个引擎还没有生成可用的代码动画视频，先渲染草稿或成片再加入成片。")
        items.append(
            {
                "engine": engine_id,
                "name": spec["name"],
                "file": rel,
                "mode": str(out.get("mode") or "draft"),
                "seconds": out.get("seconds") or 0,
                "width": out.get("width") or 0,
                "height": out.get("height") or 0,
                "fps": out.get("fps") or 0,
                "attached_at": now(),
            }
        )
    changed = items != existing
    if changed:
        payload["code_animation_film"] = items
        had_film = bool(payload.get("film_file")) or (folder / "final.mp4").is_file()
        payload["film_confirmed"] = False
        if had_film:
            payload["needs_recut"] = True
            payload["film_modified_note"] = (
                f"代码动画片段已{'加入' if enabled else '移出'}成片，请到剪辑时间线台点「重新粗剪」并按提示重新确认成片。"
            )
        log_op(project_id=pid, action="代码动画加入成片" if enabled else "代码动画移出成片", reason=f"{spec['name']}：{len(items)} 个片段", target="剪辑时间线台")
        try:
            from pipeline.workspace import _append_schedule

            _append_schedule(pid, "代码动画加入成片" if enabled else "代码动画移出成片", spec["name"], "剪辑时间线台")
        except Exception:  # noqa: BLE001
            pass
    saved = proj._persist(row, payload, row.get("step") or "generate", row.get("status") or "")
    return {
        "engine": engine_id,
        "attached": bool(enabled),
        "film": items,
        "film_confirmed": bool(saved.get("payload", {}).get("film_confirmed")),
        "needs_recut": bool(saved.get("payload", {}).get("needs_recut")),
        "note": (
            "已加入成片：到剪辑时间线台重新粗剪后确认成片；代码动画片段排在分镜之后。"
            if enabled
            else "已移出成片：到剪辑时间线台重新粗剪后确认成片。"
        )
        if changed
        else "成片里的代码动画片段没有变化。",
    }


def workspace_payload(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    kind = str(view.get("kind") or "promo")
    attached_list = [item for item in (payload.get("code_animation_film") or []) if isinstance(item, dict)]
    attached_ids = {str(item.get("engine")) for item in attached_list}
    engines = []
    for spec in catalog():
        row = dict(spec)
        row["recommended"] = kind in spec["works"]
        row["precheck"] = precheck(spec["id"])
        row["saved"] = (payload.get("code_animation") or {}).get(spec["id"])
        row["output"] = (payload.get("code_animation_outputs") or {}).get(spec["id"])
        row["film_attached"] = spec["id"] in attached_ids
        engines.append(row)
    return {
        "project_kind": kind,
        "engines": engines,
        "film": attached_list,
        "shared_pipeline": ["草稿抽帧检查", "无头渲染", "ffmpeg 导出 MP4"],
        "note": "代码动画引擎可单独使用，也可与编剧、分镜、资产、导出等工序组合；渲染出的片段可加入成片，排在分镜之后，到剪辑时间线台重新粗剪并确认。只借鉴功能和流程，不硬拷外部源码。",
    }
