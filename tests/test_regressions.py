import re
from urllib.parse import parse_qs, urlsplit


def test_upgrade_is_idempotent_and_creates_no_accounts(baike_app, client):
    from app.api.model import User, db

    with baike_app.app_context():
        db.session.execute(db.delete(User))
        db.session.commit()
    result = baike_app.test_cli_runner().invoke(args=['db', 'upgrade'])
    assert result.exit_code == 0, result.output
    assert client.get('/api/reset').status_code == 404
    assert '太阳升起。' in client.get('/user/detail', query_string={'title': '日出'}).get_data(as_text=True)
    with baike_app.app_context():
        assert db.session.scalar(db.select(User.id)) is None
        assert 'alembic_version' in db.inspect(db.engine).get_table_names()


def test_upgrade_records_version_and_unique_title_constraint(baike_app):
    from sqlalchemy import text

    from app.api.model import db

    with baike_app.app_context():
        with db.engine.connect() as connection:
            version = connection.scalar(text('SELECT version_num FROM alembic_version'))
        assert version  # 迁移链已 stamp 到 head
        assert db.inspect(db.engine).get_unique_constraints('lemma'), \
            'lemma.title 唯一约束应由迁移建立'


def test_production_disables_legacy_admin_and_existing_session(baike_app, client, monkeypatch):
    credentials = {'name': 'a', 'password': 'a'}
    assert client.post('/api/login', data=credentials).status_code == 303
    monkeypatch.setitem(baike_app.config, 'DISABLE_DEFAULT_ADMIN', True)
    assert client.post('/api/admin/lemma/1/delete').location == '/user/login'
    assert client.post('/api/login', data=credentials).status_code == 401


def test_login_resumes_original_page_and_requires_logout_csrf(baike_app, client, monkeypatch):
    start = client.get('/user/add', query_string={'title': '植物'})
    next_url = parse_qs(urlsplit(start.location).query)['next'][0]
    response = client.post('/api/regist', data={'name': 'reader', 'password': 'samplepass', 'next': next_url})
    assert parse_qs(urlsplit(response.location).query) == {'title': ['植物']}
    monkeypatch.setitem(baike_app.config, 'WTF_CSRF_ENABLED', True)
    assert client.post('/api/logout').status_code == 400
    assert 'reader' in client.get('/').get_data(as_text=True)


def test_invalid_forms_keep_context_without_writing(baike_app, client):
    from app.api.model import Comment, Lemma, db

    assert client.post('/api/regist', data={}).status_code == 422
    assert client.post('/api/login', data={'name': 'a'}).status_code == 422
    client.post('/api/login', data={'name': 'a', 'password': 'a'})
    assert client.post('/api/add', data={'title': '   ', 'content': '草稿'}).status_code == 422
    assert client.post('/api/add', data={'title': '词条', 'content': '<p>&nbsp;<br></p>'}).status_code == 422
    assert client.post('/api/add', data={'title': '词条', 'content': '中' * 20_001}).status_code == 422
    duplicate = client.post('/api/add', data={'title': '日出', 'content': '原草稿'})
    assert duplicate.status_code == 409
    assert '原草稿' in duplicate.get_data(as_text=True)
    assert client.post('/api/modify', data={'lemma_id': '无效', 'content': '草稿'}).status_code == 400
    assert client.post('/api/modify', data={'lemma_id': 500, 'content': '草稿'}).status_code == 404
    comment = client.post('/api/comment', data={'lemma_id': 1, 'content': '评' * 321})
    assert comment.status_code == 422
    assert '评' * 321 in comment.get_data(as_text=True)
    with baike_app.app_context():
        assert db.session.scalars(db.select(Lemma.title)).all() == ['日出']
        assert db.session.scalar(db.select(Comment.id)) is None


def test_search_matches_literal_characters_and_paginates(baike_app, client):
    from app.api.model import Lemma, db

    with baike_app.app_context():
        db.session.add_all(Lemma(title=title, content='正文') for title in [
            '海%岸', '海_岸', *(f'雨林词条{i:02}' for i in range(13)),
        ])
        db.session.commit()
    for q in ('海%岸', '海_岸'):
        page = client.get('/user/search', query_string={'q': q}).get_data(as_text=True)
        assert page.count('/user/detail?title=') == 1
    second = client.get('/user/search', query_string={'q': '雨林词条', 'page': 2})
    assert second.status_code == 200
    assert second.get_data(as_text=True).count('/user/detail?title=') == 1
    assert client.get('/user/search', query_string={'q': '无此词条'}).status_code == 200
    assert client.get('/user/search', query_string={'q': '雨林', 'page': '1' * 24}).status_code == 404


def test_wikilinks_encode_titles_and_skip_literal_html(baike_app, client):
    from app.api.model import Lemma, db

    with baike_app.app_context():
        db.session.add_all([
            Lemma(title='图鉴 & 分类?', content='<p>内容</p>'),
            Lemma(title='引用', content='<p>[[图鉴 &amp; 分类?]]</p><code>[[日出]]</code>'),
        ])
        db.session.commit()
    page = client.get('/user/detail', query_string={'title': '引用'}).get_data(as_text=True)
    href = re.search(r'<a href="([^"]+)">图鉴 &amp; 分类\?</a>', page)[1]
    assert parse_qs(urlsplit(href).query) == {'title': ['图鉴 & 分类?']}
    assert '<code>[[日出]]</code>' in page

