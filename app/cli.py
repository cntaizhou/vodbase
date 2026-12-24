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

    args = parser.parse_args(argv)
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
