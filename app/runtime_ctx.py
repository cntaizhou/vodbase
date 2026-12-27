from __future__ import annotations

from contextvars import ContextVar, Token

ACCOUNT: ContextVar[str] = ContextVar("qianmu_account", default="local")
SOURCE: ContextVar[str] = ContextVar("qianmu_source", default="对话")
PROJECT: ContextVar[str] = ContextVar("qianmu_project", default="")


def current_account() -> str:
    value = (ACCOUNT.get() or "local").strip()
    return value or "local"


def current_source() -> str:
    value = (SOURCE.get() or "对话").strip()
    return value or "对话"


def bind_call(account: str, source: str) -> tuple[Token[str], Token[str]]:
    return ACCOUNT.set(account or "local"), SOURCE.set(source or "对话")


def reset_call(tokens: tuple[Token[str], Token[str]]) -> None:
    ACCOUNT.reset(tokens[0])
    SOURCE.reset(tokens[1])


def current_project() -> str:
    return (PROJECT.get() or "").strip()


def bind_project(project_id: str):
    return PROJECT.set(str(project_id or "").strip())


def reset_project(token) -> None:
    PROJECT.reset(token)
