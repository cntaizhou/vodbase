from __future__ import annotations

from typing import Any

STYLE_WORDS = ("动画", "水墨", "皮影", "剪纸", "像素", "漫画", "微缩", "板书", "蓝图", "黏土", "定格", "风格化")
PHASE1_PICTURE_ROUTE = "HyperFrames"


def assign_route(shot: dict[str, Any], project: dict[str, Any]) -> dict[str, Any]:
    kind = shot.get("shot_type") or ""
    desc = f"{shot.get('visual', '')} {project.get('style', '')} {project.get('idea', '')}"
    work = project.get("kind")
    reason = ""
    route = ""
    backup = ""

    if shot.get("existing_media"):
        route, reason, backup = "已有素材", "镜头使用已有素材", ""
    elif kind == "产品展示" or (work == "promo" and ("功能演示" in desc or "主视觉" in desc or kind == "产品展示")):
        route, reason, backup = "Cinetic", "宣传广告的产品展示、功能演示或品牌主视觉", "HyperFrames"
    elif kind in {"片头片尾", "信息包装"} and shot.get("overlay"):
        route, reason, backup = "HyperFrames", "叠在其他画面上的包装", "ffmpeg 拼接"
    elif kind == "文字动效" and work == "promo":
        route, reason, backup = "Cinetic", "宣传广告里承担主要画面的文字动效", "HyperFrames"
    elif kind in {"文字动效", "片头片尾", "信息包装"}:
        route, reason, backup = "HyperFrames", "其余文字动效或包装", "Cinetic"
    elif any(word in desc for word in STYLE_WORDS) or kind == "风格化动画":
        route, reason, backup = "Lemo-Opuscar", "画面或风格要求属于风格化", "AI 生图生视频"
    elif kind == "剧情表演" or "写实" in desc:
        route, reason, backup = "AI 生图生视频", "剧情表演或写实人物", "首帧加缓慢推拉"
    elif kind == "空镜氛围":
        if any(word in desc for word in STYLE_WORDS):
            route, reason, backup = "Lemo-Opuscar", "风格化空镜", "首帧加缓慢推拉"
        else:
            route, reason, backup = "AI 生图生视频", "空镜氛围", "首帧加缓慢推拉"
    elif work == "promo":
        route, reason, backup = "Cinetic", "宣传广告未命中其他规则时的默认路线", "HyperFrames"
    else:
        route, reason, backup = "AI 生图生视频", "其他作品未命中规则时的默认路线", "首帧加缓慢推拉"

    # 用户在某一镜显式指定路线时，只改这一镜；其他镜头仍按上面的默认规则。
    if shot.get("force_route"):
        forced = str(shot.get("force_route") or "").strip()
        route = forced
        reason = f"用户为这一镜指定 {forced} 路线"
        backup = "首帧加缓慢推拉" if forced in {"AI 生图生视频", "Lemo-Opuscar", "Cinetic"} else "HyperFrames"
        if forced == "AI 生图生视频":
            reason = "用户为这一镜指定 AI 生视频模型路线，先出首帧再交给视频模型"
    # 宣传广告和微短剧这一期都用已接通的出图加包装路线做出画面，不把未跑通的视频路线标成已用上。
    if work in {"promo", "drama", "graphic", "social"} and route != "已有素材" and not shot.get("force_route"):
        if route != PHASE1_PICTURE_ROUTE:
            reason = f"这一期画面先出静帧再包装。原调度指向 {route}，本镜头改由已接通路线做出画面"
        route = PHASE1_PICTURE_ROUTE
        backup = "Cinetic" if work == "promo" else "首帧加缓慢推拉"
        combo_route = str((project.get("combo_options") or {}).get("picture_route") or "")
        if combo_route == "hyperframes":
            reason += "。按自定义组合优先走 HyperFrames 静帧包装路线"
        elif combo_route == "still":
            reason += "。按自定义组合走先出静帧再包装"

    shot = dict(shot)
    shot["route"] = route
    shot["route_reason"] = reason
    shot["backup_route"] = backup
    return shot
