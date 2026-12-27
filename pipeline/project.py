from __future__ import annotations

import json
import re
import threading
import uuid
from pathlib import Path
from typing import Any

from app.db import get_project, list_projects, log_op, now, save_project
from app.runtime_ctx import current_account, current_source
from app.errors import sanitize_visible, user_message
from app.paths import OUTPUTS, PROJECTS
from models.store import load_settings, pick_models
from pipeline.assemble import (
    burn_captions,
    burn_watermark,
    concat_clips,
    edit_engine,
    fit_clip_duration,
    media_duration,
    mux_voice,
    normalize_loudness,
    pad_audio_to,
    probe_media,
)
from pipeline.delivery import (
    content_risks,
    copy_export,
    extract_frame,
    fit_existing_clip,
    media_seconds,
    overlay_cover_text,
    safe_note,
    shot_at_time,
    spoken_text,
    write_json,
)
from pipeline.dispatch import assign_route
from pipeline.onscreen import (
    align_shot_text,
    beat_at,
    brand_from_payload,
    is_silent,
    parse_script_beats,
    parse_timed_beats,
    repair_script_titles,
    strip_type_badge_text,
)
from pipeline.picture import inspect_still_for_packaging
from pipeline.picture import make_shot_still
from pipeline.render import render_hyperframes_shot
from pipeline.runtime import claim_run, release_run, stop_requested
from pipeline.subtitles import build_timeline, cues_signature, save_proofread
from pipeline.vision_review import NO_VISION_NOTE, review_project
from pipeline.voice import dub_shots, find_voice, gpt_ready, preview_line, synthesize
from writer.engine import call_writer

LOCK = threading.Lock()
JOBS: dict[str, dict[str, Any]] = {}


def frame_size(payload: dict[str, Any], preview: bool) -> tuple[int, int, int]:
    aspect = str(payload.get("aspect") or "16:9").replace("：", ":")
    table = {
        "9:16": ((540, 960, 24), (1080, 1920, 30)),
        "9/16": ((540, 960, 24), (1080, 1920, 30)),
        "3:4": ((540, 720, 24), (1080, 1440, 30)),
        "1:1": ((720, 720, 24), (1080, 1080, 30)),
        "4:3": ((960, 720, 24), (1440, 1080, 30)),
        "16:9": ((960, 540, 24), (1920, 1080, 30)),
    }
    preview_size, final_size = table.get(aspect, table["16:9"])
    return preview_size if preview else final_size


def project_account(pid: str) -> str:
    row = get_project(pid)
    if row and row.get("account"):
        return str(row.get("account") or "local")
    return current_account()


def _dir(pid: str) -> Path:
    path = PROJECTS / project_account(pid) / pid
    path.mkdir(parents=True, exist_ok=True)
    (path / "shots").mkdir(exist_ok=True)
    (path / "versions").mkdir(exist_ok=True)
    return path


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _save_version(pid: str, name: str, text: str) -> None:
    stamp = now().replace(":", "").replace(" ", "-")
    _write(_dir(pid) / "versions" / f"{name}-{stamp}.md", text)


def _payload(pid: str) -> dict[str, Any]:
    row = get_project(pid)
    if not row:
        raise KeyError("作品不存在")
    owner = str(row.get("account") or "local")
    account = current_account()
    if owner != account:
        # 审阅人由登录中间件按「指定审阅人」放行只读；其他来源一律按作品归属拦截，避免越权
        if current_source() != "审阅":
            raise KeyError("作品不存在")
    return row


def _persist(row: dict[str, Any], payload: dict[str, Any], step: str, status: str) -> dict[str, Any]:
    # 成片确认作废时，宣发确认同时作废，旧的宣发片段记录不再可用
    if payload.get("film_confirmed") is not True:
        job = payload.get("job")
        if isinstance(job, dict) and job.get("promo_authorized"):
            job = dict(job)
            job["promo_authorized"] = False
            payload["job"] = job
        if payload.get("promo_clips"):
            payload["promo_clips"] = []
    row = dict(row)
    row["payload"] = json.dumps(payload, ensure_ascii=False)
    row["step"] = step
    row["status"] = status
    row["updated_at"] = now()
    save_project(row)
    payload_row = get_project(row["id"])
    assert payload_row
    return payload_row


def _usable_name(name: str) -> bool:
    text = (name or "").strip()
    if not text:
        return False
    compact = text.replace(" ", "").replace(",", "").replace("，", "")
    marks = sum(1 for ch in compact if ch in {"?", "？", "\ufffd"})
    if marks and marks >= max(1, len(compact) // 2):
        return False
    return not set(text) <= {"?", "？", "\ufffd", " ", ",", "，"}


def _name_from_payload(pid: str, payload: dict[str, Any], fallback: str = "") -> str:
    idea = str(payload.get("idea") or payload.get("novel") or "").strip()
    first = next((line.strip() for line in idea.splitlines() if line.strip()), "")
    if _usable_name(first):
        return first[:24]
    if _usable_name(fallback):
        return fallback.strip()
    return f"作品-{pid}"


def _writer_kind(kind: str) -> str:
    if kind in {"promo", "drama", "graphic", "social"}:
        return kind
    return "drama"


def _default_duration(kind: str) -> int:
    if kind == "graphic":
        return 8
    if kind == "promo":
        return 18
    if kind == "social":
        return 15
    return 60


def _default_style(kind: str) -> str:
    if kind == "drama":
        return "写实剧情"
    if kind == "graphic":
        return "平面构图"
    if kind == "social":
        return "社交短片"
    if kind == "anime":
        return "动画动漫"
    if kind == "three":
        return "立体展示"
    return "商业文字动效"


def _default_aspect(kind: str) -> str:
    if kind in {"drama", "social"}:
        return "9:16"
    return "16:9"


def create_project(data: dict[str, Any]) -> dict[str, Any]:
    pid = uuid.uuid4().hex[:10]
    payload_preview = {
        "idea": data.get("idea") or "",
        "novel": data.get("novel") or "",
    }
    raw_name = str(data.get("name") or "").strip()
    name = raw_name if _usable_name(raw_name) else _name_from_payload(pid, payload_preview)
    from models.store import load_settings

    settings_now = load_settings()
    default_aspect = str(settings_now.get("default_aspect") or "").strip() or _default_aspect(str(data.get("kind") or "promo"))
    payload = {
        "idea": data.get("idea") or "",
        "novel": data.get("novel") or "",
        "subtype": data.get("subtype") or "",
        "duration": data.get("duration") or _default_duration(str(data.get("kind") or "promo")),
        "style": data.get("style") or _default_style(str(data.get("kind") or "promo")),
        "aspect": data.get("aspect") or default_aspect,
        "style_template_id": data.get("style_template_id") or "",
        "style_prompt": data.get("style_prompt") or "",
        "style_single_take": bool(data.get("style_single_take")),
        "keep_single_take": bool(data.get("keep_single_take")),
        "duration_hint": data.get("duration_hint"),
        "kind": data.get("kind") or "promo",
        "director_preset": data.get("director_preset") or "",
        "director_borrow": data.get("director_borrow") or "",
        "director_borrow_dims": data.get("director_borrow_dims") or [],
        "light_preset": data.get("light_preset") or "",
        "aesthetic_preset": data.get("aesthetic_preset") or "",
        "script_confirmed": False,
        "preview_confirmed": False,
        "film_confirmed": False,
        "plan": "",
        "script": "",
        "storyboard": [],
        "shots": {},
        "notes": [],
        "tier_preview": "试看档",
        "tier_final": "成片档",
        "voice_preview_done": False,
        "voice_locked": False,
        "voice_done": False,
        "subtitles_ready": False,
        "subtitles_burned": False,
        "proofread_done": False,
        "review_notes": [],
        "client_notes": [],
        "risk_notes": [],
        "needs_recut": False,
        "needs_reproofread": False,
        "input_mode": data.get("input_mode") or "idea",
        "imported_script": "",
        "imported_confirmed": False,
        "client_brief": data.get("client_brief") or "",
        "brand_placement": {},
        "print_spec": {},
    }
    if data.get("imported_script"):
        payload["imported_script"] = str(data.get("imported_script") or "").strip()
        payload["script"] = payload["imported_script"]
        payload["input_mode"] = data.get("input_mode") or "script"
    if data.get("input_mode"):
        payload["input_mode"] = str(data.get("input_mode"))
    if data.get("episodes") is not None:
        payload["episodes"] = max(1, min(60, int(data.get("episodes") or 1)))
    if data.get("scenes") is not None:
        payload["scenes"] = max(1, min(60, int(data.get("scenes") or 1)))
    if data.get("pages") is not None:
        payload["pages"] = max(1, min(60, int(data.get("pages") or 1)))
    if isinstance(data.get("brand_placement"), dict) and data.get("brand_placement"):
        from pipeline.intake import _clean_placement

        payload["brand_placement"] = _clean_placement(data["brand_placement"])
    if isinstance(data.get("print_spec"), dict) and data.get("print_spec"):
        from pipeline.intake import _clean_print_spec

        payload["print_spec"] = _clean_print_spec(data["print_spec"])
    if isinstance(data.get("model_overrides"), dict) and data.get("model_overrides"):
        from models.store import sanitize_model_overrides

        overrides = sanitize_model_overrides(data.get("model_overrides"))
        if overrides:
            payload["model_overrides"] = overrides
    if isinstance(data.get("chapters"), list) and data.get("chapters"):
        clean_chapters = []
        for item in data["chapters"]:
            if isinstance(item, dict):
                clean_chapters.append(
                    {
                        "index": int(item.get("index") or len(clean_chapters)),
                        "title": str(item.get("title") or f"第 {len(clean_chapters) + 1} 章"),
                        "text": str(item.get("text") or ""),
                        "chars": int(item.get("chars") or len(str(item.get("text") or ""))),
                    }
                )
        if clean_chapters:
            payload["novel_chapters"] = clean_chapters
            payload["novel_chapter_index"] = int(data.get("novel_chapter_index") or 0)
            idx = max(0, min(payload["novel_chapter_index"], len(clean_chapters) - 1))
            payload["novel"] = clean_chapters[idx]["text"]
            payload["novel_chapter_title"] = clean_chapters[idx]["title"]
    if data.get("novel_name"):
        payload["novel_name"] = str(data.get("novel_name"))
    row = {
        "id": pid,
        "name": name,
        "kind": data.get("kind") or "promo",
        "subtype": data.get("subtype") or "产品广告",
        "status": "起草",
        "step": "input",
        "created_at": now(),
        "updated_at": now(),
        "payload": json.dumps(payload, ensure_ascii=False),
        "account": str(data.get("account") or current_account()),
    }
    save_project(row)
    folder = _dir(pid)
    _write(folder / "输入.md", payload["idea"] or payload["novel"])
    from pipeline.director_presets import apply_lock_to_payload, find_named_card, write_visual_bible

    named = find_named_card(str(payload.get("idea") or ""))
    if named and named.get("mechanism") and not payload.get("director_preset"):
        payload["director_preset"] = named.get("id")
    apply_lock_to_payload(payload, str(row.get("kind") or "promo"), payload)
    write_visual_bible(folder, payload, str(row.get("kind") or "promo"))
    save_project({**row, "payload": json.dumps(payload, ensure_ascii=False)})
    try:
        from pipeline.units import ensure_units

        ensure_units(pid)
    except Exception:  # noqa: BLE001
        pass
    return get_project(pid)  # type: ignore[return-value]


def write_plan_and_script(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    work_kind = str(row.get("kind") or "promo")
    subtype = str(row.get("subtype") or "")
    kind = _writer_kind(work_kind)
    input_mode = str(payload.get("input_mode") or "idea")
    source = (
        payload.get("imported_script")
        or payload.get("client_brief")
        or payload.get("idea")
        or payload.get("novel")
        or ""
    )
    if input_mode == "novel":
        source = payload.get("novel") or payload.get("novel_chapters") and payload["novel"]
    if input_mode == "brief":
        source = payload.get("client_brief") or payload.get("idea") or ""
    if input_mode == "script":
        source = payload.get("imported_script") or payload.get("script") or ""
    if not str(source).strip():
        raise RuntimeError("请先填写想法或导入小说、现成剧本或客户简报")
    unit_note = ""
    unit_index = int(payload.get("unit_index") or 0)
    units = payload.get("units") or []
    unit_label = ""
    if units and 0 <= unit_index < len(units):
        unit_label = str(units[unit_index].get("label") or "")
        unit_note = f"当前只写{unit_label}，先完成这一段再进入下一段；其他分段保留各自确认结果。"
    kind_name = {
        "promo": "宣传广告",
        "drama": "微短剧一集",
        "graphic": "海报或连环画",
        "social": "社媒视频",
        "anime": "动画动漫",
        "three": "立体内容（3D 角色）",
    }.get(work_kind, "作品")
    if work_kind == "drama":
        kind_name = {"电影": "电影", "电视剧": "电视剧", "微短剧": "微短剧一集"}.get(subtype, "微短剧一集")
    if work_kind == "promo":
        plan_need = "宣传广告必须包含卖点、受众、时长、必须出现的文字、创意概念、时长分配（开头吸引、展示卖点、结尾行动号召）、必须出现和禁止出现的表述。"
    elif work_kind == "graphic":
        plan_need = "这是海报或连环画，不要写成宣传广告或微短剧。必须写清画幅、画面主体、构图、必须出现的物件，以及纸面是否保持素面。试看画面不超过 1280x720。"
    elif work_kind == "social":
        plan_need = (
            "这是社媒视频，面向社交平台的短时长片子，不要写成微短剧一集或宣传广告。"
            "必须写清画幅、风格、时长，以及开头如何抓住观看。"
            "模板里的秒数和一镜到底只作风格参考。普通镜头尽量不超过 3 秒。"
            "只有用户明确要求保留一镜到底时，才按长镜头标明并写明连续时长。"
        )
        if payload.get("style_prompt"):
            plan_need += "下面这段是风格参考，不要照抄里面的秒数去改分镜规则。"
    elif work_kind == "anime":
        plan_need = "这是动画动漫，不要写成真人实拍宣传广告。必须包含故事梗概、角色造型、统一画风、镜头节奏和结尾钩子。"
    elif work_kind == "three" and subtype == "场景":
        plan_need = "立体内容要做 3D 场景。必须写清空间布局、主要物件、材质配色、光线氛围和三个展示视角。不要写成人物剧情或长篇台词。"
    elif work_kind == "three" and subtype == "产品展示":
        plan_need = "立体内容要做 3D 产品展示。必须写清产品外形、比例、材质配色、展示台和拍摄视角。不要写成品牌广告或长篇台词。"
    elif work_kind == "three":
        plan_need = "立体内容要做 3D 角色。必须写清角色外形、发型、服装、配色、三视图和展示动作，供角色三维建模。不要写成长篇剧情。"
    elif work_kind == "drama" and subtype == "电影":
        plan_need = "电影剧本必须包含故事梗概、分场大纲、人物小传、开头钩子和结尾收束。"
    elif work_kind == "drama" and subtype == "电视剧":
        plan_need = "电视剧必须包含剧集梗概、人物小传、分集提纲、本集钩子和结尾悬念。"
    else:
        plan_need = "微短剧必须包含分集大纲、开头钩子和结尾悬念。"
    from pipeline.intake import placement_block

    placement_text = placement_block(payload) if work_kind in {"drama", "anime"} else ""
    imported_script = ""
    if input_mode == "script":
        imported_script = str(payload.get("imported_script") or payload.get("script") or "").strip()
        if not imported_script:
            raise RuntimeError("请先导入现成剧本或文案")
    brief_text = str(payload.get("client_brief") or "").strip() if input_mode == "brief" else ""
    if input_mode == "brief" and not brief_text:
        raise RuntimeError("请先填写客户简报")
    if unit_note:
        plan_prompt_prefix = f"{unit_label}：{unit_note}\n"
    else:
        plan_prompt_prefix = ""
    plan_source = imported_script if imported_script else source
    plan_prompt = (
        f"{plan_prompt_prefix}作品类型：{kind_name}。输入：{plan_source}\n"
        f"目标时长约 {payload['duration']} 秒。风格：{payload['style']}。\n"
        f"请写出中文策划。{plan_need}"
    )
    if brief_text:
        plan_prompt += (
            "\n这是从客户简报开始的宣传广告。策划必须单列：产品、约束、必须出现的文字、不能出现的表述、"
            "卖点、受众、时长、创意概念、时长分配（开头吸引、展示卖点、结尾行动号召）。"
            "创意概念先给两三个供用户选定，选定后再写唯一脚本。\n客户简报：\n" + brief_text
        )
    if imported_script:
        plan_prompt += (
            "\n这是一份现成剧本或文案。只根据这份稿写出策划和大纲，不丢掉原稿重写成另一套。现成稿：\n"
            + imported_script[:4000]
        )
    if input_mode == "novel" and payload.get("novel_chapter_title"):
        plan_prompt += f"\n导入小说当前章节：{payload['novel_chapter_title']}。只按这一章写策划，长篇小说按章读取。"
    if placement_text:
        plan_prompt += "\n" + placement_text + "\n策划里必须单列「植入安排」：写明品牌落在哪一场、以什么动作、道具、环境或对白出现，只一处主要露出，不破坏人物动机和情节。"
    if payload.get("style_prompt"):
        plan_prompt += f"\n风格模板参考：{str(payload['style_prompt'])[:600]}"
    from pipeline.director_presets import lock_visible_text

    visible = lock_visible_text(payload.get("director_lock"))
    if visible:
        plan_prompt += f"\n全片风格只写看得见的结果：{visible}。不要写器材型号、焦段数字和光圈值。"
    art_style = payload.get("art_style") or {}
    if art_style.get("prompt_template"):
        plan_prompt += (
            f"\n已选画风预设「{art_style.get('name')}」({art_style.get('medium_label') or art_style.get('medium')})："
            f"{str(art_style.get('prompt_template'))[:400]}。{str(art_style.get('material_light') or '')[:200]}"
        )
    plan = call_writer(kind, "试看档", "策划草稿", plan_prompt, pid)
    payload["plan"] = plan["text"]
    payload["plan_model"] = {"provider": plan["provider"], "model": plan["model"], "tier": plan["tier"], "fallback_note": plan.get("fallback_note")}
    _write(_dir(pid) / "策划.md", payload["plan"])
    if imported_script:
        if payload.get("script") != imported_script:
            _save_version(pid, "剧本", str(payload.get("script") or ""))
        payload["script"] = imported_script
        payload["script_confirmed"] = False
        payload["imported_confirmed"] = False
        payload["preview_confirmed"] = False
        payload["film_confirmed"] = False
        payload["risk_notes"] = content_risks(payload["script"])
        _write(_dir(pid) / "剧本.md", payload["script"])
        result = _persist(row, payload, "script", "待确认导入稿")
        try:
            from pipeline.units import sync_current

            sync_current(pid)
        except Exception:  # noqa: BLE001
            pass
        return result
    if work_kind == "promo":
        script_prompt = (
            "根据下面策划写出确认用广告脚本。先按方法审查并改写一轮，只交一份稿。\n"
            f"策划：\n{payload['plan']}\n输入：{source}\n"
            "宣传广告脚本按镜头写出画面文字、旁白和时长。必须出现的文字要原样保留。"
            "画面文字必须写完整词句，不要用分号把一个词拆开，不要漏字。例如要写湖畔，不要写成湖；畔；要写一杯清茶，不要写成一杯清。"
            "不要把「广告」或作品类型词写进画面文字。"
        )
    elif work_kind == "graphic":
        script_prompt = (
            "根据下面策划写出确认用海报或连环画稿。先按方法审查并改写一轮，只交一份稿。\n"
            f"策划：\n{payload['plan']}\n输入：{source}\n"
            "按画面写出看得见的主体、构图和物件。海报通常一张主画面，连环画按分格写。"
            "分镜如果要茶杯，必须写清楚茶杯，不要改成圆环或色块。"
            "画面不要出现可读文字和作品类型词。确认过的字只写在后期叠字说明里。"
        )
    elif work_kind == "social":
        script_prompt = (
            "根据下面策划写出确认用社媒视频稿。先按方法审查并改写一轮，只交一份稿。\n"
            f"策划：\n{payload['plan']}\n输入：{source}\n"
            f"目标时长约 {payload['duration']} 秒。画幅：{payload.get('aspect') or '9:16'}。\n"
            "按镜头写出画面、人物动作、旁白或对白、时长。开头要能抓住观看。\n"
            "普通镜头尽量不超过 3 秒。模板写的一镜到底只作风格参考，不要按模板秒数写成一个长镜头。\n"
            + (
                "用户明确要求保留一镜到底。请按长镜头标明，并写明连续时长。\n"
                if payload.get("keep_single_take")
                else "用户没有要求保留一镜到底，不要标成长镜头。\n"
            )
            + "画面描述只写看得见的场景、人物和动作。不要把作品类型词写进画面文字，也不要让画面出现可读文字。\n"
            "画面内文字只写在后期叠字说明里。对白和旁白写完整中文句，不要漏字。"
        )
    elif work_kind == "anime":
        script_prompt = (
            "根据下面策划写出确认用动画动漫稿。先按方法审查并改写一轮，只交一份稿。\n"
            f"策划：\n{payload['plan']}\n输入：{source}\n"
            f"目标时长约 {payload['duration']} 秒。\n"
            "按镜头写出画面、人物动作、旁白或对白、时长。画风要统一，角色造型和策划一致。\n"
            "普通镜头尽量不超过 3 秒。画面描述只写看得见的场景、人物和动作。\n"
            "不要把作品类型词或品牌名写进画面文字，也不要让画面出现可读文字。\n"
            "对白和旁白写完整中文句，不要漏字。"
        )
    elif work_kind == "three" and subtype == "场景":
        script_prompt = (
            "根据下面策划写出确认用 3D 场景方案稿。先按方法审查并改写一轮，只交一份稿。\n"
            f"策划：\n{payload['plan']}\n输入：{source}\n"
            "写清空间布局、主要物件、材质配色、光线氛围和三个展示视角。只写这个 3D 场景，不要写人物剧情和长篇台词。\n"
            "不要写品牌名和作品类型词。"
        )
    elif work_kind == "three" and subtype == "产品展示":
        script_prompt = (
            "根据下面策划写出确认用 3D 产品展示方案稿。先按方法审查并改写一轮，只交一份稿。\n"
            f"策划：\n{payload['plan']}\n输入：{source}\n"
            "写清产品外形、比例、材质配色、展示台和拍摄视角。只写这个 3D 产品展示，不要写品牌名和长篇台词。"
        )
    elif work_kind == "three":
        script_prompt = (
            "根据下面策划写出确认用 3D 角色造型稿。先按方法审查并改写一轮，只交一份稿。\n"
            f"策划：\n{payload['plan']}\n输入：{source}\n"
            "写清角色外形、发型、服装、配色、三视图要求和展示动作。只写这个 3D 角色的造型和展示，不要写长篇台词和复杂剧情。\n"
            "不要写品牌名和作品类型词。"
        )
    else:
        if subtype == "电影":
            script_prompt = (
                "根据下面策划写出确认用电影分场剧本。先按方法审查并改写一轮，只交一份稿。\n"
                f"策划：\n{payload['plan']}\n输入：{source}\n"
                f"目标时长约 {payload['duration']} 秒。按场次和镜头写出画面、人物动作、画外音对白或旁白、时长。\n"
                "开头要有钩子，结尾要收束。写实对白默认做成画外音，不要写正脸长台词。\n"
                "普通镜头尽量不超过 3 秒。画面描述只写看得见的场景、人物和动作。\n"
                "不要把品牌名、作品类型词写进画面文字，也不要让画面出现可读文字。\n"
                "对白和旁白写完整中文句，不要漏字。"
            )
        elif subtype == "电视剧":
            script_prompt = (
                "根据下面策划写出确认用电视剧分集剧本。先按方法审查并改写一轮，只交一份稿。\n"
                f"策划：\n{payload['plan']}\n输入：{source}\n"
                f"目标时长约 {payload['duration']} 秒。按场次和镜头写出画面、人物动作、画外音对白或旁白、时长。\n"
                "本集开头要有钩子，结尾要有悬念。写实对白默认做成画外音，不要写正脸长台词。\n"
                "普通镜头尽量不超过 3 秒。画面描述只写看得见的场景、人物和动作。\n"
                "不要把品牌名、作品类型词写进画面文字，也不要让画面出现可读文字。\n"
                "对白和旁白写完整中文句，不要漏字。"
            )
        else:
            script_prompt = (
                "根据下面策划写出确认用第1集剧本。先按方法审查并改写一轮，只交一份稿。\n"
                f"策划：\n{payload['plan']}\n输入：{source}\n"
                f"目标时长约 {payload['duration']} 秒。开头要有钩子，结尾要有悬念。\n"
                "按镜头写出画面、人物动作、画外音对白或旁白、时长。写实对白默认做成画外音，不要写正脸长台词。\n"
                "普通镜头尽量不超过 3 秒。画面描述只写看得见的场景、人物和动作。\n"
                "不要把品牌名、作品类型词（如微短剧、短剧、广告）写进画面文字，也不要让画面出现可读文字。\n"
                "对白和旁白写完整中文句，不要漏字。"
            )
    if placement_text:
        script_prompt += (
            "\n" + placement_text
            + "\n交确认稿时把品牌植入按上面的落点写进剧本正文（正文和植入清单一起给出）。"
            "没填写植入要求时不要在剧本里植入品牌。"
        )
    if unit_label and kind in {"drama", "anime"}:
        script_prompt += f"\n当前要写的分段是：{unit_label}。只写这一段，不要把其他分段的内容写进来。"
    if brief_text:
        script_prompt += "\n按客户简报和策划写出唯一一份确认脚本，必须出现和禁止出现的表述要照策划执行。"
    script = call_writer(kind, "成片档", "确认稿", script_prompt, pid)
    payload["script"] = repair_script_titles(
        script["text"],
        payload.get("plan") or "",
        payload.get("idea") or "",
        brand_from_payload(payload, str(row.get("name") or "")),
    )
    payload["confirmed_placement"] = []
    try:
        from pipeline.units import sync_current

        sync_current(pid)
    except Exception:  # noqa: BLE001
        pass
    from pipeline.workspace import combo_options as _combo_options

    try:
        options = _combo_options(pid)
    except Exception:  # noqa: BLE001
        options = {}
    if options.get("writer_skills") or options.get("writer_templates"):
        payload["combo_writer_used"] = {
            "skills": options.get("writer_skills") or [],
            "templates": options.get("writer_templates") or [],
        }
    payload["script_model"] = {"provider": script["provider"], "model": script["model"], "tier": script["tier"], "fallback_note": script.get("fallback_note")}
    payload["script_confirmed"] = False
    payload["preview_confirmed"] = False
    payload["film_confirmed"] = False
    payload["risk_notes"] = content_risks(payload["script"])
    _write(_dir(pid) / "剧本.md", payload["script"])
    from pipeline import flows

    return _persist(row, payload, "script", flows.pending_status(work_kind, str(row.get("subtype") or "")))


def save_script(pid: str, text: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if payload.get("script"):
        _save_version(pid, "剧本", payload["script"])
    payload["script"] = repair_script_titles(
        text,
        payload.get("plan") or "",
        payload.get("idea") or "",
        brand_from_payload(payload, str(row.get("name") or "")),
    )
    payload["script_confirmed"] = False
    payload["preview_confirmed"] = False
    payload["film_confirmed"] = False
    payload["film_file"] = ""
    payload["preview_file"] = ""
    payload["character"] = {}
    payload["needs_recut"] = False
    payload["needs_reproofread"] = False
    payload["risk_notes"] = content_risks(payload["script"])
    payload["imported_confirmed"] = False
    _write(_dir(pid) / "剧本.md", payload["script"])
    saved = _persist(row, payload, "script", "待重新确认剧本")
    try:
        from pipeline.units import sync_current

        sync_current(pid)
    except Exception:  # noqa: BLE001
        pass
    return saved


def revert_script(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    versions = sorted((_dir(pid) / "versions").glob("剧本-*.md"))
    if not versions:
        raise RuntimeError("没有可退回的上一版")
    last = versions[-1]
    payload["script"] = last.read_text(encoding="utf-8")
    last.unlink()
    payload["script_confirmed"] = False
    payload["preview_confirmed"] = False
    payload["film_confirmed"] = False
    payload["film_file"] = ""
    payload["preview_file"] = ""
    payload["character"] = {}
    payload["needs_recut"] = False
    payload["needs_reproofread"] = False
    payload["risk_notes"] = content_risks(payload["script"])
    _write(_dir(pid) / "剧本.md", payload["script"])
    return _persist(row, payload, "script", "待重新确认剧本")


def confirm_script(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not (payload.get("script") or "").strip():
        raise RuntimeError("还没有可确认的稿")
    payload["script"] = repair_script_titles(
        payload["script"],
        payload.get("plan") or "",
        payload.get("idea") or "",
        brand_from_payload(payload, str(row.get("name") or "")),
    )
    folder = _dir(pid)
    work_kind = str(row.get("kind") or "promo")
    if work_kind in {"graphic", "three"}:
        # 平面作品确认的是文案/脚本，立体内容确认的是资产说明，不做配音时长对照
        payload.pop("spoken_seconds", None)
        payload.pop("spoken_probe", None)
    else:
        spoken = spoken_text(payload["script"])
        target = float(payload.get("duration") or 0)
        measured = 0.0
        if spoken:
            status = gpt_ready()
            from pipeline import tts as tts_lib

            if not status.get("ready") and not tts_lib.configured_external_model(pid):
                raise RuntimeError("还不能按真实配音对照目标时长。请先准备本机配音，或配置外部语音合成预设，再确认剧本。系统不编造语速。")
            probe = folder / "配音" / "时长对照.wav"
            info = synthesize(spoken, probe, project_id=pid)
            measured = float(info.get("seconds") or media_seconds(probe) or 0)
            payload["spoken_seconds"] = round(measured, 3)
            payload["spoken_probe"] = "配音/时长对照.wav"
            if target and measured > target + 0.15:
                payload["script_confirmed"] = False
                message = (
                    f"旁白和口播按真实配音是 {measured:.2f} 秒，超过目标时长 {target:.0f} 秒。"
                    "请先改短确认稿，再确认。系统没有改语速。"
                )
                payload["last_error"] = message
                _persist(row, payload, "script", "旁白超出目标时长")
                raise RuntimeError(message)
    payload["risk_notes"] = content_risks(payload["script"])
    if payload.get("imported_script"):
        payload["imported_confirmed"] = True
    if str(row.get("kind") or "") in {"drama", "anime"}:
        from pipeline.intake import placement_for_confirmation

        payload["placement_confirmation"] = placement_for_confirmation(payload)
    payload["script_confirmed"] = True
    if work_kind not in {"graphic", "three"}:
        payload["character"] = {}
    script_file = "文案.md" if work_kind == "graphic" and str(row.get("subtype") or "") == "海报" else ("脚本.md" if work_kind == "graphic" else "剧本.md")
    _write(folder / script_file, payload["script"])
    from pipeline import flows

    if work_kind == "graphic":
        saved = _persist(row, payload, "storyboard", flows.confirmed_status(work_kind, str(row.get("subtype") or "")))
    elif work_kind == "three":
        saved = _persist(row, payload, "character", flows.confirmed_status(work_kind, str(row.get("subtype") or "")))
    else:
        saved = _persist(row, payload, "storyboard", "已确认剧本")
    try:
        from pipeline.units import after_script_confirmed, sync_current

        sync_current(pid)
        after_script_confirmed(pid)
        return project_view(pid)
    except Exception:  # noqa: BLE001
        return saved


def _default_shots(payload: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    text = payload.get("script") or payload.get("plan") or payload.get("idea") or ""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    titles = []
    for ln in lines:
        clean = re.sub(r"^[#*\-\d\.、\s]+", "", ln)
        if 2 <= len(clean) <= 18:
            titles.append(clean)
        if len(titles) >= (6 if kind == "promo" else 24):
            break
    if len(titles) < 4:
        if kind == "promo":
            titles = ["开场吸引", "展示卖点", "再说一遍利益", "行动号召"]
        elif kind == "graphic":
            titles = ["主画面", "补充画面"]
        else:
            titles = ["开场钩子", "人物进场", "冲突出现", "结尾悬念"]
    shots = []
    duration = 2.4
    limit = 4 if kind == "graphic" else 8 if kind == "promo" else 24
    for i, title in enumerate(titles[:limit], start=1):
        shots.append(
            {
                "id": f"S{i:02d}",
                "duration": duration,
                "visual": title,
                "shot_type": "文字动效" if kind == "promo" else "风格化动画" if kind == "graphic" else "剧情表演",
                "camera": "缓推",
                "transition": "硬切",
                "dialogue": "",
                "subtitle": title,
                "overlay": False,
            }
        )
    return shots


def build_storyboard(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("script_confirmed"):
        raise RuntimeError("剧本还没有确认，后面不能正式生成")
    units = payload.get("units") or []
    if units and str(payload.get("unit_mode") or "") == "compose":
        if not payload.get("whole_composed"):
            raise RuntimeError("先把每一场或每一页的稿都确认，全部确认后系统先合成整稿，再写整片分镜")
        if not payload.get("script_confirmed"):
            raise RuntimeError("整稿还没有确认，不能写整片分镜")
    from pipeline.character3d import ensure_for_shots, needs_character_assets

    kind_now = str(row.get("kind") or "promo")
    if needs_character_assets(kind_now, payload):
        payload = ensure_for_shots(pid, payload, kind_now)
        from pipeline import flows

        row = _persist(
            row,
            payload,
            row.get("step") or "storyboard",
            row.get("status") or flows.confirmed_status(kind_now, str(row.get("subtype") or "")),
        )
        payload = row["payload"]
    kind = _writer_kind(str(row.get("kind") or "promo"))
    prompt = (
        "根据已确认稿写出分镜 JSON 数组。每项包含 id, duration, visual, shot_type, camera, transition, dialogue, subtitle。"
        "shot_type 只能是：文字动效、产品展示、信息包装、片头片尾、风格化动画、剧情表演、空镜氛围、已有素材。"
        "subtitle 只填确认稿里的画面文字原文，一条完整词句，不要用分号拼接，不要漏字，不要填写分镜说明、画面动效或制作说明。"
        "dialogue 只填确认稿里的对白或旁白原文。确认稿写明无旁白或没有对白时，dialogue 必须是空字符串，不能用画面说明顶替。"
        "visual 才写画面和动效说明。"
        "普通镜头尽量不超过 3 秒。宣传广告大约 6 到 8 个镜头。微短剧一集大约 23 到 30 个镜头。社媒视频按时长拆镜，普通镜头仍尽量不超过 3 秒。"
        "模板里的秒数和一镜到底只作风格参考，不要按模板写成超时的单镜。"
        + (
            "用户明确要求保留一镜到底，可以把对应镜头标成长镜头并写明连续时长。"
            if payload.get("keep_single_take")
            else "用户没有要求保留一镜到底，不要标成长镜头。"
        )
        + "海报通常 1 到 2 个画面，连环画按分格写。分镜要茶杯时，visual 必须写出茶杯，不能改成圆环。"
        "分镜不能丢掉确认稿里已经写明的内容。确认稿写了左格或右格的必须出现物件时，对应分镜画面必须保留这些物件。"
        "两格连环画如果一镜画出整页，左右两格的物件都要写进这一镜，不能只写其中一格。"
        "确认稿要求画面不要出字时，不要补标题，也不要写「千幕」。"
        "微短剧对白默认写成画外音。画面描述不要写品牌字，也不要写作品类型词。"
        + (
            "电影、电视剧、微短剧、动画动漫里，剧本、分镜或用户按实际内容明确需要长镜头时，这一镜可以超过 3 秒，"
            "必须在 JSON 里写明 long_shot: true 和 continuous_seconds；没有标成长镜头的普通镜头仍尽量不超过 3 秒。"
            if str(row.get("kind") or "") in {"drama", "anime"}
            else ""
        )
        + "只输出 JSON。\n"
        f"确认稿：\n{payload['script']}"
    )
    from pipeline.anti_crash import storyboard_rules_text
    from pipeline.director_presets import lock_visible_text

    prompt += storyboard_rules_text()
    visible = lock_visible_text(payload.get("director_lock"))
    if visible:
        prompt += f"全片风格锁定，看得见的结果：{visible}。"
    if payload.get("style_prompt"):
        prompt += f"风格模板只作风格参考：{str(payload['style_prompt'])[:500]}"
    art_style = payload.get("art_style") or {}
    if art_style.get("prompt_template"):
        prompt += (
            f"\n画风预设只作风格参考：{art_style.get('name')}（{art_style.get('medium_label') or art_style.get('medium')}）。"
            f"模板：{str(art_style.get('prompt_template'))[:300]}。动态建议：{str(art_style.get('motion') or '')[:120]}。"
        )
    try:
        from pipeline.motion_prompt import storyboard_hint

        hint = storyboard_hint(str(payload.get("script") or ""))
        if hint:
            prompt += hint
    except Exception:  # noqa: BLE001
        pass
    try:
        result = call_writer(kind, "成片档", "正式分镜", prompt, pid)
        parsed = None
        text = result["text"]
        match = re.search(r"\[[\s\S]*\]", text)
        if match:
            parsed = json.loads(match.group(0))
        shots = parsed if isinstance(parsed, list) and parsed else _default_shots(payload, row["kind"])
        payload["storyboard_model"] = {"provider": result["provider"], "model": result["model"], "tier": "成片档"}
    except Exception as exc:  # noqa: BLE001
        shots = _default_shots(payload, row["kind"])
        payload["storyboard_model"] = {"fallback": "模型未写出可用分镜，已按确认稿拆出文字镜头", "reason": user_message(exc, "模型没有写出可用分镜")}
    normalized = []
    script_long_ok = str(row.get("kind") or "") in {"drama", "anime"} and (
        bool(payload.get("keep_single_take")) or "长镜头" in str(payload.get("script") or "") or "一镜到底" in str(payload.get("script") or "")
    )
    for index, shot in enumerate(shots, start=1):
        item = dict(shot) if isinstance(shot, dict) else {"visual": str(shot)}
        item["id"] = str(item.get("id") or f"S{index:02d}")
        item["duration"] = _as_seconds(item.get("duration"), 2.4)
        item["visual"] = strip_type_badge_text(str(item.get("visual") or item.get("subtitle") or item["id"])).replace("同上", "")
        item["subtitle"] = strip_type_badge_text(str(item.get("subtitle") or ""))
        dialogue = str(item.get("dialogue") or "").strip()
        item["dialogue"] = "" if is_silent(dialogue) else dialogue
        wanted_long = bool(item.get("long_shot")) or (script_long_ok and item["duration"] > 3.0)
        if wanted_long:
            item["long_shot"] = True
            try:
                item["continuous_seconds"] = float(item.get("continuous_seconds") or item["duration"])
            except (TypeError, ValueError):
                item["continuous_seconds"] = item["duration"]
            item["long_shot_note"] = f"长镜头，连续 {item['continuous_seconds']} 秒，成片算一个镜头，不拆成多个镜头"
        else:
            item.pop("long_shot", None)
        normalized.append(item)
    normalized = keep_confirmed_script(str(payload.get("script") or ""), normalized, str(row.get("kind") or ""))
    route_project = {
        "kind": row["kind"],
        "style": payload.get("style"),
        "idea": payload.get("idea"),
        "combo_options": payload.get("combo_options") or {},
    }
    assigned = [assign_route(shot, route_project) for shot in normalized]
    payload["storyboard"] = assigned
    folder = _dir(pid)
    payload["storyboard"] = lock_shot_durations(payload, folder)
    payload["storyboard"] = _aligned_shots(payload, str(row.get("name") or ""), str(row.get("kind") or "promo"))
    payload["storyboard"] = lock_shot_durations(payload, folder)
    payload["shots"] = {s["id"]: {"status": "待生成", "progress": 0, "route": s["route"], "reason": s["route_reason"]} for s in payload["storyboard"]}
    from pipeline.anti_crash import complete_shot_visual, lock_assets
    from pipeline.director_presets import apply_lock_to_payload, write_visual_bible

    lock_assets(payload)
    apply_lock_to_payload(payload, str(row.get("kind") or "promo"), payload)
    payload["storyboard"] = [
        {**shot, "visual": complete_shot_visual(shot, payload)} for shot in (payload.get("storyboard") or [])
    ]
    if art_style.get("prompt_template"):
        from pipeline.art_styles import render_prompt

        styled = []
        for shot in payload["storyboard"]:
            item = dict(shot)
            subject = str(item.get("visual") or "")
            text = render_prompt(art_style, subject)
            base = str(item.get("still_prompt_extra") or "").strip()
            item["still_prompt_base"] = base
            item["style_name"] = str(art_style.get("name") or "")
            item["style_prompt"] = text
            item["style_motion"] = str(art_style.get("motion") or "")
            item["still_prompt_extra"] = (
                f"{base} 画风预设「{art_style.get('name')}」：{text}。负面：{art_style.get('negative') or '无'}。"
                "画面不要出现任何文字、汉字、字母、数字、商标、logo、水印或字幕。"
            ).strip()
            styled.append(item)
        payload["storyboard"] = styled
    _write(folder / "分镜.json", json.dumps(payload["storyboard"], ensure_ascii=False, indent=2))
    md = ["# 分镜", ""]
    for shot in payload["storyboard"]:
        md.append(f"## {shot['id']} · {shot.get('visual','')}")
        md.append(f"- 时长：{shot.get('duration')} 秒")
        md.append(f"- 画面：{shot.get('visual')}")
        if shot.get("long_shot"):
            md.append(f"- 长镜头：连续 {shot.get('continuous_seconds') or shot.get('duration')} 秒")
        md.append(f"- 路线：已由系统指定")
        md.append("")
    _write(folder / "分镜.md", "\n".join(md))
    write_visual_bible(folder, payload, str(row.get("kind") or "promo"))
    _write(folder / "镜头任务.json", json.dumps(payload["shots"], ensure_ascii=False, indent=2))
    saved = _persist(row, payload, "preview", "待试看")
    if payload.get("units"):
        try:
            from pipeline.units import plan_unit_routes

            plan_unit_routes(pid)
            return project_view(pid)
        except Exception:  # noqa: BLE001
            pass
    return saved


def _aligned_shots(payload: dict[str, Any], name: str = "", kind: str = "promo") -> list[dict[str, Any]]:
    shots = [dict(shot) for shot in (payload.get("storyboard") or [])]
    script = str(payload.get("script") or "")
    plan = str(payload.get("plan") or "")
    idea = str(payload.get("idea") or "")
    brand = brand_from_payload(payload, name) if kind == "promo" else ""
    used: set[str] = set()
    starts: list[float] = []
    start = 0.0
    for shot in shots:
        starts.append(start)
        start += float(shot.get("duration") or 2.4)
    beats = parse_script_beats(script)
    timed = parse_timed_beats(script)
    beat_groups: dict[int, list[int]] = {}
    for index, shot in enumerate(shots):
        duration = float(shot.get("duration") or 2.4)
        beat = timed[index] if kind not in {"promo", "graphic"} and index < len(timed) else beat_at(beats, starts[index] + duration / 2.0)
        key = id(beat) if beat else -1
        beat_groups.setdefault(key, []).append(index)
    aligned = []
    for index, shot in enumerate(shots):
        duration = float(shot.get("duration") or 2.4)
        beat = timed[index] if kind not in {"promo", "graphic"} and index < len(timed) else beat_at(beats, starts[index] + duration / 2.0)
        group = beat_groups.get(id(beat) if beat else -1) or [index]
        title, caption = align_shot_text(
            shot,
            script,
            starts[index],
            brand,
            used,
            plan=plan,
            idea=idea,
            beat_index=group.index(index),
            beat_count=len(group),
        )
        shot["screen_title"] = title
        shot["screen_caption"] = caption
        if caption and not str(shot.get("dialogue") or "").strip():
            shot["dialogue"] = caption
        visual = strip_type_badge_text(str(shot.get("visual") or ""))
        shot["visual"] = visual
        if is_type_title(str(shot.get("screen_title") or "")):
            shot["screen_title"] = "" if not brand else brand
        if kind not in {"promo", "graphic"}:
            screens = [item for item in ((beat or {}).get("screens") or []) if item and not is_type_title(item)]
            shot["screen_title"] = screens[0] if screens else ""
        if kind == "graphic":
            from pipeline.onscreen import screen_catalog
            from pipeline.vision_review import forbids_picture_text

            screens = screen_catalog(script)
            if forbids_picture_text(payload) or not screens:
                shot["screen_title"] = ""
                shot["screen_caption"] = ""
        aligned.append(shot)
    return aligned


def is_type_title(text: str) -> bool:
    from pipeline.onscreen import is_type_or_badge

    return is_type_or_badge(text)


def _script_panel_blocks(script: str) -> list[tuple[str, str]]:
    text = script or ""
    labels = ("左格", "右格", "左幅", "右幅")
    found: list[tuple[str, str]] = []
    for label in labels:
        match = re.search(
            rf"{label}\s*[:：]?\s*([\s\S]*?)(?=\n(?:左格|右格|左幅|右幅|画面关系|整体)\b|$)",
            text,
        )
        if match:
            found.append((label, match.group(1)))
    return found


def _panel_objects(block: str) -> list[str]:
    objects: list[str] = []
    must = re.search(r"必须出现物件：([^\n]+)", block or "")
    if must:
        for part in re.split(r"[、，,]", must.group(1)):
            item = part.strip(" 。；;")
            if item and item not in {"浅色纸面", "浅米白纸底", "纸面"} and item not in objects:
                objects.append(item)
        return objects
    subject = re.search(r"画面主体：([^\n]+)", block or "")
    if subject:
        item = subject.group(1).strip(" 。；;")
        if item:
            objects.append(item)
            return objects
    if "茶杯" in (block or "") or "杯子" in (block or ""):
        objects.append("深色茶杯" if "深色" in (block or "") or "深墨" in (block or "") else "茶杯")
    if "小山" in (block or "") or re.search(r"(?<![火])山", block or ""):
        objects.append("小山")
    return objects


def keep_confirmed_script(script: str, shots: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    if kind != "graphic":
        return shots
    blocks = _script_panel_blocks(script)
    if not blocks:
        return shots
    by_label = {label: _panel_objects(block) for label, block in blocks}
    all_objects: list[str] = []
    for objects in by_label.values():
        for item in objects:
            if item not in all_objects:
                all_objects.append(item)
    kept = []
    for shot in shots:
        item = dict(shot)
        visual = str(item.get("visual") or "")
        whole = any(word in visual for word in ("两格", "整页", "左右"))
        if whole:
            needed = all_objects
        elif any(word in visual for word in ("左格", "左幅")):
            needed = by_label.get("左格") or by_label.get("左幅") or []
        elif any(word in visual for word in ("右格", "右幅")):
            needed = by_label.get("右格") or by_label.get("右幅") or []
        else:
            needed = all_objects
        missing = [obj for obj in needed if obj and obj not in visual]
        if missing:
            extra = []
            for label, objects in by_label.items():
                lost = [obj for obj in objects if obj in missing]
                if lost:
                    extra.append(f"{label}保留" + "、".join(lost))
            item["visual"] = visual.rstrip("。") + "。" + "。".join(extra) + "。"
        kept.append(item)
    return kept


def _durations_from_storyboard_md(path: Path) -> dict[str, float]:
    if not path.exists():
        return {}
    found: dict[str, float] = {}
    current = ""
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        headed = re.match(r"^##\s+(\d+)\s+·", line)
        if headed:
            current = headed.group(1)
            continue
        timed = re.search(r"时长：\s*(\d+(?:\.\d+)?)\s*秒", line)
        if current and timed:
            found[current] = float(timed.group(1))
            current = ""
    return found


def _as_seconds(value: Any, fallback: float = 2.4) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or "").strip()
    nums = re.findall(r"\d+(?:\.\d+)?", text)
    if len(nums) >= 2:
        start = float(nums[0])
        end = float(nums[1])
        if end > start:
            return round(end - start, 3)
    if nums:
        return float(nums[0])
    return fallback


def write_review_notes_file(folder: Path, notes: list[dict[str, Any]]) -> None:
    _write(folder / "审阅意见.json", json.dumps(list(notes), ensure_ascii=False, indent=2))


def apply_pending_review_notes(notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    pending = [item for item in notes if item.get("shot_id") and not item.get("applied")]
    for item in pending:
        item["applied"] = True
    return pending


def lock_shot_durations(payload: dict[str, Any], folder: Path) -> list[dict[str, Any]]:
    """成片时长跟确认稿和分镜。配音不能改镜头时长。"""
    shots = [dict(shot) for shot in (payload.get("storyboard") or [])]
    beats = parse_timed_beats(str(payload.get("script") or ""))
    if shots and len(beats) == len(shots):
        for shot, beat in zip(shots, beats):
            shot["duration"] = round(float(beat["end"]) - float(beat["start"]), 3)
        return shots
    marked = _durations_from_storyboard_md(folder / "分镜.md")
    if shots and marked and all(str(shot.get("id") or "") in marked for shot in shots):
        for shot in shots:
            shot["duration"] = float(marked[str(shot.get("id") or "")])
    return shots


def is_black_shot(shot: dict[str, Any], kind: str = "promo") -> bool:
    visual = str(shot.get("visual") or "")
    if visual.startswith("黑场"):
        return True
    if kind in {"promo", "graphic"}:
        return False
    shot_type = str(shot.get("shot_type") or "")
    if shot_type in {"文字动效", "片头片尾"}:
        return True
    return visual.startswith("字幕切换") or visual.startswith("片名出")


def _package_existing_still(pid: str, shot: dict[str, Any], preview: bool, shot_index: int = 0) -> dict[str, Any]:
    folder = _dir(pid)
    shot_id = str(shot.get("id") or "S00")
    shot_dir = folder / "shots" / shot_id
    row = _payload(pid)
    payload = row.get("payload") or {}
    width, height, fps = frame_size(payload, preview)
    output = shot_dir / ("preview.mp4" if preview else "final.mp4")
    title = str(shot.get("screen_title") or "")
    if row.get("kind") == "promo":
        title = title or str(shot.get("subtitle") or shot_id)
    if row.get("kind") == "graphic":
        from pipeline.vision_review import forbids_picture_text

        if forbids_picture_text(payload):
            title = ""
    seconds = float(shot.get("duration") or 2.4)
    still = shot_dir / "still.png"
    if not still.exists():
        still = shot_dir / "still.jpg"
    still_path = still if still.exists() else None
    info = render_hyperframes_shot(
        output,
        title,
        "",
        seconds,
        width,
        height,
        fps,
        preview,
        shot_index,
        still_path=still_path,
        plain=str(row.get("kind") or "promo") != "promo",
        kind=str(row.get("kind") or "promo"),
    )
    return {"id": shot_id, "ok": True, "file": str(output.relative_to(folder)).replace("\\", "/"), "info": info}


def _render_one(pid: str, shot: dict[str, Any], preview: bool, shot_index: int = 0) -> dict[str, Any]:
    folder = _dir(pid)
    shot_id = str(shot.get("id") or "S00")
    shot_dir = folder / "shots" / shot_id
    shot_dir.mkdir(parents=True, exist_ok=True)
    row = _payload(pid)
    payload = row.get("payload") or {}
    width, height, fps = frame_size(payload, preview)
    output = shot_dir / ("preview.mp4" if preview else "final.mp4")
    title = str(shot.get("screen_title") or "")
    if row.get("kind") == "promo":
        title = title or str(shot.get("subtitle") or shot_id)
    if row.get("kind") == "graphic":
        from pipeline.vision_review import forbids_picture_text

        if forbids_picture_text(payload):
            title = ""
    subtitle = ""
    seconds = float(shot.get("duration") or 2.4)
    route = shot.get("route")
    live_rel = str(shot.get("live_media") or "").strip()
    if live_rel and (folder / live_rel).is_file():
        # 用户上传实拍用于这一镜：裁成镜头画幅和时长，跳过生图。
        try:
            from pipeline.delivery import fit_existing_clip

            live_src = folder / live_rel
            fitted = shot_dir / "live-fit.mp4"
            fit_existing_clip(live_src, fitted, width, height, fps)
            fit_clip_duration(fitted, output, seconds, fps=fps)
            info = {"route": "已有素材", "route_reason": "用户上传实拍用于这一镜", "engine": "本机 FFmpeg"}
            return {"id": shot_id, "ok": True, "file": str(output.relative_to(folder)).replace("\\", "/"), "info": info}
        except Exception as exc:  # noqa: BLE001
            return {"id": shot_id, "ok": False, "error": user_message(exc, "这一镜的实拍没有处理完成")}
    kind = str(row.get("kind") or "promo")
    brand = brand_from_payload(payload, str(row.get("name") or "")) if kind == "promo" else ""
    black = is_black_shot(shot, kind)
    still_path = None
    still_model = ""
    still_call = ""
    still_name = ""
    try:
        if route not in {"HyperFrames", "AI 生图生视频", "Cinetic", "Lemo-Opuscar"}:
            raise RuntimeError(f"这一期还没有接通 {route or '未指定'} 画面路线，请改用 HyperFrames、AI 生视频、Cinetic 文字动效或 Lemo-Opuscar 风格化")
        if route == "Lemo-Opuscar":
            from pipeline.lemo import render_style_clip

            clip_text = title or str(shot.get("subtitle") or "") or visual
            style_slug = str(shot.get("lemo_style") or payload.get("lemo_style") or "")
            try:
                info = render_style_clip(
                    clip_text,
                    output,
                    style_slug=style_slug,
                    width=width,
                    height=height,
                    fps=fps,
                    seconds=seconds,
                    kind=kind,
                )
                info.update(
                    {
                        "route": "Lemo-Opuscar",
                        "route_reason": "Lemo-Opuscar 风格化代码渲染（千幕 Skia 实现）",
                        "engine": info.get("engine") or "Lemo-Opuscar",
                    }
                )
                return {"id": shot_id, "ok": True, "file": str(output.relative_to(folder)).replace("\\", "/"), "info": info}
            except Exception as lemo_exc:  # noqa: BLE001
                fallback_note = f"Lemo-Opuscar 失败（{str(lemo_exc)[:120]}），已改用首帧加缓慢推拉"
                info = render_hyperframes_shot(
                    output,
                    title,
                    subtitle,
                    seconds,
                    width,
                    height,
                    fps,
                    preview,
                    shot_index,
                    still_path=None,
                    plain=kind != "promo",
                    kind=kind,
                )
                info.update({"fallback": fallback_note, "route": "HyperFrames"})
                return {"id": shot_id, "ok": True, "file": str(output.relative_to(folder)).replace("\\", "/"), "info": info}
        if route == "Cinetic":
            from pipeline.cinetic import render_text_motion_clip

            clip_text = title or str(shot.get("subtitle") or "") or visual
            try:
                info = render_text_motion_clip(
                    clip_text,
                    output,
                    width=width,
                    height=height,
                    fps=fps,
                    seconds=seconds,
                    kind=kind,
                    palette_index=shot_index,
                )
                info.update({"route": "Cinetic", "route_reason": "Cinetic 文字动效（Skia + kinetic）", "engine": info.get("engine") or "Cinetic"})
                return {"id": shot_id, "ok": True, "file": str(output.relative_to(folder)).replace("\\", "/"), "info": info}
            except Exception as cine_exc:  # noqa: BLE001
                fallback_note = f"Cinetic 失败（{str(cine_exc)[:120]}），已改用 HyperFrames 包装"
                info = render_hyperframes_shot(
                    output,
                    title,
                    subtitle,
                    seconds,
                    width,
                    height,
                    fps,
                    preview,
                    shot_index,
                    still_path=None,
                    plain=kind != "promo",
                    kind=kind,
                )
                info.update({"fallback": fallback_note, "route": "HyperFrames"})
                return {"id": shot_id, "ok": True, "file": str(output.relative_to(folder)).replace("\\", "/"), "info": info}
        if not black:
            from pipeline.character3d import character_reference

            reference = character_reference(pid, payload)
            if reference and not shot.get("still_reference"):
                shot = dict(shot)
                shot["still_reference"] = reference
            from pipeline.anti_crash import still_discipline_extra

            shot = dict(shot)
            extra = still_discipline_extra(
                shot,
                payload,
                kind=kind,
                aspect=str(payload.get("aspect") or "16:9"),
            )
            previous_extra = str(shot.get("still_prompt_extra") or "").strip()
            shot["still_prompt_extra"] = (previous_extra + " " + extra).strip()
            still = make_shot_still(
                pid,
                shot,
                preview,
                shot_dir,
                brand=brand,
                kind=kind,
                aspect=str(payload.get("aspect") or "16:9"),
            )
            still_path = still["path"]
            inspect_still_for_packaging(
                Path(still_path),
                vertical=height > width,
                preview=preview,
                square=height == width,
            )
            still_model = still["model"]
            still_call = still["call_id"]
            still_name = str(Path(still["path"]).name)
        if route == "AI 生图生视频":
            try:
                from pipeline.video import generate_shot_video_clip

                video = generate_shot_video_clip(
                    pid,
                    shot,
                    preview,
                    shot_dir,
                    still_path=Path(still_path) if still_path else None,
                    seconds=seconds,
                    width=width,
                    height=height,
                    fps=fps,
                    output=output,
                    payload=payload,
                    kind=kind,
                )
                return {
                    "id": shot_id,
                    "ok": True,
                    "file": str(output.relative_to(folder)).replace("\\", "/"),
                    "info": {
                        "route": "AI 生图生视频",
                        "route_reason": "用户为这一镜指定 AI 生视频模型路线，先出首帧再交给视频模型",
                        "engine": f"{video.get('provider')} {video.get('model')}",
                        "video_model": video.get("model"),
                        "video_call_id": video.get("call_id"),
                        "image_model": still_model,
                        "image_call_id": still_call,
                        "still": still_name,
                        "elapsed_ms": video.get("elapsed_ms"),
                    },
                }
            except Exception as video_exc:  # noqa: BLE001
                # 视频模型失败时保留已经做好的首帧，用首帧加缓慢推拉做成这一镜
                fallback_note = f"生视频没有成功（{str(video_exc)[:120]}），已保留首帧做成缓慢推拉"
                info = render_hyperframes_shot(
                    output,
                    title,
                    subtitle,
                    seconds,
                    width,
                    height,
                    fps,
                    preview,
                    shot_index,
                    still_path=still_path,
                    plain=kind != "promo",
                    kind=kind,
                )
                info["image_model"] = still_model
                info["image_call_id"] = still_call
                info["still"] = still_name
                info["fallback"] = fallback_note
                info["route"] = "HyperFrames"
                return {"id": shot_id, "ok": True, "file": str(output.relative_to(folder)).replace("\\", "/"), "info": info}
        info = render_hyperframes_shot(
            output,
            title,
            subtitle,
            seconds,
            width,
            height,
            fps,
            preview,
            shot_index,
            still_path=still_path,
            plain=kind != "promo",
            kind=kind,
        )
        info["image_model"] = still_model
        info["image_call_id"] = still_call
        info["still"] = still_name
        info["route"] = "HyperFrames"
        return {"id": shot_id, "ok": True, "file": str(output.relative_to(folder)).replace("\\", "/"), "info": info}
    except Exception as exc:  # noqa: BLE001
        return {"id": shot_id, "ok": False, "error": user_message(exc, "这个镜头没有做出画面")}


def render_shots(pid: str, preview: bool) -> dict[str, Any]:
    claim_run(pid, "preview" if preview else "generate")
    try:
        return _render_shots_inner(pid, preview)
    finally:
        release_run(pid)


def _render_shots_inner(pid: str, preview: bool) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("script_confirmed"):
        raise RuntimeError("剧本还没有确认，后面不能正式生成")
    from pipeline.character3d import ensure_for_shots, needs_character_assets

    kind_now = str(row.get("kind") or "promo")
    if needs_character_assets(kind_now, payload):
        payload = ensure_for_shots(pid, payload, kind_now)
        row = _persist(row, payload, row.get("step") or "preview", row.get("status") or "待试看")
        payload = row["payload"]
    if not preview and not payload.get("preview_confirmed"):
        raise RuntimeError("预览还没有确认，不能正式生成")
    if not preview:
        from app.disk import require_space
        from pipeline.cost import cost_limit_reached

        require_space("正式生成")
        hit, note = cost_limit_reached(pid)
        from pipeline.cost import cost_action_value, cost_warning_reached

        if hit and cost_action_value() == "block":
            payload["cost_stopped"] = True
            payload["cost_note"] = note
            _persist(row, payload, row.get("step") or "generate", "因费用上限停下")
            raise RuntimeError(note)
        warn_hit, warn_note = cost_warning_reached(pid)
        payload["cost_stopped"] = False
        payload["cost_note"] = ""
        if hit:
            payload["cost_warning"] = note
        elif warn_hit:
            payload["cost_warning"] = warn_note
        else:
            payload["cost_warning"] = ""
    folder = _dir(pid)
    payload["script"] = repair_script_titles(
        payload.get("script") or "",
        payload.get("plan") or "",
        payload.get("idea") or "",
        brand_from_payload(payload, str(row.get("name") or "")),
    )
    _write(folder / "剧本.md", payload["script"])
    payload["storyboard"] = lock_shot_durations(payload, folder)
    shots = _aligned_shots(payload, str(row.get("name") or ""), str(row.get("kind") or "promo"))
    payload["storyboard"] = shots
    shots = lock_shot_durations(payload, folder)
    payload["storyboard"] = shots
    if not shots:
        raise RuntimeError("还没有分镜")
    for shot in shots:
        shot["id"] = str(shot.get("id") or "")
    payload["shots"] = {str(key): value for key, value in (payload.get("shots") or {}).items()}
    JOBS[pid] = {"stage": "preview" if preview else "final", "shots": payload.get("shots") or {}}
    tier = "试看档" if preview else "成片档"
    payload["current_tier"] = tier
    from pipeline.picture import image_model

    chosen_image = image_model(preview, project_id=pid)
    from models.store import resolve_stage_override

    chosen_video, _video_src = resolve_stage_override("视频", tier, pid, providers=("unicom", "volcengine", "vidu"))
    image_note = (
        f"图片按 {chosen_image['id']}（默认模型设置或本次所选）出图。"
        if chosen_image["id"] not in {"Doubao-Seedream-5.0-flash", "Doubao-Seedream-5.5"}
        else "试看图片用 Doubao-Seedream-5.0-flash，正式图片用 Doubao-Seedream-5.5。"
    )
    payload["tier_models"] = {
        "文本": [m["id"] for m in pick_models("文本推理", tier, project_id=pid)[:3]],
        "图片": [chosen_image["id"]],
        "视频": [chosen_video["id"]] if chosen_video else [],
        "说明": "文本只用文本模型。" + image_note + "DeepSeek 不出图。",
    }

    def mark(shot_id: str, **kwargs: Any) -> None:
        with LOCK:
            payload["shots"].setdefault(shot_id, {})
            payload["shots"][shot_id].update(kwargs)
            JOBS[pid]["shots"] = payload["shots"]
            current = get_project(pid)
            if current:
                stored = current["payload"]
                stored["shots"] = payload["shots"]
                _persist(current, stored, "preview" if preview else "generate", "正在做出试看" if preview else "正在正式生成")

    resume = bool(payload.get("stopped"))
    for shot in shots:
        existing = payload["shots"].get(shot["id"]) or {}
        clip_name = existing.get("file") or f"shots/{shot['id']}/{'preview.mp4' if preview else 'final.mp4'}"
        keep = resume and existing.get("status") == "完成" and (folder / clip_name).exists()
        if keep:
            continue
        mark(shot["id"], status="排队", progress=5, route=shot.get("route"), reason=shot.get("route_reason"), error="")

    results = []
    stopped = False
    for index, shot in enumerate(shots):
        existing = payload["shots"].get(shot["id"]) or {}
        clip_name = existing.get("file") or f"shots/{shot['id']}/{'preview.mp4' if preview else 'final.mp4'}"
        if resume and existing.get("status") == "完成" and (folder / clip_name).exists():
            results.append({"id": shot["id"], "ok": True, "file": clip_name, "info": existing})
            continue
        if stop_requested(pid):
            stopped = True
            mark(shot["id"], status="已叫停", progress=0, error="")
            break
        mark(shot["id"], status="生成中", progress=20, error="")
        result = _render_one(pid, shot, preview, index)
        shot_id = shot["id"]
        if result.get("ok"):
            info = result.get("info") or {}
            mark(
                shot_id,
                status="完成",
                progress=100,
                file=result["file"],
                error="",
                route=info.get("route") or "HyperFrames",
                engine=info.get("engine") or "HyperFrames 命令行",
                fallback=info.get("fallback") or "",
                image_model=info.get("image_model") or "",
                image_call_id=info.get("image_call_id") or "",
                video_model=info.get("video_model") or "",
                video_call_id=info.get("video_call_id") or "",
            )
        else:
            mark(shot_id, status="失败", progress=100, error=sanitize_visible(result.get("error")) or "这个镜头没有做出画面")
        results.append(result)
        if stop_requested(pid):
            stopped = True
            break

    if stopped:
        payload["last_error"] = ""
        payload["stopped"] = True
        _write(folder / "镜头任务.json", json.dumps(payload["shots"], ensure_ascii=False, indent=2))
        return _persist(row, payload, "preview" if preview else "generate", "已叫停，已完成的镜头保留")

    clips = []
    folder = _dir(pid)
    for shot in shots:
        item = payload["shots"].get(shot["id"]) or {}
        if item.get("file"):
            clips.append(folder / item["file"])
    try:
        if not clips:
            raise RuntimeError("没有做出可播放画面")
        assembled = folder / ("preview.mp4" if preview else "画面.mp4")
        width, height, fps = frame_size(payload, preview)
        concat_clips(clips, assembled, fps=fps, width=width, height=height)
    except Exception as exc:  # noqa: BLE001
        payload["last_error"] = user_message(exc, "画面拼接没有完成")
        _write(folder / "镜头任务.json", json.dumps(payload["shots"], ensure_ascii=False, indent=2))
        _persist(row, payload, "preview" if preview else "generate", "试看失败" if preview else "正式生成失败")
        raise RuntimeError(payload["last_error"]) from exc
    if preview:
        payload["preview_file"] = "preview.mp4"
        payload["preview_confirmed"] = False
        payload["stopped"] = False
        payload["last_error"] = ""
        status, step = "待确认预览", "preview"
        payload.update(_apply_vision_review(pid, payload, preview=True, row=row))
        status = payload.get("vision_status") or status
        _reconcat_shots(pid, payload, shots, preview=True)
    else:
        old_film = folder / "final.mp4"
        if old_film.exists():
            old_film.unlink()
        payload["stopped"] = False
        payload["last_error"] = ""
        payload["film_confirmed"] = False
        if kind_now == "graphic":
            # 平面作品：正式出图后直接形成可查看的成图，不经过配音、字幕和视频成片
            payload["voice_preview_done"] = False
            payload["voice_locked"] = False
            payload["voice_done"] = False
            payload["subtitles_ready"] = False
            payload["subtitles_burned"] = False
            payload["proofread_done"] = False
            payload.update(_apply_vision_review(pid, payload, preview=False, row=row))
            final_rel = _finalize_graphic_output(pid, payload, folder)
            payload["picture_file"] = final_rel
            payload["film_file"] = final_rel
            payload["graphic_final_ready"] = True
            status = "待确认成图"
            step = "film"
            _write(folder / "镜头任务.json", json.dumps(payload["shots"], ensure_ascii=False, indent=2))
            _write(folder / "分镜.json", json.dumps(shots, ensure_ascii=False, indent=2))
            saved = _persist(row, payload, step, status)
            if str(row.get("subtype") or "") == "连环画":
                try:
                    from pipeline.comic_page import compose_comic_pages

                    info = compose_comic_pages(pid)
                    pages = info.get("pages") or []
                    if pages:
                        fresh_row = _payload(pid)
                        fresh_payload = fresh_row["payload"]
                        fresh_payload["film_file"] = str(pages[0].get("file") or fresh_payload.get("film_file") or "")
                        fresh_payload["film_confirmed"] = False
                        saved = _persist(fresh_row, fresh_payload, "film", "待确认成图")
                except Exception as exc:  # noqa: BLE001
                    log_op(project_id=pid, action="连环画拼整页未完成", reason=str(exc)[:160], target="成片")
            return saved
        payload["picture_file"] = "画面.mp4"
        payload["film_file"] = ""
        payload["voice_preview_done"] = False
        payload["voice_locked"] = False
        payload["voice_done"] = False
        payload["subtitles_ready"] = False
        payload["subtitles_burned"] = False
        payload["proofread_done"] = False
        payload["voice_status"] = gpt_ready()
        status, step = "待试听配音", "generate"
        payload.update(_apply_vision_review(pid, payload, preview=False, row=row))
        status = payload.get("vision_status") or status
        _reconcat_shots(pid, payload, shots, preview=False)
    _write(folder / "镜头任务.json", json.dumps(payload["shots"], ensure_ascii=False, indent=2))
    _write(folder / "分镜.json", json.dumps(shots, ensure_ascii=False, indent=2))
    _write(folder / "剪辑单.md", "按分镜顺序拼接镜头。正式成片还要配音和字幕。\n")
    return _persist(row, payload, step, status)




def _finalize_graphic_output(pid: str, payload: dict[str, Any], folder: Path) -> str:
    """平面作品正式出图后，把各张/各格成图复制到 成片/ 并返回主成图相对路径。"""
    import shutil

    out_dir = folder / "成片"
    out_dir.mkdir(parents=True, exist_ok=True)
    shots = payload.get("storyboard") or []
    poster_files: list[str] = []
    for index, shot in enumerate(shots, start=1):
        shot_id = str(shot.get("id") or f"S{index:02d}")
        still = None
        for name in ("still.png", "still.jpg", "still.jpeg", "still.webp"):
            candidate = folder / "shots" / shot_id / name
            if candidate.is_file() and candidate.stat().st_size > 500:
                still = candidate
                break
        if still is None:
            continue
        suffix = still.suffix.lower() or ".png"
        filename = f"成图{suffix}" if len(shots) == 1 else f"成图-{index}{suffix}"
        dest = out_dir / filename
        shutil.copy2(still, dest)
        poster_files.append(str(dest.relative_to(folder)).replace("\\", "/"))
    if not poster_files:
        # 没有独立 still 时退回使用画面.mp4
        fallback = folder / "画面.mp4"
        if fallback.is_file():
            return "画面.mp4"
        raise RuntimeError("没有找到可用的海报或连环画成图")
    payload["poster_files"] = poster_files
    payload["poster_cover"] = poster_files[0]
    return poster_files[0]


def _reconcat_shots(pid: str, payload: dict[str, Any], shots: list[dict[str, Any]], preview: bool) -> None:
    folder = _dir(pid)
    clips = []
    for shot in shots:
        item = payload["shots"].get(shot["id"]) or {}
        name = item.get("file") or f"shots/{shot['id']}/{'preview.mp4' if preview else 'final.mp4'}"
        path = folder / name
        if path.exists():
            clips.append(path)
    if not clips:
        return
    assembled = folder / ("preview.mp4" if preview else "画面.mp4")
    width, height, fps = frame_size(payload, preview)
    concat_clips(clips, assembled, fps=fps, width=width, height=height)


def _apply_vision_review(pid: str, payload: dict[str, Any], preview: bool, row: dict[str, Any]) -> dict[str, Any]:
    kind = str(row.get("kind") or "promo")
    width, height, _fps = frame_size(payload, preview)

    def remake(project_id: str, shot: dict[str, Any], is_preview: bool) -> None:
        from pipeline.anti_crash import rewrite_shot_from_issues

        shot_id = str(shot.get("id") or "")
        issues = list(shot.get("review_issues") or [])
        rewritten = rewrite_shot_from_issues(shot, issues, payload)
        shot.update(rewritten)
        payload["storyboard"] = [
            rewritten if str(item.get("id") or "") == shot_id else item for item in (payload.get("storyboard") or [])
        ]
        order = [str(item.get("id") or "") for item in (payload.get("storyboard") or [])]
        index = order.index(shot_id) if shot_id in order else 0
        result = _render_one(project_id, rewritten, is_preview, index)
        if not result.get("ok"):
            raise RuntimeError(result.get("error") or "这个镜头没有重做完成")

    def rerender(project_id: str, shot: dict[str, Any], is_preview: bool) -> None:
        order = [str(item.get("id") or "") for item in (payload.get("storyboard") or [])]
        shot_id = str(shot.get("id") or "")
        index = order.index(shot_id) if shot_id in order else 0
        result = _package_existing_still(project_id, shot, is_preview, index)
        if not result.get("ok"):
            raise RuntimeError("这个镜头没有重新包装完成")

    from pipeline.vision_review import vision_applies

    if not vision_applies(kind):
        payload["vision_note"] = "这类作品这一期不做看图校对。"
        payload["vision_skipped"] = True
        return {
            "vision_note": payload["vision_note"],
            "vision_skipped": True,
        }
    summary = review_project(
        pid,
        payload,
        preview=preview,
        remake=remake,
        rerender=rerender,
        kind=kind,
        vertical=height > width,
        is_black=is_black_shot,
    )
    note = summary.get("note") or ""
    if summary.get("skipped"):
        note = NO_VISION_NOTE
    payload["vision_review"] = summary
    payload["vision_note"] = note
    payload["vision_skipped"] = bool(summary.get("skipped"))
    payload["vision_status"] = "待确认预览" if preview else "待试听配音"
    if note:
        payload["vision_status"] = (("待确认预览。") if preview else "待试听配音。") + note
    _write(_dir(pid) / "分镜.json", json.dumps(payload.get("storyboard") or [], ensure_ascii=False, indent=2))
    return {
        "vision_review": summary,
        "vision_note": note,
        "vision_skipped": bool(summary.get("skipped")),
        "vision_status": payload["vision_status"],
    }


def confirm_preview(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("preview_file"):
        raise RuntimeError("还没有预览")
    payload["preview_confirmed"] = True
    payload["generate_plan"] = {
        "shot_count": len(payload.get("storyboard") or []),
        "model_shots": len(payload.get("storyboard") or []),
        "tier": "成片档",
        "note": "确认预览后改用成片档。正式图片用 Doubao-Seedream-5.5，再叠上包装。不调用视频模型。正式配音前先试听并锁定音色。",
    }
    return _persist(row, payload, "generate", "已确认预览")


def preview_voice(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("preview_confirmed"):
        raise RuntimeError("预览还没有确认，不能试听正式配音")
    folder = _dir(pid)
    if not (folder / "画面.mp4").exists() and not (folder / "final.mp4").exists():
        raise RuntimeError("正式画面还没有做完，不能试听配音")
    status = gpt_ready()
    from pipeline import tts as tts_lib

    external_ready = tts_lib.configured_external_model(pid)
    payload["voice_status"] = status
    if not status.get("ready") and not external_ready:
        payload["voice_done"] = False
        payload["last_error"] = status.get("reason") or "现在没有可用音色。没有配音，不能假装已经配好。"
        _persist(row, payload, "generate", "配音还没有准备好")
        raise RuntimeError(payload["last_error"])
    shots = payload.get("storyboard") or []
    spoken = next((str(shot.get("dialogue") or "").strip() for shot in shots if str(shot.get("dialogue") or "").strip()), "这是一段试听。")
    dest = folder / "配音" / "试听.wav"
    try:
        from pipeline.workspace import combo_options

        voice_name = str(combo_options(pid).get("voice_name") or "")
    except Exception:  # noqa: BLE001
        voice_name = ""
    info = preview_line(spoken, dest, voice_name, project_id=pid)
    already_locked = bool(payload.get("voice_locked"))
    locked_name = str((payload.get("locked_voice") or {}).get("name") or "")
    preview_voice_name = str(info.get("voice") or "")
    payload["voice_preview_done"] = True
    payload["voice_locked"] = bool(already_locked and locked_name and locked_name == preview_voice_name)
    payload["voice_preview_file"] = "配音/试听.wav"
    payload["voice_preview"] = {"text": spoken, "engine": info.get("engine"), "voice": info.get("voice")}
    payload["last_error"] = ""
    if payload.get("voice_locked"):
        return _persist(row, payload, row.get("step") or "generate", row.get("status") or "已锁定音色")
    return _persist(row, payload, "generate", "待锁定音色")


def lock_voice(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("voice_preview_done"):
        raise RuntimeError("请先试听，再锁定音色")
    voice = find_voice()
    from pipeline import tts as tts_lib

    external_ready = tts_lib.configured_external_model(pid)
    if not voice and not external_ready:
        raise RuntimeError("现在没有可用音色，不能锁定")
    preview_name = str((payload.get("voice_preview") or {}).get("voice") or "")
    if voice and preview_name and preview_name != voice["name"] and not external_ready:
        raise RuntimeError("试听用的音色已经变了，请重新试听后再锁定")
    payload["voice_locked"] = True
    if voice:
        payload["locked_voice"] = {"name": voice["name"], "wav": Path(voice["wav"]).name}
    else:
        payload["locked_voice"] = {"name": tts_lib.DEFAULT_VOICE_TYPE, "wav": "", "engine": "外部语音合成"}
    payload["last_error"] = ""
    folder = _dir(pid)
    _write(folder / "配音" / "锁定音色.json", json.dumps(payload["locked_voice"], ensure_ascii=False, indent=2))
    if payload.get("film_file") and (folder / "final.mp4").exists() and payload.get("proofread_done") and payload.get("subtitles_burned"):
        status, step = "待确认成片", "film"
    elif payload.get("proofread_done"):
        status, step = "待烧录字幕", "generate"
    elif payload.get("subtitles_ready"):
        status, step = "待校对字幕", "proofread"
    elif payload.get("voice_done"):
        status, step = "待出字幕", "generate"
    else:
        status, step = "待正式配音", "generate"
    return _persist(row, payload, step, status)


def formal_voice(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("voice_preview_done"):
        raise RuntimeError("请先试听配音，再开始正式配音")
    if not payload.get("voice_locked"):
        raise RuntimeError("请先锁定音色，再开始正式配音")
    folder = _dir(pid)
    shots = lock_shot_durations(payload, folder)
    payload["storyboard"] = shots
    try:
        from pipeline.workspace import combo_options

        voice_name = str(combo_options(pid).get("voice_name") or "")
    except Exception:  # noqa: BLE001
        voice_name = ""
    result = dub_shots(shots, folder, voice_name, project_id=pid)
    payload["storyboard"] = shots
    payload["voice_done"] = True
    payload["voice"] = {
        "engine": result.get("engine"),
        "mix": result.get("mix"),
        "files": result.get("files"),
        "locked": payload.get("locked_voice"),
    }
    payload["last_error"] = ""
    _write(folder / "分镜.json", json.dumps(shots, ensure_ascii=False, indent=2))
    return _persist(row, payload, "generate", "待出字幕")


def make_subtitles(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("voice_locked"):
        raise RuntimeError("请先锁定音色，再出字幕时间轴")
    if not payload.get("voice_done"):
        raise RuntimeError("还没有正式配音，不能出字幕时间轴")
    folder = _dir(pid)
    shots = lock_shot_durations(payload, folder)
    payload["storyboard"] = shots
    audio = folder / "配音" / "旁白.wav"
    timeline = build_timeline(folder, str(payload.get("script") or ""), shots, audio if audio.exists() else None)
    payload["subtitles_ready"] = True
    payload["subtitles_burned"] = False
    payload["proofread_done"] = False
    payload["subtitles"] = timeline
    payload["subtitles_original"] = [dict(cue) for cue in (timeline.get("original_cues") or timeline.get("cues") or [])]
    payload["last_error"] = ""
    return _persist(row, payload, "proofread", "待校对字幕")


def update_proofread(pid: str, cues: list[dict[str, Any]], confirmed: bool = False) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("subtitles_ready"):
        raise RuntimeError("还没有字幕时间轴，不能校对")
    if payload.get("subtitles_burned") and confirmed:
        raise RuntimeError("字幕已经烧进画面。若要再改，需要重新校对后再烧录")
    folder = _dir(pid)
    timeline = save_proofread(folder, cues, confirmed)
    payload["subtitles"] = timeline
    payload["proofread_done"] = confirmed
    if confirmed:
        payload["needs_reproofread"] = False
    payload["subtitles_burned"] = False if confirmed else payload.get("subtitles_burned")
    if confirmed:
        payload["film_file"] = ""
        payload["film_confirmed"] = False
        old_film = folder / "final.mp4"
        if old_film.exists():
            old_film.unlink()
    payload["proofread_changed"] = bool(timeline.get("proofread_changed"))
    payload["last_error"] = ""
    status = "待烧录字幕" if confirmed else "待校对字幕"
    step = "generate" if confirmed else "proofread"
    return _persist(row, payload, step, status)


def _attached_code_animation_clips(payload: dict[str, Any], folder: Path) -> list[Path]:
    """时间线台上「加入成片」的代码动画片段；文件不在列表里时跳过，不假装已加入。"""
    clips: list[Path] = []
    for item in payload.get("code_animation_film") or []:
        if not isinstance(item, dict):
            continue
        rel = str(item.get("file") or "").replace("\\", "/")
        if not rel:
            continue
        candidate = (folder / rel).resolve()
        if folder.resolve() in candidate.parents and candidate.is_file() and candidate.stat().st_size > 1000:
            clips.append(candidate)
    return clips


def burn_subtitles_and_assemble(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("subtitles_ready"):
        raise RuntimeError("还没有字幕，请先校对字幕再烧进画面")
    if not payload.get("proofread_done"):
        raise RuntimeError("字幕还没有校对确认，不能烧进画面")
    if not payload.get("voice_locked"):
        raise RuntimeError("请先锁定音色，再把字幕烧进画面")
    folder = _dir(pid)
    shots = lock_shot_durations(payload, folder)
    payload["storyboard"] = shots
    clips = []
    fitted_dir = folder / "剪辑"
    fitted_dir.mkdir(parents=True, exist_ok=True)
    width, height, fps = frame_size(payload, False)
    kind = str(row.get("kind") or "promo")
    for shot in shots:
        shot_dir = folder / "shots" / str(shot["id"])
        html_path = shot_dir / "index.html"
        html_text = html_path.read_text(encoding="utf-8") if html_path.exists() else ""
        uses_still = "still.png" in html_text or "still.jpg" in html_text
        if is_black_shot(shot, kind):
            if uses_still:
                raise RuntimeError("黑场镜头不能使用静帧，没有进入成片")
        else:
            still = shot_dir / "still.png"
            if not still.exists():
                still = shot_dir / "still.jpg"
            inspect_still_for_packaging(still, vertical=height > width, square=height == width)
            if not uses_still:
                raise RuntimeError("这一镜没有用上合格静帧，没有进入成片")
        item = (payload.get("shots") or {}).get(shot["id"]) or {}
        src = folder / str(item.get("file") or f"shots/{shot['id']}/final.mp4")
        dest = fitted_dir / f"{shot['id']}.mp4"
        if src.exists():
            fit_clip_duration(src, dest, float(shot.get("duration") or 2.4), fps=fps)
            clips.append(dest)
    if not clips:
        raise RuntimeError("没有做出可播放画面")
    code_clips = _attached_code_animation_clips(payload, folder)
    clips.extend(code_clips)
    picture = folder / "画面.mp4"
    concat_clips(clips, picture, fps=fps, width=width, height=height)
    voice = folder / "配音" / "旁白.wav"
    if not voice.exists():
        raise RuntimeError("找不到配音文件，没有假装已经配音")
    voiced = folder / "画面配音.mp4"
    if code_clips:
        # 附加的代码动画片段在分镜之后，旁白用静音补齐到画面时长，避免 -shortest 把尾部截掉
        padded_voice = folder / "配音" / "旁白-补尾.wav"
        pad_audio_to(voice, padded_voice, media_duration(picture))
        mux_voice(picture, padded_voice, voiced)
    else:
        mux_voice(picture, voice, voiced)
    srt = folder / "字幕" / "中文.srt"
    captioned = folder / "画面字幕.mp4"
    burn_captions(voiced, captioned, srt, style_name=str(payload.get("subtitle_style") or ""))
    final = folder / "final.mp4"
    normalize_loudness(captioned, final)
    if not final.exists() or final.stat().st_size < 1000:
        raise RuntimeError("成片没有做出来")
    try:
        from pipeline.voice import mix_bgm_sfx

        mixed_audio = folder / "final-audio.mp4"
        bgm_info = mix_bgm_sfx(final, mixed_audio, folder, payload)
        if bgm_info.get("mixed") and mixed_audio.exists() and mixed_audio.stat().st_size > 1000:
            mixed_audio.replace(final)
            payload["bgm_sfx"] = bgm_info
        else:
            payload["bgm_sfx"] = {"mixed": False}
    except Exception as exc:  # noqa: BLE001
        payload["bgm_sfx"] = {"mixed": False, "note": user_message(exc, "配乐音效没有混进成片，成片仍保留")[:160]}
    payload["picture_file"] = "画面.mp4"
    payload["film_file"] = "final.mp4"
    payload["film_confirmed"] = False
    payload["code_animation_film_used"] = [str(item.get("file") or "") for item in (payload.get("code_animation_film") or []) if isinstance(item, dict)]
    payload["subtitles_burned"] = True
    payload["needs_recut"] = False
    payload["needs_reproofread"] = False
    payload["risk_notes"] = content_risks(str(payload.get("script") or ""), extra=_film_visible_text(payload))
    payload["edit_engine"] = edit_engine()
    payload["film_probe"] = probe_media(final)
    payload["last_error"] = ""
    original = payload.get("subtitles_original") or []
    current = (payload.get("subtitles") or {}).get("cues") or []
    same = cues_signature(original) == cues_signature(current)
    payload["proofread_changed"] = not same
    _write(
        folder / "剪辑单.md",
        "按分镜顺序拼接镜头，对齐配音。字幕校对确认后才烧进画面。\n"
        f"剪辑工具：{edit_engine()}。\n"
        f"校对前后字幕{'一致' if same else '已改过'}。\n",
    )
    return _persist(row, payload, "film", "待确认成片")


def confirm_film(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    kind = str(row.get("kind") or "promo")
    folder = _dir(pid)
    if kind == "graphic":
        # 海报/连环画确认的是成图或整页图，不经过配音与字幕
        if not payload.get("film_file"):
            posters = payload.get("poster_files") or []
            if posters:
                payload["film_file"] = posters[0]
        rel = str(payload.get("film_file") or "")
        if not rel:
            raise RuntimeError("还没有成图，确认前请先生成正式成图")
        target = folder / rel
        if not target.is_file() and not payload.get("existing_media"):
            raise RuntimeError("成图文件还没有生成，不能确认")
        payload["risk_notes"] = content_risks(str(payload.get("script") or ""), extra=_film_visible_text(payload))
        payload["film_confirmed"] = True
        payload["last_error"] = ""
        return _persist(row, payload, "export", "已确认成图")
    if kind == "three":
        info = payload.get("character") or {}
        has_asset = bool(payload.get("three_showcase") or payload.get("model_showcase") or payload.get("existing_media") or info.get("model_file") or payload.get("film_file"))
        if not has_asset:
            raise RuntimeError("三维资产还没有做好，不能确认成片")
        if not payload.get("film_file"):
            payload["film_file"] = "成片/三维资产.json"
        payload["risk_notes"] = content_risks(str(payload.get("script") or ""), extra=_film_visible_text(payload))
        payload["film_confirmed"] = True
        payload["last_error"] = ""
        return _persist(row, payload, "export", "已确认成片")
    if not payload.get("film_file"):
        raise RuntimeError("还没有成片")
    if not payload.get("voice_locked"):
        raise RuntimeError("请先锁定音色，再确认成片")
    if not payload.get("voice_done") or not payload.get("subtitles_burned") or not payload.get("proofread_done"):
        raise RuntimeError("成片还没有完成配音、字幕校对和烧录，不能确认")
    if payload.get("needs_recut") or payload.get("needs_reproofread"):
        raise RuntimeError("审阅后重做了镜头，还要重新粗剪并再校对字幕，现在不能确认成片")
    payload["risk_notes"] = content_risks(str(payload.get("script") or ""), extra=_film_visible_text(payload))
    payload["film_confirmed"] = True
    return _persist(row, payload, "export", "已确认成片")


def _film_visible_text(payload: dict[str, Any]) -> str:
    parts = [str(payload.get("script") or "")]
    for cue in (payload.get("subtitles") or {}).get("cues") or []:
        parts.append(str(cue.get("text") or ""))
    for shot in payload.get("storyboard") or []:
        parts.append(str(shot.get("screen_title") or ""))
        parts.append(str(shot.get("screen_caption") or ""))
    return "\n".join(parts)


def add_review_note(pid: str, seconds: float, text: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("film_file"):
        raise RuntimeError("还没有成片，不能按时间码写修改意见")
    note = safe_note(text)
    if not note:
        raise RuntimeError("请写下要改的地方")
    shots = payload.get("storyboard") or []
    shot = shot_at_time(shots, seconds)
    item = {
        "time": round(float(seconds), 3),
        "text": note,
        "shot_id": str((shot or {}).get("id") or ""),
        "applied": False,
    }
    notes = list(payload.get("review_notes") or [])
    notes.append(item)
    payload["review_notes"] = notes
    payload["film_confirmed"] = False
    write_review_notes_file(_dir(pid), notes)
    return _persist(row, payload, "film", "已记下修改意见")


def record_client_note(pid: str, text: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    note = safe_note(text)
    if not note:
        raise RuntimeError("请先写下客户意见")
    notes = list(payload.get("client_notes") or [])
    notes.append({"text": note, "applied": False})
    payload["client_notes"] = notes
    _write(_dir(pid) / "客户意见.json", json.dumps(notes, ensure_ascii=False, indent=2))
    return _persist(row, payload, row.get("step") or "film", "已录回客户意见，还没有自动改稿")


def remake_noted_shots(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("script_confirmed") or not payload.get("preview_confirmed"):
        raise RuntimeError("剧本或预览还没有重新确认，不能按意见重做")
    notes = list(payload.get("review_notes") or [])
    pending = [item for item in notes if item.get("shot_id") and not item.get("applied")]
    shot_ids = [str(item.get("shot_id") or "") for item in pending]
    if not shot_ids:
        raise RuntimeError("还没有指出要重做的镜头")
    shots = {str(shot.get("id")): shot for shot in (payload.get("storyboard") or [])}
    order = [str(shot.get("id") or "") for shot in (payload.get("storyboard") or [])]
    for shot_id in dict.fromkeys(shot_ids):
        shot = shots.get(shot_id)
        if not shot:
            continue
        shot_index = order.index(shot_id) if shot_id in order else 0
        result = _render_one(pid, shot, False, shot_index)
        payload.setdefault("shots", {})
        if result.get("ok"):
            info = result.get("info") or {}
            payload["shots"][shot_id] = {
                "status": "完成",
                "progress": 100,
                "file": result["file"],
                "error": "",
                "route": info.get("route") or "HyperFrames",
                "engine": info.get("engine") or "HyperFrames 命令行",
                "image_model": info.get("image_model") or "",
                "image_call_id": info.get("image_call_id") or "",
            }
        else:
            payload["shots"][shot_id] = {
                "status": "失败",
                "progress": 100,
                "error": sanitize_visible(result.get("error")) or "这个镜头没有重做完成",
            }
            _persist(row, payload, "film", "镜头重做失败")
            raise RuntimeError(payload["shots"][shot_id]["error"])
    apply_pending_review_notes(notes)
    payload["review_notes"] = notes
    write_review_notes_file(_dir(pid), notes)
    payload["needs_recut"] = True
    payload["needs_reproofread"] = True
    payload["film_confirmed"] = False
    payload["film_file"] = ""
    payload["subtitles_burned"] = False
    payload["proofread_done"] = False
    from pipeline.jobs import bump_revision

    bump_revision(payload)
    payload.update(_apply_vision_review(pid, payload, preview=False, row=row))
    return _persist(row, payload, "film", "已重做指出的镜头，还要重新粗剪和校对")


def generate_shot_video(pid: str, shot_id: str, mode: str = "") -> dict[str, Any]:
    """用已配置的视频模型单独重做某一镜（试看或正式）。成片/预览确认会按规则作废。"""
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("script_confirmed"):
        raise RuntimeError("剧本还没有确认，后面不能正式生成")
    shots = [dict(item) for item in (payload.get("storyboard") or [])]
    shot = next((item for item in shots if str(item.get("id")) == str(shot_id)), None)
    if shot is None:
        raise RuntimeError("找不到这个镜头")
    preview = True if str(mode) == "preview" else (False if str(mode) == "final" else not bool(payload.get("preview_confirmed")))
    if not preview and not payload.get("preview_confirmed"):
        raise RuntimeError("预览还没有确认，不能正式生成")
    folder = _dir(pid)
    shot["force_route"] = "AI 生图生视频"
    shot["route"] = "AI 生图生视频"
    shot["route_reason"] = "用户为这一镜指定 AI 生视频模型路线，先出首帧再交给视频模型"
    shot["backup_route"] = "首帧加缓慢推拉"
    payload["storyboard"] = [shot if str(item.get("id")) == str(shot_id) else item for item in shots]
    order = [str(item.get("id") or "") for item in shots]
    shot_index = order.index(str(shot_id)) if str(shot_id) in order else 0
    result = _render_one(pid, shot, preview, shot_index)
    if not result.get("ok"):
        raise RuntimeError(sanitize_visible(result.get("error")) or "这一镜没有用生视频模型做成")
    info = result.get("info") or {}
    payload.setdefault("shots", {})[str(shot_id)] = {
        "status": "完成",
        "progress": 100,
        "file": result["file"],
        "error": "",
        "route": info.get("route") or "AI 生图生视频",
        "engine": info.get("engine") or "",
        "fallback": info.get("fallback") or "",
        "image_model": info.get("image_model") or "",
        "image_call_id": info.get("image_call_id") or "",
        "video_model": info.get("video_model") or "",
        "video_call_id": info.get("video_call_id") or "",
    }
    if preview:
        payload["preview_confirmed"] = False
        payload["preview_file"] = "preview.mp4"
        payload["stopped"] = False
        _reconcat_shots(pid, payload, payload["storyboard"], preview=True)
        status, step = "待确认预览", "preview"
    else:
        payload["film_confirmed"] = False
        payload["film_file"] = ""
        payload["subtitles_burned"] = False
        payload["proofread_done"] = False
        payload["needs_recut"] = True
        payload["needs_reproofread"] = True
        from pipeline.jobs import bump_revision

        bump_revision(payload)
        _reconcat_shots(pid, payload, payload["storyboard"], preview=False)
        status, step = "已用生视频重做镜头，请重新看成片并确认", "generate"
    _write(folder / "镜头任务.json", json.dumps(payload["shots"], ensure_ascii=False, indent=2))
    _write(folder / "分镜.json", json.dumps(payload["storyboard"], ensure_ascii=False, indent=2))
    log_op(project_id=pid, action="生视频重做镜头", reason=f"镜头 {shot_id} 用 {info.get('engine') or '视频模型'} 生成", target="画面生成台")
    try:
        from pipeline.workspace import _append_schedule

        _append_schedule(pid, "生视频重做镜头", f"镜头 {shot_id} 用 {info.get('engine') or '视频模型'} 生成", "画面生成台")
    except Exception:  # noqa: BLE001
        pass
    _persist(row, payload, step, status)
    return project_view(pid)


def generate_shot_lemo(pid: str, shot_id: str, mode: str = "", style: str = "") -> dict[str, Any]:
    """用 Lemo-Opuscar 风格化代码渲染单独重做某一镜（试看或正式）。"""
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("script_confirmed"):
        raise RuntimeError("剧本还没有确认，后面不能正式生成")
    shots = [dict(item) for item in (payload.get("storyboard") or [])]
    shot = next((item for item in shots if str(item.get("id")) == str(shot_id)), None)
    if shot is None:
        raise RuntimeError("找不到这个镜头")
    preview = True if str(mode) == "preview" else (False if str(mode) == "final" else not bool(payload.get("preview_confirmed")))
    if not preview and not payload.get("preview_confirmed"):
        raise RuntimeError("预览还没有确认，不能正式生成")
    folder = _dir(pid)
    if style:
        payload["lemo_style"] = style
    chosen_style = style or str(shot.get("lemo_style") or payload.get("lemo_style") or "")
    shot["force_route"] = "Lemo-Opuscar"
    shot["route"] = "Lemo-Opuscar"
    shot["lemo_style"] = chosen_style
    shot["route_reason"] = "Lemo-Opuscar 风格化代码渲染（千幕 Skia 实现）"
    shot["backup_route"] = "首帧加缓慢推拉"
    payload["storyboard"] = [shot if str(item.get("id")) == str(shot_id) else item for item in shots]
    order = [str(item.get("id") or "") for item in shots]
    shot_index = order.index(str(shot_id)) if str(shot_id) in order else 0
    result = _render_one(pid, shot, preview, shot_index)
    if not result.get("ok"):
        raise RuntimeError(sanitize_visible(result.get("error")) or "这一镜没有用 Lemo-Opuscar 做成")
    info = result.get("info") or {}
    payload.setdefault("shots", {})[str(shot_id)] = {
        "status": "完成",
        "progress": 100,
        "file": result["file"],
        "error": "",
        "route": info.get("route") or "Lemo-Opuscar",
        "engine": info.get("engine") or "Lemo-Opuscar",
        "fallback": info.get("fallback") or "",
    }
    if preview:
        payload["preview_confirmed"] = False
        payload["preview_file"] = "preview.mp4"
        payload["stopped"] = False
        _reconcat_shots(pid, payload, payload["storyboard"], preview=True)
        status, step = "待确认预览", "preview"
    else:
        payload["film_confirmed"] = False
        payload["film_file"] = ""
        payload["subtitles_burned"] = False
        payload["proofread_done"] = False
        payload["needs_recut"] = True
        payload["needs_reproofread"] = True
        from pipeline.jobs import bump_revision

        bump_revision(payload)
        _reconcat_shots(pid, payload, payload["storyboard"], preview=False)
        status, step = "已用 Lemo-Opuscar 重做镜头，请重新看成片并确认", "generate"
    _write(folder / "镜头任务.json", json.dumps(payload["shots"], ensure_ascii=False, indent=2))
    _write(folder / "分镜.json", json.dumps(payload["storyboard"], ensure_ascii=False, indent=2))
    log_op(project_id=pid, action="Lemo-Opuscar 重做镜头", reason=f"镜头 {shot_id} 用风格 {chosen_style or '默认'} 渲染", target="画面生成台")
    _persist(row, payload, step, status)
    return project_view(pid)


def generate_shot_cinetic(pid: str, shot_id: str, mode: str = "") -> dict[str, Any]:
    """用 Cinetic 文字动效单独重做某一镜（试看或正式）。"""
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("script_confirmed"):
        raise RuntimeError("剧本还没有确认，后面不能正式生成")
    shots = [dict(item) for item in (payload.get("storyboard") or [])]
    shot = next((item for item in shots if str(item.get("id")) == str(shot_id)), None)
    if shot is None:
        raise RuntimeError("找不到这个镜头")
    preview = True if str(mode) == "preview" else (False if str(mode) == "final" else not bool(payload.get("preview_confirmed")))
    if not preview and not payload.get("preview_confirmed"):
        raise RuntimeError("预览还没有确认，不能正式生成")
    folder = _dir(pid)
    shot["force_route"] = "Cinetic"
    shot["route"] = "Cinetic"
    shot["route_reason"] = "Cinetic 文字动效（Skia + kinetic）"
    shot["backup_route"] = "HyperFrames"
    payload["storyboard"] = [shot if str(item.get("id")) == str(shot_id) else item for item in shots]
    order = [str(item.get("id") or "") for item in shots]
    shot_index = order.index(str(shot_id)) if str(shot_id) in order else 0
    result = _render_one(pid, shot, preview, shot_index)
    if not result.get("ok"):
        raise RuntimeError(sanitize_visible(result.get("error")) or "这一镜没有用 Cinetic 做成")
    info = result.get("info") or {}
    payload.setdefault("shots", {})[str(shot_id)] = {
        "status": "完成",
        "progress": 100,
        "file": result["file"],
        "error": "",
        "route": info.get("route") or "Cinetic",
        "engine": info.get("engine") or "Cinetic",
        "fallback": info.get("fallback") or "",
    }
    if preview:
        payload["preview_confirmed"] = False
        payload["preview_file"] = "preview.mp4"
        payload["stopped"] = False
        _reconcat_shots(pid, payload, payload["storyboard"], preview=True)
        status, step = "待确认预览", "preview"
    else:
        payload["film_confirmed"] = False
        payload["film_file"] = ""
        payload["subtitles_burned"] = False
        payload["proofread_done"] = False
        payload["needs_recut"] = True
        payload["needs_reproofread"] = True
        from pipeline.jobs import bump_revision

        bump_revision(payload)
        _reconcat_shots(pid, payload, payload["storyboard"], preview=False)
        status, step = "已用 Cinetic 重做镜头，请重新看成片并确认", "generate"
    _write(folder / "镜头任务.json", json.dumps(payload["shots"], ensure_ascii=False, indent=2))
    _write(folder / "分镜.json", json.dumps(payload["storyboard"], ensure_ascii=False, indent=2))
    log_op(project_id=pid, action="Cinetic 重做镜头", reason=f"镜头 {shot_id} 用 Cinetic 文字动效生成", target="画面生成台")
    _persist(row, payload, step, status)
    return project_view(pid)


def redraw_shot(pid: str, shot_id: str, instruction: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("preview_confirmed"):
        raise RuntimeError("预览还没有确认，不能局部改图")
    note = safe_note(instruction)
    if not note:
        raise RuntimeError("请写下这一镜要改的画面")
    shot = next((item for item in (payload.get("storyboard") or []) if str(item.get("id")) == str(shot_id)), None)
    if not shot:
        raise RuntimeError("找不到这个镜头")
    folder = _dir(pid)
    shot_dir = folder / "shots" / str(shot_id)
    current = shot_dir / "still.png"
    if current.exists():
        backup = shot_dir / "still-上一版.png"
        backup.write_bytes(current.read_bytes())
        shot["still_reference"] = str(backup)
    shot["still_prompt_extra"] = (
        f"按下面要求局部修改画面：{note}。没有点名的构图、人物和物件保持原样。"
        "画面保持正立。信纸、信封和白纸保持干净素面。"
        "禁止出现任何文字、汉字、字母、数字、商标、logo、水印或字幕。"
    )
    payload["storyboard"] = [
        shot if str(item.get("id")) == str(shot_id) else item for item in (payload.get("storyboard") or [])
    ]
    order = [str(item.get("id") or "") for item in (payload.get("storyboard") or [])]
    shot_index = order.index(str(shot_id)) if str(shot_id) in order else 0
    result = _render_one(pid, shot, False, shot_index)
    if not result.get("ok"):
        raise RuntimeError(sanitize_visible(result.get("error")) or "这一镜没有改图完成")
    info = result.get("info") or {}
    payload.setdefault("shots", {})[str(shot_id)] = {
        "status": "完成",
        "progress": 100,
        "file": result["file"],
        "error": "",
        "route": info.get("route") or "HyperFrames",
        "engine": info.get("engine") or "HyperFrames 命令行",
        "image_model": info.get("image_model") or "",
        "image_call_id": info.get("image_call_id") or "",
    }
    payload["needs_recut"] = True
    payload["needs_reproofread"] = True
    payload["film_confirmed"] = False
    payload["film_file"] = ""
    payload["subtitles_burned"] = False
    payload["proofread_done"] = False
    from pipeline.jobs import bump_revision

    bump_revision(payload)
    payload.update(_apply_vision_review(pid, payload, preview=False, row=row))
    _write(folder / "分镜.json", json.dumps(payload["storyboard"], ensure_ascii=False, indent=2))
    return _persist(row, payload, "film", "已局部改图，还要重新粗剪和校对")


def recut_after_review(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("needs_recut"):
        raise RuntimeError("现在没有需要重剪的镜头")
    folder = _dir(pid)
    shots = lock_shot_durations(payload, folder)
    payload["storyboard"] = shots
    clips = []
    fitted_dir = folder / "剪辑"
    fitted_dir.mkdir(parents=True, exist_ok=True)
    width, height, fps = frame_size(payload, False)
    kind = str(row.get("kind") or "promo")
    for shot in shots:
        shot_dir = folder / "shots" / str(shot["id"])
        html_path = shot_dir / "index.html"
        html_text = html_path.read_text(encoding="utf-8") if html_path.exists() else ""
        uses_still = "still.png" in html_text or "still.jpg" in html_text
        if is_black_shot(shot, kind):
            if uses_still:
                raise RuntimeError("黑场镜头不能使用静帧，没有进入成片")
        else:
            still = shot_dir / "still.png"
            if not still.exists():
                still = shot_dir / "still.jpg"
            inspect_still_for_packaging(still, vertical=height > width, square=height == width)
        item = (payload.get("shots") or {}).get(shot["id"]) or {}
        src = folder / str(item.get("file") or f"shots/{shot['id']}/final.mp4")
        dest = fitted_dir / f"{shot['id']}.mp4"
        if src.exists():
            fit_clip_duration(src, dest, float(shot.get("duration") or 2.4), fps=fps)
            clips.append(dest)
    code_clips = _attached_code_animation_clips(payload, folder)
    clips.extend(code_clips)
    if not clips:
        raise RuntimeError("没有做出可播放画面")
    picture = folder / "画面.mp4"
    concat_clips(clips, picture, fps=fps, width=width, height=height)
    payload["picture_file"] = "画面.mp4"
    payload["needs_recut"] = False
    payload["film_file"] = ""
    payload["film_confirmed"] = False
    if payload.get("voice_done") and (folder / "配音" / "旁白.wav").exists():
        payload["subtitles_ready"] = False
        payload["proofread_done"] = False
        payload["subtitles_burned"] = False
        payload["needs_reproofread"] = True
        _persist(row, payload, "generate", "已重新粗剪，还要重做字幕时间轴")
        return make_subtitles(pid)
    return _persist(row, payload, "film", "已重新粗剪")


def pick_cover(pid: str, seconds: float, title: str = "") -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    src = _dir(pid) / (payload.get("film_file") or "final.mp4")
    if not src.exists():
        raise RuntimeError("还没有成片，不能选定封面")
    folder = _dir(pid)
    frame = folder / "成片" / "封面底图.png"
    extract_frame(src, frame, seconds)
    text = (title or "").strip() or str(payload.get("cover_title") or "")
    if not text:
        screens = []
        for shot in payload.get("storyboard") or []:
            item = str(shot.get("screen_title") or "").strip()
            if item:
                screens.append(item)
        text = screens[0] if screens else str(row.get("name") or "")
    cover = folder / "成片" / "封面.png"
    overlay_cover_text(frame, cover, text, kind=str(row.get("kind") or ""))
    payload["cover_time"] = round(float(seconds), 3)
    payload["cover_title"] = text
    payload["cover_file"] = "成片/封面.png"
    return _persist(row, payload, row.get("step") or "export", "已选定封面")


def export_deliverables(pid: str, master: bool, stems: bool, captions: bool, cover: bool) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("film_confirmed"):
        raise RuntimeError("成片还没有确认，不能导出")
    folder = _dir(pid)
    from models.store import output_rel, output_root

    out_dir = output_root() / "local" / pid
    out_dir.mkdir(parents=True, exist_ok=True)
    exported: dict[str, str] = dict(payload.get("deliverables") or {})
    if master:
        src = folder / "画面配音.mp4"
        if not src.exists():
            src = folder / (payload.get("film_file") or "final.mp4")
        if not src.exists():
            raise RuntimeError("还没有无字幕母带")
        exported["master"] = copy_export(src, out_dir / "无字幕母带.mp4")
    if stems:
        voice = folder / "配音" / "旁白.wav"
        picture = folder / "画面.mp4"
        if not picture.exists():
            picture = folder / (payload.get("film_file") or "final.mp4")
        if voice.exists():
            exported["voice_stem"] = copy_export(voice, out_dir / "分轨-旁白.wav")
        if picture.exists():
            exported["picture_stem"] = copy_export(picture, out_dir / "分轨-画面.mp4")
        if not voice.exists() and not picture.exists():
            raise RuntimeError("还没有可导出的分轨")
    if captions:
        srt = folder / "字幕" / "中文.srt"
        if not srt.exists():
            raise RuntimeError("还没有单独字幕")
        exported["captions"] = copy_export(srt, out_dir / "中文.srt")
    if cover:
        cover_path = folder / "成片" / "封面.png"
        if not cover_path.exists():
            raise RuntimeError("还没有选定封面")
        exported["cover"] = copy_export(cover_path, out_dir / "封面.png")
    payload["deliverables"] = exported
    write_json(folder / "成片" / "交付.json", exported)
    return _persist(row, payload, "export", "已导出交付文件")


def upload_character_model(pid: str, source: Path, stem: str = "角色") -> dict[str, Any]:
    """上传已有 GLB/GLTF 模型，供三维资产台用 model-viewer 预览（Unique3D 未装时的手动入口）。"""
    row = _payload(pid)
    payload = row["payload"]
    if not source.is_file() or source.stat().st_size < 500:
        raise RuntimeError("没有收到可用的三维模型文件")
    suffix = source.suffix.lower()
    if suffix not in {".glb", ".gltf"}:
        raise RuntimeError("只支持 .glb 或 .gltf 三维模型文件")
    folder = _dir(pid)
    char_dir = folder / "角色"
    char_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = "三维模型" if str(stem or "角色") not in {"角色", "三维模型"} else (str(stem) or "角色")
    dest = char_dir / f"{safe_stem}{suffix}"
    dest.write_bytes(source.read_bytes())
    character = dict(payload.get("character") or {})
    character["model_file"] = f"角色/{dest.name}"
    payload["character"] = character
    saved = _persist(row, payload, str(row.get("step") or "character"), str(row.get("status") or ""))
    log_op(project_id=pid, action="上传三维模型", reason=f"三维资产台预览：角色/{dest.name}", target="三维资产台")
    return saved


def upload_character_vrm(pid: str, source: Path) -> dict[str, Any]:
    """上传 VRM 角色文件，供三维资产台用 three-vrm 预览。"""
    row = _payload(pid)
    payload = row["payload"]
    if not source.is_file() or source.stat().st_size < 2000:
        raise RuntimeError("没有收到可用的 VRM 文件")
    folder = _dir(pid)
    char_dir = folder / "角色"
    char_dir.mkdir(parents=True, exist_ok=True)
    dest = char_dir / "角色.vrm"
    dest.write_bytes(source.read_bytes())
    character = dict(payload.get("character") or {})
    character["vrm_file"] = "角色/角色.vrm"
    payload["character"] = character
    saved = _persist(row, payload, str(row.get("step") or "character"), str(row.get("status") or ""))
    log_op(project_id=pid, action="上传 VRM 模型", reason="三维资产台 three-vrm 预览", target="三维资产台")
    return saved


def upload_shot_live_media(pid: str, shot_id: str, source: Path) -> dict[str, Any]:
    """上传实拍视频并指定用到哪一镜。"""
    row = _payload(pid)
    payload = row["payload"]
    shots = [dict(item) for item in (payload.get("storyboard") or [])]
    target = next((item for item in shots if str(item.get("id")) == str(shot_id)), None)
    if target is None:
        raise RuntimeError("找不到这个镜头")
    if not source.is_file() or source.stat().st_size < 1000:
        raise RuntimeError("没有收到可用的实拍视频")
    suffix = (source.suffix or ".mp4").lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}:
        suffix = ".mp4"
    folder = _dir(pid)
    shot_dir = folder / "shots" / str(shot_id)
    shot_dir.mkdir(parents=True, exist_ok=True)
    dest = shot_dir / f"live{suffix}"
    dest.write_bytes(source.read_bytes())
    target["live_media"] = str(dest.relative_to(folder)).replace("\\", "/")
    target["shot_type"] = "已有素材"
    target["route"] = "已有素材"
    target["route_reason"] = "用户上传实拍用于这一镜"
    # 抽一帧静帧给看图校对和缩略图用，不改镜头画面本身
    try:
        frame = shot_dir / "still.png"
        extract_frame(dest, frame, 0.1)
    except Exception:  # noqa: BLE001
        pass
    payload["storyboard"] = shots
    payload["preview_confirmed"] = False
    payload["preview_file"] = ""
    payload["film_confirmed"] = False
    payload["film_file"] = ""
    payload["subtitles_burned"] = False
    _write(folder / "分镜.json", json.dumps(shots, ensure_ascii=False, indent=2))
    saved = _persist(row, payload, "preview", "已上传实拍用于这一镜，请重新看成片并确认")
    log_op(project_id=pid, action="上传实拍", reason=f"镜头 {shot_id} 使用上传的实拍素材", target="分镜台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "上传实拍", f"镜头 {shot_id} 使用上传的实拍素材", "分镜台")
    try:
        from pipeline.units import sync_current

        sync_current(pid)
    except Exception:  # noqa: BLE001
        pass
    return project_view(pid)


def import_existing_media(pid: str, source: Path) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not source.exists() or source.stat().st_size < 1000:
        raise RuntimeError("没有收到可剪辑的视频")
    folder = _dir(pid)
    raw = folder / "素材" / source.name
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_bytes(source.read_bytes())
    width, height, fps = frame_size(payload, False)
    dest = folder / "final.mp4"
    fit_existing_clip(raw, dest, width, height, fps)
    picture = folder / "画面.mp4"
    picture.write_bytes(dest.read_bytes())
    master = folder / "画面配音.mp4"
    master.write_bytes(dest.read_bytes())
    payload["existing_media"] = str(raw.relative_to(folder)).replace("\\", "/")
    payload["film_file"] = "final.mp4"
    payload["picture_file"] = "画面.mp4"
    payload["script_confirmed"] = True
    payload["preview_confirmed"] = True
    payload["voice_locked"] = True
    payload["voice_done"] = True
    payload["subtitles_ready"] = True
    payload["proofread_done"] = True
    payload["subtitles_burned"] = True
    payload["film_confirmed"] = False
    payload["risk_notes"] = content_risks(str(payload.get("script") or payload.get("idea") or ""))
    return _persist(row, payload, "film", "已导入素材，请看成片并确认")


def export_film(pid: str, sample: bool, watermark_text: str | None, jianying: bool = False, watermark_id: str = "") -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("film_confirmed"):
        raise RuntimeError("成片还没有确认，不能导出")
    folder = _dir(pid)
    src = folder / (payload.get("film_file") or "final.mp4")
    if not src.exists():
        raise RuntimeError("找不到成片文件")
    from pipeline import watermarks as wm

    chosen = None
    if str(watermark_id or "").strip():
        chosen = wm.resolve(str(watermark_id).strip())
        if not chosen:
            raise RuntimeError("挑选的水印不存在，请到设置里重新选择")
    from models.store import output_root

    out_dir = output_root() / "local" / pid
    out_dir.mkdir(parents=True, exist_ok=True)

    def apply_watermark(target: Path, item: dict[str, Any]) -> str:
        if item.get("kind") == "image":
            from pipeline.assemble import burn_image_watermark

            burn_image_watermark(src, target, Path(str(item.get("path"))))
            return f"已加上用户选定的图片水印「{item.get('name') or '图片水印'}」"
        text = str(item.get("text") or "").strip()
        burn_watermark(src, target, text)
        return "已加上用户选定的文字水印"

    if sample:
        dest = out_dir / "样片.mp4"
        applied = chosen
        legacy_text = (watermark_text or "").strip()
        if not applied and legacy_text:
            applied = {"kind": "text", "name": legacy_text, "text": legacy_text}
        if not applied:
            applied = wm.resolve("")
        if applied:
            reason = apply_watermark(dest, applied)
            payload["watermark_used"] = str(applied.get("name") or applied.get("text") or "水印")
            payload["watermark_reason"] = reason
        else:
            burn_watermark(src, dest, "样片")
            payload["watermark_used"] = "样片"
            payload["watermark_reason"] = "还没有选定水印，样片已标出这是样片"
        payload["sample_file"] = output_rel(dest)
    else:
        dest = out_dir / "成片.mp4"
        if chosen:
            reason = apply_watermark(dest, chosen)
            payload["film_watermark_used"] = str(chosen.get("name") or chosen.get("text") or "水印")
            payload["film_watermark_reason"] = reason
        else:
            dest.write_bytes(src.read_bytes())
            payload["film_watermark_used"] = ""
            payload["film_watermark_reason"] = "正式成片默认不加用户水印"
        payload["export_file"] = output_rel(dest)
    payload["jianying_error"] = ""
    if jianying:
        _try_export_jianying(pid, row, payload, folder)
    _write(folder / "成片" / "说明.md", json.dumps({k: payload.get(k) for k in ("export_file", "sample_file", "watermark_used", "watermark_reason", "film_watermark_used", "film_watermark_reason", "jianying_draft", "jianying_error")}, ensure_ascii=False, indent=2))
    status = "已导出"
    if jianying and payload.get("jianying_error"):
        status = "已导出。剪映草稿没有做成，原来的成片导出不受影响"
    elif jianying:
        status = "已导出，并已写出剪映草稿"
    return _persist(row, payload, "export", status)


def export_jianying_draft(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("film_confirmed"):
        raise RuntimeError("成片还没有确认，不能导出剪映草稿")
    folder = _dir(pid)
    _try_export_jianying(pid, row, payload, folder)
    if payload.get("jianying_error"):
        raise RuntimeError(str(payload.get("jianying_error")))
    return _persist(row, payload, "export", "已导出剪映草稿")


def install_jianying_draft(pid: str) -> dict[str, Any]:
    from pipeline.jianying_draft import install_project_draft

    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("film_confirmed"):
        raise RuntimeError("成片还没有确认，不能装进本机剪映")
    folder = _dir(pid)
    try:
        payload["jianying_draft"] = install_project_draft(pid, folder, payload, str(row.get("name") or pid))
        payload["jianying_error"] = ""
        payload["jianying_install_note"] = payload["jianying_draft"].get("install_note") or ""
    except Exception as exc:  # noqa: BLE001
        payload["jianying_error"] = user_message(exc, "没有装进本机剪映。原来的成片导出不受影响。")
        _persist(row, payload, "export", "没有装进本机剪映")
        raise RuntimeError(payload["jianying_error"]) from exc
    return _persist(row, payload, "export", "已装进本机剪映")


def _try_export_jianying(pid: str, row: dict[str, Any], payload: dict[str, Any], folder: Path) -> None:
    from pipeline.jianying_draft import export_project_draft, jianying_status

    try:
        payload["jianying_draft"] = export_project_draft(
            pid,
            folder,
            payload,
            str(row.get("name") or pid),
            str(row.get("kind") or "promo"),
        )
        payload["jianying_error"] = ""
        payload["jianying_note"] = "剪映草稿已写到作品导出目录。默认不烧水印，也不代替成片交付。"
    except Exception as exc:  # noqa: BLE001
        payload["jianying_error"] = user_message(exc, "剪映草稿没有做成。原来的成片导出不受影响。")
        payload["jianying_note"] = payload["jianying_error"]
        payload["jianying_status"] = jianying_status()


def prepare_character_looks(pid: str, look_path: str = "", force_2d: bool = False) -> dict[str, Any]:
    from pipeline.character3d import character_waiting, needs_character_assets, prepare_characters

    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("script_confirmed"):
        raise RuntimeError("剧本还没有确认，还不能做角色定妆")
    kind = str(row.get("kind") or "promo")
    try:
        from pipeline.workspace import combo_options

        options = combo_options(pid)
    except Exception:  # noqa: BLE001
        options = {}
    character_mode = str(options.get("character_mode") or "")
    if character_mode == "skip":
        payload["character"] = {"needed": False, "mode": "skip", "ready_for_shots": True, "skip_note": "按自定义组合跳过角色定妆。"}
        return _persist(row, payload, row.get("step") or "storyboard", "已跳过角色定妆")
    if character_mode == "2d":
        force_2d = True
    if not needs_character_assets(kind, payload):
        payload["character"] = {"needed": False, "mode": "skip", "ready_for_shots": True}
        return _persist(row, payload, row.get("step") or "storyboard", row.get("status") or "已确认剧本")
    payload = prepare_characters(pid, payload, kind, look_path=look_path, force_2d=force_2d)
    waiting = character_waiting(payload)
    if waiting == "head":
        return _persist(row, payload, "character", "待确认头部渲染图")
    if (payload.get("character") or {}).get("mode") == "2d":
        return _persist(row, payload, "storyboard", "已改用二维定妆")
    return _persist(row, payload, "storyboard", "角色定妆已做好")


def confirm_character_head(pid: str) -> dict[str, Any]:
    from pipeline.character3d import confirm_head

    row = _payload(pid)
    payload = confirm_head(pid, row["payload"])
    info = payload.get("character") or {}
    if info.get("mode") == "2d":
        return _persist(row, payload, "storyboard", "已改用二维定妆")
    return _persist(row, payload, "character", "待确认全身渲染图")


def confirm_character_body(pid: str) -> dict[str, Any]:
    from pipeline.character3d import confirm_body

    row = _payload(pid)
    payload = confirm_body(pid, row["payload"])
    return _persist(row, payload, "storyboard", "角色参考已确认")


def project_view(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    folder = _dir(pid)
    data = dict(row)
    payload = data.get("payload") or {}
    from pipeline import flows as flow_lib

    data["status"] = flow_lib.display_status(str(row.get("kind") or "promo"), str(row.get("subtype") or ""), str(row.get("status") or ""))
    if not _usable_name(str(data.get("name") or "")):
        data["name"] = _name_from_payload(pid, payload, str(data.get("name") or ""))
        row["name"] = data["name"]
        save_project({**row, "payload": json.dumps(payload, ensure_ascii=False)})
    shots = payload.get("shots") or {}
    for item in shots.values():
        if not isinstance(item, dict):
            continue
        if item.get("status") == "完成":
            item["error"] = ""
        elif item.get("error"):
            item["error"] = sanitize_visible(item.get("error"))
    if payload.get("last_error"):
        payload["last_error"] = sanitize_visible(payload.get("last_error"))
    stamp = str(row.get("updated_at") or "").replace(" ", "").replace(":", "")
    preview_rel = str(row["payload"].get("preview_file") or "preview.mp4")
    preview_ready = bool(row["payload"].get("preview_file")) and (folder / preview_rel).exists()
    film_rel = str(row["payload"].get("film_file") or "final.mp4")
    film_ready = bool(row["payload"].get("film_file")) and (folder / film_rel).exists()
    picture_rel = str(row["payload"].get("picture_file") or "画面.mp4")
    picture_ready = (folder / picture_rel).exists() or (folder / "画面.mp4").exists()
    listen_ready = (folder / "配音" / "试听.wav").exists()
    voice_ready = (folder / "配音" / "旁白.wav").exists()
    srt_ready = (folder / "字幕" / "中文.srt").exists()
    account = str(row.get("account") or "local")
    media = f"/media/projects/{account}/{pid}"
    picture_url_rel = picture_rel if (folder / picture_rel).exists() else "画面.mp4"
    data["files"] = {
        "preview": f"{media}/{preview_rel}?t={stamp}" if preview_ready else "",
        "picture": f"{media}/{picture_url_rel}?t={stamp}" if picture_ready else "",
        "film": f"{media}/{film_rel}?t={stamp}" if film_ready else "",
        "sample": f"/media/{row['payload'].get('sample_file')}?t={stamp}" if row["payload"].get("sample_file") else "",
        "export": f"/media/{row['payload'].get('export_file')}?t={stamp}" if row["payload"].get("export_file") else "",
        "voice_preview": f"{media}/配音/试听.wav?t={stamp}" if listen_ready else "",
        "voice": f"{media}/配音/旁白.wav?t={stamp}" if voice_ready else "",
        "subtitle": f"{media}/字幕/中文.srt?t={stamp}" if srt_ready else "",
        "cover": f"{media}/成片/封面.png?t={stamp}" if (folder / "成片" / "封面.png").exists() else "",
        "master": f"/media/{(payload.get('deliverables') or {}).get('master')}?t={stamp}" if (payload.get("deliverables") or {}).get("master") else "",
        "voice_stem": f"/media/{(payload.get('deliverables') or {}).get('voice_stem')}?t={stamp}" if (payload.get("deliverables") or {}).get("voice_stem") else "",
        "picture_stem": f"/media/{(payload.get('deliverables') or {}).get('picture_stem')}?t={stamp}" if (payload.get("deliverables") or {}).get("picture_stem") else "",
        "captions": f"/media/{(payload.get('deliverables') or {}).get('captions')}?t={stamp}" if (payload.get("deliverables") or {}).get("captions") else "",
        "cover_export": f"/media/{(payload.get('deliverables') or {}).get('cover')}?t={stamp}" if (payload.get("deliverables") or {}).get("cover") else "",
        "jianying_note": f"{media}/export/jianying/导出说明.md?t={stamp}" if (folder / "export" / "jianying" / "导出说明.md").exists() else "",
    }
    from pipeline.jianying_draft import jianying_status

    data["jianying_status"] = jianying_status()
    character = payload.get("character") or {}
    look_rel = character.get("look_file") or ""
    if look_rel and (folder / look_rel).exists():
        data["files"]["character_look"] = f"{media}/{look_rel}?t={stamp}"
    head_rel = character.get("head_front") or ""
    if head_rel and (folder / head_rel).exists():
        data["files"]["character_head"] = f"{media}/{head_rel}?t={stamp}"
    body_rel = character.get("body_front") or ""
    if body_rel and (folder / body_rel).exists():
        data["files"]["character_body"] = f"{media}/{body_rel}?t={stamp}"
    model_rel = str(character.get("model_file") or "")
    if not model_rel and (folder / "角色" / "角色.glb").is_file():
        model_rel = "角色/角色.glb"
    if model_rel and (folder / model_rel).exists():
        data["files"]["character_model"] = f"{media}/{model_rel}?t={stamp}"
    vrm_rel = str(character.get("vrm_file") or "")
    if not vrm_rel and (folder / "角色" / "角色.vrm").is_file():
        vrm_rel = "角色/角色.vrm"
    if vrm_rel and (folder / vrm_rel).exists():
        data["files"]["character_vrm"] = f"{media}/{vrm_rel}?t={stamp}"
    data["character_renders"] = []
    for rel in character.get("renders") or []:
        if rel and (folder / rel).exists():
            data["character_renders"].append({"name": Path(rel).name, "url": f"{media}/{rel}?t={stamp}"})
    data["voice_status"] = gpt_ready()
    data["job"] = JOBS.get(pid) or {"shots": row["payload"].get("shots") or {}}
    from app.db import list_ops, list_vision_reviews
    from pipeline.runtime import run_status

    data["ops"] = list_ops(pid, 20)
    data["vision_reviews"] = list_vision_reviews(pid, 40)
    data["run"] = run_status(pid)
    if not payload.get("vision_review"):
        loaded = _load_vision_files(pid)
        if loaded:
            payload["vision_review"] = loaded
            payload["vision_note"] = payload.get("vision_note") or loaded.get("note") or "看图校对已留下记录。"
            data["payload"] = payload
            save_project({**row, "payload": json.dumps(payload, ensure_ascii=False)})
    return data


def _timeline_target(folder: Path, payload: dict[str, Any]) -> tuple[Path, str]:
    film = folder / str(payload.get("film_file") or "final.mp4")
    if film.is_file() and film.stat().st_size > 1000:
        return film, "film"
    voiced = folder / "画面配音.mp4"
    if voiced.is_file() and voiced.stat().st_size > 1000:
        return voiced, "master"
    picture = folder / "画面.mp4"
    if picture.is_file() and picture.stat().st_size > 1000:
        return picture, "picture"
    raise RuntimeError("还没有可处理的成片或画面，先做出画面后再去静音或整理响度")


def _backup_timeline_file(folder: Path, target: Path, label: str) -> str:
    versions = folder / "versions"
    versions.mkdir(parents=True, exist_ok=True)
    stamp = now().replace("-", "").replace(":", "").replace(" ", "-")
    backup = versions / f"{target.stem}-{label}-{stamp}{target.suffix}"
    backup.write_bytes(target.read_bytes())
    return str(backup.relative_to(folder)).replace("\\", "/")


def remove_silence_timeline(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    folder = _dir(pid)
    target, which = _timeline_target(folder, payload)
    backup = _backup_timeline_file(folder, target, "去静音前")
    temp = target.with_name(target.stem + "-去静音" + target.suffix)
    if temp.exists():
        temp.unlink()
    engine = "本机 FFmpeg"
    try:
        from pipeline.skill import run_skill, skill_script

        if skill_script("silence.py"):
            run_skill("silence.py", [str(target), "-o", str(temp), "--threshold", "-35", "--min-silence", "0.6", "--margin", "0.2", "--overwrite"])
            if temp.is_file() and temp.stat().st_size > 1000:
                engine = "ffmpeg-skill"
    except Exception:  # noqa: BLE001
        engine = "本机 FFmpeg"
    if not temp.is_file() or temp.stat().st_size < 1000:
        from app.toolpath import which_tool
        import subprocess

        ffmpeg = which_tool("ffmpeg") or "ffmpeg"
        subprocess.run(
            [ffmpeg, "-y", "-i", str(target), "-vf", "silenceremove=start_periods=1:start_silence=0.15:start_threshold=-35dB:stop_periods=1:stop_duration=0.6:stop_threshold=-35dB", "-af", "silenceremove=start_periods=1:start_silence=0.15:start_threshold=-35dB:stop_periods=1:stop_duration=0.6:stop_threshold=-35dB", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(temp)],
            capture_output=True,
        )
    if not temp.is_file() or temp.stat().st_size < 1000:
        raise RuntimeError("去静音没有完成，原文件保留")
    temp.replace(target)
    info = {"engine": engine, "target": which, "backup": backup, "updated_at": now()}
    payload["timeline_tools"] = {**dict(payload.get("timeline_tools") or {}), "desilence": info}
    if which == "film":
        payload["film_confirmed"] = False
        payload["film_modified_note"] = "成片已去静音，时长可能变短。请重新看成片并确认后再导出。"
    elif which == "master":
        payload["preview_confirmed"] = False
        payload["film_confirmed"] = False
        payload["needs_recut"] = True
    log_op(project_id=pid, action="去静音", reason=f"处理 {target.name}（{engine}），上一版已保留", target="剪辑时间线台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "去静音", f"处理 {target.name}（{engine}）", "剪辑时间线台")
    return _persist(row, payload, "timeline", "已去静音")


def loudness_timeline(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    folder = _dir(pid)
    target, which = _timeline_target(folder, payload)
    backup = _backup_timeline_file(folder, target, "响度整理前")
    temp = target.with_name(target.stem + "-响度" + target.suffix)
    if temp.exists():
        temp.unlink()
    normalize_loudness(target, temp)
    if not temp.is_file() or temp.stat().st_size < 1000:
        raise RuntimeError("响度整理没有完成，原文件保留")
    temp.replace(target)
    info = {"target": which, "backup": backup, "target_lufs": -14, "true_peak": -1, "engine": edit_engine(), "updated_at": now()}
    payload["timeline_tools"] = {**dict(payload.get("timeline_tools") or {}), "loudness": info}
    if which == "film":
        payload["film_confirmed"] = False
        payload["film_modified_note"] = "成片已做响度整理，请重新看成片并确认后再导出。"
    elif which == "master":
        payload["film_confirmed"] = False
        payload["needs_recut"] = True
    log_op(project_id=pid, action="响度整理", reason=f"处理 {target.name}，目标 -14 LUFS / -1 dBTP", target="剪辑时间线台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "响度整理", f"处理 {target.name}，目标 -14 LUFS", "剪辑时间线台")
    return _persist(row, payload, "timeline", "已响度整理")


def _load_vision_files(pid: str) -> dict[str, Any] | None:
    folder = _dir(pid)
    for name in ("校对记录-正式.json", "校对记录-试看.json"):
        path = folder / name
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("shots"):
            return data
    return None


def _waiting_info(payload: dict[str, Any], kind: str = "promo", subtype: str = "") -> tuple[str, str]:
    """返回 (在等什么, 继续时回到哪个分台)，按作品类型区分文案、预览与成片说法。"""
    job = payload.get("job") or {}
    key = kind if kind != "animation" else "anime"
    if not str(payload.get("script") or "").strip() and not payload.get("film_file"):
        if not payload.get("existing_media"):
            return ("", "writer")
    if not payload.get("script_confirmed") and not payload.get("existing_media"):
        if str(payload.get("script") or "").strip():
            if key == "graphic":
                return ("确认脚本" if str(subtype or "") == "连环画" else "确认文案", "writer")
            if key == "three":
                return ("确认资产说明", "writer")
            return ("确认剧本", "writer")
        return ("开始与策划", "writer")
    from pipeline.character3d import character_waiting

    waiting = character_waiting(payload)
    if waiting == "head":
        return ("确认头部渲染图", "character")
    if waiting == "body":
        return ("确认全身渲染图", "character")
    if key == "graphic":
        if payload.get("preview_file") and not payload.get("preview_confirmed"):
            return ("确认预览", "storyboard")
        if payload.get("preview_confirmed") and not (payload.get("film_file") or payload.get("poster_files") or (payload.get("comic_pages") or {}).get("pages")):
            return ("生成成图", "generate")
        if (payload.get("film_file") or payload.get("poster_files") or (payload.get("comic_pages") or {}).get("pages")) and not payload.get("film_confirmed"):
            return ("确认成图", "generate")
        if str(job.get("delivery_status") or "") == "待客户确认":
            return ("待客户确认", "export")
        return ("", "home")
    if key == "three":
        if (payload.get("three_showcase") or payload.get("preview_file")) and not payload.get("preview_confirmed") and not payload.get("film_confirmed"):
            return ("确认 3D 预览", "generate")
        if (payload.get("three_showcase") or payload.get("model_showcase") or (payload.get("character") or {}).get("model_file")) and not payload.get("film_confirmed"):
            return ("确认成片", "generate")
        if str(job.get("delivery_status") or "") == "待客户确认":
            return ("待客户确认", "export")
        return ("", "home")
    if payload.get("preview_file") and not payload.get("preview_confirmed"):
        return ("确认预览", "storyboard")
    if payload.get("needs_recut") or payload.get("needs_reproofread"):
        return ("重新粗剪并再校对字幕", "timeline")
    if payload.get("subtitles_ready") and not payload.get("proofread_done"):
        return ("确认字幕校对", "voice")
    if payload.get("film_file") and not payload.get("film_confirmed"):
        return ("确认成片", "timeline")
    if str(job.get("delivery_status") or "") == "待客户确认":
        return ("待客户确认", "export")
    return ("", "home")


def all_projects(account: str | None = None) -> list[dict[str, Any]]:
    from pipeline import flows as flow_lib

    rows = []
    wanted = account if account is not None else current_account()
    for item in list_projects(wanted):
        row = get_project(item["id"])
        if not row:
            continue
        name = str(row.get("name") or "")
        payload = row.get("payload") or {}
        if not _usable_name(name):
            name = _name_from_payload(row["id"], payload, name)
            row["name"] = name
            save_project({**row, "payload": json.dumps(payload, ensure_ascii=False)})
        job = payload.get("job") or {}
        waiting_for, continue_station = _waiting_info(payload, str(row.get("kind") or "promo"), str(row.get("subtype") or ""))
        rows.append(
            {
                "id": row["id"],
                "name": name,
                "kind": row["kind"],
                "subtype": row["subtype"],
                "status": flow_lib.display_status(str(row.get("kind") or "promo"), str(row.get("subtype") or ""), str(row.get("status") or "")),
                "step": row["step"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "account": row.get("account") or "local",
                "archived": bool(payload.get("archived")),
                "delivery_status": str(job.get("delivery_status") or "制作中"),
                "client": str(job.get("client") or ""),
                "deadline": str(job.get("deadline") or ""),
                "waiting_for": waiting_for,
                "continue_station": continue_station,
                "film_confirmed": bool(payload.get("film_confirmed")),
            }
        )
    return rows


def set_director_lock(pid: str, data: dict[str, Any]) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if payload.get("storyboard"):
        raise RuntimeError("分镜已经写出，全片风格已经冻结，不能再改维度。")
    for key in ("director_preset", "director_borrow", "light_preset", "aesthetic_preset"):
        if key in data:
            payload[key] = data.get(key) or ""
    if "director_borrow_dims" in data:
        payload["director_borrow_dims"] = data.get("director_borrow_dims") or []
    payload.pop("director_lock", None)
    from pipeline.director_presets import apply_lock_to_payload, write_visual_bible

    apply_lock_to_payload(payload, str(row.get("kind") or "promo"), payload)
    write_visual_bible(_dir(pid), payload, str(row.get("kind") or "promo"))
    return _persist(row, payload, row.get("step") or "script", row.get("status") or "待确认剧本")


def replace_storyboard(pid: str, shots: list[dict[str, Any]]) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    payload["storyboard"] = shots
    folder = _dir(pid)
    _write(folder / "分镜.json", json.dumps(shots, ensure_ascii=False, indent=2))
    md = ["# 分镜", ""]
    for shot in shots:
        md.append(f"## {shot.get('id')} · {shot.get('visual', '')}")
        md.append(f"- 时长：{shot.get('duration')} 秒")
        md.append(f"- 画面：{shot.get('visual')}")
        if shot.get("camera"):
            md.append(f"- 运镜：{shot.get('camera')}")
        if shot.get("director_note"):
            md.append(f"- 导演标注：{shot.get('director_note')}")
        if shot.get("director_lighting") or shot.get("director_aesthetic"):
            md.append(
                f"- 布光/美学：{shot.get('director_lighting') or '按基线'} / {shot.get('director_aesthetic') or '按基线'}"
            )
        if shot.get("director_camera"):
            md.append(f"- 镜头语言：{shot.get('director_camera')}")
        md.append("")
    _write(folder / "分镜.md", "\n".join(md))
    return _persist(row, payload, row.get("step") or "preview", row.get("status") or "待试看")
