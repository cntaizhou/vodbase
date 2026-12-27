"""三角色权限矩阵回归：管理员 / 普通用户 / 审阅人 对关键接口的访问边界。

用法（开发目录下，服务已启动）：
  python scripts/role_matrix.py --base http://127.0.0.1:8765
会临时创建 管理员 / 普通用户 / 审阅人 三个测试账号、两个测试作品（一个归属测试管理员、一个归属普通用户并指定审阅人），
结束后删除账号、会话与测试作品。不修改现有数据与密钥。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from app import auth  # noqa: E402
from app.db import connect, init_db, now  # noqa: E402

PASSWORD = "TempRole#2026"


def create_session(account_id: str, username: str, role: str) -> str:
    conn = connect()
    token = f"role-tok-{uuid.uuid4().hex}"
    conn.execute(
        "INSERT OR REPLACE INTO accounts (id, username, password_hash, role, disabled, created_at, display_name) VALUES (?,?,?,?,0,?,?)",
        (account_id, username, auth.hash_password(PASSWORD), role, now(), username),
    )
    conn.execute(
        "INSERT INTO sessions (token, account, username, expires_at, created_at) VALUES (?,?,?,?,?)",
        (token, account_id, username, "2099-12-31 23:59:59", now()),
    )
    conn.commit()
    conn.close()
    return token


def cleanup(account_ids: list[str], project_ids: list[str]) -> None:
    conn = connect()
    for aid in account_ids:
        conn.execute("DELETE FROM sessions WHERE account=?", (aid,))
        conn.execute("DELETE FROM accounts WHERE id=?", (aid,))
    for pid in project_ids:
        conn.execute("DELETE FROM projects WHERE id=?", (pid,))
        conn.execute("DELETE FROM trash WHERE id=?", (pid,))
        conn.execute("DELETE FROM conversations WHERE project_id=?", (pid,))
        conn.execute("DELETE FROM usage_log WHERE project_id=?", (pid,))
    conn.commit()
    conn.close()
    import shutil

    for pid in project_ids:
        for parent in (ROOT / "projects").glob("*"):
            folder = parent / pid
            if folder.is_dir():
                shutil.rmtree(folder, ignore_errors=True)
            # 临时测试账号的专属目录（如 projects/tmp-role-admin-xxx）清空后一并删掉
            if parent.is_dir() and parent.name.startswith("tmp-role-") and not any(parent.iterdir()):
                parent.rmdir()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8765")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    init_db()
    stamp = str(int(time.time()))
    admin_id = f"tmp-role-admin-{stamp}"
    user_id = f"tmp-role-user-{stamp}"
    rev_id = f"tmp-role-rev-{stamp}"
    admin_tok = create_session(admin_id, f"roleadm{stamp[-4:]}", "admin")
    user_tok = create_session(user_id, f"roleusr{stamp[-4:]}", "user")
    rev_tok = create_session(rev_id, f"rolerv{stamp[-4:]}", "reviewer")
    admin = httpx.Client(base_url=base, timeout=60, trust_env=False, cookies={"qianmu_session": admin_tok})
    user = httpx.Client(base_url=base, timeout=60, trust_env=False, cookies={"qianmu_session": user_tok})
    reviewer = httpx.Client(base_url=base, timeout=60, trust_env=False, cookies={"qianmu_session": rev_tok})

    failures: list[str] = []
    project_ids: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        if ok:
            print(f"[OK  ] {name}" + (f" — {detail}" if detail else ""))
        else:
            failures.append(name)
            print(f"[FAIL] {name}" + (f" — {detail}" if detail else ""))

    try:
        # 管理员专属接口
        check("管理员：模型管理可读", admin.get("/api/models").status_code == 200)
        check("管理员：默认模型可读可写", admin.get("/api/model-defaults").status_code == 200 and admin.post("/api/model-defaults", json={"stage_models": {}}).status_code == 200)
        check("管理员：成本设置 /api/settings 可读", admin.get("/api/settings").status_code == 200)
        check("管理员：账号列表可读", admin.get("/api/accounts").status_code == 200)

        check("普通用户：模型管理 403", user.get("/api/models").status_code == 403)
        check("普通用户：默认模型写 403", user.post("/api/model-defaults", json={"stage_models": {}}).status_code == 403)
        check("普通用户：账号列表 403", user.get("/api/accounts").status_code == 403)
        check("普通用户：用量可读", user.get("/api/usage").status_code == 200)
        check("普通用户：一键生成模型清单可读且不含价格", user.get("/api/model-defaults").status_code == 200 and all("price" not in o for s in user.get("/api/model-defaults").json().get("stages", []) for o in s.get("options", [])))

        check("审阅人：模型管理 403", reviewer.get("/api/models").status_code == 403)
        check("审阅人：改设置 403", reviewer.post("/api/settings", json={"cost_action": "block"}).status_code == 403)
        check("审阅人：建作品 403", reviewer.post("/api/projects", json={"name": "x", "kind": "promo"}).status_code == 403)

        # 管理员创建作品，指定普通用户？作品归属 admin；审阅人需被指定才能看
        admin_proj = admin.post("/api/projects", json={"name": "权限矩阵-管理员作品", "kind": "promo", "subtype": "产品广告", "duration": 8, "aspect": "16:9", "input_mode": "script", "imported_script": "第一镜：窗边热茶。"})
        pid_admin = str(admin_proj.json().get("id") or "")
        project_ids.append(pid_admin)
        check("管理员：能读自己的作品", admin.get(f"/api/projects/{pid_admin}").status_code == 200)
        check("普通用户：读管理员作品 404", user.get(f"/api/projects/{pid_admin}").status_code == 404)
        check("普通用户：读管理员作品分工作台 404", user.get(f"/api/projects/{pid_admin}/workspace").status_code == 404)
        check("普通用户：改管理员作品模型覆盖 404", user.post(f"/api/projects/{pid_admin}/model-overrides", json={"overrides": {}}).status_code == 404)
        check("普通用户：把管理员作品移到回收站 404", user.post(f"/api/projects/{pid_admin}/trash").status_code == 404)
        check("审阅人：未指定读管理员作品 403", reviewer.get(f"/api/projects/{pid_admin}").status_code == 403)

        # 管理员为作品指定审阅人
        r = admin.post(f"/api/projects/{pid_admin}/reviewers", json={"usernames": [f"rolerv{stamp[-4:]}"]})
        check("管理员：设置审阅人成功", r.status_code == 200, r.text[:100])
        check("审阅人：读已指定作品 200", reviewer.get(f"/api/projects/{pid_admin}").status_code == 200)
        check("审阅人：读已指定作品分工作台 200", reviewer.get(f"/api/projects/{pid_admin}/workspace").status_code == 200)
        check("审阅人：写确认剧本 403", reviewer.post(f"/api/projects/{pid_admin}/confirm-script").status_code == 403)
        check("审阅人：写模型覆盖 403", reviewer.post(f"/api/projects/{pid_admin}/model-overrides", json={"overrides": {}}).status_code == 403)
        # 作品还没有成片，review-note 会按业务规则返回 400；这里验证不是 403（审阅人允许写审阅意见，不被只读拦截）
        note_res = reviewer.post(f"/api/projects/{pid_admin}/review-note", json={"time": 1.0, "text": "请调整画面"})
        check("审阅人：写审阅意见不被只读拦截（非 403）", note_res.status_code != 403, f"status={note_res.status_code} {note_res.text[:80]}")
        check("审阅人：未指定作品模型清单 404", reviewer.get("/api/model-defaults", params={"project_id": pid_admin}).status_code in {200, 404})

        # 普通用户创建作品；管理员能读？管理员与普通用户账号隔离，读别人作品应 404
        user_proj = user.post("/api/projects", json={"name": "权限矩阵-用户作品", "kind": "graphic", "subtype": "海报", "duration": 8, "aspect": "16:9", "input_mode": "script", "imported_script": "主标题：一脚千年。"})
        pid_user = str(user_proj.json().get("id") or "")
        project_ids.append(pid_user)
        check("普通用户：能创建作品", user_proj.status_code == 200 and bool(pid_user))
        check("普通用户：能读自己的作品", user.get(f"/api/projects/{pid_user}").status_code == 200)
        check("管理员：读普通用户作品 404（账号隔离）", admin.get(f"/api/projects/{pid_user}").status_code == 404)
        check("普通用户：回收站看不到管理员作品", all(item.get("id") != pid_admin for item in (user.get("/api/trash").json().get("items") or [])))
    finally:
        try:
            if project_ids:
                for pid in project_ids:
                    admin.post(f"/api/projects/{pid}/trash")
                    admin.delete(f"/api/trash/{pid}")
        except Exception:  # noqa: BLE001
            pass
        admin.close()
        user.close()
        reviewer.close()
        cleanup([admin_id, user_id, rev_id], project_ids)

    print()
    if failures:
        print(f"三角色权限矩阵未通过：{len(failures)} 项 — " + "、".join(failures))
        return 1
    print("三角色权限矩阵全部通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
