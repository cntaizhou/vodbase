# 千幕

千幕是在本机运行的 AI 文化产业系统平台。仓库目录仍叫 `vodbase`。

当前进度：用户已于 2026-12-23 宣布开始开发，第一期进行中。第一期只做宣传广告或微短剧一集的竖切。

## 启动

双击 `start.bat`。浏览器打开 `http://127.0.0.1:8765`。

停止：运行 `stop.bat`。

前端使用 Vue + TypeScript，源码在 `app/web/`。后台是本机 Python 网页服务。

## 开发日志和试跑记录

- 开发日志：`logs/开发日志.md`
- 试跑记录：`logs/` 下单独文件。两者互相指向，互不替代。

## 第一期怎么走

1. 工作台点「开始创作」，能看到全部六类。
2. 进入宣传广告或微短剧，写下想法。
3. 查看并修改策划和稿，可以退回上一版。确认剧本之前，后面不能正式生成。
4. 确认剧本后写分镜并做出试看。确认预览。
5. 正式生成后看成片并确认。
6. 导出样片或成片。样片可加上选定的文字水印。

三处确认都会停下来等你点按钮：确认剧本、确认预览、确认成片。

## 模型

模型管理预置 7 家服务商和 81 个模型。联通元景尽量先用。调用联通时去掉模型名前缀。价格或调用 ID 待核对的，界面显示「待核对」。

密钥写在 `config/models.local.json`，不要提交到 Git。示例见 `config/models.example.json`。

没有密钥时，系统不会编造调用成功。纯代码画面路线仍可在本机做出文字动效成片。

## 本机要求

- Node 22+
- Python 3.11+
- FFmpeg 7+
- Git

所有生成文件放在 `D:\github\vodbase`。

## 许可证

| 名称 | 地址 | 许可证 | 第一期用法 |
| --- | --- | --- | --- |
| Drama Skills | https://github.com/zenstory-ai/drama-skills | MIT | 编剧方法，技能副本在 `skills/drama-skills` |
| screenwriting-skills | https://github.com/jtydhr88/screenwriting-skills | MIT | 编剧方法，技能副本在 `skills/screenwriting-skills` |
| Cinetic | https://github.com/Leonxlnx/cinetic | MIT | 宣传广告文字动效，使用 `skills/cinetic-studio/scripts/stage.py` |
| HyperFrames | https://github.com/heygen-com/hyperframes | Apache 2.0 | Cinetic 失败后的后备包装 |
| ffmpeg-skill | https://github.com/kajisho5/ffmpeg-skill | MIT | 拼接和导出；若尚未克隆则先用本机 FFmpeg |
| 思源黑体 Source Han Sans CN | https://github.com/adobe-fonts/source-han-sans | SIL Open Font License 1.1 | 自带中文字体 |

现在不接入：Postiz、social-auto-upload、script-to-shootable-storyboard、trimesh。

## 迁移

先停止服务，再复制整个 `D:\github\vodbase`。作品、配置和密钥都在这个目录里。
