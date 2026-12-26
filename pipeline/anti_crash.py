from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.paths import ROOT
from pipeline.director_presets import strip_gear, style_prompt_extra

RULES_PATH = ROOT / "presets" / "rules" / "anti-crash.md"
STATE_WORDS = ("换装", "换成", "受伤", "流血", "白天变夜", "入夜", "夜装", "便装改", "湿透", "弄脏")
HAND_WORDS = ("手", "手指", "手掌")
FOOT_WORDS = ("脚", "足")
HEAD_WORDS = ("头", "脸特写", "面部特写")


def rules_text() -> str:
    if RULES_PATH.exists():
        return RULES_PATH.read_text(encoding="utf-8")
    return "资产描述词定稿后逐字复用。状态变化另建新资产。提示词写画面里有什么。"


def bible_rules_block() -> str:
    return (
        "## 防翻车纪律\n"
        "- 资产描述词定稿后逐字复用，不换同义词。\n"
        "- 换装、受伤、白天变夜晚另建新资产，旧资产不覆盖。\n"
        "- 道具母板单件、干净背景，画面里没有人和手。\n"
        "- 场景先出无人空镜，三分之四视角。竖屏用竖构图。\n"
        "- 提示词写画面里有什么。素面纸写成干净素面。\n"
        "- 每镜写全，写明角色数量。动作写成过程。"
    )


def _guess_character_desc(payload: dict[str, Any]) -> str:
    character = payload.get("character") or {}
    if character.get("look_note"):
        return str(character.get("look_note"))
    text = str(payload.get("script") or payload.get("idea") or "一位人物")
    return " ".join(text.split())[:80]


def lock_assets(payload: dict[str, Any]) -> list[dict[str, Any]]:
    existing = list(payload.get("locked_assets") or [])
    by_id = {str(item.get("id")): item for item in existing if item.get("id")}
    desc = _guess_character_desc(payload)
    if "主角" not in by_id:
        by_id["主角"] = {
            "id": "主角",
            "kind": "character",
            "desc": desc,
            "use": "锁定角色外形，后续镜头逐字复用",
            "state": "default",
        }
    script = str(payload.get("script") or "") + str(payload.get("idea") or "")
    for word in STATE_WORDS:
        if word in script:
            new_id = f"主角-{word}"
            if new_id not in by_id:
                by_id[new_id] = {
                    "id": new_id,
                    "kind": "character",
                    "desc": f"{desc}。当前状态：{word}后的外形单独锁定",
                    "use": "锁定变化后的外形，不覆盖旧资产",
                    "state": word,
                    "parent": "主角",
                }
    scene = str(payload.get("aspect") or "")
    if "场景" not in by_id:
        by_id["场景"] = {
            "id": "场景",
            "kind": "scene",
            "desc": "无人空镜，三分之四视角，空间结构清楚",
            "use": "锁定场景空间。竖屏项目用竖构图",
            "state": "empty",
        }
    if "道具" not in by_id and any(word in script for word in ("杯", "瓶", "盒", "信", "纸", "产品")):
        by_id["道具"] = {
            "id": "道具",
            "kind": "prop",
            "desc": "单件道具，干净背景，画面里只有这件物品",
            "use": "锁定道具外形",
            "state": "clean",
        }
    payload["locked_assets"] = list(by_id.values())
    payload["asset_aspect"] = scene
    return payload["locked_assets"]


def asset_prompt_lines(payload: dict[str, Any] | None) -> str:
    payload = payload or {}
    assets = payload.get("locked_assets") or lock_assets(payload)
    lines = []
    for item in assets:
        lines.append(f"{item.get('id')}的固定描述：{item.get('desc')}。这张参考用于{item.get('use')}。")
    return "".join(lines)


def positive_paper() -> str:
    return "信纸、信封、白纸和纸面是干净素面，纸纹均匀，颜色平整。"


def limb_count_text(visual: str) -> str:
    text = visual or ""
    bits = []
    if any(word in text for word in HAND_WORDS):
        bits.append("画面里只有两只手，属于同一个人，手指数量清楚。")
    if any(word in text for word in FOOT_WORDS):
        bits.append("画面里只有两只脚，属于同一个人。")
    if any(word in text for word in HEAD_WORDS) and "特写" in text:
        bits.append("画面里只有一个头，五官完整属于同一个人。")
    return "".join(bits)


def complete_shot_visual(shot: dict[str, Any], payload: dict[str, Any] | None = None) -> str:
    payload = payload or {}
    visual = str(shot.get("visual") or "").replace("同上", "").strip()
    people = "画面里有一位角色。"
    if any(word in visual for word in ("两人", "二人", "双方", "他们")):
        people = "画面里有两位角色，表情和动作分别属于各自的人。"
    action = visual if visual else "主体停在画面中，动作从开始到停下都能看见。"
    if "然后" not in action and "接着" not in action:
        action = action.rstrip("。") + "。动作按开始、经过和停下写清楚。"
    return strip_gear(f"{action}{people}")


def still_discipline_extra(shot: dict[str, Any], payload: dict[str, Any] | None = None, kind: str = "", aspect: str = "") -> str:
    payload = payload or {}
    visual = complete_shot_visual(shot, payload)
    parts = [
        style_prompt_extra(payload),
        visual,
        positive_paper(),
        limb_count_text(str(shot.get("visual") or "")),
        "道具只出现这一件，背景干净，画面里只有物品本身。",
        "场景保持无人空镜能看清的空间关系，三分之四视角。",
    ]
    aspect_key = str(aspect or payload.get("aspect") or "").replace("：", ":")
    if aspect_key in {"9:16", "3:4"}:
        parts.append("竖构图，画面正立，人物头部朝画面上方。")
    if kind == "graphic":
        parts.append("纸面保持干净素面。")
    return strip_gear("".join(part for part in parts if part))


def look_discipline_extra(payload: dict[str, Any] | None = None) -> str:
    payload = payload or {}
    lock_assets(payload)
    return strip_gear(
        asset_prompt_lines(payload)
        + "单人全身，正面站立，双手自然下垂。画面里只有两只手，属于同一个人。"
        + style_prompt_extra(payload)
    )


def rewrite_shot_from_issues(
    shot: dict[str, Any],
    issues: list[dict[str, Any]],
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = payload or {}
    lock_assets(payload)
    visual = str(shot.get("visual") or "")
    extras = [str(shot.get("still_prompt_extra") or "").strip()]
    details = " ".join(str(item.get("detail") or "") for item in issues)
    kinds = {str(item.get("kind") or "") for item in issues}
    if "continuity" in kinds or any(word in details for word in ("不一致", "不是同一个人", "换了脸", "服装变了")):
        extras.append("角色外形按已锁定描述词逐字写出：" + _guess_character_desc(payload) + "。参考图用于锁定同一人的发型、服装和五官。")
        visual = complete_shot_visual({**shot, "visual": visual}, payload)
    if "limbs" in kinds or any(word in details for word in ("多手", "多指", "多余肢体", "三只手", "多脚")):
        extras.append(limb_count_text(visual + "手") or "画面里只有两只手，属于同一个人，手指数量清楚。")
    if "text" in kinds or any(word in details for word in ("纸面", "出字", "字迹", "文字")):
        extras.append(positive_paper() + "确认过的字留到后期叠上，画面里是干净纸面和空白包装。")
    if any(word in details for word in ("场景", "漂移", "换了房间", "空间变了")):
        extras.append("场景保持同一处无人空镜能看清的空间，三分之四视角，光线状态与上一镜相同。")
    shot = dict(shot)
    shot["visual"] = visual.replace("同上", "")
    shot["still_prompt_extra"] = strip_gear(" ".join(part for part in extras if part))
    shot["rewrite_note"] = "已按防翻车纪律改写提示词，没有盲目重试。"
    return shot


def storyboard_rules_text() -> str:
    return (
        "每一镜写全看得见的内容，写明角色数量，不要写同上。"
        "动作写成开始、经过和停下。多人镜头把表情和动作绑到具体角色。"
        "同一角色沿用已锁定描述词，不换同义词。"
        "提示词写画面里有什么。画面内文字只写在后期叠字说明里。"
        "提示词正文不写器材型号、焦段数字、光圈值和档位名。"
    )


def rules_brief() -> str:
    text = rules_text()
    return text[:400]
