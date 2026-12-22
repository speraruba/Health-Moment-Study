# Health Moments Study Web App

Flask web app for participant onboarding, baseline setup, Qualtrics survey links, and weekly completion tracking.

## English

### Features
- Participant login with `Name + Participant ID`
- Consent content shown on the login page
- First-time participants must complete the Baseline survey and select a dashboard start date before entering Dashboard
- The Start Date dropdown offers 5 options, from tomorrow (today + 1) through today + 5
- Dashboard provides Morning and Moment Qualtrics survey links
- Dashboard shows weekly Morning completion and Moment response counts
- Qualtrics webhook updates survey completion data
- The baseline page checks for completion while visible, one request at a time. It backs off on failures and stops when the survey is complete.

### Tech Stack
- Flask
- MySQL
- mysql-connector-python
- python-dotenv

### Project Structure
```text
app.py                    # app factory + blueprint registration
models.py                 # lightweight data models
blueprints/
  auth.py                 # login, baseline setup, baseline status routes
  dashboard.py            # dashboard page and dashboard status route
  webhook.py              # Qualtrics webhook route
services/
  db_service.py           # MySQL connection, schema bootstrap, SQL access
  time_service.py         # timestamp and timezone helpers
  session_service.py      # baseline session and status payload helpers
  dashboard_service.py    # dashboard week and completion logic
  webhook_service.py      # webhook persistence logic
templates/
static/
tests/
```

### Important Routes
- `GET/POST /` - Login
- `GET/POST /baseline-info` - Baseline setup page
- `POST /api/user-exists` - Check the participant ID before login. Older pages can still use GET. Registration requires explicit confirmation.
- `GET /baseline-status` - Baseline setup status JSON
- `GET /baseline-status-stream` - Short compatibility response for older pages
- `GET /dashboard` - Participant dashboard
- `GET /dashboard-status` - Dashboard status JSON
- `POST /webhook/qualtrics` - Qualtrics webhook endpoint

### Dashboard Week Counting
- Week counting is anchored to the participant-selected `calendar_start_date`.
- Week 1 starts on the selected start date.
- If the selected start date is in the future, Dashboard still shows Week 1.
- Week 2 starts after 7 elapsed days.
- Example: if `calendar_start_date` is `2026-06-03`, then:
  - `2026-06-03` through `2026-06-09` are Week 1
  - `2026-06-10` starts Week 2

### Dashboard Completion Logic
- Morning survey completion is read from `daily_responses`.
- Moment survey counts are read from `event_responses`.
- Records are grouped by Central Time day boundaries.
- Morning shows completed when at least one `daily_responses` row exists for that day.
- Moment shows the number of `event_responses` rows for that day.
- These rows are written by the Qualtrics webhook, not by clicking the survey links.

### Webhook Payload
`POST /webhook/qualtrics` expects JSON with:
- `user_id`
- `response_id`
- `survey_type`: `baseline`, `daily`, or `event`
- `status`

Optional timestamp fields:
- `timestamp`
- `recorded_at`
- `recordedDate`

`screening` is accepted for legacy data, but it is not required for the current flow.

### Database Setup
Create the database before starting the app:

```sql
CREATE DATABASE Health_Moment CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

For a new empty database only, configure the environment and run `flask --app app init-db` once. Starting a web worker never connects to MySQL, migrates tables or updates existing rows. Existing installations should already have these columns:
- `users.start_date_central_time`
- `users.screening_completed`
- `users.baseline_completed`
- `users.screening_id`
- `users.baseline_id`
- `users.calendar_start_date`
- `daily_responses.central_time`
- `event_responses.central_time`

For production, check schema before deploy:

```sql
SHOW COLUMNS FROM users LIKE 'calendar_start_date';
```

Handle any missing columns in a separate, reviewed migration. This update requires no database changes for an existing deployment with these columns.

### Environment Variables
Create `.env` in the project root:

```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=root
DB_NAME=Health_Moment
DB_AUTH_PLUGIN=mysql_native_password
DB_CHARSET=utf8mb4
```

You can copy `.env.example` and adjust it. The app reads `.env`; `.env.example` is only a template.

### Install and Run
```bash
pip install -r requirements.txt
python app.py
```

Default local URL:

```text
http://127.0.0.1:5001
```

### Tests
Run the offline login and baseline regression tests:

```bash
python3 -m unittest discover -s tests
node --test tests/test_frontend.cjs
```

Run Python syntax checks:

```bash
python3 -m compileall app.py blueprints services models.py tests
```

### Deployment Notes
- Back up the production database before deploy.
- Confirm `users.calendar_start_date` exists.
- If the app is deployed behind a reverse proxy or under a URL prefix, use Flask-generated URLs in templates. Do not hardcode root-relative API paths.
- Check `instance/health-moment-study.log` for worker startup, errors and slow requests. If the directory is unwritable, check the application server's standard error log. Keep this directory outside the public document root.
- Morning and Moment completion depends on Qualtrics webhook delivery. If Dashboard does not update, check webhook logs and the `daily_responses` / `event_responses` tables first.

---

## 中文

### 功能简介
- 使用 `姓名 + Participant ID` 登录
- 登录页展示 Consent 内容
- 首次用户需要完成 Baseline 问卷并选择 Dashboard 起始日期，之后才能进入 Dashboard
- Start Date 下拉框提供 5 个选项，从明天（today + 1）到 today + 5
- Dashboard 提供 Morning 和 Moment 的 Qualtrics 问卷链接
- Dashboard 展示每周 Morning 完成情况和 Moment 提交次数
- Qualtrics webhook 写入问卷完成数据
- 基线页面可见时逐次轮询，失败后延长重试间隔，问卷完成后停止查询。

### 技术栈
- Flask
- MySQL
- mysql-connector-python
- python-dotenv

### 项目结构
```text
app.py                    # 应用工厂 + 蓝图注册
models.py                 # 轻量数据模型
blueprints/
  auth.py                 # 登录、baseline setup、baseline 状态路由
  dashboard.py            # dashboard 页面与 dashboard 状态路由
  webhook.py              # Qualtrics webhook 路由
services/
  db_service.py           # MySQL 连接、schema 初始化、SQL 访问
  time_service.py         # 时间戳和时区辅助方法
  session_service.py      # baseline session 和状态 payload 辅助方法
  dashboard_service.py    # dashboard week 和完成状态逻辑
  webhook_service.py      # webhook 写入逻辑
templates/
static/
tests/
```

### 重要路由
- `GET/POST /` - 登录
- `GET/POST /baseline-info` - Baseline setup 页面
- `POST /api/user-exists` - 登录前查询参与者编号，兼容旧版 GET。注册需要用户确认。
- `GET /baseline-status` - Baseline setup 状态 JSON
- `GET /baseline-status-stream` - 供旧页面使用的短响应
- `GET /dashboard` - 用户 Dashboard
- `GET /dashboard-status` - Dashboard 状态 JSON
- `POST /webhook/qualtrics` - Qualtrics webhook endpoint

### Dashboard Week 计数规则
- Week 计数以用户选择的 `calendar_start_date` 为起点。
- Week 1 从用户选择的起始日期开始。
- 如果起始日期还在未来，Dashboard 仍显示 Week 1。
- 满 7 个 elapsed days 后进入 Week 2。
- 例子：如果 `calendar_start_date` 是 `2026-06-03`：
  - `2026-06-03` 到 `2026-06-09` 是 Week 1
  - `2026-06-10` 开始是 Week 2

### Dashboard 完成状态逻辑
- Morning survey 完成状态来自 `daily_responses` 表。
- Moment survey 次数来自 `event_responses` 表。
- 记录按 Central Time 的每日边界分组。
- 某天至少有 1 条 `daily_responses` 记录时，Morning 显示完成。
- 某天的 Moment 显示该日 `event_responses` 记录数量。
- 这些记录由 Qualtrics webhook 写入，不是用户点击问卷链接时写入。

### Webhook 数据格式
`POST /webhook/qualtrics` 需要 JSON 字段：
- `user_id`
- `response_id`
- `survey_type`：`baseline`、`daily` 或 `event`
- `status`

可选时间字段：
- `timestamp`
- `recorded_at`
- `recordedDate`

`screening` 会被兼容接受，但当前流程不需要。

### 数据库设置
启动应用前先创建数据库：

```sql
CREATE DATABASE Health_Moment CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

只有新建空数据库时才需要在配置环境变量后运行一次 `flask --app app init-db`。应用进程启动时不会连接 MySQL、修改表结构或回填数据。现有部署应已包含以下字段。
- `users.start_date_central_time`
- `users.screening_completed`
- `users.baseline_completed`
- `users.screening_id`
- `users.baseline_id`
- `users.calendar_start_date`
- `daily_responses.central_time`
- `event_responses.central_time`

生产部署前检查 schema：

```sql
SHOW COLUMNS FROM users LIKE 'calendar_start_date';
```

如果字段缺失，请单独评审迁移方案。具备这些字段的现有部署无需执行数据库变更。

### 环境变量
在项目根目录创建 `.env`：

```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=root
DB_NAME=Health_Moment
DB_AUTH_PLUGIN=mysql_native_password
DB_CHARSET=utf8mb4
```

可以复制 `.env.example` 后修改。程序读取 `.env`，`.env.example` 只是模板。

### 安装和启动
```bash
pip install -r requirements.txt
python app.py
```

默认本地访问地址：

```text
http://127.0.0.1:5001
```

### 测试
运行登录和基线状态离线回归测试

```bash
python3 -m unittest discover -s tests
node --test tests/test_frontend.cjs
```

运行 Python 语法检查：

```bash
python3 -m compileall app.py blueprints services models.py tests
```

### 部署注意事项
- 部署前备份生产数据库。
- 确认 `users.calendar_start_date` 存在。
- 如果应用在反向代理后面，或部署在 URL prefix 下，模板里应使用 Flask 生成的 URL，不要硬编码根路径 API。
- 在 `instance/health-moment-study.log` 查看进程启动、异常和慢请求记录。如果目录不可写，请查看应用服务器的标准错误日志。请确保该目录位于网站公开目录之外。
- Morning 和 Moment 完成状态依赖 Qualtrics webhook 投递。Dashboard 不更新时，先检查 webhook 日志和 `daily_responses` / `event_responses` 表。
