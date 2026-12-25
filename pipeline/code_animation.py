from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from app.db import log_op, now
from app.paths import ROOT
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
        "runtime_hint": "需要 Node 22+ 和 motion-canvas 渲染器；本机未安装时只登记方案不假装出片。",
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
        "runtime_hint": "需要 Node 22+、three 和无头浏览器渲染；本机未安装时只登记方案不假装出片。",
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
        "runtime_hint": "需要 Python 环境和 manim 模块；本机未安装时只登记方案不假装出片。",
        "params": {
            "topic": {"label": "科普主题", "type": "text", "default": "勾股定理"},
            "duration": {"label": "时长（秒）", "type": "number", "default": 60},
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
        "runtime_hint": "需要 WebGPU 可用环境和无头浏览器；本机无可用 GPU 渲染器时只登记方案不假装出片。",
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


def precheck(engine_id: str) -> dict[str, Any]:
    spec = ENGINE_MAP.get(engine_id)
    if not spec:
        raise RuntimeError("没有这个代码动画引擎")
    checks: list[dict[str, Any]] = []
    runtime = spec["runtime"]
    if runtime == "python":
        python_ok = shutil.which("python") is not None or sys.executable != ""
        checks.append({"name": "Python", "ok": python_ok, "detail": "本机 Python 可用" if python_ok else "没有找到 Python"})
        manim_ok = _has_module("manim")
        checks.append({"name": "manim 模块", "ok": manim_ok, "detail": "已安装 manim" if manim_ok else "未安装 manim（架构已登记，不假装出片）"})
        ready = python_ok and manim_ok
    elif runtime == "node-and-gpu":
        node_ok = shutil.which("node") is not None
        checks.append({"name": "Node.js", "ok": node_ok, "detail": "本机 Node 可用" if node_ok else "没有找到 Node.js"})
        pkg = _node_has("wgpu") or _node_has("@webgpu/types")
        checks.append({"name": "WebGPU 着色器运行时", "ok": pkg, "detail": "已登记 wgpu 运行时" if pkg else "未安装 wgpu 运行时和可用无头 GPU 渲染环境"})
        ready = node_ok and pkg
    else:
        node_ok = shutil.which("node") is not None
        checks.append({"name": "Node.js", "ok": node_ok, "detail": "本机 Node 可用" if node_ok else "没有找到 Node.js"})
        pkg_name = "three" if engine_id == "threejs" else "@motion-canvas/core"
        pkg = _node_has(pkg_name)
        checks.append({"name": f"{pkg_name} 运行时", "ok": pkg, "detail": f"已安装 {pkg_name}" if pkg else f"未安装 {pkg_name}（架构已登记，不假装出片）"})
        ready = node_ok and pkg
    headless = _node_has("playwright") or _node_has("puppeteer") or _node_has("@playwright/test")
    checks.append({"name": "无头渲染环境", "ok": headless, "detail": "已发现无头浏览器依赖" if headless else "未发现无头浏览器依赖，渲染前需要安装"})
    return {
        "engine": engine_id,
        "ready": bool(ready),
        "checks": checks,
        "hint": spec["runtime_hint"],
        "note": "预检通过只表示本机运行时可用；真正出片仍需接通该引擎的渲染器。",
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


def run_skeleton(pid: str, engine_id: str, mode: str = "draft") -> dict[str, Any]:
    """统一管线骨架：草稿抽帧检查 -> 无头渲染 -> ffmpeg 导出 MP4。

    本机没有对应渲染器时不假装完成，返回预检结果和缺失项。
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
            "note": "渲染管线骨架已接通：先做草稿抽帧检查，再走无头渲染，最后用 ffmpeg 导出 MP4。本机缺少运行时，没有假装出片。",
        }
    return {
        "engine": engine_id,
        "mode": mode,
        "status": "预检通过，渲染器尚未接入",
        "precheck": check,
        "pipeline": record["pipeline"],
        "note": "预检通过。渲染管线骨架已就位，但对应引擎的具体无头渲染命令需要后续接入，没有假装已经出片。",
    }


def workspace_payload(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    kind = str(view.get("kind") or "promo")
    engines = []
    for spec in catalog():
        row = dict(spec)
        row["recommended"] = kind in spec["works"]
        row["precheck"] = precheck(spec["id"])
        row["saved"] = (payload.get("code_animation") or {}).get(spec["id"])
        engines.append(row)
    return {
        "project_kind": kind,
        "engines": engines,
        "shared_pipeline": ["草稿抽帧检查", "无头渲染", "ffmpeg 导出 MP4"],
        "note": "代码动画引擎可单独使用，也可与编剧、分镜、资产、导出等工序组合。只借鉴功能和流程，不硬拷外部源码。",
    }
