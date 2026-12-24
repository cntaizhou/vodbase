from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.db import log_op, now
from app.errors import user_message
from app.paths import OUTPUTS
from pipeline import project as proj
from pipeline.delivery import _ffmpeg
from pipeline.subtitles import write_srt
from writer.engine import call_writer

LANG_NAMES = {
    "en": "English",
    "ja": "日本語",
    "ko": "한국어",
    "es": "Español",
    "fr": "Français",
    "de": "Deutsch",
    "pt": "Português",
    "ru": "Русский",
    "ar": "العربية",
    "th": "ไทย",
    "vi": "Tiếng Việt",
}

PLATFORM_SIZES = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "4:3": (1440, 1080),
    "3:4": (1080, 1440),
}


def translate_subtitles(pid: str, languages: list[str]) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row.get("payload") or {}
    cues = ((payload.get("subtitles") or {}).get("cues") or [])
    if not cues:
        raise RuntimeError("还没有字幕时间轴，不能翻译。先做出字幕并校对。")
    langs = [str(item).strip() for item in languages if str(item).strip()]
    if not langs:
        raise RuntimeError("请先选择要翻译成的语言")
    unknown = [item for item in langs if item not in LANG_NAMES]
    if unknown:
        raise RuntimeError("暂不支持这些语言：" + "、".join(unknown))
    folder = proj._dir(pid)
    out_dir = folder / "字幕"
    out_dir.mkdir(parents=True, exist_ok=True)
    saved = dict(payload.get("multilang") or {})
    kind = str(row.get("kind") or "promo")
    writer_kind = kind if kind in {"promo", "drama", "graphic", "social"} else "promo"
    for lang in langs:
        lines = [str(cue.get("text") or "") for cue in cues]
        prompt = (
            f"把下面字幕逐条翻译成{LANG_NAMES[lang]}（语言代码 {lang}）。"
            "只输出一个 JSON 字符串数组，条数和顺序必须完全一致，不要解释，不要漏条，不要合并条。\n"
            + json.dumps(lines, ensure_ascii=False)
        )
        result = call_writer(
            writer_kind,
            "成片档",
            f"字幕翻译-{lang}",
            prompt,
            pid,
            use_method=False,
            system="你是千幕字幕翻译。只输出 JSON 字符串数组，不要解释，不要改变条数和顺序。",
        )
        match = re.search(r"\[[\s\S]*\]", result["text"])
        translated: list[str] = []
        if match:
            try:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, list):
                    translated = [str(item) for item in parsed]
            except json.JSONDecodeError:
                translated = []
        if len(translated) != len(lines):
            raise RuntimeError(f"{LANG_NAMES[lang]} 翻译条数和字幕不一致，没有写入，请再试一次。")
        new_cues = []
        for cue, text in zip(cues, translated):
            new_cues.append({"start": cue.get("start"), "end": cue.get("end"), "text": text})
        dest = out_dir / f"{lang}.srt"
        write_srt(new_cues, dest)
        rel = str(dest.relative_to(folder)).replace("\\", "/")
        saved[lang] = {"name": LANG_NAMES[lang], "file": rel, "count": len(new_cues), "updated_at": now()}
    payload["multilang"] = saved
    proj._persist(row, payload, row.get("step") or "proofread", row.get("status") or "已译制字幕")
    log_op(project_id=pid, action="多语言字幕翻译", reason="翻译语言：" + "、".join(LANG_NAMES[x] for x in langs), target="配音字幕台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "多语言字幕翻译", "翻译语言：" + "、".join(langs), "配音字幕台")
    return saved


def update_timeline(pid: str, shots: list[dict[str, Any]], cues: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row.get("payload") or {}
    current = payload.get("storyboard") or []
    if not current:
        raise RuntimeError("还没有分镜，不能排时间线")
    by_id = {str(item.get("id")): item for item in current}
    ordered: list[dict[str, Any]] = []
    for entry in shots:
        shot_id = str(entry.get("id") or "")
        if shot_id not in by_id:
            raise RuntimeError(f"找不到镜头 {shot_id}")
        shot = dict(by_id[shot_id])
        try:
            duration = float(entry.get("duration", shot.get("duration") or 2.4))
        except (TypeError, ValueError):
            duration = float(shot.get("duration") or 2.4)
        shot["duration"] = max(0.5, round(duration, 2))
        ordered.append(shot)
    if len(ordered) != len(current):
        raise RuntimeError("镜头数量不一致，请刷新后再试")
    folder = proj._dir(pid)
    _save_timeline_version(folder, payload)
    payload["storyboard"] = ordered
    _write_shots(folder, ordered)
    timeline_changed = [(s.get("id"), s.get("duration")) for s in ordered] != [(s.get("id"), s.get("duration")) for s in current]
    if timeline_changed:
        payload["preview_confirmed"] = False
        payload["film_confirmed"] = False
        if payload.get("film_file"):
            payload["needs_recut"] = True
        payload["preview_file"] = ""
        payload["film_file"] = ""
        payload["subtitles_burned"] = False
    result = proj._persist(row, payload, row.get("step") or "timeline", row.get("status") or "时间线已更新")
    if cues is not None and payload.get("subtitles_ready"):
        try:
            result = proj.update_proofread(pid, cues, False)
        except Exception as exc:  # noqa: BLE001
            log_op(project_id=pid, action="时间线字幕未保存", reason=user_message(exc, "字幕没有保存")[:200], target="字幕")
    log_op(project_id=pid, action="编辑时间线", reason=f"调整 {len(ordered)} 个镜头的顺序和时长", target="剪辑时间线台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "编辑时间线", f"调整 {len(ordered)} 个镜头", "剪辑时间线台")
    return result


def _save_timeline_version(folder: Path, payload: dict[str, Any]) -> None:
    stamp = now().replace(":", "").replace(" ", "-")
    versions = folder / "versions"
    versions.mkdir(parents=True, exist_ok=True)
    (versions / f"分镜-{stamp}.json").write_text(
        json.dumps(payload.get("storyboard") or [], ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _write_shots(folder: Path, shots: list[dict[str, Any]]) -> None:
    (folder / "分镜.json").write_text(json.dumps(shots, ensure_ascii=False, indent=2), encoding="utf-8")
    md = ["# 分镜", ""]
    for shot in shots:
        md.append(f"## {shot.get('id')} · {shot.get('visual', '')}")
        md.append(f"- 时长：{shot.get('duration')} 秒")
        md.append(f"- 画面：{shot.get('visual')}")
        md.append("")
    (folder / "分镜.md").write_text("\n".join(md), encoding="utf-8")


def save_assets(pid: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row.get("payload") or {}
    assets = [dict(item) for item in (payload.get("locked_assets") or []) if isinstance(item, dict)]
    if not assets:
        assets = [
            {"id": f"asset-{index}", "kind": item.get("kind"), "name": item.get("name"), "desc": ""}
            for index, item in enumerate(items)
            if isinstance(item, dict)
        ]
    by_id = {str(asset.get("id")): asset for asset in assets}
    patches = {str(item.get("id")): item for item in items if isinstance(item, dict) and item.get("id")}
    for asset_id, patch in patches.items():
        asset = by_id.get(asset_id)
        if asset is None:
            asset = {"id": asset_id, "kind": str(patch.get("kind") or "资产"), "name": str(patch.get("name") or asset_id), "desc": ""}
            assets.append(asset)
            by_id[asset_id] = asset
        for key in ("name", "desc", "prompt", "continuity"):
            if key in patch:
                asset[key] = str(patch.get(key) or "")
    prompts = {
        str(item.get("id")): {
            "name": str(item.get("name") or ""),
            "desc": str(item.get("desc") or ""),
            "prompt": str(item.get("prompt") or ""),
            "continuity": str(item.get("continuity") or ""),
        }
        for item in items
        if isinstance(item, dict) and item.get("id")
    }
    payload["locked_assets"] = assets
    payload["asset_prompts"] = {**dict(payload.get("asset_prompts") or {}), **prompts}
    folder = proj._dir(pid)
    from pipeline.director_presets import write_visual_bible

    try:
        write_visual_bible(folder, payload, str(row.get("kind") or "promo"))
    except Exception:  # noqa: BLE001
        (folder / "视觉设定.md").write_text(
            (folder / "视觉设定.md").read_text(encoding="utf-8") if (folder / "视觉设定.md").exists() else "",
            encoding="utf-8",
        )
    proj._persist(row, payload, row.get("step") or "assets", row.get("status") or "资产已更新")
    log_op(project_id=pid, action="编辑提示词资产", reason=f"更新 {len(prompts)} 项资产描述", target="数字资产台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "编辑提示词资产", f"更新 {len(prompts)} 项资产", "数字资产台")
    return {"ok": True, "assets": assets, "asset_prompts": payload["asset_prompts"]}


def export_platforms(pid: str, platforms: list[str] | None = None) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row.get("payload") or {}
    if not payload.get("film_confirmed"):
        raise RuntimeError("成片还没有确认，不能导出多平台规格")
    folder = proj._dir(pid)
    src = folder / (payload.get("film_file") or "final.mp4")
    if not src.exists():
        raise RuntimeError("找不到成片文件")
    wanted = [str(item).strip() for item in (platforms or []) if str(item).strip()]
    if not wanted:
        from pipeline.workspace import combo_options

        wanted = combo_options(pid).get("platform_exports") or []
    if not wanted:
        wanted = ["16:9", "9:16", "1:1", "4:3", "3:4"]
    bad = [item for item in wanted if item not in PLATFORM_SIZES]
    if bad:
        raise RuntimeError("不支持的规格：" + "、".join(bad))
    out_dir = OUTPUTS / "local" / pid / "platform"
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = _ffmpeg()
    exported = dict(payload.get("platform_exports") or {})
    for ratio in wanted:
        width, height = PLATFORM_SIZES[ratio]
        dest = out_dir / f"成片-{ratio.replace(':', 'x')}.mp4"
        vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0xf4f1ea"
        )
        proc = subprocess.run(
            [ffmpeg, "-y", "-i", str(src), "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", "-b:a", "128k", str(dest)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=300,
        )
        if proc.returncode != 0 or not dest.exists():
            raise RuntimeError(f"{ratio} 规格没有导出成功")
        exported[ratio] = {
            "file": str(dest.relative_to(OUTPUTS.parent)).replace("\\", "/"),
            "width": width,
            "height": height,
            "updated_at": now(),
        }
    payload["platform_exports"] = exported
    review = _make_review_page(pid, row, payload, folder, src)
    payload["review_page"] = review
    proj._persist(row, payload, "export", "已导出多平台规格和审片页")
    log_op(project_id=pid, action="导出多平台规格", reason="规格：" + "、".join(wanted), target="导出台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "导出多平台规格", "规格：" + "、".join(wanted), "导出台")
    return {"exports": exported, "review_page": review}


def _make_review_page(pid: str, row: dict[str, Any], payload: dict[str, Any], folder: Path, src: Path) -> str:
    out_dir = OUTPUTS / "local" / pid / "审片页"
    out_dir.mkdir(parents=True, exist_ok=True)
    clip = out_dir / "审片.mp4"
    if not clip.exists() or clip.stat().st_size != src.stat().st_size:
        shutil.copyfile(src, clip)
    notes = payload.get("review_notes") or []
    client = payload.get("client_notes") or []
    blocks = []
    for item in notes:
        blocks.append(
            "<li>{time} 秒{shot}：{text}</li>".format(
                time=html.escape(str(item.get("time", ""))),
                shot=html.escape(f" · {item.get('shot_id')}" if item.get("shot_id") else ""),
                text=html.escape(str(item.get("text") or "")),
            )
        )
    for item in client:
        blocks.append(f"<li>客户意见：{html.escape(str(item.get('text') or ''))}</li>")
    title = html.escape(str(row.get("name") or pid))
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>审片 · {title}</title>
<style>body{{background:#f4f1ea;color:#1a1a1a;font-family:"Microsoft YaHei",sans-serif;max-width:900px;margin:24px auto;padding:0 16px}}
h1{{color:#1f4d3a}}video{{width:100%;border-radius:12px;background:#000}}
.card{{background:#fff;border-radius:14px;padding:16px;margin-top:16px}}</style></head>
<body><h1>审片 · {title}</h1><video src="审片.mp4" controls></video>
<div class="card"><h2>修改意见</h2><ul>{''.join(blocks) or '<li>暂无修改意见</li>'}</ul></div>
<div class="card"><h2>导出规格</h2><pre>{html.escape(json.dumps(payload.get('platform_exports') or {}, ensure_ascii=False, indent=2))}</pre></div>
</body></html>
"""
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    return str(out_dir.relative_to(OUTPUTS.parent)).replace("\\", "/") + "/index.html"


NODE_WORDS = [
    ("export", "导出任务", ("导出", "交付")),
    ("director", "导演预设", ("导演", "布光", "美学")),
    ("style", "风格模板", ("风格", "模板")),
    ("subtitle", "字幕节点", ("字幕",)),
    ("voice", "配音节点", ("配音", "音色")),
    ("scene", "场景节点", ("场景",)),
    ("prop", "道具节点", ("道具",)),
    ("character", "角色节点", ("角色", "人物", "定妆")),
    ("shot", "镜头节点", ("镜头", "分镜")),
    ("script", "剧本节点", ("剧本", "剧本")),
    ("preview", "试看图节点", ("试看", "预览", "静帧")),
    ("video", "视频片段节点", ("视频", "片段")),
]


def canvas_assist(pid: str, text: str) -> dict[str, Any]:
    from pipeline.workspace import load_canvas

    spoken = str(text or "").strip()
    if not spoken:
        raise RuntimeError("请先写想怎么改画布")
    canvas = load_canvas(pid)
    existing = canvas.get("nodes") or []
    max_y = max([float((node.get("position") or {}).get("y") or 0) for node in existing if isinstance(node, dict)] or [200.0])
    found: list[dict[str, Any]] = []
    for kind, label, words in NODE_WORDS:
        if any(word in spoken for word in words):
            found.append(
                {
                    "id": f"{kind}-{len(existing) + len(found) + 1}",
                    "type": "qianmu",
                    "position": {"x": 120 + len(found) * 200, "y": max_y + 110},
                    "data": {"label": label, "kind": kind, "kindLabel": label.replace("节点", "")},
                }
            )
    if not found:
        found.append(
            {
                "id": f"note-{len(existing) + 1}",
                "type": "qianmu",
                "position": {"x": 120 + len(existing) * 30, "y": max_y + 110},
                "data": {"label": "新节点", "kind": "note", "kindLabel": "备注"},
            }
        )
    edges = []
    target = next((node.get("id") for node in existing if str(node.get("id", "")).startswith("shot-")), None)
    for node in found:
        if target and any(word in spoken for word in ("连到", "连上", "接到", "引用", "连到分镜")):
            edges.append({"id": f"edge-{node['id']}-{target}", "source": node["id"], "target": target})
    summary = "提议加 " + "、".join(node["data"]["label"] for node in found) + ("，并连到已有镜头节点。" if edges else "。")
    return {"summary": summary, "nodes": found, "edges": edges, "require_confirm": True, "note": "先看提案，点应用后才写进画布。"}
