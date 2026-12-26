from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

TEXT_EXTS = {".txt", ".md", ".docx"}
CHAPTER_RE = re.compile(
    r"^\s*(第\s*[0-9零一二三四五六七八九十百千两]+\s*[章节回卷集篇部]|chapter\s+\d+|楔子|序章|尾声|番外\s*[0-9一二三四五六七八九十]*)",
    re.IGNORECASE,
)


def _docx_text(path: Path) -> str:
    """不依赖 python-docx，直接读取 docx 里的 word/document.xml。"""
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            target = next((name for name in names if name.lower() == "word/document.xml"), "")
            if not target:
                raise RuntimeError("这个 docx 里没有正文文件")
            xml = archive.read(target)
    except zipfile.BadZipFile as exc:
        raise RuntimeError("docx 文件打不开，请确认是有效的 Word 文档") from exc
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise RuntimeError("docx 正文读不出来") from exc
    w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    lines: list[str] = []
    for para in root.iter(f"{{{w_ns}}}p"):
        texts = []
        for node in para.iter():
            tag = node.tag.split("}")[-1]
            if tag == "t" and node.text:
                texts.append(node.text)
            elif tag == "tab":
                texts.append("\t")
            elif tag == "br":
                texts.append("\n")
        line = "".join(texts).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def extract_text(path: Path, filename: str = "") -> str:
    suffix = Path(filename or path.name).suffix.lower()
    if suffix not in TEXT_EXTS:
        raise RuntimeError("只支持导入 .txt、.md 或 .docx")
    if not path.is_file() or path.stat().st_size < 1:
        raise RuntimeError("文件是空的或者不存在")
    if suffix == ".docx":
        text = _docx_text(path)
    else:
        raw = path.read_bytes()
        text = ""
        for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if not text:
            raise RuntimeError("文本编码读不出来，请另存为 UTF-8 再导入")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise RuntimeError("文件里没有可读的文字")
    return text


def split_chapters(text: str) -> list[dict[str, Any]]:
    """按章节标题切分长篇小说；找不到章节标题时整篇作为一章。"""
    lines = text.split("\n")
    starts: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        compact = stripped.strip("#* ").strip()
        if len(compact) > 40:
            continue
        if CHAPTER_RE.match(compact):
            starts.append((index, compact))
    if not starts:
        return [{"index": 0, "title": "全文", "text": text.strip(), "chars": len(text.strip())}]
    if starts[0][0] > 0:
        head = "\n".join(lines[: starts[0][0]]).strip()
        if head and len(head) > 20:
            starts.insert(0, (0, "开篇"))
    chapters: list[dict[str, Any]] = []
    for pos, (line_index, title) in enumerate(starts):
        end = starts[pos + 1][0] if pos + 1 < len(starts) else len(lines)
        body = "\n".join(lines[line_index:end]).strip()
        if not body:
            continue
        chapters.append({"index": len(chapters), "title": title, "text": body, "chars": len(body)})
    return chapters or [{"index": 0, "title": "全文", "text": text.strip(), "chars": len(text.strip())}]


def _clean_placement(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "enabled": bool(raw.get("enabled", True)),
        "brand": str(raw.get("brand") or "").strip(),
        "product": str(raw.get("product") or "").strip(),
        "allowed": str(raw.get("allowed") or "").strip(),
        "required_text": str(raw.get("required_text") or "").strip(),
        "forbidden": str(raw.get("forbidden") or "").strip(),
        "target": str(raw.get("target") or "").strip(),
        "note": str(raw.get("note") or "").strip(),
    }


def _clean_print_spec(raw: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in ("width_mm", "height_mm", "bleed_mm"):
        value = raw.get(key)
        if value in (None, ""):
            result[key] = None
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise RuntimeError("印刷尺寸和出血要填数字（毫米）")
        if number <= 0:
            raise RuntimeError("印刷尺寸和出血要大于 0 毫米")
        result[key] = round(number, 2)
    return result


def apply_intake(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    """把开始创作时的输入方式、导入稿、客户简报和导入章节写进作品。"""
    from pipeline import project as proj

    row = proj._payload(pid)
    payload = row["payload"]
    work_kind = str(row.get("kind") or "promo")
    mode = str(body.get("input_mode") or payload.get("input_mode") or "idea").strip()
    if mode not in {"idea", "novel", "script", "brief"}:
        raise RuntimeError("输入方式只能是想法、导入小说、导入现成剧本或文案、客户简报")
    if mode == "brief" and work_kind != "promo":
        raise RuntimeError("只有宣传广告可以从客户简报开始")
    payload["input_mode"] = mode
    if body.get("idea") is not None:
        payload["idea"] = str(body.get("idea"))
    if body.get("client_brief") is not None:
        payload["client_brief"] = str(body.get("client_brief"))
    if body.get("imported_script") is not None:
        text = str(body.get("imported_script")).strip()
        if text:
            payload["imported_script"] = text
            payload["imported_confirmed"] = False
            payload["script"] = text
            payload["script_confirmed"] = False
            payload["preview_confirmed"] = False
            payload["film_confirmed"] = False
            payload["film_file"] = ""
            payload["preview_file"] = ""
            payload["last_error"] = ""
            (proj._dir(pid) / "导入稿.md").write_text(text, encoding="utf-8")
    novel_name = str(body.get("novel_name") or "").strip()
    if novel_name:
        payload["novel_name"] = novel_name
    chapters = body.get("chapters")
    if isinstance(chapters, list) and chapters:
        clean = []
        for item in chapters:
            if not isinstance(item, dict):
                continue
            clean.append(
                {
                    "index": int(item.get("index") or len(clean)),
                    "title": str(item.get("title") or f"第 {len(clean) + 1} 章"),
                    "text": str(item.get("text") or ""),
                    "chars": int(item.get("chars") or len(str(item.get("text") or ""))),
                }
            )
        payload["novel_chapters"] = clean
        payload["novel_chapter_index"] = int(body.get("novel_chapter_index") or 0)
        if clean:
            selected = clean[min(max(int(payload["novel_chapter_index"]), 0), len(clean) - 1)]
            payload["novel"] = selected["text"]
            payload["novel_chapter_title"] = selected["title"]
    if isinstance(body.get("brand_placement"), dict):
        if work_kind in {"drama", "anime"}:
            payload["brand_placement"] = _clean_placement(body["brand_placement"])
        else:
            raise RuntimeError("只有剧情影像和动画动漫可以填写品牌植入")
    for key in ("episodes", "scenes", "pages"):
        if body.get(key) is not None:
            try:
                payload[key] = max(1, min(60, int(body.get(key) or 1)))
            except (TypeError, ValueError) as exc:
                raise RuntimeError("场次、集数或页数要填正整数") from exc
    if isinstance(body.get("print_spec"), dict):
        payload["print_spec"] = _clean_print_spec(body["print_spec"])
    source_text = (
        payload.get("idea")
        or payload.get("imported_script")
        or payload.get("client_brief")
        or payload.get("novel")
        or ""
    )
    (proj._dir(pid) / "输入.md").write_text(str(source_text), encoding="utf-8")
    proj._persist(row, payload, row.get("step") or "input", row.get("status") or "起草")
    try:
        from pipeline import units as unit_lib

        fresh = proj.project_view(pid).get("payload") or {}
        cfg = unit_lib.unit_config(work_kind, str(proj.project_view(pid).get("subtype") or ""))
        if cfg["mode"] != "single":
            count = fresh.get(cfg["count_key"])
            if count and not fresh.get("script_confirmed"):
                unit_lib.update_unit_count(pid, int(count))
            else:
                unit_lib.ensure_units(pid)
    except Exception:  # noqa: BLE001
        pass
    return proj.project_view(pid)


def load_chapter(pid: str, index: int) -> dict[str, Any]:
    from pipeline import project as proj

    row = proj._payload(pid)
    payload = row["payload"]
    chapters = payload.get("novel_chapters") or []
    if not chapters:
        raise RuntimeError("还没有导入过小说章节")
    if index < 0 or index >= len(chapters):
        raise RuntimeError("没有这一章")
    chapter = chapters[index]
    payload["novel_chapter_index"] = index
    payload["novel_chapter_title"] = chapter.get("title") or f"第 {index + 1} 章"
    payload["novel"] = chapter.get("text") or ""
    payload["imported_chapter_used"] = True
    proj._persist(row, payload, row.get("step") or "input", row.get("status") or "起草")
    return proj.project_view(pid)


def placement_block(payload: dict[str, Any]) -> str:
    placement = payload.get("brand_placement") or {}
    if not placement or not placement.get("enabled") or not str(placement.get("brand") or "").strip():
        return ""
    lines = [
        "【品牌植入要求】",
        f"- 品牌名：{placement.get('brand')}",
        f"- 产品或服务：{placement.get('product') or '未填写'}",
        f"- 允许露出的方式：{placement.get('allowed') or '未填写'}",
        f"- 必须出现的名称或原句：{placement.get('required_text') or '未填写'}",
        f"- 不能出现的表述或画面：{placement.get('forbidden') or '未填写'}",
        f"- 希望落在哪一场或哪一集：{placement.get('target') or '未指定'}",
        f"- 备注：{placement.get('note') or '无'}",
        "植入只落在已写明的场次、动作、道具、环境字或对白。先有人物要做成的事，再安排品牌。"
        "删掉植入后，这一场的冲突、钩子或人物选择仍应成立。禁止为露出改掉已确认的人物动机、关系、开头钩子、结尾悬念和长期情节线。"
        "角色不念卖点、口号或行动号召，除非确认稿写明这句就是剧情对白且所有者已确认原句。同一场只放一处主要露出。"
        "剧情作品默认不接品牌片尾和行动号召。",
    ]
    return "\n".join(lines)


def placement_for_confirmation(payload: dict[str, Any]) -> list[str]:
    placement = payload.get("brand_placement") or {}
    if not placement or not placement.get("enabled") or not str(placement.get("brand") or "").strip():
        return []
    script = str(payload.get("script") or "")
    notes = [
        f"植入品牌：{placement.get('brand')}；产品或服务：{placement.get('product') or '未填写'}；"
        f"方式：{placement.get('allowed') or '按策划'}；落点：{placement.get('target') or '按确认稿'}"
    ]
    required = str(placement.get("required_text") or "").strip()
    if required and required in script:
        notes.append(f"必须出现的原句已出现在确认稿：{required}")
    elif required:
        notes.append(f"提醒：必须出现的原句「{required}」还没有出现在确认稿里。")
    forbidden = [word.strip() for word in re.split(r"[,，、;；\n]", str(placement.get("forbidden") or "")) if word.strip()]
    hit = [word for word in forbidden if word in script]
    if hit:
        notes.append("提醒：确认稿出现植入清单禁止的表述：" + "、".join(hit))
    if placement.get("brand") and placement.get("brand") not in script:
        notes.append(f"提醒：确认稿正文还没有出现品牌名「{placement.get('brand')}」。")
    return notes
