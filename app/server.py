from __future__ import annotations

import base64
import json
import os
import secrets
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit
from typing import Any

from fastapi import FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import auth
from app.agent_keys import ensure_account_key, public_key_info, regenerate_account_key
from app.db import delete_habit, init_db, list_habits, list_ops, save_habit
from app.disk import cleanup_temp, disk_status, guard_3d_generation
from app.envcheck import check_env
from app.errors import user_message
from app.paths import FONTS, OUTPUTS, PROJECTS, ROOT, RUNTIME, WEB_DIST, ensure_dirs
from app.runtime_ctx import bind_call, bind_project, current_account, reset_call, reset_project
from app.toolpath import ensure_tool_path
from models.client import check_unicom_text, check_unicom_video, list_unicom_models
from models.store import load_settings, public_config, save_local, load_local, save_settings, write_example
from pipeline import project as proj
from pipeline.agent import handle_message, load_chat, stop_project
from pipeline.capabilities import scan_capabilities
from pipeline.command import CommandAuthError, CommandDenied, command_say, command_status
from pipeline.runtime import claim_run, release_run
from pipeline import ad_versions as ad_lib
from pipeline import art_styles as art_lib
from pipeline import asset_library as lib_lib
from pipeline import code_animation as code_lib
from pipeline import jobs as job_lib
from pipeline import watermarks as wm_lib
from pipeline import workspace as ws

def _configured_host() -> str:
    env_host = os.environ.get("QIANMU_HOST", "").strip()
    if env_host:
        return env_host
    try:
        settings_path = ROOT / "config" / "settings.local.json"
        if settings_path.is_file():
            data = json.loads(settings_path.read_text(encoding="utf-8"))
            value = str(data.get("listen_host") or "").strip()
            if value in {"127.0.0.1", "0.0.0.0"}:
                return value
    except Exception:  # noqa: BLE001
        pass
    return "127.0.0.1"


HOST = _configured_host()
PORT = int(os.environ.get("QIANMU_PORT", "8765") or 8765)


def _lan_urls() -> list[str]:
    """本机局域网地址，方便同一局域网内的人用浏览器打开（仍需登录）。"""
    import socket

    urls: list[str] = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = str(info[4][0])
            if ip.startswith("127.") or ip in {"0.0.0.0"}:
                continue
            url = f"http://{ip}:{PORT}"
            if url not in urls:
                urls.append(url)
    except Exception:  # noqa: BLE001
        pass
    return urls

app = FastAPI(title="千幕")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class AuthIn(BaseModel):
    username: str = ""
    password: str = ""


class PasswordIn(BaseModel):
    old_password: str = ""
    new_password: str = ""


class AccountIn(BaseModel):
    username: str = ""
    password: str = ""
    role: str = "user"


class ResetPasswordIn(BaseModel):
    password: str = ""


class DisableIn(BaseModel):
    disabled: bool = True


PUBLIC_API_PATHS = {
    "/api/health",
    "/api/auth/me",
    "/api/auth/setup",
    "/api/auth/login",
    "/api/auth/logout",
    "/api/auth/casdoor/login",
    "/api/auth/casdoor/callback",
    "/api/agent/message",
    "/api/agent/status",
}


def _request_account(request: Request) -> dict[str, Any] | None:
    return getattr(request.state, "account", None)


def _require_admin(request: Request) -> None:
    account = _request_account(request)
    if not account or account.get("role") != "admin":
        raise HTTPException(403, "需要管理员权限。")


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = request.url.path
    method = request.method.upper()
    if method == "OPTIONS" or path in PUBLIC_API_PATHS:
        return await call_next(request)
    is_api = path.startswith("/api/")
    is_media = path.startswith("/media/")
    if not is_api and not is_media:
        return await call_next(request)
    token = request.cookies.get("qianmu_session", "")
    account = auth.lookup_session(token) if token else None
    if not account:
        detail = "未登录或会话已过期，请先登录。" if auth.accounts_exist() else "首次使用，请先创建管理员账号。"
        return JSONResponse({"detail": detail}, status_code=401)
    request.state.account = account
    if account.get("role") == "reviewer":
        # 审阅人只读：只有写审阅意见可以提交，其他制作、确认、导出、删除全部拦住
        if method not in {"GET", "HEAD", "OPTIONS"} and not path.endswith("/review-note") and path != "/api/auth/password":
            return JSONResponse({"detail": "审阅人只能查看和写审阅意见，不能改稿、确认或导出。"}, status_code=403)
        if path.startswith("/api/projects/") and method in {"GET", "HEAD"}:
            parts = path.strip("/").split("/")
            if len(parts) >= 3 and parts[1] == "projects":
                pid = parts[2]
                if pid not in {"", "reviewers"}:
                    target = proj.get_project(pid)
                    if target and not auth.is_assigned_reviewer(account, target):
                        return JSONResponse({"detail": "这部作品没有指定给当前审阅人。"}, status_code=403)
    tokens = bind_call(account["id"], "审阅" if account.get("role") == "reviewer" else "网页")
    project_token = None
    parts_path = path.strip("/").split("/")
    if len(parts_path) >= 3 and parts_path[0] == "api" and parts_path[1] == "projects":
        project_token = bind_project(parts_path[2])
    try:
        return await call_next(request)
    finally:
        if project_token is not None:
            reset_project(project_token)
        reset_call(tokens)


class ProjectIn(BaseModel):
    name: str = ""
    kind: str = "promo"
    subtype: str = "产品广告"
    idea: str = ""
    novel: str = ""
    duration: int | None = None
    style: str = ""
    aspect: str = "16:9"
    keep_single_take: bool = False
    style_template_id: str = ""
    director_preset: str = ""
    director_borrow: str = ""
    director_borrow_dims: list[str] = []
    light_preset: str = ""
    aesthetic_preset: str = ""
    input_mode: str = ""
    imported_script: str = ""
    client_brief: str = ""
    episodes: int | None = None
    scenes: int | None = None
    pages: int | None = None
    brand_placement: dict[str, Any] | None = None
    print_spec: dict[str, Any] | None = None
    novel_name: str = ""
    chapters: list[dict[str, Any]] | None = None
    novel_chapter_index: int = 0
    model_overrides: dict[str, Any] | None = None


class IntakeIn(BaseModel):
    input_mode: str | None = None
    idea: str | None = None
    client_brief: str | None = None
    imported_script: str | None = None
    novel_name: str | None = None
    chapters: list[dict[str, Any]] | None = None
    novel_chapter_index: int | None = None
    brand_placement: dict[str, Any] | None = None
    print_spec: dict[str, Any] | None = None
    episodes: int | None = None
    scenes: int | None = None
    pages: int | None = None


class ChapterIn(BaseModel):
    index: int = 0


class UnitSwitchIn(BaseModel):
    index: int = 0


class UnitCountIn(BaseModel):
    count: int = 1


class TextIn(BaseModel):
    text: str


class KeyIn(BaseModel):
    provider: str
    key: str


class ProviderIn(BaseModel):
    name: str | None = None
    base_url: str | None = None
    enabled: bool | None = None


class ShotLemoIn(BaseModel):
    mode: str = ""
    style: str = ""


class ShotVideoIn(BaseModel):
    mode: str = ""


class PromoClipIn(BaseModel):
    label: str = "预告片"
    start: float = 0.0
    duration: float | None = None
    shot_ids: list[str] | None = None


class ModelIn(BaseModel):
    id: str | None = None
    name: str | None = None
    provider: str | None = None
    call_id: str | None = None
    capabilities: list[str] | str | None = None
    tiers: list[str] | str | None = None
    summary: str | None = None
    strengths: str | None = None
    price: str | None = None
    price_source: str | None = None
    checked: str | None = None
    enabled: bool | None = None
    official: str | None = None


class SettingsIn(BaseModel):
    language: str | None = None
    watermark_text: str | None = None
    cost_limit: float | None = None
    cost_action: str | None = None
    cost_warn_ratio: float | None = None
    output_dir: str | None = None
    default_aspect: str | None = None
    default_platforms: list[str] | None = None
    trash_retention_days: int | None = None
    preferred_text_models: dict[str, str] | None = None
    onboarding_done: bool | None = None
    listen_host: str | None = None


class BackupIn(BaseModel):
    note: str = ""
    mode: str = "full"


class CodeAnimAttachIn(BaseModel):
    engine: str = ""
    enabled: bool = True


class StageModelsIn(BaseModel):
    stage_models: dict[str, Any] = {}


class ModelOverridesIn(BaseModel):
    overrides: dict[str, Any] = {}
    save_as_default: bool = False


class OneClickIn(BaseModel):
    model_overrides: dict[str, Any] | None = None


class PostizConfigIn(BaseModel):
    base_url: str | None = None
    api_key: str | None = None
    clear_key: bool = False
    enabled: bool | None = None


class PostizPublishIn(BaseModel):
    action: str = "now"
    integration_id: str = ""
    content: str = ""
    media: str = ""
    schedule_at: str = ""


class ExportIn(BaseModel):
    sample: bool = True
    watermark_text: str | None = None
    jianying: bool = False
    watermark_id: str = ""


class WatermarkIn(BaseModel):
    name: str = ""
    kind: str = "text"
    text: str = ""
    image: str = ""


class WatermarkSelectIn(BaseModel):
    id: str = ""


class JobIn(BaseModel):
    client: str | None = None
    deadline: str | None = None
    delivery_status: str | None = None
    scope: str | None = None
    agreed_revisions: int | None = None
    promo_authorized: bool | None = None
    note: str | None = None
    portrait_rights: str | None = None
    location_rights: str | None = None
    music_rights: str | None = None


class ArchiveIn(BaseModel):
    archived: bool = True


class CueIn(BaseModel):
    start: float
    end: float
    text: str


class ProofreadIn(BaseModel):
    cues: list[CueIn]
    confirmed: bool = False


class ComboIn(BaseModel):
    mode: str = "custom"
    enabled: list[str] = []
    flow_id: str = ""
    flow_name: str = ""
    disabled: list[str] = []
    options: dict[str, Any] | None = None


class CanvasIn(BaseModel):
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []


class CanvasAssistIn(BaseModel):
    text: str = ""


class CanvasApplyIn(BaseModel):
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []


class AssetsIn(BaseModel):
    items: list[dict[str, Any]] = []


class TimelineIn(BaseModel):
    shots: list[dict[str, Any]] = []
    cues: list[CueIn] | None = None


class PlatformIn(BaseModel):
    platforms: list[str] = []


class MultilangIn(BaseModel):
    languages: list[str] = []


class LineIn(BaseModel):
    task: str = ""
    languages: list[str] = []


class AudioAssetIn(BaseModel):
    kind: str = "bgm"
    name: str = ""
    data: str = ""


class SfxCueIn(BaseModel):
    file: str = ""
    start: float = 0


class SfxCuesIn(BaseModel):
    items: list[SfxCueIn] = []


class VoiceIn(BaseModel):
    name: str = ""
    prompt_text: str = ""
    data: str = ""
    language: str = ""


class AssetIn(BaseModel):
    category: str = "material"
    kind: str = ""
    name: str = ""
    value: str = ""
    client: str = ""
    project_id: str = ""
    project_source: str = ""
    tags: list[str] = []
    note: str = ""
    filename: str = ""
    data: str = ""


class AdBrandIn(BaseModel):
    confirmed: bool | None = None
    logo_asset_id: str | None = None
    endcard_asset_id: str | None = None
    cta_text: str | None = None
    footer_text: str | None = None


class AdVersionsIn(BaseModel):
    durations: list[int] = [15, 30]
    aspects: list[str] = ["16:9", "9:16", "1:1"]
    use_brand: bool = True


class CodeAnimIn(BaseModel):
    engine: str = ""
    params: dict[str, Any] = {}
    shot_id: str = ""
    mode: str = "draft"


class ArtStyleIn(BaseModel):
    id: str = ""
    name: str = ""
    medium: str = "handdrawn"
    tags: list[str] = []
    palette: dict[str, str] = {}
    material_light: str = ""
    prompt_template: str = ""
    motion: str = ""
    negative: str = ""
    preview_data: str = ""


class ArtStyleApplyIn(BaseModel):
    style_id: str = ""


class FlowIn(BaseModel):
    id: str = ""
    name: str = "未命名流程"
    kind: str = ""
    aspect: str = ""
    enabled: list[str] = []
    disabled: list[str] = []
    options: dict[str, Any] | None = None
    model_overrides: dict[str, Any] | None = None


class StationIn(BaseModel):
    station: str = "home"


class LookUploadIn(BaseModel):
    image: str = ""


class CanvasRerunIn(BaseModel):
    shot_ids: list[str] = []
    text: str = ""


class DirectorShotIn(BaseModel):
    shot_id: str = ""


class NoteIn(BaseModel):
    text: str = ""
    time: float = 0


class RedrawIn(BaseModel):
    shot_id: str
    text: str = ""


class CoverIn(BaseModel):
    time: float = 0
    title: str = ""


class DeliverIn(BaseModel):
    master: bool = False
    stems: bool = False
    captions: bool = False
    cover: bool = False


class ChatAttach(BaseModel):
    name: str = ""
    text: str = ""
    image: str = ""
    file_data: str = ""


class ChatIn(BaseModel):
    text: str = ""
    project_id: str = ""
    attachments: list[ChatAttach] = []


class CommandIn(BaseModel):
    text: str = ""
    project_id: str = ""
    project: str = ""
    key: str = ""
    attachments: list[ChatAttach] = []


class HabitIn(BaseModel):
    note: str = ""


class DirectorLockIn(BaseModel):
    director_preset: str = ""
    director_borrow: str = ""
    director_borrow_dims: list[str] = []
    light_preset: str = ""
    aesthetic_preset: str = ""


class TemplateApplyIn(BaseModel):
    template_id: str = ""
    kind: str = ""
    subtype: str = ""
    name: str = ""
    aspect: str = ""
    duration: int | None = None
    language: str = "zh"
    keep_single_take: bool = False
    keep_template_ratio: bool = False
    write: bool = True


class TemplateShotIn(BaseModel):
    template_id: str = ""
    shot_id: str = ""
    language: str = "zh"


class TemplateSaveIn(BaseModel):
    template_id: str = ""
    project_id: str = ""
    titleZh: str = ""
    titleEn: str = ""
    promptZh: str = ""
    promptEn: str = ""
    kind: str = "video"
    ratio: str = "9:16"
    category: list[str] = []
    tagsZh: list[str] = []
    tagsEn: list[str] = []


class CoverGenIn(BaseModel):
    confirm: bool = False
    limit: int = 0


@app.on_event("startup")
def startup() -> None:
    ensure_tool_path()
    ensure_dirs()
    init_db()
    auth.init_auth()
    write_example()
    scan_capabilities(force=True)
    ensure_account_key("local")
    RUNTIME.mkdir(parents=True, exist_ok=True)
    (RUNTIME / "qianmu.pid").write_text(str(os.getpid()), encoding="utf-8")

    def _warm_services() -> None:
        # 账号主责 Casdoor：先拉起 Casdoor 并同步本机账号
        try:
            auth.sync_with_casdoor()
        except Exception:  # noqa: BLE001
            pass
        try:
            from pipeline import ace_music

            if ace_music.install_state().get("installed"):
                ace_music.ensure_api(timeout=360)
        except Exception:  # noqa: BLE001
            pass

    import threading

    threading.Thread(target=_warm_services, name="qianmu-warmup", daemon=True).start()


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"ok": "千幕", "phase": "主工作台与分工作台"}


@app.get("/api/env")
def env() -> dict[str, Any]:
    return check_env()


@app.get("/api/types")
def types() -> dict[str, Any]:
    return {
        "types": [
            {"id": "drama", "name": "剧情影像", "children": ["电影", "电视剧", "微短剧"], "phase1": True},
            {"id": "promo", "name": "宣传广告", "children": ["商业广告", "产品广告", "企业宣传", "文旅宣传"], "phase1": True},
            {"id": "anime", "name": "动画动漫", "children": ["动漫", "动画电影", "动画电视剧", "卡通"], "phase1": True},
            {"id": "graphic", "name": "平面作品", "children": ["海报", "连环画"], "phase1": True},
            {"id": "three", "name": "立体内容", "children": ["3D 角色", "场景", "产品展示"], "phase1": True},
            {"id": "audio", "name": "声音与译制", "children": ["配音", "字幕", "多语言"], "phase1": True},
            {
                "id": "social",
                "name": "社媒视频",
                "children": [
                    "时尚特写",
                    "自拍Vlog",
                    "POV 互动",
                    "怀旧复古",
                    "转场变装",
                    "剧情短片",
                    "舞蹈动作",
                    "纪实风光",
                    "古风美学",
                    "其他精选",
                    "自定义",
                ],
                "phase1": True,
            },
        ]
    }


def _account_payload(account: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": account.get("id"),
        "username": account.get("username"),
        "role": account.get("role"),
        "disabled": bool(account.get("disabled")),
        "display_name": account.get("display_name") or account.get("username"),
        "email": account.get("email") or "",
        "avatar": account.get("avatar") or "",
    }


CASDOOR_STATE_COOKIE = "qianmu_casdoor_state"


def _public_origin(request: Request) -> str:
    """按当前请求还原对外地址（尊重反代头），用于 OAuth 回调地址。"""
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "http"
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}"


def _safe_next(raw: str) -> str:
    value = str(raw or "").strip()
    if not value.startswith("/") or value.startswith("//"):
        return "/"
    return value


def _set_session_cookie(response: Any, token: str) -> None:
    response.set_cookie("qianmu_session", token, max_age=auth.SESSION_DAYS * 86400, httponly=True, samesite="lax")


@app.get("/api/auth/me")
def auth_me(request: Request) -> dict[str, Any]:
    token = request.cookies.get("qianmu_session", "")
    account = auth.lookup_session(token) if token else None
    casdoor_sso = False
    try:
        from pipeline import casdoor

        casdoor_sso = casdoor.installed()
    except Exception:  # noqa: BLE001
        casdoor_sso = False
    if account:
        return {
            "authenticated": True,
            "setup": auth.accounts_exist(),
            "casdoor_sso": casdoor_sso,
            "password_is_default": auth.using_default_password() if account.get("role") == "admin" else False,
            "account": _account_payload(account),
        }
    return {"authenticated": False, "setup": auth.accounts_exist(), "casdoor_sso": casdoor_sso, "account": None}


@app.get("/api/auth/casdoor/login")
def auth_casdoor_login(request: Request, next: str = "/") -> RedirectResponse:
    """跳转到 Casdoor 托管登录页（OAuth2 授权码），回调后建立千幕会话。"""
    from pipeline import casdoor

    next_path = _safe_next(next)
    origin = _public_origin(request)
    redirect_uri = origin + "/api/auth/casdoor/callback"
    try:
        state = secrets.token_urlsafe(24)
        url = casdoor.authorize_url(state, redirect_uri=redirect_uri)
        # 回调地址可能因主机名与配置不同，确保 Casdoor 应用已登记当前来源
        casdoor.ensure_callback_registered(redirect_uri)
    except Exception as exc:  # noqa: BLE001
        detail = quote(user_message(exc, "Casdoor 单点登录暂时不可用。"))
        return RedirectResponse(f"/login?casdoor_error={detail}", status_code=302)
    bundle = base64.urlsafe_b64encode(json.dumps({"state": state, "next": next_path, "redirect": redirect_uri}).encode("utf-8")).decode("ascii")
    res = RedirectResponse(url, status_code=302)
    res.set_cookie(CASDOOR_STATE_COOKIE, bundle, max_age=600, httponly=True, samesite="lax")
    return res


@app.get("/api/auth/casdoor/callback")
def auth_casdoor_callback(request: Request, code: str = "", state: str = "", error: str = "", error_description: str = "") -> RedirectResponse:
    """Casdoor 登录后回调：校验 state，用授权码换 token，建立千幕会话并跳回原页面。"""
    from pipeline import casdoor

    def fail(message: str) -> RedirectResponse:
        res = RedirectResponse(f"/login?casdoor_error={quote(message)}", status_code=302)
        res.delete_cookie(CASDOOR_STATE_COOKIE)
        return res

    if error:
        return fail(error_description or error)
    if not code:
        return fail("Casdoor 没有返回授权码。")
    raw = request.cookies.get(CASDOOR_STATE_COOKIE, "")
    saved: dict[str, Any] = {}
    if raw:
        try:
            saved = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
        except Exception:  # noqa: BLE001
            saved = {}
    if not saved or str(saved.get("state") or "") != state:
        return fail("登录状态校验失败，请重新点一次 Casdoor 登录。")
    redirect_uri = str(saved.get("redirect") or (_public_origin(request) + "/api/auth/casdoor/callback"))
    try:
        profile = casdoor.exchange_code(code, redirect_uri=redirect_uri)
        account = auth.sso_login(profile)
        token, account = auth.create_session(account["id"])
    except Exception as exc:  # noqa: BLE001
        return fail(user_message(exc, "Casdoor 登录没有完成。"))
    res = RedirectResponse(_safe_next(str(saved.get("next") or "/")), status_code=302)
    res.delete_cookie(CASDOOR_STATE_COOKIE)
    _set_session_cookie(res, token)
    return res


@app.post("/api/auth/setup")
def auth_setup(body: AuthIn) -> JSONResponse:
    try:
        account = auth.create_first_admin(body.username, body.password)
        token, account = auth.create_session(account["id"])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    res = JSONResponse({"authenticated": True, "setup": True, "account": _account_payload(account)})
    _set_session_cookie(res, token)
    return res


@app.post("/api/auth/login")
def auth_login(body: AuthIn) -> JSONResponse:
    account = auth.authenticate(body.username, body.password)
    if not account:
        raise HTTPException(400, "账号或密码不对。")
    try:
        token, account = auth.create_session(account["id"])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    payload = {"authenticated": True, "setup": True, "account": _account_payload(account)}
    res = JSONResponse(payload)
    _set_session_cookie(res, token)
    return res


@app.post("/api/auth/logout")
def auth_logout(request: Request) -> JSONResponse:
    token = request.cookies.get("qianmu_session", "")
    auth.delete_session(token)
    res = JSONResponse({"authenticated": False})
    res.delete_cookie("qianmu_session")
    return res


@app.post("/api/auth/password")
def auth_password(body: PasswordIn, request: Request) -> dict[str, Any]:
    account = _request_account(request)
    if not account:
        raise HTTPException(401, "未登录。")
    try:
        auth.change_password(account["id"], body.old_password, body.new_password)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True}


@app.get("/api/accounts")
def accounts_list(request: Request) -> dict[str, Any]:
    _require_admin(request)
    return {"items": auth.list_accounts()}


@app.post("/api/accounts")
def accounts_create(body: AccountIn, request: Request) -> dict[str, Any]:
    _require_admin(request)
    try:
        item = auth.create_account(body.username, body.password, role=body.role)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"item": item, "items": auth.list_accounts()}


@app.post("/api/accounts/{account_id}/disable")
def accounts_disable(account_id: str, body: DisableIn, request: Request) -> dict[str, Any]:
    _require_admin(request)
    try:
        item = auth.set_disabled(account_id, body.disabled)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"item": item, "items": auth.list_accounts()}


@app.post("/api/accounts/{account_id}/password")
def accounts_password(account_id: str, body: ResetPasswordIn, request: Request) -> dict[str, Any]:
    _require_admin(request)
    try:
        auth.reset_password(account_id, body.password)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True}


@app.get("/api/models")
def models(request: Request) -> dict[str, Any]:
    _require_admin(request)
    return public_config()


@app.get("/api/model-defaults")
def model_defaults_get(request: Request, project_id: str = "") -> dict[str, Any]:
    from app.db import get_project
    from models.store import stage_model_matrix

    account = _request_account(request) or {}
    pid = project_id.strip()
    is_admin = account.get("role") == "admin"
    if pid and not is_admin:
        row = get_project(pid)
        if not row or str(row.get("account") or "local") != str(account.get("id") or current_account()):
            raise HTTPException(404, "作品不存在")
    data = stage_model_matrix(pid)
    if not is_admin:
        # 普通用户只用于一键生成选模型，不下发原价等模型管理字段
        for stage in data.get("stages") or []:
            for opt in stage.get("options") or []:
                opt.pop("price", None)
            for tier in ("preview", "final"):
                eff = (stage.get("effective") or {}).get(tier)
                if isinstance(eff, dict):
                    eff.pop("price", None)
    return data


@app.post("/api/model-defaults")
def model_defaults_save(body: StageModelsIn, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from models.store import save_stage_models

    try:
        return save_stage_models(body.stage_models)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/projects/{pid}/model-overrides")
def project_model_overrides_get(pid: str) -> dict[str, Any]:
    from models.store import project_model_overrides

    try:
        proj.project_view(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    return {"overrides": project_model_overrides(pid)}


@app.post("/api/projects/{pid}/model-overrides")
def project_model_overrides_save(pid: str, body: ModelOverridesIn) -> dict[str, Any]:
    try:
        from models.store import project_model_overrides as _project_overrides
        from models.store import stage_model_matrix

        ws.save_model_overrides(pid, body.overrides, save_as_default=body.save_as_default)
        return {"ok": True, "overrides": _project_overrides(pid), "matrix": stage_model_matrix(pid)}
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "本次模型没有保存。")) from exc


@app.post("/api/models/key")
def save_key(body: KeyIn, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from models.store import add_provider_key

    try:
        return add_provider_key(body.provider, body.key)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/models/providers/{provider_id}")
def update_provider(provider_id: str, body: ProviderIn, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from models.store import save_provider

    try:
        return save_provider(provider_id, body.model_dump(exclude_unset=True, exclude_none=True))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.delete("/api/models/providers/{provider_id}")
def remove_provider(provider_id: str, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from models.store import delete_provider

    try:
        return delete_provider(provider_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/models/providers/{provider_id}/keys")
def add_provider_key_route(provider_id: str, body: KeyIn, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from models.store import add_provider_key

    try:
        return add_provider_key(provider_id, body.key)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.delete("/api/models/providers/{provider_id}/keys/{index}")
def delete_provider_key_route(provider_id: str, index: int, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from models.store import remove_provider_key

    try:
        return remove_provider_key(provider_id, index)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/models/custom")
def create_model_route(body: ModelIn, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from models.store import add_model

    try:
        return add_model(body.model_dump(exclude_unset=True, exclude_none=True))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/models/providers/{provider_id}/test")
def test_provider_route(provider_id: str, request: Request, generate: bool = False) -> dict[str, Any]:
    _require_admin(request)
    from models.client import test_provider

    try:
        return test_provider(provider_id, generate=generate)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "服务商测试没有完成。")) from exc


@app.get("/api/motion-prompts")
def motion_prompts(q: str = "", limit: int = 12) -> dict[str, Any]:
    from pipeline import motion_prompt

    items = motion_prompt.search_terms(q, limit=max(1, min(int(limit or 12), 60)))
    return {"total": len(motion_prompt.all_terms()), "items": items}


@app.post("/api/models/{model_id:path}")
def update_model_route(model_id: str, body: ModelIn, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from models.store import save_model

    try:
        return save_model(model_id, body.model_dump(exclude_unset=True, exclude_none=True))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.delete("/api/models/{model_id:path}")
def delete_model_route(model_id: str, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from models.store import delete_model

    try:
        return delete_model(model_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/postiz/status")
def postiz_status(request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import postiz as postiz_lib

    return {"status": postiz_lib.status(), "config": postiz_lib.public_config(), "install": postiz_lib.install_state()}


@app.post("/api/postiz/install")
def postiz_install(request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import postiz as postiz_lib

    return postiz_lib.start_install_async()


@app.post("/api/postiz/start")
def postiz_start(request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import postiz as postiz_lib

    try:
        return postiz_lib.up_postiz()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "Postiz 没有启动。")) from exc


@app.post("/api/postiz/stop")
def postiz_stop(request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import postiz as postiz_lib

    try:
        return postiz_lib.down_postiz()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "Postiz 没有停止。")) from exc


@app.post("/api/postiz/config")
def postiz_config(body: PostizConfigIn, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import postiz as postiz_lib

    try:
        saved = postiz_lib.save_config(body.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"config": saved}


@app.post("/api/postiz/test")
def postiz_test(request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import postiz as postiz_lib

    return postiz_lib.test_connection()


@app.get("/api/projects/{pid}/publish")
def project_publish_view(pid: str) -> dict[str, Any]:
    from pipeline import postiz as postiz_lib

    try:
        return postiz_lib.project_publish_view(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/publish")
def project_publish(pid: str, body: PostizPublishIn) -> dict[str, Any]:
    from pipeline import postiz as postiz_lib

    try:
        return postiz_lib.publish_project(pid, body.model_dump())
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "海外发布没有提交。")) from exc


@app.post("/api/unicom/check")
def unicom_check(request: Request) -> dict[str, Any]:
    _require_admin(request)
    listed = list_unicom_models()
    text = check_unicom_text()
    video = check_unicom_video()
    return {"models": listed, "text": text, "video": video}


ALLOWED_ASPECTS = ("16:9", "9:16", "1:1", "4:3", "3:4", "21:9")


def settings_public(data: dict[str, Any]) -> dict[str, Any]:
    from models.store import output_root

    data["agent_key"] = public_key_info(current_account())
    data["disk"] = disk_status()
    data.setdefault("listen_host", "127.0.0.1")
    data["listen_host_active"] = HOST
    data["lan_urls"] = _lan_urls() if HOST == "0.0.0.0" else []
    data["listen_host_note"] = "仅本机访问" if HOST != "0.0.0.0" else "已允许同一局域网用局域网地址访问（仍需登录）"
    try:
        data["output_dir_resolved"] = str(output_root().relative_to(ROOT)).replace("\\", "/") + "/"
    except Exception:  # noqa: BLE001
        data["output_dir_resolved"] = str(output_root())
    data["allowed_aspects"] = list(ALLOWED_ASPECTS)
    data["trash_count"] = len(ws.list_trash())
    return data


@app.get("/api/settings")
def settings() -> dict[str, Any]:
    from models.store import usable_stats

    data = settings_public(load_settings())
    data.update(usable_stats())
    return data


@app.post("/api/settings")
def update_settings(body: SettingsIn) -> dict[str, Any]:
    from app.paths import ROOT
    from models.store import output_root

    data = body.model_dump(exclude_unset=True)
    if "output_dir" in data:
        raw = str(data.get("output_dir") or "outputs").strip().replace("\\", "/")
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = ROOT / candidate
        try:
            resolved = candidate.resolve()
            root_resolved = ROOT.resolve()
            if resolved != root_resolved and root_resolved not in resolved.parents:
                raise HTTPException(400, "输出目录必须放在开发目录内。")
            data["output_dir"] = str(resolved.relative_to(root_resolved)).replace("\\", "/") or "."
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, "输出目录不正确。") from exc
    if "default_aspect" in data and data["default_aspect"] not in ALLOWED_ASPECTS:
        raise HTTPException(400, "默认画幅不在支持范围内。")
    if "default_platforms" in data:
        allowed = [item for item in (data.get("default_platforms") or []) if item in ALLOWED_ASPECTS]
        data["default_platforms"] = allowed or ["16:9"]
    if "trash_retention_days" in data:
        days = int(data.get("trash_retention_days") or 0)
        if days < 0 or days > 3650:
            raise HTTPException(400, "回收站保留天数要在 0 到 3650 之间。")
        data["trash_retention_days"] = days
    if "cost_action" in data:
        action = str(data.get("cost_action") or "block").strip().lower()
        if action not in {"block", "warn"}:
            raise HTTPException(400, "费用上限动作只能是 block（停下）或 warn（仅提醒）。")
        data["cost_action"] = action
    if "cost_warn_ratio" in data:
        raw_ratio = data.get("cost_warn_ratio")
        if raw_ratio in (None, ""):
            data["cost_warn_ratio"] = 0
        else:
            try:
                ratio = float(raw_ratio)
            except (TypeError, ValueError):
                raise HTTPException(400, "费用预警比例要填 0 到 100 的数字。")
            if ratio < 0 or ratio > 100:
                raise HTTPException(400, "费用预警比例要在 0 到 100 之间（0 表示关闭）。")
            data["cost_warn_ratio"] = ratio
    if "listen_host" in data:
        host_value = str(data.get("listen_host") or "127.0.0.1").strip()
        if host_value not in {"127.0.0.1", "0.0.0.0"}:
            raise HTTPException(400, "监听地址只能是 127.0.0.1（仅本机）或 0.0.0.0（局域网可访问）。")
        data["listen_host"] = host_value
    if "preferred_text_models" in data:
        pref = data.get("preferred_text_models") or {}
        data["preferred_text_models"] = {
            "preview": str(pref.get("preview") or "").strip(),
            "final": str(pref.get("final") or "").strip(),
        }
    saved = save_settings(data)
    output_root().mkdir(parents=True, exist_ok=True)
    try:
        ws.purge_expired_trash()
    except Exception:  # noqa: BLE001
        pass
    return settings_public(saved)


@app.get("/api/casdoor/status")
def casdoor_status(request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import casdoor

    return casdoor.status()


@app.get("/api/backups")
def backups_list(request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import backup as backup_lib

    return {
        "items": backup_lib.list_backups(),
        "service_running": backup_lib.service_running(),
        "note": "备份前先关闭相关服务；备份包括作品、数据库、水印、库文件和非密钥设置，放在开发目录的 backups/。密钥文件不读取、不写入。",
    }


@app.post("/api/backups")
def backups_create(body: BackupIn, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import backup as backup_lib

    return backup_lib.create_backup(note=body.note, restart=True, delay=1.5, mode=body.mode)


@app.post("/api/backups/{name}/verify")
def backups_verify(name: str, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import backup as backup_lib

    try:
        return backup_lib.verify_backup(name)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "备份校验没有通过。")) from exc


@app.get("/api/services/status")
def services_status(request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import services

    return {"items": services.status_all()}


@app.post("/api/services/{service_id}/start")
def services_start(service_id: str, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import services

    try:
        return services.start_service(service_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "本机服务没有启动。")) from exc


@app.get("/api/maintenance/cache")
def maintenance_cache(request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import maintenance

    return maintenance.cache_status()


@app.post("/api/maintenance/cleanup")
def maintenance_cleanup(request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import maintenance

    try:
        return maintenance.cleanup_cache()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "缓存没有清理完成。")) from exc


@app.post("/api/backups/{name}/restore")
def backups_restore(name: str, request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import backup as backup_lib

    try:
        return backup_lib.restore_backup(name, restart=True, delay=1.5)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "备份没有恢复。")) from exc


@app.get("/api/projects")
def projects(request: Request) -> list[dict[str, Any]]:
    account = _request_account(request)
    if account and account.get("role") == "reviewer":
        rows = auth.assigned_projects(account)
        out = []
        for row in rows:
            view = proj.project_view(str(row["id"]))
            view = {key: value for key, value in view.items() if key != "payload"}
            out.append(view)
        return out
    return proj.all_projects()


@app.get("/api/review-tasks")
def review_tasks(request: Request) -> dict[str, Any]:
    account = _request_account(request)
    if not account:
        raise HTTPException(401, "未登录。")
    rows = auth.assigned_projects(account)
    items = []
    for row in rows:
        view = proj.project_view(str(row["id"]))
        items.append({key: value for key, value in view.items() if key != "payload"})
    return {"items": items}


class ReviewersIn(BaseModel):
    usernames: list[str] = []


@app.get("/api/projects/{pid}/reviewers")
def project_reviewers(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    return {"reviewers": (view.get("payload") or {}).get("reviewers") or []}


@app.post("/api/projects/{pid}/reviewers")
def project_reviewers_save(pid: str, body: ReviewersIn, request: Request) -> dict[str, Any]:
    account = _request_account(request)
    if not account or account.get("role") == "reviewer":
        raise HTTPException(403, "审阅人不能修改审阅人名单。")
    return job_lib.set_reviewers(pid, body.usernames)


@app.post("/api/projects")
def create(body: ProjectIn) -> dict[str, Any]:
    return proj.create_project(body.model_dump())


@app.get("/api/projects/{pid}")
def read_project(pid: str) -> dict[str, Any]:
    try:
        return proj.project_view(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.get("/api/workspace/stations")
def workspace_stations() -> dict[str, Any]:
    return {"stations": ws.STATIONS, "reserved": ws.RESERVED_ROUTES}


@app.get("/api/workspace/capabilities")
def workspace_capabilities() -> dict[str, Any]:
    return ws.capability_library()


@app.get("/api/workspace/flows")
def workspace_flows() -> dict[str, Any]:
    return {"items": ws.load_flows()}


@app.get("/api/workspace/options")
def workspace_options() -> dict[str, Any]:
    return ws.workspace_options()


@app.get("/api/voices")
def voices_list() -> dict[str, Any]:
    return ws.voices_payload()


@app.post("/api/voices")
def voices_add(body: VoiceIn) -> dict[str, Any]:
    try:
        return ws.add_voice(body.name, body.prompt_text, body.data, language=body.language)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "参考人声没有保存。")) from exc


@app.delete("/api/voices/{name}")
def voices_delete(name: str) -> dict[str, Any]:
    try:
        return ws.delete_voice(name)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "音色没有删除。")) from exc


@app.get("/api/trash")
def trash_list() -> dict[str, Any]:
    return {"items": ws.trash_list()}


@app.post("/api/projects/{pid}/trash")
def project_to_trash(pid: str) -> dict[str, Any]:
    try:
        return ws.trash_move(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/trash/{pid}/restore")
def trash_restore(pid: str) -> dict[str, Any]:
    try:
        return ws.trash_restore(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "回收站里没有这部作品")) from exc


@app.delete("/api/trash/{pid}")
def trash_purge(pid: str) -> dict[str, Any]:
    try:
        return ws.trash_purge(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "回收站里没有这部作品")) from exc


@app.post("/api/workspace/flows")
def workspace_save_flow(body: FlowIn) -> dict[str, Any]:
    return ws.save_flow(body.model_dump())


@app.delete("/api/workspace/flows/{flow_id}")
def workspace_delete_flow(flow_id: str) -> dict[str, Any]:
    ws.delete_flow(flow_id)
    return {"ok": True}


@app.get("/api/projects/{pid}/workspace")
def project_workspace(pid: str, station: str = "home") -> dict[str, Any]:
    try:
        return ws.workspace_view(pid, station)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/workspace/send-next")
def project_send_next(pid: str, body: StationIn) -> dict[str, Any]:
    try:
        return ws.send_next(pid, body.station)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "这一步没有送出。")) from exc


@app.get("/api/projects/{pid}/canvas")
def project_canvas(pid: str) -> dict[str, Any]:
    try:
        return ws.load_canvas(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/canvas")
def project_save_canvas(pid: str, body: CanvasIn) -> dict[str, Any]:
    try:
        return ws.save_canvas(pid, body.model_dump())
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/canvas/seed")
def project_seed_canvas(pid: str) -> dict[str, Any]:
    try:
        return ws.seed_canvas_from_storyboard(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/canvas/rerun")
def project_canvas_rerun(pid: str, body: CanvasRerunIn) -> dict[str, Any]:
    try:
        return ws.canvas_rerun(pid, body.shot_ids, body.text)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "选中的镜头没有重跑。")) from exc


@app.post("/api/projects/{pid}/canvas/assist")
def project_canvas_assist(pid: str, body: CanvasAssistIn) -> dict[str, Any]:
    try:
        return ws.canvas_assist(pid, body.text)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "画布提案没有生成。")) from exc


@app.post("/api/projects/{pid}/canvas/assist/apply")
def project_canvas_assist_apply(pid: str, body: CanvasApplyIn) -> dict[str, Any]:
    try:
        return ws.canvas_assist_apply(pid, body.nodes, body.edges)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.get("/api/projects/{pid}/assets")
def project_assets(pid: str) -> dict[str, Any]:
    try:
        view = ws.workspace_view(pid, "assets")
        return {"assets": view.get("assets") or [], "asset_prompts": (view.get("project") or {}).get("payload", {}).get("asset_prompts") or {}}
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/assets")
def project_save_assets(pid: str, body: AssetsIn) -> dict[str, Any]:
    try:
        return ws.save_assets(pid, body.items)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "提示词资产没有保存。")) from exc


@app.post("/api/projects/{pid}/timeline")
def project_timeline(pid: str, body: TimelineIn) -> dict[str, Any]:
    try:
        cues = [item.model_dump() for item in body.cues] if body.cues is not None else None
        return ws.update_timeline(pid, body.shots, cues)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "时间线没有保存。")) from exc


@app.post("/api/projects/{pid}/multilang")
def project_multilang(pid: str, body: MultilangIn) -> dict[str, Any]:
    try:
        return ws.translate_subtitles(pid, body.languages)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "多语言字幕没有译出。")) from exc


@app.post("/api/projects/{pid}/multilang-onscreen")
def project_multilang_onscreen(pid: str, body: MultilangIn) -> dict[str, Any]:
    try:
        return ws.translate_onscreen_texts(pid, body.languages)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "画面文字没有重排成功。")) from exc


@app.post("/api/projects/{pid}/multilang-dub")
def project_multilang_dub(pid: str, body: MultilangIn) -> dict[str, Any]:
    try:
        return ws.dub_multilang(pid, body.languages)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "外语配音版没有生成。")) from exc


@app.post("/api/projects/{pid}/multilang-dub-preview")
def project_multilang_dub_preview(pid: str, body: MultilangIn) -> dict[str, Any]:
    try:
        return ws.preview_multilang_voice(pid, body.languages)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "外语试听没有配出来。")) from exc


@app.post("/api/projects/{pid}/multilang-dub-lock")
def project_multilang_dub_lock(pid: str, body: MultilangIn) -> dict[str, Any]:
    try:
        return ws.lock_multilang_voice(pid, body.languages)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "外语配音没有锁定。")) from exc


@app.get("/api/projects/{pid}/lines")
def project_lines(pid: str) -> dict[str, Any]:
    try:
        return {"lines": ws.lines_for(pid)}
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/lines")
def project_line_submit(pid: str, body: LineIn) -> dict[str, Any]:
    try:
        return ws.submit_line(pid, body.task, {"languages": body.languages})
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "后台线路没有提交。")) from exc


@app.post("/api/lines/{line_id}/cancel")
def line_cancel(line_id: str) -> dict[str, Any]:
    try:
        return ws.cancel_line(line_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "这条线路没有取消。")) from exc


@app.get("/api/projects/{pid}/audio-assets")
def project_audio_assets(pid: str) -> dict[str, Any]:
    try:
        return ws.audio_assets(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/audio-assets")
def project_audio_asset_save(pid: str, body: AudioAssetIn) -> dict[str, Any]:
    try:
        return ws.save_audio_asset(pid, body.kind, body.name, body.data)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "音频素材没有保存。")) from exc


@app.delete("/api/projects/{pid}/audio-assets/{kind}/{name}")
def project_audio_asset_delete(pid: str, kind: str, name: str) -> dict[str, Any]:
    try:
        return ws.delete_audio_asset(pid, kind, name)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "音频素材没有删除。")) from exc


@app.post("/api/projects/{pid}/sfx-cues")
def project_sfx_cues(pid: str, body: SfxCuesIn) -> dict[str, Any]:
    try:
        return ws.save_sfx_cues(pid, [item.model_dump() for item in body.items])
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "音效时间没有保存。")) from exc


@app.post("/api/projects/{pid}/platform-exports")
def project_platform_exports(pid: str, body: PlatformIn) -> dict[str, Any]:
    try:
        return ws.export_platforms(pid, body.platforms)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "多平台规格没有导出。")) from exc


def _services_quick() -> list[dict[str, Any]]:
    try:
        from pipeline import services

        return services.status_all()
    except Exception:  # noqa: BLE001
        return []


@app.get("/api/status")
def system_status() -> dict[str, Any]:
    from app.disk import disk_status
    from pipeline.cost import cost_limit_value

    try:
        env_info = check_env()
    except Exception:  # noqa: BLE001
        env_info = {}
    gpu = str(env_info.get("gpu") or "")
    gpu_detail = str(env_info.get("gpu_detail") or "")
    if "正在用" in gpu:
        gpu_in_use: bool | None = True
    elif "没有在用" in gpu:
        gpu_in_use = False
    else:
        gpu_in_use = None
    if "未检测到" in gpu_detail:
        gpu_in_use = None
    try:
        from models.store import usable_stats

        model_stats = usable_stats()
    except Exception:  # noqa: BLE001
        model_stats = {"usable_providers": 0, "usable_models": 0, "usable_text_models": 0}
    return {
        "disk": disk_status(),
        "cost_limit": cost_limit_value(),
        "env": env_info,
        "local_url": f"http://{HOST}:{PORT}",
        "listen_host": HOST,
        "lan_urls": _lan_urls(),
        "public_note": "本机默认只监听 " + HOST + "；同一局域网可把设置里的环境变量 QIANMU_HOST 改为 0.0.0.0 后重启服务用局域网地址访问（仍需登录）。公网访问需要路由器端口映射或本机隧道，并保持登录与账号隔离。",
        "gpu_in_use": gpu_in_use,
        "gpu_detail": gpu_detail,
        "phase": "主工作台与分工作台",
        "services": _services_quick(),
        **model_stats,
    }


@app.get("/api/tts/status")
def tts_status(project_id: str = "") -> dict[str, Any]:
    from pipeline import tts as tts_lib

    return tts_lib.status(project_id.strip())


@app.get("/api/usage")
def usage_view(project_id: str = "") -> dict[str, Any]:
    from pipeline.usage import usage_summary

    return usage_summary(project_id.strip() or None)


@app.get("/api/projects/{pid}/previs")
def project_previs(pid: str) -> dict[str, Any]:
    try:
        return ws.previs_info(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/previs")
def project_write_previs(pid: str) -> dict[str, Any]:
    try:
        return ws.write_previs(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "预演结果没有写入作品。")) from exc


@app.get("/api/projects/{pid}/combo")
def project_combo(pid: str) -> dict[str, Any]:
    try:
        return ws.load_combo(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/combo")
def project_save_combo(pid: str, body: ComboIn) -> dict[str, Any]:
    try:
        return ws.save_combo(pid, body.model_dump())
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/one-click")
def project_one_click(pid: str, body: OneClickIn | None = None) -> dict[str, Any]:
    try:
        return ws.start_oneclick(pid, body.model_overrides if body else None)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "一键生成没有接上，请再试一次。")) from exc


@app.post("/api/projects/{pid}/custom-combo")
def project_custom_combo(pid: str, body: ComboIn) -> dict[str, Any]:
    try:
        return ws.start_custom(pid, body.model_dump())
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "自定义组合没有接上，请再试一次。")) from exc


def _run(fn, pid: str, *args):
    try:
        claim_run(pid, getattr(fn, "__name__", "制作"))
        try:
            fn(pid, *args)
        finally:
            release_run(pid)
        return proj.project_view(pid)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "这一步没有完成，请再试一次。")) from exc


@app.post("/api/projects/{pid}/write")
def write(pid: str) -> dict[str, Any]:
    return _run(proj.write_plan_and_script, pid)


@app.post("/api/intake/extract")
async def intake_extract(file: UploadFile = File(...)) -> dict[str, Any]:
    from pipeline.intake import extract_text, split_chapters

    raw = await file.read()
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(400, "文件太大，请控制在 20 MB 以内")
    temp_dir = RUNTIME / "tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp = temp_dir / f"intake-{os.getpid()}-{int(__import__('time').time() * 1000)}{Path(file.filename or 'file.txt').suffix.lower()}"
    try:
        temp.write_bytes(raw)
        text = extract_text(temp, file.filename or temp.name)
        chapters = split_chapters(text)
        return {
            "filename": file.filename or "",
            "chars": len(text),
            "preview": text[:600],
            "chapters": chapters,
            "chapter_count": len(chapters),
        }
    except RuntimeError as exc:
        raise HTTPException(400, user_message(exc, "这份文件读不出来")) from exc
    finally:
        if temp.exists():
            temp.unlink()


@app.post("/api/projects/{pid}/intake")
def project_intake(pid: str, body: IntakeIn) -> dict[str, Any]:
    from pipeline.intake import apply_intake

    try:
        return apply_intake(pid, {k: v for k, v in body.model_dump().items() if v is not None})
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "导入的内容没有保存。")) from exc


@app.post("/api/projects/{pid}/chapters/load")
def project_load_chapter(pid: str, body: ChapterIn) -> dict[str, Any]:
    from pipeline.intake import load_chapter

    try:
        return load_chapter(pid, body.index)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "章节没有读取。")) from exc


@app.get("/api/projects/{pid}/units")
def project_units(pid: str) -> dict[str, Any]:
    from pipeline.units import units_view

    try:
        return units_view(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/units/switch")
def project_units_switch(pid: str, body: UnitSwitchIn) -> dict[str, Any]:
    from pipeline.units import switch_unit

    try:
        return switch_unit(pid, body.index)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "没有切换分段。")) from exc


@app.post("/api/projects/{pid}/units/next")
def project_units_next(pid: str) -> dict[str, Any]:
    from pipeline.units import next_unit

    try:
        return next_unit(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "没有进入下一段。")) from exc


@app.post("/api/projects/{pid}/units/prev")
def project_units_prev(pid: str) -> dict[str, Any]:
    from pipeline.units import prev_unit

    try:
        return prev_unit(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "没有回到上一段。")) from exc


@app.post("/api/projects/{pid}/units/count")
def project_units_count(pid: str, body: UnitCountIn) -> dict[str, Any]:
    from pipeline.units import update_unit_count

    try:
        return update_unit_count(pid, body.count)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "段数没有保存。")) from exc


@app.get("/api/projects/{pid}/novel-analysis")
def project_novel_analysis(pid: str) -> dict[str, Any]:
    from pipeline.novel_analysis import analysis_view

    try:
        return analysis_view(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/novel-analysis")
def project_analyze_novel(pid: str, body: TextIn) -> dict[str, Any]:
    from pipeline.novel_analysis import analyze_novel

    try:
        analysis = analyze_novel(pid, body.text or "")
        return {"analysis": analysis, "project": proj.project_view(pid)}
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "小说没有分析完成。")) from exc


class FilmVersionIn(BaseModel):
    version: str = ""


@app.post("/api/projects/{pid}/film-version")
def project_film_version(pid: str, body: FilmVersionIn) -> dict[str, Any]:
    try:
        return job_lib.set_film_version(pid, body.version)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "成片版本没有标注。")) from exc


@app.post("/api/projects/{pid}/next-season")
def project_next_season(pid: str) -> dict[str, Any]:
    try:
        return job_lib.next_season(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "下一季没有建好。")) from exc


@app.post("/api/projects/{pid}/character-model")
async def project_character_model(pid: str, file: UploadFile = File(...)) -> dict[str, Any]:
    temp_dir = RUNTIME / "tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "model.glb").suffix.lower() or ".glb"
    if suffix not in {".glb", ".gltf"}:
        raise HTTPException(400, "只支持 .glb 或 .gltf 三维模型文件")
    temp = temp_dir / f"character-model-{pid}{suffix}"
    try:
        raw = await file.read()
        if len(raw) > 300 * 1024 * 1024:
            raise HTTPException(400, "三维模型文件太大，请控制在 300 MB 以内")
        temp.write_bytes(raw)
        return proj.upload_character_model(pid, temp, "三维模型")
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(400, user_message(exc, "三维模型没有保存。")) from exc
    finally:
        temp.unlink(missing_ok=True)


@app.post("/api/projects/{pid}/character-vrm")
async def project_character_vrm(pid: str, file: UploadFile = File(...)) -> dict[str, Any]:
    temp_dir = RUNTIME / "tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp = temp_dir / f"character-vrm-{pid}.vrm"
    try:
        raw = await file.read()
        if len(raw) > 200 * 1024 * 1024:
            raise HTTPException(400, "VRM 文件太大，请控制在 200 MB 以内")
        temp.write_bytes(raw)
        return proj.upload_character_vrm(pid, temp)
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(400, user_message(exc, "VRM 模型没有保存。")) from exc
    finally:
        temp.unlink(missing_ok=True)


@app.post("/api/projects/{pid}/shots/{shot_id}/live-media")
async def project_shot_live_media(pid: str, shot_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
    temp_dir = RUNTIME / "tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "live.mp4").suffix or ".mp4"
    temp = temp_dir / f"shot-live-{pid}-{shot_id}{suffix}"
    try:
        raw = await file.read()
        if len(raw) > 500 * 1024 * 1024:
            raise HTTPException(400, "实拍文件太大，请控制在 500 MB 以内")
        temp.write_bytes(raw)
        return proj.upload_shot_live_media(pid, shot_id, temp)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(400, user_message(exc, "实拍没有用到这一镜。")) from exc
    finally:
        if temp.exists():
            temp.unlink()


@app.get("/api/asset-library")
def asset_library_list(category: str = "", kind: str = "", client: str = "", q: str = "") -> dict[str, Any]:
    return {
        "items": lib_lib.list_assets(category=category, kind=kind, client=client, q=q),
        "categories": {key: value for key, value in lib_lib.CATEGORIES.items()},
    }


@app.post("/api/asset-library")
def asset_library_add(body: AssetIn) -> dict[str, Any]:
    try:
        return lib_lib.add_asset(body.model_dump())
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "资产没有保存。")) from exc


@app.delete("/api/asset-library/{asset_id}")
def asset_library_delete(asset_id: str) -> dict[str, Any]:
    try:
        return {"items": lib_lib.delete_asset(asset_id)}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "资产没有删除。")) from exc


@app.get("/api/projects/{pid}/asset-sources")
def asset_sources(pid: str) -> dict[str, Any]:
    try:
        return {"items": lib_lib.project_sources(pid)}
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.get("/api/notifications")
def notifications_list(limit: int = 40) -> dict[str, Any]:
    from app.db import list_notifications

    items = list_notifications(limit=limit)
    return {"items": items, "unread": sum(1 for item in items if not item.get("is_read"))}


@app.post("/api/notifications/read-all")
def notifications_read_all() -> dict[str, Any]:
    from app.db import mark_notification_read

    mark_notification_read(None)
    return {"ok": True}


@app.post("/api/notifications/{nid}/read")
def notification_read(nid: int) -> dict[str, Any]:
    from app.db import mark_notification_read

    mark_notification_read(nid)
    return {"ok": True}


@app.delete("/api/notifications/{nid}")
def notification_delete(nid: int) -> dict[str, Any]:
    from app.db import delete_notification

    delete_notification(nid)
    return {"ok": True}


@app.get("/api/clients")
def clients() -> dict[str, Any]:
    return {"groups": job_lib.client_groups()}


@app.get("/api/projects/{pid}/ad-brand")
def project_ad_brand(pid: str) -> dict[str, Any]:
    try:
        return ad_lib.brand_kit_info(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/ad-brand")
def project_ad_brand_save(pid: str, body: AdBrandIn) -> dict[str, Any]:
    try:
        return ad_lib.save_brand_kit(pid, {k: v for k, v in body.model_dump().items() if v is not None})
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "品牌复用设置没有保存。")) from exc


@app.post("/api/projects/{pid}/ad-versions")
def project_ad_versions(pid: str, body: AdVersionsIn) -> dict[str, Any]:
    try:
        return ad_lib.export_ad_versions(pid, body.durations, body.aspects, body.use_brand)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "广告版本没有导出。")) from exc


@app.get("/api/code-animation/catalog")
def code_animation_catalog() -> dict[str, Any]:
    return {
        "engines": code_lib.catalog(),
        "shared_pipeline": ["草稿抽帧检查", "无头渲染", "ffmpeg 导出 MP4"],
        "note": "只取 animation-skills 的 MIT / Apache-2.0 四套功能，不硬拷外部源码；排除 remotion 和 gsap-motion。",
    }


@app.get("/api/projects/{pid}/code-animation")
def project_code_animation(pid: str) -> dict[str, Any]:
    try:
        return code_lib.workspace_payload(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/code-animation/spec")
def project_code_animation_spec(pid: str, body: CodeAnimIn) -> dict[str, Any]:
    try:
        return code_lib.save_spec(pid, body.engine, body.params, body.shot_id)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "代码动画方案没有保存。")) from exc


@app.post("/api/projects/{pid}/code-animation/attach")
def project_code_animation_attach(pid: str, body: CodeAnimAttachIn) -> dict[str, Any]:
    try:
        return code_lib.attach_to_film(pid, body.engine, body.enabled)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "代码动画没有加入成片。")) from exc


@app.post("/api/projects/{pid}/code-animation/run")
def project_code_animation_run(pid: str, body: CodeAnimIn) -> dict[str, Any]:
    try:
        return code_lib.run_skeleton(pid, body.engine, body.mode)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "代码动画管线没有运行。")) from exc


@app.get("/api/art-styles")
def art_styles_list(medium: str = "", tag: str = "", q: str = "") -> dict[str, Any]:
    return art_lib.list_styles(medium=medium, tag=tag, q=q)


@app.get("/api/art-styles/{style_id}")
def art_style_detail(style_id: str) -> dict[str, Any]:
    try:
        return art_lib.get_style(style_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(404, user_message(exc, "找不到这个画风预设")) from exc


@app.post("/api/art-styles")
def art_style_save(body: ArtStyleIn) -> dict[str, Any]:
    from app.runtime_ctx import current_account

    try:
        return art_lib.save_custom(body.model_dump(), current_account())
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "画风预设没有保存。")) from exc


@app.delete("/api/art-styles/{style_id}")
def art_style_delete(style_id: str) -> dict[str, Any]:
    from app.runtime_ctx import current_account

    try:
        art_lib.delete_custom(style_id, current_account())
        return {"ok": True}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "画风预设没有删除。")) from exc


@app.post("/api/projects/{pid}/art-style")
def project_apply_art_style(pid: str, body: ArtStyleApplyIn) -> dict[str, Any]:
    try:
        result = art_lib.apply_style(pid, body.style_id)
        return {"art_style": result.get("art_style"), "workspace": ws.workspace_view(pid, "assets")}
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "画风预设没有套用到作品。")) from exc


@app.post("/api/projects/{pid}/units/routes")
def project_unit_routes(pid: str) -> dict[str, Any]:
    from pipeline.units import plan_unit_routes

    try:
        return plan_unit_routes(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "分段镜头路线没有排好。")) from exc


@app.post("/api/projects/{pid}/tables/export")
def project_tables_export(pid: str) -> dict[str, Any]:
    from pipeline.units import export_tables

    try:
        return export_tables(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "表格没有导出。")) from exc


@app.post("/api/projects/{pid}/print-pdf")
def project_print_pdf(pid: str) -> dict[str, Any]:
    from pipeline.print_pdf import export_print_pdf

    try:
        return export_print_pdf(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "印刷 PDF 没有导出。")) from exc


@app.post("/api/projects/{pid}/timeline/desilence")
def project_timeline_desilence(pid: str) -> dict[str, Any]:
    return _run(proj.remove_silence_timeline, pid)


@app.post("/api/projects/{pid}/timeline/loudness")
def project_timeline_loudness(pid: str) -> dict[str, Any]:
    return _run(proj.loudness_timeline, pid)


@app.post("/api/projects/{pid}/script")
def script(pid: str, body: TextIn) -> dict[str, Any]:
    return _run(proj.save_script, pid, body.text)


@app.post("/api/projects/{pid}/revert")
def revert(pid: str) -> dict[str, Any]:
    return _run(proj.revert_script, pid)


@app.post("/api/projects/{pid}/confirm-script")
def confirm_script(pid: str) -> dict[str, Any]:
    return _run(proj.confirm_script, pid)


@app.post("/api/projects/{pid}/character-looks")
def character_looks(pid: str) -> dict[str, Any]:
    return _run(proj.prepare_character_looks, pid)


@app.post("/api/projects/{pid}/character-look-upload")
def character_look_upload(pid: str, body: LookUploadIn) -> dict[str, Any]:
    return _run(ws.upload_character_look, pid, body.image)


@app.post("/api/projects/{pid}/three-d")
def three_d(pid: str) -> dict[str, Any]:
    try:
        guard_3d_generation()
        view = proj.project_view(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except RuntimeError as exc:
        raise HTTPException(400, user_message(exc, "3D 生成没有开始。")) from exc
    payload = view.get("payload") or {}
    if not payload.get("script_confirmed"):
        raise HTTPException(400, "请先确认剧本，再做 3D 生成。确认点不能跳过。")
    subtype = str(payload.get("subtype") or "3D 角色")
    if subtype != "3D 角色":
        try:
            ws.build_three_showcase(pid)
            return proj.project_view(pid)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, user_message(exc, "3D 生成没有完成。")) from exc
    return _run(proj.prepare_character_looks, pid)


@app.post("/api/projects/{pid}/confirm-character-head")
def confirm_character_head(pid: str) -> dict[str, Any]:
    return _run(proj.confirm_character_head, pid)


@app.post("/api/projects/{pid}/confirm-character-body")
def confirm_character_body(pid: str) -> dict[str, Any]:
    return _run(proj.confirm_character_body, pid)


@app.post("/api/projects/{pid}/storyboard")
def storyboard(pid: str) -> dict[str, Any]:
    return _run(proj.build_storyboard, pid)


@app.post("/api/projects/{pid}/preview")
def preview(pid: str) -> dict[str, Any]:
    return _run(proj.render_shots, pid, True)


@app.post("/api/projects/{pid}/confirm-preview")
def confirm_preview(pid: str) -> dict[str, Any]:
    return _run(proj.confirm_preview, pid)


@app.post("/api/projects/{pid}/shots/{shot_id}/video")
def project_shot_video(pid: str, shot_id: str, body: ShotVideoIn) -> dict[str, Any]:
    return _run(proj.generate_shot_video, pid, shot_id, body.mode)


@app.post("/api/projects/{pid}/model-showcase")
def project_model_showcase(pid: str) -> dict[str, Any]:
    from pipeline import model_showcase

    try:
        return model_showcase.render_model_showcase(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "产品展示图没有渲染完成。")) from exc


@app.post("/api/projects/{pid}/model-compress")
def project_model_compress(pid: str) -> dict[str, Any]:
    from pipeline import gltf_compress

    try:
        return gltf_compress.compress_project_model(pid)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "三维模型没有压缩完成。")) from exc


@app.get("/api/projects/{pid}/reelcue")
def project_reelcue(pid: str) -> dict[str, Any]:
    from pipeline import reelcue

    return reelcue.analysis(pid)


@app.post("/api/projects/{pid}/reelcue/auto")
def project_reelcue_auto(pid: str) -> dict[str, Any]:
    from pipeline import reelcue

    try:
        return reelcue.auto_cue(pid)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "自动配乐音效没有完成。")) from exc


@app.post("/api/projects/{pid}/shots/{shot_id}/cinetic")
def project_shot_cinetic(pid: str, shot_id: str, body: ShotVideoIn) -> dict[str, Any]:
    return _run(proj.generate_shot_cinetic, pid, shot_id, body.mode)


@app.post("/api/projects/{pid}/shots/{shot_id}/lemo")
def project_shot_lemo(pid: str, shot_id: str, body: ShotLemoIn) -> dict[str, Any]:
    return _run(proj.generate_shot_lemo, pid, shot_id, body.mode, body.style)


@app.get("/api/lemo/styles")
def lemo_styles(q: str = "") -> dict[str, Any]:
    from pipeline import lemo as lemo_lib

    needle = q.strip().lower()
    rows = []
    for item in lemo_lib.all_styles():
        hay = f"{item.get('slug')} {item.get('en')} {item.get('cn')} {item.get('category_cn')} {item.get('category_en')}".lower()
        if not needle or needle in hay:
            rows.append(item)
    return {"total": len(lemo_lib.all_styles()), "categories": lemo_lib.categories(), "items": rows}


class BgmIn(BaseModel):
    mood: str = "calm"
    seconds: float | None = None
    engine: str = "ace-step"


@app.get("/api/ace-music/status")
def ace_music_status() -> dict[str, Any]:
    from pipeline import ace_music

    return ace_music.install_state()


@app.post("/api/projects/{pid}/bgm/generate")
def project_bgm_generate(pid: str, body: BgmIn) -> dict[str, Any]:
    from pipeline import ace_music, bgm_gen

    engine = str(body.engine or "ace-step").strip().lower()
    try:
        if engine in {"local", "synth"}:
            return bgm_gen.generate_bgm(pid, body.mood, body.seconds)
        return ace_music.generate_ace_music(pid, body.mood, body.seconds)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "配乐没有生成。")) from exc


@app.post("/api/projects/{pid}/comic/compose")
def project_comic_compose(pid: str) -> dict[str, Any]:
    from pipeline import comic_page

    try:
        return comic_page.compose_comic_pages(pid)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "整页没有拼成。")) from exc


class PromoSpecsIn(BaseModel):
    source: str = ""
    aspects: list[str] = ["16:9", "9:16", "1:1"]


@app.post("/api/projects/{pid}/promo-specs")
def project_promo_specs(pid: str, body: PromoSpecsIn) -> dict[str, Any]:
    from pipeline import promo as promo_lib

    try:
        return promo_lib.export_promo_specs(pid, body.source, body.aspects)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "宣发规格没有导出。")) from exc


@app.post("/api/projects/{pid}/generate")
def generate(pid: str) -> dict[str, Any]:
    return _run(proj.render_shots, pid, False)


@app.post("/api/projects/{pid}/voice-preview")
def voice_preview(pid: str) -> dict[str, Any]:
    return _run(proj.preview_voice, pid)


@app.post("/api/projects/{pid}/voice-lock")
def voice_lock(pid: str) -> dict[str, Any]:
    return _run(proj.lock_voice, pid)


@app.post("/api/projects/{pid}/voice")
def voice(pid: str) -> dict[str, Any]:
    return _run(proj.formal_voice, pid)


@app.post("/api/projects/{pid}/subtitles")
def subtitles(pid: str) -> dict[str, Any]:
    return _run(proj.make_subtitles, pid)


@app.post("/api/projects/{pid}/proofread")
def proofread(pid: str, body: ProofreadIn) -> dict[str, Any]:
    cues = [item.model_dump() for item in body.cues]
    return _run(proj.update_proofread, pid, cues, body.confirmed)


@app.post("/api/projects/{pid}/assemble")
def assemble(pid: str) -> dict[str, Any]:
    return _run(proj.burn_subtitles_and_assemble, pid)


@app.post("/api/projects/{pid}/confirm-film")
def confirm_film(pid: str) -> dict[str, Any]:
    return _run(proj.confirm_film, pid)


@app.get("/api/projects/{pid}/promo-clips")
def get_promo_clips(pid: str) -> dict[str, Any]:
    from pipeline import promo as promo_lib

    return promo_lib.promo_view(pid)


@app.post("/api/projects/{pid}/promo-clips")
def post_promo_clips(pid: str, body: PromoClipIn) -> dict[str, Any]:
    from pipeline import promo as promo_lib

    try:
        return promo_lib.make_clip(
            pid,
            label=body.label,
            start=body.start,
            duration=body.duration,
            shot_ids=body.shot_ids,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "宣发片段没有做成。")) from exc


@app.post("/api/projects/{pid}/export")
def export(pid: str, body: ExportIn) -> dict[str, Any]:
    return _run(proj.export_film, pid, body.sample, body.watermark_text, body.jianying, body.watermark_id)


@app.get("/api/watermarks")
def watermarks_list() -> dict[str, Any]:
    return wm_lib.public_payload()


@app.post("/api/watermarks")
def watermarks_add(body: WatermarkIn) -> dict[str, Any]:
    try:
        return wm_lib.add(body.name, body.kind, body.text, body.image)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "水印没有保存。")) from exc


@app.post("/api/watermarks/select")
def watermarks_select(body: WatermarkSelectIn) -> dict[str, Any]:
    try:
        return wm_lib.select(body.id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "水印没有选定。")) from exc


@app.delete("/api/watermarks/{wid}")
def watermarks_delete(wid: str) -> dict[str, Any]:
    try:
        return wm_lib.delete(wid)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "水印没有删掉。")) from exc


@app.get("/api/projects/{pid}/job")
def project_job(pid: str) -> dict[str, Any]:
    try:
        return job_lib.job_info(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/job")
def project_job_save(pid: str, body: JobIn) -> dict[str, Any]:
    try:
        return job_lib.save_job(pid, body.model_dump(exclude_unset=True))
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "接活信息没有保存。")) from exc


@app.post("/api/projects/{pid}/client-confirm")
def project_client_confirm(pid: str, body: TextIn) -> dict[str, Any]:
    try:
        return job_lib.record_client_confirmation(pid, body.text)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.get("/api/projects/{pid}/quote")
def project_quote(pid: str) -> dict[str, Any]:
    try:
        return job_lib.quote(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/cost-sheet")
def project_cost_sheet(pid: str) -> dict[str, Any]:
    try:
        return job_lib.export_cost_sheet(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "费用清单没有导出。")) from exc


@app.post("/api/projects/{pid}/deliver")
def project_deliver(pid: str) -> dict[str, Any]:
    try:
        return job_lib.mark_delivered(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "没有标记为已交付。")) from exc


@app.post("/api/projects/{pid}/archive")
def project_archive(pid: str, body: ArchiveIn) -> dict[str, Any]:
    try:
        return job_lib.set_archived(pid, body.archived)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc


@app.post("/api/projects/{pid}/duplicate")
def project_duplicate(pid: str) -> dict[str, Any]:
    try:
        return job_lib.duplicate_project(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "作品没有复制成新项目。")) from exc


@app.post("/api/projects/{pid}/package")
def project_package(pid: str) -> dict[str, Any]:
    try:
        return job_lib.export_package(pid)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "交付包没有打成。")) from exc


@app.post("/api/projects/{pid}/jianying-draft")
def jianying_draft(pid: str) -> dict[str, Any]:
    return _run(proj.export_jianying_draft, pid)


@app.post("/api/projects/{pid}/jianying-install")
def jianying_install(pid: str) -> dict[str, Any]:
    return _run(proj.install_jianying_draft, pid)


@app.post("/api/projects/{pid}/review-note")
def review_note(pid: str, body: NoteIn) -> dict[str, Any]:
    return _run(proj.add_review_note, pid, body.time, body.text)


@app.post("/api/projects/{pid}/client-note")
def client_note(pid: str, body: NoteIn) -> dict[str, Any]:
    return _run(proj.record_client_note, pid, body.text)


@app.post("/api/projects/{pid}/remake-notes")
def remake_notes(pid: str) -> dict[str, Any]:
    return _run(proj.remake_noted_shots, pid)


@app.post("/api/projects/{pid}/redraw")
def redraw(pid: str, body: RedrawIn) -> dict[str, Any]:
    return _run(proj.redraw_shot, pid, body.shot_id, body.text)


@app.post("/api/projects/{pid}/recut")
def recut(pid: str) -> dict[str, Any]:
    return _run(proj.recut_after_review, pid)


@app.post("/api/projects/{pid}/cover")
def cover(pid: str, body: CoverIn) -> dict[str, Any]:
    return _run(proj.pick_cover, pid, body.time, body.title)


@app.post("/api/projects/{pid}/deliver")
def deliver(pid: str, body: DeliverIn) -> dict[str, Any]:
    return _run(proj.export_deliverables, pid, body.master, body.stems, body.captions, body.cover)


@app.get("/api/agent/chat")
def agent_chat(project_id: str = "") -> dict[str, Any]:
    return load_chat(project_id or None)


@app.post("/api/agent/chat")
def agent_say(body: ChatIn) -> dict[str, Any]:
    try:
        return handle_message(
            body.text,
            body.project_id or None,
            [item.model_dump() for item in body.attachments],
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "这句话没有处理完，请再试一次。")) from exc


@app.post("/api/agent/stop")
def agent_stop(body: ChatIn) -> dict[str, Any]:
    if not body.project_id:
        raise HTTPException(400, "请先打开一部作品再叫停。")
    return stop_project(body.project_id)


def _request_key(request: Request, header_key: str = "", body_key: str = "") -> str:
    auth = request.headers.get("authorization") or ""
    bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    return (header_key or bearer or body_key or "").strip()


@app.post("/api/agent/message")
def agent_message(
    body: CommandIn,
    request: Request,
    x_agent_key: str = Header(default="", alias="X-Agent-Key"),
) -> dict[str, Any]:
    try:
        return command_say(
            _request_key(request, x_agent_key, body.key),
            body.text,
            body.project_id or body.project,
            [item.model_dump() for item in body.attachments],
        )
    except CommandAuthError as exc:
        raise HTTPException(401, str(exc)) from exc
    except CommandDenied as exc:
        raise HTTPException(403, str(exc)) from exc


@app.get("/api/agent/status")
def agent_status(
    request: Request,
    project: str = "",
    project_id: str = "",
    x_agent_key: str = Header(default="", alias="X-Agent-Key"),
) -> dict[str, Any]:
    if not (project_id or project):
        raise HTTPException(400, "请给出作品名或编号。")
    try:
        return command_status(_request_key(request, x_agent_key), project_id or project)
    except CommandAuthError as exc:
        raise HTTPException(401, str(exc)) from exc
    except CommandDenied as exc:
        raise HTTPException(403, str(exc)) from exc


@app.post("/api/settings/agent-key")
def regenerate_agent_key() -> dict[str, Any]:
    regenerate_account_key(current_account())
    return public_key_info(current_account())


@app.post("/api/settings/cleanup-temp")
def cleanup_temp_files(request: Request) -> dict[str, Any]:
    _require_admin(request)
    return cleanup_temp()


@app.post("/api/settings/stop-service")
def stop_local_service(request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import backup as backup_lib

    backup_lib._spawn_helper("stop", [], delay=1.2)
    return {"scheduled": True, "note": "本机服务即将停止。需要时重新双击 start.bat 或在设置页重启；作品和配置都还在。"}


@app.post("/api/settings/restart-service")
def restart_local_service(request: Request) -> dict[str, Any]:
    _require_admin(request)
    from pipeline import backup as backup_lib

    backup_lib._spawn_helper("restart", [], delay=1.2)
    return {"scheduled": True, "note": "本机服务正在重启，请稍等片刻刷新页面。"}


@app.get("/api/ops")
def ops(project_id: str = "", action: str = "", limit: int = 40, offset: int = 0) -> dict[str, Any]:
    from app.db import count_ops

    items = list_ops(project_id, limit, offset, action)
    return {
        "items": items,
        "total": count_ops(project_id, action),
        "limit": max(1, min(int(limit), 500)),
        "offset": max(0, int(offset)),
    }


@app.get("/api/habits")
def habits() -> list[dict[str, Any]]:
    return list_habits()


@app.post("/api/habits/{habit_id}")
def update_habit(habit_id: int, body: HabitIn) -> dict[str, Any]:
    row = save_habit(habit_id, body.note)
    if not row:
        raise HTTPException(404, "没有这条习惯")
    return row


@app.delete("/api/habits/{habit_id}")
def remove_habit(habit_id: int) -> dict[str, Any]:
    delete_habit(habit_id)
    return {"ok": True}


@app.get("/api/capabilities")
def capabilities() -> dict[str, Any]:
    return scan_capabilities()


@app.get("/api/presets")
def presets_index() -> dict[str, Any]:
    from pipeline.director_presets import public_index

    return public_index()


@app.get("/api/presets/director/{card_id}")
def preset_director(card_id: str) -> dict[str, Any]:
    from pipeline.director_presets import load_director

    try:
        return load_director(card_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(404, user_message(exc, "没有这张导演预设卡片。")) from exc


@app.post("/api/projects/{pid}/director-lock")
def project_director_lock(pid: str, body: DirectorLockIn) -> dict[str, Any]:
    try:
        return proj.set_director_lock(pid, body.model_dump())
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "风格预设没有写上。")) from exc


@app.post("/api/projects/{pid}/apply-director-shot")
def project_apply_director_shot(pid: str, body: DirectorShotIn) -> dict[str, Any]:
    try:
        return ws.apply_director_to_shot(pid, body.shot_id)
    except KeyError as exc:
        raise HTTPException(404, user_message(exc, "作品不存在")) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "导演预设没有润色这一镜。")) from exc


@app.get("/api/templates")
def templates(
    category: str = "",
    topic: str = "",
    kind: str = "",
    ratio: str = "",
    tag: str = "",
    q: str = "",
    page: int = 1,
    page_size: int = 12,
) -> dict[str, Any]:
    from pipeline.style_templates import list_templates

    try:
        return list_templates(
            category=category,
            topic=topic,
            kind=kind,
            ratio=ratio,
            tag=tag,
            q=q,
            page=page,
            page_size=page_size,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "模板库没有打开。")) from exc


@app.get("/api/templates/covers/estimate")
def template_cover_estimate() -> dict[str, Any]:
    from pipeline.style_templates import cover_estimate, is_admin

    if not is_admin():
        raise HTTPException(403, "只有管理员可以生成预览封面")
    return cover_estimate()


@app.post("/api/templates/covers/generate")
def template_cover_generate(body: CoverGenIn) -> dict[str, Any]:
    from pipeline.style_templates import generate_covers

    try:
        return generate_covers(body.confirm, body.limit)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "封面没有生成。")) from exc


@app.get("/api/templates/{template_id}")
def template_detail(template_id: str) -> dict[str, Any]:
    from pipeline.style_templates import get_template

    try:
        return get_template(template_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(404, user_message(exc, "找不到这条模板")) from exc


@app.post("/api/templates/apply")
def template_apply(body: TemplateApplyIn) -> dict[str, Any]:
    from pipeline.style_templates import apply_to_new_project

    try:
        created = apply_to_new_project(
            body.template_id,
            {
                "kind": body.kind,
                "subtype": body.subtype,
                "name": body.name,
                "aspect": body.aspect,
                "duration": body.duration,
                "language": body.language,
                "keep_single_take": body.keep_single_take,
                "keep_template_ratio": body.keep_template_ratio,
            },
        )
        if body.write:
            return _run(proj.write_plan_and_script, created["id"])
        return proj.project_view(created["id"])
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "模板没有套用成功。")) from exc


@app.post("/api/projects/{pid}/apply-template")
def template_apply_shot(pid: str, body: TemplateShotIn) -> dict[str, Any]:
    from pipeline.style_templates import apply_to_shot

    try:
        return apply_to_shot(pid, body.shot_id, body.template_id, body.language)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "这一镜没有套用模板。")) from exc


@app.post("/api/projects/{pid}/restore-shot")
def template_restore_shot(pid: str, body: TemplateShotIn) -> dict[str, Any]:
    from pipeline.style_templates import restore_shot_visual

    try:
        return restore_shot_visual(pid, body.shot_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "上一版没有找回。")) from exc


@app.post("/api/templates/save")
def template_save(body: TemplateSaveIn) -> dict[str, Any]:
    from pipeline.style_templates import save_custom, save_from_builtin, save_from_project

    try:
        if body.project_id:
            return save_from_project(body.project_id, body.titleZh)
        if body.template_id:
            edits = {
                key: value
                for key, value in {
                    "titleZh": body.titleZh,
                    "titleEn": body.titleEn,
                    "promptZh": body.promptZh,
                    "promptEn": body.promptEn,
                    "kind": body.kind,
                    "ratio": body.ratio,
                    "category": body.category,
                    "tagsZh": body.tagsZh,
                    "tagsEn": body.tagsEn,
                }.items()
                if value
            }
            return save_from_builtin(body.template_id, edits)
        return save_custom(body.model_dump())
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "模板没有保存。")) from exc


@app.post("/api/projects/{pid}/import-media")
async def import_media(pid: str, file: UploadFile = File(...)) -> dict[str, Any]:
    from app.paths import RUNTIME

    RUNTIME.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "素材.mp4").suffix or ".mp4"
    dest = RUNTIME / f"import-{pid}{suffix}"
    dest.write_bytes(await file.read())
    try:
        proj.import_existing_media(pid, dest)
        return proj.project_view(pid)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, user_message(exc, "素材没有导入成功。")) from exc


@app.get("/fonts/{name}")
def fonts(name: str):
    from pipeline import fonts as font_lib

    safe = Path(name).name
    for path in font_lib.all_font_files():
        if path.name == safe:
            media = "font/otf" if path.suffix.lower() == ".otf" else "font/ttf"
            return FileResponse(path, media_type=media)
    raise HTTPException(404, "字体不存在")


@app.get("/api/fonts")
def fonts_list() -> dict[str, Any]:
    from pipeline import fonts as font_lib

    return font_lib.register_payload()


@app.get("/media/{path:path}")
def media(path: str):
    target = (ROOT / path).resolve()
    if ROOT not in target.parents and target != ROOT:
        raise HTTPException(403, "不能读取开发目录以外的文件")
    if not target.exists():
        raise HTTPException(404, "文件不存在")
    return FileResponse(target)


if WEB_DIST.exists():
    assets = WEB_DIST / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        target = (WEB_DIST / full_path).resolve()
        if WEB_DIST.resolve() in target.parents and target.is_file():
            return FileResponse(target)
        index = WEB_DIST / "index.html"
        if not index.exists():
            raise HTTPException(404, "前端还没有构建")
        return FileResponse(index)


def main() -> None:
    import uvicorn

    uvicorn.run("app.server:app", host=HOST, port=PORT, reload=False)


if __name__ == "__main__":
    main()
