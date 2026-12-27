# Windows 工具、下载与命令

底模入口见[可用模型、下载地址与适配方法](bases.md)。本地 `base-import` 对 VRM 0.x 只读入 glTF 网格、材质、基础骨架和可识别的形态键。完整 VRM 配置、弹簧骨和 VRM 1.0 仍需专用导入器。

## 先检查，再补缺

从任意目录用宿主 Python 启动。示例使用安装后的 Skill 入口。`$art` 代表存放原画与书稿的示例目录。若直接使用源目录，把 `$run` 换成该目录下 `scripts\run.py` 的绝对路径。示例里的项目名、版本、帧、物体名和素材路径要替换。

```powershell
$p = (Get-Command python -CommandType Application -ErrorAction Stop).Source
$run = Join-Path $HOME '.agents\skills\character-3d\scripts\run.py'
$info = & $p -X utf8 -B $run tools | ConvertFrom-Json
$art = Join-Path $HOME 'Art'
$info
```

`tools` 显示真实根目录、配置路径、宿主 Python 和工具可用性。它检查文件是否存在。需要确认兼容性时再用 `& $info.tools.blender --version`、`& $info.tools.ffmpeg -version` 等查看版本。命令成功返回 JSON，失败看标准错误和退出码。不要把缺少某个可选插件当成全部工作的阻塞。

| 任务 | 需要什么、去哪里下载 | 何时跳过 |
| --- | --- | --- |
| 脚本入口 | [Python 3 Windows](https://www.python.org/downloads/windows/)。建议使用 3.10 或更新版本。启动器只用标准库 | 已有可用宿主 Python 就复用 |
| [AI 建模指导手册排版与换图](model-guide.md#竖版排版与换图) | 先用书稿自己的环境。新书一起复制 [PDF 模板](../assets/guide/build_guide.py)与[索引模块](../assets/guide/guide_index.py)，模板单独使用 ReportLab、Pillow、pypdf 和中文字体。按页预览可用现有 Poppler 或其他 PDF 渲染器 | 只生图或评估时跳过排版工具。图册模板独立运行，不依赖 Blender，也不改变建模命令的依赖 |
| 建模、重开工程、单张预览 | [Blender 官方下载](https://www.blender.org/download/)，Windows 可选便携 ZIP。优先与现有工程兼容的版本。用随 Blender 提供的 Python 和 `bpy` | 只整理文档或抽已有视频帧不需要 Blender。不用给宿主 pip 安装 bpy |
| 抽帧、原画叠线、参考图拼接、MP4 | 从 [FFmpeg 官方下载页](https://ffmpeg.org/download.html) 的 Windows builds 获取包含 `ffmpeg.exe`、`ffprobe.exe` 的构建。视频编码需 `libx264` | 已有静态原图，建模和单张预览可不装。`ffprobe` 用于手动读元数据 |
| 自动人形骨架 | 先查本机 Blender 能否启用 Rigify。需要时在 `build` 加 `--rigify`。若缺失，按对应 Blender 版本检查发行包和扩展 | 自建骨架、现有骨架或静态造型不用启用 |
| 导入或导出 VRM | 按实际路径选取与 Blender 兼容的 [VRM Add-on for Blender 发布包](https://github.com/saturday06/VRM-Addon-for-Blender/releases)，或复用项目已有导出器。确认 VRM 版本与目标端一致 | 只交付 .blend 无需安装。使用现成导出器时先查它实际导入哪些模块 |
| 实时读回、格式校验和减面 | 仅被项目脚本用到时安装 [Node.js](https://nodejs.org/en/download)，用项目的 `package.json` 与锁文件恢复依赖。[three-vrm](https://github.com/pixiv/three-vrm) 配合 `three` 读回，[glTF Validator](https://github.com/KhronosGroup/glTF-Validator) 校验基础格式，[meshoptimizer](https://github.com/zeux/meshoptimizer) 用于相应优化脚本 | 这些是可选的项目工具，`run.py` 没有内置 VRM 导出、减面或目标端回放 |
| 图像测量和专用线稿 | 现有 Python 脚本用到时再补 NumPy、OpenCV。部分离线 SVG 脚本会用 PySide6。Node 脚本若读取 PNG 可能需要 `pngjs` | `overlay` 使用宿主标准库与 FFmpeg，`projection` 使用 Blender 环境里的 NumPy 和 `mathutils`。其余预览和拼图均不需要这些额外库。用生图辅助读结构也不要求下载本地生成模型 |
| 学习或复用底模 | 先查现有授权素材。例如查看 [VRoid 官方授权说明](https://vroid.pixiv.help/hc/en-us/articles/4402614652569)，逐个核对下载页、文件内许可、商用、改造、再分发和署名要求 | 不需要就不下载。可免费观看或下载不能证明允许拆件交付。未确认复用权时只研究公开允许观察的结构 |

先复用 `local.json` 和 PATH。文件缺失或某项未填时，启动器按可执行文件名查 PATH。明确配置了错误路径时修正该项。`install_root` 只记录软件放置位置，不会自动下载或安装。下方为示例，请按实际安装位置填写绝对路径。配置文件不进入共享源码。

```json
{
  "blender": "D:/Apps/Blender/blender.exe",
  "ffmpeg": "D:/Apps/ffmpeg/bin/ffmpeg.exe",
  "ffprobe": "D:/Apps/ffmpeg/bin/ffprobe.exe",
  "install_root": "D:/Apps"
}
```

优先使用已配置的工具、缓存与用户指定的安装目录。下载前检查安装包、解压体积、缓存及剩余空间，单次新增预计超过 1 GB 先说明必要性和估算，空间不足停止新增大文件。只补已获授权的必要组件。Blender 以后台模式、出厂设置和禁用自动执行启动，不依赖交互界面中手动启用的插件。自定义构建脚本要显式加载必要模块。

## 建立和查询手册索引

新模板导出 PDF 时自带同名 `.index.json`，直接查询。手册尚未合册时，`guide-index` 可以从模板的 `book.json` 读取图位，此时页码是含封面的预计顺序。建模用的源图和说明按[手册](model-guide.md#按索引取图)登记。旧 PDF 没有索引时才先建一次。只在读旧 PDF 时需要 pypdf，查索引、从 JSON 建索引不需要第三方库。沿用上文的 `$run` 和 `$p`，替换为实际绝对路径。

```powershell
$bookPy = $p  # 读取 PDF 时选装有 pypdf 的解释器
$pdf = "$art\mio\dist\Mio · AI 建模指导手册.pdf"
$index = "$art\mio\guide.index.json"
& $bookPy -X utf8 -B $run guide-index --source $pdf --out $index
& $p -X utf8 -B $run guide-find --index $index 分流 露肤 --limit 3
& $p -X utf8 -B $run guide-find --index $index --page 12
# 工作版还没排成 PDF 时
& $p -X utf8 -B $run guide-index --source "$art\mio\book.json" --out "$art\mio\work.index.json"
& $p -X utf8 -B $run guide-find --index "$art\mio\work.index.json" --id ear.fur
```

多个词同时匹配，页标题和关键词优先。返回 `total`、`hits` 和版本指纹。PDF 的 `url` 指向命中页，`figures` 是有据可查的图位。新模板的 `file` 相对书稿 `assets/`，`row`、`column` 从 1 起算，`crop` 为原图左上角起算的像素边界。旧 PDF 只按书签和正文查页，`needs_visual` 列出没有提取到正文的页。图位为空表示尚未登记，不能据此判断该页没有图。检索不到时查同义词、书签和相关章节，人工核对后把别名记在 `tags`。

旧书常用图位可独立存成标注 JSON。填入上次 `guide-index` 返回的 PDF 完整 SHA-256，按实际物理页录入核实过的字段。例如下方仅展示结构。

```json
{
  "sha256": "替换为原 PDF 的完整摘要",
  "edition": "r02",
  "pages": [
    {"page": 2, "id": "views", "tags": ["全身", "三视图"], "figures": [
      {"id": "body.front", "row": 1, "column": 1, "view": "正面", "role": "主正面",
       "scope": "五官比例、发型、表情", "status": "生效", "file": "assets/front.png"}
    ]}
  ]
}
```

给原建索引命令加 `--labels "$art\mio\labels.json" --replace` 更新同一索引。默认拒绝覆盖。书稿、PDF 或所用标注的内容变化后，查询会提示重建。换版本时按新书重新校验标注，不直接替换摘要沿用旧页号。独立源图和外部更正的变化还要核对原件。旧书无需因索引而重新排版。

## 从参考到一个可重开的版本

```powershell
& $p -X utf8 -B $run init mio
# 已有项目不要再 init。按返回的目录写 model.py
& $p -X utf8 -B $run build mio --version head01 --ref "$art\front.png" --ref "$art\side.png"
```

`init` 建立项目目录，创建 `TODO.md` 并返回 `todo` 和建模入口路径。接手已有项目先恢复原待办，没有才用[模板](../assets/TODO.md)补一份，不重复初始化。参考[构形示例](modeling.md)，在项目中定义 `def build(project, refs):`。`project` 是目录 Path，`refs` 是按 `--ref` 顺序排列的 Path 列表。可从同目录导入模块，`scripts/studio.py` 在空场景调用入口并保存 `head01.blend`。彩色渲染记得设置材质、世界和灯光。`--script head_build.py` 可指定项目根下另一个入口。新建和修补会在工程文本中记录执行顺序及项目内 Python 源码，仍需保留原始输入和外部依赖。见[复建与保护](#保留原工程做局部修改)。

## 复用同一取景，分别看结构和成品

```powershell
$base = & $p -X utf8 -B $run preview mio --version head01 --style clay --shots front:1 quarter:1 side:1 back:1 --sheet head01-clay.png | ConvertFrom-Json
$box = @($base.box)
& $p -X utf8 -B $run preview mio --version head01 --style line --shots front:1 quarter:1 --box @box --hide 'Fringe*' --label bare --sheet head01-bare.png
& $p -X utf8 -B $run preview mio --version head01 --shots front:1 --box @box --beside "$art\front.png" --sheet head01-match.png
# 返修已有工程时，直接读指定文件，预览写入 mio，源文件不回存
& $p -X utf8 -B $run preview mio --blend "$art\current.blend" --shots front:0 side:0 --label before
```

- `preview` 每次从硬盘重开。`--version` 与 `--blend` 二选一。核对返回的 `blend` 路径。`--shots` 的冒号后为帧号。`front`、`quarter`、`other`、`side`、`left`、`back` 的正交方位依次是 0°、+45°、−45°、+90°、−90°、180°。自定义正交方位用 `yaw35:1`、`yaw-65:1` 等，接受 −180° 到 180°，保持正面为 0°。`scene` 用已有工程相机。`--size` 指定像素宽度。
- 同批正交机位按所选帧共用画幅。`--box X Y Z SPAN` 指定世界坐标中心与正方形全边长。对照时先用完整对象和所需的所有角度取框，再将返回的四个数用于其他版本或分层。环境太大可用 `--only` 排除环境或手设画幅。`scene` 不使用 `--box`。
- `--only` 和 `--hide` 匹配几何对象名，区分大小写，支持多个通配式，隐藏优先。共用一个网格的区域需在建模代码中保留分组或诊断材质。`--style clay` 看工作台白模，`line` 看可见物体轮廓，均不还原透明贴图和最终着色。默认 `render` 看工程渲染。
- `--sheet` 默认按顺序拼成一行。`--beside` 把一张或多张参考图、旧版图置于左侧，返回的 `columns` 给出文件顺序。拼图只等高缩放，需自行核对锚点与角度。对照前后保持相同镜头和相同样式。更换 `--label` 区分同版本同角度的预览。版本、图片和拼图重名时保留已有产物。

### 上排参考，下排当前版

```powershell
$refs = @("$art\front.png","$art\quarter.png","$art\side.png")
$head = & $p -X utf8 -B $run preview mio --version head01 --style clay --size 640 --box @box --label match --shots front:1 quarter:1 side:1 --above @refs --sheet match.png | ConvertFrom-Json
```

`--above` 与 `--beside` 二选一。每个正交机位对应一张上排参考，数量一致，顺序看 `rows`。每格等比缩放、空处补灰，不能自动校准头高或角度。先统一取景与比例。上排原图没有斜面时换成该套真实的第三个角度。拼图只用于展示，量位置用 `previews` 内的原尺寸单图。

### 把原画曲线叠在当前灰模上

按[读图方法](alignment.md)从原画描线。在项目目录保存一份 `front-guide.json`，同一镜头跨版复用，另一个角度另存。下例的坐标仅演示格式。

```json
{
  "source": "三视图正面，原图裁切 800×800，左上角为原点",
  "size": [640,640],
  "anchors": {
    "画面左瞳心": [[300,430],[240,344]],
    "画面右瞳心": [[500,430],[400,344]],
    "鼻尖": [[400,480],[320,384]]
  },
  "curves": {
    "左次尖内边": {"color":"#B52161","axis":"x+","points":[[340,305],[342,344],[370,380],[385,397]]},
    "左次尖外边": {"color":"#167584","points":[[320,305],[327,349],[366,392],[385,397]]}
  },
  "marks": {"分流":[340,305],"露肤":[353,353],"收尖":[385,397]}
}
```

`size` 是目标模型图的宽高。每个 `anchors` 值依次为原图点和固定基准模型图点。用至少两对分开的稳定点做保向相似变换，全部线与标志点共享等比缩放、平移和画面旋转。只改刘海时可用示例的锚点。量眼距时另选稳定点。所有坐标均用单图像素，右下为正方向。曲线和标志点均在原图坐标系，先给起点，每段再接两只手柄与终点。`marks` 可省略。可选的 `axis` 指定对齐后预期单向的区段，可取 `x+`、`x-`、`y+`、`y-`。主动回卷按段拆开。

```powershell
$im = $head.previews[0]
$r = & $p -X utf8 -B $run overlay mio --guide front-guide.json --image $im --out head01-guides.png | ConvertFrom-Json
$r.registration
$r.marks
# 需要实测偏差时，准备下方的本版采样文件
& $p -X utf8 -B $run overlay mio --guide front-guide.json --image $im --samples head01-edge.json --out head01-checked.png
```

`overlay` 只用宿主 Python 标准库和 FFmpeg。给它一张单机位 PNG 的绝对路径。它把原画贝塞尔线和标志圈画在模型图上，不会自动描图、寻找同名发束或修改模型。核对 `registration.anchor_error_px`、`two_points_only` 和描线指纹 `guide_sha256`。相同尺寸仍须核对实际机位。结果图片只画原画线，不用实测线遮住真实边缘。

需要定量时，由执行者在同机位的可见轮廓或求值网格投影上按同名、同方向、同起止范围取样。用 `$r.image_sha256` 填入对应的 `image_sha256`，防止误拿其他版本的采样。示例只提供一条边和一个点。

```json
{
  "image_sha256": "替换为本版单图指纹",
  "curves": {"左次尖内边":[[272,244],[275,258],[278,271],[291,294],[304,310],[308,318]]},
  "marks": {"露肤":[284,285]}
}
```

测点足够密时，`curves` 中的 `difference` 比较两条线各自沿弧长等分的 101 对位置，给平均偏差、最大偏差、对应弧长百分位和最大处的像素方向（模型减参考）。`reverse_px` 是指定方向最大回退量，`max_turn_deg` 是等分相邻段的最大转角。按同样的采样密度比较，尖端局部再看原始边。测点太稀、噪声或遮挡都会影响数值。标志点的 `delta_px` 单独判断露肤早晚。未提供模型采样的条目只列参考数据，不计为通过。两条边、相邻留白和侧向深度须各自核对。

### 同机位对照参考线稿和 Blender 几何投影

用投影确认模型实际可见边，和上面的原画叠线互补。先选一张已核实的静态角度，准备该视角的原画和线稿。下面复用上文 `$box`，假设两张输入和静止模型都是正面。若分组名称不同先替换，`Fringe*` 对应[示例](modeling.md)的 `Fringe.L`。同一张合并网格里的发束不能靠对象名单独隐藏。

```powershell
& $p -X utf8 -B $run preview mio --version head01 --style projection --shots front:1 --box @box --beside "$art\front.png" "$art\front-lines.png" --sheet head01-front-check.png
# 只在 45° 附近有疑点时，补相邻的静态角度
& $p -X utf8 -B $run preview mio --version head01 --style projection --shots yaw35:1 quarter:1 yaw55:1 --box @box --label cheek --sheet head01-cheek.png
```

`scripts/visible_lines.py` 在指定帧取经过变形和修改器求值的可见几何体，用相机射线找最前方表面，提取轮廓、物体交界、明显折角及深度突变。支持普通透视、正交相机。它按当前视图层的网格形状判断，把表面视为不透明。透明发片、纯贴图眼线、材质边界、平缓的褶皱和只在最终渲染启用的修改器需要另看分层、白模或成品。优先对小幅静帧和相关部件使用，别逐帧批量跑。按[逐线对照方法](review.md)亲自查看拼图。

### 补充机位与材质诊断

正交机位还支持 `top:1`（正上方，角色前方朝画面下方）、`high:1`（水平 45°，俯角 40°）、`yaw135up30:1`、`yaw-35down15:1`。水平角在 ±180° 内，俯仰角在 ±90° 内。检查发旋、顶冠时按需要选用。比较用相机保持不变，长发出画时另做展示取景。若模型缩得很小，先排除无关场景物体或远离主体的零件，再核实画框余量。

```powershell
$v = & $p -X utf8 -B $run preview mio --version head01 --shots front:1 high:1 top:1 --style layers --size 640 | ConvertFrom-Json
$box = @($v.box)
& $p -X utf8 -B $run preview mio --version head01 --shots front:1 high:1 --style alpha --size 640 --box @box
& $p -X utf8 -B $run preview mio --version head01 --shots high:1 top:1 --style checker --size 640 --box @box
```

三种样式在后台会话临时使用 Cycles，保留输出但不回写工程。`layers` 用对象分色，结果中列出线性 RGB。`alpha` 使用统一中性色。两者保留常见的 Principled Alpha 输入与透明着色器混合，不能复现所有节点组、玻璃折射、体积、引擎特有透明或后期合成。查看 `diagnostic.warnings` 并以正式渲染复核。`checker` 显示当前渲染 UV 的方向网格，无该层标洋红。它不会替材质中的所有命名坐标逐层作图。几何投影不绘制原生毛发，查看 `diagnostic.skipped_hair`，用分色和成品补看。

### 追踪一个画面位置

```powershell
& $p -X utf8 -B $run probe mio --version head01 --shot high:1 --size 640 --box @box --pixel 310 238
& $p -X utf8 -B $run inspect mio --version head01 --frame 1 --only 'Fringe*' --clearance-to Head
& $p -X utf8 -B $run check-uv mio --version head01 --frame 1 --only 'Fringe*' --tiles 1001 --stretch 4
```

- `probe` 使用单张预览左上角为零的横、纵像素坐标，传入相同版本、帧、宽度、画框和显隐参数。已有工程相机用 `--shot scene:1`。检查 `sha256` 和 `resolution`，逐层看 `hits` 的对象、求值面号、世界位置、距离、插值 UV 和图片取样。空命中只表示这个像素中心没有命中可检查的三角形，另看 `skipped`。发丝、抗锯齿、合成和仅渲染时生效的形变可能改变成品。直接平面 UV 的普通图片可返回邻近原始像素，复杂坐标、图块和程序节点可能返回空值。`alpha_hint` 只估算直接连接的 Alpha 或常量，不能替代最终透明度。
- `inspect` 给出指定帧的对象、修改器、材质槽、图片来源、曲线和历史。未指定帧使用保存帧。图片沿材质输出连线查找，仍要核实混合权重和实际采用的层。距离检查必须指定 `--only` 和一个目标网格名。对网格和可转换的曲面测求值顶点至目标面的最近距离，对原生毛发用控制点距离减去变换后半径上界。返回世界单位、最小值所在索引、测量数量和接触候选数。负值表示可能触及表面。没有符号内外判定，不涵盖所有插值和自交。
- `check-uv` 检查每套求值 UV，给出三角形数量和示例面号。默认图块 1001，多块按实际传入。跨块与角点越界分开报告。局部伸缩比为同一个三角形从世界表面映到归一化纹理平面时，两个主方向伸缩量的最大值与最小值之比。1 表示该处等比。超出筛选值是复查线索，不能据此确认视觉质量。检查 `missing_uv`、`skipped` 和 `measured`，没有可测数据不能记为通过。

### 保留原工程做局部修改

先确认输入是用户要保留的磁盘版本。后台进程看不到交互窗口尚未保存的编辑。用户正在手改或刚保存时，先重新取得指定输入，避免两个进程同时保存。不能取得最新状态就说明缺口，不去切换窗口或回存旧版本。

```powershell
$src = "$art\current.blend"
$before = & $p -X utf8 -B $run inspect mio --blend $src | ConvertFrom-Json
# 核对对象名、共享使用者和当前版本。仅在计划明确且项目中已有本轮脚本时执行下一步。
& $p -X utf8 -B $run patch mio --blend $src --expect $before.sha256 --version hair02 --script fix_hair.py --protect 'Head' 'Eye*'
& $p -X utf8 -B $run compare mio --blend $src --against hair02 --protect 'Head' 'Eye*'
```

`patch` 从绝对路径 `--blend` 或项目内 `--from-version` 二选一。脚本须为项目根下可信的 Python 文件，定义 `patch(project)`，在当前已打开的场景中修改，不自行加载、保存、外写或调用旧的整场重建。脚本是本机代码，保护检查不隔离脚本自身的文件操作。沿用辅助模块时确认导入路径和顶层行为。重新打开文件后必须按名称重新取得对象。材料有多个使用者而只改其中之一时先拆分该引用。

输出只用新版本名。`--expect` 检查源文件指纹。`--protect` 的每个名称或通配式必须匹配源对象，改动前后核对，候选文件重开后再检查一次。发现保护项变化不发布目标版本。意外中断时先核对目标及同目录的 `.pending-*.blend`，不把未确认文件当成正式版。恢复时从最近已认可的版本继续。

`compare` 以 `--version` 或 `--blend` 为基准，`--against` 为候选版本名或绝对路径。只读返回 `diff.added/removed/changed/violations`，发现差异本身不算命令执行失败。按对象名比较，改名表现为一删一增。核对顶点序列、拓扑、UV、颜色、材质和节点、变换、修改器、绑定、形态键和常用动画数据。两个工程使用各自保存帧，帧不同先排除姿态影响。拓扑或顶点顺序改变时用同机位投影和轮廓判断相似性。差异摘要不证明所有自定义节点、缓存、外部图像内容或最终画面相同。透明、位移、灯光和共享资源变化仍要看受影响的成品。

从 `inspect.history` 查基准、执行顺序、脚本路径及源文件指纹。工程内 `character-3d.history.json` 和对应的只读用途文本快照保留入口与本项目导入的 Python 模块内容。外部输入、插件、通用工具、动态执行的其他文件及手工基准需另行保留。按记录从原始基准依次复建，重开对照后才能声明复建成功。旧工程没有记录时以指定磁盘文件为起点。

用 `capabilities` 查询参数、互斥组、输出字段及退出码。成功时标准输出为一份 JSON，失败从标准错误读 `kind` 和 `error`，用退出码决定是否停止。构建失败、保护检查失败或结果未生成时，不得把旧版渲染冒充本轮结果。诊断出现超时先确认原进程和输出，避免重复提交。同版未受影响的结果可以复用。

## 视频与交付

动作生成、逐段对齐与连续渲染只在静态复核完成后按需做。抽帧的两种方式按需选一种。

```powershell
& $info.tools.ffprobe -v error -show_streams -show_format -of json "$art\turn.mp4"
& $p -X utf8 -B $run reference mio "$art\turn.mp4" --label turn --at 0 0.6 1.2
& $p -X utf8 -B $run reference mio "$art\turn.mp4" --label pose --frames 1 18 30
# 在工程中设好相机、帧率、分辨率和动作，先看关键帧
& $p -X utf8 -B $run preview mio --version wave --shots scene:1 scene:60 scene:180 --sheet wave-test.png
& $p -X utf8 -B $run animate mio --version wave --start 1 --end 180 --stream
# 用户指定外部交付目录时才执行
& $p -X utf8 -B $run deliver mio head01-match.png (Join-Path $HOME 'Delivery')
```

`reference` 每次按秒或从 1 起算的帧号择一取图。`animate` 使用工程相机和帧率，起止帧都包含。默认保存 PNG 序列再编码。`--stream` 只复用一张临时 PNG 边渲染边编码，适合无需逐帧复用且可重跑的任务。两者输出无声 MP4，不自动续渲。试片与正式片避免同名。音频、左右视频对照与字幕按本次要求另行合成，检查方法见[动作与交付](motion.md)。

项目目录由脚本真实位置决定。保留名 `bases` 指向本机底模库 `assets/bases/`，普通项目在 `artifacts/项目名/`，抽帧在项目的 `references/`，临时区在 `artifacts/.temp/`。不要写到启动终端所在仓库或用户的素材目录。`deliver` 只复制项目根下指定的单个文件，目标已存在时拒绝覆盖。维护文档时用 `& $p -X utf8 -B $run budget`。
