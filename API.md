# Website Blocker 后端 API 文档

- 版本：**2.0**
- 技术栈：FastAPI + Uvicorn + SQLAlchemy(SQLite) + APScheduler
- 默认地址：`http://127.0.0.1:16411`
- API 前缀：`/api/v1`

---

## 1. 端口与入口

| 类型 | 地址 | 说明 |
|---|---|---|
| HTTP API | `http://127.0.0.1:16411` | 后端主服务，默认仅监听回环地址 |
| API 基础路径 | `http://127.0.0.1:16411/api/v1` | 所有业务接口前缀 |
| WebSocket | `ws://127.0.0.1:16411/ws` | 实时推送域名变更事件、ping/pong |
| 健康检查 | `GET /health` | `{"status":"healthy","version":"2.0"}` |
| 版本 | `GET /version` | `{"version":"2.0"}` |
| 根路径 | `GET /` | 存在 `frontend/dist` 时返回前端页面，否则返回应用基本信息 |
| 静态资源 | `/assets/*` | 挂载自 `frontend/dist/assets` |
| Swagger 文档 | `GET /docs` | 在线调试 |
| ReDoc 文档 | `GET /redoc` | 只读文档 |
| OpenAPI | `GET /openapi.json` | OpenAPI 3 描述文件 |
| 前端开发端口 | `http://localhost:16410` | 仅出现在 CORS 允许列表，不是后端端口 |

端口可通过环境变量或 `.env` 覆盖：

```powershell
$env:SERVER_HOST="127.0.0.1"
$env:SERVER_PORT=16412
$env:ALLOWED_USER_AGENT=""   # 留空 = 不限制 User-Agent
$env:API_KEY=""              # 留空 = 不启用密钥校验
python -m app.main -start
```

启动/停止要求：

- 启动：命令行必须包含 `-start`；Windows 下会自动请求管理员权限（写 hosts 文件需要）
- 停止：命令行传入 `-stop`，会向正在运行的实例发送停止指令（无需管理员权限）

---

## 2. 通用约定

### 2.1 鉴权与访问控制

| 规则 | 说明 |
|---|---|
| 本地回环 | `127.0.0.1` / `::1` / `localhost` 直接放行 |
| 白名单路径 | `/health`、`/version`、`/ws`、`/docs`、`/redoc`、`/openapi.json`、`/favicon.ico`、`/api/v1/notifications/config`、`/api/v1/schedules`、`/api/v1/error_log` |
| API 密钥 | 配置了 `api_key` 时，非本地请求必须携带请求头 `X-API-Key: <key>` |
| User-Agent | 由 `allowed_user_agent` 配置；留空（默认）表示不限制，配置后仅放行包含该字符串的 UA |

### 2.2 错误响应格式

```json
{
  "success": false,
  "error": {
    "code": "resource_not_found",
    "message": "被阻止的域名不存在，ID: 1",
    "details": {}
  }
}
```

常见错误码：`validation_error`、`resource_not_found`、`resource_exists`、`invalid_domain`、`domain_already_blocked`、`file_operation_failed`、`permission_denied`、`scheduler_error`。

### 2.3 分页参数

列表类接口统一支持：

- `skip`：跳过记录数，默认 `0`
- `limit`：返回条数，默认 `100`，范围 `1~1000`

---

## 3. 应用信息

### GET /api/v1/app

获取当前应用路径、版本、程序位数。

响应：

```json
{
  "app_path": "I:\\python-32\\websitenlock\\4.0+\\backend",
  "version": "2.0",
  "bitness": 64
}
```

| 字段 | 说明 |
|---|---|
| `app_path` | 打包运行返回 exe 所在目录；源码运行返回 `backend` 目录 |
| `version` | 后端版本 |
| `bitness` | 当前运行进程位数，`32` 或 `64` |

### POST /api/v1/app/shutdown

优雅停止后端服务，由启动命令 `-stop` 调用。

```json
{"success": true, "message": "服务正在停止"}
```

若服务不是通过 `python -m app.main -start` / 打包 exe 启动（例如直接 `uvicorn app.main:app`），返回 `503`。

---

## 4. 域名管理

前缀：`/api/v1/domains`

### 4.1 被阻止域名

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/blocked?skip=0&limit=100` | 获取被阻止域名列表 |
| POST | `/blocked` | 添加被阻止域名 |
| POST | `/blocked/batch` | 批量添加 |
| DELETE | `/blocked/{domain_id}` | 删除 |
| PUT | `/blocked/{domain_id}/toggle` | 切换启用/停用状态 |

创建请求：

```json
{
  "domain": "example.com",
  "reason": "浪费时间",
  "category": "娱乐"
}
```

批量创建请求：

```json
{
  "domains": ["example.com", "test.com"],
  "reason": "模板应用",
  "category": "template"
}
```

批量响应：

```json
{
  "success_count": 2,
  "failure_count": 0,
  "failed_domains": [],
  "message": "成功阻止 2 个域名，失败 0 个域名"
}
```

域名响应：

```json
{
  "id": 1,
  "domain": "example.com",
  "reason": "浪费时间",
  "category": "娱乐",
  "active": true,
  "created_at": "2026-12-03T15:00:00",
  "updated_at": null
}
```

删除响应：

```json
{"success": true, "message": "Domain example.com unblocked successfully", "domain": "example.com"}
```

> 域名会自动转小写并去掉 `www.` 前缀；已存在于白名单的域名不允许封禁。

### 4.2 白名单

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/whitelist?skip=0&limit=100` | 获取白名单列表 |
| POST | `/whitelist` | 添加白名单域名 |
| PUT | `/whitelist/{domain_id}` | 更新白名单信息 |
| DELETE | `/whitelist/{domain_id}` | 删除白名单域名 |

添加请求：

```json
{"domain": "example.com", "reason": "工作需要"}
```

更新请求（仅 `reason` 可改）：

```json
{"reason": "长期需要"}
```

白名单作用：生成 hosts 时跳过该域名；若域名已在白名单，则禁止加入封禁列表。

---

## 5. Hosts 文件管理

前缀：`/api/v1/hosts`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `""` | 读取 hosts 文件内容，返回 `{"content": "..."}` |
| POST | `/backup` | 备份 hosts，返回 `backup_path` |
| POST | `/refresh` | 从数据库重新生成阻止区块并刷新 DNS |
| GET | `/domains` | 提取 hosts 中的域名列表 |
| POST | `/disable` | 移除阻止区块（禁用全部拦截） |
| POST | `/enable` | 重新写入阻止区块（启用全部拦截） |

阻止区块格式：

```text
# WEBSITE BLOCKER START
127.0.0.1 example.com
127.0.0.1 www.example.com
# WEBSITE BLOCKER END
```

仅修改标记区块内的内容，不会影响系统原有 hosts 配置。

---

## 6. 端口检测

前缀：`/api/v1/ports`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `""` | 列出当前进程及系统正在使用的端口 |
| GET | `/check?ports=80&ports=443` | 批量检查端口可用性 |
| GET | `/check/{port}` | 检查单个端口 |

批量检查响应：

```json
[
  {
    "port": 80,
    "available": false,
    "in_use": true,
    "process": {
      "pid": 1234,
      "name": "nginx.exe",
      "cmdline": "nginx: worker process",
      "status": "LISTEN"
    }
  }
]
```

---

## 7. 定时调度

前缀：`/api/v1/schedules`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `""` | 获取所有调度任务 |
| GET | `/{schedule_id}` | 获取单个任务 |
| POST | `""` | 添加任务 |
| POST | `/{schedule_id}/toggle` | 启用/停用任务 |
| PUT | `/{schedule_id}` | 更新任务 |
| DELETE | `/{schedule_id}` | 删除任务 |
| POST | `/restart` | 重启调度器 |

创建请求：

```json
{
  "name": "工作日上午阻止娱乐网站",
  "task_type": "block",
  "cron_expression": "0 9 * * 1-5",
  "description": "工作日 9 点自动阻止",
  "params": {"domains": ["youtube.com", "bilibili.com"]},
  "active": true
}
```

- `task_type` 可选值：`block`、`unblock`、`update_hosts`
- `cron_expression` 为标准 5 段 Cron（分 时 日 月 周）
- `params.domains`：`block` / `unblock` 类型必填
- 任务持久化在 `apscheduler_jobs` 表，重启后自动加载
- 内置任务：`daily_report`（每天 0 点）、`weekly_report`（每周一 0 点）

任务响应：

```json
{
  "id": "e72589f8-b319-46d4-b600-3f07c999a087",
  "name": "工作日上午阻止娱乐网站",
  "task_type": "block",
  "cron_expression": "0 9 * * 1-5",
  "description": "工作日 9 点自动阻止",
  "params": {"domains": ["youtube.com"]},
  "active": true,
  "created_at": "2026-12-03T15:00:00",
  "updated_at": null,
  "next_run_time": "2026-12-04T09:00:00+08:00"
}
```

---

## 8. 通知

前缀：`/api/v1/notifications`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/config` | 获取通知配置 |
| PUT | `/config` | 更新通知配置 |
| POST | `/toggle` | 切换通知开关 |

获取响应：

```json
{
  "enabled": true,
  "notification_frequency": "immediate",
  "backend": "plyer",
  "platform": "Windows"
}
```

更新请求：

```json
{"enabled": true, "notification_frequency": "daily"}
```

`notification_frequency` 可选：`immediate`、`daily`、`weekly`。

---

## 9. 数据库管理

前缀：`/api/v1/database`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/tables` | 表列表、行数、列结构 |
| GET | `/info` | 数据库文件路径、大小、修改时间 |
| POST | `/backup` | 备份数据库（自动保留最近 10 份） |
| GET | `/backups` | 备份文件列表 |
| POST | `/restore/{backup_filename}` | 从备份恢复 |
| DELETE | `/backups/{backup_filename}` | 删除备份 |

备份响应：

```json
{
  "success": true,
  "message": "Database backed up successfully",
  "backup_path": "C:\\Users\\<user>\\AppData\\Roaming\\WebsiteBlocker\\backups\\website_blocker_backup_20261203_150000.db",
  "backup_filename": "website_blocker_backup_20261203_150000.db",
  "backup_time": "2026-12-03T15:00:00"
}
```

> `backup_filename` 仅允许备份目录内的文件名，`../`、子目录等路径会被拒绝（400）。

---

## 10. 配置管理

前缀：`/api/v1/config`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `""` | 获取全部配置 |
| PUT | `""` | 批量更新配置 |
| POST | `/reset` | 重置为默认配置 |
| POST | `/migrate` | 从旧版 `config.json` 迁移（不存在返回 404） |
| GET | `/check-migration` | 检查是否存在旧版配置 |

配置分组：`general`、`ui_settings`、`backup`、`logging`、`version_check`、`templates`、`version`。

更新请求示例：

```json
{
  "general": {"language": "zh-CN", "auto_clear_on_exit": true},
  "version_check": {"enabled": false}
}
```

---

## 11. 错误日志

### GET /api/v1/error_log?limit=100

读取 `%APPDATA%\WebsiteBlocker\logs\website_blocker.log` 中的 `ERROR` / `CRITICAL` 记录，按时间倒序返回。

```json
{
  "status": "success",
  "message": "Error logs retrieved successfully",
  "data": [
    {
      "timestamp": "2026-12-03 15:00:00",
      "level": "ERROR",
      "message": "示例错误信息",
      "module": "app.main"
    }
  ]
}
```

---

## 12. WebSocket

- 地址：`ws://127.0.0.1:16411/ws`
- 连接成功消息：

```json
{
  "type": "connection_established",
  "message": "WebSocket连接成功",
  "timestamp": "2026-12-03T15:00:00",
  "version": "2.0"
}
```

- 心跳：客户端发送 `{"type":"ping"}`，服务端返回 `{"type":"pong","timestamp":"..."}`
- 服务端主动推送：
  - `domain_updated`：单条域名新增/删除/切换
  - `batch_domains_updated`：批量新增结果

---

## 13. 数据与日志路径

Windows 下统一位于 `%APPDATA%\WebsiteBlocker\`：

| 文件/目录 | 说明 |
|---|---|
| `website_blocker.db` | SQLite 数据库 |
| `logs\website_blocker.log` | 运行日志（10MB 轮转，保留 5 份） |
| `backups\` | 数据库备份 |
| `Find back.txt` | 启动时写入当前 exe 路径，便于找回程序位置 |
| `config.json` | 旧版本配置，仅用于迁移 |

---

## 14. 调用示例

```powershell
# 应用信息
curl.exe http://127.0.0.1:16411/api/v1/app

# 添加封禁域名
curl.exe -X POST http://127.0.0.1:16411/api/v1/domains/blocked `
  -H "Content-Type: application/json" `
  -d '{"domain":"example.com","reason":"测试","category":"test"}'

# 查看调度任务
curl.exe http://127.0.0.1:16411/api/v1/schedules

# 携带 API 密钥（服务端配置 api_key 后）
curl.exe http://127.0.0.1:16411/api/v1/config -H "X-API-Key: your-key"

# 停止后端服务（打包 exe）
WebsiteBlockerBackend.exe -stop
```
