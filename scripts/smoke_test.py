"""千幕本机接口冒烟测试。

对着正在运行的本机千幕服务，走一遍关键真实接口：登录、作品创建、确认门禁（未确认剧本不能正式生成）、
模型与能力列表、代码动画渲染草稿并加入/移出成片、最后把临时测试作品移入回收站并彻底删除。
不会修改已有作品，也不读取或打印任何密钥。

用法：
  python scripts/smoke_test.py
  python scripts/smoke_test.py --base http://127.0.0.1:8765 --username admin --password ****
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import Any

import httpx

DEFAULT_BASE = "http://127.0.0.1:8765"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="千幕本机接口冒烟测试")
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--username", default="admin")
    parser.add_argument("--password", default="qianmu123")
    parser.add_argument("--with-ace", action="store_true", help="额外验证 ACE-Step 配乐接口（约 20 秒，非必需）")
    args = parser.parse_args(argv)

    failures: list[str] = []
    passed = 0

    def check(name: str, ok: bool, detail: str = "") -> None:
        nonlocal passed
        if ok:
            passed += 1
            print(f"[OK  ] {name}")
        else:
            failures.append(name)
            print(f"[FAIL] {name}" + (f" · {detail[:160]}" if detail else ""))

    client = httpx.Client(base_url=args.base.rstrip("/"), timeout=180, trust_env=False)
    pid = ""
    try:
        r = client.get("/api/health")
        check("服务健康检查", r.status_code == 200 and r.json().get("ok") == "千幕", r.text[:120])

        r = client.post("/api/auth/login", json={"username": args.username, "password": args.password})
        check("管理员登录", r.status_code == 200 and bool(r.json().get("authenticated")), r.text[:120])
        if r.status_code != 200:
            raise SystemExit(1)

        me = client.get("/api/auth/me").json()
        check("登录态与默认密码提醒字段", me.get("authenticated") is True and "password_is_default" in me)

        status = client.get("/api/status")
        ok_status = status.status_code == 200 and isinstance(status.json().get("services"), list)
        check("本机状态与服务状态列表", ok_status, status.text[:120])

        models = client.get("/api/models")
        check("模型管理（管理员可读）", models.status_code == 200 and bool(models.json().get("providers")), models.text[:120])

        defaults = client.get("/api/model-defaults")
        defaults_data = defaults.json() if defaults.status_code == 200 else {}
        check(
            "默认模型设置（全部流程环节）",
            defaults.status_code == 200
            and len(defaults_data.get("stages") or []) == 10
            and all(s.get("options") is not None for s in defaults_data.get("stages") or []),
            defaults.text[:120],
        )

        caps = client.get("/api/workspace/capabilities")
        cap_data = caps.json() if caps.status_code == 200 else {}
        cap_count = len(cap_data.get("items") or [])
        check("能力库列表", caps.status_code == 200 and cap_count >= 100, f"items={cap_count}")

        catalog = client.get("/api/code-animation/catalog")
        engines = catalog.json().get("engines") if catalog.status_code == 200 else None
        check("代码动画四套引擎目录", catalog.status_code == 200 and isinstance(engines, list) and len(engines) == 4)

        # 创建临时冒烟测试作品
        name = f"冒烟测试-{time.strftime('%H%M%S')}"
        created = client.post(
            "/api/projects",
            json={"name": name, "kind": "promo", "subtype": "产品广告", "idea": "接口冒烟测试用临时作品，会自动删除", "duration": 8, "aspect": "16:9"},
        )
        check("创建临时测试作品", created.status_code == 200 and bool(created.json().get("id")), created.text[:120])
        if created.status_code == 200:
            pid = str(created.json()["id"])

        if pid:
            # 确认门禁：未确认剧本不能正式生成
            gate = client.post(f"/api/projects/{pid}/generate")
            check("确认门禁：未确认剧本不能正式生成", gate.status_code == 400, gate.text[:160])

            ws = client.get(f"/api/projects/{pid}/workspace", params={"station": "code"})
            check("读取分工作台数据", ws.status_code == 200 and ws.json().get("project", {}).get("id") == pid, ws.text[:120])

            overrides = client.get(f"/api/projects/{pid}/model-overrides")
            check(
                "作品的本次模型选择可读取",
                overrides.status_code == 200 and isinstance(overrides.json().get("overrides"), dict),
                overrides.text[:120],
            )

            spec = client.post(
                f"/api/projects/{pid}/code-animation/spec",
                json={"engine": "motion-canvas", "params": {"scene": "冒烟测试", "duration": 1, "width": 640, "height": 360, "fps": 12, "palette": "#1f4d3a"}},
            )
            check("保存代码动画方案", spec.status_code == 200 and spec.json().get("engine") == "motion-canvas", spec.text[:120])

            t0 = time.time()
            run = client.post(f"/api/projects/{pid}/code-animation/run", json={"engine": "motion-canvas", "mode": "draft"})
            run_data = run.json() if run.status_code == 200 else {}
            run_ok = run.status_code == 200 and run_data.get("status") == "已出片" and bool(run_data.get("file"))
            check(f"代码动画真实出片（草稿，1 秒）", run_ok, run.text[:200])
            if run_ok:
                account = str(client.get(f"/api/projects/{pid}").json().get("account") or "local")
                media = client.get(f"/media/projects/{account}/{pid}/{run_data['file']}")
                check("代码动画产物可访问", media.status_code == 200 and len(media.content) > 1000, f"HTTP {media.status_code}")
                attach = client.post(f"/api/projects/{pid}/code-animation/attach", json={"engine": "motion-canvas", "enabled": True})
                att_ok = attach.status_code == 200 and len(attach.json().get("film") or []) == 1
                check("代码动画加入成片列表", att_ok, attach.text[:160])
                proj = client.get(f"/api/projects/{pid}").json()
                pay = proj.get("payload") or {}
                check("作品记录包含成片片段", len(pay.get("code_animation_film") or []) == 1)
                detach = client.post(f"/api/projects/{pid}/code-animation/attach", json={"engine": "motion-canvas", "enabled": False})
                check("代码动画移出成片列表", detach.status_code == 200 and len(detach.json().get("film") or []) == 0, detach.text[:160])
                print(f"       代码动画草稿出片耗时 {round(time.time() - t0, 1)} 秒")

            voices = client.get("/api/voices")
            vdata = voices.json() if voices.status_code == 200 else {}
            check("配音音色列表带语种字段", voices.status_code == 200 and all("language" in item for item in (vdata.get("items") or [])), voices.text[:120])

            if args.with_ace:
                t1 = time.time()
                ace = client.post(f"/api/projects/{pid}/bgm/generate", json={"mood": "calm", "engine": "ace-step"})
                ace_ok = ace.status_code == 200 and bool((ace.json().get("bgm_generated") or {}).get("file"))
                check("ACE-Step 原模型配乐生成（10 秒）", ace_ok, ace.text[:200])
                if ace_ok:
                    print(f"       ACE-Step 生成耗时 {round(time.time() - t1, 1)} 秒")

            # 清理临时作品：先移入回收站，再彻底删除
            trash = client.post(f"/api/projects/{pid}/trash")
            check("临时作品移入回收站", trash.status_code == 200, trash.text[:120])
            purge = client.delete(f"/api/trash/{pid}")
            check("临时作品彻底删除", purge.status_code == 200, purge.text[:120])
            gone = client.get(f"/api/projects/{pid}")
            check("临时作品已不存在", gone.status_code == 404)
            pid = ""
    except SystemExit:
        pass
    except Exception as exc:  # noqa: BLE001
        failures.append("冒烟测试异常中止")
        print(f"[FAIL] 冒烟测试异常中止 · {str(exc)[:200]}")
    finally:
        if pid:
            try:
                client.post(f"/api/projects/{pid}/trash")
                client.delete(f"/api/trash/{pid}")
            except Exception:  # noqa: BLE001
                pass
        client.close()

    print()
    if failures:
        print(f"冒烟测试未通过：{len(failures)} 项失败（通过 {passed} 项）：" + "、".join(failures))
        return 1
    print(f"冒烟测试全部通过：{passed} 项。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
