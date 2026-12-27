"""CI 可跑的轻量自检：只依赖标准库，不需要本机作品和视频素材。

用法：python scripts/ci_check.py
本机验收检查仍用 python -m pipeline.constraint_check（本机验收作品与素材被清理后，文件类检查会标成 skipped 并在结果里写明原因）。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAILED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    mark = "OK  " if condition else "FAIL"
    print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""))
    if not condition:
        FAILED.append(name)


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def main() -> int:
    # 1. 界面文案中英文 key 对齐
    locales = json.loads(read("app/web/src/locales.json"))
    zh, en = locales.get("zh-CN") or {}, locales.get("en") or {}
    missing_en = sorted(set(zh) - set(en))
    missing_zh = sorted(set(en) - set(zh))
    empty_values = sorted(k for k, v in {**zh, **en}.items() if not str(v or "").strip())
    check("中英文文案 key 对齐", not missing_en and not missing_zh, f"{len(zh)} keys")
    check("文案没有空值", not empty_values, ", ".join(empty_values[:5]))

    # 2. 验收快照夹具存在且内容可用
    fixture_path = ROOT / "tests" / "fixtures" / "acceptance_views.json"
    check("验收快照夹具存在", fixture_path.is_file(), str(fixture_path.relative_to(ROOT)))
    if fixture_path.is_file():
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        projects = fixture.get("projects") or {}
        check(
            "验收快照包含四个验收项目",
            all(pid in projects for pid in ("8d569dc3a8", "c9d1a70bbb", "a9f2b69abf", "e929c30ed2")),
            ", ".join(sorted(projects)),
        )
        formal = (projects.get("a9f2b69abf") or {}).get("formal_review") or {}
        shots = {str(item.get("shot_id")): item for item in formal.get("shots") or []}
        check(
            "验收快照记录镜头1和2未通过",
            shots.get("1", {}).get("ok") is False and shots.get("2", {}).get("ok") is False,
            "shots 1/2 ok=False",
        )
        restored = (projects.get("c9d1a70bbb") or {}).get("payload") or {}
        check("验收快照保留连环画确认稿", "茶杯" in str(restored.get("script") or "") and restored.get("script_confirmed") is False)

    # 3. 源码里被约束检查直接读取的约定不能丢
    chat_src = read("app/web/src/components/AgentChat.vue")
    check(
        "对话附图会压到 720p 再送出",
        all(token in chat_src for token in ("toDataURL", "1280", "720", "image")),
    )
    create_src = read("app/web/src/views/CreateView.vue")
    check(
        "创建页保留海报入口与 6–180 秒时长上下限",
        'typeId.value === "graphic"' in create_src
        and 'min="6"' in create_src
        and 'max="180"' in create_src
        and 'max="0"' not in create_src,
    )
    view_src = read("app/web/src/workspace/useProjectWorkspace.ts")
    check(
        "待确认与重新确认提示分开",
        "确认眼前这份剧本" in view_src and "待重新确认剧本" in view_src,
    )

    # 4. 前端工程使用 TDesign（腾讯开源设计体系）并保持依赖声明
    pkg = json.loads(read("app/web/package.json"))
    deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
    check("前端依赖声明 TDesign", "tdesign-vue-next" in deps and "tdesign-icons-vue-next" in deps)
    main_src = read("app/web/src/main.ts")
    app_src_td = read("app/web/src/App.vue")
    check(
        "入口全量注册 TDesign、主题与中英文 locale",
        'import TDesign from "tdesign-vue-next"' in main_src
        and "app.use(TDesign)" in main_src
        and "tdesign-vue-next/es/style/index.css" in main_src
        and "tdesign-theme.css" in main_src
        and "t-config-provider" in app_src_td
        and "es/locale/zh_CN" in app_src_td
        and "es/locale/en_US" in app_src_td,
    )
    vue_files = list((ROOT / "app" / "web" / "src").rglob("*.vue"))
    tdesign_tags = sum(len(re.findall(r"<t-[a-z-]+", p.read_text(encoding="utf-8"))) for p in vue_files)
    check("界面使用 TDesign 组件", tdesign_tags > 100, f"{tdesign_tags} 处 t-* 组件")
    check(
        "表单与控件统一使用 TDesign",
        "<t-radio-group" in read("app/web/src/components/stations/WriterStation.vue")
        and "<t-radio-group" in read("app/web/src/components/FirstRunGuide.vue")
        and "<t-checkbox-group" in read("app/web/src/views/SettingsView.vue")
        and "<t-checkbox-group" in read("app/web/src/components/stations/CapabilitiesStation.vue")
        and "<t-textarea" in read("app/web/src/components/AgentChat.vue"),
    )
    check("没有遗留浏览器原生 confirm/alert", not any(
        re.search(r"window\.(confirm|alert)\(", p.read_text(encoding="utf-8"))
        for p in (ROOT / "app" / "web" / "src").rglob("*.vue")
    ))

    # 5. 本轮补齐的小缺口
    motion_path = ROOT / "references" / "motion-prompt" / "terms.json"
    check("motion-prompt 术语副本存在", motion_path.is_file(), str(motion_path.relative_to(ROOT)))
    if motion_path.is_file():
        motion = json.loads(motion_path.read_text(encoding="utf-8"))
        check("motion-prompt 术语条数完整", int(motion.get("count") or 0) == 264 and len(motion.get("terms") or []) == 264)
    store_src = read("models/store.py")
    client_src = read("models/client.py")
    fonts_src = read("pipeline/fonts.py")
    server_src = read("app/server.py")
    check("模型管理提供档位用途默认模型", "def tier_defaults(" in store_src and "tier_defaults" in store_src)
    check("服务商测试连接接口已注册", "def test_provider(" in client_src and "/api/models/providers/{provider_id}/test" in server_src)
    check("本机三套字体检测已接入", "def local_font_status(" in fonts_src and "local_only_status" in fonts_src)
    check("宣发预告片/切片接口已注册", (ROOT / "pipeline" / "promo.py").is_file() and "/api/projects/{pid}/promo-clips" in server_src)
    check("宣发片段记录随成片确认作废", "成片确认作废时，宣发确认同时作废" in read("pipeline/project.py"))

    video_src = read("pipeline/video.py")
    dispatch_src = read("pipeline/dispatch.py")
    project_src = read("pipeline/project.py")
    check("AI 生视频模块与三家服务商适配存在", all(t in video_src for t in ("unicom", "volcengine", "vidu", "generate_shot_video_clip")))
    check("单镜头可强制指定生视频路线", "force_route" in dispatch_src and "force_route" in project_src and "generate_shot_video" in project_src)

    auth_src = read("app/auth.py")
    login_src = read("app/web/src/views/LoginView.vue")
    router_src = read("app/web/src/router.ts")
    check("本机登录与会话模块存在", all(t in auth_src for t in ("pbkdf2_hmac", "init_auth", "create_first_admin", "lookup_session")))
    check("接口登录中间件与账号路由已注册", "auth_middleware" in server_src and "/api/auth/me" in server_src and "/api/accounts" in server_src)
    check("前端登录页与路由守卫存在", login_src.count("<template>") == 1 and "/login" in router_src and "authKnown" in router_src)
    check("管理员专属接口有权限校验", "def _require_admin" in server_src and server_src.count("_require_admin(request)") >= 10)

    auth_src = read("app/auth.py")
    jobs_src = read("pipeline/jobs.py")
    check("审阅人只读与待我审阅", "reviewer" in auth_src and "is_assigned_reviewer" in auth_src and "set_reviewers" in jobs_src and "/api/review-tasks" in server_src)
    check("局域网地址与监听配置", "_lan_urls" in server_src and "QIANMU_HOST" in server_src)
    check("glTF-Transform 压缩脚本与模块", (ROOT / "app" / "web" / "scripts" / "gltf_compress.mjs").is_file() and (ROOT / "pipeline" / "gltf_compress.py").is_file())
    check("three-vrm 预览组件", (ROOT / "app" / "web" / "src" / "components" / "stations" / "VrmViewer.vue").is_file() and "three-vrm" in read("app/web/package.json"))
    check("ReelCue 自动配乐音效模块", (ROOT / "pipeline" / "reelcue.py").is_file() and "auto_duck" in read("pipeline/voice.py"))
    check("Cinetic 文字动效渲染模块", (ROOT / "pipeline" / "cinetic.py").is_file() and "render_text_motion_clip" in read("pipeline/cinetic.py"))

    check("Lemo-Opuscar 风格目录与渲染模块", (ROOT / "references" / "lemo-opuscar" / "catalog.json").is_file() and (ROOT / "pipeline" / "lemo.py").is_file())
    check("本机合成配乐与连环画整页模块", (ROOT / "pipeline" / "bgm_gen.py").is_file() and (ROOT / "pipeline" / "comic_page.py").is_file())
    check("GLB/VRM 上传接口已注册", "/character-model" in server_src and "/character-vrm" in server_src)
    check(
        "ACE-Step 1.5 原模型配乐接入",
        (ROOT / "pipeline" / "ace_music.py").is_file()
        and all(t in read("pipeline/ace_music.py") for t in ("acestep/api_server.py", "/release_task", "/query_result", "/v1/audio"))
        and "/api/ace-music/status" in server_src
        and 'engine: str = "ace-step"' in server_src,
    )
    check("宣发多规格一次导出", "def export_promo_specs" in read("pipeline/promo.py") and "/promo-specs" in server_src)
    check("模型管理仅管理员可见并可生成测试", "adminOnlyTitle" in read("app/web/src/views/ModelsView.vue") and "generateTestBtn" in read("app/web/src/views/ModelsView.vue") and "generate-image" in client_src)
    check("局域网访问开关可在设置页保存", "listen_host" in server_src and "listen_host" in store_src and "settings.lanTitle" in read("app/web/src/views/SettingsView.vue"))
    casdoor_src = read("pipeline/casdoor.py")
    auth_src2 = read("app/auth.py")
    check(
        "Casdoor 账号服务接入",
        (ROOT / "pipeline" / "casdoor.py").is_file()
        and all(t in casdoor_src for t in ("def ensure_daemon", "def ensure_provisioned", "def verify_login", "def set_password", "def set_disabled", "data/casdoor.db", "app-qianmu"))
        and all(t in auth_src2 for t in ("verify_login", "create_user", "set_password", "set_disabled", "sync_with_casdoor"))
        and "/api/casdoor/status" in server_src,
    )
    check("备份停服包含 Casdoor 且数据库在 data 目录", "_stop_casdoor" in read("pipeline/backup.py") and "casdoor" in read("pipeline/backup.py") and '"data"' in read("pipeline/backup.py") and "casdoor.pid" in read("stop.bat") if (ROOT / "stop.bat").is_file() else False)
    check("设置页显示 Casdoor 状态且登录页说明 Casdoor", "/api/casdoor/status" in read("app/web/src/views/SettingsView.vue") and "Casdoor" in read("app/web/src/locales.json"))
    check(
        "Casdoor 单点登录与登录页入口",
        all(t in casdoor_src for t in ("def authorize_url", "def exchange_code", "def ensure_callback_registered"))
        and all(t in server_src for t in ("/api/auth/casdoor/login", "/api/auth/casdoor/callback", "auth.sso_login"))
        and "sso_login" in auth_src2
        and "/api/auth/casdoor/login" in read("app/web/src/views/LoginView.vue"),
    )
    check("设置页可页内打开 Casdoor 后台", "showCasdoorFrame" in read("app/web/src/views/SettingsView.vue") and "<iframe" in read("app/web/src/views/SettingsView.vue"))
    check(
        "快捷入口接续到确认处",
        "quickTarget" in read("app/web/src/views/Workbench.vue")
        and "film_confirmed" in read("pipeline/project.py")
        and "/studio/export?focus=lang" in read("app/web/src/views/Workbench.vue"),
    )
    check(
        "代码动画长时长分段渲染",
        "chunk_size" in read("pipeline/code_animation.py")
        and "segments" in read("pipeline/code_animation.py")
        and "start_frame" in read("app/web/scripts/code_anim_render.mjs"),
    )
    check(
        "备份快速模式与完整性校验",
        "QUICK_SKIP_PARTS" in read("pipeline/backup.py")
        and "def verify_backup" in read("pipeline/backup.py")
        and "backups_verify" in server_src
        and "backupMode" in read("app/web/src/views/SettingsView.vue"),
    )
    check(
        "本机服务状态、缓存清理与冒烟测试",
        (ROOT / "pipeline" / "services.py").is_file()
        and (ROOT / "pipeline" / "maintenance.py").is_file()
        and "/api/services/status" in server_src
        and "/api/maintenance/cleanup" in server_src
        and (ROOT / "scripts" / "smoke_test.py").is_file()
        and "password_is_default" in server_src
        and "defaultPwdTitle" in read("app/web/src/views/SettingsView.vue"),
    )
    check(
        "代码动画片段加入时间线与成片",
        "def attach_to_film" in read("pipeline/code_animation.py")
        and "_attached_code_animation_clips" in read("pipeline/project.py")
        and "pad_audio_to" in read("pipeline/assemble.py")
        and "/code-animation/attach" in server_src
        and "codeFilmTitle" in read("app/web/src/components/stations/TimelineStation.vue")
        and "filmAttach" in read("app/web/src/components/stations/CodeAnimationStation.vue"),
    )
    check(
        "配音参考音色语种标注与自动匹配",
        "detect_language" in read("pipeline/voice.py")
        and "find_voice(voice_name, lang=lang)" in read("pipeline/voice.py")
        and "voiceLang" in read("app/web/src/components/stations/VoiceStation.vue")
        and '"language": item.get("language")' in read("pipeline/workspace.py"),
    )
    check(
        "代码动画四套引擎真实出片",
        (ROOT / "app" / "web" / "scripts" / "code_anim_render.mjs").is_file()
        and "def _render_manim" in read("pipeline/code_animation.py")
        and "def _render_node" in read("pipeline/code_animation.py")
        and "playwright-core" in read("app/web/package.json")
        and "videoUrl" in read("app/web/src/components/stations/CodeAnimationStation.vue"),
    )
    check(
        "已有 GLB 用 Blender 渲染产品展示图",
        (ROOT / "pipeline" / "blender" / "showcase_model.py").is_file()
        and (ROOT / "pipeline" / "model_showcase.py").is_file()
        and "/api/projects/{pid}/model-showcase" in server_src
        and "renderModelShowcase" in read("app/web/src/components/stations/CharacterStation.vue"),
    )

    md_view = read("app/web/src/views/ModelDefaultsView.vue")
    cost_view = read("app/web/src/views/CostView.vue")
    workbench_src = read("app/web/src/views/Workbench.vue")
    cost_src = read("pipeline/cost.py")
    picture_src = read("pipeline/picture.py")
    check(
        "默认模型设置页与流程环节",
        all(t in store_src for t in ("STAGES", "def stage_model_matrix", "def save_stage_models", "def project_model_overrides", "def resolve_stage_override"))
        and "/api/model-defaults" in server_src
        and "/api/projects/{pid}/model-overrides" in server_src
        and "/model-defaults" in router_src
        and "/api/model-defaults" in md_view
        and "md.saveGlobal" in md_view
        and "md.scopeGlobal" in md_view,
    )
    check(
        "模型解析优先级：项目覆盖 → 全局默认 → 自动规则",
        all(t in store_src for t in ('"project"', '"global"', '"auto"', "def pick_models"))
        and "project_model_overrides" in store_src
        and "project_id=project_id" in read("writer/engine.py")
        and "resolve_stage_override" in picture_src
        and "def builtin_image_model" in picture_src
        and "project_id=pid" in picture_src,
    )
    check(
        "出图模型可配置且保留 Seedream 默认回落",
        "resolve_stage_override(" in picture_src
        and 'providers=("volcengine",)' in picture_src
        and "preview = builtin_image_model(True)" in read("pipeline/constraint_check.py"),
    )
    check(
        "成本设置页：费用上限动作与单价维护",
        "/cost" in router_src
        and "cost_action" in cost_src
        and "cost_action" in read("app/server.py")
        and "cost.limitTitle" in cost_view
        and "cost.pricesTitle" in cost_view
        and 'api<Config>(`/api/models/${encodeURIComponent(item.id)}`' in cost_view,
    )
    picker_src = read("app/web/src/components/ModelPickerDialog.vue")
    check(
        "一键生成前可选本次各环节模型",
        "openOneClick" in workbench_src
        and "ModelPickerDialog" in workbench_src
        and "ModelPickerDialog" in read("app/web/src/components/stations/OverviewStation.vue")
        and "/api/model-defaults" in picker_src
        and "/model-overrides" in picker_src
        and "qianmu_oneclick_overrides" in workbench_src
        and "qianmu_oneclick_overrides" in read("app/web/src/views/CreateView.vue")
        and "model_overrides" in read("pipeline/project.py")
        and "model_overrides" in read("app/server.py"),
    )
    check(
        "翻译环节可单独选模型并回落文本推理",
        'capability="翻译"' in read("pipeline/studio_extra.py")
        and 'fallback_capability' in read("writer/engine.py")
        and '"fallback_capability": "文本推理"' in store_src,
    )

    overview_src = read("app/web/src/components/stations/OverviewStation.vue")
    usage_view_src = read("app/web/src/views/UsageView.vue")
    caps_src = read("app/web/src/components/stations/CapabilitiesStation.vue")
    db_src = read("app/db.py")
    client_src2 = read("models/client.py")
    command_src = read("pipeline/command.py")
    usage_src = read("pipeline/usage.py")
    check(
        "作品归属统一校验（防跨账号访问）",
        'if current_source() != "审阅":' in project_src
        and 'if owner != account:' in project_src
        and "def _trash_owned(" in read("pipeline/workspace.py")
        and "if not _trash_owned(pid):" in read("pipeline/workspace.py"),
    )
    check(
        "用量记录补齐 token / 秒数与费用口径",
        all(col in db_src for col in ("tokens_in", "tokens_out", "seconds", "ALTER TABLE usage_log ADD COLUMN"))
        and "_usage_from_response" in client_src2
        and "seconds=seconds" in video_src
        and "tokens_in=result.get" in read("writer/engine.py")
        and all(name in cost_src for name in ("def estimate_charge(", "def _token_prices(", "def _second_price(", "def cost_warning_reached("))
        and "estimate_charge(" in usage_src,
    )
    check(
        "费用预警比例设置与展示",
        "cost_warn_ratio" in store_src
        and "cost_warn_ratio" in server_src
        and "costWarnRatio" in cost_view
        and "warnLabel" in cost_view
        and "cost_warning" in overview_src
        and "cost_warning" in read("pipeline/workspace.py")
        and "cost_warning" in command_src
        and "byUsage" in usage_view_src,
    )
    check(
        "外部语音合成为回落备用，配乐/代码动画为本机固定",
        '"not_connected": True' not in store_src
        and '"local_fixed": True' in store_src
        and "回落备用" in store_src
        and "md.notConnected" in md_view
        and "md.notConnected" in picker_src,
    )
    check(
        "一键生成弹窗可保存默认并记住上次选择",
        "qianmu_oneclick_last_overrides" in picker_src
        and "oc.saveAsDefault" in picker_src
        and "oc.clear" in picker_src
        and "save_as_default" in picker_src
        and "selected = {" in read("pipeline/workspace.py"),
    )
    check(
        "自定义流程保存并应用模型组合",
        "model_overrides" in read("pipeline/workspace.py")
        and "model_overrides: dict[str, Any] | None = None" in server_src
        and "model_overrides" in caps_src
        and "ModelPickerDialog" in caps_src
        and "model_overrides" in read("pipeline/workspace.py").split("def save_flow")[1].split("def delete_flow")[0],
    )
    check("模型与权限行为自检脚本存在", (ROOT / "scripts" / "unit_checks.py").is_file())
    check(
        "UI 冒烟与角色矩阵脚本存在",
        (ROOT / "scripts" / "ui_smoke.mjs").is_file() and (ROOT / "scripts" / "role_matrix.py").is_file(),
    )
    tts_src = read("pipeline/tts.py")
    voice_src = read("pipeline/voice.py")
    check(
        "外部语音合成回落与用量记录",
        "def synthesize_external(" in tts_src
        and "/api/v1/tts" in tts_src
        and 'capability="语音"' in tts_src
        and "tokens_in=chars" in tts_src
        and "configured_external_model" in voice_src
        and "_synthesize_external_fallback" in voice_src
        and "/api/tts/status" in server_src,
    )
    check(
        "费用估算支持积分/分钟/万字符",
        all(name in cost_src for name in ("_credit_second_price", "_minute_price", "_char_price"))
        and "积分" in cost_src
        and "万字符" in cost_src,
    )
    constraint_src = read("pipeline/constraint_check.py")
    check(
        "约束检查在验收素材缺失时标记跳过而不是崩溃",
        "def _skip(" in constraint_src
        and '"skipped": skipped' in constraint_src
        and 'assets["phase2"]' in constraint_src
        and 'results.append(_skip(' in constraint_src,
    )
    check(
        "列表页已改用 TDesign 表格且无原生表格残留",
        not any(re.search(r"<table\b", p.read_text(encoding="utf-8")) for p in vue_files)
        and all(t in read("app/web/src/views/UsageView.vue") for t in ("<t-table", "expandedRow"))
        and "<t-table" in read("app/web/src/views/CostView.vue")
        and "<t-table" in read("app/web/src/views/OpsView.vue")
        and "<t-table" in read("app/web/src/components/stations/StoryboardStation.vue")
        and "<t-table" in read("app/web/src/components/stations/GenerateStation.vue"),
    )
    native_non_file = []
    for p in vue_files:
        s_val = p.read_text(encoding="utf-8")
        for m in re.finditer(r"<input\b[^>]*>", s_val):
            if 'type="file"' not in m.group(0):
                native_non_file.append(p.name)
    check("表单控件不再使用非文件原生 input", not native_non_file, ", ".join(sorted(set(native_non_file))[:6]))
    studio_head_src = read("app/web/src/views/StudioView.vue")
    check(
        "分工作台提供删除方案入口",
        "studio.delete" in studio_head_src
        and "moveToTrash" in studio_head_src
        and "/trash" in studio_head_src
        and "deleteConfirm" in studio_head_src
        and "studio.delete" in read("app/web/src/locales.json"),
    )
    app_src = read("app/web/src/App.vue")
    settings_src = read("app/web/src/views/SettingsView.vue")
    check(
        "顶部只保留四项主导航，本机状态移入设置",
        "status-bar" not in app_src
        and all(token in app_src for token in ('to="/"', 'to="/assets-library"', 'to="/templates"', 'to="/settings"'))
        and "nav.usage" not in app_src
        and "nav.ops" not in app_src
        and "nav.models" not in app_src
        and "nav.modelDefaults" not in app_src
        and "nav.cost" not in app_src
        and "nav.publish" not in app_src
        and 'id="status"' in settings_src
        and "loadStatus" in settings_src
        and "/api/status" in settings_src
        and 'to="/models"' in settings_src
        and "settings.statusTitle" in read("app/web/src/locales.json"),
    )
    flows_src = read("pipeline/flows.py")
    studio_src = read("app/web/src/views/StudioView.vue")
    station_nav_src = read("app/web/src/components/studio/StationNav.vue")
    check(
        "作品类型各有自己的流程步骤与分台",
        all(t in flows_src for t in ("KIND_STATIONS", "def steps_for(", "def stations_for(", "def confirmed_status("))
        and "scriptCopy" in flows_src
        and "confirmImage" in flows_src
        and "scriptAsset" in flows_src
        and "confirmAsset" in flows_src
        and "stations=" in studio_src
        and "props.stations" in station_nav_src
        and "isGraphic" in read("app/web/src/workspace/useProjectWorkspace.ts")
        and "step.scriptCopy" in read("app/web/src/locales.json")
        and "station.kind.generateGraphic" in read("app/web/src/locales.json"),
    )
    check(
        "海报/连环画成图与立体内容确认不经过配音字幕",
        "def _finalize_graphic_output(" in project_src
        and 'if kind_now == "graphic":' in project_src
        and 'if kind == "graphic":' in project_src
        and 'if kind == "three":' in project_src
        and "graphic_final_ready" in project_src
        and 'if kind in {"graphic", "promo", "social"}:' in read("pipeline/character3d.py")
        and "已确认文案" in flows_src
        and "已确认成图" in project_src
        and "确认成图" in flows_src,
    )
    caps_src = read("pipeline/capabilities.py")
    intake_src = read("pipeline/intake.py")
    check(
        "对话与导入支持 Word（.docx / .doc）",
        '".doc"' in intake_src
        and "def _docx_text(" in intake_src
        and "def _doc_binary_text(" in intake_src
        and "def _doc_word_com_text(" in intake_src
        and "file_data" in read("app/server.py")
        and "file_data" in read("pipeline/agent.py")
        and "_attachment_file_text" in read("pipeline/agent.py")
        and "readFileBase64" in read("app/web/src/components/AgentChat.vue")
        and ".doc,.docx" in read("app/web/src/components/AgentChat.vue"),
    )
    try:
        sys.path.insert(0, str(ROOT))
        import base64
        import io
        import zipfile
        from pipeline.agent import prepare_attachments

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            archive.writestr(
                "word/document.xml",
                '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>测试大纲正文</w:t></w:r></w:p></w:body></w:document>',
            )
        payload = base64.b64encode(buf.getvalue()).decode()
        prepared = prepare_attachments([{"name": "大纲.docx", "text": "", "image": "", "file_data": payload}])
        check("对话附件 docx 能读出正文", bool(prepared["texts"]) and "测试大纲正文" in prepared["texts"][0]["text"] and not prepared["errors"])
    except Exception as exc:  # noqa: BLE001
        check("对话附件 docx 能读出正文", False, str(exc))
    check(
        "编剧技能显示中文名与中文说明",
        "SKILL_LABELS" in caps_src
        and '"drama-skills/short-drama": {"name": "短剧总控"' in caps_src
        and "_short_skill_desc" in caps_src
        and "skill-pick-desc" in read("app/web/src/components/stations/WriterStation.vue")
        and "skill-pick-desc" in read("app/web/src/components/stations/CapabilitiesStation.vue")
        and "writer.skillsHint" in read("app/web/src/locales.json"),
    )
    try:
        sys.path.insert(0, str(ROOT))
        from pipeline.cost import _known_unit_yuan, _token_prices, estimate_charge

        token_charge, token_mode = estimate_charge("按量计费，输入 ¥1.00/M，补全 ¥2.00/M", calls=1, tokens_in=1_000_000, tokens_out=500_000)
        check(
            "费用单价解析自检（按次/按张/按量/按时长/美元）",
            _known_unit_yuan("2.40 元/次。") == 2.4
            and _known_unit_yuan("输出 0.12 元/张。") == 0.12
            and _token_prices("按量计费，输入 ¥1.00/M，补全 ¥2.00/M") == (1.0, 2.0)
            and _token_prices("输入 $1.50 / 百万 token；文本输出 $9.00 / 百万 token") is None
            and token_mode == "token"
            and token_charge is not None
            and abs(token_charge - 2.0) < 1e-9
            and estimate_charge("0.5 元/秒", calls=1, seconds=10) == (5.0, "second"),
        )
    except Exception as exc:  # noqa: BLE001
        check("费用单价解析自检（按次/按张/按量/按时长/美元）", False, str(exc))

    # 6. 风格模板库筛选：每一行可多选（同行是「或」，跨行是「且」）
    templates_src = read("app/web/src/views/TemplatesView.vue")
    check(
        "风格模板筛选区改为可多选的标签行",
        all(token in templates_src for token in ("tp-filter-row", "tp-chip", "toggle('categories'", "toggle('tags'", "clear('topics'"))
        and "templates.multiHint" in read("app/web/src/locales.json"),
    )
    try:
        sys.path.insert(0, str(ROOT))
        from pipeline.style_templates import list_templates

        single = list_templates(category="宣传广告", account="local")["total"]
        anime = list_templates(category="动画动漫", account="local")["total"]
        multi = list_templates(category="宣传广告,动画动漫", account="local")["total"]
        drama = list_templates(topic="micro-drama", account="local")["total"]
        cross = list_templates(category="宣传广告,剧情影像", topic="micro-drama", account="local")["total"]
        both_kinds = list_templates(kind="video,image", account="local")["total"]
        everything = list_templates(account="local")["total"]
        check(
            "风格模板多选筛选：同行取并集、跨行取交集",
            single > 0
            and anime > 0
            and single <= multi <= single + anime
            and 0 < cross <= min(multi, drama)
            and both_kinds == everything,
            f"单选 {single}、多选 {multi}、跨行 {cross}",
        )
    except Exception as exc:  # noqa: BLE001
        check("风格模板多选筛选：同行取并集、跨行取交集", False, str(exc))

    # 7. 关键配置 JSON 可解析
    for rel in ("config/models.example.json", "app/web/tsconfig.json"):
        path = ROOT / rel
        if path.is_file():
            try:
                json.loads(path.read_text(encoding="utf-8"))
                check(f"{rel} 可解析", True)
            except json.JSONDecodeError as exc:
                check(f"{rel} 可解析", False, str(exc))

    print()
    if FAILED:
        print(f"CI 自检失败 {len(FAILED)} 项：" + "、".join(FAILED))
        return 1
    print("CI 自检全部通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
