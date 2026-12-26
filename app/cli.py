from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from app.agent_keys import ensure_account_key
from app.db import init_db
from app.disk import cleanup_temp
from app.paths import ensure_dirs
from pipeline.command import CommandAuthError, command_say, command_status


def _print(data: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _local_key() -> str:
    item = ensure_account_key("local")
    return str(item.get("key") or "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vodbase", description="千幕命令行")
    sub = parser.add_subparsers(dest="cmd")
    agent = sub.add_parser("agent", help="指挥接口")
    agent_sub = agent.add_subparsers(dest="agent_cmd")

    say = agent_sub.add_parser("say", help="把一句话交给陈景天")
    say.add_argument("text")
    say.add_argument("--project", default="", help="作品名或编号")
    say.add_argument("--key", default="", help="访问密钥。不填则读取本机密钥文件")

    status = agent_sub.add_parser("status", help="查看作品进度")
    status.add_argument("project")
    status.add_argument("--key", default="", help="访问密钥。不填则读取本机密钥文件")

    cleanup = agent_sub.add_parser("cleanup", help="清理临时文件和缓存")
    cleanup.add_argument("--key", default="", help="访问密钥。不填则读取本机密钥文件")

    run = sub.add_parser("run", help="按阶段运行作品，和网页向导走同一个调度器")
    run.add_argument("project", help="作品名或作品编号")
    run.add_argument("--from", dest="from_stage", default="开始", help="从哪个阶段开始，例如 分镜")
    run.add_argument("--to", dest="to_stage", default="导出", help="到哪个阶段结束，例如 导出")

    backup = sub.add_parser("backup", help="本机备份与恢复")
    backup_sub = backup.add_subparsers(dest="backup_cmd")
    backup_sub.add_parser("list", help="列出备份文件")
    create_backup = backup_sub.add_parser("create", help="一键备份作品和配置（先关闭相关服务）")
    create_backup.add_argument("--note", default="", help="备份备注")
    create_backup.add_argument("--no-restart", action="store_true", help="备份后不自动重启服务")
    restore_backup = backup_sub.add_parser("restore", help="从备份恢复（先关闭相关服务）")
    restore_backup.add_argument("name", help="备份文件名或编号")
    restore_backup.add_argument("--no-restart", action="store_true", help="恢复后不自动重启服务")

    postiz = sub.add_parser("postiz", help="海外发布 Postiz 本机服务")
    postiz_sub = postiz.add_subparsers(dest="postiz_cmd")
    postiz_sub.add_parser("status", help="查看 Postiz 状态")
    postiz_sub.add_parser("install", help="拉取镜像并安装启动 Postiz")
    postiz_sub.add_parser("up", help="启动 Postiz")
    postiz_sub.add_parser("down", help="停止 Postiz")
    postiz_sub.add_parser("test", help="测试 Postiz API 连接")

    args = parser.parse_args(argv)
    if args.cmd == "run":
        ensure_dirs()
        init_db()
        from pipeline.command import normalize_stage, run_project

        try:
            normalize_stage(args.from_stage)
            normalize_stage(args.to_stage)
        except Exception as exc:  # noqa: BLE001
            _print({"ok": False, "error": str(exc), "reply": str(exc), "handled": "已拒绝"})
            return 1
        _print(run_project(args.project, args.from_stage, args.to_stage))
        return 0
    if args.cmd == "backup":
        ensure_dirs()
        init_db()
        from pipeline import backup as backup_lib

        if args.backup_cmd == "list" or not args.backup_cmd:
            _print({"backups": backup_lib.list_backups()})
            return 0
        if args.backup_cmd == "create":
            _print(backup_lib.create_backup(note=args.note, restart=not args.no_restart))
            return 0
        if args.backup_cmd == "restore":
            _print(backup_lib.restore_backup(args.name, restart=not args.no_restart))
            return 0
    if args.cmd == "postiz":
        ensure_dirs()
        init_db()
        from pipeline import postiz as postiz_lib

        try:
            if args.postiz_cmd == "install":
                _print(postiz_lib.install_postiz(auto_start=True))
            elif args.postiz_cmd == "up":
                _print(postiz_lib.up_postiz())
            elif args.postiz_cmd == "down":
                _print(postiz_lib.down_postiz())
            elif args.postiz_cmd == "test":
                _print(postiz_lib.test_connection())
            else:
                _print({"status": postiz_lib.status(), "config": postiz_lib.public_config(), "install": postiz_lib.install_state()})
            return 0
        except Exception as exc:  # noqa: BLE001
            _print({"ok": False, "error": str(exc)})
            return 1
    if args.cmd != "agent" or not args.agent_cmd:
        parser.print_help()
        return 2
    ensure_dirs()
    init_db()
    try:
        key = (getattr(args, "key", "") or "").strip() or _local_key()
        if args.agent_cmd == "say":
            _print(command_say(key, args.text, args.project))
            return 0
        if args.agent_cmd == "status":
            _print(command_status(key, args.project))
            return 0
        if args.agent_cmd == "cleanup":
            from pipeline.command import require_account

            require_account(key)
            _print(cleanup_temp())
            return 0
    except CommandAuthError as exc:
        _print({"ok": False, "error": str(exc), "reply": str(exc), "handled": "已拒绝"})
        return 1
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
