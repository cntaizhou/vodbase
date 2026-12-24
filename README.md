# 千幕

千幕是在本机运行的 AI 文化产业系统平台。仓库目录仍叫 `vodbase`。

当前进度：第一期、第二期、第三期、第四期、陈景天对话、看图校对、角色三维、指挥接口、社媒视频、风格模板库、AI 导演预设和防翻车纪律都已做过，可选剪映草稿导出也已接入。这一期搭「主工作台 + 分工作台」架构：步骤进度条、功能工具区、分台三栏、画布台、能力库与我的流程，以及一键生成和自定义组合入口。不做登录、公网、宣发和海外发布。

## 启动

双击 `start.bat`。浏览器打开 `http://127.0.0.1:8765`。

停止：运行 `stop.bat`。

前端使用 Vue + TypeScript，源码在 `app/web/`。后台是本机 Python 网页服务。

## 开发日志和试跑记录

- 开发日志：`logs/开发日志.md`
- 试跑记录：`logs/` 下单独文件。两者互相指向，互不替代。

## 这一期怎么走

1. 工作台点「开始创作」，能看到七类：剧情影像、宣传广告、动画动漫、平面作品、立体内容、声音与译制、社媒视频。这一期可进入宣传广告、微短剧、海报、连环画和社媒视频。社媒视频默认 9:16，可改 16:9、4:3、1:1、3:4。工作台和开始创作旁有「风格模板库」。工作台和作品页有「陈景天」对话。也可以走原来的分步流程、编剧、宣传广告，或剪辑已有素材。界面可在中文和英文之间切换。多语言成片后面再做。
2. 进入宣传广告或微短剧，写下想法。也可以导入已有视频，做成可看的成片。
3. 查看并修改策划和稿，可以退回上一版。确认剧本之前，后面不能正式生成。回改已确认剧本后，要重新确认。确认时按真实配音对照目标时长，系统不编造语速。成片前会提示绝对化用语和没有写进确认稿的功效承诺，只提示，不自动删故事。
4. 确认剧本后，需要固定角色时先做角色定妆。有 Blender 时先确认头部渲染图，再确认全身渲染图。没有 Blender 或三维失败时，继续用二维定妆和连戏锁。然后再写分镜并做出试看。确认预览。
5. 正式生成画面后，先试听配音，锁定音色后才开始正式配音。没锁定前不开始正式配音。
6. 字幕时间轴出来后，在校对页改字、时间和断句。确认校对前，不把字幕烧进画面。确认后才烧录，再看成片。
7. 看成片并确认。可以按时间码写修改意见，系统只重做被指出的镜头。生图镜头可以局部改图。重做后要重新粗剪、重做时间轴并再校对。客户意见可以录回，不会自动改稿。
8. 导出样片或成片。样片可加上选定的文字水印。确认成片后，还可以选定封面，并导出无字幕母带、分轨、单独字幕和封面。也可以勾选「同时导出剪映草稿」，默认不勾选。不勾选时导出结果和原来一样。剪映草稿不代替成片交付。草稿默认不烧水印。默认只写到作品自己的导出目录。只有选择「装进本机剪映」时才写入剪映草稿库。剪辑已有素材也不能跳过成片确认。

确认剧本、确认预览、确认成片都会停下来等你确认。需要三维角色时，还要先确认头部渲染图，再确认全身渲染图。对话里说确认，和页面上点确认一样。试听锁定和字幕校对不代替这些确认。看图校对会留下记录；没有能看图的模型时，界面说明没有做画面内容校对。角色三维不代替 Unique3D，也不单独成为一条画面路线。

出图仍用火山 Seedream：预览 `Doubao-Seedream-5.0-flash`，正式 `Doubao-Seedream-5.5`。DeepSeek 只做文本。配音用本机 GPT-SoVITS。字幕时间轴用 FunASR。剪辑优先 ffmpeg-skill，接不通时改用本机 FFmpeg。画面不让模型画品牌字或类型词。

## 模型

模型管理预置 7 家服务商和 81 个模型。联通元景尽量先用。调用联通时去掉模型名前缀。价格或调用 ID 待核对的，界面显示「待核对」。

密钥写在 `config/models.local.json`，不要提交到 Git。示例见 `config/models.example.json`。

## 指挥接口

本机服务默认地址：`http://127.0.0.1:8765`。

- 发话：`POST /api/agent/message`
- 问进度：`GET /api/agent/status?project=作品名或编号`

每次调用都要带访问密钥。发话时可以放在请求头 `X-Agent-Key`，或 `Authorization: Bearer 密钥`，或 JSON 字段 `key`。问进度时用请求头带密钥。不带密钥或密钥不对时拒绝。一个密钥对应一个账号，只能操作这个账号的作品。接口不能代替用户跳过确认。用户同意后，再通过接口转告「确认」。

命令行：

```
vodbase agent say "做一条湖畔茶宣传广告"
vodbase agent say "确认" --project 作品名
vodbase agent status 作品名
```

Windows 也可以运行开发目录里的 `vodbase.bat`。本机命令行不填 `--key` 时，读取 `config/agent.local.json`。

密钥保存在 `config/agent.local.json`，不提交 Git，也不写进日志。设置页可以重新生成，页面只显示掩码。

返回字段：

| 字段 | 含义 |
| --- | --- |
| `reply` | 陈景天的中文回复 |
| `project_name` | 作品名 |
| `project_id` | 作品编号 |
| `step` | 当前步骤 |
| `status` | 当前状态 |
| `waiting_confirm` | 是否在等确认 |
| `waiting_for` | 等哪一项确认 |
| `stopped_for_cost` | 是否因费用上限停下 |
| `error` | 出错原因 |
| `handled` | 处理结果 |
| `preview` | 预览位置 |
| `film` | 成片位置 |

正式生成、角色三维和 3D 生成开始前，会检查开发目录所在磁盘剩余空间。不够时停下，并说明剩余空间和建议清理的内容。清理临时文件时不删除作品、素材、成片、配置和密钥。

没有密钥时，系统不会编造调用成功。纯代码画面路线仍可在本机做出文字动效成片。

## 本机要求

- Node 22+
- Python 3.11+
- FFmpeg 7+
- Git
- 角色三维需要 Blender。优先把便携版放在 `runtime/blender/`

所有生成文件放在 `D:\github\vodbase`。

## 许可证

| 名称 | 地址 | 许可证 | 这一期用法 |
| --- | --- | --- | --- |
| Drama Skills | https://github.com/zenstory-ai/drama-skills | MIT | 编剧方法，技能副本在 `skills/drama-skills` |
| screenwriting-skills | https://github.com/jtydhr88/screenwriting-skills | MIT | 编剧方法，技能副本在 `skills/screenwriting-skills` |
| Cinetic | https://github.com/Leonxlnx/cinetic | MIT | 完整套件这一期未接通，不把镜头标成已用 Cinetic 出画面 |
| HyperFrames | https://github.com/heygen-com/hyperframes | Apache 2.0 | 这一期画面包装路线，调用本机 `hyperframes render` |
| ffmpeg-skill | https://github.com/kajisho5/ffmpeg-skill | MIT | 拼接、烧字幕、响度和导出。技能副本在 `skills/ffmpeg-skill`。接不通时改用本机 FFmpeg，并写进开发日志 |
| FunASR | https://github.com/modelscope/FunASR | MIT（代码）；权重另有协议 | 中文字幕时间轴。字幕文字来自确认稿旁白或对白，校对确认后才烧进画面 |
| GPT-SoVITS | https://github.com/bilibili/GPT-SoVITS | MIT | 本机配音。正式配音前先试听并锁定音色。没有可用音色时用中文说明，不假装已经配音 |
| 思源黑体 Source Han Sans CN | https://github.com/adobe-fonts/source-han-sans | SIL Open Font License 1.1 | 自带中文字体和字幕 |
| character-3d | https://github.com/CheshireMew/character-3d | MPL-2.0 | 按定妆图做可编辑三维角色。技能副本在 `skills/character-3d`。示例美术素材不接入 |
| character-rig-craft | https://github.com/YILING0013/character-rig-craft | MIT | 绑骨、变形修正和动画检查。技能副本在 `skills/character-rig-craft` |
| awesome-muse-prompts | 提交 `cbd4c44` | MIT | 风格提示词模板。清洗后的数据在 `templates/style/`。许可原文在 `third_party/awesome-muse-prompts/`。不带入封面图和结果视频 |
| pyJianYingDraft | https://github.com/GuanYixuan/pyJianYingDraft | Apache-2.0 | 可选剪映草稿导出。固定版本 0.3.1，见 `requirements-jianying.txt`。许可原文在 `third_party/pyJianYingDraft/` |
| Blender | https://github.com/blender/blender | GPL | 后台 `blender -b` 建模和渲染。优先用开发目录 `runtime/blender/` 便携版 |
| Vue Flow（@vue-flow/core、background、controls） | https://github.com/bcakmakoglu/vue-flow | MIT | 画布台的节点与连线依赖，npm 包引入。未把整仓复制进项目，不带入演示素材 |
| PRINTFILM | https://github.com/yi1108/printfilm | MIT | 仅布局参考（步骤进度条、分镜三栏和底部缩略图的思路），未复制代码，不使用其名称、图标和演示素材 |
| Toonflow-app | https://github.com/HBAI-Ltd/Toonflow-app | MIT（只按现行 MIT 版理解） | 仅功能借鉴（画布、预演台、资产引用思路），未复制代码，不使用其 3D 素材 |
| AICON / ai-moive-studio | https://github.com/869413421/ai-moive-studio | Apache-2.0 | 仅功能借鉴（步骤感和节点编排思路），未复制代码 |
| LocalMiniDrama | https://github.com/xuanyustudio/LocalMiniDrama | MIT | 仅功能借鉴（列表与画布同源、整组重跑思路），未复制代码 |
| Jellyfish | https://github.com/Forget-C/Jellyfish | Apache-2.0 | 仅功能借鉴（拆场、候选对比和改前方案确认思路），未复制代码 |
| omniailab-ai-director | https://github.com/tomatoparkdao/omniailab-ai-director | MIT（与「禁止复制」声明冲突） | 只借鉴类别结构，导演、布光、美学和防翻车纪律全部用千幕自己的话重写，不复制原文 |
| 火宝短剧 huobao-drama | https://github.com/chatfire-AI/huobao-drama | CC BY-NC-SA 4.0 | 禁止商用，排除出产品，不做功能来源 |

GPT-SoVITS 固定阅读地址是 `https://github.com/bilibili/GPT-SoVITS`。本机实际取用的代码若来自当前维护仓库，会在开发日志写明来源和版本。

现在不接入：Postiz、social-auto-upload、script-to-shootable-storyboard、trimesh。

## 主工作台与分工作台

- 打开作品进入主工作台：顶部步骤进度条，左侧功能工具区，中间当前分工作台，右侧常驻陈景天。路径是 `/project/作品编号/studio/分台名`，旧版长页仍可从入口打开。
- 分工作台：主工作台、编剧台、数字资产台、三维资产台、预演台、分镜台、导演拍摄台、画布台、画面生成台、配音字幕台、剪辑时间线台、导出台、能力库与我的流程。每台有「回到主工作台」和「送入下一步」。
- 一键生成和自定义组合并排：默认一键生成走原来的自动调度；进入能力库才展开勾选，可保存为「我的流程」，按账号隔离，首页「我的流程」可直接用流程开始创作。陈景天执行前会说明按一键还是按哪套自定义组合，并写明用户勾选、系统补齐和细项；对他说「用我的流程」可以按名字套用。确认点、看图校对和防翻车纪律在两种模式下都不能关。
- 自定义组合细项会真正写进调度：编剧技能和参考模板、角色定妆方式（三维/二维/跳过）、风格模板、导演/借用维度/布光/美学、画面路线偏好、配音音色、字幕样式、同时导出剪映草稿、写分镜后先做白模预演、多语言字幕和平台规格导出。不可用的能力会写入记录并说明改用备用做法。
- 编剧台分想法/小说、结构、剧本、视觉设定四个页签，结构页可选编剧技能和参考模板；数字资产台可编辑角色、场景、道具的提示词资产和连戏锁要点；三维资产台支持手动上传定妆图；分镜台有三栏、分镜列表和底部缩略图，可一键用导演预设润色本镜、跳转画布定位；导演拍摄台可逐镜写入机位、布光、美学和镜头语言；预演台按分镜生成白模帧（有 Blender 时以 Blender 渲染，没有 Blender 时用平面白模帧并写明改用二维定妆和连戏锁）；剪辑时间线台可调整镜头顺序和时长、保存后重写分镜并要求重新确认；配音字幕台可把校对后的字幕翻译成所选语言另写 SRT；导出台可导出 16:9、9:16、1:1、4:3、3:4 多平台规格并生成本机审片页。
- 能力库按环节分组浏览、筛选，显示每项能力的环节、来源、许可证、是否可用及原因、备用做法和不能关闭的项目，内置清单补上数字资产、预演、画布、时间线、字幕、多语言和交付。
- 画布用 Vue Flow：节点绑定能力、资产或镜头，连线表示引用，保存到作品目录 `画布.json`，与分镜同源；支持剧本/角色/场景/道具/镜头/试看图/视频片段/配音/字幕/风格模板/导演预设/导出任务节点；从分镜台可以带镜头号定位高亮；点选或选中全部镜头节点可以整组重跑；画布助手先出提案，确认应用后才写进画布。
- 顶栏显示环境就绪灯、磁盘剩余和费用上限摘要，来自 `/api/status`。
- 作品支持移到回收站、恢复和彻底删除：回收站条目在 `/api/trash`，作品文件在彻底删除前保留。首页「多语言版本」入口可直接选择作品进入配音字幕台。
- 作品类型扩展：剧情影像支持微短剧、电影、电视剧；动画动漫可进入；立体内容的 3D 角色在确认剧本后走现有角色三维流程，场景和产品展示由 Blender 生成三个展示视角（没有 Blender 时用平面示意并写明回退）；声音与译制从「剪辑已有素材」导入后进入配音字幕台；画布支持按住 Shift 框选镜头节点。
- 配乐与音效：剪辑时间线台可上传配乐（循环压低音量铺满成片）和音效（按设定秒数放入），确认校对后重新烧进成片时自动混入；支持 wav、mp3、m4a、ogg、aac、flac。
- 外语配音版：配音字幕台可把已翻译的字幕（当前本机验证支持中文和英文）用本机 GPT-SoVITS 逐句配音，合成 `outputs/作品编号/multilang/成片-{语言}.mp4` 并附 SRT；其他语言先出翻译字幕并明确说明。陈景天和指挥接口支持「在画布上加上……连到分镜」先生成画布提案，回复「确认画布提案」才写进画布。
- 各台读写同一部作品的交接文件：`策划.md`、`剧本.md`、`视觉设定.md`、`分镜.md`、`分镜.json`、`图片提示词.md`、`视频提示词.md`、`镜头任务.json`、`画布.json`、`能力组合.json`、`剪辑单.md`。交接索引写在 `交接.json` 和 `交接.md`。修改前保留上一版。

## 风格模板库

导入脚本：`python scripts/import_style_templates.py`。可重复执行。结果在 `templates/style/templates.json` 和 `templates/style/index.json`。

页面入口：工作台「风格模板库」，或开始创作里的「从模板开始」。可以筛选、搜索、查看、复制，并套用到新作品或某个镜头。没有封面时显示文字卡片。管理员可以手动生成预览封面，默认不自动批量生成。用户可以把模板或当前作品另存为我的模板，只给自己看。

## 导演预设和防翻车纪律

预设数据在 `presets/`。开始创作和作品页都可以选风格预设，也可以不选。不选时按作品类型取基线。选定后写入 `视觉设定.md`，和连戏锁并列。分镜写出后，全片同一维度不再改。

提示词正文只写看得见的结果，不写器材型号、焦段数字和光圈值。防翻车纪律在 `presets/rules/anti-crash.md`，接入定妆、首帧和看图校对返工。同一镜头最多自动修正和复核 2 轮。确认点不变。

陈景天先读 `presets/index.json`，只有点名或按类型推荐时再读单张卡片。

## 剪映草稿导出

确认成片后，导出页可以勾选「同时导出剪映草稿」，默认不勾选。也可以单独点「导出剪映草稿」。草稿写在作品目录的 `export/jianying/作品名/`，并同步到 `outputs/local/作品编号/jianying/`。画面按镜头放无字幕片段，字幕放可编辑文本轨，配音、配乐和音效分轨。外语字幕每种语言单独一份草稿。相邻片段的起止时间先各自换成微秒再计算时长。

「装进本机剪映」才会写入剪映草稿库。写入前检查剪映是否在运行，运行中就拒绝并提示先退出。草稿名会校验，避免写到草稿库以外。同名旧草稿先备份到作品导出目录，失败时回滚。剪映未安装、版本打不开草稿或依赖没有装上时，页面给出说明，原来的成片导出不受影响。

依赖：`pip install -r requirements-jianying.txt`。`start.bat` 会尝试安装；装不上时仍可启动，只是不能导出剪映草稿。

## 迁移

先停止服务，再复制整个 `D:\github\vodbase`。作品、配置和密钥都在这个目录里。
