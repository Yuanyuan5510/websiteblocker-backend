# Website Blocker Backend

Website Blocker 的后端服务，基于 FastAPI 构建，负责域名拦截、hosts 文件维护、定时任务与桌面通知，通过 REST API 与 WebSocket 为前端和 Electron 浏览器提供能力。

- 版本：**2.0**
- 默认地址：`http://127.0.0.1:16411`
- API 前缀：`/api/v1`
- 完整接口文档：[API.md](API.md)

## 功能特性

- **域名拦截**：封禁/解封、批量封禁、启停切换、域名校验与去重
- **白名单**：白名单增删改查，白名单域名不写入 hosts
- **Hosts 管理**：按标记区块自动生成/移除拦截规则，修改后自动刷新 DNS
- **定时调度**：基于 Cron 的任务（block / unblock / update_hosts）与每日/每周报告，任务持久化
- **桌面通知**：跨平台通知（plyer）
- **数据管理**：数据库备份、恢复、备份清理，旧版本配置迁移
- **端口检测**：查看端口占用与占用进程信息
- **实时推送**：WebSocket 广播域名变更事件
- **应用信息**：查询应用路径、版本、程序位数，并支持远程优雅停止

## 技术栈

| 组件 | 说明 |
|---|---|
| Web 框架 | FastAPI + Uvicorn |
| 数据校验 | Pydantic v2 / pydantic-settings |
| 数据库 | SQLite + SQLAlchemy 2.x |
| 调度 | APScheduler（SQLAlchemyJobStore） |
| 通知 | plyer |
| 系统信息 | psutil |
| 打包 | cx_Freeze |

## 目录结构

```
backend/
├── app/
│   ├── main.py              # 应用入口、生命周期、鉴权中间件
│   ├── api/v1/endpoints/    # 各业务模块 API
│   ├── core/                # 域名、hosts、调度、通知等核心逻辑
│   ├── db/                  # 数据库连接与会话
│   ├── models/              # SQLAlchemy 数据模型
│   └── schemas/             # Pydantic 数据模型
├── API.md                   # 接口文档
├── requirements.txt         # 依赖
├── setup.py                 # cx_Freeze 打包配置
├── version_info.py          # 版本信息
└── test_db_connection.py    # 数据库连接自检脚本
```

## 快速开始

### 安装

```bash
pip install -r requirements.txt
```

### 启动

```bash
# 方式一：模块启动（必须带 -start，Windows 会自动请求管理员权限）
python -m app.main -start

# 方式二：uvicorn（开发调试，无管理员提权与 -stop 控制）
uvicorn app.main:app --host 127.0.0.1 --port 16411
```

### 停止

```bash
# 仅对通过 -start 或打包 exe 启动的实例有效
python -m app.main -stop
```

### 验证

| 入口 | 地址 |
|---|---|
| 健康检查 | `http://127.0.0.1:16411/health` |
| 应用信息 | `http://127.0.0.1:16411/api/v1/app` |
| Swagger | `http://127.0.0.1:16411/docs` |
| WebSocket | `ws://127.0.0.1:16411/ws` |

## 配置

服务参数通过环境变量或工作目录下的 `.env` 覆盖：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `SERVER_HOST` | `127.0.0.1` | 监听地址 |
| `SERVER_PORT` | `16411` | 监听端口 |
| `API_KEY` | 空 | 非空时，非本地请求需携带 `X-API-Key` |
| `ALLOWED_USER_AGENT` | 空 | 空表示不限制 User-Agent；非空时仅放行包含该字符串的 UA |
| `SCHEDULER_ENABLED` | `true` | 是否启用定时调度 |
| `DEBUG` | `false` | 调试模式 |

运行数据统一存放于 `%APPDATA%\WebsiteBlocker\`：

- `website_blocker.db`：SQLite 数据库
- `logs\website_blocker.log`：运行日志
- `backups\`：数据库备份
- `Find back.txt`：启动时写入当前 exe 路径
- `config.json`：旧版本配置，仅用于迁移

拦截规则写入系统 hosts 文件：`C:\Windows\System32\drivers\etc\hosts`。

## 主要 API

| 模块 | 路径 | 说明 |
|---|---|---|
| 应用 | `GET /api/v1/app` | 应用路径、版本、位数 |
| 应用 | `POST /api/v1/app/shutdown` | 优雅停止服务（`-stop` 调用） |
| 域名 | `/api/v1/domains/blocked` | 封禁域名管理 |
| 域名 | `/api/v1/domains/whitelist` | 白名单管理 |
| Hosts | `/api/v1/hosts` | 读取、备份、刷新、启用/禁用 |
| 调度 | `/api/v1/schedules` | 定时任务管理 |
| 通知 | `/api/v1/notifications` | 通知配置与开关 |
| 数据库 | `/api/v1/database` | 备份、恢复、表信息 |
| 配置 | `/api/v1/config` | 配置读取、更新、迁移 |
| 日志 | `GET /api/v1/error_log` | 读取错误日志 |

详细请求/响应说明见 [API.md](API.md)。

## 打包

使用 cx_Freeze，只能构建当前 Python 解释器对应架构：

```bash
# 64 位：使用 64 位 Python
pip install cx_Freeze
python setup.py build_exe --build-exe dist64

# 32 位：使用 32 位 Python 执行同样的命令
```

产物：

```
dist64/
├── WebsiteBlockerBackend.exe   # 主程序（GUI 模式，无控制台）
└── lib/                        # 依赖与 library.zip
```

运行：`WebsiteBlockerBackend.exe -start`，停止：`WebsiteBlockerBackend.exe -stop`。

## 持续集成（GitHub Actions）

工作流：[.github/workflows/build.yml](.github/workflows/build.yml)，在 `windows-latest` 上使用 Python 3.11 分别构建 **x64 / x86** 两套产物。

触发方式：

- 手动触发（`workflow_dispatch`）
- 推送 `v*` 标签
- 向 `main` 提交 Pull Request

构建产物（artifact）：

- `WebsiteBlockerBackend-win-x64`
- `WebsiteBlockerBackend-win-x86`

使用 GitHub CLI 触发并下载：

```bash
gh workflow run build.yml
gh run list --workflow=build.yml
gh run download <run-id> -n WebsiteBlockerBackend-win-x64
```

## 许可证

GPL 3.0，详见 [LICENSE.txt](LICENSE.txt)。

## 作者

yuanyuan5510 / wang.station
