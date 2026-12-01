from urllib.parse import parse_qs, urlsplit


def test_full_user_flow(baike_app, client):
    from app.api.model import Comment, Lemma, db

    credentials = {'name': 'testuser', 'password': 'testpass123'}
    assert client.post('/api/regist', data=credentials).status_code == 303
    assert client.post('/api/logout').status_code == 303
    assert client.post('/api/login', data=credentials).status_code == 303

    publish = client.post('/api/add', data={'title': ' 测试词条 ', 'content': '测试内容 [[日出]]'})
    assert publish.status_code == 303
    assert parse_qs(urlsplit(publish.location).query) == {'title': ['测试词条']}
    results = client.get('/user/search', query_string={'q': '测试'}).get_data(as_text=True)
    assert publish.location in results

    with baike_app.app_context():
        lemma = db.session.scalar(db.select(Lemma).where(Lemma.title == '测试词条'))
        lemma_id, edited_at = lemma.id, lemma.updated_at

    detail = client.get(publish.location).get_data(as_text=True)
    assert '测试内容' in detail
    assert '日出</a>' in detail
    edit_url = publish.location.replace('/detail?', '/modify?')
    assert edit_url in detail
    assert '测试内容 [[日出]]' in client.get(edit_url).get_data(as_text=True)
    with baike_app.app_context():
        lemma = db.session.get(Lemma, lemma_id)
        assert lemma.view_count == 1
        assert lemma.updated_at == edited_at

    edit = client.post('/api/modify', data={'lemma_id': lemma_id, 'content': '<p>改后正文</p>'})
    assert edit.location == publish.location
    assert '<p>改后正文</p>' in client.get(edit.location).get_data(as_text=True)

    comment = client.post('/api/comment', data={'lemma_id': lemma_id, 'content': '测试评论'})
    assert comment.location == publish.location + '#comments'
    assert '测试评论' in client.get(comment.location).get_data(as_text=True)
    with baike_app.app_context():
        comment_id = db.session.scalar(db.select(Comment.id).where(Comment.lemma_id == lemma_id))
    assert client.post(f'/api/comment/{comment_id}/delete').status_code == 303
    assert '测试评论' not in client.get(comment.location).get_data(as_text=True)
