from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx

from app.paths import ROOT, RUNTIME
from app.toolpath import which_tool
from pipeline.assemble import media_duration, silence_wav

GPT_ROOT = ROOT / "vendor" / "gpt-sovits"
VOICE_DIR = ROOT / "library" / "voices"
API_HOST = "127.0.0.1"
API_PORT = 9880
NO_VOICE = "现在没有可用音色。请先放入一段参考人声，系统才能试听和正式配音。没有配音，不能假装已经配好。"
NO_ENGINE = "本机配音还没有准备好。请先完成本机配音环境，再试听。没有配音，不能假装已经配好。"


def gpt_python() -> Path | None:
    candidates = [
        RUNTIME / "gpt-sovits-venv" / "Scripts" / "python.exe",
        RUNTIME / "python311" / "python.exe",
        GPT_ROOT / "runtime" / "python.exe",
    ]
    for item in candidates:
        if item.exists():
            return item
    return None


def gpt_ready() -> dict[str, Any]:
    python = gpt_python()
    api = GPT_ROOT / "api_v2.py"
    weights = _find_weights()
    voice = find_voice()
    return {
        "python": str(python) if python else "",
        "api": api.exists(),
        "weights": bool(weights),
        "voice": bool(voice),
        "ready": bool(python and api.exists() and weights and voice),
        "reason": _reason(python, api.exists(), bool(weights), bool(voice)),
    }


def _reason(python: Path | None, api: bool, weights: bool, voice: bool) -> str:
    if not python or not api:
        return NO_ENGINE
    if not weights:
        return "本机配音模型还没有放到开发目录，现在不能配音。"
    if not voice:
        return NO_VOICE
    return ""


def _find_weights() -> dict[str, Path] | None:
    pretrained = GPT_ROOT / "GPT_SoVITS" / "pretrained_models"
    if not pretrained.exists():
        return None
    gpt = next(pretrained.rglob("s1*.ckpt"), None) or next(pretrained.rglob("*.ckpt"), None)
    sovits = next(pretrained.rglob("s2G*.pth"), None) or next(pretrained.rglob("s2*.pth"), None)
    if gpt and sovits:
        return {"gpt": gpt, "sovits": sovits}
    return None


LANG_CODES = ("zh", "en", "ja", "ko", "yue")
LANG_NAMES = {"zh": "中文", "en": "英语", "ja": "日语", "ko": "韩语", "yue": "粤语"}


def detect_language(text: str, fallback: str = "zh") -> str:
    """按参考人声原文判断语种：假名 → 日语、谚文 → 韩语、汉字 → 中文、拉丁字母 → 英语。"""
    value = str(text or "")
    if any("\u3040" <= ch <= "\u30ff" for ch in value):
        return "ja"
    if any("\uac00" <= ch <= "\ud7af" for ch in value):
        return "ko"
    if any("\u4e00" <= ch <= "\u9fff" for ch in value):
        return "zh"
    if any(ch.isascii() and ch.isalpha() for ch in value):
        return "en"
    return fallback if fallback in LANG_CODES else "zh"


def _read_sidecar_meta(wav: Path) -> dict[str, str]:
    """读取参考人声旁边的元数据（同名 .json 或 .txt）；兼容旧的 default.json。"""
    prompt = ""
    name = ""
    language = ""
    sidecar_json = wav.with_suffix(".json")
    if sidecar_json.exists():
        try:
            data = json.loads(sidecar_json.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                prompt = str(data.get("prompt_text") or "").strip()
                name = str(data.get("name") or "").strip()
                language = str(data.get("language") or "").strip()
        except Exception:  # noqa: BLE001
            pass
    if not prompt:
        sidecar_txt = wav.with_suffix(".txt")
        if sidecar_txt.exists():
            prompt = sidecar_txt.read_text(encoding="utf-8").strip()
    if language not in LANG_CODES:
        language = detect_language(prompt) if prompt else "zh"
    return {"prompt_text": prompt, "name": name, "language": language}


def list_voices() -> list[dict[str, str]]:
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    result: list[dict[str, str]] = []
    seen: set[str] = set()
    meta = VOICE_DIR / "default.json"
    if meta.exists():
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            data = {}
        wav = Path(str(data.get("wav") or ""))
        if not wav.is_absolute():
            wav = VOICE_DIR / wav
        prompt = str(data.get("prompt_text") or "").strip()
        language = str(data.get("language") or "").strip()
        if language not in LANG_CODES:
            language = detect_language(prompt) if prompt else "zh"
        if wav.exists() and wav.stat().st_size > 1000 and prompt:
            result.append(
                {
                    "wav": str(wav.resolve()),
                    "prompt_text": prompt,
                    "name": str(data.get("name") or "默认音色"),
                    "language": language,
                    "default": "1",
                }
            )
            seen.add(str(wav.resolve()))
    for wav in sorted(VOICE_DIR.glob("*.wav")) + sorted(VOICE_DIR.glob("*.mp3")):
        resolved = str(wav.resolve())
        if resolved in seen or wav.stat().st_size <= 1000:
            continue
        info = _read_sidecar_meta(wav)
        prompt = info["prompt_text"]
        if not prompt:
            continue
        result.append(
            {
                "wav": resolved,
                "prompt_text": prompt,
                "name": info["name"] or wav.stem,
                "language": info["language"],
            }
        )
        seen.add(resolved)
    return result


def find_voice(name: str = "", lang: str = "") -> dict[str, str] | None:
    """找参考音色：指定名称时优先用指定音色；否则优先挑与目标语种一致的音色，再退回默认。"""
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    voices = list_voices()
    if not voices:
        return None
    if name:
        picked = next((item for item in voices if str(item.get("name") or "") == name), None)
        if picked:
            return picked
    target = str(lang or "").strip()
    if target:
        same = next((item for item in voices if str(item.get("language") or "") == target), None)
        if same:
            return same
    default_picked = next((item for item in voices if item.get("default") == "1"), None)
    return default_picked or voices[0]

def save_voice(wav: Path, prompt_text: str, name: str = "默认音色", language: str = "") -> None:
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    dest = VOICE_DIR / "default.wav"
    dest.write_bytes(wav.read_bytes())
    lang = language if language in LANG_CODES else detect_language(prompt_text)
    (VOICE_DIR / "default.json").write_text(
        json.dumps({"wav": dest.name, "prompt_text": prompt_text, "name": name, "language": lang}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def add_voice(name: str, prompt_text: str, data: str, language: str = "") -> dict[str, Any]:
    """保存一段参考人声和对应原文，供本机 GPT-SoVITS 试听和正式配音使用。

    language 是这段参考人声（prompt_text）的语种，留空时按原文自动判断；配音时会按目标语种优先选同语种音色。
    """
    import base64
    import re as _re

    display = str(name or "").strip() or "我的音色"
    prompt = str(prompt_text or "").strip()
    if not prompt:
        raise RuntimeError("请填写这段参考人声里说的原文，否则不能用来配音。")
    lang = str(language or "").strip()
    if lang and lang not in LANG_CODES:
        raise RuntimeError("参考人声语种只能是中文、英语、日语、韩语或粤语")
    if not lang:
        lang = detect_language(prompt)
    raw = str(data or "").strip()
    if not raw:
        raise RuntimeError("请先选择参考人声文件")
    suffix = ".wav"
    if "," in raw and raw.lower().startswith("data:"):
        header, raw = raw.split(",", 1)
        if "mpeg" in header.lower() or "mp3" in header.lower():
            suffix = ".mp3"
    try:
        content = base64.b64decode(raw)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("参考人声数据读不出来") from exc
    if len(content) < 1000:
        raise RuntimeError("参考人声太短或内容不完整")
    safe = _re.sub(r"[^\w\u4e00-\u9fff\-]+", "_", display).strip("_") or "voice"
    if safe == "default":
        safe = "default_voice"
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    dest = VOICE_DIR / f"{safe}{suffix}"
    for old in VOICE_DIR.glob(f"{safe}.*"):
        if old.suffix.lower() in {".wav", ".mp3", ".txt", ".json"}:
            old.unlink()
    dest.write_bytes(content)
    dest.with_suffix(".txt").write_text(prompt, encoding="utf-8")
    dest.with_suffix(".json").write_text(
        json.dumps({"prompt_text": prompt, "language": lang, "name": display}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {"name": dest.stem, "file": dest.name, "wav": str(dest.resolve()), "prompt_text": prompt, "language": lang}


def delete_voice(name: str) -> list[dict[str, str]]:
    target = str(name or "").strip()
    if not target:
        raise RuntimeError("没有指定要删的音色")
    voices = list_voices()
    default_names = set()
    meta = VOICE_DIR / "default.json"
    if meta.exists():
        try:
            default_names.add(str(json.loads(meta.read_text(encoding="utf-8")).get("name") or "默认音色"))
        except Exception:  # noqa: BLE001
            default_names.add("默认音色")
    matched = next((item for item in voices if item.get("name") == target), None)
    if not matched:
        raise RuntimeError("找不到这个音色")
    if target in default_names:
        raise RuntimeError("默认音色不能删除，可以上传新音色并改用新音色。")
    wav = Path(matched["wav"])
    if wav.exists():
        wav.unlink()
    sidecar = wav.with_suffix(".txt")
    if sidecar.exists():
        sidecar.unlink()
    sidecar_json = wav.with_suffix(".json")
    if sidecar_json.exists() and sidecar_json.name != "default.json":
        sidecar_json.unlink()
    return list_voices()


def _api_alive() -> bool:
    try:
        response = httpx.get(f"http://{API_HOST}:{API_PORT}/docs", timeout=2.0, trust_env=False)
        return response.status_code < 500
    except Exception:
        return False


def ensure_api() -> None:
    status = gpt_ready()
    if not status["python"] or not status["api"] or not status["weights"]:
        raise RuntimeError(status["reason"] or NO_ENGINE)
    if _api_alive():
        return
    python = gpt_python()
    assert python
    log = RUNTIME / "gpt-sovits-api.log"
    RUNTIME.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    subprocess.Popen(
        [str(python), "api_v2.py", "-a", API_HOST, "-p", str(API_PORT), "-c", "GPT_SoVITS/configs/tts_infer.yaml"],
        cwd=str(GPT_ROOT),
        env=env,
        stdout=log.open("a", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )
    for _ in range(90):
        if _api_alive():
            return
        time.sleep(2)
    raise RuntimeError("本机配音服务没有启动成功。请查看运行记录后再试。")


def tts_langs() -> set[str]:
    """按本机 GPT-SoVITS venv 里实际有的多语言前端决定能配音的语言。"""
    langs = {"zh", "en"}
    venv = gpt_python()
    if not venv:
        return langs
    site = venv.parent.parent / "Lib" / "site-packages"
    if not site.is_dir():
        site = venv.parent.parent / "lib"
    try:
        names = {sub.name.lower() for sub in site.iterdir()} if site.is_dir() else set()
        for sub in list(site.glob("python*/site-packages")):
            names |= {item.name.lower() for item in sub.iterdir()}
    except Exception:  # noqa: BLE001
        names = set()
    if "ko_pron" in names or "g2pk" in names:
        langs.add("ko")
    if "tojyutping" in names:
        langs.add("yue")
    if "pyopenjtalk" in names:
        langs.add("ja")
    return langs


# 兼容旧引用：当前可用的配音语言集合
TTS_LANGS = {"zh", "en"}


def _synthesize_local(text: str, dest: Path, voice_name: str = "", text_lang: str = "zh") -> dict[str, Any]:
    available = tts_langs()
    lang = text_lang if text_lang in available else "zh"
    if text_lang and text_lang not in available and text_lang != "zh":
        raise RuntimeError(
            f"本机配音暂不支持 {text_lang} 语音合成（当前支持：{'、'.join(sorted(available))}）。可以先生成该语言的翻译字幕。"
        )
    voice = find_voice(voice_name, lang=lang)
    if not voice:
        raise RuntimeError(NO_VOICE)
    ensure_api()
    dest.parent.mkdir(parents=True, exist_ok=True)
    prompt_lang = str(voice.get("language") or "zh")
    if prompt_lang not in LANG_CODES:
        prompt_lang = detect_language(str(voice.get("prompt_text") or ""))
    body = {
        "text": text,
        "text_lang": lang,
        "ref_audio_path": voice["wav"],
        "prompt_text": voice["prompt_text"],
        "prompt_lang": prompt_lang,
        "text_split_method": "cut5",
        "batch_size": 1,
        "media_type": "wav",
        "streaming_mode": False,
    }
    response = httpx.post(f"http://{API_HOST}:{API_PORT}/tts", json=body, timeout=180.0, trust_env=False)
    if response.status_code != 200 or not response.content or response.headers.get("content-type", "").startswith("application/json"):
        detail = ""
        try:
            detail = str(response.json())
        except Exception:
            detail = response.text[:180]
        raise RuntimeError(f"这一句没有配出来。{detail}".strip())
    dest.write_bytes(response.content)
    if dest.stat().st_size < 500:
        raise RuntimeError("配音文件是空的，没有假装已经配音。")
    return {
        "path": str(dest),
        "seconds": media_duration(dest),
        "voice": voice["name"],
        "voice_language": prompt_lang,
        "engine": "GPT-SoVITS",
    }


def _synthesize_external_fallback(text: str, dest: Path, project_id: str = "", stage: str = "配音回落") -> dict[str, Any]:
    from pipeline import tts as tts_lib

    result = tts_lib.synthesize_external(text, dest, project_id=project_id, stage=stage)
    out = {
        "path": str(dest),
        "seconds": media_duration(dest),
        "voice": str(tts_lib.DEFAULT_VOICE_TYPE),
        "voice_language": "zh",
        "engine": "外部语音合成（" + str(result.get("model") or result.get("provider") or "") + "）",
        "external": True,
    }
    return out


def synthesize(text: str, dest: Path, voice_name: str = "", text_lang: str = "zh", project_id: str = "") -> dict[str, Any]:
    """本机 GPT-SoVITS 优先；本机未就绪或合成失败且预设了外部语音模型时，回落外部 TTS 并记用量。"""
    local_error = ""
    try:
        return _synthesize_local(text, dest, voice_name, text_lang)
    except Exception as exc:  # noqa: BLE001
        local_error = str(exc)
    from pipeline import tts as tts_lib

    if text_lang not in {"zh"} and text_lang:
        raise RuntimeError(local_error)
    if not tts_lib.configured_external_model(project_id):
        raise RuntimeError(local_error)
    try:
        return _synthesize_external_fallback(text, dest, project_id=project_id, stage="配音回落")
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"{local_error}；外部语音合成也没有成功：{str(exc)[:160]}") from exc


def preview_line(text: str, dest: Path, voice_name: str = "", project_id: str = "") -> dict[str, Any]:
    line = (text or "").strip() or "这是一段试听。"
    status = gpt_ready()
    if status["ready"]:
        return synthesize(line, dest, voice_name, project_id=project_id)
    from pipeline import tts as tts_lib

    if tts_lib.configured_external_model(project_id):
        return _synthesize_external_fallback(line, dest, project_id=project_id, stage="试听回落")
    raise RuntimeError(status["reason"] or NO_VOICE)


def _ffmpeg() -> str:
    return which_tool("ffmpeg") or "ffmpeg"


def _shot_seconds(shot: dict[str, Any]) -> float:
    return max(0.4, float(shot.get("duration") or 2.4))


def _atempo_filter(speed: float) -> str:
    remain = max(0.5, float(speed))
    parts: list[str] = []
    while remain > 2.0 + 1e-6:
        parts.append("atempo=2.0")
        remain /= 2.0
    parts.append(f"atempo={remain:.5f}")
    return ",".join(parts)


def _fit_speech_to_limit(src: Path, dest: Path, limit: float) -> Path:
    seconds = media_duration(src)
    if seconds <= limit + 0.02 or limit <= 0.2:
        return src
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [_ffmpeg(), "-y", "-i", str(src), "-filter:a", _atempo_filter(seconds / limit), str(dest)],
        check=True,
        capture_output=True,
    )
    return dest


def _exact_silence(dest: Path, seconds: float, sample_rate: int = 32000) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            _ffmpeg(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r={sample_rate}:cl=mono",
            "-t",
            f"{max(0.04, seconds):.3f}",
            "-c:a",
            "pcm_s16le",
            str(dest),
        ],
        check=True,
        capture_output=True,
    )


def _fit_mix_duration(src: Path, dest: Path, seconds: float, sample_rate: int = 32000) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            _ffmpeg(),
            "-y",
            "-i",
            str(src),
            "-af",
            f"apad=whole_dur={seconds:.3f}",
            "-t",
            f"{seconds:.3f}",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-c:a",
            "pcm_s16le",
            str(dest),
        ],
        check=True,
        capture_output=True,
    )


def mix_voice_timeline(shots: list[dict[str, Any]], folder: Path, spoken_wavs: dict[str, Path]) -> Path:
    """把对白放到确认稿镜头起点。画面时长不跟着配音拉长。

    一句比对白镜头长时，先接到后面的空白镜头。只有会撞上下一句对白、或超出全片时，才加快语速，不截掉字。
    """
    voice_dir = folder / "配音"
    voice_dir.mkdir(parents=True, exist_ok=True)
    starts: list[float] = []
    cursor = 0.0
    for shot in shots:
        starts.append(cursor)
        cursor += _shot_seconds(shot)
    total = cursor
    spoken_indexes = [index for index, shot in enumerate(shots) if str(shot.get("id") or "") in spoken_wavs]
    events: list[tuple[float, Path]] = []
    for pos, index in enumerate(spoken_indexes):
        shot_id = str(shots[index].get("id") or "")
        src = spoken_wavs[shot_id]
        start = starts[index]
        limit_end = starts[spoken_indexes[pos + 1]] if pos + 1 < len(spoken_indexes) else total
        fitted = _fit_speech_to_limit(src, voice_dir / f"{shot_id}-fit.wav", max(0.2, limit_end - start))
        events.append((start, fitted))
    bed = voice_dir / "旁白-底.wav"
    _exact_silence(bed, total)
    mixed = voice_dir / "旁白.wav"
    if not events:
        _fit_mix_duration(bed, mixed, total)
        return mixed
    raw = voice_dir / "旁白-raw.wav"
    command = [_ffmpeg(), "-y", "-i", str(bed)]
    filters: list[str] = []
    labels = ["[0:a]"]
    for offset, (start, wav) in enumerate(events, start=1):
        command.extend(["-i", str(wav)])
        delay_ms = max(0, int(round(start * 1000)))
        filters.append(f"[{offset}:a]adelay={delay_ms}:all=1[d{offset}]")
        labels.append(f"[d{offset}]")
    filters.append(
        "".join(labels) + f"amix=inputs={1 + len(events)}:duration=first:dropout_transition=0:normalize=0[out]"
    )
    command.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[out]",
            "-ac",
            "1",
            "-ar",
            "32000",
            "-c:a",
            "pcm_s16le",
            str(raw),
        ]
    )
    subprocess.run(command, check=True, capture_output=True)
    _fit_mix_duration(raw, mixed, total)
    return mixed


def remix_existing_voice(shots: list[dict[str, Any]], folder: Path) -> dict[str, Any]:
    voice_dir = folder / "配音"
    spoken_wavs: dict[str, Path] = {}
    files = []
    for shot in shots:
        shot_id = str(shot.get("id") or "S00")
        spoken = str(shot.get("dialogue") or shot.get("screen_caption") or "").strip()
        dest = voice_dir / f"{shot_id}.wav"
        duration = _shot_seconds(shot)
        if spoken:
            if not dest.exists() or dest.stat().st_size < 500:
                raise RuntimeError(f"镜头 {shot_id} 的原配音不在，不能按确认稿重排时间轴")
            spoken_wavs[shot_id] = dest
            files.append(
                {
                    "id": shot_id,
                    "text": spoken,
                    "file": str(dest.relative_to(folder)).replace("\\", "/"),
                    "seconds": media_duration(dest),
                }
            )
        else:
            files.append({"id": shot_id, "text": "", "file": str(dest.relative_to(folder)).replace("\\", "/"), "seconds": duration})
    mixed = mix_voice_timeline(shots, folder, spoken_wavs)
    note = voice_dir / "说明.md"
    note.write_text("本机配音。音色来自已放入的参考人声。文字来自确认稿旁白或对白。画面时长按确认稿和分镜，不因配音拉长。\n", encoding="utf-8")
    engine_label = "、".join(sorted(engines)) if engines else "GPT-SoVITS"
    return {"engine": engine_label, "files": files, "mix": str(mixed.relative_to(folder)).replace("\\", "/"), "voice": find_voice() if find_voice() else {"name": tts_lib.DEFAULT_VOICE_TYPE}}


def dub_shots(shots: list[dict[str, Any]], folder: Path, voice_name: str = "", project_id: str = "") -> dict[str, Any]:
    status = gpt_ready()
    from pipeline import tts as tts_lib

    external_ready = tts_lib.configured_external_model(project_id)
    if not status["ready"] and not external_ready:
        raise RuntimeError(status["reason"] or NO_VOICE)
    voice_dir = folder / "配音"
    voice_dir.mkdir(parents=True, exist_ok=True)
    files = []
    spoken_wavs: dict[str, Path] = {}
    engines: set[str] = set()
    for shot in shots:
        shot_id = str(shot.get("id") or "S00")
        spoken = str(shot.get("dialogue") or shot.get("screen_caption") or "").strip()
        dest = voice_dir / f"{shot_id}.wav"
        duration = _shot_seconds(shot)
        if spoken:
            info = synthesize(spoken, dest, voice_name, project_id=project_id)
            if info.get("engine"):
                engines.add(str(info.get("engine")))
            spoken_seconds = float(info.get("seconds") or duration)
            spoken_wavs[shot_id] = dest
            files.append({"id": shot_id, "text": spoken, "file": str(dest.relative_to(folder)).replace("\\", "/"), "seconds": spoken_seconds})
        else:
            silence_wav(dest, duration)
            files.append({"id": shot_id, "text": "", "file": str(dest.relative_to(folder)).replace("\\", "/"), "seconds": duration})
    mixed = mix_voice_timeline(shots, folder, spoken_wavs)
    note = voice_dir / "说明.md"
    note.write_text("本机配音。音色来自已放入的参考人声。文字来自确认稿旁白或对白。画面时长按确认稿和分镜，不因配音拉长。\n", encoding="utf-8")
    return {"engine": "GPT-SoVITS", "files": files, "mix": str(mixed.relative_to(folder)).replace("\\", "/"), "voice": find_voice()}


def mix_cues_timeline(
    cues: list[dict[str, Any]],
    folder: Path,
    wav_map: dict[int, Path],
    lang: str,
    total: float,
) -> Path:
    """按字幕时间轴把外语配音放到对应起点。每句放不下时加快语速，不截掉字，不拉长影片。"""
    voice_dir = folder / "配音" / f"多语言-{lang}"
    voice_dir.mkdir(parents=True, exist_ok=True)
    total = max(0.4, float(total or 0))
    bed = voice_dir / "底轨.wav"
    _exact_silence(bed, total)
    if not wav_map:
        mixed = voice_dir / "旁白.wav"
        _fit_mix_duration(bed, mixed, total)
        return mixed
    events: list[tuple[float, Path]] = []
    for index, cue in enumerate(cues):
        src = wav_map.get(index)
        if not src:
            continue
        start = max(0.0, float(cue.get("start") or 0))
        end = min(total, max(start + 0.15, float(cue.get("end") or start + 1)))
        fitted = _fit_speech_to_limit(src, voice_dir / f"{index + 1:03d}-fit.wav", max(0.2, end - start))
        events.append((start, fitted))
    raw = voice_dir / "旁白-raw.wav"
    command = [_ffmpeg(), "-y", "-i", str(bed)]
    filters: list[str] = []
    labels = ["[0:a]"]
    for offset, (start, wav) in enumerate(events, start=1):
        command.extend(["-i", str(wav)])
        delay_ms = max(0, int(round(start * 1000)))
        filters.append(f"[{offset}:a]adelay={delay_ms}:all=1[d{offset}]")
        labels.append(f"[d{offset}]")
    filters.append("".join(labels) + f"amix=inputs={1 + len(events)}:duration=first:dropout_transition=0:normalize=0[out]")
    command.extend(["-filter_complex", ";".join(filters), "-map", "[out]", "-ac", "1", "-ar", "32000", "-c:a", "pcm_s16le", str(raw)])
    subprocess.run(command, check=True, capture_output=True)
    mixed = voice_dir / "旁白.wav"
    _fit_mix_duration(raw, mixed, total)
    return mixed


def dub_cues(
    cues: list[dict[str, Any]],
    folder: Path,
    lang: str,
    total: float,
    voice_name: str = "",
) -> dict[str, Any]:
    status = gpt_ready()
    if not status["ready"]:
        raise RuntimeError(status["reason"] or NO_VOICE)
    voice_dir = folder / "配音" / f"多语言-{lang}"
    voice_dir.mkdir(parents=True, exist_ok=True)
    wav_map: dict[int, Path] = {}
    files: list[dict[str, Any]] = []
    for index, cue in enumerate(cues):
        text = str(cue.get("text") or "").strip()
        if not text:
            continue
        dest = voice_dir / f"{index + 1:03d}.wav"
        synthesize(text, dest, voice_name, text_lang=lang)
        wav_map[index] = dest
        files.append({"index": index, "text": text, "file": str(dest.relative_to(folder)).replace("\\", "/"), "seconds": media_duration(dest)})
    mixed = mix_cues_timeline(cues, folder, wav_map, lang, total)
    return {"engine": "GPT-SoVITS", "mix": str(mixed.relative_to(folder)).replace("\\", "/"), "files": files, "voice": find_voice(voice_name), "lang": lang}


def mix_bgm_sfx(video: Path, dest: Path, folder: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """把 配乐/ 下的背景音乐循环压低音量，按 payload['sfx'] 把音效放到对应时间，混进成片。"""
    bgm_files = sorted(
        path
        for pattern in ("配乐/*.wav", "配乐/*.mp3", "配乐/*.m4a", "配乐/*.ogg", "配乐/*.aac", "配乐/*.flac")
        for path in folder.glob(pattern)
        if path.is_file() and path.stat().st_size > 500
    )
    sfx_items: list[tuple[Path, float]] = []
    for raw in payload.get("sfx") or []:
        if not isinstance(raw, dict):
            continue
        rel = str(raw.get("file") or raw.get("path") or "")
        path = folder / rel
        if path.exists() and path.is_file():
            sfx_items.append((path, max(0.0, float(raw.get("start") or 0))))
    if not bgm_files and not sfx_items:
        return {"mixed": False}
    total = media_duration(video)
    if total <= 0:
        return {"mixed": False}
    command = [_ffmpeg(), "-y", "-i", str(video)]
    filters: list[str] = []
    duck = bool(payload.get("auto_duck")) and bool(bgm_files)
    labels = ["[voice]" if duck else "[0:a]"]
    if duck:
        filters.append("[0:a]asplit=2[voice][side]")
    index = 1
    for path in bgm_files:
        command.extend(["-stream_loop", "-1", "-i", str(path)])
        if duck:
            filters.append(f"[{index}:a]atrim=0:{total:.3f},volume=0.34,aresample=44100[raw{index}]")
            filters.append(f"[raw{index}][side]sidechaincompress=threshold=0.035:ratio=7:attack=25:release=320:makeup=1[b{index}]")
        else:
            filters.append(f"[{index}:a]atrim=0:{total:.3f},volume=0.22,aresample=44100[b{index}]")
        labels.append(f"[b{index}]")
        index += 1
    for path, start in sfx_items:
        command.extend(["-i", str(path)])
        delay_ms = max(0, int(round(start * 1000)))
        filters.append(f"[{index}:a]adelay={delay_ms}:all=1,aresample=44100[s{index}]")
        labels.append(f"[s{index}]")
        index += 1
    filters.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0[aout]")
    command.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "0:v",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-t",
            f"{total:.3f}",
            str(dest),
        ]
    )
    subprocess.run(command, check=True, capture_output=True)
    return {"mixed": True, "bgm": [path.name for path in bgm_files], "sfx": len(sfx_items), "auto_duck": duck}
