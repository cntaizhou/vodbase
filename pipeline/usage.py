from __future__ import annotations

from typing import Any

from app.db import connect

from pipeline.cost import _known_unit_yuan, _model_price_text


def _project_names() -> dict[str, str]:
    conn = connect()
    rows = conn.execute("SELECT id, name FROM projects").fetchall()
    conn.close()
    return {str(row["id"]): str(row["name"] or row["id"]) for row in rows}


def _price_for(model: str) -> tuple[float | None, str]:
    price = _model_price_text(model)
    unit = _known_unit_yuan(price)
    return unit, price


def _empty_bucket() -> dict[str, Any]:
    return {
        "calls": 0,
        "ok": 0,
        "failed": 0,
        "elapsed_ms": 0,
        "known_yuan": 0.0,
        "unknown_calls": 0,
        "priced_calls": 0,
    }


def _add_row(bucket: dict[str, Any], row: Any) -> None:
    calls = int(row["n"] or 0)
    ok_n = int(row["ok_n"] or 0)
    failed = calls - ok_n
    elapsed = int(row["elapsed_ms"] or 0)
    model = str(row["model"] or "")
    unit, _ = _price_for(model)
    bucket["calls"] += calls
    bucket["ok"] += ok_n
    bucket["failed"] += failed
    bucket["elapsed_ms"] += elapsed
    if unit is None:
        bucket["unknown_calls"] += calls
    else:
        bucket["priced_calls"] += ok_n
        bucket["known_yuan"] = round(bucket["known_yuan"] + unit * ok_n, 4)


def _round(bucket: dict[str, Any]) -> dict[str, Any]:
    result = dict(bucket)
    result["known_yuan"] = round(float(result["known_yuan"]), 4)
    result["elapsed_seconds"] = round(result["elapsed_ms"] / 1000, 1)
    return result


def usage_summary(project_id: str | None = None) -> dict[str, Any]:
    """本机用量与费用估算（按项目汇总）。价格待核对或按量计价的模型只记次数，不编造金额。"""
    names = _project_names()
    conn = connect()
    where = ""
    params: tuple[Any, ...] = ()
    if project_id:
        where = "WHERE project_id=?"
        params = (project_id,)
    project_rows = conn.execute(
        f"""
        SELECT project_id, model, COUNT(*) AS n, COALESCE(SUM(ok), 0) AS ok_n,
               COALESCE(SUM(elapsed_ms), 0) AS elapsed_ms, MAX(created_at) AS last_at
        FROM usage_log {where}
        GROUP BY project_id, model
        ORDER BY project_id
        """,
        params,
    ).fetchall()
    detail_rows = conn.execute(
        f"""
        SELECT provider, model, capability, tier, COUNT(*) AS n, COALESCE(SUM(ok), 0) AS ok_n,
               COALESCE(SUM(elapsed_ms), 0) AS elapsed_ms
        FROM usage_log {where}
        GROUP BY provider, model, capability, tier
        ORDER BY n DESC
        """,
        params,
    ).fetchall()
    recent_rows = conn.execute(
        f"""
        SELECT id, project_id, provider, model, capability, tier, stage, key_mask,
               elapsed_ms, ok, created_at
        FROM usage_log {where}
        ORDER BY id DESC LIMIT 50
        """,
        params,
    ).fetchall()
    conn.close()

    per_project: dict[str, dict[str, Any]] = {}
    for row in project_rows:
        pid = str(row["project_id"] or "")
        bucket = per_project.setdefault(
            pid,
            {
                **_empty_bucket(),
                "project_id": pid,
                "project_name": names.get(pid) or ("未关联作品" if not pid else pid),
                "last_at": "",
                "models": [],
            },
        )
        _add_row(bucket, row)
        bucket["last_at"] = max(str(bucket.get("last_at") or ""), str(row["last_at"] or ""))
        unit, price = _price_for(str(row["model"] or ""))
        bucket["models"].append(
            {
                "model": str(row["model"] or ""),
                "calls": int(row["n"] or 0),
                "ok": int(row["ok_n"] or 0),
                "failed": int(row["n"] or 0) - int(row["ok_n"] or 0),
                "elapsed_ms": int(row["elapsed_ms"] or 0),
                "priced": unit is not None,
                "unit_yuan": unit,
                "price_note": price or "价格待核对",
                "known_yuan": round(unit * int(row["ok_n"] or 0), 4) if unit is not None else 0.0,
            }
        )

    projects: list[dict[str, Any]] = []
    total = _empty_bucket()
    for bucket in per_project.values():
        rounded = _round(bucket)
        rounded["models"].sort(key=lambda item: (-item["calls"], item["model"]))
        projects.append(rounded)
        # 汇总走同一聚合口径
        for key in ("calls", "ok", "failed", "elapsed_ms", "unknown_calls", "priced_calls"):
            total[key] += bucket[key]
        total["known_yuan"] = round(total["known_yuan"] + bucket["known_yuan"], 4)
    projects.sort(key=lambda item: (-item["calls"], item["project_name"]))

    models: list[dict[str, Any]] = []
    for row in detail_rows:
        unit, price = _price_for(str(row["model"] or ""))
        n = int(row["n"] or 0)
        ok_n = int(row["ok_n"] or 0)
        models.append(
            {
                "provider": str(row["provider"] or ""),
                "model": str(row["model"] or ""),
                "capability": str(row["capability"] or ""),
                "tier": str(row["tier"] or ""),
                "calls": n,
                "ok": ok_n,
                "failed": n - ok_n,
                "elapsed_ms": int(row["elapsed_ms"] or 0),
                "priced": unit is not None,
                "unit_yuan": unit,
                "price_note": price or "价格待核对",
                "known_yuan": round(unit * ok_n, 4) if unit is not None else 0.0,
            }
        )

    recent = []
    for row in recent_rows:
        item = dict(row)
        item["ok"] = bool(item.get("ok"))
        recent.append(item)

    summary = _round(total)
    return {
        "estimate": True,
        "note": "这是本机用量汇总和费用估算，不是账单。价格待核对或按量计费的模型只记调用次数，不写金额。",
        "project_id": project_id or "",
        "totals": summary,
        "projects": projects,
        "models": models,
        "recent": recent,
    }
