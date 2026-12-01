# CLAUDE.md

This file provides guidance to AI coding agents (Claude Code / omp / Codex 等) when working with code in this repository.

## 项目概要

641 宿舍软件架构大作业 —— 互动百科。Flask 3 + MySQL 的小型 Wiki：按标题搜索/阅读词条、注册登录、创建/编辑词条、评论、管理员删除。原 2017 年 Python 2 课堂作业已全面迁移到 Python 3（生产镜像 `python:3.11-slim`，本地 Python 3.14 验证通过）。

- 前端：服务端渲染 Jinja2 + **本地静态资产**（`baike.css` / `baike.js` / Quill 2.0.2，无 CDN）；全部为原生表单 + PRG，JS 不可用时以 textarea 降级，仍可完成核心操作
- 数据库：MySQL 5.7/8.x，结构**只经 Alembic（Flask-Migrate）版本迁移**管理，应用内无建表逻辑
- 测试：pytest + SQLite 内存库（走与生产相同的迁移链），无需 MySQL
- 部署：Docker 镜像（gunicorn :8000），流程与运维细节以 `README.md` 为准

## 常用命令

```bash
pip install -r requirements.txt
flask --app run db upgrade     # 建库/升级（首次对空库按迁移脚本建表）
python run.py                  # 开发服务器 :5000（APP_ENV 默认 dev，读 .env.dev）
make test / make smoke         # 全量测试 / 端到端冒烟
make docker-build && make docker-save   # 重建交付镜像并导出 baike-secure.tar
flask --app run promote-admin <username> # 提升已有账号为管理员
```

## 配置加载（app/__init__.py 顶部）

- `APP_ENV=dev|test|staging|prod` 决定加载哪个 `.env.{APP_ENV}`；`test` 跳过加载（conftest 自备环境变量）
- 必需：`DB_HOST/DB_PORT/DB_USER/DB_NAME`；**非 dev 还必须 `DB_PASSWORD`**；`prod|staging` 必须 `FLASK_SECRET`（或 `FLASK_SECRET_FILE`），否则启动即报错
- dev 缺 `FLASK_SECRET` 时自动生成并持久化到 `instance/.flask_secret`（写入 0600）
- 可选：`FLASK_BEHIND_PROXY=true` 启用单层 ProxyFix（只信 XFF/X-Proto）；`FLASK_COOKIE_SECURE=true` 会话 Cookie 仅 HTTPS
- 优先级：shell env / `docker --env-file` > `.env` 文件（dotenv 默认不覆盖）
- ⚠️ 本机 `.env.prod` 存有疑似真实内网凭据：已被 `.gitignore`/`.dockerignore` 排除，不进 git 也不进镜像；勿分发，建议轮换

## 架构与关键文件

```
run.py                  # WSGI 入口（gunicorn run:app）
app/__init__.py         # Flask app、配置校验、蓝图注册、Migrate、错误页、CLI
app/api/model.py        # SQLAlchemy 模型 + create_lemma()（唯一索引兜底并发查重）
app/api/__init__.py     # api 蓝图：注册/登录/登出/发布/编辑/评论，全部 POST
app/api/admin.py        # admin 蓝图：管理员删词条/评论（admin_required）
app/route/user.py       # apple 蓝图：页面 GET（首页/登录/注册/搜索/详情/表单页）+ render_detail
app/content.py          # 正文清洗（bleach 白名单）+ [[wikilink]] 渲染（HTMLParser，只动文本节点）
app/auth.py             # safe_next（只允站内绝对路径）+ is_default_admin（生产封禁旧 a/a）
app/templates/          # base/home/result/detail/lemma_form/register/signin/error/_components 等
app/static/             # baike.css、baike.js、lemma-editor.js、quill/（本地，含 LICENSE.txt）
migrations/             # Alembic 迁移链（env.py 绑定 app 引擎；versions/ 下按序执行）
tests/                  # pytest：smoke / admin / nav_auth / regressions
Dockerfile entrypoint.sh  # 启动先 `flask --app run db upgrade`，再 exec gunicorn
baike.sql               # 2017 历史 dump，仅供查阅，禁止用于初始化
```

### 数据模型（app/api/model.py）

- `User(id, name unique 30, password scrypt hash, is_admin)` — 密码经 `werkzeug.security`，无明文
- `Lemma(id, title unique+not null 40, content Text, updated_at, view_count)` — title 唯一索引由迁移建立
- `Comment(id, user_id FK, lemma_id FK, content 320, time)` — 级联删除：删用户/词条连带删评论
- **时间统一 naive UTC**（`utc_now()` 写入），展示层 `local_time` 过滤器转 Asia/Shanghai；勿依赖服务器本地时区
- `view_count` 用 SQL 原子自增（`update ... view_count+1`），且不带 ORM onupdate（否则编辑时间被浏览污染）

### 数据库迁移（唯一 DDL/DML 入口）

- 建表全部在 `migrations/versions/`（初始版 `a63ac2e9243a`）；`alembic_version` 表记录进度，启动自动 upgrade，幂等
- 改表流程：改模型 → `flask --app run db migrate -m "说明"` → 人工核对生成脚本 → 提交；回滚 `db downgrade`
- 禁止重新引入 `db.create_all()` / `init_db` 式应用建表；测试夹具 conftest 也调用 `upgrade()`，保证与生产同路径
- 历史数据不接管：旧库无版本记录，upgrade 会因表已存在而失败且不破坏数据（见 README）

### 请求流与约定

- 蓝图名注意：页面蓝图是 **`apple`**（`url_for('apple.home')`），提交是 `api`，管理是 `admin`；根路径 `/` 经 `add_url_rule` 别名到 `apple.home`
- 所有状态变更走 POST + CSRF（模板 `{{ csrf_token() }}`）；登出是 POST；GET 无副作用
- 响应模式：校验失败 → 重渲染表单 + 4xx（422 校验 / 401 凭据 / 409 冲突 / 400 非法参数），保留用户输入；成功 → `flash(msg, 'success'|'error')` + **303** 重定向
- 未登录：GET 跳 `/user/login?next=原路径`，POST 303 跳登录页（`unauthorized_handler`）
- 发布词条必须走 `create_lemma()`：并发重复由标题唯一索引兜底，捕获 `IntegrityError` 返回 False → 409
- 富文本：入库前 `validate_content()`（bleach 白名单 + 60KB 上限 + 空文判定）；`[[标题]]` 渲染批量查库、URL 编码标题；textarea 回填一律 `|forceescape`
- 编辑定位用 `lemma_id`（隐藏字段），不用标题；`/api/reset` 已删除（404），勿恢复

### 前端

- `lemma_form.html` 为创建/编辑共用模板（`lemma` 变量区分）；Quill 加载失败自动留在 textarea 模式（`lemma-editor.js`）
- `_components.html` 宏：`search_form` / `lemma_grid` / `page_navigation`（分页链接用 caller 传 URL）/ `account_form`
- 明暗主题：`baike.js` 读写 `localStorage['baike-theme']`，`<html data-theme>`；危险操作 `data-confirm` 属性触发 confirm
- 导航登录态由服务端 Jinja 直出（`_nav_right.html`），无 AJAX 片段

## 测试

- `tests/`：`test_smoke`（端到端全流程）、`test_admin`（权限+级联删）、`test_nav_auth`（导航登录态）、`test_regressions`（迁移幂等/并发查重/wikilink 转义/分页边界/旧账号封禁等）
- conftest fixture 名为 `baike_app` / `client`（勿改回 `app`：pytest-flask 的 autouse 钩子检测到名为 `app` 的 fixture 会预先 push 一个 request 上下文，干扰 test client 的请求/会话处理，实测匿名 POST 的重定向目标会出错）
- 测试内直接构造 `User()` 不受注册 6–30 字符 HTTP 校验约束
- 不连真实 MySQL；提交前跑 `make test`

## 部署速览（详见 README.md）

- `make docker-build`（linux/amd64）→ `make docker-save` → 服务器 `docker load -i baike-secure.tar` + `docker run --env-file .env.prod.local`
- 生产镜像默认 `APP_ENV=prod`；entrypoint 先 `db upgrade` 再 gunicorn；旧默认账号 `a`/`a` 在生产禁用
- 首次部署用空库；管理员：注册真实账号后 `docker exec baike flask --app run promote-admin <name>`

## 历史坑（已修复，防回退）

- 明文密码 → scrypt hash；无 CSRF → 全局 CSRFProtect（失败 400 错误页）
- `GET /api/reset` drop_all 清库 → 已删除；种子账号 a/a → 生产封禁（`DISABLE_DEFAULT_ADMIN`）
- `/api/modify` 无 return、`/user/detail` 传 BaseQuery 给模板 → 均已重写为 first_or_404 + 分页
- `__tablenanme__` typo、model.py 里第二个 `Flask()` 实例、PyMySQL shim → 迁移时已清理（现用原生 `mysql+pymysql`）
- 蓝图名 `apple` 保留未改：牵动全部 `url_for`，收益为零
