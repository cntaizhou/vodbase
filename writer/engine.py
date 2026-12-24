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


def method_text(kind: str) -> str:
    drama = _read_skill(SKILLS / "drama-skills" / "short-drama-develop" / "SKILL.md")
    write = _read_skill(SKILLS / "drama-skills" / "short-drama-write" / "SKILL.md")
    dialogue = _read_skill(SKILLS / "screenwriting-skills" / "sw-dialogue" / "SKILL.md")
    structure = _read_skill(SKILLS / "screenwriting-skills" / "sw-story-structure" / "SKILL.md", 1200)
    if kind == "promo":
        return (
            "宣传广告走短篇幅结构。策划要有卖点、受众、时长、必须出现的文字、创意概念和时长分配。"
            "时长分配包括开头吸引、展示卖点、结尾行动号召。确认稿列出必须出现和禁止出现的表述。\n"
            + dialogue
            + "\n"
            + structure
        )
    if kind == "graphic":
        return (
            "平面作品走海报或连环画。策划要写清画幅、画面主体、构图和必须出现的物件。"
            "确认稿按画面写出看得见的内容。不要把作品类型词写进画面。纸面要求素面时不要安排字迹。\n"
            + structure
        )
    if kind == "social":
        return (
            "社媒视频走短时长社交短片。策划要写清画幅、风格、时长和开头如何抓住观看。"
            "不要写成微短剧一集或宣传广告。普通镜头尽量不超过 3 秒。"
            "模板秒数和一镜到底只作风格参考。画面内文字由后期叠上。\n"
            + dialogue
            + "\n"
            + structure
        )
    return drama + "\n" + write + "\n" + dialogue


def call_writer(kind: str, tier: str, stage: str, prompt: str, project_id: str) -> dict[str, Any]:
    candidates = pick_models("文本推理", tier)
    errors: list[str] = []
    fallback_note = ""
    for index, model in enumerate(candidates):
        if not model.get("call_id") and model.get("call_id_status") == "待核对":
            errors.append(f"{model['id']} 调用 ID 待核对")
            continue
        if "文本推理" not in (model.get("capabilities") or []):
            errors.append(f"{model['id']} 不是文本模型")
            continue
        if not provider_keys(model["provider"]):
            errors.append(f"{model['provider']} 没有可用密钥")
            continue
        try:
            result = chat(
                model["provider"],
                model,
                [
                    {"role": "system", "content": "你是千幕编剧。只输出用户要求的中文正文，不要解释工具名。"},
                    {"role": "user", "content": method_text(kind) + "\n\n" + prompt},
                ],
                timeout=180,
            )
            if model["provider"] != "unicom" and index > 0:
                fallback_note = f"这次改用了后备模型 {model['name']}"
            log_usage(
                project_id=project_id,
                provider=model["provider"],
                model=model["id"],
                capability="文本推理",
                tier=tier,
                stage=stage,
                key_mask=result.get("key_mask"),
                elapsed_ms=result.get("elapsed_ms"),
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
                capability="文本推理",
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
