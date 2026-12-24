from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from app.paths import ROOT
from pipeline.assemble import media_duration
from pipeline.subtitles import write_srt

SEC = 1_000_000
AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv"}
INVALID_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
JIANYING_PROCESSES = ("JianyingPro.exe", "CapCut.exe")
NOTE_WATERMARK = "剪映草稿默认不烧水印。给客户的样片仍按千幕水印规则处理。"
NOTE_OPTIONAL = "剪映草稿是可选交付，不代替现有成片导出。"


def seconds_to_us(value: float) -> int:
    return int(round(float(value) * SEC))


def shot_timeranges(durations: list[float]) -> list[tuple[int, int]]:
    """相邻片段各自换算成微秒再相减，避免缝隙或重叠。"""
    ranges: list[tuple[int, int]] = []
    cursor = 0.0
    start_us = 0
    for duration in durations:
        cursor += float(duration)
        end_us = seconds_to_us(cursor)
        ranges.append((start_us, max(1, end_us - start_us)))
        start_us = end_us
    return ranges


def safe_draft_name(name: str, fallback: str) -> str:
    text = INVALID_NAME.sub("_", (name or "").strip()).strip(" .")
    text = re.sub(r"_+", "_", text)
    if not text:
        text = fallback
    if text.upper() in RESERVED_NAMES:
        text = f"{text}_draft"
    return text[:80]


def library_ready() -> tuple[bool, str]:
    try:
        import pyJianYingDraft  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        return False, f"剪映草稿组件没有装好，原来的成片导出不受影响。{str(exc)[:80]}"
    return True, ""


def jianying_status() -> dict[str, Any]:
    ready, reason = library_ready()
    install = find_jianying_install()
    library = find_draft_library()
    running = jianying_running()
    note = ""
    if not ready:
        note = reason
    elif not install.get("installed"):
        note = "这台电脑还没有找到剪映。草稿可以先留在作品导出目录，原来的成片导出不受影响。"
    elif running:
        note = "剪映正在运行。装进本机剪映前请先退出剪映。"
    elif not library:
        note = "找到了剪映，但还没有找到草稿库位置。草稿仍可留在作品导出目录。"
    else:
        note = "草稿默认写在作品自己的导出目录。只有你选择装进本机剪映时，才会写入剪映草稿库。"
    return {
        "library_ready": ready,
        "installed": bool(install.get("installed")),
        "version": install.get("version") or "",
        "install_dir": install.get("install_dir") or "",
        "draft_library": str(library) if library else "",
        "running": running,
        "note": note,
        "watermark_note": NOTE_WATERMARK,
        "optional_note": NOTE_OPTIONAL,
    }


def find_jianying_install() -> dict[str, Any]:
    info = {"installed": False, "version": "", "install_dir": ""}
    if sys.platform != "win32":
        return info
    try:
        import winreg

        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Bytedance\JianyingPro")
        try:
            version, _ = winreg.QueryValueEx(key, "ver")
            install_dir, _ = winreg.QueryValueEx(key, "installDir")
        finally:
            winreg.CloseKey(key)
        install_path = Path(str(install_dir or ""))
        exe = _jianying_exe(install_path, str(version or ""))
        info["version"] = str(version or "")
        info["install_dir"] = str(install_path)
        info["installed"] = bool(exe and exe.exists())
        return info
    except OSError:
        pass
    local = Path(os.environ.get("LOCALAPPDATA") or "") / "JianyingPro" / "Apps"
    if local.exists():
        exe = next(local.rglob("JianyingPro.exe"), None)
        if exe:
            info["installed"] = True
            info["install_dir"] = str(exe.parent)
            info["version"] = exe.parent.name
    return info


def find_draft_library() -> Path | None:
    if sys.platform != "win32":
        return None
    local = Path(os.environ.get("LOCALAPPDATA") or "") / "JianyingPro" / "User Data"
    setting = local / "Config" / "globalSetting"
    if setting.exists():
        for line in setting.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.lower().startswith("currentcustomdraftpath="):
                raw = line.split("=", 1)[1].strip().replace("\\\\", "\\")
                path = Path(raw)
                if path.exists() and path.is_dir():
                    return path
    fallback = local / "Projects" / "com.lveditor.draft"
    if fallback.exists() and fallback.is_dir():
        return fallback
    return None


def jianying_running() -> bool:
    if sys.platform != "win32":
        return False
    try:
        raw = subprocess.check_output(["tasklist", "/FO", "CSV", "/NH"], text=True, encoding="utf-8", errors="ignore")
    except Exception:
        return False
    names = {item.lower() for item in JIANYING_PROCESSES}
    for line in raw.splitlines():
        name = line.split(",", 1)[0].strip().strip('"').lower()
        if name in names:
            return True
    return False


def export_project_draft(
    pid: str,
    folder: Path,
    payload: dict[str, Any],
    project_name: str,
    kind: str = "promo",
) -> dict[str, Any]:
    ready, reason = library_ready()
    if not ready:
        raise RuntimeError(reason)
    import pyJianYingDraft as draft
    from pyJianYingDraft import Timerange, TrackSpec, TrackType

    status = jianying_status()
    draft_name = safe_draft_name(project_name, pid)
    export_root = folder / "export" / "jianying"
    export_root.mkdir(parents=True, exist_ok=True)
    shots = _shot_list(payload, folder, kind)
    fallback = _picture_fallback(folder, payload)
    fallback_duration = media_duration(fallback) if fallback.exists() else 2.4
    durations = [float(item.get("duration") or 2.4) for item in shots] or [fallback_duration or 2.4]
    ranges = shot_timeranges(durations)
    width, height, fps = _canvas_size(payload)
    languages = _caption_files(folder, payload)
    drafts: list[dict[str, str]] = []
    notes = [NOTE_OPTIONAL, NOTE_WATERMARK]
    if status.get("version"):
        notes.append(f"本机剪映版本记录：{status['version']}。草稿能否打开要以剪映实际打开结果为准。")
    if not status.get("installed"):
        notes.append(status.get("note") or "这台电脑还没有找到剪映。")

    targets = languages or [{"id": "zh", "label": "中文", "path": ""}]
    for index, language in enumerate(targets):
        name = draft_name if index == 0 else safe_draft_name(f"{draft_name}-{language['label']}", f"{pid}-{language['id']}")
        draft_dir = export_root / name
        if draft_dir.exists():
            shutil.rmtree(draft_dir)
        materials = draft_dir / "materials"
        materials.mkdir(parents=True, exist_ok=True)
        script = _create_script(draft, draft_dir, width, height, fps)
        _fill_tracks(
            draft,
            Timerange,
            TrackSpec,
            TrackType,
            script,
            folder,
            payload,
            shots,
            ranges,
            materials,
            language.get("path") or "",
        )
        script.save()
        _write_note(draft_dir, notes, language.get("label") or "中文")
        drafts.append(
            {
                "name": name,
                "language": language.get("label") or "中文",
                "dir": str(draft_dir.relative_to(folder)).replace("\\", "/"),
            }
        )

    readme = export_root / "导出说明.md"
    readme.write_text(
        "\n".join(
            [
                f"# {project_name or pid} 剪映草稿",
                "",
                NOTE_OPTIONAL,
                NOTE_WATERMARK,
                "画面用无字幕片段，字幕放在可编辑文本轨。",
                "默认只写在本作品导出目录，不会自动写入剪映草稿库。",
                *notes[2:],
                "",
                "草稿：",
                *[f"- {item['language']}：export/jianying/{item['name']}" for item in drafts],
                "",
            ]
        ),
        encoding="utf-8",
    )
    outputs_dir = ROOT / "outputs" / "local" / pid / "jianying"
    _mirror_export(export_root, outputs_dir)
    return {
        "ok": True,
        "draft_name": drafts[0]["name"] if drafts else draft_name,
        "drafts": drafts,
        "dir": str((export_root / drafts[0]["name"]).relative_to(folder)).replace("\\", "/") if drafts else "",
        "note_file": str(readme.relative_to(folder)).replace("\\", "/"),
        "watermark_note": NOTE_WATERMARK,
        "optional_note": NOTE_OPTIONAL,
        "jianying": status,
        "installed": False,
        "install_note": "",
    }


def install_project_draft(pid: str, folder: Path, payload: dict[str, Any], project_name: str) -> dict[str, Any]:
    info = payload.get("jianying_draft") or {}
    drafts = list(info.get("drafts") or [])
    if not drafts:
        raise RuntimeError("还没有导出剪映草稿。请先勾选或单独导出剪映草稿。")
    status = jianying_status()
    if not status.get("library_ready"):
        raise RuntimeError(status.get("note") or "剪映草稿组件没有装好，原来的成片导出不受影响。")
    if not status.get("installed"):
        raise RuntimeError("这台电脑还没有找到剪映。草稿仍在作品导出目录，原来的成片导出不受影响。")
    if status.get("running"):
        raise RuntimeError("剪映正在运行。请先退出剪映，再装进本机剪映。")
    library = find_draft_library()
    if library is None:
        raise RuntimeError("没有找到剪映草稿库。草稿仍在作品导出目录，原来的成片导出不受影响。")
    installed: list[dict[str, str]] = []
    for item in drafts:
        name = safe_draft_name(str(item.get("name") or ""), pid)
        _assert_draft_name(name)
        src = folder / str(item.get("dir") or "")
        if not src.exists():
            raise RuntimeError("作品导出目录里的剪映草稿找不到了，请重新导出。")
        dest = _install_one(src, library, name, folder)
        installed.append({"name": name, "path": str(dest)})
    return {
        "ok": True,
        "installed": True,
        "drafts": drafts,
        "installed_drafts": installed,
        "install_note": "已装进本机剪映草稿库。请先确认剪映已退出。打开后如果提示内容损坏或媒体丢失，原来的成片导出不受影响。",
        "jianying": jianying_status(),
        "draft_name": info.get("draft_name") or safe_draft_name(project_name, pid),
        "dir": info.get("dir") or "",
        "note_file": info.get("note_file") or "",
        "watermark_note": NOTE_WATERMARK,
        "optional_note": NOTE_OPTIONAL,
    }


def _create_script(draft: Any, draft_dir: Path, width: int, height: int, fps: int) -> Any:
    parent = draft_dir.parent
    parent.mkdir(parents=True, exist_ok=True)
    folder = draft.DraftFolder(str(parent))
    return folder.create_draft(draft_dir.name, width, height, fps, allow_replace=True)


def _fill_tracks(
    draft: Any,
    timerange_cls: Any,
    track_spec: Any,
    track_type: Any,
    script: Any,
    folder: Path,
    payload: dict[str, Any],
    shots: list[dict[str, Any]],
    ranges: list[tuple[int, int]],
    materials: Path,
    caption_path: str,
) -> None:
    script.append_tracks(
        [
            track_spec(track_type.video, "画面"),
            track_spec(track_type.audio, "配音"),
            track_spec(track_type.audio, "配乐"),
            track_spec(track_type.audio, "音效"),
            track_spec(track_type.text, "字幕"),
        ]
    )
    picture_end = ranges[-1][0] + ranges[-1][1] if ranges else 0
    placed = 0
    if shots:
        for shot, (start_us, duration_us) in zip(shots, ranges):
            src = _shot_clip(folder, payload, shot)
            if src is None:
                continue
            copied = _copy_material(src, materials / f"{shot['id']}{src.suffix.lower()}")
            _add_video(draft, timerange_cls, script, copied, start_us, duration_us)
            placed += 1
        if placed == 0:
            raise RuntimeError("没有按镜头找到无字幕片段，剪映草稿没有做成。原来的成片导出不受影响。")
    else:
        src = _picture_fallback(folder, payload)
        if not src.exists():
            raise RuntimeError("没有可放进剪映草稿的无字幕画面。原来的成片导出不受影响。")
        copied = _copy_material(src, materials / f"画面{src.suffix.lower()}")
        duration_us = picture_end or seconds_to_us(media_duration(src) or 2.4)
        _add_video(draft, timerange_cls, script, copied, 0, duration_us)
        picture_end = duration_us

    voice = folder / "配音" / "旁白.wav"
    if voice.exists():
        copied = _copy_material(voice, materials / "旁白.wav")
        _add_audio(draft, timerange_cls, script, copied, 0, picture_end or None, "配音")

    for index, music in enumerate(_media_files(folder, ("配乐", "音乐", "bgm", "BGM"))):
        copied = _copy_material(music, materials / f"配乐{index + 1}{music.suffix.lower()}")
        _add_audio(draft, timerange_cls, script, copied, 0, picture_end or None, "配乐")

    sfx_items = _sfx_items(folder, payload, shots, ranges)
    tracks_used = _assign_overlap_tracks(sfx_items)
    for track_index in range(1, tracks_used):
        script.append_track(track_spec(track_type.audio, f"音效{track_index + 1}"))
    for item in sfx_items:
        copied = _copy_material(item["path"], materials / f"音效{item['index']}{item['path'].suffix.lower()}")
        track_name = "音效" if item["track"] == 0 else f"音效{item['track'] + 1}"
        _add_audio(draft, timerange_cls, script, copied, item["start_us"], item["duration_us"], track_name)

    srt = Path(caption_path) if caption_path else folder / "字幕" / "中文.srt"
    if not srt.exists():
        cues = ((payload.get("subtitles") or {}).get("cues") or []) if not caption_path else []
        if cues:
            srt = materials / "字幕.srt"
            write_srt(cues, srt)
    if srt.exists():
        script.import_srt(str(srt), track_name="字幕")


def _add_video(draft: Any, timerange_cls: Any, script: Any, path: Path, start_us: int, duration_us: int) -> None:
    material = draft.VideoMaterial(str(path))
    material_us = int(material.duration or 0)
    if duration_us <= 0 or material_us <= 0:
        return
    target = timerange_cls(start_us, duration_us)
    if material_us >= duration_us:
        segment = draft.VideoSegment(material, target, volume=0.0)
    else:
        segment = draft.VideoSegment(
            material,
            target,
            source_timerange=timerange_cls(0, material_us),
            volume=0.0,
        )
    script.add_segment(segment, "画面")


def _add_audio(
    draft: Any,
    timerange_cls: Any,
    script: Any,
    path: Path,
    start_us: int,
    duration_us: int | None,
    track: str,
) -> None:
    material = draft.AudioMaterial(str(path))
    material_us = int(material.duration or 0)
    if material_us <= 0:
        return
    use = material_us if not duration_us else min(duration_us, material_us)
    if use <= 0:
        return
    segment = draft.AudioSegment(material, timerange_cls(start_us, use))
    script.add_segment(segment, track)


def _shot_list(payload: dict[str, Any], folder: Path, kind: str) -> list[dict[str, Any]]:
    from pipeline.project import lock_shot_durations

    shots = lock_shot_durations(payload, folder)
    return [dict(shot) for shot in shots]


def _shot_clip(folder: Path, payload: dict[str, Any], shot: dict[str, Any]) -> Path | None:
    shot_id = str(shot.get("id") or "")
    candidates = [
        folder / "剪辑" / f"{shot_id}.mp4",
        folder / "shots" / shot_id / "final.mp4",
    ]
    item = (payload.get("shots") or {}).get(shot_id) or {}
    if item.get("file"):
        candidates.append(folder / str(item.get("file")))
    for path in candidates:
        if path.exists() and path.stat().st_size > 0:
            return path
    return None


def _picture_fallback(folder: Path, payload: dict[str, Any]) -> Path:
    for rel in ("画面.mp4", payload.get("picture_file") or "", payload.get("existing_media") or "", "画面配音.mp4"):
        if not rel:
            continue
        path = folder / str(rel)
        if path.exists():
            return path
    return folder / "画面.mp4"


def _canvas_size(payload: dict[str, Any]) -> tuple[int, int, int]:
    from pipeline.project import frame_size

    return frame_size(payload, False)


def _caption_files(folder: Path, payload: dict[str, Any]) -> list[dict[str, str]]:
    subtitle_dir = folder / "字幕"
    items: list[dict[str, str]] = []
    chinese = subtitle_dir / "中文.srt"
    if chinese.exists():
        items.append({"id": "zh", "label": "中文", "path": str(chinese)})
    elif (payload.get("subtitles") or {}).get("cues"):
        items.append({"id": "zh", "label": "中文", "path": ""})
    if subtitle_dir.exists():
        for path in sorted(subtitle_dir.glob("*.srt")):
            if path.name in {"中文.srt", "校对前.srt"}:
                continue
            items.append({"id": path.stem, "label": path.stem, "path": str(path)})
    extra = payload.get("language_versions") or payload.get("captions_i18n") or {}
    if isinstance(extra, dict):
        for key, value in extra.items():
            path = folder / str(value) if not Path(str(value)).is_absolute() else Path(str(value))
            if path.exists() and all(item["path"] != str(path) for item in items):
                items.append({"id": str(key), "label": str(key), "path": str(path)})
    return items


def _media_files(folder: Path, names: tuple[str, ...]) -> list[Path]:
    found: list[Path] = []
    for name in names:
        directory = folder / name
        if not directory.exists():
            continue
        for path in sorted(directory.iterdir()):
            if path.is_file() and path.suffix.lower() in AUDIO_EXTS | VIDEO_EXTS:
                found.append(path)
    return found


def _sfx_items(
    folder: Path,
    payload: dict[str, Any],
    shots: list[dict[str, Any]],
    ranges: list[tuple[int, int]],
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    files = _media_files(folder, ("音效", "sfx", "SFX"))
    shot_starts = {str(shot.get("id") or ""): ranges[index][0] for index, shot in enumerate(shots) if index < len(ranges)}
    for index, path in enumerate(files, start=1):
        start_us = 0
        stem = path.stem
        for shot_id, value in shot_starts.items():
            if shot_id and shot_id in stem:
                start_us = value
                break
        duration = media_duration(path) or 0.4
        items.append(
            {
                "index": index,
                "path": path,
                "start_us": start_us,
                "duration_us": max(1, seconds_to_us(duration)),
            }
        )
    extra = payload.get("sfx") or payload.get("sound_effects") or []
    if isinstance(extra, list):
        for raw in extra:
            if not isinstance(raw, dict):
                continue
            rel = str(raw.get("file") or raw.get("path") or "")
            path = folder / rel
            if not path.exists():
                continue
            start = float(raw.get("start") or 0)
            duration = float(raw.get("duration") or media_duration(path) or 0.4)
            start_us = seconds_to_us(start)
            end_us = seconds_to_us(start + duration)
            items.append(
                {
                    "index": len(items) + 1,
                    "path": path,
                    "start_us": start_us,
                    "duration_us": max(1, end_us - start_us),
                }
            )
    return items


def _assign_overlap_tracks(items: list[dict[str, Any]]) -> int:
    tracks: list[int] = []
    ordered = sorted(items, key=lambda item: (item["start_us"], item["duration_us"]))
    for item in ordered:
        placed = False
        end_us = item["start_us"] + item["duration_us"]
        for index, busy_until in enumerate(tracks):
            if item["start_us"] >= busy_until:
                tracks[index] = end_us
                item["track"] = index
                placed = True
                break
        if not placed:
            item["track"] = len(tracks)
            tracks.append(end_us)
    return len(tracks)


def _copy_material(src: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return dest


def _write_note(draft_dir: Path, notes: list[str], language: str) -> None:
    text = "\n".join([f"语言：{language}", *notes, ""])
    (draft_dir / "导出说明.md").write_text(text, encoding="utf-8")


def _mirror_export(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)


def _jianying_exe(install_dir: Path, version: str) -> Path | None:
    candidates = []
    if version:
        candidates.append(install_dir / version / "JianyingPro.exe")
    candidates.append(install_dir / "JianyingPro.exe")
    if install_dir.exists():
        candidates.extend(sorted(install_dir.glob("*/JianyingPro.exe"), reverse=True))
    for path in candidates:
        if path.exists():
            return path
    return None


def _assert_draft_name(name: str) -> None:
    if not name or name in {".", ".."} or INVALID_NAME.search(name) or name.endswith(".") or name.endswith(" "):
        raise RuntimeError("草稿名不合法，不能写入剪映草稿库。")
    if Path(name).name != name:
        raise RuntimeError("草稿名不合法，不能写入剪映草稿库。")


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _install_one(src: Path, library: Path, name: str, project_folder: Path) -> Path:
    dest = (library / name).resolve()
    if not _inside(dest, library):
        raise RuntimeError("草稿名会写到剪映草稿库以外，已拦住。")
    backup_root = project_folder / "export" / "jianying" / "_backup"
    backup_root.mkdir(parents=True, exist_ok=True)
    backup = backup_root / name
    had_old = dest.exists()
    if had_old:
        if backup.exists():
            shutil.rmtree(backup)
        shutil.copytree(dest, backup)
        shutil.rmtree(dest)
    staging = library / f".qianmu-install-{name}"
    try:
        if staging.exists():
            shutil.rmtree(staging)
        shutil.copytree(src, staging)
        _rewrite_material_paths(staging, src, staging)
        staging.rename(dest)
        _rewrite_material_paths(dest, staging, dest)
        return dest
    except Exception as exc:  # noqa: BLE001
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        if dest.exists() and not had_old:
            shutil.rmtree(dest, ignore_errors=True)
        if had_old and backup.exists():
            if dest.exists():
                shutil.rmtree(dest, ignore_errors=True)
            shutil.copytree(backup, dest)
        raise RuntimeError("装进本机剪映没有完成，旧草稿已按备份回滚。原来的成片导出不受影响。") from exc


def _rewrite_material_paths(draft_dir: Path, old_root: Path, new_root: Path) -> None:
    content_path = draft_dir / "draft_content.json"
    if not content_path.exists():
        return
    text = content_path.read_text(encoding="utf-8")
    replacements = {
        str(old_root): str(new_root),
        str(old_root).replace("\\", "/"): str(new_root).replace("\\", "/"),
        str(old_root).replace("\\", "\\\\"): str(new_root).replace("\\", "\\\\"),
    }
    for old, new in replacements.items():
        if old and old != new:
            text = text.replace(old, new)
    content_path.write_text(text, encoding="utf-8")
    meta_path = draft_dir / "draft_meta_info.json"
    if meta_path.exists():
        meta = meta_path.read_text(encoding="utf-8")
        for old, new in replacements.items():
            if old and old != new:
                meta = meta.replace(old, new)
        meta_path.write_text(meta, encoding="utf-8")
