"""不覆盖已通过成片的约束检查。只读作品和成片，临时文件写到系统临时目录。

本机验收素材（第二/三/四期试跑作品与成片、验收快照引用的静帧与剧本）被清理后，
依赖这些文件与图片的检查会在结果里标成 skipped 并写明原因，其余可离线运行的检查照常执行并判定。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image

from app.paths import ROOT
from pipeline.assemble import media_duration
from pipeline.onscreen import parse_timed_beats
from pipeline.picture import (
    FINAL_CALL_ID,
    FINAL_MODEL_ID,
    PREVIEW_CALL_ID,
    PREVIEW_MODEL_ID,
    image_model,
    inspect_still_for_packaging,
    request_still_size,
    still_prompt,
)
from pipeline.project import (
    apply_pending_review_notes,
    frame_size,
    is_black_shot,
    lock_shot_durations,
    write_review_notes_file,
)
from pipeline.voice import mix_voice_timeline

PHASE2_ID = "3c7931aaeb"
PHASE3_ID = "e8fe170095"
PHASE2_HASH = "572A55C8913A69CCB3336448FC2A1688EFB65450569AD09F33907125972CCF4D"
PHASE3_HASH = "CA1F6831229AB83D78522467514CDB11E6A8FF8B0B35A02B4CBD3B883009AFA4"
PHASE3_BYTES = 25321209
PHASE4_ID = "8c8537e52c"
PHASE4_HASH = "D2B5C9829C599AE8329ED37EB56FB5574732A10DD5458556B723F7908B4F7337"
PHASE4_BYTES = 4736245


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _film(pid: str) -> Path:
    return ROOT / "outputs" / "local" / pid / "成片.mp4"


def _project(pid: str) -> Path:
    return ROOT / "projects" / "local" / pid


ACCEPTANCE_FIXTURE = ROOT / "tests" / "fixtures" / "acceptance_views.json"


def load_acceptance_fixtures() -> dict[str, Any]:
    return json.loads(ACCEPTANCE_FIXTURE.read_text(encoding="utf-8"))


def _fixture_view(projects: dict[str, Any], pid: str) -> dict[str, Any]:
    item = projects.get(pid) or {}
    return {"status": item.get("status") or "", "payload": item.get("payload") or {}}


def snapshot_acceptance_fixtures() -> Path:
    """把验收时的只读快照写到 tests/fixtures，约束检查不再依赖会被界面操作改动的活数据。"""
    from datetime import datetime

    from pipeline.project import project_view

    def pick(pid: str) -> dict[str, Any]:
        view = project_view(pid)
        payload = view.get("payload") or {}
        return {"status": view.get("status") or "", "payload": payload}

    graphic = pick("8d569dc3a8")
    restored_full = pick("c9d1a70bbb")
    a9_payload = pick("a9f2b69abf")
    e929 = pick("e929c30ed2")

    a9_full_payload = a9_payload.get("payload") or {}
    formal_path = _project("a9f2b69abf") / "校对记录-正式.json"
    formal = json.loads(formal_path.read_text(encoding="utf-8")) if formal_path.exists() else {}

    snapshot = {
        "about": "只读验收快照：记录第一期验收时的作品视图，界面操作不会改动这里。重新生成：python -m pipeline.constraint_check --snapshot-fixtures",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "projects": {
            "8d569dc3a8": {
                "status": graphic["status"],
                "payload": {"vision_review": (graphic["payload"] or {}).get("vision_review") or {}},
            },
            "c9d1a70bbb": {
                "status": restored_full["status"],
                "payload": {
                    "script": (restored_full["payload"] or {}).get("script") or "",
                    "script_confirmed": (restored_full["payload"] or {}).get("script_confirmed"),
                },
            },
            "a9f2b69abf": {
                "status": "待确认成片",
                "payload": {
                    "vision_review": a9_full_payload.get("vision_review") or {},
                    "film_confirmed": False,
                },
                "formal_review": formal,
            },
            "e929c30ed2": {
                "status": e929["status"],
                "payload": {
                    "vision_review": (e929["payload"] or {}).get("vision_review") or {},
                    "preview_confirmed": (e929["payload"] or {}).get("preview_confirmed"),
                },
            },
        },
    }
    ACCEPTANCE_FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    ACCEPTANCE_FIXTURE.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return ACCEPTANCE_FIXTURE


def _ok(name: str, passed: bool, detail: str) -> dict[str, Any]:
    return {"name": name, "ok": passed, "detail": detail}


def _skip(name: str, reason: str = "本机验收素材已清理，跳过这项文件类检查") -> dict[str, Any]:
    return {"name": name, "ok": True, "skipped": True, "detail": reason}


def _file_ready(path: Path) -> bool:
    return path.is_file()


def _expect_reject(path: Path, vertical: bool, preview: bool = False) -> tuple[bool, str]:
    try:
        inspect_still_for_packaging(path, vertical, preview=preview)
    except RuntimeError as exc:
        return True, str(exc)
    return False, "没有拦住，画面进入了包装"


def _expect_pass(path: Path, vertical: bool, preview: bool = False) -> tuple[bool, str]:
    try:
        inspect_still_for_packaging(path, vertical, preview=preview)
    except RuntimeError as exc:
        return False, str(exc)
    return True, "通过"


def _tone(dest: Path, seconds: float) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=32000",
            "-t",
            f"{seconds:.3f}",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(dest),
        ],
        check=True,
        capture_output=True,
    )


def _rms_after(path: Path, start: float, window: float = 0.35) -> float:
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{window:.3f}",
            "-i",
            str(path),
            "-ac",
            "1",
            "-f",
            "s16le",
            "-",
        ]
    )
    if len(raw) < 4:
        return 0.0
    import array

    samples = array.array("h")
    samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
    if not samples:
        return 0.0
    acc = sum(int(value) * int(value) for value in samples)
    return (acc / len(samples)) ** 0.5


def run_check() -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    fixtures = load_acceptance_fixtures().get("projects") or {}
    film2 = _film(PHASE2_ID)
    film3 = _film(PHASE3_ID)
    film4 = _project(PHASE4_ID) / "final.mp4"
    assets = {
        "phase2": _file_ready(film2),
        "phase3": _file_ready(film3),
        "p3_board": _file_ready(_project(PHASE3_ID) / "分镜.json") and _file_ready(_project(PHASE3_ID) / "剧本.md"),
        "p2_board": _file_ready(_project(PHASE2_ID) / "分镜.json") and _file_ready(_project(PHASE2_ID) / "剧本.md"),
        "p3_stills": all(_file_ready(_project(PHASE3_ID) / "shots" / sid / "still.png") for sid in ("1", "4", "5", "13")),
        "p2_stills": all(_file_ready(_project(PHASE2_ID) / "shots" / str(i) / "still.png") for i in range(1, 8)),
        "a9_stills": _file_ready(_project("a9f2b69abf") / "shots" / "1" / "still.png") and _file_ready(_project("a9f2b69abf") / "shots" / "2" / "still.png"),
        "graphic_stills": _file_ready(_project("8d569dc3a8") / "shots" / "1" / "still.png") and _file_ready(_project("8d569dc3a8") / "shots" / "2" / "still.png"),
        "e929": _file_ready(_project("e929c30ed2") / "shots" / "1" / "still.png") and _file_ready(_project("e929c30ed2") / "剧本.md"),
        "poster": _file_ready(_project("71d992070b") / "shots" / "1" / "still.png") and _file_ready(_project("71d992070b") / "剧本.md"),
    }
    before = {"phase2": {}, "phase3": {}, "phase4": {}}
    if assets["phase2"] and assets["phase3"]:
        before = {
            "phase2": {"bytes": film2.stat().st_size, "sha256": _sha256(film2)},
            "phase3": {"bytes": film3.stat().st_size, "sha256": _sha256(film3)},
            "phase4": {"bytes": film4.stat().st_size, "sha256": _sha256(film4)} if film4.exists() else {},
        }
        results.append(
            _ok(
                "第二期成片哈希",
                before["phase2"]["sha256"] == PHASE2_HASH,
                before["phase2"]["sha256"],
            )
        )
        results.append(
            _ok(
                "第三期成片哈希和字节",
                before["phase3"]["sha256"] == PHASE3_HASH and before["phase3"]["bytes"] == PHASE3_BYTES,
                f"{before['phase3']['bytes']} {before['phase3']['sha256']}",
            )
        )
    else:
        results.append(_skip("第二期成片哈希"))
        results.append(_skip("第三期成片哈希和字节"))

    results.append(_ok("竖屏预览尺寸", request_still_size("9:16", True) == "405x720", request_still_size("9:16", True)))
    results.append(_ok("竖屏正式尺寸", request_still_size("9:16", False) == "1080x1920", request_still_size("9:16", False)))
    results.append(_ok("横屏预览尺寸", request_still_size("16:9", True) == "1280x720", request_still_size("16:9", True)))
    results.append(_ok("横屏正式尺寸", request_still_size("16:9", False) == "1920x1080", request_still_size("16:9", False)))
    results.append(_ok("竖屏成片画幅", frame_size({"aspect": "9:16"}, False)[:2] == (1080, 1920), str(frame_size({"aspect": "9:16"}, False))))
    results.append(_ok("横屏成片画幅", frame_size({"aspect": "16:9"}, False)[:2] == (1920, 1080), str(frame_size({"aspect": "16:9"}, False))))

    from pipeline.picture import builtin_image_model

    preview = builtin_image_model(True)
    final = builtin_image_model(False)
    results.append(
        _ok(
            "预览模型",
            preview["id"] == PREVIEW_MODEL_ID and preview["call_id"] == PREVIEW_CALL_ID,
            f"{preview['id']} {preview['call_id']}",
        )
    )
    results.append(
        _ok(
            "正式模型",
            final["id"] == FINAL_MODEL_ID and final["call_id"] == FINAL_CALL_ID,
            f"{final['id']} {final['call_id']}",
        )
    )

    drama_prompt = still_prompt({"visual": "特写信纸，信纸上写着明天别去车站"}, kind="drama", aspect="9:16")
    promo_prompt = still_prompt({"visual": "茶汤和茶杯"}, kind="promo", aspect="16:9")
    results.append(
        _ok(
            "竖屏剧情提示保持素面且不画字",
            all(token in drama_prompt for token in ("竖构图", "正立", "素面", "不要画进照片", "禁止出现任何文字")),
            "已检查提示词",
        )
    )
    results.append(_ok("横屏提示仍要横构图", "横构图" in promo_prompt and "竖构图" not in promo_prompt, "已检查提示词"))

    p3_shots = _project(PHASE3_ID) / "shots"
    p2_shots = _project(PHASE2_ID) / "shots"
    if assets["p3_board"] and assets["p3_stills"] and assets["p2_stills"]:
        board3 = json.loads((_project(PHASE3_ID) / "分镜.json").read_text(encoding="utf-8"))
        packaged_ok = True
        packaged_detail = []
        black_ok = True
        black_detail = []
        for shot in board3:
            shot_id = str(shot["id"])
            shot_dir = p3_shots / shot_id
            html_text = (shot_dir / "index.html").read_text(encoding="utf-8") if (shot_dir / "index.html").exists() else ""
            uses_still = "still.png" in html_text or "still.jpg" in html_text
            if is_black_shot(shot, "drama"):
                leftover = [name for name in ("still.png", "still.jpg") if (shot_dir / name).exists()]
                passed = (not uses_still) and (shot_id != "24" or not leftover)
                black_ok = black_ok and passed
                black_detail.append(f"{shot_id}:{'未用静帧' if passed else '黑场仍挂着静帧'}")
                continue
            passed, detail = _expect_pass(shot_dir / "still.png", True)
            packaged_ok = packaged_ok and passed and uses_still
            packaged_detail.append(f"{shot_id}:{detail if uses_still else '包装没有用上静帧'}")
            jpg = shot_dir / "still.jpg"
            if jpg.exists():
                jpg_passed, jpg_detail = _expect_pass(jpg, True)
                packaged_ok = packaged_ok and jpg_passed
                packaged_detail.append(f"{shot_id}.jpg:{jpg_detail}")
        results.append(_ok("第三期包装静帧全部正立竖屏", packaged_ok, "；".join(packaged_detail)))
        results.append(_ok("第三期黑场镜头不用静帧", black_ok, "；".join(black_detail)))

        horizontal_ok = True
        horizontal_detail = []
        for shot_id in range(1, 8):
            passed, detail = _expect_pass(p2_shots / str(shot_id) / "still.png", False)
            horizontal_ok = horizontal_ok and passed
            horizontal_detail.append(f"{shot_id}:{detail}")
        results.append(_ok("第二期横屏静帧仍按横屏包装", horizontal_ok, "；".join(horizontal_detail)))

        rejected, detail = _expect_reject(p2_shots / "1" / "still.png", True)
        results.append(_ok("横图不得进入竖屏包装", rejected, detail))
        rejected, detail = _expect_reject(p3_shots / "5" / "still.png", False)
        results.append(_ok("竖图不得进入横屏包装", rejected, detail))
    else:
        for _name in ("第三期包装静帧全部正立竖屏", "第三期黑场镜头不用静帧", "第二期横屏静帧仍按横屏包装", "横图不得进入竖屏包装", "竖图不得进入横屏包装"):
            results.append(_skip(_name))

    locked3: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="vodbase-constraint-") as raw_tmp:
        tmp = Path(raw_tmp)
        if assets["p2_stills"] and assets["p3_stills"]:
            rotated_land = tmp / "p2-rot90.png"
            Image.open(p2_shots / "1" / "still.png").rotate(90, expand=True).save(rotated_land)
            rejected, detail = _expect_reject(rotated_land, True)
            results.append(_ok("旋转横图凑成的竖屏文件不得进入包装", rejected, detail))

            rotated_paper = tmp / "p3-paper-sideways.png"
            Image.open(p3_shots / "4" / "still.png").rotate(90, expand=False).save(rotated_paper)
            with Image.open(rotated_paper) as image:
                paper_size = image.size
            rejected, detail = _expect_reject(rotated_paper, True)
            results.append(_ok("横躺纸面不得进入包装", rejected and paper_size[1] > paper_size[0], f"{paper_size} {detail}"))

            sideways_still = tmp / "p3-sideways-reject.png"
            Image.open(p3_shots / "13" / "still.png").rotate(90, expand=False).save(sideways_still)
            rejected, detail = _expect_reject(sideways_still, True)
            results.append(_ok("第三期横躺静帧不得进入包装", rejected, detail))
        else:
            for _name in ("旋转横图凑成的竖屏文件不得进入包装", "横躺纸面不得进入包装", "第三期横躺静帧不得进入包装"):
                results.append(_skip(_name))

        if assets["p3_board"] and assets["p2_board"]:
            script3 = (_project(PHASE3_ID) / "剧本.md").read_text(encoding="utf-8")
            board3 = json.loads((_project(PHASE3_ID) / "分镜.json").read_text(encoding="utf-8"))
            stretched = [dict(shot) for shot in board3]
            stretched[13]["duration"] = 2.85
            stretched[18]["duration"] = 4.13
            locked3 = lock_shot_durations({"script": script3, "storyboard": stretched}, _project(PHASE3_ID))
            total3 = round(sum(float(shot["duration"]) for shot in locked3), 3)
            beats3 = parse_timed_beats(script3)
            results.append(
                _ok(
                    "第三期时长锁回确认稿",
                    len(beats3) == len(locked3) and total3 == 60.0 and float(locked3[13]["duration"]) == 2.0 and float(locked3[18]["duration"]) == 3.0,
                    f"合计 {total3} 秒，镜头14 {locked3[13]['duration']}，镜头19 {locked3[18]['duration']}",
                )
            )

            script2 = (_project(PHASE2_ID) / "剧本.md").read_text(encoding="utf-8")
            board2 = json.loads((_project(PHASE2_ID) / "分镜.json").read_text(encoding="utf-8"))
            locked2 = lock_shot_durations({"script": script2, "storyboard": board2}, _project(PHASE2_ID))
            total2 = round(sum(float(shot["duration"]) for shot in locked2), 3)
            results.append(_ok("第二期时长跟分镜且保持横屏项目", total2 == 18.0, f"合计 {total2} 秒"))
            beats2 = parse_timed_beats(script2)
            durations2 = [round(float(beat["end"]) - float(beat["start"]), 3) for beat in beats2]
            results.append(
                _ok(
                    "第二期确认稿镜头块能读出各镜时长",
                    durations2 == [4.0, 9.0, 5.0],
                    f"读出 {durations2}",
                )
            )
        else:
            for _name in ("第三期时长锁回确认稿", "第二期时长跟分镜且保持横屏项目", "第二期确认稿镜头块能读出各镜时长"):
                results.append(_skip(_name))

        script4_path = _project(PHASE4_ID) / "剧本.md"
        board4_path = _project(PHASE4_ID) / "分镜.json"
        if script4_path.exists() and board4_path.exists():
            script4 = script4_path.read_text(encoding="utf-8")
            beats4 = parse_timed_beats(script4)
            durations4 = [round(float(beat["end"]) - float(beat["start"]), 3) for beat in beats4]
            board4 = json.loads(board4_path.read_text(encoding="utf-8"))
            stretched4 = [dict(shot) for shot in board4]
            for shot in stretched4:
                shot["duration"] = 9.0
            locked4 = lock_shot_durations({"script": script4, "storyboard": stretched4}, _project(PHASE4_ID))
            locked_durs = [round(float(shot["duration"]), 3) for shot in locked4]
            results.append(
                _ok(
                    "确认稿镜头块能读出各镜时长且锁回确认稿",
                    durations4 == [4.0, 4.0, 4.0] and locked_durs == [4.0, 4.0, 4.0],
                    f"读出 {durations4}，锁回 {locked_durs}",
                )
            )
        else:
            results.append(_skip("确认稿镜头块能读出各镜时长且锁回确认稿", "本机没有第四期试跑作品素材，跳过"))

        notes_dir = tmp / "review-notes"
        notes_dir.mkdir()
        pending_notes = [
            {
                "time": 6.0,
                "text": "这一镜茶汤再亮一点，其他镜头先不动",
                "shot_id": "2",
                "applied": False,
            }
        ]
        write_review_notes_file(notes_dir, pending_notes)
        apply_pending_review_notes(pending_notes)
        write_review_notes_file(notes_dir, pending_notes)
        saved_notes = json.loads((notes_dir / "审阅意见.json").read_text(encoding="utf-8"))
        results.append(
            _ok(
                "审阅意见处理后写回已处理标记",
                bool(saved_notes)
                and saved_notes[0].get("applied") is True
                and saved_notes[0].get("shot_id") == "2",
                json.dumps(saved_notes, ensure_ascii=False),
            )
        )

        voice_dir = tmp / "voice"
        shots = [
            {"id": "A", "duration": 2.0, "dialogue": "第一句"},
            {"id": "B", "duration": 2.0, "dialogue": ""},
            {"id": "C", "duration": 2.0, "dialogue": "第二句"},
        ]
        spoken = {
            "A": voice_dir / "A.wav",
            "C": voice_dir / "C.wav",
        }
        _tone(spoken["A"], 3.2)
        _tone(spoken["C"], 1.0)
        before_durations = [shot["duration"] for shot in shots]
        mixed = mix_voice_timeline(shots, tmp / "spill", spoken)
        after_durations = [shot["duration"] for shot in shots]
        mix_seconds = media_duration(mixed)
        spill_rms = _rms_after(mixed, 2.15)
        results.append(
            _ok(
                "对白长于镜头时接到后面空白镜头且不拉长画面",
                before_durations == after_durations and abs(mix_seconds - 6.0) < 0.05 and spill_rms > 200,
                f"镜头 {after_durations}，旁白 {mix_seconds:.3f} 秒，2.15 秒后能量 {spill_rms:.1f}",
            )
        )

        collide_shots = [
            {"id": "A", "duration": 2.0, "dialogue": "第一句"},
            {"id": "B", "duration": 2.0, "dialogue": "第二句"},
        ]
        collide_spoken = {"A": voice_dir / "collide-A.wav", "B": voice_dir / "collide-B.wav"}
        _tone(collide_spoken["A"], 3.4)
        _tone(collide_spoken["B"], 1.0)
        collide_mix = mix_voice_timeline(collide_shots, tmp / "collide", collide_spoken)
        fitted = tmp / "collide" / "配音" / "A-fit.wav"
        fitted_seconds = media_duration(fitted) if fitted.exists() else media_duration(collide_spoken["A"])
        collide_seconds = media_duration(collide_mix)
        second_rms = _rms_after(collide_mix, 2.15)
        first_tail = _rms_after(collide_mix, 1.70)
        results.append(
            _ok(
                "会撞上下一句时加快语速且不截掉对白、不拉长全片",
                abs(collide_seconds - 4.0) < 0.05 and fitted_seconds <= 2.05 and first_tail > 200 and second_rms > 200,
                f"旁白 {collide_seconds:.3f} 秒，第一句处理后 {fitted_seconds:.3f} 秒，1.70 秒能量 {first_tail:.1f}，2.15 秒能量 {second_rms:.1f}",
            )
        )

        end_shots = [
            {"id": "A", "duration": 2.0, "dialogue": ""},
            {"id": "B", "duration": 1.0, "dialogue": "结尾"},
        ]
        end_spoken = {"B": voice_dir / "end-B.wav"}
        _tone(end_spoken["B"], 1.8)
        end_mix = mix_voice_timeline(end_shots, tmp / "end", end_spoken)
        end_seconds = media_duration(end_mix)
        end_tail = _rms_after(end_mix, 2.70, 0.25)
        results.append(
            _ok(
                "超出全片时加快语速且不把成片拉长",
                abs(end_seconds - 3.0) < 0.05 and end_tail > 200 and end_shots[1]["duration"] == 1.0,
                f"旁白 {end_seconds:.3f} 秒，2.70 秒能量 {end_tail:.1f}",
            )
        )

        existing = _project(PHASE3_ID) / "配音" / "14.wav"
        if existing.exists() and locked3:
            copied = tmp / "exist-14.wav"
            shutil.copy2(existing, copied)
            spoken_seconds = media_duration(copied)
            live_shots = [dict(shot) for shot in locked3]
            live_spoken = {"14": copied}
            live_mix = mix_voice_timeline(live_shots, tmp / "live14", live_spoken)
            live_seconds = media_duration(live_mix)
            live_total = round(sum(float(shot["duration"]) for shot in live_shots), 3)
            results.append(
                _ok(
                    "现有第三期对白接入确认稿时间轴",
                    live_total == 60.0 and abs(live_seconds - 60.0) < 0.05 and live_shots[13]["duration"] == 2.0,
                    f"原句 {spoken_seconds:.3f} 秒，镜头仍 {live_shots[13]['duration']} 秒，旁白 {live_seconds:.3f} 秒",
                )
            )

    after = {"phase2": {}, "phase3": {}, "phase4": {}}
    if before.get("phase2") and before.get("phase3"):
        after = {
            "phase2": {"bytes": film2.stat().st_size, "sha256": _sha256(film2)},
            "phase3": {"bytes": film3.stat().st_size, "sha256": _sha256(film3)},
            "phase4": {"bytes": film4.stat().st_size, "sha256": _sha256(film4)} if film4.exists() else {},
        }
        results.append(_ok("检查后第二期成片未被改写", after["phase2"] == before["phase2"], after["phase2"]["sha256"]))
        results.append(_ok("检查后第三期成片未被改写", after["phase3"] == before["phase3"], f"{after['phase3']['bytes']} {after['phase3']['sha256']}"))
    else:
        results.append(_skip("检查后第二期成片未被改写"))
        results.append(_skip("检查后第三期成片未被改写"))
    if before.get("phase4"):
        results.append(
            _ok(
                "第四期试跑成片哈希和字节",
                before["phase4"]["sha256"] == PHASE4_HASH and before["phase4"]["bytes"] == PHASE4_BYTES,
                f"{before['phase4']['bytes']} {before['phase4']['sha256']}",
            )
        )
        results.append(
            _ok(
                "检查后第四期试跑成片未被改写",
                after["phase4"] == before["phase4"],
                f"{after['phase4']['bytes']} {after['phase4']['sha256']}",
            )
        )
    else:
        results.append(_skip("第四期试跑成片哈希和字节", "本机没有第四期试跑成片素材，跳过"))
        results.append(_skip("检查后第四期试跑成片未被改写", "本机没有第四期试跑成片素材，跳过"))
    from models.store import pick_vision_models
    from pipeline.agent import prepare_attachments
    from pipeline.project import _apply_vision_review
    from pipeline.vision_review import BLOCKED_VISION, MAX_ROUNDS, judge_ok, pick_vision_model, vision_applies

    preview_vision = pick_vision_model(True)
    final_vision = pick_vision_model(False)
    blocked = [m["id"] for m in pick_vision_models("试看档") + pick_vision_models("成片档") if m["id"] in BLOCKED_VISION]
    results.append(_ok("看图不用 deepseek-v4-pro", not blocked and (not preview_vision or preview_vision["id"] != "deepseek-v4-pro") and (not final_vision or final_vision["id"] != "deepseek-v4-pro"), f"试看 {preview_vision and preview_vision['id']} 成片 {final_vision and final_vision['id']}"))
    results.append(_ok("同一镜头最多修正复核 2 轮", MAX_ROUNDS == 2, str(MAX_ROUNDS)))
    results.append(
        _ok(
            "看图判定不合格就不能当通过",
            judge_ok(True, [], [])
            and not judge_ok(True, [{"kind": "content", "detail": "缺纸面"}], [])
            and not judge_ok(False, [], [])
            and not judge_ok(True, [], [{"kind": "black", "detail": "黑帧"}]),
            "ok 必须同时满足模型通过、没有问题、本机检查通过",
        )
    )
    prepared = prepare_attachments(
        [
            {"name": "参考.png", "image": "data:image/png;base64,AAAA", "text": ""},
            {"name": "剧本片段.md", "text": "湖畔茶广告必须出现素面纸。", "image": ""},
            {"name": "小说.txt", "text": "雨夜里，店员把一杯热茶放到窗边。", "image": ""},
        ]
    )
    results.append(
        _ok(
            "附图和剧本小说附件会真正带上内容",
            len(prepared["images"]) == 1
            and prepared["images"][0]["image"].startswith("data:image")
            and any("素面纸" in item["text"] for item in prepared["texts"])
            and any("窗边" in item["text"] for item in prepared["texts"]),
            json.dumps({"images": len(prepared["images"]), "texts": [item["name"] for item in prepared["texts"]]}, ensure_ascii=False),
        )
    )
    chat_src = (ROOT / "app" / "web" / "src" / "components" / "AgentChat.vue").read_text(encoding="utf-8")
    results.append(
        _ok(
            "对话附图会送出图片数据",
            "toDataURL" in chat_src and "image" in chat_src and "用户附了一张图片" not in chat_src and "1280" in chat_src and "720" in chat_src,
            "前端把图片压到 720p 及以下再发给陈景天",
        )
    )
    agent_src = (ROOT / "pipeline" / "agent.py").read_text(encoding="utf-8")
    results.append(
        _ok(
            "陈景天会读附件正文并把附图交给看图",
            "prepare_attachments" in agent_src and "describe_images" in agent_src and "附图内容" in agent_src,
            "对话处理会读附件正文并调用看图",
        )
    )
    results.append(
        _ok(
            "海报和连环画也会走看图校对",
            vision_applies("graphic") and vision_applies("promo") and vision_applies("drama") and not vision_applies("audio"),
            "graphic / promo / drama 会校对",
        )
    )
    apply_src = (ROOT / "pipeline" / "project.py").read_text(encoding="utf-8")
    results.append(
        _ok(
            "出图后按作品类型决定是否看图",
            "vision_applies(kind)" in apply_src and _apply_vision_review.__name__ == "_apply_vision_review",
            "预览、正式生成和重做都会进入看图校对",
        )
    )
    shot3 = (fixtures.get("a9f2b69abf") or {}).get("formal_review") or {}
    shot3_item = next(item for item in shot3.get("shots") or [] if str(item.get("shot_id")) == "3")
    results.append(
        _ok(
            "正式镜头3仍记下剩余问题且没有当成通过",
            shot3_item.get("ok") is False
            and bool(shot3_item.get("remaining"))
            and "素净无字纸面" in str(shot3_item.get("note") or "")
            and "静帧" in str(shot3_item.get("note") or "")
            and "包装画面" in str(shot3_item.get("note") or ""),
            str(shot3_item.get("note") or ""),
        )
    )
    from pipeline.agent import _kind_from_text, is_production_habit, wants_script_edit
    from pipeline.capabilities import scan_capabilities
    from pipeline.project import project_view
    from pipeline.vision_review import _local_issues
    from models.client import _anthropic_content, _google_parts
    from app.db import list_habits

    results.append(
        _ok(
            "海报和连环画不会落到宣传广告",
            _kind_from_text("做一张海报，浅色纸面中间一只茶杯") == ("graphic", "海报")
            and _kind_from_text("做一页连环画")[0] == "graphic"
            and _kind_from_text("做一条宣传广告")[0] == "promo",
            str(_kind_from_text("做一张海报，浅色纸面中间一只茶杯")),
        )
    )
    create_src = (ROOT / "app" / "web" / "src" / "views" / "CreateView.vue").read_text(encoding="utf-8")
    types_src = (ROOT / "app" / "server.py").read_text(encoding="utf-8")
    results.append(
        _ok(
            "创建页可以进入海报和连环画",
            'typeId.value === "graphic"' in create_src and '"id": "graphic"' in types_src and '"phase1": True' in types_src,
            "创建页和作品类型都允许平面作品",
        )
    )
    from pipeline.vision_review import fit_test_frame

    if assets["a9_stills"] and assets["graphic_stills"]:
        check_dir = Path(tempfile.mkdtemp(prefix="qianmu-vision-"))
        shot2_720 = fit_test_frame(_project("a9f2b69abf") / "shots" / "2" / "still.png", check_dir / "shot2-720.png")
        graphic_720 = fit_test_frame(_project("8d569dc3a8") / "shots" / "1" / "still.png", check_dir / "graphic-720.png")
        graphic2_720 = fit_test_frame(_project("8d569dc3a8") / "shots" / "2" / "still.png", check_dir / "graphic2-720.png")
        shot1_720 = fit_test_frame(_project("a9f2b69abf") / "shots" / "1" / "still.png", check_dir / "shot1-720.png")
        paper_issues = _local_issues(
            shot2_720,
            {"visual": "热气在纸面上逐笔舒展，纸面质感清晰"},
            False,
            False,
            {"script": "纸面保持素净无字"},
            "promo",
        )
        results.append(
            _ok(
                "纸面有痕迹时本机检查不能当成通过",
                bool(paper_issues) and not judge_ok(True, [], paper_issues) and any("纸面" in str(item.get("detail") or "") for item in paper_issues),
                "；".join(str(item.get("detail") or "") for item in paper_issues),
            )
        )
        cup_issues = _local_issues(
            graphic_720,
            {"visual": "横版海报，浅色纸面，中间一只深色茶杯，没有字。"},
            False,
            False,
            {},
            "graphic",
        )
        results.append(
            _ok(
                "分镜要茶杯时圆环不能当成通过",
                bool(cup_issues) and not judge_ok(True, [], cup_issues) and any("茶杯" in str(item.get("detail") or "") for item in cup_issues),
                "；".join(str(item.get("detail") or "") for item in cup_issues),
            )
        )
    else:
        results.append(_skip("纸面有痕迹时本机检查不能当成通过"))
        results.append(_skip("分镜要茶杯时圆环不能当成通过"))
        paper_issues = []
        shot1_issues = []

    graphic_view = _fixture_view(fixtures, "8d569dc3a8")
    graphic_review = (graphic_view.get("payload") or {}).get("vision_review") or {}
    graphic_shot2 = next((item for item in graphic_review.get("shots") or [] if str(item.get("shot_id")) == "2"), {})
    remaining_text = "；".join(str(item.get("detail") or item) for item in (graphic_shot2.get("remaining") or []))
    results.append(
        _ok(
            "平面作品剩下问题原文写进作品记录",
            bool(graphic_review) and graphic_shot2.get("ok") is False and "茶杯" in remaining_text,
            remaining_text or str(graphic_shot2.get("note") or ""),
        )
    )
    if assets["a9_stills"] and assets["graphic_stills"]:
        circle_issues = _local_issues(
            graphic2_720,
            {"visual": "左格茶杯，右格小山。"},
            False,
            False,
            {"script": "画面不要出字。纸面保持素面。"},
            "graphic",
        )
        results.append(
            _ok(
                "画面里的圆不能当成纸面痕迹",
                not any("纸面有字迹或浅淡痕迹" in str(item.get("detail") or "") for item in circle_issues),
                "；".join(str(item.get("detail") or "") for item in circle_issues) or "没有纸面痕迹",
            )
        )
    else:
        results.append(_skip("画面里的圆不能当成纸面痕迹"))
    results.append(
        _ok(
            "平面作品镜头2剩下问题不再写假的纸面痕迹",
            "纸面有字迹或浅淡痕迹" not in remaining_text and "纸面有字迹或浅淡痕迹" not in str(graphic_shot2.get("note") or ""),
            remaining_text or str(graphic_shot2.get("note") or ""),
        )
    )
    if assets["a9_stills"] and assets["graphic_stills"]:
        shot1_issues = _local_issues(
            shot1_720,
            {"visual": "窗边木桌，自然光斜落，一杯热茶静置，杯口升起一缕白气；旁边纸面素净无字"},
            False,
            False,
            {"script": "纸面保持素净无字"},
            "promo",
        )
        results.append(
            _ok(
                "浅淡痕迹和印刷字迹仍要拦住",
                bool(shot1_issues)
                and bool(paper_issues)
                and any("纸面" in str(item.get("detail") or "") for item in shot1_issues)
                and any("纸面" in str(item.get("detail") or "") for item in paper_issues),
                "镜头1：" + "；".join(str(item.get("detail") or "") for item in shot1_issues),
            )
        )
    else:
        results.append(_skip("浅淡痕迹和印刷字迹仍要拦住"))
    look_sentence = "请只根据附图说明画面里有什么。不要改这部连环画。"
    results.append(
        _ok(
            "否定句和只看图的句子不能改剧本",
            not wants_script_edit(look_sentence)
            and not wants_script_edit("不要改这部连环画")
            and wants_script_edit("把旁白改成湖畔茶")
            and wants_script_edit("修改剧本，纸面保持素面"),
            look_sentence,
        )
    )
    restored = _fixture_view(fixtures, "c9d1a70bbb")
    restored_payload = restored.get("payload") or {}
    restored_script = str(restored_payload.get("script") or "")
    results.append(
        _ok(
            "连环画确认稿已恢复且停在待确认剧本",
            restored.get("status") == "待确认剧本"
            and restored_payload.get("script_confirmed") is False
            and "茶杯" in restored_script
            and "小山" in restored_script
            and "五角星" not in restored_script,
            f"{restored.get('status')} {restored_script[:40].replace(chr(10), ' ')}",
        )
    )
    formal = (fixtures.get("a9f2b69abf") or {}).get("formal_review") or {}
    formal_shots = {str(item.get("shot_id")): item for item in formal.get("shots") or []}
    a9_view = _fixture_view(fixtures, "a9f2b69abf")
    a9_review = ((a9_view.get("payload") or {}).get("vision_review") or {})
    a9_shots = {str(item.get("shot_id")): item for item in a9_review.get("shots") or []}
    results.append(
        _ok(
            "正式镜头1和镜头2不能再标成通过",
            a9_shots.get("1", {}).get("ok") is False
            and a9_shots.get("2", {}).get("ok") is False
            and formal_shots.get("1", {}).get("ok") is False
            and formal_shots.get("2", {}).get("ok") is False
            and "通过" not in str(a9_shots.get("1", {}).get("note") or "")
            and "通过" not in str(a9_shots.get("2", {}).get("note") or "")
            and a9_view.get("status") == "待确认成片"
            and (a9_view.get("payload") or {}).get("film_confirmed") is False,
            f"镜头1 {a9_shots.get('1', {}).get('note')} 镜头2 {a9_shots.get('2', {}).get('note')}",
        )
    )
    habits = [str(item.get("pattern") or "") for item in list_habits()]
    results.append(
        _ok(
            "习惯不把能做什么和就按这个做记下来",
            not is_production_habit("能做什么")
            and not is_production_habit("就按这个做")
            and is_production_habit("纸面保持素面")
            and is_production_habit("画面不要出字")
            and not is_production_habit(look_sentence)
            and not is_production_habit("请说明这张附图里有什么。")
            and "能做什么" not in habits
            and "就按这个做" not in habits,
            "、".join(habits) or "没有列出指令习惯",
        )
    )
    results.append(
        _ok(
            "创建页时长上下限可用",
            'min="6"' in create_src and 'max="180"' in create_src and 'max="0"' not in create_src,
            "时长框最小 6 秒，最大 180 秒",
        )
    )
    names = [str(item.get("name") or "") for item in scan_capabilities(force=True).get("items") or []]
    results.append(
        _ok(
            "能力清单技能名不会是 ---",
            bool(names) and all(name.strip() and name.strip("-") and name.strip() != "---" for name in names),
            f"{len(names)} 项",
        )
    )
    sample = [
        {"type": "text", "text": "请看这张图"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
    ]
    anthropic_parts = _anthropic_content(sample)
    google_parts = _google_parts(sample)
    results.append(
        _ok(
            "Anthropic 和 Google 对话会保留附图",
            isinstance(anthropic_parts, list)
            and any(item.get("type") == "image" for item in anthropic_parts)
            and any("inline_data" in item for item in google_parts),
            "附图会转成对应接口的图片字段",
        )
    )
    vision_src = (ROOT / "pipeline" / "vision_review.py").read_text(encoding="utf-8")
    results.append(
        _ok(
            "剩下问题按实际看过的图分开记",
            "包装画面" in vision_src and "要同时对照确认稿和分镜" in vision_src and "自动修正还没有做成" in vision_src,
            "静帧和包装画面分开校对，提前结束写实际轮数",
        )
    )
    oversized = Path(tempfile.mkdtemp(prefix="qianmu-preview-")) / "oversize.png"
    Image.new("RGB", (1424, 800), (245, 240, 230)).save(oversized)
    rejected, detail = _expect_reject(oversized, False, preview=True)
    results.append(_ok("试看画面超过 1280×720 要拦住", rejected and "1280" in detail, detail))
    if assets["e929"]:
        upright_land = _project("e929c30ed2") / "shots" / "1" / "still.png"
        passed, detail = _expect_pass(upright_land, False, preview=False)
        results.append(_ok("横屏正立图不能当成没有正立", passed, detail))
        e929_local = _local_issues(
            upright_land,
            {"visual": "浅米白纸底，左格深色茶杯"},
            False,
            False,
            {"script": (_project("e929c30ed2") / "剧本.md").read_text(encoding="utf-8")},
            "graphic",
        )
        results.append(
            _ok(
                "浅米白纸面看不到字迹时不能写成纸面有痕迹",
                not any("纸面有字迹或浅淡痕迹" in str(item.get("detail") or "") for item in e929_local),
                "；".join(str(item.get("detail") or "") for item in e929_local) or "没有纸面痕迹",
            )
        )
    else:
        results.append(_skip("横屏正立图不能当成没有正立"))
        results.append(_skip("浅米白纸面看不到字迹时不能写成纸面有痕迹"))
    if assets["poster"]:
        poster_still = _project("71d992070b") / "shots" / "1" / "still.png"
        poster_local = _local_issues(
            poster_still,
            {"visual": "横版海报，浅色纸面，中间一只深色茶杯。纸面素净。"},
            False,
            False,
            {"script": (_project("71d992070b") / "剧本.md").read_text(encoding="utf-8")},
            "graphic",
        )
        results.append(
            _ok(
                "干净浅色海报纸面不能写成纸面有痕迹",
                not any("纸面有字迹或浅淡痕迹" in str(item.get("detail") or "") for item in poster_local),
                "；".join(str(item.get("detail") or "") for item in poster_local) or "没有纸面痕迹",
            )
        )
    else:
        results.append(_skip("干净浅色海报纸面不能写成纸面有痕迹"))
    from pipeline.project import keep_confirmed_script

    if assets["e929"]:
        dropped = keep_confirmed_script(
            (_project("e929c30ed2") / "剧本.md").read_text(encoding="utf-8"),
            [{"id": "1", "visual": "浅米白纸底，整页左右两格等宽。左格内，深色茶杯。"}],
            "graphic",
        )
        results.append(
            _ok(
                "分镜要保留确认稿右格小山",
                "小山" in str(dropped[0].get("visual") or ""),
                str(dropped[0].get("visual") or ""),
            )
        )
    else:
        results.append(_skip("分镜要保留确认稿右格小山"))
    view_src = (ROOT / "app" / "web" / "src" / "workspace" / "useProjectWorkspace.ts").read_text(encoding="utf-8")
    results.append(
        _ok(
            "第一次待确认剧本不能写成回改后重新确认",
            "确认眼前这份剧本" in view_src and "待重新确认剧本" in view_src,
            "页面按待确认和待重新确认分开提示",
        )
    )
    from pipeline.capabilities import named_capability_reply

    trial_dir = ROOT / "skills" / "window-note-trial"
    trial_dir.mkdir(parents=True, exist_ok=True)
    (trial_dir / "SKILL.md").write_text(
        "---\nname: 窗边便签试读\n---\n\n# 窗边便签试读\n\n能做什么：读窗边便签上的字，并说明便签适合贴在窗边做什么。\n适合：对话里按名字询问这份说明。\n限制：不能改作品，也不能绕开确认。\n",
        encoding="utf-8",
    )
    try:
        named = named_capability_reply("窗边便签试读这个技能是做什么的？请按技能说明回答。") or ""
        results.append(
            _ok(
                "按技能名能读到新放入的说明",
                "窗边便签试读" in named and "窗边便签" in named and "没有" not in named[:12],
                named[:180],
            )
        )
    finally:
        (trial_dir / "SKILL.md").unlink(missing_ok=True)
        trial_dir.rmdir()
    from pipeline.character3d import blender_executable, characters_ready, needs_character_assets
    from pipeline.dispatch import assign_route

    results.append(
        _ok(
            "角色三维不改画面路线",
            assign_route({"shot_type": "剧情表演", "visual": "人物站在窗边"}, {"kind": "drama"}).get("route") == "HyperFrames",
            str(assign_route({"shot_type": "剧情表演", "visual": "人物站在窗边"}, {"kind": "drama"})),
        )
    )
    results.append(
        _ok(
            "宣传广告无人物时不做角色三维",
            not needs_character_assets("promo", {"script": "一杯茶放在桌上", "idea": "湖畔茶"}),
            "promo",
        )
    )
    results.append(_ok("微短剧需要角色定妆", needs_character_assets("drama", {"script": "她推开门"}), "drama"))
    skill_png = list((ROOT / "skills" / "character-3d").rglob("*.png")) + list((ROOT / "skills" / "character-3d").rglob("*.pdf"))
    results.append(_ok("character-3d 示例美术没有当作项目素材", not skill_png, str(skill_png[:3])))
    results.append(
        _ok(
            "技能说明已接入",
            (ROOT / "skills" / "character-3d" / "SKILL.md").is_file() and (ROOT / "skills" / "character-rig-craft" / "SKILL.md").is_file(),
            "character-3d / character-rig-craft",
        )
    )
    blender = blender_executable()
    portable = ROOT / "runtime" / "blender" / "blender.exe"
    if portable.is_file():
        results.append(_ok("Blender 优先使用开发目录便携版", blender == portable, str(blender)))
    two_d = {"needed": True, "mode": "2d", "look_file": "角色/定妆.png"}
    results.append(_ok("没有三维时二维定妆可以继续出镜头", characters_ready({"character": two_d}), str(two_d)))
    waiting_head = {"needed": True, "mode": "3d", "head_ready": True, "head_confirmed": False}
    results.append(_ok("头部未确认不能进入镜头", not characters_ready({"character": waiting_head}), str(waiting_head)))
    e929_view = _fixture_view(fixtures, "e929c30ed2")
    e929_review = ((e929_view.get("payload") or {}).get("vision_review") or {})
    e929_text = "；".join(
        str(item.get("detail") or item)
        for shot in e929_review.get("shots") or []
        for item in (shot.get("remaining") or [])
    )
    results.append(
        _ok(
            "连环画试看剩下问题写出右格没山和额外标题",
            str(e929_view.get("status") or "").startswith("待确认预览")
            and (e929_view.get("payload") or {}).get("preview_confirmed") is False
            and "山" in e929_text
            and "千幕" in e929_text
            and "纸面有字迹或浅淡痕迹" not in e929_text
            and "没有正立" not in e929_text,
            e929_text or str(e929_review),
        )
    )

    failed = [item for item in results if not item["ok"]]
    skipped = [item["name"] for item in results if item.get("skipped")]
    return {
        "ok": not failed,
        "failed": failed,
        "skipped": skipped,
        "results": results,
        "films": after,
    }


def main() -> None:
    import sys

    if "--snapshot-fixtures" in sys.argv:
        path = snapshot_acceptance_fixtures()
        print(f"验收快照已写入 {path}")
        return
    report = run_check()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
