# 互动百科 (baike)

一个 Flask + MySQL 的小型互动百科。可按标题搜索和阅读词条；注册后可以新建、修改词条并发表评论。管理员可以删除词条和评论。页面样式、脚本和 Quill 富文本编辑器随应用提供，访问页面无需连接 CDN。

技术栈：Python 3.11+ / Flask 3 / Flask-Login / Flask-SQLAlchemy / **Alembic 数据库迁移**（经 Flask-Migrate 封装）/ PyMySQL / bleach；生产以 gunicorn 运行在 Docker 镜像内；测试用 pytest + SQLite，无需数据库。

## 使用 Docker 镜像部署

交付文件是 **`baike-secure.tar`**，其中的镜像为 **`baike:latest`**（`linux/amd64`）。需要支持此平台的 Docker 主机、可从容器访问的 MySQL 5.7 或 8.x 实例，以及用于对外提供 HTTPS 的反向代理。镜像和 Compose 示例都不包含 MySQL。

### 部署前：备份数据库并准备空库

已有部署请先停止旧的应用容器（例如 `docker stop baike`，用实际容器名），不要停止或删除 MySQL，也不要删除任何数据库卷。用原数据库的连接信息备份到受限目录，并确认备份可恢复：

```bash
umask 077
mysqldump --host=MYSQL_HOST --port=3306 --user=BACKUP_USER --password \
  --single-transaction --no-tablespaces baike > /path/to/backups/baike-before-upgrade.sql
```

若是首次部署，请在 MySQL 中先创建空库和专用应用用户；应用用户需要建表与读写数据的权限（`CREATE`、`SELECT`、`INSERT`、`UPDATE`、`DELETE`、`REFERENCES`），不需要 `DROP` 或管理权限。

数据库结构改由 **Alembic 迁移脚本**（经 Flask-Migrate 封装，Python 生态中与 Java Flyway 对应的工具）管理：容器启动执行幂等的 `flask --app run db upgrade`，首次对空库按 `migrations/versions/` 中的版本脚本依次建表，并在 `alembic_version` 表记录当前版本；已升级到位的库秒返、不做任何改动。所有 DDL 和初始化 DML 都以迁移脚本形式随代码版本化，不再有应用内建表逻辑。

**历史数据不在本次迁移范围**：旧库没有 `alembic_version` 记录，直接对旧库执行 upgrade 会因表已存在而失败（不会破坏数据）。首次部署请使用空库；确需保留旧数据时，先 `mysqldump` 备份，按新结构建库后自行导入并核对。仓库内的历史 `baike.sql` 仅供查阅，不用于初始化。

### 配置和启动

在部署目录创建 `.env.prod.local`，只让部署账号读取（例如创建前执行 `umask 077`）。下列内容是格式示例，请替换 MySQL 地址、用户名、密码和密钥值；用 `openssl rand -hex 32` 生成密钥，将输出粘贴到文件中，不要把 shell 命令原样写进文件。容器里的 `localhost` 指容器自身，不是宿主机；若使用 Docker 内其他容器的服务名，二者需要接入同一网络。

```dotenv
APP_ENV=prod
DB_HOST=mysql.example.internal
DB_PORT=3306
DB_USER=baike_app
DB_PASSWORD=REPLACE_WITH_DATABASE_PASSWORD
DB_NAME=baike
FLASK_SECRET=REPLACE_WITH_GENERATED_SECRET
FLASK_COOKIE_SECURE=true
FLASK_BEHIND_PROXY=true
```

上例的两个 `true` 用于下方 **单层 HTTPS 反代** 的部署。只有直连应用的网络确实只允许受信任的代理访问，且代理会覆盖转发头，才启用 `FLASK_BEHIND_PROXY`。代理信任默认关闭。`FLASK_COOKIE_SECURE=true` 使会话 Cookie 仅通过 HTTPS 发送。

生产镜像默认 `APP_ENV=prod`，应用会校验数据库配置和密钥；容器不会读取仓库里的 `.env.prod`。请在重建容器时保留同一生产密钥，否则现有会话会失效。也可移除 `FLASK_SECRET`，将密钥文件只读挂载到容器并配置 `FLASK_SECRET_FILE` 为容器内路径。例如在下面的 `docker run` 命令中附加：

```bash
--mount type=bind,src=/path/to/flask_secret,dst=/run/secrets/flask_secret,readonly \
--env FLASK_SECRET_FILE=/run/secrets/flask_secret
```

不要提交配置或密钥，也不要把它们放在应用静态目录或与镜像 tar 一起分发。

```bash
docker load -i baike-secure.tar
docker run -d --name baike --platform linux/amd64 \
  -p 127.0.0.1:8000:8000 --env-file .env.prod.local \
  --restart unless-stopped baike:latest
docker logs baike
```

或者在 `docker load` 后使用示例（需要 Docker Compose 2.30 或更高版本，且不要同时运行上面的容器）：

```bash
docker compose -f docker-compose.example.yml up -d --pull never
docker compose -f docker-compose.example.yml logs baike
```

已有 Compose 部署可用对应的原配置执行 `stop`，备份后用 `up -d --no-build --pull never --force-recreate baike` 替换应用服务。请先检查原配置已使用正确的镜像、环境变量并限制应用端口访问。MySQL 须已就绪；配置或初始化有误时，容器不会继续启动 Web 服务，请查阅日志并修正。

### HTTPS 反向代理

上面的端口映射只用于宿主机上的代理。不要向公网发布 `8000`；代理在另一台主机或容器时，应使用受防火墙或容器网络保护的地址，确保用户不能绕过代理直连应用。应用选择信任代理时只读取最后一层 `X-Forwarded-For` 和 `X-Forwarded-Proto`，主机名仍使用 `Host`。以下为同机 nginx 示例，请替换域名和证书路径：

```nginx
server {
    listen 80;
    server_name baike.example.com;
    return 301 https://baike.example.com$request_uri;
}

server {
    listen 443 ssl;
    server_name baike.example.com;
    ssl_certificate /path/to/fullchain.pem;
    ssl_certificate_key /path/to/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host baike.example.com;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

```bash
curl -fsS -o /dev/null https://baike.example.com/
```

### 注册和管理

新数据库没有默认账号或词条。以前的默认凭据 `a` / `a` 在生产不可登录，升级也不会删除原账号或原数据。先在 HTTPS 页面注册真实账号，然后提升该账号：

```bash
docker exec baike flask --app run promote-admin REPLACE_WITH_USERNAME
# Compose 部署改用：
docker compose -f docker-compose.example.yml exec baike flask --app run promote-admin REPLACE_WITH_USERNAME
```

登录后可从首页新建词条，或在已有词条详情页修改内容、发表评论。编辑时用 `[[目标标题]]` 创建站内链接；搜索框按标题关键词查找，结果较多时可翻页。管理员可从详情页删除评论或词条，删除词条会一并删除其评论。

### 验收清单

新部署完成后，浏览器走一遍以下步骤即可确认核心功能正常：

1. 打开首页 → 空库时显示"还没有词条"引导；导航栏显示登录/注册
2. 注册账号（用户名和密码 6–30 字符）→ 自动登录，导航栏出现用户名与"写词条"
3. 写词条 → 填标题、正文（可用 `[[目标标题]]` 链接其他词条）→ 提交后直达详情页
4. 再次用同一标题发布 → 提示"该标题的词条已存在"，不产生重复数据
5. 首页搜索关键词 → 命中词条，结果多时可翻页
6. 详情页 → 词条链接可跳转（未创建的显示"待创建"）、浏览量 +1、发表评论即时显示
7. 退出登录 → 重新登录 → 编辑词条：正文已预填，保存后详情页更新且"更新时间"变化
8. 将某账号 `promote-admin` 后登录 → 详情页出现"删除词条"，删除后其评论一并消失

## 本地开发

准备一个已创建的本地 MySQL 数据库。非容器使用 `APP_ENV=dev` 默认值和仓库的 `.env.dev`，可用 shell 环境变量覆盖其中的连接参数。

```bash
python -m venv venvbaike
source venvbaike/bin/activate   # Windows PowerShell：.\venvbaike\Scripts\Activate.ps1
pip install -r requirements.txt
flask --app run db upgrade
python run.py
```

访问 <http://127.0.0.1:5000/>，注册账号后即可新建词条。调试服务器仅用于本地开发。`make test` 运行测试，`make smoke` 运行工作流冒烟测试；测试使用 SQLite，不连接本地 MySQL。

改表流程：修改 `app/api/model.py` 后执行 `flask --app run db migrate -m "说明"` 生成新版本脚本（写入 `migrations/versions/`），人工核对内容后随代码一起提交；部署时容器启动自动 `db upgrade` 到最新版本。回滚用 `flask --app run db downgrade`。

需要从源码重建交付文件时，可执行 `make docker-build && make docker-save`。
