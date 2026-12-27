# 千幕导演预设库

这里保存千幕自己整理的导演风格、布光、机位和美学配方。卡片用千幕自己的话写成，不绑定模型。

- 索引：`presets/index.json`。先读索引。
- 导演卡片：`presets/director/`。每位一张。
- 布光和机位：`presets/camera-light/`。
- 美学配方：`presets/aesthetic/`。
- 作品类型基线：`presets/baselines.json`。
- 防翻车纪律：`presets/rules/anti-crash.md`。

提示词正文只写看得见的结果，不写器材型号、焦段数字、光圈值和档位名。运镜用词优先用已接入的运镜术语。

重新生成数据：`python scripts/build_director_presets.py`。
