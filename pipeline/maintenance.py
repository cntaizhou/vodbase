"""本机缓存与临时文件统计、清理（只清可再生的临时目录，不碰模型、权重、数据库和作品）。"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from app.db import log_op, now
from app.paths import ROOT

# 可以安全清理的目录（相对开发目录）。模型权重、venv、数据库、作品、输出和归档安装包不在这里。
CLEAN_TARGETS: list[tuple[str, str, str]] = [
    ("runtime/tmp", "运行临时文件（预览、测试中间产物）", "runtime/tmp"),
    ("runtime/pip-cache", "pip 下载缓存", "runtime/pip-cache"),
    ("runtime/npm-cache", "npm 下载缓存", "runtime/npm-cache"),
    ("runtime/hf-smoke", "HuggingFace 连通性测试残留", "runtime/hf-smoke"),
    ("runtime/hf-wire", "HuggingFace 测试残留", "runtime/hf-wire"),
    ("runtime/render-smoke", "渲染冒烟测试残留", "runtime/render-smoke"),
    ("runtime/recheck-0c69", "验收复查残留", "runtime/recheck-0c69"),
    ("runtime/recheck-preview", "预览复查残留", "runtime/recheck-preview"),
    ("runtime/phase1-text", "第一期文本测试残留", "runtime/phase1-text"),
    ("runtime/text-smoke", "文本接口测试残留", "runtime/text-smoke"),
    ("runtime/preview-check", "预览测试残留", "runtime/preview-check"),
    ("runtime/ace-step/parts", "ACE-Step 安装包分片（解压后可清）", "runtime/ace-step/parts"),
]


def _dir_size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    if not path.is_dir():
        return 0
    total = 0
    for item in path.rglob("*"):
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:
            continue
    return total


def cache_status() -> dict[str, Any]:
    items = []
    total = 0
    for key, label, rel in CLEAN_TARGETS:
        path = ROOT / rel
        size = _dir_size(path)
        total += size
        items.append({"id": key, "label": label, "path": rel, "bytes": size, "exists": path.exists()})
    # 几个体积大但不自动删的目录，只展示提醒用户按需处理
    keep = []
    for rel, label in [
        ("runtime/wheels", "离线 wheel 安装包（重装依赖时有用）"),
        ("runtime/ace-step/ACE-Step-1.5.7z", "ACE-Step 便携安装包压缩档（已有解压目录时可手动删）"),
        ("runtime/modelscope", "ModelScope 下载缓存"),
    ]:
        path = ROOT / rel
        keep.append({"path": rel, "label": label, "bytes": _dir_size(path), "exists": path.exists()})
    return {"items": items, "total_bytes": total, "keep": keep, "updated_at": now()}


def cleanup_cache() -> dict[str, Any]:
    freed = 0
    removed: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for key, label, rel in CLEAN_TARGETS:
        path = ROOT / rel
        if not path.exists():
            continue
        size = _dir_size(path)
        try:
            if path.is_dir():
                for child in list(path.iterdir()):
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink(missing_ok=True)
            else:
                path.unlink(missing_ok=True)
            freed += size
            removed.append({"id": key, "label": label, "path": rel, "bytes": size})
        except Exception as exc:  # noqa: BLE001
            skipped.append({"id": key, "path": rel, "reason": str(exc)[:120]})
    log_op(action="清理本机缓存", reason=f"清理 {len(removed)} 项，释放 {round(freed / 1024 / 1024, 1)} MB", target="设置")
    return {
        "ok": True,
        "freed_bytes": freed,
        "removed": removed,
        "skipped": skipped,
        "status": cache_status(),
        "note": f"已清理 {len(removed)} 项，释放 {round(freed / 1024 / 1024, 1)} MB；模型权重、数据库、作品和输出都没有动。",
    }
