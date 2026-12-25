from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.paths import ROOT, SKILLS
from models.catalog import catalog_models
from models.store import effective_models, pick_vision_models, provider_keys

CACHE = ROOT / "data" / "capabilities.json"
_SNAPSHOT: dict[str, Any] = {}
_FINGERPRINT = ""


def _skill_name(text: str, path: Path) -> str:
    name = ""
    lines = text.splitlines()
    body = lines
    if lines and lines[0].strip() == "---":
        end = next((index for index, line in enumerate(lines[1:], 1) if line.strip() == "---"), 0)
        front = lines[1:end] if end else []
        body = lines[end + 1 :] if end else lines[1:]
        for line in front:
            if line.lower().startswith("name:"):
                name = line.split(":", 1)[1].strip().strip("\"'")
                break
    if not name or set(name) <= {"-"}:
        name = next((line.strip("# ").strip() for line in body if line.strip() and set(line.strip()) > {"-"}), "")
    if not name or set(name) <= {"-"}:
        name = path.parent.name
    return name[:40]


def _skill_items() -> list[dict[str, Any]]:
    items = []
    if not SKILLS.exists():
        return items
    for path in sorted(SKILLS.rglob("SKILL.md")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        first = _skill_name(text, path)
        incomplete = len(text.strip()) < 40
        items.append(
            {
                "id": str(path.parent.relative_to(SKILLS)).replace("\\", "/"),
                "name": first,
                "kind": "技能",
                "can": first[:80],
                "fit": "按技能说明用于对应制作环节",
                "limits": "不能绕开调度规则，也不能让用户选工具",
                "depends": "说明文件",
                "input": "当前步骤已有的项目文件",
                "output": "这一环节的结果",
                "fallback": "说明不完整时仍按原调度规则执行",
                "doc": str(path.relative_to(ROOT)).replace("\\", "/"),
                "status": "说明不完整" if incomplete else "可用",
                "changes_route": False,
            }
        )
    return items


def builtin_items() -> list[dict[str, Any]]:
    return [
        {
            "id": "writer",
            "name": "编剧",
            "kind": "功能",
            "can": "根据想法或小说写出策划和剧本",
            "fit": "宣传广告、微短剧、海报、连环画和社媒视频",
            "limits": "确认剧本前不能往后正式生成",
            "depends": "文本推理模型",
            "input": "想法或小说",
            "output": "策划.md、剧本.md",
            "fallback": "模型失败时用中文说明原因",
            "doc": "writer/engine.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "character-3d",
            "name": "角色三维",
            "kind": "开源项目",
            "can": "按角色定妆图在后台用 Blender 做成可编辑三维角色，并给出头部和全身多角度渲染图",
            "fit": "剧情影像、动画动漫等需要固定角色形象的作品。接在角色定妆之后、生成镜头之前",
            "limits": "不代替 Unique3D，也不单独成为一条画面路线。用户先确认头部，再确认全身",
            "depends": "character-3d、character-rig-craft、本机 Blender。优先使用 runtime/blender 便携版",
            "input": "角色定妆图",
            "output": "可编辑工程、绑骨结果、多角度渲染图，并写入品牌与角色资产库",
            "fallback": "没有 Blender 或三维失败时，改用原来的二维定妆和连戏锁，不中断作品",
            "doc": "skills/character-3d/SKILL.md",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "storyboard",
            "name": "分镜和试看",
            "kind": "功能",
            "can": "按确认稿写分镜并做出试看",
            "fit": "确认剧本之后",
            "limits": "用户确认预览前不能正式生成",
            "depends": "调度规则、试看档出图",
            "input": "确认稿",
            "output": "分镜和预览",
            "fallback": "单个镜头失败可重做该镜头",
            "doc": "pipeline/project.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "dispatch",
            "name": "画面调度",
            "kind": "功能",
            "can": "按已写好的规则给镜头指定画面路线",
            "fit": "所有作品",
            "limits": "陈景天不能改路线，也不能让用户选工具",
            "depends": "分镜.json",
            "input": "镜头类型和作品类型",
            "output": "镜头任务",
            "fallback": "失败后走已写好的备用路线",
            "doc": "pipeline/dispatch.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "voice",
            "name": "配音",
            "kind": "功能",
            "can": "试听、锁定音色、正式配音",
            "fit": "正式画面之后",
            "limits": "没锁定音色不能正式配音；配音不能拉长镜头",
            "depends": "本机配音",
            "input": "确认稿旁白或对白",
            "output": "旁白音频",
            "fallback": "没有可用音色时用中文说明，不假装已配音",
            "doc": "pipeline/voice.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "vision",
            "name": "看图校对",
            "kind": "功能",
            "can": "对照分镜、剧本和视觉设定检查画面，必要时自动修正并复核",
            "fit": "预览、正式画面和返工之后",
            "limits": "同一镜头最多自动修正和复核 2 轮；没有看图模型时不做画面内容校对",
            "depends": "能看图的模型。联通尽量先用。成片档推荐 doubao-seed-evolving，试看档推荐 deepseek-flash。不用 deepseek-v4-pro。",
            "input": "镜头静帧或片段抽帧",
            "output": "校对记录",
            "fallback": "没有能看图的模型时，界面说明没有做画面内容校对",
            "doc": "pipeline/vision_review.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "command-api",
            "name": "指挥接口",
            "kind": "功能",
            "can": "外部陈景天机器人通过本机接口或命令行，把用户的话交给同一个陈景天和同一个调度器",
            "fit": "离开网页后继续新建、修改、确认、问进度、叫停和继续",
            "limits": "每次调用都要带访问密钥。确认点不能跳过。一个密钥只能操作对应账号的作品",
            "depends": "本机服务、config/agent.local.json",
            "input": "用户的话和作品名",
            "output": "中文回复、当前步骤、确认点、预览和成片位置",
            "fallback": "不带密钥或密钥不对时拒绝",
            "doc": "README.md",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "director-presets",
            "name": "导演预设",
            "kind": "功能",
            "can": "按索引查找导演风格、布光、机位和美学配方，选定后写入全片风格锁定",
            "fit": "建项目或写视觉设定时。也可以不选，不选时按作品类型取基线",
            "limits": "先读索引，只在用户点名或按类型推荐时再读单张卡片。提示词只写看得见的结果。确认点不能跳过",
            "depends": "presets/index.json",
            "input": "作品类型，或用户点名的风格",
            "output": "视觉设定里的全片风格锁定",
            "fallback": "没有点名时用作品类型基线",
            "doc": "presets/index.json",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "anti-crash",
            "name": "防翻车纪律",
            "kind": "功能",
            "can": "把资产描述词、母板、正向提示词和校对返工规则接到定妆、首帧和看图校对",
            "fit": "视觉设定、定妆、首帧和看图校对返工",
            "limits": "同一镜头最多自动修正和复核 2 轮。不新增确认点",
            "depends": "presets/rules/anti-crash.md",
            "input": "分镜、视觉设定和校对问题",
            "output": "改写后的提示词和校对记录",
            "fallback": "校对没有完成时留下中文说明",
            "doc": "presets/rules/anti-crash.md",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "jianying-draft",
            "name": "剪映草稿导出",
            "kind": "功能",
            "can": "成片确认后，按镜头、配音、配乐、音效和校对后的字幕写出可选的剪映草稿",
            "fit": "第 7 步导出。默认不勾选，不代替现有成片交付",
            "limits": "确认成片前不能导出。默认不写入剪映草稿库。剪映运行中时不能装进本机剪映。确认点不能跳过",
            "depends": "pyJianYingDraft 0.3.1",
            "input": "已确认成片的分镜、无字幕镜头、配音和校对字幕",
            "output": "作品导出目录里的剪映草稿和说明",
            "fallback": "剪映未安装、组件没装好或草稿没有做成时给出说明，原来的成片导出不受影响",
            "doc": "pipeline/jianying_draft.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "style-templates",
            "name": "风格模板库",
            "kind": "功能",
            "can": "按分类、主题、类型、画幅和标签筛选风格提示词模板，查看、复制，并套用到新作品或某个镜头",
            "fit": "社媒视频，以及其他分类需要风格参考时",
            "limits": "先查索引，只读取命中的少数几条全文。套用仍由用户决定。确认点不能跳过。图片模板不当成视频成片",
            "depends": "templates/style/index.json",
            "input": "主题、画幅、标签或关键词",
            "output": "模板标题、理由和提示词摘要",
            "fallback": "索引没有对上时说明没有找到，并请用户换个说法",
            "doc": "templates/style/index.json",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "hyperframes",
            "name": "画面包装",
            "kind": "开源项目",
            "can": "把静帧和确认过的字包装成镜头",
            "fit": "当前宣传广告、微短剧和社媒视频画面",
            "limits": "确认过的字只由后期叠上",
            "depends": "HyperFrames 命令行",
            "input": "静帧和分镜文字",
            "output": "镜头视频",
            "fallback": "包装失败时记录原因",
            "doc": "skills/hyperframes",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "assets",
            "name": "数字资产库",
            "kind": "功能",
            "can": "管理本作品的角色、场景、道具和连戏锁，编辑提示词资产并链接定妆图",
            "fit": "确认剧本后的全部作品类型",
            "limits": "资产描述逐字复用到后面提示词，换装或受伤另建资产；确认点不能跳过",
            "depends": "作品目录和 library/",
            "input": "剧本、视觉设定、定妆图",
            "output": "locked_assets 提示词资产和连戏锁",
            "fallback": "没有定妆图时保留文字资产，不假装已有角色参考",
            "doc": "pipeline/workspace.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "previs",
            "name": "白模预演",
            "kind": "功能",
            "can": "按分镜生成白模搭景、走位和机位预演帧，写入作品目录",
            "fit": "需要先看走位和机位的剧情、广告和社媒镜头",
            "limits": "只作预演参考，不代替正式画面和确认点；没有 Blender 时改用二维定妆和分镜试看",
            "depends": "分镜和本机 Blender（可选）",
            "input": "分镜.json 和角色定妆",
            "output": "预演.md、预演.json 和预演帧",
            "fallback": "没有 Blender 时用平面临时白模预演帧并写明回退",
            "doc": "pipeline/previs.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "canvas",
            "name": "画布编排",
            "kind": "功能",
            "can": "节点表示能力、资产或镜头，连线表示引用，可定位镜头和整组重跑",
            "fit": "进阶用户手动组合和局部重跑",
            "limits": "确认预览前不能整组重跑；和分镜共用同一份作品数据",
            "depends": "Vue Flow、分镜.json",
            "input": "分镜和资产",
            "output": "画布.json",
            "fallback": "画布不可用时仍可在分镜台逐镜修改",
            "doc": "app/web/src/components/stations/CanvasStation.vue",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "timeline",
            "name": "剪辑时间线与粗剪",
            "kind": "功能",
            "can": "按镜头调整顺序和时长，查看画面、配音和字幕轨，重剪和看成片",
            "fit": "分镜和正式画面之后",
            "limits": "改时间线后要重新确认预览和成片；确认点不能跳过",
            "depends": "pipeline/assemble.py、ffmpeg-skill",
            "input": "分镜和镜头媒体",
            "output": "剪辑单.md 和成片",
            "fallback": "ffmpeg-skill 接不通时改用本机 FFmpeg",
            "doc": "pipeline/assemble.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "subtitles",
            "name": "字幕时间轴与校对",
            "kind": "功能",
            "can": "生成字幕时间轴，校对字、时间和断句，确认后烧录",
            "fit": "正式配音之后",
            "limits": "确认校对前不把字幕烧进画面",
            "depends": "FunASR、确认稿",
            "input": "旁白音频和确认稿",
            "output": "字幕/中文.srt 和校对记录",
            "fallback": "FunASR 不可用时按确认稿和镜头时长排出字幕",
            "doc": "pipeline/subtitles.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "multilang",
            "name": "多语言译制",
            "kind": "功能",
            "can": "把校对后的字幕翻译成所选语言，另写单独的 SRT 字幕文件，并可生成外语配音版",
            "fit": "成片或字幕完成后的海外和多语言版本",
            "limits": "外语配音当前只支持中文和英文（本机环境验证过），其他语言先出翻译字幕；模型不支持时说明原因",
            "depends": "已配置文本模型、校对后的字幕、本机 GPT-SoVITS",
            "input": "校对后的字幕",
            "output": "字幕/{语言}.srt 和 outputs/作品编号/multilang/成片-{语言}.mp4",
            "fallback": "翻译或配音失败时说明原因，不假装已完成",
            "doc": "pipeline/studio_extra.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "multilang-onscreen",
            "name": "画面文字多语言重排",
            "kind": "功能",
            "can": "把海报、连环画和分镜每页/每镜的画面文字翻译成所选语言，再用本机 Pillow 和自带字体重排到原页面或素纸底生成预览页",
            "fit": "海报、连环画换语言后的文字重排；已有分镜静帧换语言预览",
            "limits": "只做本机页面文字替换预览，不是完整 OCR 漫画重绘；翻译条数和页面文字不一致时不入库，复杂文种字形以自带字体为准",
            "depends": "已配置文本模型、分镜或页面文字",
            "input": "分镜/页面画面文字和原静帧（可选）",
            "output": "outputs/作品编号/multilang/{语言}/page-{镜头号}.png",
            "fallback": "没有静帧或翻译失败时说明原因，不假装已完成",
            "doc": "pipeline/studio_extra.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "three-showcase",
            "name": "立体内容 3D 展示",
            "kind": "功能",
            "can": "为立体内容的 3D 场景和产品展示生成三个展示视角",
            "fit": "立体内容的场景和产品展示子类",
            "limits": "确认剧本后才能生成；3D 角色仍走角色三维流程，确认头部和全身",
            "depends": "本机 Blender（可选）",
            "input": "确认后的场景或产品展示方案稿",
            "output": "立体展示/视图-1 到 3.png",
            "fallback": "没有 Blender 时生成平面示意并写明回退",
            "doc": "pipeline/blender/showcase_blockout.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "bgm-sfx",
            "name": "配乐与音效",
            "kind": "功能",
            "can": "上传配乐和音效素材，配乐循环铺满并压低音量，音效按设定时间放进成片",
            "fit": "校对付字幕后重新烧进成片时",
            "limits": "不改变确认点和时长；重新烧录成片时才混入",
            "depends": "本机 FFmpeg",
            "input": "配乐和音效文件",
            "output": "混入配乐音效的成片",
            "fallback": "混音失败时保留原成片并说明原因",
            "doc": "pipeline/voice.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "intake",
            "name": "开始创作导入（小说、现成剧本、客户简报、品牌植入、印刷规格）",
            "kind": "功能",
            "can": "支持想法、导入小说（.txt/.md/.docx，长篇小说分章读取）、导入现成剧本或文案；宣传广告从客户简报开始；剧情影像和动画动漫可填品牌植入；海报和连环画可填印刷尺寸和出血",
            "fit": "开始创作和编剧阶段",
            "limits": "导入稿没确认前不能正式生成；没填植入不植入；没填印刷尺寸不导出印刷 PDF 也不编造毫米数",
            "depends": "本机文件读取（txt/md/docx 不需要额外依赖）",
            "input": "想法、小说、现成稿、客户简报、植入要求、印刷规格",
            "output": "输入.md、导入稿.md、策划.md、剧本.md 和印刷稿.pdf",
            "fallback": "docx 解析失败时说明原因，改用 txt/md",
            "doc": "pipeline/intake.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "motion-canvas",
            "name": "Motion Canvas 代码动画",
            "kind": "代码动画引擎",
            "group": "代码动画引擎",
            "can": "用代码做动态图表、数据故事、片头字卡与产品功能演示，输出 MP4",
            "fit": "宣传广告、社媒视频、动画动漫",
            "limits": "只借鉴 animation-skills 的 MIT 功能，不硬拷外部源码；需要 Node 运行时和无头渲染器，未就绪时不假装出片",
            "depends": "Node 22+、motion-canvas 渲染器、无头渲染环境、ffmpeg",
            "input": "镜头描述、时长、画幅、主色和参数",
            "output": "动态图表、数据故事、片头字卡或功能演示 MP4",
            "fallback": "运行时未就绪时保留方案和参数，可退回 HyperFrames 静帧包装",
            "doc": "pipeline/code_animation.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "threejs",
            "name": "Three.js 三维代码动画",
            "kind": "代码动画引擎",
            "group": "代码动画引擎",
            "can": "用代码做产品 360° 展示、3D 片头、粒子与程序化场景，输出 MP4",
            "fit": "立体内容、宣传广告",
            "limits": "只借鉴 animation-skills 的 MIT 功能，不硬拷外部源码；需要 Node、three 和无头渲染环境",
            "depends": "Node 22+、three、无头渲染环境、ffmpeg",
            "input": "三维场景描述、环绕角度、时长、画幅",
            "output": "产品 360°、3D 片头或程序化场景 MP4",
            "fallback": "运行时未就绪时保留方案，可退回 Blender 展示视图或静帧包装",
            "doc": "pipeline/code_animation.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "manim",
            "name": "Manim 数学科普动画",
            "kind": "代码动画引擎",
            "group": "代码动画引擎",
            "can": "用代码做数学、物理、算法和知识科普动画，输出 MP4",
            "fit": "动画动漫、社媒视频",
            "limits": "只借鉴 animation-skills 的 MIT 功能，不硬拷外部源码；需要 Python 和 manim 模块",
            "depends": "Python 3.11+、manim、ffmpeg",
            "input": "科普主题、时长、清晰度、帧率",
            "output": "知识科普动画 MP4",
            "fallback": "未安装 manim 时保留方案，可退回静帧加包装路线",
            "doc": "pipeline/code_animation.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "wgpu-shaders",
            "name": "WebGPU 着色器程序化视觉",
            "kind": "代码动画引擎",
            "group": "代码动画引擎",
            "can": "用 GPU 着色器做程序化光影、流体与背景视觉，输出 MP4",
            "fit": "立体内容、宣传广告、社媒视频",
            "limits": "只借鉴 animation-skills 的 MIT / Apache-2.0 功能，不硬拷外部源码；需要 WebGPU 可用环境和无头渲染",
            "depends": "Node 22+、WebGPU 运行时、无头渲染环境、ffmpeg",
            "input": "着色器效果、主色、时长、画幅",
            "output": "程序化光影、流体或背景视觉 MP4",
            "fallback": "没有可用 GPU 渲染器时保留方案并说明原因",
            "doc": "pipeline/code_animation.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "art-styles",
            "name": "原创画风预设库",
            "kind": "功能",
            "can": "按媒介和标签筛选原创画风预设，套用到当前作品分镜与出图提示词，并可保存自定义画风",
            "fit": "动画动漫、平面作品、宣传广告、社媒视频和资产库",
            "limits": "预设和预览图由千幕原创生成或用户上传，不拷贝外部仓库图片和原文案；不替代确认点",
            "depends": "本机 Pillow",
            "input": "媒介、色板、材质光影、风格提示词模板",
            "output": "画风预设.md 和写入分镜的 still_prompt_extra",
            "fallback": "预览图生成失败时显示文字卡片",
            "doc": "pipeline/art_styles.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "asset-library",
            "name": "工作台资产库",
            "kind": "功能",
            "can": "保存和上传可复用的品牌标识、品牌主色、字体，以及角色、场景、道具、服装、音乐素材；可从作品定妆、三维图和分镜静帧导入",
            "fit": "工作台资产库入口和数字资产台",
            "limits": "按账号隔离；按客户筛选避免客户素材串用；只读引用 library/characters 和 voices",
            "depends": "本机文件存储",
            "input": "品牌元素、素材文件或作品已有资产",
            "output": "library/library/{账号}/ 下的素材和索引",
            "fallback": "导入失败时说明原因",
            "doc": "pipeline/asset_library.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "ad-versions",
            "name": "广告多时长多画幅版本",
            "kind": "功能",
            "can": "同一条已确认广告一次导出 15 秒和 30 秒以及横、竖、方画幅，导出前检查竖屏安全区，可复用已确认的品牌标识、片尾和行动号召",
            "fit": "宣传广告",
            "limits": "成片未确认不能导出；成片时长不够时不编造或循环填充；竖屏安全区按比例检查，不写具体平台像素",
            "depends": "本机 FFmpeg、资产库品牌素材",
            "input": "确认后的成片、时长、画幅、品牌复用设置",
            "output": "outputs/local/{pid}/ad/ 下的多个版本",
            "fallback": "某个时长不够时跳过并说明原因",
            "doc": "pipeline/ad_versions.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "novel-analysis",
            "name": "小说分析",
            "kind": "功能",
            "can": "按已分好的章节逐章分析小说（超长章节分段），抽取人物、人物关系、情节线、场景、关键事件后合并全书结果，并给出适合先改编的章节范围",
            "fit": "导入小说后、写策划前或编剧阶段回看",
            "limits": "只依据原文不编造；某章模型失败或超过分析上限时如实写成待核对，不写成已分析全书；没有调通模型时只列章节和原文称呼；分析结果不代替确认剧本",
            "depends": "已配置文本模型、导入的小说或章节",
            "input": "小说原文或章节列表",
            "output": "作品记录里的 novel_analysis、小说分析.md、小说分析.json",
            "fallback": "模型不可用时用章节标题和开头摘要，并提示待核对",
            "doc": "pipeline/novel_analysis.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "live-media",
            "name": "上传实拍用于指定镜头",
            "kind": "功能",
            "can": "给分镜台某一镜上传实拍视频，按该镜画幅和时长裁切后用于这一镜",
            "fit": "影视公司项目里已有实拍素材并指定用到哪一镜",
            "limits": "上传后要重新试看、重新确认预览和成片；不能跳过成片确认",
            "depends": "本机 FFmpeg",
            "input": "分镜镜头和实拍视频文件",
            "output": "shots/{镜头}/live.*，试看和正式画面里使用这份实拍",
            "fallback": "实拍处理失败时保留原镜头提示词路线",
            "doc": "pipeline/project.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "story-units",
            "name": "按场次、按集、按页推进与分场表",
            "kind": "功能",
            "can": "电影按场次、微短剧和电视剧按集、连环画按页推进；先完成当前段再进入下一段；电影和平面各段确认后合成整稿再看整片；导出分场表、对白表、角色表",
            "fit": "电影、电视剧、微短剧、动画动漫、连环画、海报",
            "limits": "没确认的分段不能拿去正式生成；已确认分段保留结果，后面失败从失败处继续；各段确认不代替整片确认",
            "depends": "作品分段记录",
            "input": "每一段的分段稿和确认状态",
            "output": "整片.md、outputs/作品编号/表格/分场表.md、对白表.md、角色表.md",
            "fallback": "分段失败时保留已确认段，可回到失败段继续",
            "doc": "pipeline/units.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "print-pdf",
            "name": "印刷 PDF 导出（带出血）",
            "kind": "功能",
            "can": "海报和连环画填写印刷尺寸和出血后，按填写的尺寸导出带出血的印刷 PDF",
            "fit": "需要印刷的海报和连环画",
            "limits": "没填印刷尺寸不导出，不编造毫米数；成片未确认不能导出",
            "depends": "本机 Pillow 和内置 PDF 写出",
            "input": "成片图、印刷尺寸和出血（毫米）",
            "output": "outputs/作品编号/印刷稿.pdf",
            "fallback": "没有可用成片图时说明原因",
            "doc": "pipeline/print_pdf.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "async-lines",
            "name": "异步并行线路与显卡排队",
            "kind": "功能",
            "can": "把互不依赖的步骤放进后台并行线与显卡排队，界面显示每条线路进度，可取消排队或当前线路",
            "fit": "预演、3D 展示、多语言翻译、外语配音等独立步骤",
            "limits": "不编造并发数量；需显卡的线路按顺序排队；有先后依赖的步骤仍按顺序；不能跳过确认点；磁盘不够时停止新任务",
            "depends": "本机后台线程与显卡队列",
            "input": "当前作品可执行的任务",
            "output": "线路进度和结果写回作品文件",
            "fallback": "一条线路失败不影响其他线路，失败原因显示在进度里",
            "doc": "pipeline/lines.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "job-delivery",
            "name": "接活、报价与交付",
            "kind": "功能",
            "can": "记录客户、截止日期、交付范围、约定修改次数和接活状态，粗报价和费用清单，标记已交付并保存快照，打交付包，归档和复制作品",
            "fit": "从立项到交付的全流程",
            "limits": "超过约定修改次数只提示不自动改稿；归档不是删除也不是回收站；已交付快照不被后续修改覆盖",
            "depends": "本机文件操作和压缩",
            "input": "成片、字幕、费用记录和接活信息",
            "output": "交付记录.json、费用清单.md、交付包 zip",
            "fallback": "打包失败时说明原因，已导出的成片和文件保留",
            "doc": "pipeline/jobs.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "delivery",
            "name": "多平台规格与审片页",
            "kind": "功能",
            "can": "把确认后的成片导出为 16:9、9:16、1:1、4:3、3:4 多规格，并生成审片页",
            "fit": "确认成片之后",
            "limits": "成片未确认前不能导出；不代替成片确认",
            "depends": "本机 FFmpeg",
            "input": "确认后的成片",
            "output": "outputs/作品编号/platform/ 下的多规格文件和审片页/index.html",
            "fallback": "FFmpeg 不可用时说明原因",
            "doc": "pipeline/studio_extra.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "postiz",
            "name": "海外发布（Postiz）",
            "kind": "功能",
            "can": "在成片确认、宣发确认并导出之后，由作品所有者核对帖子，把已确认宣发内容交给本机自托管 Postiz 存草稿、立即发布或排期",
            "fit": "已确认并导出的宣发内容的海外发帖和排期",
            "limits": "只做发帖和排期，不是广告买量；宣发确认不等于已经发布；审阅人不能确认发布或排期；没有抖音、小红书、B 站、视频号通道，不接国内非官方上传",
            "depends": "本机 Docker、Postiz 官方容器（PostgreSQL + Redis + Temporal）和 Postiz API 密钥",
            "input": "已确认成片和已导出的宣发文件",
            "output": "Postiz 草稿/已发布/已排期帖子；作品记录 postiz_posts",
            "fallback": "Postiz 未启动、未填密钥或未连接频道时说明原因，不假装已经发布",
            "doc": "pipeline/postiz.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "ai-video",
            "name": "AI 生视频（联通元景 / 火山 Seedance / Vidu）",
            "kind": "功能",
            "can": "先出首帧再交给已启用且有密钥的视频模型，按试看档/成片档顺序回落后轮询任务、下载并裁成镜头规格；画面生成台可逐镜试看或正式重做",
            "fit": "需要 AI 生视频的镜头；也可在画面生成台对单镜强制指定",
            "limits": "视频模型失败时保留首帧做成缓慢推拉并在镜头记录写明回落；正式重做会作废成片确认并要重新看成片",
            "depends": "模型管理中已启用且有密钥的联通元景 / 火山方舟 / Vidu 视频模型",
            "input": "镜头提示词、可选首帧、镜头时长与画幅",
            "output": "shots/<镜头号>/final.mp4 或 preview.mp4；镜头任务.json 记录 video_model 与 engine",
            "fallback": "视频模型都失败时用首帧加缓慢推拉（HyperFrames）做成这一镜",
            "doc": "pipeline/video.py",
            "status": "可用",
            "changes_route": True,
        },
        {
            "id": "model-viewer",
            "name": "三维预览（model-viewer）",
            "kind": "功能",
            "can": "在三维资产台拖动旋转、缩放查看角色 GLB 模型；Blender 建模后导出角色.glb 供页面预览",
            "fit": "三维角色确认与展示；不代替头部和全身渲染图确认",
            "limits": "只做预览，不生成模型；没有 GLB 时不显示预览",
            "depends": "@google/model-viewer、Blender 导出的角色.glb",
            "input": "角色/角色.glb",
            "output": "页面内三维预览",
            "fallback": "没有 GLB 时继续用头部/全身渲染图和 Blender 展示帧",
            "doc": "app/web/src/components/stations/CharacterStation.vue",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "motion-prompt",
            "name": "运镜与动效术语库（motion-prompt）",
            "kind": "功能",
            "can": "写分镜和视频提示词时带上标准运镜术语（264 条，中英对照）",
            "fit": "分镜提示词、视频提示词.md 每个镜头附术语参考",
            "limits": "只做术语参考，不生成画面",
            "depends": "references/motion-prompt/terms.json（MIT 本地副本）",
            "input": "确认稿或镜头运镜描述",
            "output": "分镜提示词里的术语提示、视频提示词.md 术语参考",
            "fallback": "术语文件缺失时不影响分镜生成",
            "doc": "pipeline/motion_prompt.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "local-fonts",
            "name": "本机三套字体（阿里巴巴普惠体 / MiSans / OPPO Sans）",
            "kind": "功能",
            "can": "检测本机已安装的三套可商用字体；已安装时界面与导出优先使用，未安装时改用自带 6 套字体",
            "fit": "界面与导出字体；授权说明按实际用到的字体写明",
            "limits": "字体文件不随千幕分发、不放进 assets/fonts/、不提交 Git；没有安装时不使用",
            "depends": "本机字体目录已安装对应字体",
            "input": "本机已安装字体",
            "output": "界面与导出的字体选择；授权说明",
            "fallback": "未安装时使用自带 6 套 SIL OFL 1.1 字体",
            "doc": "pipeline/fonts.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "promo-clips",
            "name": "宣发片段（预告片 / 切片）",
            "kind": "功能",
            "can": "成片确认后按起止镜头或时间范围裁剪预告片/切片，保存到作品「宣发」文件夹并可供海外发布使用",
            "fit": "成片确认后、导出交付前的宣发",
            "limits": "成片未确认或没有可播放成片时不做；成片确认作废时宣发确认与片段记录同步作废",
            "depends": "本机 FFmpeg、已确认成片",
            "input": "已确认成片与分镜时长",
            "output": "作品「宣发」文件夹里的 mp4 与 promo_clips 记录",
            "fallback": "FFmpeg 不可用时说明原因，不影响成片导出",
            "doc": "pipeline/promo.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "model-test",
            "name": "服务商测试连接",
            "kind": "功能",
            "can": "在模型广场对 7 家服务商逐个测试连接：有文本能力的做一次很短对话测试，其他只检查地址和密钥",
            "fit": "填写模型密钥后的联调",
            "limits": "非文本服务商不默认发起付费生成；没有密钥时直接说明",
            "depends": "模型管理已填写的服务商密钥与地址",
            "input": "所选服务商",
            "output": "测试结果提示（不写密钥明文）",
            "fallback": "测试失败时说明原因，不影响已有模型配置",
            "doc": "models/client.py",
            "status": "可用",
            "changes_route": False,
        },
        {
            "id": "unique3d",
            "name": "本机 3D 生成（Unique3D）",
            "kind": "预留",
            "can": "设计上由 Unique3D 在本机从参考图生成三维网格，再用 model-viewer 预览",
            "fit": "立体内容的本机三维生成",
            "limits": "本机尚未安装 Unique3D 运行时与模型权重；当前角色三维用 Blender / character-3d 生成，模型预览已接入 model-viewer",
            "depends": "Unique3D 运行时与权重（需单独安装）",
            "input": "参考图",
            "output": "GLB/网格文件",
            "fallback": "继续用 Blender / character-3d 建模与渲染图；或调用云端 3D 模型",
            "doc": "pipeline/character3d.py",
            "status": "预留",
            "available": False,
            "unavailable_reason": "本机还没有安装 Unique3D 运行时与权重；当前用 Blender / character-3d 生成三维角色与展示图，三维预览已接入 model-viewer。",
            "changes_route": False,
        },
        {
            "id": "three-vrm",
            "name": "VRM 角色预览（three-vrm）",
            "kind": "功能",
            "can": "在三维资产台用 three-vrm 预览上传的 VRM 角色（自动旋转、随窗口缩放）",
            "fit": "需要 VRM 角色时",
            "limits": "只做预览，不生成 VRM；需要用户上传或提供 .vrm 文件",
            "depends": "@pixiv/three-vrm 3.7.0、three 0.188.0、VRM 文件",
            "input": "VRM 角色文件（角色/角色.vrm）",
            "output": "三维资产台页面 VRM 预览",
            "fallback": "没有 VRM 时继续用 GLB 的 model-viewer 预览或渲染图",
            "doc": "app/web/src/components/stations/VrmViewer.vue",
            "status": "可用",
            "available": True,
            "unavailable_reason": "",
            "changes_route": False,
        },
        {
            "id": "gltf-transform",
            "name": "3D 模型压缩（glTF-Transform）",
            "kind": "功能",
            "can": "用 glTF-Transform 的去重、焊接、量化压缩已有 GLB 模型，输出压缩副本供 model-viewer 预览并保留未压缩原件",
            "fit": "已有三维模型后的预览优化",
            "limits": "只压缩已有 GLB，不生成模型；压缩后如果没有变小会保留原件并说明",
            "depends": "@gltf-transform/core、functions、extensions（Node）",
            "input": "角色/角色.glb",
            "output": "角色/角色-compressed.glb，原件保留为 角色/角色-未压缩.glb",
            "fallback": "压缩失败或没有变小时继续预览未压缩模型",
            "doc": "pipeline/gltf_compress.py",
            "status": "可用",
            "available": True,
            "unavailable_reason": "",
            "changes_route": False,
        },
        {
            "id": "musetalk",
            "name": "卡通对口型（MuseTalk）",
            "kind": "预留",
            "can": "设计上给卡通角色做口型同步",
            "fit": "动画动漫",
            "limits": "尚未接入 MuseTalk 运行时；没有测过动漫脸之前不写成已经适合",
            "depends": "MuseTalk 运行时与权重",
            "input": "角色画面与配音",
            "output": "对口型视频",
            "fallback": "继续用画外音或静态角色画面",
            "doc": "pipeline/workspace.py",
            "status": "预留",
            "available": False,
            "unavailable_reason": "MuseTalk 运行时未安装；当前动画镜头用画外音与画面包装。",
            "changes_route": False,
        },
        {
            "id": "manga-image-translator",
            "name": "已有漫画页换语言（manga-image-translator）",
            "kind": "预留",
            "can": "设计上对已经做好的漫画页识别文字并翻译重排",
            "fit": "多语言漫画页",
            "limits": "原项目未接入；当前只有配音字幕台的本机 Pillow 画面文字替换预览",
            "depends": "manga-image-translator 运行时",
            "input": "已做好的漫画页",
            "output": "换语言后的页面",
            "fallback": "用千幕自带画面文字多语言重排（只做文字替换预览）",
            "doc": "pipeline/studio_extra.py",
            "status": "预留",
            "available": False,
            "unavailable_reason": "manga-image-translator 原项目未接入；可用千幕自带画面文字多语言重排，只做文字替换预览。",
            "changes_route": False,
        },
        {
            "id": "opencreator",
            "name": "多语言译制（OpenCreator 思路）",
            "kind": "功能",
            "can": "设计上由 OpenCreator 做成片外语字幕和配音",
            "fit": "多语言字幕与配音",
            "limits": "OpenCreator 原项目未安装；千幕自带实现：11 种语言字幕翻译、GPT-SoVITS 外语配音（中文/英文/粤语/韩语；日语缺 pyopenjtalk 暂不支持），以及画面文字多语言重排",
            "depends": "文本模型、GPT-SoVITS（runtime/gpt-sovits-venv）与多语言前端（ko_pron、ToJyutping）",
            "input": "已确认成片与字幕",
            "output": "外语字幕、外语音轨、多语言成片",
            "fallback": "某种语言失败时其他语言和中文原版继续保留",
            "doc": "pipeline/studio_extra.py",
            "status": "可用",
            "available": True,
            "unavailable_reason": "",
            "changes_route": False,
        },
        {
            "id": "reelcue",
            "name": "自动配乐音效（ReelCue 思路）",
            "kind": "功能",
            "can": "扫描分镜剪辑点与字幕人声区间，在每个转场生成转场音效；混音时对配乐做侧链压低，人声处自动让位",
            "fit": "粗剪后的配乐和音效",
            "limits": "ReelCue 原项目未安装；转场音效为本机合成，配乐仍用用户在时间线上传的音频；不覆盖手动添加的音效",
            "depends": "numpy（本机合成 wav）、本机 FFmpeg 侧链压缩（auto_duck）",
            "input": "分镜时长、字幕时间轴、用户上传的配乐",
            "output": "音效/自动转场-NN.wav 与 payload.sfx / auto_duck",
            "fallback": "没有上传配乐时仍生成转场音效，或手动上传配乐/音效",
            "doc": "pipeline/reelcue.py",
            "status": "可用",
            "available": True,
            "unavailable_reason": "",
            "changes_route": False,
        },
        {
            "id": "cinetic-suite",
            "name": "Cinetic 文字动效（Skia + kinetic）",
            "kind": "功能",
            "can": "用 skills/cinetic-studio 的 lettering 塑形与 kinetic 标题排版，配合 Skia 逐帧渲染文字入场动效并编码成镜头视频；画面生成台可逐镜用 Cinetic 重做",
            "fit": "宣传广告与海报文字画面",
            "limits": "只用于文字动效/标题镜头；技能副本未包含上游 stage/sound 模块，不生成写实画面；字体要求 regular/medium 字重（用自带思源黑体 Regular）",
            "depends": "skia-python、uharfbuzz、skills/cinetic-studio/scripts、ffmpeg",
            "input": "镜头标题/字幕文字、画幅与时长",
            "output": "shots/<镜头号>/preview.mp4 或 final.mp4",
            "fallback": "Cinetic 失败时自动改用 HyperFrames 包装并在镜头记录写明",
            "doc": "pipeline/cinetic.py",
            "status": "可用",
            "available": True,
            "unavailable_reason": "",
            "changes_route": True,
        },
        {
            "id": "lemo-opuscar",
            "name": "风格化代码渲染（Lemo-Opuscar 风格目录）",
            "kind": "功能",
            "can": "从 99 种 Lemo-Opuscar 风格（15 类）里选一种，按风格分类配色与几何动效用千幕自写 Skia 代码逐帧渲染风格化标题/氛围片段并编码 MP4；画面生成台可逐镜用 Lemo 风格化重做",
            "fit": "风格化动画、连环画、社媒与宣传镜头",
            "limits": "只带风格名称/分类/用途元数据（references/lemo-opuscar/catalog.json），未复制上游风格文档（CC BY-NC 4.0）与演示素材；上游 Node + Playwright 完整渲染器未接入，画面由千幕自写代码生成",
            "depends": "skia-python、skills/cinetic-studio 的 lettering/kinetic（文字塑形）、ffmpeg",
            "input": "镜头标题/字幕文字、风格 slug、画幅与时长",
            "output": "shots/<镜头号>/preview.mp4 或 final.mp4；payload.lemo_style",
            "fallback": "渲染失败时改用首帧加缓慢推拉（HyperFrames）并在镜头记录写明",
            "doc": "pipeline/lemo.py",
            "status": "可用",
            "available": True,
            "unavailable_reason": "",
            "changes_route": True,
        },
        {
            "id": "ace-step",
            "name": "本机配乐（ACE-Step-1.5 原模型）",
            "kind": "功能",
            "can": "用户没提供音乐时，用本机 ACE-Step 1.5 原模型（acestep-v15-turbo + 5Hz LM 0.6B）按情绪与时长生成真实器乐配乐，写入作品「配乐」目录并参与混音",
            "fit": "配乐",
            "limits": "本机 16GB 显存首次加载约 1–2 分钟，生成一段约 15–25 秒；用户已提供音乐时仍优先用用户音乐；需要 runtime/ace-step 便携包与 ModelScope 权重（已部署）",
            "depends": "ACE-Step 1.5 便携包（CUDA 12.8）与权重约 11GB，API 服务 127.0.0.1:8001",
            "input": "情绪（舒缓/温暖/明快/悬疑）与时长",
            "output": "配乐/ACE-Step配乐-<情绪>.mp3",
            "fallback": "本机波形合成（bgm-synth，仅备用）、上传配乐或跳过配乐",
            "doc": "pipeline/ace_music.py",
            "status": "可用",
            "available": True,
            "unavailable_reason": "",
            "changes_route": False,
        },
        {
            "id": "creative-director-skill",
            "name": "广告概念（creative-director-skill）",
            "kind": "预留",
            "can": "设计上从简报抽产品、受众和约束，出广告洞察与概念",
            "fit": "宣传广告策划",
            "limits": "本地技能说明已放入 skills/creative-director（CC BY 4.0，保留署名）；案例库素材不能当可商用素材；尚未接入策划自动流程，当前策划仍用千幕流程",
            "depends": "creative-director-skill 本地技能文件",
            "input": "客户简报",
            "output": "广告概念与评分",
            "fallback": "千幕当前宣传广告策划流程",
            "doc": "pipeline/project.py",
            "status": "可用",
            "available": True,
            "unavailable_reason": "",
            "changes_route": False,
        },
        {
            "id": "logo-design-skill",
            "name": "品牌标识（logo-design-skill）",
            "kind": "预留",
            "can": "设计上从需求澄清做到 SVG 标识与品牌说明",
            "fit": "资产库与海报排字",
            "limits": "本地技能说明已放入 skills/logo-design（MIT）；1400 多个真实标识库未带入，不能放进用户作品；尚未接入自动流程",
            "depends": "logo-design-skill 本地技能文件",
            "input": "品牌需求",
            "output": "SVG 标识与品牌说明",
            "fallback": "资产库品牌标识由用户上传或生成后保存",
            "doc": "pipeline/asset_library.py",
            "status": "可用",
            "available": True,
            "unavailable_reason": "",
            "changes_route": False,
        },
        {
            "id": "tt-automanga",
            "name": "连环画分页和嵌字（TT_AutoManga）",
            "kind": "预留",
            "can": "设计上在现有叠字排不出整页时辅助分页和嵌字",
            "fit": "连环画整页排版",
            "limits": "后补再试第 6 项，尚未接入；不接整套生图流水线",
            "depends": "TT_AutoManga 运行时",
            "input": "已确认分格图与对白",
            "output": "分页嵌字后的整页",
            "fallback": "千幕自带字体和 HyperFrames 成页",
            "doc": "pipeline/workspace.py",
            "status": "预留",
            "available": False,
            "unavailable_reason": "TT_AutoManga 原项目尚未安装；千幕自带分页嵌字（comic-page）与 HyperFrames 排整页可用。",
            "changes_route": False,
        },
        {
            "id": "bgm-synth",
            "name": "本机合成配乐（ACE-Step 未装时的过渡）",
            "kind": "功能",
            "can": "用户没提供音乐时，按舒缓/温暖/明快/悬疑四种情绪在本机合成一段纯器乐配乐（和弦铺底、分解和弦与轻节拍），写入作品「配乐」目录参与混音",
            "fit": "剪辑时间线台配乐；用户上传的音乐仍优先使用",
            "limits": "ACE-Step-1.5 原模型未安装，这里是千幕自写的本机程序化合成，不是神经网络音乐模型",
            "depends": "Python 标准库 wave/math/random",
            "input": "情绪与时长（默认按分镜总时长）",
            "output": "配乐/本机合成配乐-<情绪>.wav",
            "fallback": "用户上传的音乐或上传混音，或跳过配乐仍可导出成片",
            "doc": "pipeline/bgm_gen.py",
            "status": "可用",
            "available": True,
            "unavailable_reason": "",
            "changes_route": False,
        },
        {
            "id": "comic-page",
            "name": "连环画整页分页嵌字（TT_AutoManga 思路）",
            "kind": "功能",
            "can": "把已确认分格静帧按每页 1 到 2 格拼成整页，画出对白气泡与格号，输出成片/整页/第N页.png",
            "fit": "连环画整页排版与导出前预览",
            "limits": "只处理已确认分格图与对白；TT_AutoManga 原项目未安装，不接入其生图流水线",
            "depends": "Pillow、作品 shots/<镜头号>/still.*",
            "input": "已确认分镜与分格静帧",
            "output": "成片/整页/第N页.png",
            "fallback": "继续用 HyperFrames 与自带字体排整页",
            "doc": "pipeline/comic_page.py",
            "status": "可用",
            "available": True,
            "unavailable_reason": "",
            "changes_route": False,
        },
        {
            "id": "local-auth",
            "name": "登录与本机账号（Casdoor 预留）",
            "kind": "功能",
            "can": "首次使用创建管理员账号，登录/退出、修改密码；管理员可添加普通用户、停用账号和重置密码；未登录拦截制作接口，模型管理与备份/服务接口仅管理员可用；作品按账号隔离",
            "fit": "登录后进入工作台、管理员与普通用户权限",
            "limits": "本机账号体系用 SQLite 与 PBKDF2 哈希实现；Casdoor 服务尚未安装，待我审阅与审阅人只读、公网访问仍待补",
            "depends": "data/qianmu.sqlite（accounts、sessions 表）",
            "input": "账号、密码与角色",
            "output": "登录会话 Cookie 与按账号隔离的作品目录",
            "fallback": "第一个管理员沿用 local 账号键，保留已有本机作品",
            "doc": "app/auth.py",
            "status": "可用",
            "changes_route": False,
        },
    ]


CAPABILITY_META: dict[str, dict[str, Any]] = {
    "writer": {"stage": "编剧", "source": "千幕", "license": "自有", "closable": True, "entry": "writer"},
    "character-3d": {"stage": "角色三维", "source": "character-3d、character-rig-craft、Blender", "license": "MPL-2.0 / MIT / GPL", "closable": True, "entry": "character"},
    "storyboard": {"stage": "分镜", "source": "千幕", "license": "自有", "closable": True, "entry": "storyboard"},
    "dispatch": {"stage": "画面", "source": "千幕", "license": "自有", "closable": True, "entry": "generate"},
    "voice": {"stage": "配音", "source": "千幕、GPT-SoVITS、FunASR", "license": "MIT / MIT；权重另有协议", "closable": True, "entry": "voice"},
    "vision": {"stage": "校对", "source": "千幕", "license": "自有", "closable": False, "entry": "generate"},
    "postiz": {"stage": "发布", "source": "Postiz（gitroomhq/postiz-app）", "license": "AGPL-3.0", "closable": True, "entry": "publish"},
    "command-api": {"stage": "指挥", "source": "千幕", "license": "自有", "closable": False, "entry": "home"},
    "director-presets": {"stage": "导演", "source": "千幕自写，只借鉴 omniailab-ai-director 类别结构", "license": "自写规则，不复制原文", "closable": True, "entry": "director"},
    "anti-crash": {"stage": "校对", "source": "千幕自写", "license": "自写规则", "closable": False, "entry": "director"},
    "jianying-draft": {"stage": "导出", "source": "pyJianYingDraft", "license": "Apache-2.0", "closable": True, "entry": "export"},
    "style-templates": {"stage": "视觉设定", "source": "awesome-muse-prompts", "license": "MIT", "closable": True, "entry": "assets"},
    "hyperframes": {"stage": "画面", "source": "HyperFrames", "license": "Apache-2.0", "closable": True, "entry": "generate"},
    "assets": {"stage": "视觉设定", "source": "千幕", "license": "自有", "closable": True, "entry": "assets"},
    "previs": {"stage": "预演", "source": "千幕、Blender", "license": "自有 / GPL", "closable": True, "entry": "previs"},
    "canvas": {"stage": "编排", "source": "千幕，依赖 Vue Flow", "license": "自有 / MIT", "closable": True, "entry": "canvas"},
    "timeline": {"stage": "剪辑", "source": "千幕、ffmpeg-skill", "license": "自有 / MIT", "closable": True, "entry": "timeline"},
    "subtitles": {"stage": "字幕", "source": "千幕、FunASR", "license": "自有 / MIT（代码）", "closable": True, "entry": "voice"},
    "multilang": {"stage": "译制", "source": "千幕、文本模型", "license": "自有", "closable": True, "entry": "voice"},
    "delivery": {"stage": "导出", "source": "千幕、ffmpeg-skill", "license": "自有 / MIT", "closable": True, "entry": "export"},
    "three-showcase": {"stage": "立体内容", "source": "千幕、Blender", "license": "自有 / GPL", "closable": True, "entry": "character"},
    "bgm-sfx": {"stage": "剪辑", "source": "千幕自研（借鉴 ReelCue 配乐音效思路）", "license": "自有", "closable": True, "entry": "timeline"},
    "ace-step": {"stage": "剪辑", "source": "ACE-Step 1.5（ACE-Music，MIT）", "license": "MIT", "closable": True, "entry": "timeline"},
    "job-delivery": {"stage": "交付", "source": "千幕", "license": "自有", "closable": True, "entry": "export"},
    "async-lines": {"stage": "调度", "source": "千幕", "license": "自有", "closable": True, "entry": "home"},
    "intake": {"stage": "编剧", "source": "千幕", "license": "自有", "closable": True, "entry": "writer"},
    "print-pdf": {"stage": "导出", "source": "千幕", "license": "自有", "closable": True, "entry": "export"},
    "story-units": {"stage": "编剧", "source": "千幕", "license": "自有", "closable": True, "entry": "writer"},
    "novel-analysis": {"stage": "编剧", "source": "千幕", "license": "自有", "closable": True, "entry": "writer"},
    "live-media": {"stage": "分镜", "source": "千幕、本机 FFmpeg", "license": "自有", "closable": True, "entry": "storyboard"},
    "motion-canvas": {"stage": "代码动画", "source": "animation-skills / motion-canvas", "license": "MIT", "closable": True, "entry": "code"},
    "threejs": {"stage": "代码动画", "source": "animation-skills / threejs", "license": "MIT", "closable": True, "entry": "code"},
    "manim": {"stage": "代码动画", "source": "animation-skills / manim", "license": "MIT", "closable": True, "entry": "code"},
    "wgpu-shaders": {"stage": "代码动画", "source": "animation-skills / wgpu-shaders", "license": "MIT / Apache-2.0", "closable": True, "entry": "code"},
    "art-styles": {"stage": "视觉设定", "source": "千幕原创", "license": "自有", "closable": True, "entry": "assets"},
    "asset-library": {"stage": "资产", "source": "千幕", "license": "自有", "closable": True, "entry": "assets"},
    "ad-versions": {"stage": "导出", "source": "千幕、本机 FFmpeg", "license": "自有", "closable": True, "entry": "export"},
}
SKILL_META = {"stage": "技能", "source": "skills/ 本地技能说明", "license": "见技能说明", "closable": True, "entry": "capabilities"}


def _fingerprint() -> str:
    parts = []
    if SKILLS.exists():
        for path in sorted(SKILLS.rglob("SKILL.md")):
            stat = path.stat()
            parts.append(f"{path}:{stat.st_mtime_ns}:{stat.st_size}")
    index = ROOT / "templates" / "style" / "index.json"
    if index.exists():
        stat = index.stat()
        parts.append(f"{index}:{stat.st_mtime_ns}:{stat.st_size}")
    preset_index = ROOT / "presets" / "index.json"
    if preset_index.exists():
        stat = preset_index.stat()
        parts.append(f"{preset_index}:{stat.st_mtime_ns}:{stat.st_size}")
    rules = ROOT / "presets" / "rules" / "anti-crash.md"
    if rules.exists():
        stat = rules.stat()
        parts.append(f"{rules}:{stat.st_mtime_ns}:{stat.st_size}")
    return "|".join(parts)


def scan_capabilities(force: bool = False) -> dict[str, Any]:
    global _SNAPSHOT, _FINGERPRINT
    current = _fingerprint()
    if _SNAPSHOT and not force and current == _FINGERPRINT:
        return _SNAPSHOT
    vision_preview = [
        {"id": m["id"], "provider": m["provider"], "has_key": bool(provider_keys(m["provider"]))}
        for m in pick_vision_models("试看档")[:6]
    ]
    vision_final = [
        {"id": m["id"], "provider": m["provider"], "has_key": bool(provider_keys(m["provider"]))}
        for m in pick_vision_models("成片档")[:6]
    ]
    items = builtin_items() + _skill_items()
    for item in items:
        meta = CAPABILITY_META.get(str(item.get("id")), SKILL_META)
        for key, value in meta.items():
            item.setdefault(key, value)
        item.setdefault("available", item.get("status") == "可用")
        item.setdefault("unavailable_reason", "" if item.get("status") == "可用" else "这项能力当前不可用，系统会改用备用做法。")
    snapshot = {
        "items": items,
        "models": [
            {
                "id": m["id"],
                "provider": m["provider"],
                "capabilities": m.get("capabilities") or [],
                "tiers": m.get("tiers") or [],
            }
            for m in effective_models()
        ],
        "vision_preview": vision_preview,
        "vision_final": vision_final,
        "note": "能力清单只说明能做什么，不能让模型绕开调度规则。",
    }
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    _SNAPSHOT = snapshot
    _FINGERPRINT = current
    return snapshot


def capability_brief(limit: int = 24) -> str:
    data = scan_capabilities(force=True)
    lines = ["千幕能力清单："]
    shown = 0
    hidden = 0
    for item in data["items"]:
        name = str(item.get("name") or "").strip()
        if not name or set(name) <= {"-"}:
            continue
        if shown >= limit:
            hidden += 1
            continue
        lines.append(f"- {name}：{item['can']}。限制：{item['limits']}。状态：{item['status']}。")
        shown += 1
    if hidden:
        lines.append(f"另外还有 {hidden} 项已扫描到。摘要没有列出的，也可以按名字问我。")
    else:
        lines.append("已扫描到的技能都可以按名字问我。")
    return "\n".join(lines)


def _skill_text(item: dict[str, Any]) -> str:
    doc = str(item.get("doc") or "").strip()
    if not doc:
        return ""
    path = ROOT / doc
    if not path.exists() or not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore").strip()


def named_capability_reply(text: str) -> str | None:
    spoken = text or ""
    compact = spoken.replace(" ", "")
    data = scan_capabilities(force=True)
    ranked = sorted(
        data.get("items") or [],
        key=lambda item: len(str(item.get("name") or "")),
        reverse=True,
    )
    for item in ranked:
        name = str(item.get("name") or "").strip()
        if not name or set(name) <= {"-"}:
            continue
        if name not in spoken and name.replace(" ", "") not in compact:
            continue
        asking = any(word in compact for word in ("技能", "做什么", "是什么", "怎么用", "说明", "能力"))
        if not asking and compact not in {name, name.replace(" ", "")}:
            continue
        detail = _skill_text(item)
        lines = [
            f"「{name}」在能力清单里。",
            f"能做什么：{item.get('can') or name}。",
            f"适合：{item.get('fit') or '按说明用于对应环节'}。",
            f"限制：{item.get('limits') or '不能绕开调度规则'}。",
            f"状态：{item.get('status') or '可用'}。",
        ]
        if detail:
            body = detail
            if body.startswith("---"):
                end = body.find("\n---", 3)
                if end != -1:
                    body = body[end + 4 :].strip()
            lines.append("说明原文：")
            lines.append(body[:1800] if body else detail[:1800])
        return "\n".join(lines)
    return None
