import os
from datetime import UTC, timedelta, timezone
from pathlib import Path

import click
from dotenv import load_dotenv
from flask import Flask, redirect, render_template, request, url_for
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import select
from sqlalchemy.engine import URL
from werkzeug.middleware.proxy_fix import ProxyFix

from app.api import api
from app.api.admin import admin
from app.api.model import User, db
from app.auth import is_default_admin
from app.content import render_wikilinks
from app.route.user import home as user_home, user

APP_ENV = os.environ.get('APP_ENV', 'dev')
if APP_ENV not in {'dev', 'test', 'staging', 'prod'}:
    raise RuntimeError('APP_ENV must be dev, test, staging or prod.')
if APP_ENV != 'test':
    load_dotenv(Path(__file__).resolve().parent.parent / f'.env.{APP_ENV}')
_production = APP_ENV in {'prod', 'staging'}

app = Flask(__name__)


def _resolve_flask_secret():
    secret = os.environ.get('FLASK_SECRET', '').strip()
    if secret:
        return secret
    secret_file = os.environ.get('FLASK_SECRET_FILE')
    if secret_file:
        secret = Path(secret_file).read_text(encoding='utf-8').strip()
        if not secret:
            raise RuntimeError('FLASK_SECRET_FILE is empty.')
        return secret
    if _production:
        raise RuntimeError('FLASK_SECRET or FLASK_SECRET_FILE is required in prod/staging.')

    secret_path = Path(app.instance_path) / '.flask_secret'
    if secret_path.is_file():
        stored = secret_path.read_text(encoding='utf-8').strip()
        if stored:
            return stored
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    new_secret = os.urandom(32).hex()
    fd = os.open(secret_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as secret_file_handle:
        secret_file_handle.write(new_secret)
    return new_secret


if os.environ.get('FLASK_BEHIND_PROXY', '').lower() == 'true':
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

app.config.update(
    SECRET_KEY=_resolve_flask_secret(),
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=os.environ.get('FLASK_COOKIE_SECURE', '').lower() == 'true',
    MAX_CONTENT_LENGTH=512 * 1024,
    DISABLE_DEFAULT_ADMIN=_production,
    SQLALCHEMY_ENGINE_OPTIONS={'pool_pre_ping': True},
)
app.add_template_filter(render_wikilinks, 'wikilink')


_SHANGHAI = timezone(timedelta(hours=8), 'Asia/Shanghai')


@app.template_filter('local_time')
def local_time(value):
    """将数据库 UTC 时间显示为上海本地时间；旧记录缺失时显示破折号。"""
    if value is None:
        return '—'
    return value.replace(tzinfo=UTC).astimezone(_SHANGHAI).strftime('%Y-%m-%d %H:%M')


_required = ('DB_HOST', 'DB_PORT', 'DB_USER', 'DB_NAME')
_missing = [key for key in _required if not os.environ.get(key, '').strip()]
if APP_ENV != 'dev' and not os.environ.get('DB_PASSWORD', '').strip():
    _missing.append('DB_PASSWORD')
if _missing:
    raise RuntimeError(f'Missing required database settings: {", ".join(_missing)}')
try:
    _db_port = int(os.environ['DB_PORT'])
except ValueError:
    _db_port = 0
if not 1 <= _db_port <= 65535:
    raise RuntimeError('DB_PORT must be an integer between 1 and 65535.')

app.config['SQLALCHEMY_DATABASE_URI'] = URL.create(
    drivername='mysql+pymysql',
    username=os.environ['DB_USER'],
    password=os.environ.get('DB_PASSWORD', ''),
    host=os.environ['DB_HOST'],
    port=_db_port,
    database=os.environ['DB_NAME'],
    query={'charset': 'utf8mb4'},
)
db.init_app(app)
# 迁移目录固定在项目根 migrations/，与 cwd 无关（Docker 内 cwd=/app）。
migrate = Migrate(app, db, directory=os.path.join(app.root_path, '..', 'migrations'))
login_manager = LoginManager()
login_manager.init_app(app)

app.register_blueprint(user, url_prefix='/user')
app.register_blueprint(api, url_prefix='/api')
app.register_blueprint(admin, url_prefix='/api/admin')
app.add_url_rule('/', endpoint='home', view_func=user_home)

csrf = CSRFProtect(app)


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(405)
@app.errorhandler(413)
@app.errorhandler(500)
def handle_error(error):
    response = error.get_response()
    response.set_data(render_template('error.html', error=error))
    return response


@app.cli.command('promote-admin')
@click.argument('username')
def promote_admin_command(username):
    """Grant administrator access to an existing account."""
    account = db.session.scalar(select(User).where(User.name == username))
    if account is None:
        raise click.ClickException(f'User {username!r} not found.')
    account.is_admin = True
    db.session.commit()
    click.echo(f'User {username!r} promoted to admin.')


@login_manager.unauthorized_handler
def redirect_to_login():
    if request.method in {'GET', 'HEAD'}:
        next_url = request.full_path if request.query_string else request.path
        return redirect(url_for('apple.login', next=next_url))
    return redirect(url_for('apple.login'), code=303)


@login_manager.user_loader
def load_user(user_id):
    try:
        user_id = int(user_id)
    except (TypeError, ValueError):
        return None
    account = db.session.get(User, user_id)
    return account if account and not is_default_admin(account) else None
