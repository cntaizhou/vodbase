from __future__ import annotations

from typing import Any

from app.db import connect
from models.catalog import catalog_models
from models.store import load_settings


def cost_limit_value() -> float | None:
    raw = load_settings().get("cost_limit")
    if raw in (None, ""):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value < 0:
        return None
    return value


def _model_price_text(model_id: str) -> str:
    for item in catalog_models():
        if item.get("id") == model_id or item.get("call_id") == model_id:
            return str(item.get("price") or "")
    return ""


def _known_unit_yuan(price: str) -> float | None:
    text = (price or "").strip()
    if not text or "待核对" in text:
        return None
    if "元/次" in text:
        digits = "".join(ch if ch.isdigit() or ch == "." else " " for ch in text).split()
        if digits:
            try:
                return float(digits[0])
            except ValueError:
                return None
    return None


def estimate_project_cost(project_id: str) -> dict[str, Any]:
    conn = connect()
    rows = conn.execute(
        "SELECT model, COUNT(*) AS n FROM usage_log WHERE project_id=? AND ok=1 GROUP BY model",
        (project_id,),
    ).fetchall()
    conn.close()
    known = 0.0
    unknown = 0
    counted = 0
    for row in rows:
        model = str(row["model"] or "")
        times = int(row["n"] or 0)
        counted += times
        unit = _known_unit_yuan(_model_price_text(model))
        if unit is None:
            unknown += times
            continue
        known += unit * times
    return {
        "known_yuan": round(known, 4),
        "unknown_calls": unknown,
        "calls": counted,
        "estimate": True,
    }


def cost_limit_reached(project_id: str) -> tuple[bool, str]:
    limit = cost_limit_value()
    if limit is None:
        return False, ""
    estimate = estimate_project_cost(project_id)
    if estimate["unknown_calls"] and not estimate["known_yuan"]:
        return False, ""
    if estimate["known_yuan"] >= limit:
        return True, (
            f"这部作品的费用估算大约 {estimate['known_yuan']} 元，已经达到上限 {limit} 元。"
            "这是估算。已完成的部分还在。"
        )
    return False, ""
