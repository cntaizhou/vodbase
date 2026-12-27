<!-- readme-header:start -->

<p align="center">
  <img src="./assets/readme/nyxie-logo.png" width="100" height="100" alt="character-3d">
</p>

<h1 align="center">character-3d</h1>

<p align="center">
  <strong>让 AI 助手用 Blender 把你的角色立绘做成可编辑的 3D 模型。</strong>
</p>

<p align="center">
  <strong>中文</strong> · <a href="./README.en.md">English</a> · <a href="./README.ja.md">日本語</a> | <a href="./SKILL.md">文档</a> | <a href="./CONTRIBUTING.md">贡献</a> | <a href="https://github.com/CheshireMew/character-3d/issues">反馈</a>
</p>

<p align="center">
  <a href="https://x.com/0xCheshire" title="X"><img src="https://img.shields.io/badge/X-%400xCheshire-000000?logo=x&amp;logoColor=white" alt="X：@0xCheshire"></a>
  <a href="https://t.me/CheshireBTC" title="Telegram"><img src="https://img.shields.io/badge/Telegram-CheshireBTC-26A5E4?logo=telegram&amp;logoColor=white" alt="Telegram：CheshireBTC"></a>
  <a href="https://blog.blacknico.com/" title="Blog"><img src="https://img.shields.io/badge/Blog-blog.blacknico.com-2E7D32?logo=rss&amp;logoColor=white" alt="博客：blog.blacknico.com"></a>
  <a href="https://blacknico.com/" title="Homepage"><img src="https://img.shields.io/badge/Home-blacknico.com-1F6FEB?logo=googlechrome&amp;logoColor=white" alt="个人主页：blacknico.com"></a>
</p>

<p align="center">
  <a href="https://github.com/CheshireMew/character-3d/stargazers"><img src="https://img.shields.io/github/stars/CheshireMew/character-3d?style=flat" alt="GitHub Stars"></a>
  <a href="https://github.com/CheshireMew/character-3d/forks"><img src="https://img.shields.io/github/forks/CheshireMew/character-3d?style=flat" alt="GitHub Forks"></a>
  <a href="https://github.com/CheshireMew/character-3d/blob/main/LICENSE"><img src="https://img.shields.io/github/license/CheshireMew/character-3d?style=flat" alt="Repository License"></a>
</p>

<!-- readme-header:end -->

## 这个 Skill 能做什么？

装好 `character-3d`，你就可以在对话里让 AI 助手制作或修改 3D 角色。把立绘发给它，或者告诉它已有模型的文件路径。助手会用你电脑上的 Blender 建模，给你看不同角度的渲染图。你可以看图提修改意见，也可以打开 `.blend` 文件自己接着改。

| 你想做的事 | 它能帮你做什么 |
| --- | --- |
| 把立绘做成 3D 角色 | 从头建模或沿用你的底模，制作五官、服装和配饰，设置材质，交付 Blender 工程和建模脚本 |
| 找出模型和原画的差别 | 把原画轮廓叠到同角度的模型渲染图上，标出比例、位置和形状的差异 |
| 修改已有模型 | 只改你指定的部位，另存新版本，给你看同角度的前后对比图 |
| 让角色动起来 | 调整骨骼和表情，制作眨眼、说话口型等动作，检查动作中有没有变形或穿模 |
| 先整理建模资料 | 把立绘、三视图或视频整理成带部件拆解图和装配说明的 PDF 手册，可以按部件或图号查找 |

### 建模实例 · 夜希 Nyxie

<p align="center"><img src="./assets/readme/nyxie-art.png" width="30%" alt="夜希 Nyxie 原画"><img src="./assets/readme/nyxie-front.png" width="23%" alt="夜希的 Blender 模型正面"><img src="./assets/readme/nyxie-side.png" width="23%" alt="模型侧面"><img src="./assets/readme/nyxie-back.png" width="23%" alt="模型背面"></p>

左一是原画，右边是同一个 Blender 模型的正面、侧面和背面渲染图。

[下载《夜希 Nyxie AI 建模指导手册》](https://github.com/CheshireMew/character-3d/raw/refs/heads/main/examples/nyxie/nyxie-ai-modeling-guide.pdf)（中文 PDF，79 页，约 23 MB）<br>
仓库路径 [`examples/nyxie/nyxie-ai-modeling-guide.pdf`](./examples/nyxie/nyxie-ai-modeling-guide.pdf)

## 怎么用？

选一个支持 Agent Skills、能看图、读写本地文件和运行命令的 AI 助手。建模需要安装 Python 3 和 Blender。如果只做指导手册，可以跳过 Blender，按[工具说明](references/tools.md)安装 PDF 相关依赖。

### 1. 安装 Skill

在装有 Node.js 的电脑上打开终端，运行下面的命令，按提示选择你的 AI 助手。

```sh
npx skills add CheshireMew/character-3d
```

### 2. 在对话里提出需求

**有一张立绘，想做成模型**

附上角色立绘。如果有侧面图和背面图，也一起发给助手。

> 用 $character-3d 把这张立绘做成 3D 角色。先做头部，给我看正面和侧面。等我确认后再做全身，最后把 Blender 工程和渲染图给我。

**已经有模型，想改一处**

把 `.blend` 文件的路径发给助手，告诉它哪里要改、哪里要保留。

> 用 $character-3d 修改这个模型。把脸颊稍微收窄，下巴和眼睛保持原样。另存一版，给我看修改前后的对比。

**想先整理建模资料**

> 用 $character-3d 把这些图整理成一份 PDF 建模指导手册。按部件列出尺寸比例、材质和装配方式。原画里看不清的地方单独标出来。

## 详细文档

[工具安装与配置](references/tools.md) · [底模下载与适配](references/bases.md) · [原画与模型对比](references/alignment.md) · [制作建模指导手册](references/model-guide.md) · [表情与动作](references/motion.md) · [公开建模教程](references/tutorials.md)

## Star History

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/CheshireMew/character-3d/star-history/star-history-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/CheshireMew/character-3d/star-history/star-history.svg">
  <img alt="character-3d 的 GitHub 星标增长趋势" src="https://raw.githubusercontent.com/CheshireMew/character-3d/star-history/star-history.svg">
</picture>

## 许可与素材

本仓库的 Skill、脚本和配套文档采用 [MPL-2.0](LICENSE)。夜希的角色设计、原画、渲染图和示例手册仅用于项目展示，不在该许可范围内。仓库不含角色工程、源模型或贴图。第三方素材的来源见[底模清单](references/bases.json)，使用前请核对各自的授权。
