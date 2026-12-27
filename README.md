# 千幕

千幕是在本机运行的 AI 文化产业系统平台。仓库目录仍叫 `vodbase`。

当前进度：第一期、第二期、第三期、第四期、陈景天对话、看图校对、角色三维、指挥接口、社媒视频、风格模板库、AI 导演预设、防翻车纪律、剪映草稿导出、主工作台 + 分工作台、模型广场、TDesign 统一界面、宣发授权确认、Postiz 海外发布、本机 Casdoor 账号服务、ACE-Step 1.5 原模型配乐、代码动画四套引擎真实出片与已有 GLB 的 Blender 产品展示图都已落地。尚未完成：公网访问/隧道、OpenCreative 多语言原项目、ReelCue 原项目、Unique3D 本机生成、TT_AutoManga/MuseTalk/manga-image-translator 原项目等，详见 `vodbase-开发需求.md` 第二十七部分。

## 启动

双击 `start.bat`。浏览器打开 `http://127.0.0.1:8765`。

首次打开会进入登录页，先创建管理员账号；本机已经创建过管理员：账号 `admin`，初始密码 `qianmu123`，建议登录后在「设置 → 修改我的密码」里改掉。账号与权限由本机 Casdoor 服务（v4.38.0，`runtime/casdoor/extracted`，`127.0.0.1:8000`）统一管理，库文件单独放在 `data/casdoor.db`；登录校验、建账号、停用、重置密码和改密都走 Casdoor，千幕的 `accounts` 表只镜像角色和作品归属（PBKDF2 哈希用于 Casdoor 不可用时的回落），未登录时制作接口会返回 401。管理员在设置页「账号管理」可添加普通用户、审阅人和管理员，停用账号和重置密码；普通用户不显示模型管理、海外发布设置与备份。审阅人只能查看被指定作品并写审阅意见，不能改稿、确认或导出；作品审阅人在导出台接活信息里填写。顶栏显示局域网地址，设置环境变量 `QIANMU_HOST=0.0.0.0` 后重启服务可让同一局域网用局域网地址访问（仍需登录）；公网访问需要路由器端口映射或本机隧道。千幕启动时会自动拉起 Casdoor 并幂等初始化组织 `qianmu`、应用 `app-qianmu` 与角色 `qianmu-admin` / `qianmu-user` / `qianmu-reviewer`；登录页提供「通过 Casdoor 单点登录」（OAuth2 授权码，跳转 Casdoor 托管登录页后自动回到千幕），同时保留账号密码登录；设置页「账号服务（Casdoor）」可查看运行状态、在页内打开 Casdoor 后台；安装与排障说明见 `deploy/casdoor/README.md`。本地版不做 GitHub、微信等第三方账号登录，只使用本机账号密码登录与本地账号的 Casdoor 单点登录。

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
vodbase run 作品名 --from 分镜 --to 导出
vodbase backup list
vodbase backup create
vodbase backup restore 备份文件名
```

Windows 也可以运行开发目录里的 `vodbase.bat`（例如 `vodbase.bat run 作品名 --from 分镜 --to 导出`）。本机命令行 agent 相关命令不填 `--key` 时，读取 `config/agent.local.json`。

`vodbase run` 和网页向导走同一套调度函数，按 开始→剧本→定妆→分镜→预览→生成→配音→字幕→成片→导出 推进；仍停在确认剧本、确认预览、锁定音色、确认字幕校对、确认成片这些确认点，不会跳过成片确认，也不会在剧本未确认时继续。

`vodbase backup` 和设置页的「本机备份与恢复」会先关闭本机服务，再备份作品、数据库、水印、库文件、模板和非密钥设置到开发目录的 `backups/`，完成后按需重启服务；恢复前自动留一份当前状态。密钥文件不读取、不写入，也不放进备份。备份支持两种模式：**完整备份**打包全部作品文件（含 `shots` 逐镜中间文件与 `versions` 历史版本，较慢）；**快速备份**（`--mode quick` 或设置页选择）保留成片、剧本、配音、数据库、水印、库文件与设置，跳过 `shots`/`versions` 等中间产物，适合日常备份。设置页每个备份可点「校验」做 zip CRC、清单与必需文件（`data/qianmu.sqlite`、`data/casdoor.db`）完整性检查，不覆盖现有文件。

设置页还可以改输出目录（默认开发目录下的 `outputs/`，必须在开发目录内）、默认画幅和平台规格、回收站保留时长（0 表示不自动清理），并查看本机环境检查和六套自带字体的版权声明与许可证全文。设置页的「本机服务状态」显示千幕 / Casdoor / ACE-Step / Postiz 四个服务的运行与安装状态，未运行且可启动的服务可一键启动；「磁盘与清理」列出可清理的临时文件与缓存（`runtime/tmp`、pip/npm 缓存和测试残留）并支持一键清理（不动模型权重、数据库、作品和输出）；管理员仍使用初始密码 `qianmu123` 时，设置页顶部会给出改密提醒（`/api/auth/me` 返回 `password_is_default`）。

用量与费用：顶栏「用量与费用」或 `/usage`（接口 `GET /api/usage`，可带 `project_id`）按项目汇总 `usage_log` 的调用次数、成功与失败、耗时和费用估算，并可展开每个作品的模型明细、按模型和环节汇总以及最近调用；标明是估算，价格待核对或按量计费的模型只记次数不写金额，密钥只显示已有掩码。顶栏还显示本机访问地址（`http://127.0.0.1:8765`）和显卡是否正在用（来自本机检查，不做公网地址）。

模型管理：`/models` 补上服务商和模型的编辑、删除、启用或停用，一个服务商多个密钥可逐个移除；模型按文本、图片、视频、语音、向量、3D、翻译分组显示。修改只写本机 `config/models.local.json`（不把环境变量里的密钥写回文件）；保留原保存密钥和联通检查。接口 `POST/DELETE /api/models/providers/{id}`、`POST/DELETE /api/models/providers/{id}/keys[/index]`、`POST /api/models/custom`、`POST/DELETE /api/models/{model_id}`；界面只显示密钥掩码。

界面语言：步骤条、分台壳、分镜列表与三栏/缩略图条、各分工作台、设置、用量、模型管理、操作记录、通知、陈景天对话和常见错误提示都走 `locales.json` 的中英文案；`api/client.ts` 按当前界面语言翻译常见后端错误，切换语言不改已确认的作品内容。

操作记录与入口：新增 `/ops` 操作记录页，`GET /api/ops` 支持 `project_id`、`action`、`limit`、`offset` 并返回总数；设置页增加回收站、通知（`/notifications`）、操作记录三个入口，顶栏增加操作记录入口。

剪辑已有素材导入后跳到新的剪辑时间线台 `/project/{id}/studio/timeline`；旧版长页已移除，`/project/{id}` 自动跳转到新主工作台 `/project/{id}/studio/home`，原有区块都在对应分台里。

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

统一开发需求见 `docs/千幕-开发需求-融合版.md`（已融合扩展版、Grok Bot 主工作台/框架/PRINTFILM 补充与早期 `vodbase-开发需求.md`）；其余来源文档保留不动。

## 许可证

| 名称 | 地址 | 许可证 | 这一期用法 |
| --- | --- | --- | --- |
| Drama Skills | https://github.com/zenstory-ai/drama-skills | MIT | 编剧方法，技能副本在 `skills/drama-skills` |
| screenwriting-skills | https://github.com/jtydhr88/screenwriting-skills | MIT | 编剧方法，技能副本在 `skills/screenwriting-skills` |
| Cinetic | https://github.com/Leonxlnx/cinetic | MIT | 文字动效镜头由 `pipeline/cinetic.py` 调用技能副本 lettering/kinetic + Skia 渲染；上游 stage/sound 模块未随技能副本提供，不做写实画面 |
| HyperFrames | https://github.com/heygen-com/hyperframes | Apache 2.0 | 这一期画面包装路线，调用本机 `hyperframes render` |
| ffmpeg-skill | https://github.com/kajisho5/ffmpeg-skill | MIT | 拼接、烧字幕、响度和导出。技能副本在 `skills/ffmpeg-skill`。接不通时改用本机 FFmpeg，并写进开发日志 |
| FunASR | https://github.com/modelscope/FunASR | MIT（代码）；权重另有协议 | 中文字幕时间轴。字幕文字来自确认稿旁白或对白，校对确认后才烧进画面 |
| GPT-SoVITS | https://github.com/bilibili/GPT-SoVITS | MIT | 本机配音。正式配音前先试听并锁定音色。没有可用音色时用中文说明，不假装已经配音 |
| 思源黑体 Source Han Sans CN | https://github.com/adobe-fonts/source-han-sans | SIL Open Font License 1.1 | 自带中文正文、字幕和界面默认字体 |
| 思源宋体 Source Han Serif CN | https://github.com/adobe-fonts/source-han-serif | SIL Open Font License 1.1 | 自带标题、海报和书面正文 |
| 霞鹜文楷轻便版 LXGW WenKai Lite | https://github.com/lxgw/LxgwWenKai-Lite | SIL Open Font License 1.1 | 自带连环画旁白、文艺字幕；不太适合大段正文 |
| 得意黑 Smiley Sans | https://github.com/atelier-anchor/smiley-sans | SIL Open Font License 1.1 | 自带广告标题、视频标题、文字动效；不适合正文 |
| 站酷庆科黄油体 ZCOOL QingKe HuangYou | https://github.com/googlefonts/zcool-qingke-huangyou | SIL Open Font License 1.1 | 自带海报展示标题；只有一个字重 |
| Inter | https://rsms.me/inter/ | SIL Open Font License 1.1 | 自带英文和数字；不含汉字 |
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
| animation-skills | https://github.com/Hmzbo/animation-skills | MIT / Apache-2.0（仅取 Motion Canvas、Three.js、Manim、WebGPU 着色器四套） | 只借鉴功能和管线思路并登记到代码动画台，不硬拷外部源码；排除 remotion（非 OSI 开源）和 gsap-motion（带竞业条款） |
| Frame Atlas（画风预设结构参考） | — | 未复制任何代码、图片或原文案 | 只借鉴「媒介-色板-材质光影-提示词模板-动态建议-负面」的结构，全部为千幕原创 |
| TDesign（tdesign-vue-next、tdesign-icons-vue-next） | https://github.com/Tencent/tdesign-vue-next | MIT | 腾讯开源 Vue 3 组件库与图标，全站按钮、输入、下拉、标签、步骤条、弹窗和消息提示统一使用；主题色板映射到千幕米白深绿 |
| @google/model-viewer | https://github.com/google/model-viewer | Apache-2.0 | 三维资产台 GLB 模型页面预览 |
| @gltf-transform/core / functions / extensions | https://github.com/donmccurdy/glTF-Transform | MIT | 已有 GLB 模型压缩（dedup / weld / quantize），保留未压缩原件 |
| three / @pixiv/three-vrm | https://github.com/pixiv/three-vrm | MIT | 三维资产台 VRM 角色页面预览 |
| @tanstack/vue-table / embla-carousel-vue / @floating-ui/vue / @number-flow/vue | npm | MIT | 前端组件与微交互依赖（`vue-sonner` 已从 package.json 移除） |
| playwright-core | https://github.com/microsoft/playwright | Apache-2.0 | 代码动画无头逐帧渲染，驱动本机 Chrome/Edge 渲染 Canvas / Three.js / WebGL2 画面 |
| Manim Community | https://github.com/ManimCommunity/manim | MIT | 代码动画 Manim 引擎真实渲染（装在 `runtime/manim-venv` 0.22.1） |
| creative-director-skill | https://github.com/smixs/creative-director-skill | CC BY 4.0（保留署名 Serge Shima） | 广告洞察与概念技能副本在 `skills/creative-director`；尚未接入策划自动流程 |
| logo-design-skill | https://github.com/kaankiziltug/logo-design-skill | MIT | 品牌标识技能副本在 `skills/logo-design`（未带入真实标识库素材）；尚未接入自动流程 |
| Postiz | https://github.com/gitroomhq/postiz-app | AGPL-3.0 | 本机自托管海外发布（发帖与排期）。官方 Docker 镜像运行，不嵌入千幕前端；PostgreSQL、Redis、Temporal 数据都在 `runtime/postiz/`，没有改成 SQLite；Windows 本机实跑情况见开发日志 |
| Casdoor | https://github.com/casdoor/casdoor | Apache-2.0 | 本机账号与权限主责服务（v4.38.0 Windows 版，SQLite `data/casdoor.db`，端口 8000）；千幕登录、建账号、停用、改密和角色都走 Casdoor；安装与约定见 `deploy/casdoor/README.md` |

六套自带字体放在 `assets/fonts/` 对应子目录，每套旁边附自己的 `NOTICE.txt` 和非密钥许可证全文（`LICENSE.txt` / `LICENSE` / `OFL.txt`）。系统按用途自动选用，导出前授权说明写 SIL Open Font License 1.1。阿里巴巴普惠体、MiSans、OPPO Sans 不随千幕分发，也不放进 `assets/fonts/` 或提交 Git。

GPT-SoVITS 固定阅读地址是 `https://github.com/bilibili/GPT-SoVITS`。本机实际取用的代码若来自当前维护仓库，会在开发日志写明来源和版本。

现在不接入：social-auto-upload、script-to-shootable-storyboard、trimesh。Postiz 已按用户要求在本机自托管接入（只做海外发帖和排期，不含国内自媒体）。本地版不做 GitHub / 微信等第三方账号登录；Casdoor 只做本机账号密码登录与本地账号单点登录。

## 主工作台与分工作台

- 打开作品进入主工作台：顶部步骤进度条，左侧功能工具区，中间当前分工作台，右侧常驻陈景天。路径是 `/project/作品编号/studio/分台名`；旧版长页已按用户要求移除，`/project/作品编号` 自动跳到新主工作台。
- 分工作台：主工作台、编剧台、数字资产台、三维资产台、预演台、分镜台、导演拍摄台、画布台、画面生成台、配音字幕台、剪辑时间线台、导出台、能力库与我的流程。每台有「回到主工作台」和「送入下一步」。
- 一键生成和自定义组合并排：默认一键生成走原来的自动调度；进入能力库才展开勾选，可保存为「我的流程」，按账号隔离，首页「我的流程」可直接用流程开始创作。陈景天执行前会说明按一键还是按哪套自定义组合，并写明用户勾选、系统补齐和细项；对他说「用我的流程」可以按名字套用。确认点、看图校对和防翻车纪律在两种模式下都不能关。
- 自定义组合细项会真正写进调度：编剧技能和参考模板、角色定妆方式（三维/二维/跳过）、风格模板、导演/借用维度/布光/美学、画面路线偏好、配音音色、字幕样式、同时导出剪映草稿、写分镜后先做白模预演、多语言字幕和平台规格导出。不可用的能力会写入记录并说明改用备用做法。
- 编剧台分想法/小说、结构、剧本、视觉设定四个页签，结构页可选编剧技能和参考模板；数字资产台可编辑角色、场景、道具的提示词资产和连戏锁要点；三维资产台支持手动上传定妆图；分镜台有三栏、分镜列表和底部缩略图，可一键用导演预设润色本镜、跳转画布定位；导演拍摄台可逐镜写入机位、布光、美学和镜头语言；预演台按分镜生成白模帧（有 Blender 时以 Blender 渲染，没有 Blender 时用平面白模帧并写明改用二维定妆和连戏锁）；剪辑时间线台可调整镜头顺序和时长、保存后重写分镜并要求重新确认；配音字幕台可把校对后的字幕翻译成所选语言另写 SRT；导出台可导出 16:9、9:16、1:1、4:3、3:4 多平台规格并生成本机审片页。
- 能力库按环节分组浏览、筛选，显示每项能力的环节、来源、许可证、是否可用及原因、备用做法和不能关闭的项目，内置清单补上数字资产、预演、画布、时间线、字幕、多语言和交付。
- 画布用 Vue Flow：节点绑定能力、资产或镜头，连线表示引用，保存到作品目录 `画布.json`，与分镜同源；支持剧本/角色/场景/道具/镜头/试看图/视频片段/配音/字幕/风格模板/导演预设/导出任务节点；从分镜台可以带镜头号定位高亮；点选或选中全部镜头节点可以整组重跑；画布助手先出提案，确认应用后才写进画布。
- 顶栏显示环境就绪灯、磁盘剩余和费用上限摘要，来自 `/api/status`。
- 作品支持移到回收站、恢复和彻底删除：回收站条目在 `/api/trash`，作品文件在彻底删除前保留。工作台快捷入口会自动接续：有停在确认处的同类型/相关作品时直接继续（剧本→编剧确认、预览/成片→相应分台、确认成片的作品→导出台 `?focus=lang` 外语版本卡片），按钮提示写明接到哪部作品、停在哪一步；没有时再走新建/导入/选作品入口。
- 作品类型扩展：剧情影像支持微短剧、电影、电视剧；动画动漫可进入；立体内容的 3D 角色在确认剧本后走现有角色三维流程，场景和产品展示由 Blender 生成三个展示视角（没有 Blender 时用平面示意并写明回退）；声音与译制从「剪辑已有素材」导入后进入配音字幕台；画布支持按住 Shift 框选镜头节点。
- 配乐与音效：剪辑时间线台可上传配乐（循环压低音量铺满成片）和音效（按设定秒数放入），确认校对后重新烧进成片时自动混入；支持 wav、mp3、m4a、ogg、aac、flac。
- 外语配音版：配音字幕台可把已翻译的字幕（当前本机验证支持中文和英文）用本机 GPT-SoVITS 逐句配音，合成 `outputs/作品编号/multilang/成片-{语言}.mp4` 并附 SRT；其他语言先出翻译字幕并明确说明。陈景天和指挥接口支持「在画布上加上……连到分镜」先生成画布提案，回复「确认画布提案」才写进画布。
- 水印管理：按账号保存在 `watermarks/{账号}/`，支持文字水印和图片水印，可设多个并选定默认；导出样片默认用选定水印（没有时标出样片），正式成片默认不加、可选加。导出时也可临时换一个水印。
- 接活、报价与交付：作品可记客户或委托方、截止日期、交付范围、约定修改次数、接活状态和宣发授权；修改轮次超出约定只提示不自动改稿，并可记下客户确认。主工作台和导出台显示粗报价（时长、镜头数、已调用次数、按已核对单价估算的费用），可导出 `费用清单.md`。标记已交付时把成片、样片、字幕和交付文件存一份快照到 `outputs/作品编号/交付/`，之后修改再导出不覆盖；可打交付包 zip（含成片、样片、字幕、交付文件、费用清单、交付记录、交付说明，宣发文件仅在确认可宣发后放入）；作品可归档（不是删除也不是回收站）、取消归档和复制成新项目。
- 异步并行线路与显卡排队：互不依赖的步骤可在后台并行（白模预演、3D 场景/产品展示、角色定妆、多语言字幕翻译、外语配音）。需要显卡的线路按顺序排队，界面的「并行线路」显示每条线路的进度、显卡排队位次，可取消排队中的线路或正在进行的线路。接口：`GET/POST /api/projects/{pid}/lines`、`POST /api/lines/{line_id}/cancel`。
- 外语配音试听与锁定：外语正式配音前必须先试听（`POST /api/projects/{pid}/multilang-dub-preview`）并锁定该语言的配音音色（`POST /api/projects/{pid}/multilang-dub-lock`）；多语言字幕翻译与外语配音按语言各自记录，某种语言失败时其他语言和中文原版保留，失败原因显示在配音字幕台。
- 长镜头：电影、电视剧、微短剧、动画动漫里，确认稿明确要求长镜头或一镜到底时，分镜可标 `long_shot` 和 `continuous_seconds`，分镜文件里写明连续秒数，成片仍算一个长镜头不拆成多个镜头；普通镜头仍尽量不超过 3 秒。
- 开始创作导入：支持写一个想法、导入小说（`.txt`、`.md`、`.docx`，长篇小说按章节切分并可逐章读取）、导入现成剧本或文案；宣传广告可从客户简报开始。导入稿没确认前不能正式生成，改稿只改这一份，不丢重写。接口：`POST /api/intake/extract`、`POST /api/projects/{pid}/intake`、`POST /api/projects/{pid}/chapters/load`。docx 用标准库解析，无需额外依赖。
- 品牌植入（剧情影像和动画动漫）：开始创作或编剧台可填品牌名、产品或服务、允许露出方式、必须出现的名称或原句、不能出现的表述或画面、目标场次或集；没填不植入。策划单列植入安排，写剧本只落在已写明的场次、动作、道具、环境或对白，不破坏人物动机和情节；确认时给出植入核对，含品牌对白或动作改动要重新确认。
- 印刷 PDF：海报和连环画可填印刷宽、高和出血（毫米）。成片确认后按填写尺寸导出带出血的 `outputs/作品编号/印刷稿.pdf`（内置最小 PDF 写出，不依赖第三方库）；没填尺寸不导出也不编造毫米数。接口 `POST /api/projects/{pid}/print-pdf`，规格通过 `/intake` 的 `print_spec` 保存。
- 剪辑时间线台新增去静音（阈值 -35 dB、最短 0.6 秒、两侧留 0.2 秒，优先 ffmpeg-skill，失败回退本机 FFmpeg）和响度整理（-14 LUFS / -1 dBTP）；处理前自动留上一版，成片处理后要重新确认成片。接口 `POST /api/projects/{pid}/timeline/desilence`、`POST /api/projects/{pid}/timeline/loudness`。
- 按场次、按集、按页推进：电影按场次、微短剧和电视剧及动画按集、连环画按页、海报按张；先完成当前段并确认再进入下一段，已确认段保留，后面失败可从失败处继续。电影和平面作品全部段确认后先合成整稿，再确认整稿、写整片分镜、看成片；各段确认不代替整片确认。各集单独保存各自画面和成片文件，切换段时自动归档和恢复。接口：`GET /api/projects/{pid}/units`、`POST .../units/switch`、`.../units/next`、`.../units/prev`、`.../units/count`。
- 影视公司表格：可导出 `outputs/作品编号/表格/分场表.md`、`对白表.md`、`角色表.md`（`POST /api/projects/{pid}/tables/export`）。
- 小说分析：按已分好的章节逐章调用模型（超长章节按 6000 字分段），抽取人物、人物关系、情节线、场景、关键事件，再合并成全书结果；记录已分析章数、失败或超上限的章节和原因，部分未分析时如实写明不冒充已分析全书，模型不可用时只列原文称呼并标待核对。结果写入 `小说分析.md` / `小说分析.json` 和作品记录，可在编剧台回看逐章明细和适合先改编的章节范围；接口 `GET/POST /api/projects/{pid}/novel-analysis`。
- 上传实拍用于指定镜头：分镜台每一镜可上传实拍视频，按该镜画幅和时长裁切后用于这一镜（`POST /api/projects/{pid}/shots/{shot_id}/live-media`）；上传后会作废预览和成片确认，需要重新试看和确认。
- 影视公司补充：成片可标为粗剪、导演版或交付版（`POST /api/projects/{pid}/film-version`）；接活信息增加肖像、场地、音乐使用权，交付包附 `授权说明.txt`；电视剧和动画动漫可「下一季复用剧集圣经和已锁定角色」开新作品（`POST /api/projects/{pid}/next-season`）。老作品打开工作台时会自动补建按场/集/页分段。
- 工作台资产库：`/assets-library`（也挂顶栏「资产库」），可保存/上传品牌标识、品牌主色、字体，以及角色、场景、道具、服装、音乐；可按客户筛选避免串用；可从作品定妆、三维参考图、分镜静帧、提示词资产导入；只读列出 `library/characters` 与 `library/voices`。接口 `GET/POST /api/asset-library`、`DELETE /api/asset-library/{id}`、`GET /api/projects/{pid}/asset-sources`。
- 工作台首页：新增「待我确认」「进行中的作品」「按客户分组」；我的作品使用 `@tanstack/vue-table` 列表，支持搜索及按类型、进度、接活状态、客户筛选，显示客户或委托方与截止日期，点继续回到停住的分台（`continue_station`）。
- 通知：`notifications` 表按账号保存，长任务完成/失败时写入；页面用 TDesign `MessagePlugin`（`src/ui.ts`）弹出，顶栏通知面板可查看和标为已读，离开后回来仍在。接口 `GET /api/notifications`、`POST /api/notifications/read-all`、`POST /api/notifications/{id}/read`、`DELETE /api/notifications/{id}`。
- 广告公司补充：`GET /api/clients` 按客户分组；`POST /api/projects/{pid}/ad-brand` 保存已确认的品牌标识/片尾/行动号召复用；`POST /api/projects/{pid}/ad-versions` 一次导出 15 秒和 30 秒 × 横/竖/方画幅，成片不够长时跳过并说明；竖屏版本导出前按画面中央 80%×80% 比例检查安全区（只写比例，不写具体平台像素）。
- 代码动画台（W13）：`pipeline/code_animation.py` 登记 animation-skills 四套纯开源功能（Motion Canvas/Three.js/Manim/WebGPU 着色器，MIT / Apache-2.0），排除 remotion 和 gsap-motion；四套均已接通真实出片（Manim 用本机 `runtime/manim-venv` 0.22.1 渲染，Motion Canvas / Three.js / WebGPU 着色器由 `app/web/scripts/code_anim_render.mjs` + playwright-core 驱动本机 Chrome/Edge 无头逐帧渲染后 ffmpeg 编码，统一走「草稿抽帧检查 → 无头渲染 → ffmpeg 导出 MP4」，草稿（最多 6 秒 / 12fps / 960×540）与成片（最多 60 秒 / 24fps，Manim 成片最多 30 秒）两档，长片段按每段 240 帧自动分段渲染后拼接，输出在作品 `代码动画/<引擎>/`），本机缺运行时不假装出片。接口 `/api/code-animation/catalog`、`/api/projects/{pid}/code-animation[/spec|/run]`。 渲染出的片段可在代码动画台或剪辑时间线台「加入成片」：片段排在分镜之后，成片按片段延长、旁白尾部用静音补齐，加入/移出后需要到时间线台重新粗剪并重新确认成片。
- 原创画风预设库：`pipeline/art_styles.py` 内置 8 套千幕原创画风（手绘、水墨、赛璐璐、布偶微缩、3D 潮玩、绘本、纸艺拼贴、胶片摄影），含媒介、色板、材质与光影、通用提示词模板、动态建议、负面提示词和本机 Pillow 生成的色板预览图；可按媒介/标签/关键词筛选、套用到当前作品分镜与出图提示词（写入 `still_prompt_extra` 和 `画风预设.md`）、保存自定义画风。接口 `/api/art-styles`、`/api/projects/{pid}/art-style`。
- 逐场逐集镜头路线：`POST /api/projects/{pid}/units/routes` 为每一场/每一集/每一页按镜头自动分配画面路线并写入 `unit_routes`，编剧台可查看。
- 界面微交互：`@number-flow/vue` 数字滚动（报价、进度、磁盘）、SpinKit 风格纯 CSS 加载动画、按钮/卡片/通知的克制反馈；TDesign Message 通知、`@tanstack/vue-table` 列表、`embla-carousel-vue` 分镜缩略图横向预览、`@floating-ui/vue` 提示浮层。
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

## 冒烟测试

`python scripts/smoke_test.py` 会对着正在运行的本机服务走一遍关键真实接口：登录与默认密码字段、本机服务状态、模型/能力列表、代码动画四套引擎目录、创建临时作品与确认门禁、代码动画草稿真实出片、加入/移出成片、配音音色语种字段，最后把临时作品移入回收站并彻底删除；加 `--with-ace` 会额外生成一段 10 秒 ACE-Step 配乐。测试不修改已有作品，也不读取密钥。

## 迁移

先停止服务，再复制整个 `D:\github\vodbase`。作品、配置和密钥都在这个目录里。
| Lemo-Opuscar | https://github.com/lemomo-ai/lemo-opuscar | 代码 MIT；风格文档 CC BY-NC 4.0 | 99 种影片风格（15 类） | 风格化动画与创意镜头 | 仅用风格名称/分类元数据，按分类配色做法由千幕自写 Skia 渲染 | 不复制风格文档与演示素材；上游完整 Node 渲染器未接入 | `references/lemo-opuscar/catalog.json` + `pipeline/lemo.py` |
