# 千幕

千幕是在本机运行的 AI 文化产业系统平台。仓库目录仍叫 `vodbase`。

当前进度：第一期、第二期、第三期、第四期和陈景天对话、看图校对已通过。这一期做角色三维。需要固定角色形象时，确认剧本后先做角色定妆；有 Blender 就做成可编辑三维角色，先确认头部渲染图，再确认全身渲染图。没有 Blender 或三维失败时，改用原来的二维定妆和连戏锁。不做指挥接口、社媒视频、导演预设和剪映导出。不做登录、公网、宣发和海外发布。

## 启动

双击 `start.bat`。浏览器打开 `http://127.0.0.1:8765`。

停止：运行 `stop.bat`。

前端使用 Vue + TypeScript，源码在 `app/web/`。后台是本机 Python 网页服务。

## 开发日志和试跑记录

- 开发日志：`logs/开发日志.md`
- 试跑记录：`logs/` 下单独文件。两者互相指向，互不替代。

## 这一期怎么走

1. 工作台点「开始创作」，能看到全部六类。这一期可进入宣传广告和微短剧。工作台和作品页有「陈景天」对话。也可以走原来的分步流程、编剧、宣传广告，或剪辑已有素材。多语言后面再做。
2. 进入宣传广告或微短剧，写下想法。也可以导入已有视频，做成可看的成片。
3. 查看并修改策划和稿，可以退回上一版。确认剧本之前，后面不能正式生成。回改已确认剧本后，要重新确认。确认时按真实配音对照目标时长，系统不编造语速。成片前会提示绝对化用语和没有写进确认稿的功效承诺，只提示，不自动删故事。
4. 确认剧本后，需要固定角色时先做角色定妆。有 Blender 时先确认头部渲染图，再确认全身渲染图。没有 Blender 或三维失败时，继续用二维定妆和连戏锁。然后再写分镜并做出试看。确认预览。
5. 正式生成画面后，先试听配音，锁定音色后才开始正式配音。没锁定前不开始正式配音。
6. 字幕时间轴出来后，在校对页改字、时间和断句。确认校对前，不把字幕烧进画面。确认后才烧录，再看成片。
7. 看成片并确认。可以按时间码写修改意见，系统只重做被指出的镜头。生图镜头可以局部改图。重做后要重新粗剪、重做时间轴并再校对。客户意见可以录回，不会自动改稿。
8. 导出样片或成片。样片可加上选定的文字水印。确认成片后，还可以选定封面，并导出无字幕母带、分轨、单独字幕和封面。剪辑已有素材也不能跳过成片确认。

确认剧本、确认预览、确认成片都会停下来等你确认。需要三维角色时，还要先确认头部渲染图，再确认全身渲染图。对话里说确认，和页面上点确认一样。试听锁定和字幕校对不代替这些确认。看图校对会留下记录；没有能看图的模型时，界面说明没有做画面内容校对。角色三维不代替 Unique3D，也不单独成为一条画面路线。

出图仍用火山 Seedream：预览 `Doubao-Seedream-5.0-flash`，正式 `Doubao-Seedream-5.5`。DeepSeek 只做文本。配音用本机 GPT-SoVITS。字幕时间轴用 FunASR。剪辑优先 ffmpeg-skill，接不通时改用本机 FFmpeg。画面不让模型画品牌字或类型词。

## 模型

模型管理预置 7 家服务商和 81 个模型。联通元景尽量先用。调用联通时去掉模型名前缀。价格或调用 ID 待核对的，界面显示「待核对」。

密钥写在 `config/models.local.json`，不要提交到 Git。示例见 `config/models.example.json`。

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
| Blender | https://github.com/blender/blender | GPL | 后台 `blender -b` 建模和渲染。优先用开发目录 `runtime/blender/` 便携版 |

GPT-SoVITS 固定阅读地址是 `https://github.com/bilibili/GPT-SoVITS`。本机实际取用的代码若来自当前维护仓库，会在开发日志写明来源和版本。

现在不接入：Postiz、social-auto-upload、script-to-shootable-storyboard、trimesh。

## 迁移

先停止服务，再复制整个 `D:\github\vodbase`。作品、配置和密钥都在这个目录里。
