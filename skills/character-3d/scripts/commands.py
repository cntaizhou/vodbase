"""CLI discovery is built from the argparse definitions, without opening Blender."""
import json
import sys

S, N, I, O, A, B = "string", "number", "integer", "object", "array", "boolean"
status = {1:"execution", 2:"input", 3:"not_found", 4:"conflict", 5:"dependency", 130:"interrupted"}
scene = dict(blend=S, blender=S, sha256=S, meshes=I, bones=I, actions=I)
changes = dict(base=S, base_sha256=S, diff={"added":[S], "removed":[S],
                                           "changed":O, "violations":[S]})
COMMANDS = {
    "tools": ("定位配置与可执行文件", "read", dict(root=S, config=S, python=S, tools=O, available=O, setup=S)),
    "budget": ("检查活动文档预算", "read", {}),
    "capabilities": ("查询命令和 JSON 合同", "read", dict(version=I, commands=O, errors=O)),
    "init": ("初始化独立项目目录和待办", "create", dict(project=S, script=S, todo=S)),
    "guide-index": ("为手册 PDF 或 book.json 建索引", "create",
                    dict(index=S, pages=I, figures=I, sha256=S, mode=S, needs_visual=[I])),
    "guide-find": ("按关键词、页码或图号查手册", "read",
                   dict(source=S, sha256=S, edition=S, mode=S, needs_visual=[I], total=I,
                        hits=[dict(page=I, id=S, title=S, excerpt=S, figures=[O], **{"url?":S})])),
    "reference": ("抽取视频参考帧", "create", dict(images=[S])),
    "overlay": ("把固定原画曲线叠到同机位模型图，按需比较实测边缘", "create",
                dict(overlay=S, image=S, source=S, guide_sha256=S, image_sha256=S,
                     size=[I], registration=O, curves=O, marks=O, scope=S)),
    "build": ("从项目源码新建工程", "create", dict(**scene, script=S, refs=[S])),
    "preview": ("重开工程并输出预览", "create", dict(**scene, previews=[S], heights=[I], box="array|null",
                                                  style=S, diagnostic=O, shots=[S], size=I,
                                                  **{"sheet?":S, "columns?":A, "rows?":[[S]]})),
    "animate": ("渲染无声动画", "create", dict(**scene, movie=S, fps=N, frames=I)),
    "deliver": ("复制单个成品文件", "create", dict(source=S, copy=S)),
    "inspect": ("查看磁盘工程的部件、材质及资源", "read",
                dict(**scene, objects=[dict(name=S,type=S)], images=[dict(state=S)], frame=I,
                     history=[O], camera="string|null", scope=S)),
    "probe": ("按预览左上角像素定位表面", "read",
              dict(**scene, hits=[dict(object=S,face=I,triangle=I,world=[N],distance=N,
                                       uv=O, textures=[O],material="string|null",alpha_hint="number|null")],
                   resolution=[I], pixel=[I], origin=[N], direction=[N], skipped=[S],
                   shot=S, frame=I, box="array|null", scope=S)),
    "check-uv": ("检查求值后三角形的贴图坐标", "read",
                 dict(**scene, objects=[dict(name=S,type=S, materials=[O], **{"layers?":[
                     dict(name=S,measured=I,nonfinite=O,degenerate_uv=O,outside=O,cross_tile=O,
                          stretched=O,max_ratio="number|null",render=B)]})], frame=I,
                      tiles=[I], stretch=N, metric=S, scope=S, checked=I)),
    "compare": ("对比基准和候选，列出保护项差异", "read", dict(**scene, **changes)),
    "patch": ("在指定基准上执行局部脚本并另存", "create", dict(**scene, **changes, entry=O)),
    "base-inspect": ("检查外部底模拓扑、骨架、权重、纹理、形态键", "read", dict(source=S, sha256=S, inventory=O)),
    "base-import": ("整理底模和授权，另存可编辑工程", "create", dict(**scene, inventory=O, entry=O)),
    "base-select": ("按实际头部比例和功能筛选本地母版", "read", dict(matches=[O], excluded=[O], metric=S)),
    "base-index": ("重开底模，测量比例并核验功能映射", "create", dict(index=S, models=[O])),
    "deform-check": ("在临时会话实测表情和骨骼变形", "read", dict(**scene, tests=[O], passed=B)),
}
for name, purpose in (("base-fit","按身材参数调整身体和骨架"), ("face-fit","同步调整脸型、表情与眼骨"),
                      ("shape-transfer","将同拓扑形态差应用到新版网格"), ("garment-fit","按身体表面位移和权重适配衣物")):
    COMMANDS[name] = (purpose, "create", dict(**scene, **changes, entry=O, applied=O))


def schema(spec):
    if isinstance(spec, list):
        return {"type": A, "items": schema(spec[0])}
    if isinstance(spec, dict):
        return {"type": O, "required": [k for k in spec if not k.endswith("?")],
                "properties": {k.rstrip("?"): schema(v) for k,v in spec.items()}}
    return {"type": spec.split("|") if "|" in spec else spec}


def describe(parsers):
    info = {}
    for key, parser in parsers.items():
        purpose, effect, spec = COMMANDS[key]
        groups = [g._group_actions for g in parser._mutually_exclusive_groups]
        args = [{"name": a.option_strings[0] if a.option_strings else a.dest, "required": a.required,
                 "nargs": a.nargs, "default": a.default, "choices": a.choices,
                 "type": {int:I,float:N}.get(a.type,B if a.nargs==0 else S), "help": a.help}
                for a in parser._actions if a.dest != "help"]
        output = schema(spec)
        if key == "budget":
            output["additionalProperties"] = {"type":I}
        info[key] = {"purpose": purpose, "effect": effect, "arguments": args,
                     "exclusive": [{"fields": [a.dest for a in g], "required": group.required}
                                   for g, group in zip(groups, parser._mutually_exclusive_groups)],
                     "result": output}
    return {"version":1, "commands":info, "errors":status}


def validate(key, result):
    def check(spec, value, path):
        if isinstance(spec, dict):
            if not isinstance(value, dict):
                raise TypeError(path)
            for name, child in spec.items():
                if name.endswith("?") and name[:-1] not in value:
                    continue
                name = name.rstrip("?")
                check(child, value[name], path+"."+name)
        elif isinstance(spec, list):
            if not isinstance(value, list):
                raise TypeError(path)
            for i, row in enumerate(value):
                check(spec[0], row, f"{path}[{i}]")
        else:
            types = {S:(str,), I:(int,), O:(dict,), A:(list,), N:(float,int), B:(bool,), "null":(type(None),)}
            if not any(type(value) in types[t] for t in spec.split("|")):
                raise TypeError(f"{path}: {spec} required")
    check(COMMANDS[key][2], result, key)


class DependencyError(RuntimeError):
    pass


def error(exc):
    code = next((code for typ, code in ((ValueError,2), (FileNotFoundError,3),
                (FileExistsError,4), (DependencyError,5), (KeyboardInterrupt,130))
                 if isinstance(exc, typ)),1)
    print(json.dumps({"error":str(exc), "kind":status[code], "exit":code,
                      "command":sys.argv[1] if len(sys.argv)>1 else None}, ensure_ascii=False), file=sys.stderr)
    return code
