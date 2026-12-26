from __future__ import annotations

import copy
import json
import shutil
import zipfile
from pathlib import Path
from typing import Any

from app.db import connect, log_op, now
from app.paths import OUTPUTS, ROOT
from app.runtime_ctx import current_account
from pipeline import project as proj
from pipeline.cost import estimate_project_cost

JOB_FIELDS = (
    "client",
    "deadline",
    "delivery_status",
    "scope",
    "agreed_revisions",
    "promo_authorized",
    "note",
    "portrait_rights",
    "location_rights",
    "music_rights",
)
DELIVERY_STATUS = {"制作中", "待客户确认", "已交付"}


def _append_schedule(pid: str, action: str, reason: str, station: str = "") -> None:
    from pipeline.workspace import _append_schedule as _append

    _append(pid, action, reason, station)


def _job(payload: dict[str, Any]) -> dict[str, Any]:
    job = dict(payload.get("job") or {})
    job.setdefault("client", "")
    job.setdefault("deadline", "")
    job.setdefault("delivery_status", "制作中")
    job.setdefault("scope", "")
    job.setdefault("agreed_revisions", None)
    job.setdefault("promo_authorized", False)
    job.setdefault("note", "")
    job.setdefault("portrait_rights", "")
    job.setdefault("location_rights", "")
    job.setdefault("music_rights", "")
    job.setdefault("delivered_at", "")
    return job


def client_groups() -> list[dict[str, Any]]:
    """广告公司补充：作品按客户或项目分组，客户素材不串用。"""
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in proj.all_projects():
        if item.get("archived"):
            continue
        client = str(item.get("client") or "").strip() or "未指定客户"
        groups.setdefault(client, []).append(item)
    result = []
    for client, items in sorted(groups.items(), key=lambda pair: (pair[0] == "未指定客户", pair[0])):
        result.append({"client": client, "count": len(items), "items": items})
    return result


def job_info(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    job = _job(payload)
    agreed = job.get("agreed_revisions")
    rounds = int(payload.get("revision_rounds") or 0)
    return {
        "job": job,
        "revision_rounds": rounds,
        "revision_over": bool(agreed not in (None, "") and rounds > int(agreed)),
        "revision_warning": str(payload.get("revision_warning") or ""),
        "client_confirmations": payload.get("client_confirmations") or [],
        "delivery_history": payload.get("delivery_history") or [],
        "delivered_snapshot": str(payload.get("delivered_snapshot") or ""),
        "archived": bool(payload.get("archived")),
        "archived_at": str(payload.get("archived_at") or ""),
    }


def save_job(pid: str, data: dict[str, Any]) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row["payload"]
    job = _job(payload)
    for key in JOB_FIELDS:
        if key not in data:
            continue
        value = data.get(key)
        if key == "agreed_revisions":
            if value in (None, ""):
                job[key] = None
            else:
                try:
                    count = int(value)
                except (TypeError, ValueError):
                    raise RuntimeError("约定修改次数要填非负整数")
                if count < 0:
                    raise RuntimeError("约定修改次数要填非负整数")
                job[key] = count
        elif key == "promo_authorized":
            job[key] = bool(value)
        elif key == "delivery_status":
            status = str(value or "制作中").strip()
            if status not in DELIVERY_STATUS:
                raise RuntimeError("接活状态只能是制作中、待客户确认或已交付")
            job[key] = status
        else:
            job[key] = str(value or "").strip()
    payload["job"] = job
    proj._persist(row, payload, row.get("step") or "input", row.get("status") or "起草")
    log_op(project_id=pid, action="保存接活信息", reason=f"客户 {job.get('client') or '未填'}；状态 {job.get('delivery_status')}", target="导出台")
    _append_schedule(pid, "保存接活信息", f"客户 {job.get('client') or '未填'}；状态 {job.get('delivery_status')}", "导出台")
    return job_info(pid)


def record_client_confirmation(pid: str, note: str) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row["payload"]
    text = str(note or "").strip() or "客户确认当前版本"
    items = list(payload.get("client_confirmations") or [])
    items.append({"at": now(), "note": text})
    payload["client_confirmations"] = items
    job = _job(payload)
    if job.get("delivery_status") == "制作中":
        job["delivery_status"] = "待客户确认"
    payload["job"] = job
    proj._persist(row, payload, row.get("step") or "film", row.get("status") or "待确认成片")
    log_op(project_id=pid, action="记下客户确认", reason=text[:120], target="导出台")
    return job_info(pid)


def bump_revision(payload: dict[str, Any]) -> None:
    """修改轮次加一；超出约定轮次时只提示，不自动改稿。"""
    rounds = int(payload.get("revision_rounds") or 0) + 1
    payload["revision_rounds"] = rounds
    job = payload.get("job") or {}
    agreed = job.get("agreed_revisions")
    if agreed not in (None, ""):
        try:
            limit = int(agreed)
        except (TypeError, ValueError):
            limit = -1
        if limit >= 0 and rounds > limit:
            payload["revision_warning"] = (
                f"已经超过约定的修改次数（约定 {limit} 轮，现在第 {rounds} 轮）。只提示，不自动改稿。"
            )
            return
    payload["revision_warning"] = ""


def quote(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    shots = payload.get("storyboard") or []
    durations = [float(item.get("duration") or 0) for item in shots if isinstance(item, dict)]
    planned_seconds = round(sum(durations), 2) if durations else float(payload.get("duration") or 0)
    estimate = estimate_project_cost(pid)
    return {
        "duration": payload.get("duration") or planned_seconds,
        "shot_count": len(shots),
        "planned_seconds": planned_seconds,
        "calls": estimate.get("calls") or 0,
        "known_yuan": estimate.get("known_yuan") or 0,
        "unknown_calls": estimate.get("unknown_calls") or 0,
        "stage": "有策划稿" if payload.get("plan") else "还没有策划",
        "note": "价格待核对的模型只记调用次数，金额按已核对单价估算；没有调用时金额为 0。跑完后可导出费用清单。",
    }


def export_cost_sheet(pid: str) -> dict[str, Any]:
    row = proj._payload(pid)
    estimate = estimate_project_cost(pid)
    conn = connect()
    rows = conn.execute(
        """
        SELECT provider, model, capability, tier, COUNT(*) AS n, SUM(ok) AS ok_n
        FROM usage_log WHERE project_id=? GROUP BY provider, model, capability, tier
        ORDER BY n DESC
        """,
        (pid,),
    ).fetchall()
    conn.close()
    lines = ["# 费用清单", "", f"作品：{row.get('name') or pid}", f"导出时间：{now()}", ""]
    lines.append(f"- 调用次数：{estimate.get('calls') or 0}")
    lines.append(f"- 已按已核对单价估算：{estimate.get('known_yuan') or 0} 元")
    lines.append(f"- 价格待核对只记次数的调用：{estimate.get('unknown_calls') or 0} 次")
    lines.append("- 说明：这是估算，不是账单。价格待核对的模型只记模型和次数。")
    lines.append("")
    lines.append("| 服务商 | 模型 | 环节 | 档位 | 调用次数 | 成功次数 |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for item in rows:
        lines.append(
            f"| {item['provider']} | {item['model']} | {item['capability']} | {item['tier']} | {item['n']} | {item['ok_n']} |"
        )
    from models.store import output_root

    out_dir = output_root() / "local" / pid
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "费用清单.md"
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    rel = str(dest.relative_to(ROOT)).replace("\\", "/")
    log_op(project_id=pid, action="导出费用清单", reason=f"调用 {estimate.get('calls') or 0} 次", target="导出台")
    return {"file": rel, "url": "/media/" + rel[len("outputs/"):] if rel.startswith("outputs/") else "/media/" + rel, "estimate": estimate}


def _stage_payload(payload: dict[str, Any]) -> None:
    payload["job"] = {"client": payload.get("job", {}).get("client", ""), "deadline": payload.get("job", {}).get("deadline", ""), "delivery_status": "制作中"}
    payload["archived"] = False
    payload["archived_at"] = ""
    payload["delivery_history"] = []
    payload["delivered_snapshot"] = ""
    payload["sample_file"] = ""
    payload["export_file"] = ""
    payload["review_page"] = ""
    payload["platform_exports"] = {}
    payload["platform_wanted"] = []
    payload["deliverables"] = {}
    payload["jianying_draft"] = {}
    payload["watermark_used"] = ""
    payload["film_watermark_used"] = ""
    payload["client_confirmations"] = []
    payload["revision_rounds"] = 0
    payload["revision_warning"] = ""


def mark_delivered(pid: str) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row["payload"]
    if not payload.get("film_confirmed"):
        raise RuntimeError("成片还没有确认，不能标记为已交付")
    folder = proj._dir(pid)
    from models.store import output_root

    out_dir = output_root() / "local" / pid
    stamp = now().replace("-", "").replace(":", "").replace(" ", "-")
    snap_dir = out_dir / "交付" / f"交付-{stamp}"
    snap_dir.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []

    def keep(src: Path, name: str) -> None:
        if src.is_file():
            shutil.copy2(src, snap_dir / name)
            copied.append(name)

    keep(folder / (payload.get("film_file") or "final.mp4"), "成片.mp4")
    for key, name in (("sample_file", "样片.mp4"), ("export_file", "导出版.mp4")):
        rel = payload.get(key)
        if rel:
            path = ROOT / str(rel)
            keep(path, name)
    srt_dir = folder / "字幕"
    if srt_dir.is_dir():
        for srt in sorted(srt_dir.glob("*.srt")):
            keep(srt, f"字幕-{srt.name}")
    for key, rel in (payload.get("deliverables") or {}).items():
        if rel:
            keep(ROOT / str(rel), f"交付-{Path(str(rel)).name}")
    record = {
        "at": now(),
        "snapshot": str(snap_dir.relative_to(ROOT)).replace("\\", "/"),
        "files": copied,
        "note": "标记已交付时保存的快照。以后再改再导出不会覆盖这里的文件。",
    }
    history = list(payload.get("delivery_history") or [])
    history.append(record)
    payload["delivery_history"] = history
    payload["delivered_snapshot"] = record["snapshot"]
    job = _job(payload)
    job["delivery_status"] = "已交付"
    job["delivered_at"] = record["at"]
    payload["job"] = job
    proj._persist(row, payload, "export", "已交付")
    _write_records(folder, history)
    log_op(project_id=pid, action="标记已交付", reason=f"快照 {len(copied)} 个文件", target="导出台")
    _append_schedule(pid, "标记已交付", f"快照 {len(copied)} 个文件", "导出台")
    return job_info(pid)


def _write_records(folder: Path, history: list[dict[str, Any]]) -> None:
    (folder / "交付记录.json").write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# 交付记录", ""]
    for item in history:
        lines.append(f"## {item.get('at')}")
        lines.append(f"- 快照：{item.get('snapshot')}")
        lines.append(f"- 文件：{'、'.join(item.get('files') or []) or '无'}")
        lines.append("")
    (folder / "交付记录.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def set_archived(pid: str, archived: bool) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row["payload"]
    payload["archived"] = bool(archived)
    payload["archived_at"] = now() if archived else ""
    proj._persist(row, payload, row.get("step") or "export", row.get("status") or "已归档")
    log_op(project_id=pid, action="归档作品" if archived else "取消归档", reason="归档不是删除，也不是回收站", target="主工作台")
    return job_info(pid)


FILM_VERSIONS = {"粗剪", "导演版", "交付版"}


def set_film_version(pid: str, version: str) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row["payload"]
    value = str(version or "").strip()
    if value not in FILM_VERSIONS:
        raise RuntimeError("成片版本只能是粗剪、导演版或交付版")
    history = list(payload.get("film_version_history") or [])
    history.append({"version": value, "at": now()})
    payload["film_version"] = value
    payload["film_version_history"] = history[-20:]
    proj._persist(row, payload, row.get("step") or "film", row.get("status") or "已标成片版本")
    log_op(project_id=pid, action="标注成片版本", reason=f"成片版本标为{value}", target="剪辑时间线台")
    _append_schedule(pid, "标注成片版本", f"成片版本标为{value}", "剪辑时间线台")
    return {"film_version": value, "history": payload["film_version_history"]}


def next_season(pid: str) -> dict[str, Any]:
    """复用已确认的剧集圣经、连戏锁描述和已锁定角色，开一部同系列新作品。"""
    row = proj._payload(pid)
    if str(row.get("kind") or "") not in {"drama", "anime"}:
        raise RuntimeError("只有剧情影像和动画动漫可以复用剧集圣经和角色开新一季")
    payload = row.get("payload") or {}
    if not payload.get("script_confirmed"):
        raise RuntimeError("先把这部作品的剧本确认并锁定角色，再复用设定开下一季")
    source_dir = proj._dir(pid)
    created = proj.create_project(
        {
            "name": f"{row.get('name') or pid}-下一季",
            "kind": row.get("kind") or "drama",
            "subtype": row.get("subtype") or "电视剧",
            "idea": payload.get("idea") or "",
            "duration": payload.get("duration"),
            "aspect": payload.get("aspect") or "",
            "style": payload.get("style") or "",
            "director_preset": payload.get("director_preset") or "",
            "light_preset": payload.get("light_preset") or "",
            "aesthetic_preset": payload.get("aesthetic_preset") or "",
        }
    )
    new_pid = created["id"]
    new_row = proj._payload(new_pid)
    new_payload = new_row["payload"]
    new_payload["season_of"] = pid
    new_payload["visual_bible"] = payload.get("visual_bible") or ""
    new_payload["locked_assets"] = json.loads(json.dumps(payload.get("locked_assets") or [], ensure_ascii=False))
    new_payload["asset_prompts"] = json.loads(json.dumps(payload.get("asset_prompts") or {}, ensure_ascii=False))
    character = json.loads(json.dumps(payload.get("character") or {}, ensure_ascii=False))
    if character:
        new_payload["character"] = character
    new_dir = proj._dir(new_pid)
    for rel_folder in ("角色", "角色参考"):
        src_folder = source_dir / rel_folder
        if src_folder.is_dir():
            shutil.copytree(src_folder, new_dir / rel_folder, dirs_exist_ok=True)
    if new_payload.get("visual_bible"):
        (new_dir / "视觉设定.md").write_text(str(new_payload["visual_bible"]), encoding="utf-8")
    proj._persist(new_row, new_payload, "script", "已复用上一季设定，待写新稿")
    log_op(project_id=new_pid, action="复用上一季设定", reason=f"从作品 {pid} 复用剧集圣经和已锁定角色", target="编剧台")
    _append_schedule(new_pid, "复用上一季设定", f"从 {pid} 复用", "编剧台")
    return {"id": new_pid, "name": created.get("name") or f"{row.get('name')}-下一季", "from": pid}


def duplicate_project(pid: str) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = copy.deepcopy(row.get("payload") or {})
    source_dir = proj._dir(pid)
    created = proj.create_project(
        {
            "name": f"{row.get('name') or pid}-副本",
            "kind": row.get("kind") or "promo",
            "subtype": row.get("subtype") or "",
            "idea": payload.get("idea") or "复制作品",
            "novel": payload.get("novel") or "",
            "duration": payload.get("duration"),
            "aspect": payload.get("aspect") or "",
            "style": payload.get("style") or "",
            "keep_single_take": bool(payload.get("keep_single_take")),
            "director_preset": payload.get("director_preset") or "",
            "director_borrow": payload.get("director_borrow") or "",
            "director_borrow_dims": payload.get("director_borrow_dims") or [],
            "light_preset": payload.get("light_preset") or "",
            "aesthetic_preset": payload.get("aesthetic_preset") or "",
        }
    )
    new_pid = created["id"]
    new_dir = proj._dir(new_pid)
    if source_dir.is_dir():
        shutil.copytree(source_dir, new_dir, dirs_exist_ok=True)
    _stage_payload(payload)
    payload["copied_from"] = pid
    new_row = proj._payload(new_pid)
    proj._persist(new_row, payload, str(row.get("step") or "input"), f"{row.get('status') or '起草'}（复制）")
    log_op(project_id=new_pid, action="复制作品", reason=f"从作品 {pid} 复制成新项目", target="主工作台")
    _append_schedule(new_pid, "复制作品", f"从 {pid} 复制", "主工作台")
    return {"id": new_pid, "name": created.get("name") or f"{row.get('name')}-副本", "from": pid}


def export_package(pid: str) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row["payload"]
    if not payload.get("film_confirmed"):
        raise RuntimeError("成片还没有确认，不能打交付包")
    folder = proj._dir(pid)
    from models.store import output_root

    out_dir = output_root() / "local" / pid
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(ch for ch in str(row.get("name") or pid) if ch not in '\\/:*?"<>|').strip() or pid
    dest = out_dir / f"交付包-{safe_name}.zip"
    entries: list[str] = []

    def add(src: Path, arcname: str) -> None:
        if src.is_file():
            archive.write(src, arcname)
            entries.append(arcname)

    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as archive:
        film = folder / (payload.get("film_file") or "final.mp4")
        add(film, "成片/成片.mp4")
        rel = str(payload.get("sample_file") or "")
        if rel:
            add(ROOT / rel, "样片/样片.mp4")
        rel = str(payload.get("export_file") or "")
        if rel:
            add(ROOT / rel, "成片/导出版.mp4")
        for srt in sorted((folder / "字幕").glob("*.srt")):
            add(srt, f"字幕/{srt.name}")
        for rel in (payload.get("deliverables") or {}).values():
            if rel:
                add(ROOT / str(rel), f"交付文件/{Path(str(rel)).name}")
        if (folder / "交付记录.json").is_file():
            add(folder / "交付记录.json", "交付记录.json")
        if not (out_dir / "费用清单.md").is_file():
            try:
                export_cost_sheet(pid)
            except Exception:  # noqa: BLE001
                pass
        add(out_dir / "费用清单.md", "费用清单.md")
        promo_authorized = bool((payload.get("job") or {}).get("promo_authorized"))
        promo_dir = folder / "宣发"
        if promo_authorized and promo_dir.is_dir():
            for item in sorted(promo_dir.rglob("*")):
                if item.is_file():
                    add(item, "宣发/" + str(item.relative_to(promo_dir)).replace("\\", "/"))
        note_lines = [
            "交付说明",
            "",
            f"作品：{row.get('name') or pid}",
            f"打包时间：{now()}",
            "",
            "1. 样片与正式成片分开保存。样片带水印或样片标记；正式成片默认无水印，按需要另加选定水印。",
            "2. 字幕为校对确认后的字幕文件；外语字幕按语言单独保存。",
            "3. 宣发文件只有在所有者确认可宣发后才放进交付包。",
            "4. 内容合规：不生成品牌字、名人肖像仿冒等内容；上传素材需确认有权使用。",
        ]
        if (payload.get("job") or {}).get("client"):
            note_lines.insert(4, f"客户或委托方：{payload['job']['client']}")
        if payload.get("film_version"):
            note_lines.insert(4, f"成片版本：{payload['film_version']}")
        archive.writestr("交付说明.txt", "\n".join(note_lines) + "\n")
        entries.append("交付说明.txt")
        job_info = payload.get("job") or {}
        rights_lines = [
            "授权说明",
            "",
            f"作品：{row.get('name') or pid}",
            "",
            f"- 肖像使用权：{job_info.get('portrait_rights') or '待核对'}",
            f"- 场地使用权：{job_info.get('location_rights') or '待核对'}",
            f"- 音乐使用权：{job_info.get('music_rights') or '待核对'}",
        ]
        from pipeline.fonts import license_summary

        rights_lines.extend(f"- 字体：{line}" for line in license_summary())
        rights_lines.append("- 生成作品沿用千幕内容规则：不生成品牌字、名人肖像仿冒等内容；用户上传素材由用户确认有权使用。")
        archive.writestr("授权说明.txt", "\n".join(rights_lines) + "\n")
        entries.append("授权说明.txt")
    rel = str(dest.relative_to(ROOT)).replace("\\", "/")
    log_op(project_id=pid, action="导出交付包", reason=f"{len(entries)} 个文件", target="导出台")
    _append_schedule(pid, "导出交付包", f"{len(entries)} 个文件", "导出台")
    return {"file": rel, "url": "/media/" + (rel[len("outputs/"):] if rel.startswith("outputs/") else rel), "entries": entries, "promo_included": bool(promo_authorized)}


def set_reviewers(pid: str, usernames: list[str]) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row["payload"]
    clean = []
    for item in usernames or []:
        name = str(item or "").strip()
        if name and name not in clean:
            clean.append(name)
    payload["reviewers"] = clean
    proj._persist(row, payload, row.get("step") or "input", row.get("status") or "")
    log_op(project_id=pid, action="设置审阅人", reason="、".join(clean) or "清空审阅人", target="导出台")
    return {"reviewers": clean}
