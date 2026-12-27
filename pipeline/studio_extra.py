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
    errors: dict[str, str] = dict(payload.get("multilang_errors") or {})
    done: list[str] = []
    for lang in langs:
        try:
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
                capability="翻译",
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
            errors.pop(lang, None)
            done.append(lang)
        except Exception as exc:  # noqa: BLE001
            # 某一种语言失败，其他语言和中文原版继续保留。
            errors[lang] = user_message(exc, f"{LANG_NAMES.get(lang, lang)} 翻译没有完成")[:200]
    if not done and langs:
        payload["multilang"] = saved
        payload["multilang_errors"] = errors
        proj._persist(row, payload, row.get("step") or "proofread", row.get("status") or "字幕翻译失败")
        raise RuntimeError("；".join(f"{LANG_NAMES.get(k, k)}：{v}" for k, v in errors.items()) or "字幕没有翻译成功")
    payload["multilang"] = saved
    payload["multilang_errors"] = errors
    proj._persist(row, payload, row.get("step") or "proofread", row.get("status") or "已译制字幕")
    log_op(project_id=pid, action="多语言字幕翻译", reason="翻译语言：" + "、".join(LANG_NAMES[x] for x in langs), target="配音字幕台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "多语言字幕翻译", "翻译语言：" + "、".join(langs), "配音字幕台")
    return saved


def _wrap_text(draw: Any, text: str, font: Any, max_width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in str(text or "").splitlines() or [""]:
        current = ""
        for ch in paragraph:
            trial = current + ch
            try:
                width = draw.textlength(trial, font=font)
            except Exception:  # noqa: BLE001
                width = len(trial) * 20
            if width > max_width and current:
                lines.append(current)
                current = ch
            else:
                current = trial
        if current or not paragraph:
            lines.append(current)
    return lines or [""]


def _onscreen_language_font(lang: str, size: int, bold: bool = False) -> Any:
    from PIL import ImageFont

    from pipeline import fonts as font_lib

    purpose = "body" if lang in {"ja", "ko", "zh"} else "latin"
    try:
        path = font_lib.font_path(purpose, bold=bold, text="测试" if purpose == "body" else "Text")
    except Exception:  # noqa: BLE001
        path = font_lib.font_path("body", bold=bold)
    try:
        return ImageFont.truetype(str(path), size)
    except Exception:  # noqa: BLE001
        return ImageFont.load_default()


def _render_localized_page(
    src: Path | None,
    text: str,
    dest: Path,
    lang: str,
    kind: str,
    aspect: str = "16:9",
    title: bool = False,
) -> None:
    """用本机 Pillow 把译文重排到原有页面或素纸底上，不调用外部服务。"""
    from PIL import Image, ImageDraw

    dest.parent.mkdir(parents=True, exist_ok=True)
    if src and src.is_file():
        image = Image.open(src).convert("RGBA")
    else:
        if kind == "graphic":
            width, height = (1080, 1440)
        elif str(aspect).replace("：", ":") in {"9:16", "3:4"}:
            width, height = (1080, 1920)
        elif str(aspect).replace("：", ":") == "1:1":
            width, height = (1080, 1080)
        else:
            width, height = (1600, 900)
        image = Image.new("RGBA", (width, height), (244, 241, 234, 255))
    width, height = image.size
    base_size = max(24, int(min(width, height) * (0.075 if title else 0.052)))
    font = _onscreen_language_font(lang, base_size, bold=title)
    padding = max(24, int(min(width, height) * 0.07))
    max_width = max(80, width - padding * 2)
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    lines = _wrap_text(draw, text, font, max_width)
    line_height = int(base_size * 1.35)
    while lines and len(lines) * line_height > int(height * 0.5) and base_size > 14:
        base_size = max(14, int(base_size * 0.88))
        font = _onscreen_language_font(lang, base_size, bold=title)
        lines = _wrap_text(draw, text, font, max_width)
        line_height = int(base_size * 1.35)
    block_height = len(lines) * line_height
    has_src = bool(src and src.is_file())
    if has_src:
        top = height - block_height - padding * 2 - int(height * 0.08)
        top = max(padding, top)
        draw.rectangle([(0, top - padding // 2), (width, height)], fill=(12, 18, 16, 170))
        color = (247, 243, 234, 255)
    else:
        top = max(padding, (height - block_height) // 2)
        color = (31, 77, 58, 255)
    y = top
    for line in lines:
        try:
            line_width = draw.textlength(line, font=font)
        except Exception:  # noqa: BLE001
            line_width = len(line) * base_size
        x = max(padding, int((width - line_width) / 2))
        draw.text((x, y), line, font=font, fill=color)
        y += line_height
    Image.alpha_composite(image, overlay).convert("RGB").save(dest)


def translate_onscreen_texts(pid: str, languages: list[str]) -> dict[str, Any]:
    """海报/连环画/分镜画面文字多语言重排：翻译页面文字并生成换语言后的本机预览页。"""
    row = proj._payload(pid)
    payload = row.get("payload") or {}
    shots = [item for item in (payload.get("storyboard") or []) if isinstance(item, dict)]
    if not shots:
        raise RuntimeError("还没有分镜或页面文字，不能重排。先写出分镜。")
    langs = [str(item).strip() for item in languages if str(item).strip()]
    if not langs:
        raise RuntimeError("请先选择要翻译成的语言")
    unknown = [item for item in langs if item not in LANG_NAMES]
    if unknown:
        raise RuntimeError("暂不支持这些语言：" + "、".join(unknown))
    folder = proj._dir(pid)
    kind = str(row.get("kind") or "promo")
    writer_kind = kind if kind in {"promo", "drama", "graphic", "social"} else "promo"
    from models.store import output_rel, output_root

    out_root = output_root() / "local" / pid / "multilang"
    saved = dict(payload.get("multilang_onscreen") or {})
    errors: dict[str, str] = dict(payload.get("multilang_onscreen_errors") or {})
    done: list[str] = []
    source_items: list[dict[str, str]] = []
    for index, shot in enumerate(shots, start=1):
        shot_id = str(shot.get("id") or f"S{index:02d}")
        text = str(shot.get("screen_title") or shot.get("subtitle") or shot.get("visible_text") or "").strip()
        if not text:
            text = str(shot.get("visual") or "").strip()
        source_items.append({"shot_id": shot_id, "source": text})
    for lang in langs:
        try:
            prompt = (
                f"把下面画面文字逐条翻译成{LANG_NAMES[lang]}（语言代码 {lang}），用于海报/连环画/分镜文字重排。"
                "只输出一个 JSON 字符串数组，条数和顺序必须完全一致，不要解释，不要漏条，不要合并条，每条尽量简短。\n"
                + json.dumps([item["source"] for item in source_items], ensure_ascii=False)
            )
            result = call_writer(
                writer_kind,
                "成片档",
                f"画面文字翻译-{lang}",
                prompt,
                pid,
                use_method=False,
                system="你是千幕画面文字翻译。只输出 JSON 字符串数组，不要解释，不要改变条数和顺序。",
                capability="翻译",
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
            if len(translated) != len(source_items):
                raise RuntimeError(f"{LANG_NAMES[lang]} 翻译条数和页面文字不一致，没有写入，请再试一次。")
            pages = []
            lang_dir = out_root / lang
            for index, (item, text) in enumerate(zip(source_items, translated)):
                still = None
                for name in ("still.png", "still.jpg", "still.webp"):
                    candidate = folder / "shots" / item["shot_id"] / name
                    if candidate.is_file():
                        still = candidate
                        break
                dest = lang_dir / f"page-{item['shot_id']}.png"
                _render_localized_page(
                    still,
                    text,
                    dest,
                    lang,
                    kind,
                    aspect=str(payload.get("aspect") or "16:9"),
                    title=index == 0 and kind == "graphic",
                )
                pages.append(
                    {
                        "shot_id": item["shot_id"],
                        "source": item["source"],
                        "text": text,
                        "file": output_rel(dest),
                    }
                )
            saved[lang] = {"name": LANG_NAMES[lang], "pages": pages, "updated_at": now()}
            errors.pop(lang, None)
            done.append(lang)
        except Exception as exc:  # noqa: BLE001
            errors[lang] = user_message(exc, f"{LANG_NAMES.get(lang, lang)} 画面文字重排没有完成")[:200]
    if not done and langs:
        payload["multilang_onscreen"] = saved
        payload["multilang_onscreen_errors"] = errors
        proj._persist(row, payload, row.get("step") or "export", row.get("status") or "画面文字重排失败")
        raise RuntimeError("；".join(f"{LANG_NAMES.get(k, k)}：{v}" for k, v in errors.items()) or "画面文字没有重排成功")
    payload["multilang_onscreen"] = saved
    payload["multilang_onscreen_errors"] = errors
    proj._persist(row, payload, row.get("step") or "export", row.get("status") or "已重排画面文字")
    log_op(project_id=pid, action="画面文字多语言重排", reason="语言：" + "、".join(LANG_NAMES[x] for x in langs), target="配音字幕台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "画面文字多语言重排", "语言：" + "、".join(langs), "配音字幕台")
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
        from models.store import load_settings

        presets = [str(item) for item in (load_settings().get("default_platforms") or []) if str(item) in PLATFORM_SIZES]
        wanted = presets or ["16:9", "9:16", "1:1", "4:3", "3:4"]
    bad = [item for item in wanted if item not in PLATFORM_SIZES]
    if bad:
        raise RuntimeError("不支持的规格：" + "、".join(bad))
    from models.store import output_rel, output_root

    out_dir = output_root() / "local" / pid / "platform"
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
            "file": output_rel(dest),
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
    from models.store import output_rel, output_root

    out_dir = output_root() / "local" / pid / "审片页"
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
    return output_rel(out_dir) + "/index.html"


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


AUDIO_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".aac", ".flac"}
SHOWCASE_SCRIPT = Path(__file__).resolve().parent / "blender" / "showcase_blockout.py"


def _audio_dir(pid: str, kind: str) -> Path:
    folder = proj._dir(pid)
    return folder / ("配乐" if kind == "bgm" else "音效")


def list_audio_assets(pid: str) -> list[dict[str, Any]]:
    from pipeline.assemble import media_duration

    folder = proj._dir(pid)
    items: list[dict[str, Any]] = []
    for kind, sub in (("bgm", "配乐"), ("sfx", "音效")):
        for path in sorted((folder / sub).glob("*")):
            if path.is_file() and path.suffix.lower() in AUDIO_EXT:
                try:
                    seconds = round(media_duration(path), 2)
                except Exception:  # noqa: BLE001
                    seconds = 0.0
                items.append({"kind": kind, "name": path.name, "folder": sub, "file": f"{sub}/{path.name}", "seconds": seconds})
    return items


def save_audio_asset(pid: str, kind: str, name: str, data: str) -> dict[str, Any]:
    import base64

    if kind not in {"bgm", "sfx"}:
        raise RuntimeError("只支持配乐和音效两种音频")
    raw = str(data or "").strip()
    if not raw:
        raise RuntimeError("请先选择音频文件")
    if "," in raw and raw.lower().startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        content = base64.b64decode(raw)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("音频数据读不出来") from exc
    if len(content) < 200:
        raise RuntimeError("音频内容不完整")
    safe_name = Path(str(name or "音频.wav")).name
    ext = Path(safe_name).suffix.lower()
    if ext not in AUDIO_EXT:
        raise RuntimeError("音频格式不支持，请用 wav、mp3、m4a、ogg、aac 或 flac")
    folder = _audio_dir(pid, kind)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / safe_name
    target.write_bytes(content)
    rel = f"{folder.name}/{safe_name}"
    if kind == "sfx":
        row = proj._payload(pid)
        payload = row.get("payload") or {}
        entries = [dict(item) for item in (payload.get("sfx") or []) if isinstance(item, dict)]
        if not any(str(item.get("file")) == rel for item in entries):
            entries.append({"file": rel, "start": 0.0})
        payload["sfx"] = entries
        proj._persist(row, payload, row.get("step") or "timeline", row.get("status") or "已添加音效")
    log_op(project_id=pid, action="加入音频素材", reason=f"{'配乐' if kind == 'bgm' else '音效'}：{safe_name}", target="剪辑时间线台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "加入音频素材", f"{'配乐' if kind == 'bgm' else '音效'}：{safe_name}", "剪辑时间线台")
    return {"assets": list_audio_assets(pid), "sfx": (proj._payload(pid).get("payload") or {}).get("sfx") or []}


def delete_audio_asset(pid: str, kind: str, name: str) -> dict[str, Any]:
    if kind not in {"bgm", "sfx"}:
        raise RuntimeError("只支持配乐和音效两种音频")
    safe_name = Path(str(name or "")).name
    if not safe_name:
        raise RuntimeError("没有指定要删的音频")
    folder = _audio_dir(pid, kind)
    target = folder / safe_name
    if target.exists():
        target.unlink()
    if kind == "sfx":
        row = proj._payload(pid)
        payload = row.get("payload") or {}
        rel = f"{folder.name}/{safe_name}"
        payload["sfx"] = [item for item in (payload.get("sfx") or []) if isinstance(item, dict) and str(item.get("file")) != rel]
        proj._persist(row, payload, row.get("step") or "timeline", row.get("status") or "已删除音效")
    log_op(project_id=pid, action="删除音频素材", reason=f"{'配乐' if kind == 'bgm' else '音效'}：{safe_name}", target="剪辑时间线台")
    return {"assets": list_audio_assets(pid), "sfx": (proj._payload(pid).get("payload") or {}).get("sfx") or []}


def save_sfx_cues(pid: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row.get("payload") or {}
    merged: dict[str, float] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        rel = str(item.get("file") or item.get("path") or "")
        if not rel:
            continue
        try:
            merged[rel] = max(0.0, float(item.get("start") or 0))
        except (TypeError, ValueError):
            merged[rel] = 0.0
    entries = []
    for rel, start in merged.items():
        if (proj._dir(pid) / rel).exists():
            entries.append({"file": rel, "start": start})
    payload["sfx"] = entries
    proj._persist(row, payload, row.get("step") or "timeline", row.get("status") or "已保存音效时间")
    log_op(project_id=pid, action="保存音效时间", reason=f"{len(entries)} 条音效", target="剪辑时间线台")
    return {"sfx": entries}


def dub_multilang(pid: str, languages: list[str]) -> dict[str, Any]:
    from app.paths import ROOT
    from pipeline.assemble import media_duration
    from pipeline.subtitles import parse_srt, write_srt
    from pipeline.voice import dub_cues

    row = proj._payload(pid)
    payload = row.get("payload") or {}
    folder = proj._dir(pid)
    master = folder / "画面配音.mp4"
    if not master.exists():
        final_name = str(payload.get("film_file") or "final.mp4")
        master = folder / final_name
    if not master.exists():
        raise RuntimeError("还没有成片画面，先做出成片或确认校对后再生成外语配音版。")
    translated = payload.get("multilang") or {}
    langs = [str(item).strip() for item in languages if str(item).strip()]
    if not langs:
        raise RuntimeError("请先选择要配音的语言")
    from pipeline.voice import tts_langs

    available = tts_langs()
    for lang in langs:
        if lang not in translated or not (folder / str(translated[lang].get("file") or "")).exists():
            raise RuntimeError(f"{LANG_NAMES.get(lang, lang)} 的翻译字幕还没有生成，先在多语言字幕里翻译。")
        if lang not in available:
            raise RuntimeError(
                f"本机配音暂不支持 {LANG_NAMES.get(lang, lang)} 语音合成（当前支持：{'、'.join(sorted(available))}）。该语言的翻译字幕已可用。"
            )
    try:
        from pipeline.workspace import combo_options

        voice_name = str(combo_options(pid).get("voice_name") or "")
    except Exception:  # noqa: BLE001
        voice_name = ""
    total = media_duration(master)
    from models.store import output_root

    out_dir = output_root() / "local" / pid / "multilang"
    out_dir.mkdir(parents=True, exist_ok=True)
    saved = dict(payload.get("multilang_dub") or {})
    errors: dict[str, str] = dict(payload.get("multilang_dub_errors") or {})
    locked_voices = dict(payload.get("multilang_voice_locked") or {})
    for lang in langs:
        if lang not in locked_voices:
            raise RuntimeError(
                f"{LANG_NAMES.get(lang, lang)} 还没有试听并锁定外语配音。外语正式配音前也要先试听锁定。"
            )
    for lang in langs:
        try:
            srt_src = folder / str(translated[lang].get("file"))
            cues = parse_srt(srt_src.read_text(encoding="utf-8"))
            dub = dub_cues(cues, folder, lang, total, voice_name)
            mixed = folder / dub["mix"]
            dest = out_dir / f"成片-{lang}.mp4"
            proc = subprocess.run(
                [
                    _ffmpeg(),
                    "-y",
                    "-i",
                    str(master),
                    "-i",
                    str(mixed),
                    "-map",
                    "0:v",
                    "-map",
                    "1:a",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-t",
                    f"{total:.3f}",
                    str(dest),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=300,
            )
            if proc.returncode != 0 or not dest.exists():
                raise RuntimeError(f"{LANG_NAMES.get(lang, lang)} 的配音合成没有完成")
            caption_dest = out_dir / f"成片-{lang}.srt"
            write_srt(cues, caption_dest)
            saved[lang] = {
                "name": LANG_NAMES.get(lang, lang),
                "file": str(dest.relative_to(ROOT)).replace("\\", "/"),
                "captions": str(caption_dest.relative_to(ROOT)).replace("\\", "/"),
                "cues": len(cues),
                "voice": (dub.get("voice") or {}).get("name") or "",
                "updated_at": now(),
            }
            errors.pop(lang, None)
        except Exception as exc:  # noqa: BLE001
            # 某一种语言失败，其他语言和中文原版继续保留。
            errors[lang] = user_message(exc, f"{LANG_NAMES.get(lang, lang)} 配音没有完成")[:200]
    payload["multilang_dub"] = saved
    payload["multilang_dub_errors"] = errors
    proj._persist(row, payload, row.get("step") or "film", row.get("status") or "已生成外语配音版")
    log_op(project_id=pid, action="生成外语配音版", reason="配音语言：" + "、".join(LANG_NAMES.get(x, x) for x in langs), target="配音字幕台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "生成外语配音版", "配音语言：" + "、".join(langs), "配音字幕台")
    return {"multilang_dub": saved, "errors": errors}


def preview_multilang_voice(pid: str, languages: list[str]) -> dict[str, Any]:
    """外语正式配音前先试听：用该语言翻译字幕的第一句配一句试听，记下试听完成。"""
    from pipeline.subtitles import parse_srt
    from pipeline.voice import TTS_LANGS, find_voice, preview_line

    row = proj._payload(pid)
    payload = row.get("payload") or {}
    folder = proj._dir(pid)
    translated = payload.get("multilang") or {}
    langs = [str(item).strip() for item in languages if str(item).strip()]
    if not langs:
        raise RuntimeError("请先选择要试听的语言")
    try:
        from pipeline.workspace import combo_options

        voice_name = str(combo_options(pid).get("voice_name") or "")
    except Exception:  # noqa: BLE001
        voice_name = ""
    voice = find_voice(voice_name)
    previews = dict(payload.get("multilang_voice_preview") or {})
    errors: dict[str, str] = {}
    for lang in langs:
        try:
            if lang not in translated or not (folder / str(translated[lang].get("file") or "")).exists():
                raise RuntimeError("翻译字幕还没有生成，先在多语言字幕里翻译。")
            if lang not in TTS_LANGS:
                raise RuntimeError(
                    f"本机配音暂不支持 {LANG_NAMES.get(lang, lang)} 语音合成（当前只支持中文和英文）。该语言的翻译字幕已可用。"
                )
            cues = parse_srt((folder / str(translated[lang]["file"])).read_text(encoding="utf-8"))
            text = next((str(cue.get("text") or "").strip() for cue in cues if str(cue.get("text") or "").strip()), "")
            if not text:
                raise RuntimeError("翻译字幕是空的，不能试听。")
            dest = folder / "配音" / f"多语言-{lang}" / "试听.wav"
            info = preview_line(text, dest, voice_name)
            previews[lang] = {
                "done": True,
                "voice": str(info.get("voice") or (voice or {}).get("name") or ""),
                "text": text,
                "file": str(dest.relative_to(folder)).replace("\\", "/"),
                "seconds": info.get("seconds"),
                "updated_at": now(),
            }
            # 换语言或重新试听，之前锁定作废
            locked = dict(payload.get("multilang_voice_locked") or {})
            locked.pop(lang, None)
            payload["multilang_voice_locked"] = locked
        except Exception as exc:  # noqa: BLE001
            errors[lang] = user_message(exc, f"{LANG_NAMES.get(lang, lang)} 试听没有配出来")[:200]
    payload["multilang_voice_preview"] = previews
    payload["multilang_voice_errors"] = errors
    proj._persist(row, payload, row.get("step") or "film", row.get("status") or "待锁定外语配音")
    if not previews:
        raise RuntimeError("；".join(f"{LANG_NAMES.get(k, k)}：{v}" for k, v in errors.items()) or "外语试听没有配出来")
    return {"previews": {k: payload["multilang_voice_preview"][k] for k in langs if k in payload["multilang_voice_preview"]}, "errors": errors}


def lock_multilang_voice(pid: str, languages: list[str]) -> dict[str, Any]:
    from pipeline.voice import find_voice

    row = proj._payload(pid)
    payload = row.get("payload") or {}
    folder = proj._dir(pid)
    previews = dict(payload.get("multilang_voice_preview") or {})
    langs = [str(item).strip() for item in languages if str(item).strip()]
    if not langs:
        raise RuntimeError("请先选择要锁定的语言")
    try:
        from pipeline.workspace import combo_options

        voice_name = str(combo_options(pid).get("voice_name") or "")
    except Exception:  # noqa: BLE001
        voice_name = ""
    voice = find_voice(voice_name)
    if not voice:
        raise RuntimeError("现在没有可用音色，不能锁定外语配音")
    locked = dict(payload.get("multilang_voice_locked") or {})
    for lang in langs:
        preview = previews.get(lang)
        if not preview or not preview.get("done"):
            raise RuntimeError(f"{LANG_NAMES.get(lang, lang)} 还没有试听，先在多语言配音里试听。")
        if preview.get("voice") and preview.get("voice") != voice["name"]:
            raise RuntimeError(
                f"{LANG_NAMES.get(lang, lang)} 试听用的音色已经变了，请重新试听后再锁定。"
            )
        locked[lang] = {"voice": voice["name"], "at": now()}
        (folder / "配音" / f"多语言-{lang}").mkdir(parents=True, exist_ok=True)
        (folder / "配音" / f"多语言-{lang}" / "锁定音色.json").write_text(
            json.dumps({"voice": voice["name"], "wav": Path(voice["wav"]).name, "lang": lang}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    payload["multilang_voice_locked"] = locked
    proj._persist(row, payload, row.get("step") or "film", row.get("status") or "已锁定外语配音")
    log_op(project_id=pid, action="锁定外语配音", reason="语言：" + "、".join(langs), target="配音字幕台")
    return {"locked": locked}


def _flat_showcase(subtype: str, description: str, dest: Path, aspect: str = "16:9") -> None:
    from PIL import Image, ImageDraw, ImageFont

    from app.paths import FONTS

    width, height = (640, 360) if aspect != "9:16" else (360, 640)
    image = Image.new("RGB", (width, height), "#f4f1ea")
    draw = ImageDraw.Draw(image)
    font_path = FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf"
    title_font = ImageFont.truetype(str(font_path), 20) if font_path.exists() else ImageFont.load_default()
    body_font = ImageFont.truetype(str(font_path), 13) if font_path.exists() else ImageFont.load_default()
    draw.rectangle([0, 0, width, 46], fill="#1f4d3a")
    draw.text((16, 12), f"立体内容 · {subtype} · 三维示意（无 Blender 时的平面示意）", fill="#ffffff", font=title_font)
    horizon = int(height * 0.66)
    draw.rectangle([0, horizon, width, height], fill="#e7e2d6")
    draw.line([(0, horizon), (width, horizon)], fill="#8c8578", width=2)
    if subtype == "产品展示":
        cx = width // 2
        draw.rectangle([cx - 60, horizon - 30, cx + 60, horizon], fill="#c9c2b4", outline="#6b6458")
        draw.ellipse([cx - 34, horizon - 110, cx + 34, horizon - 34], fill="#d8d1c2", outline="#6b6458")
    else:
        draw.rectangle([60, horizon - 130, width - 60, horizon], fill="#ded8cb", outline="#6b6458")
        draw.rectangle([100, horizon - 180, 180, horizon], fill="#c9c2b4", outline="#6b6458")
        draw.rectangle([width - 170, horizon - 90, width - 110, horizon], fill="#b9b2a3", outline="#6b6458")
    y = 64
    for index in range(0, min(len(description), 160), 22):
        draw.text((16, y), description[index : index + 22], fill="#1a1a1a", font=body_font)
        y += 20
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest)


def build_three_showcase(pid: str) -> dict[str, Any]:
    from pipeline.character3d import blender_executable

    row = proj._payload(pid)
    payload = row.get("payload") or {}
    if not payload.get("script_confirmed"):
        raise RuntimeError("请先确认剧本，再做 3D 生成。确认点不能跳过。")
    subtype = str(payload.get("subtype") or "3D 角色")
    folder = proj._dir(pid)
    out_dir = folder / "立体展示"
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("视图-*.png"):
        old.unlink()
    exe = blender_executable()
    note = ""
    frames: list[str] = []
    description = str(payload.get("script") or payload.get("idea") or "")[:400]
    if exe and SHOWCASE_SCRIPT.exists():
        cfg_path = out_dir / "展示参数.json"
        cfg_path.write_text(
            json.dumps({"subtype": subtype, "out": str(out_dir), "description": description}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        try:
            subprocess.run([str(exe), "-b", "--python", str(SHOWCASE_SCRIPT), "--", str(cfg_path)], capture_output=True, timeout=180)
        except Exception as exc:  # noqa: BLE001
            note = f"Blender 渲染失败，已改用平面示意：{str(exc)[:80]}"
        frames = [str(path.relative_to(folder)).replace("\\", "/") for path in sorted(out_dir.glob("视图-*.png"))]
    if not frames:
        if not note:
            note = "没有检测到 Blender，立体内容的场景和产品展示先用平面示意；有 Blender 后可重新生成三维视图。"
        for index in range(1, 4):
            dest = out_dir / f"视图-{index}.png"
            _flat_showcase(subtype, description, dest, str(payload.get("aspect") or "16:9"))
            frames.append(str(dest.relative_to(folder)).replace("\\", "/"))
    payload["three_showcase"] = {
        "subtype": subtype,
        "frames": frames,
        "engine": "Blender" if exe and not note.startswith("Blender") else "平面示意",
        "note": note,
        "updated_at": now(),
    }
    proj._persist(row, payload, row.get("step") or "character", row.get("status") or "已生成 3D 展示")
    log_op(project_id=pid, action="3D 生成", reason=f"{subtype}：生成 {len(frames)} 张视图", target="三维资产台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "3D 生成", f"{subtype}：{len(frames)} 张视图", "三维资产台")
    return {"three_showcase": payload["three_showcase"]}
