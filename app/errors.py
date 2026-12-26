from __future__ import annotations

import re

PATH_HINTS = (
    "environment variable is longer than 32767",
    "32767",
    "winerror",
    "the filename or extension is too long",
)


def has_chinese(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def user_message(exc: BaseException | str, fallback: str = "这一步没有完成，请再试一次。") -> str:
    text = str(exc or "").strip()
    if not text:
        return fallback
    low = text.lower()
    if any(hint in low for hint in PATH_HINTS):
        return "本机环境变量过长，画面工具没能启动。请再试一次。"
    if "ffmpeg" in low and ("not found" in low or "不是内部或外部命令" in text or "找不到" in text):
        return "没有找到 FFmpeg，画面没能编码。"
    if "ffprobe" in low and "not found" in low:
        return "没有找到画面探测工具，成片没能检查。"
    if "npx" in low and ("not found" in low or "不是内部或外部命令" in text):
        return "没有找到 HyperFrames 启动命令，画面没能生成。"
    if "hyperframes" in low and ("fail" in low or "error" in low):
        return "HyperFrames 没能做出这个镜头的画面。"
    if "seedream" in low or "出图失败" in text:
        return text[:180] if has_chinese(text) else "火山 Seedream 没能做出这个镜头的图片。"
    if has_chinese(text):
        cleaned = re.sub(r"\s+", " ", text)
        if re.search(r"[A-Za-z]{8,}", cleaned) and ("error" in low or "exception" in low or "traceback" in low or "winerror" in low):
            return fallback
        return cleaned[:180]
    return fallback


def sanitize_visible(text: str | None) -> str:
    value = (text or "").strip()
    if not value:
        return ""
    if has_chinese(value) and "32767" not in value:
        return value
    return user_message(value)
