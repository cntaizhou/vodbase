"""本机行为自检：模型解析优先级、作品归属权限、流程模型组合、费用估算口径。

用法（开发目录下）：python scripts/unit_checks.py
会创建临时作品 / 临时用量记录并临时改设置，结束后全部清理与还原，不调用外部模型。
"""

from __future__ import annotations

import json
import shutil
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import connect, init_db, now  # noqa: E402
from app.paths import PROJECTS  # noqa: E402
from app.runtime_ctx import bind_call, reset_call  # noqa: E402
from models import store as ms  # noqa: E402
from pipeline import cost  # noqa: E402
from pipeline import project as proj  # noqa: E402
from pipeline import workspace as ws  # noqa: E402

FAILED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    mark = "OK  " if condition else "FAIL"
    print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""))
    if not condition:
        FAILED.append(name)


def _delete_project(pid: str, account: str = "local") -> None:
    conn = connect()
    conn.execute("DELETE FROM projects WHERE id=?", (pid,))
    conn.commit()
    conn.close()
    folder = PROJECTS / account / pid
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=True)


def _cost_parsing() -> None:
    check("费用解析：元/次", cost._known_unit_yuan("2.40 元/次。") == 2.4, str(cost._known_unit_yuan("2.40 元/次。")))
    check("费用解析：元/张", cost._unit_price("输入免费，输出 0.12 元/张。") == 0.12)
    check("费用解析：待核对不算金额", cost.estimate_charge("待核对", 3)[0] is None)
    price = "按量计费，输入 ¥1.00/M，补全 ¥2.00/M"
    check("费用解析：人民币按量 token 价", cost._token_prices(price) == (1.0, 2.0), str(cost._token_prices(price)))
    charge, mode = cost.estimate_charge(price, calls=2, tokens_in=1_000_000, tokens_out=500_000)
    check("费用估算：按 token 折算", mode == "token" and charge is not None and abs(charge - 2.0) < 1e-9, f"{charge} {mode}")
    no_tokens = cost.estimate_charge(price, calls=2, tokens_in=0, tokens_out=0)
    check("费用估算：没有 token 只记次数", no_tokens[0] is None, str(no_tokens))
    usd = "输入 $1.50 / 百万 token；文本输出 $9.00 / 百万 token"
    check("费用解析：美元价不硬算", cost._token_prices(usd) is None, str(cost._token_prices(usd)))
    sec_charge, sec_mode = cost.estimate_charge("0.5 元/秒", calls=1, seconds=10)
    check("费用解析：元/秒按秒折算", sec_mode == "second" and sec_charge == 5.0, f"{sec_charge} {sec_mode}")


def _ownership() -> None:
    tokens = bind_call("local", "网页")
    pid = ""
    try:
        created = proj.create_project({"name": "权限自检临时作品", "kind": "promo", "subtype": "产品广告", "idea": "临时", "duration": 8, "aspect": "16:9"})
        pid = str(created["id"])
        view = proj.project_view(pid)
        check("归属：本人可读自己作品", view.get("id") == pid)
        other = bind_call("unit-other-account", "网页")
        blocked = False
        try:
            proj.project_view(pid)
        except KeyError:
            blocked = True
        reset_call(other)
        check("归属：其他账号读不到别人作品", blocked)
        reviewer = bind_call("unit-reviewer-account", "审阅")
        allowed = True
        try:
            proj.project_view(pid)
        except KeyError:
            allowed = False
        reset_call(reviewer)
        check("归属：审阅来源只读放行", allowed)
    finally:
        reset_call(tokens)
        if pid:
            _delete_project(pid)


def _model_priority() -> None:
    settings_backup = ms.load_settings()
    local = ms.load_local()
    usable = []
    for model in ms.effective_models():
        if "文本推理" not in (model.get("capabilities") or []) or not model.get("enabled", True):
            continue
        cfg = local["providers"].get(str(model.get("provider"))) or {}
        if not cfg.get("enabled", True) or not ms.provider_keys(str(model.get("provider"))):
            continue
        usable.append(model)
    if len(usable) < 3:
        check("默认模型优先级：三个可用文本模型", True, "SKIP 本机可用文本模型不足 3 个")
        return
    pick_a, pick_b, pick_c = usable[0]["id"], usable[1]["id"], usable[2]["id"]
    pid = ""
    try:
        ms.save_settings({**settings_backup, "stage_models": {"文本推理": {"preview": pick_a, "final": pick_c}}})
        check("默认模型优先级：全局默认生效", ms.pick_models("文本推理", "试看档")[0]["id"] == pick_a)
        check("默认模型优先级：成片档用各自全局默认", ms.pick_models("文本推理", "成片档")[0]["id"] == pick_c)
        tokens = bind_call("local", "网页")
        try:
            created = proj.create_project(
                {
                    "name": "模型优先级临时作品",
                    "kind": "promo",
                    "subtype": "产品广告",
                    "idea": "临时",
                    "duration": 8,
                    "aspect": "16:9",
                    "model_overrides": {"文本推理": {"preview": pick_b, "final": ""}},
                }
            )
            pid = str(created["id"])
        finally:
            reset_call(tokens)
        check("默认模型优先级：作品覆盖优先于全局", ms.pick_models("文本推理", "试看档", project_id=pid)[0]["id"] == pick_b)
        check("默认模型优先级：只覆盖试看档时成片档仍用全局", ms.pick_models("文本推理", "成片档", project_id=pid)[0]["id"] == pick_c)
        row = proj.get_project(pid) or {}
        payload = row.get("payload") or {}
        payload["model_overrides"] = {"文本推理": {"preview": "不存在的模型ID", "final": ""}}
        conn = connect()
        conn.execute("UPDATE projects SET payload=? WHERE id=?", (json.dumps(payload, ensure_ascii=False), pid))
        conn.commit()
        conn.close()
        check("默认模型优先级：无效覆盖自动回落全局", ms.pick_models("文本推理", "试看档", project_id=pid)[0]["id"] == pick_a)
        matrix = ms.stage_model_matrix()
        check("默认模型设置：流程环节齐全（10 项）", len(matrix.get("stages") or []) == 10, str(len(matrix.get("stages") or [])))
        speech = next((s for s in matrix["stages"] if s["key"] == "speech"), {})
        check("外部语音合成为回落备用（非预留）", not speech.get("not_connected") and not speech.get("reserved") and "回落备用" in str(speech.get("label") or ""))
        bgm = next((s for s in matrix["stages"] if s["key"] == "bgm"), {})
        check("配乐与代码动画为本机固定环节", bgm.get("local_fixed") is True)
        flow = ws.save_flow({"name": "模型组合自检", "enabled": ["writer"], "model_overrides": {"文本推理": {"preview": pick_b, "final": ""}}})
        try:
            loaded = next((item for item in ws.load_flows() if item.get("id") == flow.get("id")), {})
            check("自定义流程保存模型组合", loaded.get("model_overrides", {}).get("文本推理", {}).get("preview") == pick_b)
        finally:
            ws.delete_flow(str(flow.get("id")))
    finally:
        if pid:
            _delete_project(pid)
        ms.save_settings(settings_backup)


def _cost_estimate() -> None:
    settings_backup = ms.load_settings()
    token_model = next(
        (m for m in ms.effective_models() if m.get("price") and cost._token_prices(str(m.get("price")))),
        None,
    )
    pending_model = next(
        (m for m in ms.effective_models() if not m.get("price") or "待核对" in str(m.get("price") or "")),
        None,
    )
    slug = f"_unit_cost_{uuid.uuid4().hex[:8]}"
    conn = connect()
    try:
        if token_model:
            in_price, out_price = cost._token_prices(str(token_model.get("price"))) or (0.0, 0.0)
            conn.execute(
                "INSERT INTO usage_log(project_id, provider, model, capability, tier, stage, elapsed_ms, ok, detail, tokens_in, tokens_out, seconds, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (slug, token_model.get("provider"), token_model.get("id"), "文本推理", "成片档", "自检", 10, 1, "", 1_000_000, 0, 0, now()),
            )
        if pending_model:
            conn.execute(
                "INSERT INTO usage_log(project_id, provider, model, capability, tier, stage, elapsed_ms, ok, detail, tokens_in, tokens_out, seconds, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (slug, pending_model.get("provider"), pending_model.get("id"), "文本推理", "试看档", "自检", 10, 1, "", 0, 0, 0, now()),
            )
        conn.commit()
        conn.close()
        estimate = cost.estimate_project_cost(slug)
        if token_model:
            in_price = (cost._token_prices(str(token_model.get("price"))) or (0.0, 0.0))[0]
            check("费用估算：按量模型读 token 记录", abs(float(estimate["known_yuan"]) - in_price) < 1e-6, str(estimate["known_yuan"]))
            limit_backup = settings_backup.get("cost_limit")
            ratio_backup = settings_backup.get("cost_warn_ratio")
            ms.save_settings({**settings_backup, "cost_limit": round(in_price * 1.2, 6), "cost_warn_ratio": 80})
            warn_hit, warn_note = cost.cost_warning_reached(slug)
            check("费用预警：达到比例线提醒", warn_hit and "预警线" in warn_note, warn_note)
            hit, _note = cost.cost_limit_reached(slug)
            check("费用上限：未到上限不拦", hit is False)
            ms.save_settings({**settings_backup, "cost_limit": round(in_price * 0.5, 6), "cost_warn_ratio": 80})
            hit2, _note2 = cost.cost_limit_reached(slug)
            check("费用上限：达到上限拦下", hit2 is True)
            ms.save_settings({**settings_backup, "cost_limit": limit_backup, "cost_warn_ratio": ratio_backup})
        if pending_model:
            check("费用估算：待核对模型只记次数", estimate["unknown_calls"] >= 1, str(estimate["unknown_calls"]))
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
        conn = connect()
        conn.execute("DELETE FROM usage_log WHERE project_id=?", (slug,))
        conn.commit()
        conn.close()
        ms.save_settings(settings_backup)


def _kind_flows() -> None:
    from pipeline import flows

    graphic_stations = {item["id"] for item in flows.stations_for("graphic", "海报")}
    check(
        "海报流程不包含角色、配音、字幕与时间线",
        graphic_stations == {"home", "writer", "assets", "storyboard", "generate", "export", "capabilities"},
        ",".join(sorted(graphic_stations)),
    )
    graphic_steps = [item["id"] for item in flows.steps_for("graphic", "海报")]
    check(
        "海报步骤是文案→画面预览→出图→成图→导出",
        graphic_steps == ["start", "scriptCopy", "previewImage", "confirmPreviewImage", "generateImage", "confirmImage", "export"],
        ",".join(graphic_steps),
    )
    comic_steps = [item["id"] for item in flows.steps_for("graphic", "连环画")]
    check("连环画确认脚本", comic_steps[1] == "scriptComic", ",".join(comic_steps))
    three_stations = {item["id"] for item in flows.stations_for("three", "3D 角色")}
    check(
        "立体内容流程不包含分镜、配音与时间线",
        three_stations == {"home", "writer", "assets", "character", "generate", "export", "capabilities"},
        ",".join(sorted(three_stations)),
    )
    three_steps = [item["id"] for item in flows.steps_for("three", "3D 角色")]
    check(
        "立体内容步骤是资产说明→三维生成→3D 预览→确认成片→导出",
        three_steps == ["start", "scriptAsset", "assetBuild", "preview3d", "confirmPreview3d", "confirmAsset", "export"],
        ",".join(three_steps),
    )
    promo_stations = {item["id"] for item in flows.stations_for("promo")}
    drama_stations = {item["id"] for item in flows.stations_for("drama")}
    check("宣传广告没有三维资产台，剧情影像有", "character" not in promo_stations and "character" in drama_stations)
    check(
        "确认点用词按类型区分",
        flows.confirmed_status("graphic", "海报") == "已确认文案"
        and flows.confirmed_status("graphic", "连环画") == "已确认脚本"
        and flows.confirmed_status("three", "3D 角色") == "已确认资产说明"
        and flows.confirmed_status("drama", "微短剧") == "已确认剧本",
    )
    from pipeline.character3d import needs_character_assets

    check(
        "海报、宣传广告和社媒不触发角色定妆",
        not needs_character_assets("graphic", {"idea": "人物角色海报"})
        and not needs_character_assets("promo", {"idea": "人物"})
        and needs_character_assets("drama", {}),
    )


def main() -> int:
    init_db()
    _cost_parsing()
    _ownership()
    _model_priority()
    _cost_estimate()
    _kind_flows()
    print()
    if FAILED:
        print(f"行为自检失败 {len(FAILED)} 项：" + "、".join(FAILED))
        return 1
    print("行为自检全部通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
