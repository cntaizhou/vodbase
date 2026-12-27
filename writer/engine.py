from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.db import log_usage
from app.paths import SKILLS
from models.client import ModelCallError, chat
from models.store import pick_models, provider_keys


def _read_skill(path: Path, limit: int = 1800) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")[:limit]


def _selected_skills(extra_skills: list[str] | None) -> str:
    chunks = []
    for item in extra_skills or []:
        rel = str(item or "").strip()
        if not rel:
            continue
        path = SKILLS / rel / "SKILL.md"
        if not path.is_file():
            path = SKILLS / rel
        if path.is_file():
            chunks.append(f"【用户选用的编剧技能 {rel}】\n" + _read_skill(path, 2200))
    return "\n\n".join(chunks)


def method_text(kind: str, extra_skills: list[str] | None = None, extra_templates: list[str] | None = None) -> str:
    drama = _read_skill(SKILLS / "drama-skills" / "short-drama-develop" / "SKILL.md")
    write = _read_skill(SKILLS / "drama-skills" / "short-drama-write" / "SKILL.md")
    dialogue = _read_skill(SKILLS / "screenwriting-skills" / "sw-dialogue" / "SKILL.md")
    structure = _read_skill(SKILLS / "screenwriting-skills" / "sw-story-structure" / "SKILL.md", 1200)
    selected = _selected_skills(extra_skills)
    template_text = ""
    if extra_templates:
        template_text = "参考模板与结构要求：" + "；".join(str(item)[:80] for item in extra_templates if str(item).strip())
    if selected or template_text:
        prefix = "\n".join(part for part in (selected, template_text) if part) + "\n"
    else:
        prefix = ""
    if kind == "promo":
        base = (
            "宣传广告走短篇幅结构。策划要有卖点、受众、时长、必须出现的文字、创意概念和时长分配。"
            "时长分配包括开头吸引、展示卖点、结尾行动号召。确认稿列出必须出现和禁止出现的表述。\n"
            + dialogue
            + "\n"
            + structure
        )
    elif kind == "graphic":
        base = (
            "平面作品走海报或连环画。策划要写清画幅、画面主体、构图和必须出现的物件。"
            "确认稿按画面写出看得见的内容。不要把作品类型词写进画面。纸面要求素面时不要安排字迹。\n"
            + structure
        )
    elif kind == "social":
        base = (
            "社媒视频走短时长社交短片。策划要写清画幅、风格、时长和开头如何抓住观看。"
            "不要写成微短剧一集或宣传广告。普通镜头尽量不超过 3 秒。"
            "模板秒数和一镜到底只作风格参考。画面内文字由后期叠上。\n"
            + dialogue
            + "\n"
            + structure
        )
    else:
        base = drama + "\n" + write + "\n" + dialogue
    return prefix + base


def _project_skill_selection(project_id: str) -> tuple[list[str], list[str]]:
    try:
        from pipeline.workspace import combo_options

        options = combo_options(project_id)
        return list(options.get("writer_skills") or []), list(options.get("writer_templates") or [])
    except Exception:  # noqa: BLE001
        return [], []


def call_writer(
    kind: str,
    tier: str,
    stage: str,
    prompt: str,
    project_id: str,
    method_extra: str = "",
    use_method: bool = True,
    system: str = "",
    capability: str = "文本推理",
) -> dict[str, Any]:
    cap = str(capability or "文本推理")
    candidates = pick_models(
        cap,
        tier,
        project_id=project_id,
        fallback_capability="" if cap == "文本推理" else "文本推理",
    )
    errors: list[str] = []
    fallback_note = ""
    system_prompt = system or "你是千幕编剧。只输出用户要求的中文正文，不要解释工具名。"
    for index, model in enumerate(candidates):
        if not model.get("call_id") and model.get("call_id_status") == "待核对":
            errors.append(f"{model['id']} 调用 ID 待核对")
            continue
        if cap not in (model.get("capabilities") or []) and not (cap != "文本推理" and "文本推理" in (model.get("capabilities") or [])):
            errors.append(f"{model['id']} 不具备「{cap}」能力")
            continue
        if not provider_keys(model["provider"]):
            errors.append(f"{model['provider']} 没有可用密钥")
            continue
        try:
            method = (
                method_text(kind, *_project_skill_selection(project_id)) + ("\n\n" + method_extra if method_extra else "")
                if use_method
                else (method_extra or "")
            )
            user_content = (method + "\n\n" if method else "") + prompt
            result = chat(
                model["provider"],
                model,
                [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                timeout=180,
            )
            if model["provider"] != "unicom" and index > 0:
                fallback_note = f"这次改用了后备模型 {model['name']}"
            log_usage(
                project_id=project_id,
                provider=model["provider"],
                model=model["id"],
                capability=cap,
                tier=tier,
                stage=stage,
                key_mask=result.get("key_mask"),
                elapsed_ms=result.get("elapsed_ms"),
                tokens_in=result.get("tokens_in") or 0,
                tokens_out=result.get("tokens_out") or 0,
                ok=True,
            )
            result["fallback_note"] = fallback_note
            result["tier"] = tier
            return result
        except ModelCallError as exc:
            errors.append(f"{model['provider']}/{model['id']}: {exc}")
            log_usage(
                project_id=project_id,
                provider=model["provider"],
                model=model["id"],
                capability=cap,
                tier=tier,
                stage=stage,
                ok=False,
                detail=str(exc)[:300],
            )
            if model["provider"] == "unicom":
                fallback_note = "联通调用失败，改用后备模型"
            continue
    raise RuntimeError("没有调通文本模型。请检查密钥后重试。")


def extract_json(text: str) -> dict[str, Any] | None:
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
