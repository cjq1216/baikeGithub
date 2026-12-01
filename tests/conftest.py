import os

import pytest
from flask_migrate import upgrade
from sqlalchemy import create_engine
from werkzeug.security import generate_password_hash


os.environ['APP_ENV'] = 'test'
os.environ.setdefault('DB_HOST', 'localhost')
os.environ.setdefault('DB_PORT', '3306')
os.environ.setdefault('DB_USER', 'test')
os.environ.setdefault('DB_PASSWORD', 'test')
os.environ.setdefault('DB_NAME', 'test')
os.environ.setdefault('FLASK_SECRET', os.urandom(32).hex())


@pytest.fixture
def baike_app(monkeypatch):
    from app import app as flask_app, db
    from app.api.model import Lemma, User

    monkeypatch.setitem(flask_app.config, 'TESTING', True)
    monkeypatch.setitem(flask_app.config, 'WTF_CSRF_ENABLED', False)
    engine = create_engine('sqlite:///:memory:')
    with flask_app.app_context():
        monkeypatch.setitem(db.engines, None, engine)
        upgrade()  # 走与生产一致的 Alembic 迁移链建表
        db.session.add_all([
            User(name='a', password=generate_password_hash('a'), is_admin=True),
            Lemma(title='日出', content='<p>太阳升起。</p>'),
        ])
        db.session.commit()
    yield flask_app
    engine.dispose()


@pytest.fixture
def client(baike_app):
    return baike_app.test_client()
