"""费用估算与上限 / 预警判断。

估算口径：
- 按次 / 按张（价格里写明「元/次」或「元/张」）：单价 × 成功次数。
- 按量 token（价格里写明「输入 ¥X/M，补全 ¥Y/M」这类人民币每百万 token 价）：按 usage_log 记录的实际 token 数折算；取不到 token 的旧记录只记次数。
- 按时长（价格里写明「元/秒」或「每秒 X 元」）：按 usage_log 记录的秒数折算；没有秒数只记次数。
- 价格待核对、按积分 / 像素 / 美元计价等其余写法：只记调用次数，不编造金额。
"""

from __future__ import annotations

import re
from typing import Any

from app.db import connect
from models.store import effective_models, load_settings


def cost_action_value() -> str:
    """费用达到上限时怎么做：block 停下不让继续正式生成；warn 只在记录里提醒。"""
    raw = str(load_settings().get("cost_action") or "block").strip().lower()
    return "warn" if raw == "warn" else "block"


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


def cost_warn_ratio_value() -> float:
    """费用预警比例（占上限的百分比，0 表示关闭）。默认 80%。"""
    raw = load_settings().get("cost_warn_ratio", 80)
    if raw in (None, ""):
        return 0.0
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return 80.0
    if value < 0:
        return 0.0
    if value > 100:
        return 100.0
    return value


def _model_price_text(model_id: str) -> str:
    """按已保存的模型配置取原价（含管理员在成本设置 / 模型管理里改过的价格与自定义模型）。"""
    for item in effective_models():
        if item.get("id") == model_id or item.get("call_id") == model_id:
            return str(item.get("price") or "")
    return ""


_UNIT_PRICE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*元\s*/\s*(?:次|张)")
_TOKEN_IN_RE = re.compile(r"输入\s*([¥￥]?)\s*(\d+(?:\.\d+)?)\s*(元)?\s*/\s*(?:M|百万)")
_TOKEN_OUT_RE = re.compile(r"(?:补全|输出)\s*([¥￥]?)\s*(\d+(?:\.\d+)?)\s*(元)?\s*/\s*(?:M|百万)")
_SECOND_PRICE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*元\s*/\s*秒|每秒\s*(\d+(?:\.\d+)?)\s*元")
_MINUTE_PRICE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*元\s*/\s*分钟")
_HOUR_PRICE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*元\s*/\s*小时")
_CHAR_PRICE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*元\s*/\s*万字符")
_CREDIT_VALUE_RE = re.compile(r"1\s*积分\s*=\s*(\d+(?:\.\d+)?)\s*元")
_CREDIT_PER_SECOND_RE = re.compile(r"每秒\s*(\d+(?:\.\d+)?)\s*积分")


def _unit_price(price: str) -> float | None:
    """元/次 或 元/张 的单价。"""
    text = (price or "").strip()
    if not text or "待核对" in text:
        return None
    match = _UNIT_PRICE_RE.search(text)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def _minute_price(price: str) -> float | None:
    text = (price or "").strip()
    if not text or "待核对" in text:
        return None
    minute = _MINUTE_PRICE_RE.search(text)
    if minute:
        try:
            return float(minute.group(1)) / 60.0
        except ValueError:
            return None
    hour = _HOUR_PRICE_RE.search(text)
    if hour:
        try:
            return float(hour.group(1)) / 3600.0
        except ValueError:
            return None
    return None


def _char_price(price: str) -> float | None:
    """元/万字符 → 每字符单价；用于按字符计费的语音模型。"""
    text = (price or "").strip()
    if not text or "待核对" in text:
        return None
    match = _CHAR_PRICE_RE.search(text)
    if not match:
        return None
    try:
        return float(match.group(1)) / 10_000.0
    except ValueError:
        return None


def _credit_second_price(price: str) -> float | None:
    """积分制视频价：取「1 积分 = X 元」与第一个「每秒 N 积分」折算成每秒人民币（按低档估算）。"""
    text = (price or "").strip()
    if not text or "待核对" in text or "积分" not in text:
        return None
    value_match = _CREDIT_VALUE_RE.search(text)
    rate_match = _CREDIT_PER_SECOND_RE.search(text)
    if not value_match or not rate_match:
        return None
    try:
        return float(value_match.group(1)) * float(rate_match.group(1))
    except ValueError:
        return None


def _token_prices(price: str) -> tuple[float, float] | None:
    """人民币每百万 token 的（输入价, 输出价）；只认明确标了 ¥/￥ 或「元」的写法，美元不换算。"""
    text = (price or "").strip()
    if not text or "待核对" in text:
        return None
    in_match = _TOKEN_IN_RE.search(text)
    out_match = _TOKEN_OUT_RE.search(text)
    if not in_match or not out_match:
        return None
    if not (in_match.group(1) or in_match.group(3)):
        return None
    if not (out_match.group(1) or out_match.group(3)):
        return None
    try:
        return float(in_match.group(2)), float(out_match.group(2))
    except ValueError:
        return None


def _second_price(price: str) -> float | None:
    """元/秒 或 每秒 X 元的单价。"""
    text = (price or "").strip()
    if not text or "待核对" in text:
        return None
    match = _SECOND_PRICE_RE.search(text)
    if not match:
        return None
    raw = match.group(1) or match.group(2)
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _known_unit_yuan(price: str) -> float | None:
    """兼容旧接口：只返回「元/次」「元/张」的单价，其它计费方式返回 None。"""
    return _unit_price(price)


def price_mode(price: str) -> str:
    """把原价文字归类：unit（按次/按张）/ token（人民币按量）/ second（按时长）/ char（按字符）/ unknown（待核对或其它）。"""
    if _unit_price(price) is not None:
        return "unit"
    if _token_prices(price) is not None:
        return "token"
    if _second_price(price) is not None or _minute_price(price) is not None or _credit_second_price(price) is not None:
        return "second"
    if _char_price(price) is not None:
        return "char"
    return "unknown"


def estimate_charge(
    price: str,
    calls: int = 0,
    tokens_in: int = 0,
    tokens_out: int = 0,
    seconds: float = 0.0,
) -> tuple[float | None, str]:
    """按模型原价与用量算一笔费用；算不出来返回 (None, 'unknown')，只记次数不编造金额。"""
    text = (price or "").strip()
    if not text or "待核对" in text:
        return None, "unknown"
    unit = _unit_price(text)
    if unit is not None:
        return unit * max(0, int(calls or 0)), "unit"
    token = _token_prices(text)
    if token is not None:
        t_in = max(0, int(tokens_in or 0))
        t_out = max(0, int(tokens_out or 0))
        if t_in + t_out <= 0:
            return None, "unknown"
        return (token[0] * t_in + token[1] * t_out) / 1_000_000, "token"
    sec = _second_price(text) or _minute_price(text) or _credit_second_price(text)
    if sec is not None:
        total_seconds = max(0.0, float(seconds or 0))
        if total_seconds <= 0:
            return None, "unknown"
        return sec * total_seconds, "second"
    char = _char_price(text)
    if char is not None:
        chars = max(0, int(tokens_in or 0))
        if chars <= 0:
            return None, "unknown"
        return char * chars, "char"
    return None, "unknown"


def estimate_project_cost(project_id: str) -> dict[str, Any]:
    conn = connect()
    rows = conn.execute(
        """
        SELECT model, COUNT(*) AS n,
               COALESCE(SUM(tokens_in), 0) AS tokens_in,
               COALESCE(SUM(tokens_out), 0) AS tokens_out,
               COALESCE(SUM(seconds), 0) AS seconds
        FROM usage_log WHERE project_id=? AND ok=1 GROUP BY model
        """,
        (project_id,),
    ).fetchall()
    conn.close()
    known = 0.0
    unknown = 0
    counted = 0
    breakdown: list[dict[str, Any]] = []
    for row in rows:
        model = str(row["model"] or "")
        times = int(row["n"] or 0)
        counted += times
        price = _model_price_text(model)
        cost, mode = estimate_charge(
            price,
            times,
            int(row["tokens_in"] or 0),
            int(row["tokens_out"] or 0),
            float(row["seconds"] or 0),
        )
        if cost is None:
            unknown += times
            breakdown.append({"model": model, "calls": times, "mode": mode, "yuan": None, "price": price})
            continue
        known += cost
        breakdown.append({"model": model, "calls": times, "mode": mode, "yuan": round(cost, 4), "price": price})
    return {
        "known_yuan": round(known, 4),
        "unknown_calls": unknown,
        "calls": counted,
        "breakdown": breakdown,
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


def cost_warning_reached(project_id: str) -> tuple[bool, str]:
    """达到上限的预警比例（如 80%）时返回提醒，不拦截生成。"""
    ratio = cost_warn_ratio_value()
    limit = cost_limit_value()
    if limit is None or ratio <= 0:
        return False, ""
    estimate = estimate_project_cost(project_id)
    if not estimate.get("known_yuan"):
        return False, ""
    threshold = limit * ratio / 100.0
    if estimate["known_yuan"] >= threshold:
        return True, (
            f"这部作品的费用估算大约 {estimate['known_yuan']} 元，已达到上限 {limit} 元的 {ratio:g}% 预警线。"
            "这是估算，到达上限前不会拦截生成。"
        )
    return False, ""
