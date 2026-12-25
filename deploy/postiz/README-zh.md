# Postiz 中文本地化说明（本机自托管）

本目录记录千幕对官方 Postiz 镜像（`ghcr.io/gitroomhq/postiz-app:latest`，v2.31.0）做的本地化修改，便于审计、重建和迁移。

- 上游仓库：https://github.com/gitroomhq/postiz-app
- 许可证：AGPL-3.0（修改后的镜像只在本机私有运行；修改脚本随仓库提供，符合 AGPL 对应源码要求）
- 基础镜像内已包含上游全部 365 个前端源文件及 14 种语言 translation.json；官方 `zh/translation.json` 已覆盖 1190 个 i18n key，但默认语言为 `en`，且部分界面文案未走 i18n。

## 修改内容

1. **默认语言改为中文**
   - `libraries/react-shared-libraries/src/translation/i18n.config.ts`：`fallbackLng = 'zh'`，`languages` 以 `zh` 开头；cookie 名改为 `qianmu-postiz-lang`，避免浏览器旧 `i18next=en` cookie 覆盖中文默认显示（仍可在语言菜单切换并记住选择）。
   - `libraries/react-shared-libraries/src/translation/i18next.ts`：检测顺序改为只读 cookie，未设 cookie 时使用 `zh`。
   - `apps/frontend/src/proxy.ts`：没有语言 cookie 时一律 `lng = 'zh'`（忽略浏览器 `Accept-Language`）；用户仍可在语言菜单手动切到其他语言。
   - `apps/frontend/src/app/(provider)/layout.tsx`、`apps/frontend/src/app/(extension)/layout.tsx`：`language="zh"`。
   - `apps/frontend/src/app/(app)/layout.tsx` 使用 `fallbackLng`，自动变为 `zh`。

2. **硬编码英文界面文案改成中文**
   - 用 `deploy/postiz/zh-patch/translate_zh.py` 对前端 `apps/frontend/src/**/*.tsx` 里未走 i18n 的 JSX 文本、`placeholder/title/aria-label/alt/label` 属性及常见错误提示做精确替换（共 101 个文件、312 处）。
   - 另外手工替换：
     - 登录/注册页右侧宣传语：`Over 20,000+ Entrepreneurs use Postiz To Grow Their Social Presence` → 中文。
     - `auth/login-required`：`Login to use the wizard to generate API code` → 中文。
   - 各频道（YouTube、GMB、Reddit 等）设置表单里未接 i18n 的 `label`/`placeholder` 文案也已翻译。

3. **重新构建**
   - 在容器内 `apps/frontend` 执行 `next build`（`.next` 原目录备份为 `.next.orig`，构建通过后重启前端）。
   - 修改后的容器提交为本地镜像 `qianmu-postiz-zh:latest`，`docker-compose.yml` 的 `postiz` 服务改用该镜像；其余 6 个容器继续使用官方镜像。

## 重建步骤

```bash
# 1. 从基础镜像起容器后，把 translate_zh.py 应用到容器内前端源码
docker cp apps/frontend/src <container>:/app/apps/frontend/src
docker cp libraries/react-shared-libraries/src/translation <container>:/app/libraries/react-shared-libraries/src/translation
docker cp apps/frontend/src/proxy.ts <container>:/app/apps/frontend/src/proxy.ts

# 2. 在容器内构建并重启前端
docker exec <container> sh -c 'cd /app/apps/frontend && NODE_OPTIONS=--max-old-space-size=4096 node /app/node_modules/.bin/next build'
docker restart <container>

# 3. 提交为本地镜像并更新 compose
docker commit <container> qianmu-postiz-zh:latest
```

## 未修改部分

- 登录页右侧的第三方用户评价已翻译为中文（仅作本地展示翻译，英文原文见上游仓库）。
- 后端（NestJS）部分英文校验错误消息不在本次前端翻译范围；界面主要按钮、导航、表单、提示均已中文化。
- 用户手动在语言菜单切换其他语言后，界面按所选语言显示（官方自带翻译）。
