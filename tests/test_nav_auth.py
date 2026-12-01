def test_nav_shows_current_account_on_page_load(client):
    anonymous = client.get('/user/home').get_data(as_text=True)
    assert '/user/login' in anonymous
    assert '/api/logout' not in anonymous

    client.post('/api/regist', data={'name': 'navuser', 'password': 'navpass'})
    authenticated = client.get('/user/home').get_data(as_text=True)
    assert 'navuser' in authenticated
    assert '/user/add' in authenticated
    assert '/api/logout' in authenticated
    assert '/user/login' not in authenticated

    assert client.get('/api/logout').status_code == 405
    assert 'navuser' in client.get('/').get_data(as_text=True)
    assert client.post('/api/logout').status_code == 303
    assert 'navuser' not in client.get('/').get_data(as_text=True)
