from __future__ import annotations

import json
import re
from typing import Any

from app.db import log_op, now
from pipeline import project as proj
from writer.engine import call_writer

# 每次模型调用处理的原文上限（按字符）。超过就分段，不把后面的内容直接丢掉。
CHUNK_CHARS = 6000
# 单次分析最多调用模型的次数。超过上限的章节会如实写成未分析，不假装已经分析全书。
MAX_CALLS = 80


def _clean_chapters(payload: dict[str, Any]) -> list[dict[str, Any]]:
    raw = payload.get("novel_chapters") or []
    chapters: list[dict[str, Any]] = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            chapters.append(
                {
                    "index": len(chapters),
                    "title": str(item.get("title") or f"第 {len(chapters) + 1} 章").strip(),
                    "text": text,
                    "chars": len(text),
                }
            )
    if chapters:
        return chapters
    text = str(payload.get("novel") or payload.get("idea") or payload.get("imported_script") or "").strip()
    if not text:
        return []
    try:
        from pipeline.intake import split_chapters

        return [
            {"index": idx, "title": str(ch.get("title") or f"第 {idx + 1} 章"), "text": str(ch.get("text") or ""), "chars": len(str(ch.get("text") or ""))}
            for idx, ch in enumerate(split_chapters(text))
        ]
    except Exception:  # noqa: BLE001
        return [{"index": 0, "title": "全文", "text": text, "chars": len(text)}]


def _chunks(text: str, size: int = CHUNK_CHARS) -> list[str]:
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []
    # 尽量在段落或句末断开，减少把一个句子劈开
    parts: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):
            window = text[start:end]
            cut = -1
            for mark in ("\n\n", "\n", "。", "！", "？", "；"):
                pos = window.rfind(mark)
                if pos >= size // 2:
                    cut = pos + len(mark)
                    break
            if cut <= 0:
                cut = end - start
            end = start + cut
        piece = text[start:end].strip()
        if piece:
            parts.append(piece)
        start = end
    return parts


LIST_KEYS = {
    "characters": ("name", "desc"),
    "relationships": ("pair", "relation", "note"),
    "plot_lines": ("name", "desc"),
    "scenes": ("name", "desc"),
    "key_events": ("event",),
}


def _list_of(value: Any, keys: tuple[str, ...]) -> list[dict[str, str]]:
    if isinstance(value, str):
        value = [part.strip() for part in re.split(r"[,，、;；\n]", value) if part.strip()]
    result: list[dict[str, str]] = []
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                row = {key: str(item.get(key) or "").strip() for key in keys if item.get(key) not in (None, "")}
                if row:
                    result.append(row)
            elif str(item).strip():
                result.append({keys[0]: str(item).strip()})
    return result


def _adapt_value(raw: dict[str, Any]) -> float:
    for key in ("adapt_value", "adapt_score", "adaptability"):
        if key in raw:
            try:
                return max(0.0, min(10.0, float(raw.get(key))))
            except (TypeError, ValueError):
                pass
    return 0.0


def _normalize_chunk(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "characters": _list_of(raw.get("characters"), LIST_KEYS["characters"]),
        "relationships": [
            {**row, "pair": _merge_pairs([row.get("pair") or ""]) or str(row.get("pair") or "")}
            for row in _list_of(raw.get("relationships"), LIST_KEYS["relationships"])
        ],
        "plot_lines": _list_of(raw.get("plot_lines"), LIST_KEYS["plot_lines"]),
        "scenes": _list_of(raw.get("scenes"), LIST_KEYS["scenes"]),
        "key_events": _list_of(raw.get("key_events"), LIST_KEYS["key_events"]),
        "summary": str(raw.get("summary") or "").strip(),
        "adapt_value": _adapt_value(raw),
    }


def _merge_terms(values: list[str]) -> str:
    seen: list[str] = []
    for value in values:
        text = str(value or "").strip(" ，。；;")
        if not text:
            continue
        for piece in re.split(r"[；;\n]+", text):
            piece = piece.strip(" ，。")
            if piece and all(piece != old and piece not in old for old in seen):
                seen.append(piece)
    return "；".join(seen)[:400]


def _merge_pairs(tokens: list[str]) -> str:
    seen: list[str] = []
    for token in tokens:
        for piece in re.split(r"[,，、/\-—]+", str(token or "")):
            piece = piece.strip()
            if piece and piece not in seen:
                seen.append(piece)
    # 人物关系与顺序无关：林夏-老周 和 老周-林夏 合并成同一条
    if len(seen) >= 2:
        seen = sorted(seen[:2])
    return "-".join(seen[:2])


def _merge_rows(rows: list[dict[str, Any]], key_fields: tuple[str, ...], identity_fields: tuple[str, ...], chapter_title: str = "") -> list[dict[str, Any]]:
    table: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for row in rows:
        identity = "|".join(str(row.get(field) or "").strip() for field in identity_fields)
        if not identity or identity == "|":
            continue
        if identity not in table:
            item = {field: str(row.get(field) or "").strip() for field in key_fields if str(row.get(field) or "").strip()}
            table[identity] = item
            order.append(identity)
            continue
        existing = table[identity]
        for field in key_fields:
            if str(row.get(field) or "").strip():
                existing[field] = _merge_terms([existing.get(field) or "", str(row.get(field) or "")])[:400]
    result: list[dict[str, Any]] = []
    for identity in order:
        item = dict(table[identity])
        if identity_fields == ("pair",) and item.get("pair"):
            item["pair"] = _merge_pairs([item["pair"]])
        if chapter_title and any(field in ("name", "pair") for field in identity_fields):
            item["chapters"] = chapter_title
        result.append(item)
    return result


def _merge_chapters(per_chunk: list[dict[str, Any]], chapter_title: str) -> dict[str, Any]:
    """把一章内多个分块的抽取结果合并成这一章的分析。"""
    merged = {
        "characters": _merge_rows([row for chunk in per_chunk for row in (chunk.get("characters") or [])], ("name", "desc"), ("name",), chapter_title),
        "relationships": _merge_rows([row for chunk in per_chunk for row in (chunk.get("relationships") or [])], ("pair", "relation", "note"), ("pair",), chapter_title),
        "plot_lines": _merge_rows([row for chunk in per_chunk for row in (chunk.get("plot_lines") or [])], ("name", "desc"), ("name",), chapter_title),
        "scenes": _merge_rows([row for chunk in per_chunk for row in (chunk.get("scenes") or [])], ("name", "desc"), ("name",), chapter_title),
        "key_events": _merge_rows([row for chunk in per_chunk for row in (chunk.get("key_events") or [])], ("event",), ("event",), chapter_title),
    }
    merged["summary"] = _merge_terms([chunk.get("summary") or "" for chunk in per_chunk])[:600]
    merged["adapt_value"] = max([float(chunk.get("adapt_value") or 0) for chunk in per_chunk] or [0.0])
    return merged


FALLBACK_NAME_RE = re.compile(r"(?:^|[，。！？；：、\n“”\"'\s])([\u4e00-\u9fff]{2,3}?)(?:[\u4e00-\u9fff]{0,4}?)[说道问答笑哭喊叫]")
FALLBACK_SKIP = {"他们", "她们", "众人", "大家", "有人", "别人", "自己", "对方", "这人", "那人", "两人", "三人"}


def _fallback_chapter(chapter: dict[str, Any]) -> dict[str, Any]:
    text = str(chapter.get("text") or "")
    names: list[str] = []
    for found in FALLBACK_NAME_RE.findall(text):
        if found not in names and found not in FALLBACK_SKIP and not any(word in found for word in ("里", "上", "下", "中", "时", "着", "了", "的", "地", "边", "口")):
            names.append(found)
    return {
        "characters": [{"name": name, "desc": "从原文称呼中列出，待核对"} for name in names[:10]],
        "relationships": [],
        "plot_lines": [],
        "scenes": [],
        "key_events": [],
        "summary": text[:160],
        "adapt_value": 0.0,
    }


def _ask_chapter(
    writer_kind: str,
    pid: str,
    chapter: dict[str, Any],
    chunk_texts: list[str],
    chapter_range: str,
) -> dict[str, Any]:
    total = len(chunk_texts)
    chunk_results: list[dict[str, Any]] = []
    for index, chunk in enumerate(chunk_texts, start=1):
        prompt = (
            "请只分析下面这一章的这一段原文，输出 JSON 对象，不要解释。字段：\n"
            "characters: [{name, desc}]，本段出现的人物和简介；\n"
            "relationships: [{pair, relation, note}]，人物关系；\n"
            "plot_lines: [{name, desc}]，情节线；\n"
            "scenes: [{name, desc}]，场景；\n"
            "key_events: [{event}]，关键事件；\n"
            "summary: 本段一句话摘要；\n"
            "adapt_value: 0 到 10 的数字，表示这一段是否适合优先改编（冲突、钩子、人物出场越集中越高）。\n"
            f"章节：{chapter.get('title')}（共 {total} 段，这是第 {index} 段）\n"
            + (f"用户希望优先改编的范围：{chapter_range}\n" if chapter_range else "")
            + "只依据原文，不编造没有出现的设定、人物和事件。\n原文：\n"
            + chunk
        )
        result = call_writer(
            writer_kind,
            "成片档",
            f"小说分析-{chapter.get('title')}-{index}",
            prompt,
            pid,
            use_method=False,
            system="你是千幕小说分析助手。只输出 JSON 对象，不要解释。",
        )
        match = re.search(r"\{[\s\S]*\}", result.get("text") or "")
        parsed = json.loads(match.group(0)) if match else None
        if not isinstance(parsed, dict):
            raise RuntimeError("模型没有返回可用的分析结果")
        chunk_results.append({**_normalize_chunk(parsed), "provider": result.get("provider"), "model": result.get("model")})
    return {
        "result": _merge_chapters(chunk_results, str(chapter.get("title") or "")),
        "provider": chunk_results[-1].get("provider") or "",
        "model": chunk_results[-1].get("model") or "",
        "chunks": total,
    }


def _chapter_range_text(chapters: list[dict[str, Any]], selected: list[dict[str, Any]]) -> str:
    if not chapters or not selected:
        return ""
    order = {str(item.get("title")): idx for idx, item in enumerate(chapters)}
    picked = [item for item in selected if str(item.get("title")) in order]
    if not picked:
        return ""
    picked_titles = sorted({str(item.get("title")) for item in picked}, key=lambda name: order.get(name, 999))
    first = picked_titles[0]
    last = picked_titles[-1]
    if first == last:
        return f"{first}（共 1 章）"
    return f"{first} 到 {last}（共 {len(picked_titles)} 章）"


def analyze_novel(pid: str, chapter_range: str = "") -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row["payload"]
    chapters = _clean_chapters(payload)
    if not chapters:
        raise RuntimeError("这部作品还没有导入小说，不能分析")
    kind = str(row.get("kind") or "promo")
    writer_kind = kind if kind in {"promo", "drama", "graphic", "social"} else "drama"

    merged = {key: [] for key in LIST_KEYS}
    chapter_reports: list[dict[str, Any]] = []
    failed_chapters: list[dict[str, Any]] = []
    calls = 0
    total_chunks = 0
    chars_total = sum(int(item.get("chars") or len(str(item.get("text") or ""))) for item in chapters)
    chars_processed = 0
    model_notes: list[str] = []
    provider = ""
    model = ""
    pending_chapters: list[dict[str, Any]] = []
    skipped_by_limit: list[dict[str, Any]] = []

    for chapter in chapters:
        title = str(chapter.get("title") or f"第 {chapter.get('index', 0) + 1} 章")
        chunk_texts = _chunks(str(chapter.get("text") or ""))
        if not chunk_texts:
            chapter_reports.append({"index": chapter.get("index"), "title": title, "chars": chapter.get("chars") or 0, "status": "空章", "chunks": 0})
            continue
        if calls + len(chunk_texts) > MAX_CALLS:
            skipped_by_limit.append({"title": title, "chars": chapter.get("chars") or 0})
            chapter_reports.append(
                {
                    "index": chapter.get("index"),
                    "title": title,
                    "chars": chapter.get("chars") or 0,
                    "status": "超过分析上限未分析",
                    "chunks": len(chunk_texts),
                }
            )
            continue
        try:
            calls += len(chunk_texts)
            total_chunks += len(chunk_texts)
            asked = _ask_chapter(writer_kind, pid, chapter, chunk_texts, chapter_range)
            result = asked["result"]
            provider = provider or asked.get("provider") or ""
            model = model or asked.get("model") or ""
            chars_processed += int(chapter.get("chars") or len(str(chapter.get("text") or "")))
            merged["characters"].extend(result["characters"])
            merged["relationships"].extend(result["relationships"])
            merged["plot_lines"].extend(result["plot_lines"])
            merged["scenes"].extend(result["scenes"])
            merged["key_events"].extend(result["key_events"])
            chapter_reports.append(
                {
                    "index": chapter.get("index"),
                    "title": title,
                    "chars": chapter.get("chars") or len(str(chapter.get("text") or "")),
                    "status": "已分析",
                    "chunks": asked["chunks"],
                    "summary": result.get("summary") or "",
                    "adapt_value": result.get("adapt_value") or 0,
                    "characters": [item.get("name") for item in result["characters"] if item.get("name")],
                    "scenes": [item.get("name") for item in result["scenes"] if item.get("name")],
                    "key_events": [item.get("event") for item in result["key_events"] if item.get("event")],
                    "relationships": result["relationships"],
                    "plot_lines": result["plot_lines"],
                }
            )
        except Exception as exc:  # noqa: BLE001
            failed_chapters.append({"title": title, "reason": _reason(exc)})
            chapter_reports.append(
                {
                    "index": chapter.get("index"),
                    "title": title,
                    "chars": chapter.get("chars") or len(str(chapter.get("text") or "")),
                    "status": "模型分析失败，待核对",
                    "chunks": len(chunk_texts),
                    "error": _reason(exc),
                }
            )
            pending_chapters.append(chapter)

    # 模型失败或超过上限的章节：保留章节和称呼列表，标注待核对，不用假结果补齐
    for chapter in pending_chapters + skipped_by_limit:
        title = str(chapter.get("title") or f"第 {chapter.get('index', 0) + 1} 章")
        fallback_rows = _fallback_chapter(chapter)["characters"]
        for item in fallback_rows:
            merged["characters"].append({**item, "chapters": title})

    merged_analysis = _merge_global(merged, chapter_reports)

    analyzed_titles = [item["title"] for item in chapter_reports if item.get("status") == "已分析"]
    failed_titles = [item["title"] for item in chapter_reports if item.get("status") == "模型分析失败，待核对"]
    skipped_titles = [item["title"] for item in chapter_reports if item.get("status") == "超过分析上限未分析"]
    analyzed_chapters = len(analyzed_titles)
    complete = analyzed_chapters == len(chapters) and not failed_titles and not skipped_titles
    coverage = {
        "total_chapters": len(chapters),
        "analyzed_chapters": analyzed_chapters,
        "failed_chapters": [{"title": item["title"], "reason": item.get("reason") or item.get("error") or "待核对"} for item in failed_chapters],
        "skipped_chapters": [{"title": item["title"], "reason": "超过单次分析上限，未调用模型"} for item in skipped_by_limit],
        "complete": complete,
        "chunks": total_chunks,
        "calls": calls,
        "chars_total": chars_total,
        "chars_processed": chars_processed,
        "note": (
            f"已逐章分析全书 {analyzed_chapters}/{len(chapters)} 章。"
            if complete
            else f"只分析了 {analyzed_chapters}/{len(chapters)} 章，未分析的部分已列出并标注待核对，不写成已经分析了全书。"
        ),
    }
    if analyzed_chapters == 0:
        coverage["note"] = "模型不可用，没有完成任何一章的模型分析；下面只是从章节标题和原文称呼列出的简要结果，全部待核对。"
    # 适合先改编的章节范围：优先取模型给出的章节适配度高的章节
    scored = [item for item in chapter_reports if item.get("status") == "已分析"]
    scored.sort(key=lambda item: (-float(item.get("adapt_value") or 0), -len(item.get("key_events") or []), int(item.get("index") or 0)))
    pick_count = min(len(scored), max(1, min(3, len(scored)))) if scored else 0
    selected = sorted(scored[:pick_count], key=lambda item: int(item.get("index") or 0)) if pick_count else []
    suggested = _chapter_range_text(chapters, selected)
    if not suggested:
        suggested = f"{chapters[0]['title']} 到 {chapters[min(1, len(chapters) - 1)]['title']}（待核对）" if len(chapters) > 1 else f"{chapters[0]['title']}（待核对）"

    analysis: dict[str, Any] = {
        **merged_analysis,
        "suggested_chapters": suggested,
        "suggested_reason": (
            "按各章适配度（人物出场、冲突、钩子和关键事件集中度）挑出优先改编的章节。"
            if scored
            else "模型不可用，按章节顺序给出建议范围，待核对。"
        ),
        "chapter_range": chapter_range or f"{len(chapters)} 章",
        "chapters": chapter_reports,
        "coverage": coverage,
        "fallback": "" if analyzed_chapters > 0 else "模型分析没有完成，以上只来自章节标题和原文称呼，全部待核对。",
        "updated_at": now(),
    }
    model_note = {
        "provider": provider,
        "model": model,
        "calls": calls,
        "chunks": total_chunks,
        "mode": "逐章分析并合并",
        "fallback_note": (
            "" if complete else coverage["note"]
        ),
    }
    payload["novel_analysis"] = analysis
    payload["novel_analysis_model"] = model_note
    proj._persist(row, payload, row.get("step") or "input", row.get("status") or "起草")
    folder = proj._dir(pid)
    (folder / "小说分析.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_markdown(folder, analysis)
    log_op(
        project_id=pid,
        action="分析小说",
        reason=f"逐章分析 {analyzed_chapters}/{len(chapters)} 章，人物 {len(analysis.get('characters') or [])}，情节线 {len(analysis.get('plot_lines') or [])}",
        target="编剧台",
    )
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "分析小说", f"逐章分析 {analyzed_chapters}/{len(chapters)} 章；建议范围：{analysis.get('suggested_chapters') or '未给出'}", "编剧台")
    return analysis


def _reason(exc: BaseException) -> str:
    from app.errors import user_message

    return user_message(exc, "模型分析没有完成")[:200]


def _merge_global(merged: dict[str, list[dict[str, Any]]], reports: list[dict[str, Any]]) -> dict[str, Any]:
    """把逐章结果再在全书范围去重合并。"""
    characters = _merge_rows(merged.get("characters") or [], ("name", "desc"), ("name",))
    relationships = _merge_rows(merged.get("relationships") or [], ("pair", "relation", "note"), ("pair",))
    plot_lines = _merge_rows(merged.get("plot_lines") or [], ("name", "desc"), ("name",))
    scenes = _merge_rows(merged.get("scenes") or [], ("name", "desc"), ("name",))
    key_events = _merge_rows(merged.get("key_events") or [], ("event",), ("event",))

    # 人物、场景、关系、关键事件的出场章节按逐章报告汇总
    def titles_for(name: str, bucket_key: str, row_key: str) -> list[str]:
        titles: list[str] = []
        for report in reports:
            values = report.get(bucket_key) or []
            for value in values:
                if bucket_key == "relationships" and isinstance(value, dict):
                    continue
                if str(value) == name and str(report.get("title")) not in titles:
                    titles.append(str(report.get("title")))
        return titles

    for bucket_key, rows in (("characters", characters), ("scenes", scenes)):
        for row in rows:
            name = str(row.get("name") or "")
            titles = titles_for(name, bucket_key, "name")
            for title in _split_terms(row.get("chapters")):
                if title not in titles:
                    titles.append(title)
            # 用户希望优先改编的范围提示不影响出场章节
            row["chapters"] = "、".join(titles[:12])[:300] if titles else str(row.get("chapters") or "")
    for row in relationships:
        pair = str(row.get("pair") or "")
        titles: list[str] = []
        tokens = [part.strip() for part in pair.split("-") if part.strip()]
        for report in reports:
            for rel in report.get("relationships") or []:
                pair_text = str(rel.get("pair") or "")
                if pair_text and (pair_text == pair or any(tok and tok in pair_text for tok in tokens)):
                    if str(report.get("title")) not in titles:
                        titles.append(str(report.get("title")))
        if titles:
            row["chapters"] = "、".join(titles[:12])[:300]
    for row in key_events:
        event = str(row.get("event") or "")
        titles = []
        for report in reports:
            for ev in report.get("key_events") or []:
                if str(ev) == event and str(report.get("title")) not in titles:
                    titles.append(str(report.get("title")))
        if titles:
            row["chapters"] = "、".join(titles[:12])[:300]
    summary_parts: list[str] = []
    for report in reports:
        text = str(report.get("summary") or "").strip()
        if text:
            summary_parts.append(text)
    summary = " ".join(summary_parts).strip()
    if not summary:
        summary = _merge_terms([str(row.get("desc") or "") for row in plot_lines[:3]])[:400]
    return {
        "characters": characters,
        "relationships": relationships,
        "plot_lines": plot_lines,
        "scenes": scenes,
        "key_events": key_events,
        "summary": summary[:1000],
    }


def _split_terms(value: Any) -> list[str]:
    text = str(value or "").strip()
    if not text:
        return []
    return [part.strip(" ，。；;") for part in re.split(r"[；;、\n]+", text) if part.strip(" ，。；;")]


def _write_markdown(folder: Any, analysis: dict[str, Any]) -> None:
    coverage = analysis.get("coverage") or {}
    lines = [
        "# 小说分析",
        "",
        f"更新时间：{analysis.get('updated_at') or ''}",
        "",
        f"- 分析范围：{coverage.get('note') or ''}",
        f"- 适合先改编的范围：{analysis.get('suggested_chapters') or '待用户指定'}",
        f"- 范围依据：{analysis.get('suggested_reason') or ''}",
        f"- 摘要：{analysis.get('summary') or '无'}",
        "",
    ]
    if analysis.get("fallback"):
        lines.append(f"- 注意：{analysis['fallback']}")
        lines.append("")
    lines.append("## 章节分析明细")
    lines.append("")
    for report in analysis.get("chapters") or []:
        lines.append(f"- {report.get('title')} · {report.get('status')} · {report.get('chars') or 0} 字 · {report.get('chunks') or 0} 段" + (f" · {report.get('error')}" if report.get("error") else ""))
    lines.append("")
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
    folder.joinpath("小说分析.md").write_text("\n".join(lines), encoding="utf-8")


def analysis_view(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    return {
        "analysis": payload.get("novel_analysis") or None,
        "model": payload.get("novel_analysis_model") or None,
        "chapters": payload.get("novel_chapters") or [],
    }
