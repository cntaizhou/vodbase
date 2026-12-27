"""Argument and file contracts for the reusable asset tools (system Python)."""

import json
import math
from pathlib import Path

WRITES = ("base-import", "base-fit", "face-fit", "shape-transfer", "garment-fit")
OPS = WRITES + ("base-inspect", "base-index", "base-select", "deform-check")


def arguments(key, p, leaf):
    if key == "base-index":
        p.add_argument("--prepare-from", help="从本地源素材目录按目录清单创建缺失母版")
        p.add_argument("--catalog", required=True, help="按版本、角色部位和网格建索引的 JSON 绝对路径")
        p.add_argument("--index", type=leaf, default="library.json")
        return
    if key == "base-select":
        p.add_argument("--target", required=True, help="目标比例与能力要求 JSON")
        p.add_argument("--index", type=leaf, default="library.json")
        return
    if key in ("base-inspect", "base-import"):
        p.add_argument("--source", required=True, help="绝对路径 .blend/.fbx/.glb/.gltf/.vrm")
        p.add_argument("--only", nargs="+", default=[], help="只保留指定网格，骨架与父对象保留")
        p.add_argument("--profile", help="素材映射 JSON，含来源、许可、对象与贴图")
        p.add_argument("--yaw", type=float, help="绕世界 Z 轴旋转角度，VRM 0 默认 180")
    else:
        sel = p.add_mutually_exclusive_group(required=True)
        sel.add_argument("--from-version", type=leaf)
        sel.add_argument("--blend", help="基准 .blend 的绝对路径")
        if key in WRITES:
            p.add_argument("--protect", nargs="+", default=[])
        if key in ("face-fit", "base-fit", "deform-check"):
            p.add_argument("--recipe", required=True, help="参数 JSON 绝对路径")
        if key == "shape-transfer":
            p.add_argument("--donor", required=True, help="含形态键的 .blend 路径或项目版本")
            p.add_argument("--object", required=True)
            p.add_argument("--donor-object")
            p.add_argument("--keys", nargs="+", required=True)
            p.add_argument("--replace", action="store_true")
        if key == "garment-fit":
            p.add_argument("--reference", required=True, help="变形前的身体版本或 .blend 路径")
            p.add_argument("--body", required=True)
            p.add_argument("--garment", required=True, help="当前工程里尚未适配的衣物对象")
            p.add_argument("--max-gap", required=True, type=float, help="允许的最大初始间距，世界单位")
            p.add_argument("--weights", action="store_true", help="从身体重建同名骨骼权重并绑定")
    if key in WRITES:
        p.add_argument("--version", required=True, type=leaf)
    if key == "deform-check":
        p.add_argument("--baseline", help="同拓扑原版 .blend 路径或项目版本，逐边比较新拉伸")
        p.add_argument("--sheet", type=leaf, help="同一对象各测试的正面图 .png")
        p.add_argument("--size", type=int, default=320)
    p.add_argument("--expect", help="预期输入 SHA-256")


def json_object(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} 需要 JSON 对象")
    return data


def index(folder, args, runner):
    config = runner.absolute(args.catalog)
    dst = folder / args.index
    if dst.exists():
        raise FileExistsError(dst)
    if dst.suffix.lower() != ".json":
        raise ValueError("索引使用 .json")
    items = json_object(config).get("models")
    if not items or not isinstance(items, list):
        raise ValueError("需要 models 数组")
    rows = []
    cache = {}
    for item in items:
        version = runner.leaf(item["version"])
        path = folder / (version + ".blend")
        if not path.is_file() and args.prepare_from:
            root = runner.absolute(args.prepare_from)
            source = (root / item["source"]).resolve(strict=True)
            mapping = item["profile"]
            if not source.is_relative_to(root) or source.suffix.lower() not in (
                ".fbx",
                ".blend",
                ".glb",
                ".gltf",
                ".vrm",
            ):
                raise ValueError("清单中源模型路径无效")
            checksum = runner.digest(source)
            if checksum != mapping["sha256"]:
                raise FileExistsError(f"{version} 与清单记录的源文件不同")
            opts = dict(
                command="base-import",
                project=args.project,
                version=version,
                source=str(source),
                blend=str(source) if source.suffix.lower() == ".blend" else None,
                only=[],
                mapping=mapping,
                source_hash=checksum,
                ref=[str(source), str(config)],
            )
            cache[version] = runner.blender(runner.settings(), folder, opts)
        if not path.is_file():
            raise FileNotFoundError(path)
        if version not in cache:
            opts = dict(
                command="base-inspect",
                project=args.project,
                version=version,
                source=str(path),
                blend=str(path),
                only=[],
                source_hash=runner.digest(path),
            )
            cache[version] = runner.blender(runner.settings(), folder, opts)
        record = cache[version]
        inv = record["inventory"]
        if (
            args.prepare_from
            and "profile" in item
            and not any(c.get("sha256") == item["profile"]["sha256"] for c in inv["credits"])
        ):
            raise FileExistsError(f"{version} 是另一个来源的工程，请换目录")
        obj = next((m for m in inv["objects"] if m["name"] == item["object"]), None)
        if not obj:
            raise ValueError(f"{version} 中没有 {item['object']}")
        keys = set(obj["keys"]) - set(obj["empty_keys"])
        features = []
        if obj["armature"]:
            features.append("rig")
        if obj["uv"]:
            features.append("uv")
        for flag, names in item.get("bindings", {}).items():
            if not names or not isinstance(names, list) or not set(names) <= keys:
                raise ValueError(f"{version} 的 {flag} 映射引用了缺失或无位移的形态键")
            features.append(flag)
        rows.append(
            dict(
                {k: v for k, v in item.items() if k != "profile"},
                sha256=record["sha256"],
                features=features,
                ratios=obj["ratios"],
                keys=len(keys),
                vertices=obj["vertices"],
                topology=obj["topology"],
                unweighted=obj["unweighted"],
                weight_sum_outliers=obj["weight_sum_outliers"],
                missing_textures=inv["missing_textures"],
                credits=inv["credits"],
            )
        )
    with dst.open("x", encoding="utf-8") as f:
        json.dump({"models": rows}, f, ensure_ascii=False, indent=2, allow_nan=False)
    return dict(index=str(dst), models=rows)


def select(folder, args, run):
    spec = json_object(run.absolute(args.target))
    if set(spec) - {"role", "ratios", "requires", "pixels"}:
        raise ValueError("只支持 role、ratios、requires、pixels")
    ratios = spec.get("ratios", {})
    if "pixels" in spec:
        px = spec["pixels"]
        if (
            ratios
            or not isinstance(px, dict)
            or not {"width", "height"} <= px.keys()
            or set(px) - {"width", "height", "eyes", "depth"}
        ):
            raise ValueError("请只指定 pixels 的 width、height 和可选的 eyes、depth")
        if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in px.values()):
            raise ValueError("像素尺寸须为正数")
        ratios = {"width_height": px["width"] / px["height"]}
        if "eyes" in px:
            ratios["eye_separation"] = px["eyes"] / px["width"]
        if "depth" in px:
            ratios["depth_height"] = px["depth"] / px["height"]
    if not isinstance(ratios, dict) or any(
        type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in ratios.values()
    ):
        raise ValueError("ratios 需要正数")
    required = spec.get("requires", [])
    if not isinstance(required, list) or not all(isinstance(x, str) for x in required):
        raise ValueError("requires 需要字符串数组")
    rows, skipped = [], []
    for entry in json_object(folder / args.index)["models"]:
        if entry["role"] != spec.get("role", "head"):
            continue
        path = folder / run.leaf(entry["version"] + ".blend")
        missing = sorted(set(required) - set(entry["features"]))
        unknown = sorted(set(ratios) - set(entry["ratios"]))
        if missing or unknown or not path.is_file() or run.digest(path) != entry["sha256"]:
            skipped.append(
                dict(
                    version=entry["version"],
                    missing=missing,
                    unknown=unknown,
                    reason="requirements" if missing or unknown else "missing_or_changed",
                )
            )
            continue
        errors = {k: abs(entry["ratios"][k] / v - 1) for k, v in ratios.items()}
        rows.append(
            dict(entry, blend=str(path), errors=errors, score=sum(errors.values()) / max(len(errors), 1))
        )
    return {
        "matches": sorted(rows, key=lambda x: x["score"]),
        "excluded": skipped,
        "metric": "按指定比例的平均相对误差排序，同分保留库中顺序。仅供选样。",
    }


def prepare(args, folder, absolute, leaf, digest):
    opt = vars(args).copy()
    kind = args.command
    refs = []
    if kind in WRITES and (folder / (args.version + ".blend")).exists():
        raise FileExistsError("目标版本已存在，请另起版本")
    if kind in ("base-import", "base-inspect"):
        source = absolute(args.source)
        if source.suffix.lower() not in {".blend", ".fbx", ".vrm", ".glb", ".gltf"}:
            raise ValueError("不支持的底模格式")
        if args.yaw is not None and not math.isfinite(args.yaw):
            raise ValueError("无效旋转角度")
        opt["source"] = str(source)
        opt["blend"] = str(source) if source.suffix.lower() == ".blend" else None
        opt["version"] = opt.get("version", source.stem)
        if args.profile:
            profile = absolute(args.profile)
            opt["mapping"] = json_object(profile)
            refs.append(str(profile))
            if opt["mapping"].get("sha256") and digest(source) != opt["mapping"]["sha256"]:
                raise FileExistsError("素材与映射记录不匹配")
        refs.append(str(source))
    else:
        source = absolute(args.blend) if args.blend else folder / (args.from_version + ".blend")
        if source.suffix.lower() != ".blend":
            raise ValueError("请指定 .blend 工程")
        opt["blend"] = str(source)
        opt.setdefault("version", source.stem)
    if not source.is_file():
        raise FileNotFoundError(source)
    opt["source_hash"] = digest(source)
    if args.expect and args.expect.lower() != opt["source_hash"]:
        raise FileExistsError("底模已变化")
    if opt.get("recipe"):
        path = absolute(args.recipe)
        opt["params"] = json_object(path)
        refs.append(str(path))
    if kind == "deform-check" and args.sheet:
        if not args.sheet.endswith(".png") or not 32 <= args.size <= 4096:
            raise ValueError("请用 .png，并指定合理的分辨率")
        if (folder / args.sheet).exists():
            raise FileExistsError(args.sheet)
    for name in ("donor", "reference", "baseline"):
        if opt.get(name):
            value = opt[name]
            path = absolute(value) if Path(value).is_absolute() else folder / (leaf(value) + ".blend")
            if not path.is_file():
                raise FileNotFoundError(path)
            if path.suffix.lower() != ".blend":
                raise ValueError("只接受 .blend")
            opt[name] = str(path)
            refs.append(str(path))
    opt["ref"] = refs
    return opt
