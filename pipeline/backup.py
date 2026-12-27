from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

from app.db import now
from app.paths import BACKUPS, CONFIG, DATA, OUTPUTS, PROJECTS, ROOT, RUNTIME, WATERMARKS, ensure_dirs

# 备份内容：作品、数据库和业务数据、水印、库文件、模板和预设、非密钥设置。
# 密钥文件 config/models.local.json 和 config/agent.local.json 不读取、不打包、也不覆盖。
INCLUDE_DIRS = ("projects", "data", "watermarks", "library", "templates", "presets", "trash")
INCLUDE_FILES = ("config/settings.local.json",)
SENSITIVE_FILES = ("config/models.local.json", "config/agent.local.json")
# 快速备份跳过的中间产物目录（分镜逐镜中间文件、历史版本、逐帧渲染缓存），保留成片、剧本、数据库、配音、资产和设置
QUICK_SKIP_PARTS = {"shots", "versions", "frames", "_segments", "_media"}
BACKUP_REQUIRED = ("backup-manifest.json", "data/qianmu.sqlite")


def _ensure() -> None:
    ensure_dirs()
    BACKUPS.mkdir(parents=True, exist_ok=True)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        if os.name == "nt":
            proc = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=10,
            )
            return str(pid) in (proc.stdout or "")
        os.kill(pid, 0)
        return True
    except Exception:  # noqa: BLE001
        return False


def _server_pid() -> int:
    pid_file = RUNTIME / "qianmu.pid"
    if not pid_file.is_file():
        return 0
    try:
        return int(pid_file.read_text(encoding="utf-8").strip())
    except Exception:  # noqa: BLE001
        return 0


def _own_pid() -> int:
    return os.getpid()


def service_running() -> bool:
    pid = _server_pid()
    return bool(pid and _pid_alive(pid))


def _stop_casdoor() -> dict[str, Any]:
    """备份、恢复、停服前一起关掉 Casdoor，保证 data/casdoor.db 的 SQLite WAL 落盘一致。"""
    try:
        from pipeline import casdoor

        if not casdoor.is_running():
            return {"stopped": False, "running": False}
        return casdoor.stop_daemon()
    except Exception as exc:  # noqa: BLE001
        return {"stopped": False, "error": str(exc)[:160]}


def stop_service() -> dict[str, Any]:
    """备份或恢复前关闭本机千幕服务（连同本机 Casdoor 账号服务）。"""
    casdoor_info = _stop_casdoor()
    pid = _server_pid()
    if not pid or not _pid_alive(pid) or pid == _own_pid():
        note = "服务没有在运行，或备份由当前服务外的进程执行。"
        if casdoor_info.get("stopped"):
            note += "Casdoor 账号服务已同时关闭。"
        return {"stopped": False, "pid": pid, "casdoor": casdoor_info, "note": note}
    try:
        if os.name == "nt":
            # 只结束服务进程本身，不结束进程树：延迟执行的备份/恢复/重启助手是它的子进程，
            # 用 /T 会把助手自己一起杀掉，导致停服后无法继续打包或重启。
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=20)
        else:
            os.kill(pid, 15)
    except Exception as exc:  # noqa: BLE001
        return {"stopped": False, "pid": pid, "casdoor": casdoor_info, "note": f"关闭服务失败：{exc}"}
    for _ in range(40):
        if not _pid_alive(pid):
            break
        time.sleep(0.25)
    return {"stopped": True, "pid": pid, "casdoor": casdoor_info, "note": "已关闭相关服务（含 Casdoor 账号服务）。"}


def start_service() -> dict[str, Any]:
    """备份或恢复完成后重新启动本机千幕服务。"""
    if service_running():
        return {"started": False, "note": "服务已经在运行。"}
    python = ROOT / ".venv" / "Scripts" / "python.exe"
    if not python.exists():
        python = Path(sys.executable)
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["QIANMU_ROOT"] = str(ROOT) + os.sep
    RUNTIME.mkdir(parents=True, exist_ok=True)
    out = (RUNTIME / "qianmu-server.log").open("a", encoding="utf-8")
    err = (RUNTIME / "qianmu-server.err.log").open("a", encoding="utf-8")
    kwargs: dict[str, Any] = {"cwd": str(ROOT), "env": env, "stdout": out, "stderr": err}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
    subprocess.Popen([str(python), "-m", "app.server"], **kwargs)
    time.sleep(2.0)
    return {"started": True, "note": "已重新启动本机服务。"}


def _add_path(archive: zipfile.ZipFile, path: Path, skip_parts: set[str] | None = None) -> None:
    if path.is_file():
        archive.write(path, str(path.relative_to(ROOT)).replace("\\", "/"))
        return
    if not path.is_dir():
        return
    skip = skip_parts or set()
    for item in sorted(path.rglob("*")):
        if not item.is_file():
            continue
        rel_path = item.relative_to(ROOT)
        if skip and any(part in skip for part in rel_path.parts):
            continue
        rel = str(rel_path).replace("\\", "/")
        if any(rel == sensitive or rel.endswith("/" + sensitive) for sensitive in SENSITIVE_FILES):
            continue
        archive.write(item, rel)


def create_backup(note: str = "", restart: bool = True, delay: float = 0.0, pre: str = "", mode: str = "full") -> dict[str, Any]:
    _ensure()
    mode = "quick" if str(mode or "").strip().lower() == "quick" else "full"
    if delay > 0:
        # 由接口调用时用独立进程延迟执行，避免关闭当前服务时中断请求。
        extra = ["--note", note, "--mode", mode, "--delay", str(delay)] + (["--restart"] if restart else [])
        _spawn_helper("create", extra=extra)
        label = "快速备份（不含分镜中间文件和历史版本）" if mode == "quick" else "一键完整备份"
        return {"scheduled": True, "mode": mode, "note": f"已开始{label}：先关闭本机服务，再打包，完成后自动重启。"}
    if pre == "1":
        return _create_now(note=note, restart=False, kind="pre-restore", stop=False)
    was_running = service_running()
    stop_info = stop_service() if was_running else {"stopped": False}
    result = _create_now(note=note, restart=False, kind="backup", stop=False, stop_info=stop_info)
    if was_running and restart:
        result["restart"] = start_service()
    return result


def _create_now(
    note: str = "",
    restart: bool = False,
    kind: str = "backup",
    stop: bool = True,
    stop_info: dict[str, Any] | None = None,
    mode: str = "full",
) -> dict[str, Any]:
    _ensure()
    mode = "quick" if str(mode or "").strip().lower() == "quick" else "full"
    skip_parts = QUICK_SKIP_PARTS if mode == "quick" and kind != "pre-restore" else None
    was_running = False
    if stop:
        was_running = service_running()
        stop_info = stop_service() if was_running else {"stopped": False}
    stamp = now().replace("-", "").replace(":", "").replace(" ", "-")
    prefix = "qianmu-prerestore" if kind == "pre-restore" else ("qianmu-quick" if mode == "quick" else "qianmu-backup")
    name = f"{prefix}-{stamp}.zip"
    target = BACKUPS / name
    counter = 1
    while target.exists():
        name = f"{prefix}-{stamp}-{counter}.zip"
        target = BACKUPS / name
        counter += 1
    included: list[str] = []
    skipped_sensitive: list[str] = []
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for folder_name in INCLUDE_DIRS:
            path = ROOT / folder_name
            if path.exists():
                before = len(archive.namelist())
                _add_path(archive, path, skip_parts=skip_parts)
                if len(archive.namelist()) > before:
                    included.append(folder_name)
        for rel in INCLUDE_FILES:
            path = ROOT / rel
            if path.is_file():
                archive.write(path, rel)
                included.append(rel)
        for rel in SENSITIVE_FILES:
            if (ROOT / rel).exists():
                skipped_sensitive.append(rel)
        manifest = {
            "format": 1,
            "kind": kind,
            "mode": mode,
            "created_at": now(),
            "note": note,
            "included": included,
            "skipped_sensitive": skipped_sensitive,
            "skipped_parts": sorted(skip_parts) if skip_parts else [],
            "excluded_note": "密钥文件不读取、不打包；恢复时也不会覆盖现有密钥文件。",
            "quick_note": "快速备份不含分镜中间文件（shots）、历史版本（versions）和逐帧渲染缓存；完整备份请选「完整备份」。" if mode == "quick" and kind != "pre-restore" else "",
        }
        archive.writestr("backup-manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    result: dict[str, Any] = {
        "ok": True,
        "name": name,
        "path": str(target.relative_to(ROOT)).replace("\\", "/"),
        "bytes": target.stat().st_size,
        "included": included,
        "skipped_sensitive": skipped_sensitive,
        "stop": stop_info or {"stopped": False},
        "mode": mode,
        "note": (
            "快速备份已包含作品成片与稿件、数据库（千幕 data/qianmu.sqlite 与 Casdoor data/casdoor.db）、水印、库文件、模板和预设、非密钥设置；不含分镜中间文件 shots 与历史版本 versions。密钥文件没有读取或写入。"
            if mode == "quick" and kind != "pre-restore"
            else "备份包括作品、数据库（千幕 data/qianmu.sqlite 与 Casdoor data/casdoor.db）和业务数据、水印、库文件、模板和预设、非密钥设置。密钥文件没有读取或写入。"
        ),
    }
    if stop and was_running and restart:
        result["restart"] = start_service()
    return result


def _spawn_helper(action: str, extra: list[str], delay: float = 1.5) -> None:
    python = ROOT / ".venv" / "Scripts" / "python.exe"
    if not python.exists():
        python = Path(sys.executable)
    args = [str(python), "-m", "pipeline.backup", action, "--delay", str(delay), *extra]
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["QIANMU_ROOT"] = str(ROOT) + os.sep
    kwargs: dict[str, Any] = {"cwd": str(ROOT), "env": env}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
    log = (RUNTIME / "backup-helper.log").open("a", encoding="utf-8")
    kwargs["stdout"] = log
    kwargs["stderr"] = log
    subprocess.Popen(args, **kwargs)


def list_backups() -> list[dict[str, Any]]:
    _ensure()
    result: list[dict[str, Any]] = []
    for path in sorted(BACKUPS.glob("*.zip"), key=lambda item: item.stat().st_mtime, reverse=True):
        manifest: dict[str, Any] = {}
        try:
            with zipfile.ZipFile(path) as archive:
                if "backup-manifest.json" in archive.namelist():
                    manifest = json.loads(archive.read("backup-manifest.json").decode("utf-8"))
        except Exception:  # noqa: BLE001
            manifest = {}
        result.append(
            {
                "name": path.name,
                "bytes": path.stat().st_size,
                "created_at": manifest.get("created_at") or "",
                "note": manifest.get("note") or "",
                "kind": manifest.get("kind") or "backup",
                "mode": manifest.get("mode") or "full",
                "included": manifest.get("included") or [],
            }
        )
    return result


def verify_backup(name: str) -> dict[str, Any]:
    """验证备份包：检查 zip CRC、清单、必需文件和条目可读，不覆盖任何现有文件。"""
    target = _resolve_backup(name)
    errors: list[str] = []
    manifest: dict[str, Any] = {}
    total_bytes = 0
    entries = 0
    with zipfile.ZipFile(target) as archive:
        names = archive.namelist()
        entries = len([item for item in names if not item.endswith("/")])
        if "backup-manifest.json" in names:
            try:
                manifest = json.loads(archive.read("backup-manifest.json").decode("utf-8"))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"清单读不出来：{exc}")
        for required in BACKUP_REQUIRED:
            if required not in names:
                errors.append(f"缺少 {required}")
        bad = ""
        try:
            bad = archive.testzip() or ""
        except Exception as exc:  # noqa: BLE001
            errors.append(f"压缩包校验失败：{str(exc)[:120]}")
        if bad:
            errors.append(f"压缩包内文件损坏：{bad}")
        for info in archive.infolist():
            if info.is_dir():
                continue
            total_bytes += info.file_size
    ok = not errors
    return {
        "ok": ok,
        "name": target.name,
        "bytes": target.stat().st_size,
        "entries": entries,
        "uncompressed_bytes": total_bytes,
        "mode": manifest.get("mode") or "full",
        "kind": manifest.get("kind") or "backup",
        "created_at": manifest.get("created_at") or "",
        "errors": errors,
        "note": "备份包已通过完整性校验（不是恢复，不会覆盖现有文件）；可以正常用于恢复。" if ok else "备份包校验没有通过：" + "；".join(errors),
    }


def _resolve_backup(name: str) -> Path:
    text = str(name or "").strip()
    if not text:
        raise RuntimeError("请指定要恢复的备份文件")
    candidate = (BACKUPS / Path(text).name)
    if candidate.is_file():
        return candidate
    matches = sorted(BACKUPS.glob(f"{text}*.zip"))
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise RuntimeError("有多份备份匹配这个名字，请写完整文件名")
    raise RuntimeError("没有找到这份备份")


def restore_backup(name: str, restart: bool = True, delay: float = 0.0) -> dict[str, Any]:
    _ensure()
    target = _resolve_backup(name)
    if delay > 0:
        _spawn_helper("restore", [target.name, "--delay", str(delay), "--restart"] if restart else [target.name, "--delay", str(delay)])
        return {"scheduled": True, "name": target.name, "note": "已开始从备份恢复：先关闭本机服务，恢复现有作品和配置，完成后自动重启。"}
    with zipfile.ZipFile(target) as archive:
        names = archive.namelist()
        if "backup-manifest.json" not in names:
            raise RuntimeError("这份压缩包不是千幕备份，没有恢复")
        manifest = json.loads(archive.read("backup-manifest.json").decode("utf-8"))
    was_running = service_running()
    stop_info = stop_service() if was_running else {"stopped": False}
    # 恢复前把当前状态再备份一份，便于回退
    safety = create_backup(note=f"恢复 {target.name} 前的当前状态", restart=False, pre="1")
    # 只替换备份里带的目录和文件；不碰密钥文件。
    for folder_name in INCLUDE_DIRS:
        if folder_name not in (manifest.get("included") or []):
            continue
        path = ROOT / folder_name
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        elif path.is_file():
            path.unlink(missing_ok=True)
    restored_roots = {folder for folder in INCLUDE_DIRS}
    with zipfile.ZipFile(target) as archive:
        for member in names:
            if member == "backup-manifest.json" or member.endswith("/"):
                continue
            top = member.split("/", 1)[0]
            if top not in restored_roots and member not in INCLUDE_FILES:
                continue
            if member in SENSITIVE_FILES:
                continue
            dest = (ROOT / member).resolve()
            if ROOT.resolve() not in dest.parents:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, dest.open("wb") as out:
                shutil.copyfileobj(source, out)
    result: dict[str, Any] = {
        "ok": True,
        "restored": target.name,
        "safety_backup": safety.get("name") or "",
        "stop": stop_info,
        "skipped_sensitive": list(SENSITIVE_FILES),
        "note": "已从备份恢复作品、数据库、水印、库文件和设置。密钥文件没有被覆盖。",
    }
    if was_running and restart:
        result["restart"] = start_service()
    return result


def _helper_create(note: str, restart: bool, mode: str = "full") -> dict[str, Any]:
    was_running = service_running()
    stop_info = stop_service() if was_running else {"stopped": False}
    result = _create_now(note=note, restart=False, kind="backup", stop=False, stop_info=stop_info, mode=mode)
    if was_running and restart:
        result["restart"] = start_service()
    return result


def _log_helper(payload: dict[str, Any]) -> None:
    try:
        RUNTIME.mkdir(parents=True, exist_ok=True)
        with (RUNTIME / "backup-helper.log").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"time": now(), **payload}, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pipeline.backup")
    sub = parser.add_subparsers(dest="cmd")
    create = sub.add_parser("create")
    create.add_argument("--note", default="")
    create.add_argument("--mode", choices=["full", "quick"], default="full")
    create.add_argument("--restart", action="store_true")
    create.add_argument("--delay", type=float, default=0.0)
    verify = sub.add_parser("verify")
    verify.add_argument("name")
    restore = sub.add_parser("restore")
    restore.add_argument("name")
    restore.add_argument("--restart", action="store_true")
    restore.add_argument("--delay", type=float, default=0.0)
    sub.add_parser("stop").add_argument("--delay", type=float, default=0.0)
    sub.add_parser("restart").add_argument("--delay", type=float, default=0.0)
    args = parser.parse_args(argv)
    if args.delay > 0:
        time.sleep(args.delay)
    try:
        if args.cmd == "create":
            result = create_backup(note=args.note, restart=args.restart, mode=args.mode) if args.delay <= 0 else _helper_create(args.note, args.restart, args.mode)
        elif args.cmd == "verify":
            result = verify_backup(args.name)
        elif args.cmd == "restore":
            result = restore_backup(args.name, restart=args.restart, delay=0.0)
        elif args.cmd == "stop":
            result = {"ok": True, **stop_service(), "note": "本机服务已停止。需要时重新运行 start.bat。"}
        elif args.cmd == "restart":
            stopped = stop_service()
            started = start_service()
            result = {"ok": True, "stop": stopped, "restart": started, "note": "本机服务已重启。"}
        else:
            result = {"ok": False, "error": "未知命令"}
        _log_helper(result)
        sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
        return 0
    except Exception as exc:  # noqa: BLE001
        _log_helper({"ok": False, "error": str(exc)})
        sys.stderr.write(str(exc) + "\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
