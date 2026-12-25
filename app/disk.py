from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from app.paths import BACKUPS, CONFIG, OUTPUTS, PROJECTS, ROOT, RUNTIME, WATERMARKS

MIN_FREE_BYTES = 1_000_000_000
PROTECTED_ROOTS = (PROJECTS, OUTPUTS, CONFIG, WATERMARKS, BACKUPS, ROOT / "library", ROOT / "data")
TEMP_DIRS = (
    RUNTIME / "tmp",
    RUNTIME / "pip-cache",
    RUNTIME / "npm-cache",
)


def disk_free_bytes() -> int:
    return int(shutil.disk_usage(ROOT).free)


def disk_status() -> dict[str, Any]:
    free = disk_free_bytes()
    enough = free >= MIN_FREE_BYTES
    return {
        "free_bytes": free,
        "free_mb": free // (1024 * 1024),
        "enough": enough,
        "need_mb": MIN_FREE_BYTES // (1024 * 1024),
        "suggest": "可以清理开发目录里的临时文件和缓存，例如 runtime/tmp、runtime/pip-cache、runtime/npm-cache。不要删除作品、素材、成片、配置和密钥。",
    }


def space_message(stage: str) -> str:
    info = disk_status()
    return (
        f"{stage}开始前检查到开发目录所在磁盘剩余空间不够。"
        f"现在还剩 {info['free_mb']} MB，大约需要 {info['need_mb']} MB。"
        f"{info['suggest']}"
    )


def require_space(stage: str) -> None:
    if disk_free_bytes() < MIN_FREE_BYTES:
        raise RuntimeError(space_message(stage))


def guard_3d_generation() -> None:
    require_space("3D 生成")


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return path.resolve() == root.resolve()


def _protected(path: Path) -> bool:
    resolved = path.resolve()
    if resolved == ROOT.resolve():
        return True
    for root in PROTECTED_ROOTS:
        if root.exists() and (_inside(resolved, root) or resolved == root.resolve()):
            return True
    name = resolved.name.lower()
    if name.endswith(".local.json") or name in {"models.local.json", "agent.local.json", "settings.local.json"}:
        return True
    return False


def cleanup_temp() -> dict[str, Any]:
    removed: list[str] = []
    skipped: list[str] = []
    freed = 0
    for folder in TEMP_DIRS:
        if not folder.exists():
            continue
        if _protected(folder):
            skipped.append(str(folder.relative_to(ROOT)).replace("\\", "/"))
            continue
        for path in sorted(folder.rglob("*"), reverse=True):
            if _protected(path):
                skipped.append(str(path.relative_to(ROOT)).replace("\\", "/"))
                continue
            try:
                if path.is_file() or path.is_symlink():
                    size = path.stat().st_size if path.exists() else 0
                    path.unlink(missing_ok=True)
                    freed += size
                    removed.append(str(path.relative_to(ROOT)).replace("\\", "/"))
                elif path.is_dir():
                    path.rmdir()
            except OSError:
                skipped.append(str(path.relative_to(ROOT)).replace("\\", "/"))
        folder.mkdir(parents=True, exist_ok=True)
    return {
        "ok": True,
        "removed": len(removed),
        "skipped": len(skipped),
        "freed_mb": freed // (1024 * 1024),
        "note": "只清理了临时文件和缓存。作品、素材、成片、配置和密钥都还在。",
        "disk": disk_status(),
    }
