# 可用模型与下载地址

四份源素材可以生成五个 Blender 工程。Sick 完整角色和独立头部共用一份下载。BOOTH 页面选择「無料ダウンロード」，如提示登录请使用自己的账号。GitHub 链接可直接下载对应文件。

| 来源 | 下载 | 生成的本机工程 | 适用情况 |
|---|---|---|---|
| Siroino Works · SiroinoSotai 1.0 | [SiroinoSotai_1.0.zip](https://booth.pm/ja/items/8268676) | `siroino.blend` | 日系 PC 身体，不含头，8,421 顶点、16,704 三角面、60 骨。未迁移 Unity 手臂扭转约束 |
| MITUBASINA · Sick v1.1 | [Sick_v1.1.zip](https://booth.pm/ja/items/8664885) | `sick.blend` 和 `sick-head.blend` | 原配身体、头发、上衣、裙、袜子及服装骨骼。独立头部有 433 个产生位移的形态键，含调整键 |
| pixiv · VRoid β Victoria Rubin | [Victoria_Rubin.vrm](https://raw.githubusercontent.com/madjin/vrm-samples/master/vroid/beta/Victoria_Rubin.vrm) | `victoria-head.blend` | 较圆的脸、五元音、左右眨眼。保留独立发型和原骨架，40 个键有位移 |
| Imprint · Iris | [imprint-iris.glb](https://raw.githubusercontent.com/alexandruleca/istaryo/main/imprint/ui/public/models/imprint-iris.glb) | `iris-head.blend` | 轻量说话预览，只有 jawOpen 和 blink。左右眼同时闭合，无骨架 |

[来源与导入清单](bases.json)记录选用版本的来源页、许可、文件校验值和部件映射。Git 只保留说明、清单和工具。模型、贴图、本地索引和预览放在 `assets/bases/`，已由 `.gitignore` 排除。没有本机库时可以按下文复建，或按原画直接建模。

## 本机选用

若本地已生成预览，可从 `assets/bases/` 查看 `assembly.png`（身体与原配服装）和 `heads.png`（头模）。首次使用请先按[复建步骤](#新增和复建)准备所需素材。`bases` 是本机底模库的保留名。只从 `assets/bases/library.json` 选母版，改动写到独立项目。SiroinoSotai 恢复标准体型时清零调整键。Sick 使用贴图平色，需按目标光照处理阴影和透明，换姿势后再查穿插。其原 FBX 的 Body 实为脸，导入时改名 Face。Hair_Bace 补后脑，换发时检查侧面和仰视。

独立头部保留所需的原骨架，可能带有未使用的身体骨骼。需要原配头身时直接从 sick 开始。换头先对齐颈口、头骨、静置朝向和尺度，再核对蒙皮、接缝和发帽。不同头模不共享形态键编号。

下面在 Skill 目录执行。使用独立项目名，输出名有冲突就改成新版本。除注明会创建的文件外，命令只返回 JSON。各项输入用 `capabilities` 查询。

```powershell
$p = (Get-Command python -CommandType Application -ErrorAction Stop).Source
$run = (Resolve-Path scripts/run.py).Path
$lib = (Resolve-Path assets/bases).Path
$r = (Resolve-Path references/recipes).Path
& $p -X utf8 -B $run base-select bases --target "$r\target.json"
& $p -X utf8 -B $run init my-character
& $p -X utf8 -B $run base-inspect my-character --source "$lib\sick.blend"
```

[目标样例](recipes/target.json) 的比例只用于演示。可用 `pixels` 替代 `ratios`，填正面裸头含耳的宽 width、下巴到头顶的高 height、双眼中心距 eyes，等比例侧面可加深度 depth。测不准的眼距或深度可以省略。模型端用 Face 世界坐标外框，眼距优先用眼骨中心。发际线、后脑缺口、耳朵大小都会影响数值。按所给比例平均相对误差升序排列，同分沿用清单顺序。输入来自原画测量，工具不自动识别图片。

`role` 可选 head、body、assembly。用 `requires` 指定 rig、uv、blink、vowels 等能力。索引检查绑定的每个形态键确有位移，无法证明动作质量。缺少测量、功能或文件摘要改变的候选列入 excluded。选出候选后，先将正侧面和斜面同原画对照。

## 修形与衣物

下列示例相互独立。只执行和当前需求有关的分支。编辑使用已保存的输入，在项目目录另存并重开复核。加 `--expect` 锁定源 SHA-256。用 `--protect` 声明不能改变的对象，保护失败时不要交付临时候选。

```powershell
& $p -X utf8 -B $run face-fit my-character --blend "$lib\sick-head.blend" --version face1 --recipe "$r\sick-face.json"
& $p -X utf8 -B $run deform-check my-character --from-version face1 --baseline "$lib\sick-head.blend" --recipe "$r\sick-test.json" --sheet face1.png
& $p -X utf8 -B $run base-fit my-character --blend "$lib\sick.blend" --version medium --recipe "$r\body-keys.json" --protect Face
& $p -X utf8 -B $run base-fit my-character --blend "$lib\sick.blend" --version body1 --recipe "$r\body-sick.json" --protect Socks
& $p -X utf8 -B $run garment-fit my-character --from-version body1 --version socks1 --reference "$lib\sick.blend" --body SiroinoSotai_PC --garment Socks --max-gap 0.06 --weights --protect Face Skirt SiroinoSotai_PC
& $p -X utf8 -B $run deform-check my-character --from-version socks1 --baseline "$lib\sick.blend" --recipe "$r\socks-test.json"
```

- [脸型参数](recipes/sick-face.json) 的 eye、mouth、nose 是正 X 一侧眼睛、嘴和鼻尖的世界坐标，面朝负 Y，Z 向上。换模型要重新量。face_width、jaw_width、chin_length、eye_distance、eye_width、eye_height、mouth_width 以 1 为原值。eye_tilt 是眼角斜率变化，eye_level、mouth_level、nose_depth 为相对头高的位移。对原始网格、每个形态键、also 中的部件和眼骨施加相同的空间变形。完整发型要另外检查穿插。
- 原配衣服优先用[同名键](recipes/body-keys.json)，follow_keys 只同步存在的键。需要改比例时用[身体样例](recipes/siroino-fit.json)。height 表示脚底到所选身体和可选 head 网格最高点的跨度，世界单位。肩宽、胯宽和腿长为局部变形系数，只在 Hips、Neck 静置骨架上使用。比例变化可能影响原服装兼容性。
- [分开适配](recipes/body-sick.json) 时 exclude 里的衣物保持原始位置。garment-fit 需要变形前后连接关系相同的身体，使用最近三角形的重心权重传递表面位移。max-gap 限制初始距离。只有明确需要重建蒙皮时才用 --weights，它会替换已有骨骼权重。裙摆和袖口有独立骨骼时优先保留原权重。紧邻两条腿、手指、松垂衣物时必须看实际匹配。
- `shape-transfer my-character --from-version face1 --version face2 --object Face --donor "$lib\sick-head.blend" --keys mouthSmileLeft mouthSmileRight --replace` 将供体相对键的世界空间位移叠到目标基准。只适用于尺度、朝向和顶点对应关系一致的版本。已有键默认拒绝覆盖，确需重置才用 --replace。脸型调整已经同步了原有表情，无需再自动覆盖。
- [关节](recipes/joints.json)、[Victoria](recipes/victoria-test.json)、[Iris](recipes/iris-test.json) 分别有测试参数。关节角度按骨骼局部 XYZ 轴给出，单位为度。表情拼图各列按 tests 顺序排列。测量在后台临时会话完成，不保存姿势。

`deform-check` 的 passed 要求每项都有实际位移且受影响边的第 99 百分位拉伸倍率不超过 max_p99，默认值 3 只是筛查线。--baseline 另算 regression_free。逐边检查当前超过筛查线且比基准再增逾 10% 的边、新塌缩至原长 1% 以下的边，以及峰值位移是否减少一半以上。二次元表情常将备用眼口部件收在头内，原始 Sick 的眨眼、张嘴也会触发绝对拉伸提示。两项结果都要保留，再核对合眼线、嘴角、视线和穿插。命令执行成功仍要读 JSON 中的测量结果。

## 新增和复建

`base-inspect` 支持 .blend、.fbx、.glb、.gltf、VRM 0.x。检查 inventory 中的拓扑摘要、UV、骨骼、未加权点、权重和偏差、空形态键及缺图。FBX 不载入动画，VRM 0.x 借助 glTF 导入并恢复键名，未还原 Unity、VRM 的全部着色与物理。未确认许可时只在授权范围内查看。

`base-import my-character --source <绝对路径> --profile <映射文件> --version source1` 使用[清单](bases.json)中单个 profile 对象作为映射文件。only 为原对象名，rename 在筛选之后应用，colors 将指定材质改为贴图平色，images 用于重连原节点的图像。路径相对于输入模型。形态、映射与输入指纹写进 .blend 的历史和来源文本。外部图片仍引用本机源目录，迁移时按需重连。

### 在新机器上复建

已有 `assets/bases/library.json` 时直接选用。首次复建时，在 Skill 下创建 `assets/bases/sources/`，把上表四份下载整理成下列相对路径。只需要列出的文件。保留 `sources/`，工程通过相对路径加载外部贴图。

| 放置位置 | 从下载中取出的文件 |
|---|---|
| `siroino/` | `SiroinoSotai.blend` 和 TEX 下的 `SiroinoSotaiNormal_PC_2k.png`、`SiroinoSotaiNormal_Mobile_2k.png`，三个文件放在一起 |
| `sick/` | FBX 下的 `Sick.fbx`，Texture 下的 `Body_Color.png`、`Face_Color.png`、`Hair_Color.png`、`Cloth_Base_color.png`、`Socks_Base_color.png`，以及下文的 `Cloth.fbx` |
| `Victoria_Rubin.vrm` | 保持文件名 |
| `iris.glb` | 将 `imprint-iris.glb` 改名为 `iris.glb` |

Sick v1.1 的服装位于 `Sick_Package.unitypackage`。按 gzip 压缩的 tar 读取，找到 `pathname` 内容为 `Assets/Sick/中身/FBX/Cloth.fbx` 的目录，将同目录的 `asset` 保存为 `sick/Cloth.fbx`。无需启动 Unity。

在 Skill 根目录运行以下命令，生成五个工程和本地索引。预览图不参与建库。

```powershell
$p = (Get-Command python -CommandType Application -ErrorAction Stop).Source
$run = (Resolve-Path scripts/run.py).Path
$src = (Resolve-Path assets/bases/sources).Path
$list = (Resolve-Path references/bases.json).Path
& $p -X utf8 -B $run base-index bases --catalog $list --prepare-from $src
```

`base-index` 不带 `--prepare-from` 时只为已有版本建索引。索引和工程都不覆盖，新增版本时换用新的 `--index` 文件，选取时在 `base-select` 指定同一文件。下载文件与清单中的校验值不符时，先核对版本。

SiroinoSotai 与 Sick 的模型按各自发布页的 CC0 使用。VRoid 限已核实的 β 样例。Iris 改编部分为 Apache-2.0，分发时保留所需许可及变更说明。第三方 SDK、标识及着色器另查授权。
