from flask import current_app
from werkzeug.security import check_password_hash


def safe_next(value):
    """只接受同站的绝对路径，保留其查询参数和片段。"""
    if (value and value.startswith('/') and not value.startswith('//')
            and '\\' not in value and not any(ord(char) < 32 for char in value)):
        return value
    return ''


def is_default_admin(user):
    """检查生产环境旧版预置管理员，禁止默认口令及已有会话。"""
    return (current_app.config['DISABLE_DEFAULT_ADMIN'] and user.is_admin
            and user.name == 'a' and bool(user.password)
            and check_password_hash(user.password, 'a'))
