from __future__ import annotations

import re
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

TEXT_EXTS = {".txt", ".md", ".docx", ".doc"}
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


_CFB_END = 0xFFFFFFFA
_CFB_FREESECT = 0xFFFFFFFF
_CFB_FATSECT = 0xFFFFFFFD
_CFB_DIFSECT = 0xFFFFFFFC


def _cfb_streams(path: Path) -> dict[str, bytes]:
    """极简 OLE 复合文档读取器：只取 Word 97-2003 .doc 需要的流，不引入第三方库。"""
    raw = path.read_bytes()
    if len(raw) < 512:
        raise RuntimeError("doc 文件不完整")
    if raw[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise RuntimeError("不是有效的 Word 97-2003 .doc 文件")
    sector_size = 1 << struct.unpack_from("<H", raw, 0x1E)[0]
    mini_size = 1 << struct.unpack_from("<H", raw, 0x20)[0]
    first_dir = struct.unpack_from("<I", raw, 0x30)[0]
    cutoff = struct.unpack_from("<I", raw, 0x38)[0] or 4096
    first_minifat = struct.unpack_from("<I", raw, 0x3C)[0]
    num_minifat = struct.unpack_from("<I", raw, 0x40)[0]
    first_difat = struct.unpack_from("<I", raw, 0x44)[0]
    num_difat = struct.unpack_from("<I", raw, 0x48)[0]

    def sector(index: int) -> bytes:
        start = (index + 1) * sector_size
        return raw[start : start + sector_size]

    difat = list(struct.unpack_from("<109I", raw, 0x4C))
    seen_difat: set[int] = set()
    current = first_difat
    while current not in {_CFB_END, _CFB_FREESECT} and current not in seen_difat and len(seen_difat) <= max(num_difat, 1) + 4:
        seen_difat.add(current)
        chunk = sector(current)
        if len(chunk) < sector_size:
            break
        entries = struct.unpack_from(f"<{sector_size // 4}I", chunk, 0)
        difat.extend(entries[:-1])
        current = entries[-1]
    fat: list[int] = []
    count = 0
    for fat_sector in difat:
        if fat_sector in {_CFB_END, _CFB_FREESECT, _CFB_FATSECT, _CFB_DIFSECT}:
            continue
        chunk = sector(fat_sector)
        if len(chunk) < sector_size:
            continue
        fat.extend(struct.unpack_from(f"<{sector_size // 4}I", chunk, 0))
        count += 1
        if num_difat and count > 0 and len(fat) >= 0 and fat_sector == _CFB_END:
            break

    def chain(start: int, table: list[int], limit: int = 200000) -> list[int]:
        out: list[int] = []
        seen: set[int] = set()
        current = start
        while current not in {_CFB_END, _CFB_FREESECT} and current < len(table) and current not in seen and len(out) < limit:
            seen.add(current)
            out.append(current)
            current = table[current]
        return out

    def read_normal(start: int, size: int | None = None) -> bytes:
        data = b"".join(sector(i) for i in chain(start, fat))
        return data if size is None else data[:size]

    dir_bytes = read_normal(first_dir)
    entries: list[dict[str, Any]] = []
    for offset in range(0, len(dir_bytes) - 127, 128):
        entry = dir_bytes[offset : offset + 128]
        name_len = struct.unpack_from("<H", entry, 0x40)[0]
        name = entry[: max(0, min(name_len, 64) - 2)].decode("utf-16le", errors="ignore")
        entry_type = entry[0x42]
        start_sector = struct.unpack_from("<I", entry, 0x74)[0]
        size_lo = struct.unpack_from("<I", entry, 0x78)[0]
        size_hi = struct.unpack_from("<I", entry, 0x7C)[0] if entry_type == 5 else 0
        entries.append(
            {
                "name": name,
                "type": entry_type,
                "start": start_sector,
                "size": size_lo if not size_hi else size_lo,
            }
        )
    if not entries:
        raise RuntimeError("doc 目录读不出来")
    root = entries[0]
    mini_stream = read_normal(root["start"], root["size"]) if root["start"] not in {_CFB_END, _CFB_FREESECT} else b""
    mini_fat: list[int] = []
    if first_minifat not in {_CFB_END, _CFB_FREESECT}:
        mini_raw = read_normal(first_minifat)
        mini_fat = list(struct.unpack_from(f"<{len(mini_raw) // 4}I", mini_raw, 0)) if mini_raw else []

    def read_mini(start: int, size: int) -> bytes:
        chunks: list[bytes] = []
        current = start
        seen: set[int] = set()
        while current not in {_CFB_END, _CFB_FREESECT} and current < len(mini_fat) and current not in seen and len(chunks) * mini_size < size + mini_size:
            seen.add(current)
            start_off = current * mini_size
            chunks.append(mini_stream[start_off : start_off + mini_size])
            current = mini_fat[current]
        return b"".join(chunks)[:size]

    streams: dict[str, bytes] = {}
    for entry in entries:
        if entry["type"] != 2 or not entry["name"]:
            continue
        size = int(entry["size"] or 0)
        if size <= 0:
            streams[entry["name"]] = b""
            continue
        if size < cutoff and mini_stream:
            streams[entry["name"]] = read_mini(entry["start"], size)
        else:
            streams[entry["name"]] = read_normal(entry["start"], size)
    return streams


def _clean_doc_text(text: str) -> str:
    text = text.replace("\r", "\n").replace("\x07", "\t").replace("\x0b", "\n").replace("\x0c", "\n")
    text = re.sub(r"[\x00-\x08\x0e-\x1f]", "", text)
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def _doc_binary_text(path: Path) -> str:
    """直接解析 Word 97-2003 二进制 .doc（OLE 复合文档 + 片段表）。"""
    streams = _cfb_streams(path)
    word = streams.get("WordDocument")
    if not word or len(word) < 0x200:
        raise RuntimeError("doc 里没有正文流")
    flags = struct.unpack_from("<H", word, 0x0A)[0]
    table_name = "1Table" if (flags & 0x0200) else "0Table"
    table = streams.get(table_name)
    if not table:
        raise RuntimeError("doc 里没有表格流")
    ccp_text = struct.unpack_from("<I", word, 0x4C)[0] if len(word) >= 0x50 else 0
    fc_clx = struct.unpack_from("<I", word, 0x01A2)[0]
    lcb_clx = struct.unpack_from("<I", word, 0x01A6)[0]
    clx = table[fc_clx : fc_clx + lcb_clx]
    if not clx:
        raise RuntimeError("doc 片段表为空")
    pos = 0
    while pos < len(clx) and clx[pos] == 0x01:
        if pos + 3 > len(clx):
            break
        cb = struct.unpack_from("<H", clx, pos + 1)[0]
        pos += 3 + cb
    if pos + 5 > len(clx) or clx[pos] != 0x02:
        raise RuntimeError("doc 片段表格式不支持")
    lcb = struct.unpack_from("<I", clx, pos + 1)[0]
    plc = clx[pos + 5 : pos + 5 + lcb]
    if len(plc) < 4:
        raise RuntimeError("doc 片段表不完整")
    pieces = (len(plc) - 4) // 12
    if pieces <= 0:
        raise RuntimeError("doc 片段表没有文本片段")
    cps = struct.unpack_from(f"<{pieces + 1}I", plc, 0)
    pcd_base = 4 * (pieces + 1)
    out: list[str] = []
    limit_cp = ccp_text if 0 < ccp_text <= cps[-1] else cps[-1]
    for index in range(pieces):
        cp_start, cp_end = cps[index], cps[index + 1]
        if cp_start >= limit_cp:
            break
        cp_end = min(cp_end, limit_cp)
        count = cp_end - cp_start
        if count <= 0:
            continue
        pcd = plc[pcd_base + index * 8 : pcd_base + index * 8 + 8]
        if len(pcd) < 8:
            break
        fc = struct.unpack_from("<I", pcd, 2)[0]
        if fc & 0x40000000:
            offset = (fc & 0x3FFFFFFF) // 2
            chunk = word[offset : offset + count]
            try:
                text = chunk.decode("gb18030")
            except UnicodeDecodeError:
                text = chunk.decode("cp1252", errors="ignore")
        else:
            offset = fc & 0x3FFFFFFF
            chunk = word[offset : offset + count * 2]
            text = chunk.decode("utf-16le", errors="ignore")
        out.append(text)
    result = _clean_doc_text("".join(out))
    if result:
        return result
    raise RuntimeError("doc 里没有读到正文")


def _doc_word_com_text(path: Path) -> str:
    """备用：调用本机 Word COM 读取 .doc（仅 Windows 且装有 Word 时可用）。"""
    script = "\n".join(
        [
            "$ErrorActionPreference='Stop'",
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8",
            "$w=New-Object -ComObject Word.Application",
            "$w.Visible=$false; $w.DisplayAlerts=0",
            "try {",
            "  $d=$w.Documents.Open($args[0], $false, $true)",
            "  $t=$d.Content.Text",
            "  $d.Close($false)",
            "  $t",
            "} finally {",
            "  $w.Quit()",
            "}",
        ]
    )
    with tempfile.TemporaryDirectory(prefix="qianmu-doc-") as folder:
        script_path = Path(folder) / "read-doc.ps1"
        script_path.write_text(script, encoding="utf-8-sig")
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path), str(path)],
                capture_output=True,
                timeout=60,
            )
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("doc 文件读不出来，请另存为 .docx 再导入") from exc
    output = proc.stdout.decode("utf-8", errors="ignore")
    cleaned = _clean_doc_text(output)
    if not cleaned:
        raise RuntimeError("doc 文件读不出来，请另存为 .docx 再导入")
    return cleaned


def _doc_text(path: Path) -> str:
    try:
        return _doc_binary_text(path)
    except Exception as binary_exc:  # noqa: BLE001
        try:
            return _doc_word_com_text(path)
        except Exception:  # noqa: BLE001
            raise RuntimeError("旧版 .doc 读不出来，请用 Word 另存为 .docx 再导入") from binary_exc


def extract_text(path: Path, filename: str = "") -> str:
    suffix = Path(filename or path.name).suffix.lower()
    if suffix not in TEXT_EXTS:
        raise RuntimeError("只支持导入 .txt、.md、.docx 或 .doc")
    if not path.is_file() or path.stat().st_size < 1:
        raise RuntimeError("文件是空的或者不存在")
    if suffix == ".docx":
        text = _docx_text(path)
    elif suffix == ".doc":
        text = _doc_text(path)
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
