"""CI 可跑的轻量自检：只依赖标准库，不需要本机作品和视频素材。

用法：python scripts/ci_check.py
本机完整的 74 项验收检查仍用 python -m pipeline.constraint_check（需要本机作品与素材）。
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
    check("入口已注册 TDesign 与主题", "tdesign-vue-next" in main_src and "tdesign-theme.css" in main_src)
    vue_files = list((ROOT / "app" / "web" / "src").rglob("*.vue"))
    tdesign_tags = sum(len(re.findall(r"<t-[a-z-]+", p.read_text(encoding="utf-8"))) for p in vue_files)
    check("界面使用 TDesign 组件", tdesign_tags > 100, f"{tdesign_tags} 处 t-* 组件")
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

    # 6. 关键配置 JSON 可解析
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
