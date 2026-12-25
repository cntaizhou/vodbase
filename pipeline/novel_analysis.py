from __future__ import annotations

import json
import re
from typing import Any

from app.db import log_op, now
from pipeline import project as proj
from writer.engine import call_writer


def _chapter_text(payload: dict[str, Any]) -> tuple[str, str]:
    chapters = payload.get("novel_chapters") or []
    if chapters and isinstance(chapters, list):
        parts = []
        for item in chapters:
            if isinstance(item, dict):
                parts.append(f"{item.get('title') or ''}\n{item.get('text') or ''}".strip())
        return "\n\n".join(parts), f"{len(chapters)} 章"
    text = str(payload.get("novel") or payload.get("idea") or payload.get("imported_script") or "")
    return text, "全文"


def _fallback(text: str, chapters: list[dict[str, Any]]) -> dict[str, Any]:
    names: list[str] = []
    for item in chapters if isinstance(chapters, list) else []:
        for found in re.findall(r"[\u4e00-\u9fff]{2,4}(?=说|道|问|答|笑|哭|走|站)", str(item.get("text") or "")[:800]):
            if found not in names and found not in {"他", "她", "它", "他们", "她们", "众人", "大家"}:
                names.append(found)
    suggested = ""
    if chapters:
        first = str(chapters[0].get("title") or "第一章")
        suggested = f"{first} 到 {str(chapters[min(3, len(chapters) - 1)].get('title') or '')}".strip()
    return {
        "characters": [{"name": name, "desc": "从原文称呼中列出，待核对"} for name in names[:10]],
        "relationships": [],
        "plot_lines": [],
        "scenes": [],
        "key_events": [],
        "suggested_chapters": suggested,
        "summary": (text or "")[:200],
        "fallback": "没有调通文本模型，这是从原文和章节标题列出的简要结果。",
    }


def _normalize(raw: dict[str, Any]) -> dict[str, Any]:
    def list_of(value: Any, keys: tuple[str, ...]) -> list[dict[str, Any]]:
        if isinstance(value, str):
            value = [part.strip() for part in re.split(r"[,，、;；\n]", value) if part.strip()]
        result: list[dict[str, Any]] = []
        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    row = {key: str(item.get(key) or "").strip() for key in keys if item.get(key) not in (None, "")}
                    if row:
                        result.append(row)
                elif str(item).strip():
                    result.append({keys[0]: str(item).strip()})
        return result

    return {
        "characters": list_of(raw.get("characters"), ("name", "desc", "chapters")),
        "relationships": list_of(raw.get("relationships"), ("pair", "relation", "note")),
        "plot_lines": list_of(raw.get("plot_lines"), ("name", "desc")),
        "scenes": list_of(raw.get("scenes"), ("name", "desc", "chapters")),
        "key_events": list_of(raw.get("key_events"), ("event", "chapters")),
        "suggested_chapters": str(raw.get("suggested_chapters") or "").strip(),
        "summary": str(raw.get("summary") or "").strip(),
    }


def analyze_novel(pid: str, chapter_range: str = "") -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row["payload"]
    chapters = payload.get("novel_chapters") or []
    source, range_note = _chapter_text(payload)
    if not str(source).strip():
        raise RuntimeError("这部作品还没有导入小说，不能分析")
    chapters_meta = [
        {"index": item.get("index"), "title": item.get("title"), "chars": item.get("chars")}
        for item in chapters
        if isinstance(item, dict)
    ]
    excerpt = source[:12000]
    prompt = (
        "请分析下面这部小说的原文，只输出 JSON 对象，不要解释。字段：\n"
        "characters: [{name, desc, chapters}]，列出主要人物和简介、出现章节；\n"
        "relationships: [{pair, relation, note}]，人物关系；\n"
        "plot_lines: [{name, desc}]，情节线；\n"
        "scenes: [{name, desc, chapters}]，主要场景；\n"
        "key_events: [{event, chapters}]，关键事件；\n"
        "suggested_chapters: 适合先改编的章节范围（写章节标题范围）；\n"
        "summary: 一句话故事梗概。\n"
        + (f"已有章节列表：{json.dumps(chapters_meta, ensure_ascii=False)}\n" if chapters_meta else "")
        + (f"用户希望的范围：{chapter_range}\n" if chapter_range else "")
        + "只依据原文，不编造没有出现的设定。\n原文：\n"
        + excerpt
    )
    kind = str(row.get("kind") or "promo")
    writer_kind = kind if kind in {"promo", "drama", "graphic", "social"} else "drama"
    try:
        result = call_writer(
            writer_kind,
            "成片档",
            "小说分析",
            prompt,
            pid,
            use_method=False,
            system="你是千幕小说分析助手。只输出 JSON 对象，不要解释。",
        )
        match = re.search(r"\{[\s\S]*\}", result["text"])
        parsed = json.loads(match.group(0)) if match else None
        if not isinstance(parsed, dict):
            raise RuntimeError("模型没有返回可用的分析结果")
        analysis = _normalize(parsed)
        model_note = {"provider": result.get("provider"), "model": result.get("model"), "tier": result.get("tier"), "fallback_note": result.get("fallback_note")}
    except Exception as exc:  # noqa: BLE001
        analysis = _fallback(source, chapters)
        model_note = {"provider": "", "model": "", "fallback_note": "模型分析没有完成，已列出章节和开头摘要：" + str(exc)[:80]}
    analysis["chapter_range"] = chapter_range or range_note
    analysis["updated_at"] = now()
    payload["novel_analysis"] = analysis
    payload["novel_analysis_model"] = model_note
    proj._persist(row, payload, row.get("step") or "input", row.get("status") or "起草")
    folder = proj._dir(pid)
    (folder / "小说分析.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# 小说分析", "", f"更新时间：{analysis['updated_at']}", "", f"- 适合先改编的范围：{analysis.get('suggested_chapters') or '待用户指定'}", f"- 摘要：{analysis.get('summary') or '无'}", ""]
    for title, key, field in (
        ("人物", "characters", "name"),
        ("人物关系", "relationships", "pair"),
        ("情节线", "plot_lines", "name"),
        ("场景", "scenes", "name"),
        ("关键事件", "key_events", "event"),
    ):
        lines.append(f"## {title}")
        rows = analysis.get(key) or []
        if not rows:
            lines.append("- 暂无")
        for item in rows:
            label = str(item.get(field) or next(iter(item.values()), ""))
            rest = "；".join(f"{k}：{v}" for k, v in item.items() if k != field and v)
            lines.append(f"- {label}" + (f"（{rest}）" if rest else ""))
        lines.append("")
    (folder / "小说分析.md").write_text("\n".join(lines), encoding="utf-8")
    log_op(project_id=pid, action="分析小说", reason=f"人物 {len(analysis.get('characters') or [])}，情节线 {len(analysis.get('plot_lines') or [])}", target="编剧台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "分析小说", f"适合范围：{analysis.get('suggested_chapters') or '未给出'}", "编剧台")
    return analysis


def analysis_view(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    return {
        "analysis": payload.get("novel_analysis") or None,
        "model": payload.get("novel_analysis_model") or None,
        "chapters": payload.get("novel_chapters") or [],
    }
