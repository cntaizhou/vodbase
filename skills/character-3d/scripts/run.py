"""Run with system Python. Blender tasks are executed by the embedded interpreter."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import base_cli

from project_paths import LIBRARY, ROOT, WORK, leaf, project_dir


def absolute(src):
    path = Path(src).expanduser()
    if not path.is_absolute():
        raise ValueError(f"请指定绝对路径：{src}")
    return path.resolve()


def settings():
    path = ROOT / "local.json"
    cfg = json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    for name in ("blender", "ffmpeg", "ffprobe"):
        if not cfg.get(name):
            cfg[name] = shutil.which(name)
    return cfg


def need(cfg, *names):
    from commands import DependencyError
    for name in names:
        if not cfg.get(name) or not absolute(cfg[name]).is_file():
            raise DependencyError(f"找不到 {name}，请检查 local.json 或 PATH，参见 references/tools.md")


def budget():
    counts = {}
    for base, folders, files in os.walk(ROOT):
        folders[:] = [d for d in folders if d not in {".git", "artifacts", "__pycache__"}
                      and Path(base, d) != LIBRARY]
        for f in files:
            if f.lower().endswith(".md"):
                path = Path(base, f)
                counts[str(path.relative_to(ROOT))] = (path.stat().st_size + 3) // 4
    if any(v > 9000 for v in counts.values()):
        raise ValueError(f"单篇 Markdown 超过 9000 tokens：{counts}")
    return counts


def execute(cmd, folder):
    tmp = WORK / ".temp"
    if not tmp.is_dir():
        tmp = folder
    env = dict(os.environ, TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp),
               PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    proc = subprocess.run(cmd, cwd=folder, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    if proc.returncode:
        raise RuntimeError(f"{Path(cmd[0]).name} ({proc.returncode})\n{proc.stdout[-3200:]}")
    return proc.stdout


def ffmpeg(cfg, folder, args):
    execute([absolute(cfg["ffmpeg"]), "-nostdin", "-v", "error", "-n", *args], folder)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()


def blender(cfg, folder, options):
    if options["command"] in {"build", "preview", "patch", "animate", *base_cli.OPS}:
        (WORK / ".temp").mkdir(parents=True, exist_ok=True)
    cmd = [absolute(cfg["blender"]), "-b", "--factory-startup", "--disable-autoexec",
           "--python-exit-code", "1"]
    source = options.get("blend")
    if options["command"] != "build" and not (options["command"] in ("base-import","base-inspect") and not source):
        source = Path(source or folder / (options["version"] + ".blend"))
        if not source.is_file():
            raise FileNotFoundError(source)
        options["source_hash"] = digest(source)
        if options.get("expect") and options["expect"].lower() != options["source_hash"]:
            raise FileExistsError("源工程已经变化，请重新检查")
        cmd.append(source)
    cmd += ["--python", ROOT / "scripts" / "studio.py", "--", json.dumps(options)]
    output = execute(cmd, folder)
    records = [line[15:] for line in output.splitlines() if line.startswith("CHARACTER_JSON ")]
    if len(records) == 1:
        result = json.loads(records[0])
        if "failure" in result:
            failure = result["failure"]
            kind = {"ValueError": ValueError, "FileNotFoundError": FileNotFoundError,
                    "FileExistsError": FileExistsError}.get(failure["type"], RuntimeError)
            raise kind(failure["message"])
        return result
    raise RuntimeError("未收到 Blender 结果\n" + output[-2200:])


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message):
        raise ValueError(message)


def configuration():
    from commands import COMMANDS
    p = Parser(description=__doc__)
    actions = p.add_subparsers(dest="command", required=True)
    for key, (summary, _, _) in COMMANDS.items():
        s = actions.add_parser(key, help=summary, description=summary)
        if key == "guide-index":
            s.add_argument("--source", required=True, help="PDF 或 book.json 的绝对路径")
            s.add_argument("--out", required=True, help="项目内 *.index.json 的绝对路径")
            s.add_argument("--labels", help="已核对的旧版 PDF 图位标注 JSON 的绝对路径")
            s.add_argument("--replace", action="store_true", help="更新已有索引")
            continue
        if key == "guide-find":
            s.add_argument("--index", required=True, help="*.index.json 的绝对路径")
            s.add_argument("words", nargs="*", help="多个关键词同时匹配")
            s.add_argument("--id", help="完整页号标识或图号")
            s.add_argument("--page", type=int, help="从封面算起的物理页码")
            s.add_argument("--limit", type=int, default=6, help="最多返回几页")
            continue
        if key not in ("tools", "budget", "capabilities"):
            s.add_argument("project", type=leaf, help="项目名，bases 指向本机底模库 assets/bases")
        if key in base_cli.OPS:
            base_cli.arguments(key, s, leaf)
            continue
        if key in ("build", "animate"):
            s.add_argument("--version", type=leaf, default="model")
        if key == "build":
            s.add_argument("--ref", action="append", default=[])
            s.add_argument("--script", type=leaf, default="model.py", help="项目目录内的构建脚本")
            s.add_argument("--rigify", action="store_true", help="工程需要 Rigify 时启用")
        if key in {"preview", "probe", "inspect", "check-uv", "compare", "patch"}:
            source = s.add_mutually_exclusive_group()
            if key == "patch":
                source.required = True
                source.add_argument("--from-version", type=leaf)
                s.add_argument("--version", type=leaf, required=True, help="新版本名")
                s.add_argument("--script", type=leaf, required=True, help="项目内定义 patch(project) 的 Python 文件")
                s.add_argument("--expect", help="预期源工程 SHA-256")
            else:
                source.add_argument("--version", type=leaf, default="model")
            source.add_argument("--blend", help="已有 .blend 的绝对路径")
        if key in {"patch", "compare"}:
            s.add_argument("--protect", nargs="+", default=[], help="须保持不变的对象名或通配式")
        if key == "compare":
            s.add_argument("--against", required=True, help="候选版本名或 .blend 绝对路径")
        if key in {"inspect", "check-uv"}:
            s.add_argument("--frame", type=int)
            s.add_argument("--only", nargs="+", default=[])
        if key == "inspect":
            s.add_argument("--clearance-to", metavar="MESH", help="对指定表面测量毛发半径或表面顶点间距")
        if key == "check-uv":
            s.add_argument("--tiles", type=int, nargs="+", default=[1001], help="许可的 UDIM 编号")
            s.add_argument("--stretch", type=float, default=4., help="局部最大与最小伸缩之比")
        if key in {"preview", "probe"}:
            if key == "probe":
                s.add_argument("--shot", required=True, help="预览中的一个机位和帧")
                s.add_argument("--pixel", type=int, nargs=2, required=True, metavar=("X", "Y"))
            else:
                s.add_argument("--style", choices=("render", "clay", "line", "projection",
                                                   "alpha", "checker", "layers"), default="render")
            s.add_argument("--size", type=int, default=640)
            s.add_argument("--only", nargs="+", default=[], help="只显示匹配的物体，支持 * 通配符")
            s.add_argument("--hide", nargs="+", default=[], help="隐藏匹配的物体，支持 * 通配符")
            s.add_argument("--box", type=float, nargs=4, metavar=("X", "Y", "Z", "SPAN"),
                           help="复用预览返回的正交中心及画幅边长")
        if key == "preview":
            s.add_argument("--shots", nargs="+", default=["front:1", "quarter:1", "side:1"],
                           help="静态机位和帧号，如 front:0 top:0 high:0 yaw-65up30:0")
            s.add_argument("--sheet", type=leaf)
            s.add_argument("--label", type=leaf, help="区分同版本同角度的预览")
            ref = s.add_mutually_exclusive_group()
            ref.add_argument("--beside", nargs="+", default=[], help="拼图左侧的参考图、旧版图绝对路径")
            ref.add_argument("--above", nargs="+", default=[], help="上排参考图绝对路径，与正交机位逐列对应")
        if key == "overlay":
            s.add_argument("--guide", required=True, type=leaf, help="项目内的原画弧线与固定对齐点 JSON")
            s.add_argument("--image", required=True, help="实际模型的单机位 PNG 绝对路径")
            s.add_argument("--samples", type=leaf, help="项目内本版模型可见边和标志点的像素坐标 JSON")
            s.add_argument("--out", required=True, type=leaf, help="项目内的新 PNG 名")
        if key == "animate":
            s.add_argument("--start", type=int, required=True)
            s.add_argument("--end", type=int, required=True)
            s.add_argument("--stream", action="store_true", help="向 FFmpeg 逐帧传输，免存整套 PNG")
        if key == "reference":
            s.add_argument("video")
            where = s.add_mutually_exclusive_group(required=True)
            where.add_argument("--at", type=float, nargs="+")
            where.add_argument("--frames", type=int, nargs="+", help="参考片帧号，从 1 起算")
            s.add_argument("--label", type=leaf, default="ref")
        if key == "deliver":
            s.add_argument("file", type=leaf)
            s.add_argument("destination")
    return p, actions


def main():
    p, actions = configuration()
    args = p.parse_args()
    kind = args.command
    if kind == "capabilities":
        from commands import describe
        return describe(actions.choices)
    if kind == "budget":
        return budget()
    if kind in {"guide-index", "guide-find"}:
        sys.path.insert(0, str(ROOT / "assets" / "guide"))
        import guide_index
        if kind == "guide-find":
            return guide_index.find(absolute(args.index), args.words, args.id, args.page, args.limit)
        try:
            return guide_index.write_index(absolute(args.source), absolute(args.out), replace=args.replace,
                                           labels=absolute(args.labels) if args.labels else None)
        except ModuleNotFoundError as exc:
            if exc.name != "pypdf":
                raise
            from commands import DependencyError
            raise DependencyError("旧 PDF 建索引需使用已安装 pypdf 的 Python。查索引无需安装。") from exc
    if kind == "tools":
        cfg = settings()
        available = {k: bool(v) and Path(v).is_absolute() and
                     (Path(v).is_dir() if k == "install_root" else Path(v).is_file())
                     for k, v in cfg.items()}
        return {"root": str(ROOT), "config": str(ROOT / "local.json"),
                "python": sys.executable, "tools": cfg, "available": available,
                "setup": str(ROOT / "references" / "tools.md")}
    folder = project_dir(args.project)
    if kind == "init":
        folder.mkdir(exist_ok=False, parents=True)
        todo = folder / "TODO.md"
        shutil.copyfile(ROOT / "assets" / "TODO.md", todo)
        return {"project": str(folder), "script": str(folder / "model.py"), "todo": str(todo)}
    if not folder.is_dir():
        raise FileNotFoundError(folder)
    if kind == "base-select":
        return base_cli.select(folder, args, sys.modules[__name__])
    if kind=="base-index":
        need(settings(), "blender")
        return base_cli.index(folder,args,sys.modules[__name__])
    if kind == "deliver":
        src = folder / args.file
        dst = absolute(args.destination) / args.file
        if not src.is_file() or src.resolve().parent != folder:
            raise FileNotFoundError(src)
        dst.parent.mkdir(parents=True, exist_ok=True)
        with src.open("rb") as reader, dst.open("xb") as writer:
            shutil.copyfileobj(reader, writer)
        return {"source": str(src), "copy": str(dst)}
    cfg = settings()
    if kind == "overlay":
        from reference_overlay import overlay
        need(cfg, "ffmpeg")
        return overlay(folder, args, absolute(args.image), cfg["ffmpeg"], digest)
    if kind == "reference":
        need(cfg, "ffmpeg")
        video = absolute(args.video).resolve(strict=True)
        refs = folder / "references"
        refs.mkdir(exist_ok=True)
        out = []
        for value in args.frames or args.at:
            if args.frames:
                if value < 1:
                    raise ValueError("参考片帧号从 1 起算")
                dst = refs / f"{args.label}-f{value:06d}.png"
                params = ["-i", video, "-map", "0:v:0", "-vf", f"select=eq(n\\,{value-1})", "-vsync", "0"]
            else:
                if not math.isfinite(value) or value < 0:
                    raise ValueError("请指定非负秒数")
                dst = refs / f"{args.label}-{value:.3f}.png"
                params = ["-ss", str(value), "-i", video, "-map", "0:v:0"]
            ffmpeg(cfg, folder, [*params, "-frames:v", "1", dst])
            if not dst.is_file():
                raise ValueError(f"视频中未取到指定位置 {value}")
            out.append(str(dst))
        return {"images": out}
    need(cfg, "blender")
    if kind in base_cli.OPS:
        if kind == "deform-check" and args.sheet:
            need(cfg, "ffmpeg")
        result = blender(cfg, folder, base_cli.prepare(args, folder, absolute, leaf, digest))
        if kind == "deform-check" and args.sheet:
            inputs = result["previews"]
            dst = folder / args.sheet
            params = [arg for f in inputs for arg in ("-i", f)]
            if len(inputs)>1:
                params += ["-filter_complex", f"hstack=inputs={len(inputs)}"]
            ffmpeg(cfg, folder, [*params, "-frames:v","1",dst])
            result["sheet"] = str(dst)
        return result
    if kind in {"build", "patch"}:
        script = folder / args.script
        if script.suffix.lower() != ".py" or not script.is_file():
            raise FileNotFoundError(f"请在项目内准备构建脚本 {script}")
        if kind == "build":
            args.ref = [str(absolute(f).resolve(strict=True)) for f in args.ref]
        elif not args.blend:
            args.blend = str(folder / (args.from_version + ".blend"))
        if (folder / (args.version + ".blend")).exists():
            raise FileExistsError("目标版本已存在，请换一个版本名")
    if kind == "animate":
        need(cfg, "ffmpeg")
        if args.start < 0 or args.end < args.start:
            raise ValueError("请指定有效的起止帧")
        dst = folder / (args.version + ".mp4")
        if dst.exists():
            raise FileExistsError(dst)
        if args.stream:
            args.encoder = str(absolute(cfg["ffmpeg"]))
    if getattr(args, "blend", None):
        source = absolute(args.blend).resolve(strict=True)
        if source.suffix.lower() != ".blend" or not source.is_file():
            raise ValueError("请指定已有的 .blend 文件")
        args.blend = str(source)
        if kind != "patch":
            args.version = source.stem
    if kind == "compare":
        path = (absolute(args.against) if Path(args.against).is_absolute()
                else folder / (leaf(args.against) + ".blend"))
        if not path.is_file() or path.suffix.lower() != ".blend":
            raise FileNotFoundError(path)
        args.against = str(path.resolve())
    if kind == "check-uv":
        if min(args.tiles) < 1001 or not math.isfinite(args.stretch) or args.stretch < 1:
            raise ValueError("请使用有效的 UDIM 编号和不小于 1 的有限伸缩比")
    if kind == "inspect" and args.clearance_to and not args.only:
        raise ValueError("距离检查需要 --only 指定发束或其他待测对象")
    if kind in {"preview", "probe"}:
        if args.box and (not all(map(math.isfinite, args.box)) or args.box[-1] <= 0):
            raise ValueError("--box 需要有限的中心坐标和正的画幅边长")
        if args.size < 4:
            raise ValueError("分辨率太小")
    if kind == "probe":
        args.shots, args.style, args.label, args.sheet = [args.shot], "probe", None, None
    if kind == "preview":
        if (args.beside or args.above) and not args.sheet:
            raise ValueError("--beside 或 --above 需要 --sheet 输出文件名")
        if args.above:
            if len(args.above) != len(args.shots) or any(v.split(":")[0]=="scene" for v in args.shots):
                raise ValueError("--above 每个正交机位需要一张对应的参考图")
            args.above = [str(absolute(f).resolve(strict=True)) for f in args.above]
        args.beside = [str(absolute(f).resolve(strict=True)) for f in args.beside]
        if args.sheet and not args.sheet.lower().endswith(".png"):
            raise ValueError("--sheet 使用 PNG 文件名")
        if args.sheet:
            need(cfg, "ffmpeg")
            if (folder / args.sheet).exists():
                raise FileExistsError(folder / args.sheet)
    result = blender(cfg, folder, vars(args))
    if kind == "preview" and args.sheet:
        inputs = (args.above or args.beside) + result["previews"]
        dst = folder / args.sheet
        params = [arg for f in inputs for arg in ("-i", f)]
        if args.above:
            n, h = len(args.above), args.size
            filters = [f"[{i}:v]scale={h}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
                       f"format=rgb24,pad={h}:{h}:(ow-iw)/2:(oh-ih)/2:color=0xeeeeee,setsar=1[c{i}]"
                       for i in range(2*n)]
            rows = ["".join(f"[c{i}]" for i in range(k,k+n)) for k in (0,n)]
            if n > 1:
                filters.extend(f"{row}hstack=inputs={n}[r{i}]" for i,row in enumerate(rows))
                rows = ["[r0]", "[r1]"]
            filters.append("".join(rows)+"vstack=inputs=2")
            params += ["-filter_complex", ";".join(filters)]
            result["rows"] = [args.above, result["previews"]]
        elif len(inputs) > 1:
            h = result["heights"][0]
            scale = "".join(f"[{i}:v]scale=-1:{h}:flags=lanczos,setsar=1,format=rgb24[c{i}];"
                            for i in range(len(inputs)))
            row = "".join(f"[c{i}]" for i in range(len(inputs)))
            params += ["-filter_complex", scale + row + f"hstack=inputs={len(inputs)}"]
        ffmpeg(cfg, folder, [*params, "-frames:v", "1", dst])
        result["sheet"] = str(dst)
        result["columns"] = [list(pair) for pair in zip(*result["rows"])] if args.above else inputs
    if kind == "animate" and not args.stream:
        ffmpeg(cfg, folder, ["-framerate", str(result["fps"]), "-start_number", str(args.start),
                              "-i", result["pattern"], "-frames:v", str(args.end - args.start + 1),
                              "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264",
                              "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", dst])
        result["movie"] = str(dst)
    return result


if __name__ == "__main__":
    try:
        data = main()
        from commands import validate
        validate(sys.argv[1], data)
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    except (Exception, KeyboardInterrupt) as exc:
        from commands import error
        sys.exit(error(exc))
