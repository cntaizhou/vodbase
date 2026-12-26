# 千幕本机 Casdoor 账号服务

官方来源：https://github.com/casdoor/casdoor （Apache-2.0）
本机版本：v4.38.0（Windows x86_64 发行包，自带内嵌前端与 SQLite 驱动）

## 部署位置（都在开发目录内，不提交 Git）

- 程序与内嵌前端：`runtime/casdoor/extracted/`（`casdoor.exe`、`web/build`、`conf/app.conf`）
- 发行包：`runtime/casdoor/casdoor_Windows_x86_64.zip`
- SQLite 数据库：`data/casdoor.db`（WAL 模式，与千幕业务库 `data/qianmu.sqlite` 分开）
- 千幕侧配置：`config/casdoor.local.json`（不提交 Git；含 Casdoor 超级管理员账号、应用 clientId/clientSecret）
- 进程号：`runtime/casdoor/casdoor.pid`

## 端口与地址

- Casdoor 管理后台与 API：`http://127.0.0.1:8000`
- 千幕账号接入：`pipeline/casdoor.py`，由 `app/auth.py` 调用；千幕服务启动时会自动拉起 Casdoor
- 单点登录（OAuth2 授权码）：`GET /api/auth/casdoor/login?next=...` 跳转 Casdoor 托管登录页，回调 `GET /api/auth/casdoor/callback` 用授权码换 token 并建立千幕会话；应用 `app-qianmu` 已登记回调地址 `http://127.0.0.1:8765/api/auth/casdoor/callback`（连同 localhost 与当前访问来源自动补登记）
- 本地版不做 GitHub、微信等第三方账号登录（2026-12-26 用户确认）：Casdoor 只做本机账号密码登录、账号/角色管理与本地账号的单点登录，不在 Casdoor 里配置 OAuth 第三方提供商

## 千幕内的约定

- 组织：`qianmu`；应用：`app-qianmu`（关闭自助注册，账号由千幕管理员在千幕「设置 → 账号管理」里添加）
- 角色：`qianmu-admin`（管理员）、`qianmu-user`（普通用户）、`qianmu-reviewer`（审阅人）
- 千幕管理员账号：Casdoor 里的 `qianmu/admin`，初始密码 `qianmu123`（与千幕首次管理员一致；在千幕「设置 → 修改我的密码」改密会同步改 Casdoor）
- Casdoor 自带超级管理员 `built-in/admin`（初始密码 `qianmu123`）只用于千幕后端调用 Casdoor 管理接口，不直接用于千幕登录

## 启停

- 千幕启动（`start.bat` 或 `python -m app.server`）时自动启动并做幂等初始化（组织、应用、角色、管理员账号）
- 登录时若发现 Casdoor 未运行会自动拉起
- `stop.bat` 会同时停止千幕与 Casdoor
- 备份/恢复/停服前会先关闭 Casdoor，保证 SQLite 的 WAL 落盘一致；备份把 `data/`（含 `data/casdoor.db`）一起打包

## 手工启动（排障用）

在 `runtime/casdoor/extracted` 目录运行 `casdoor.exe`，或调用：

```python
from pipeline import casdoor
casdoor.ensure_daemon()
casdoor.status()
casdoor.ensure_provisioned()
```

`pipeline/casdoor.py` 每次启动会生成 `runtime/casdoor/extracted/conf/app.conf`（SQLite 连接串带 `busy_timeout(15000)` 与 `journal_mode(WAL)`，防止数据库锁报错）。
