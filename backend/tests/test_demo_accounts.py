"""Demo accounts use example.com, a domain reserved for examples."""


def test_demo_accounts_use_example_dot_com(app):
    from seed_demo_accounts import seed_demo_accounts
    from app.models.user import User

    seed_demo_accounts(silent=True)
    emails = [u.email for u in User.query.all()]
    assert emails and all(e.endswith('@example.com') for e in emails)


def test_demo_status_lists_example_dot_com(app, client):
    app.config['DEMO_MODE'] = True
    accounts = client.get('/api/auth/demo-status').get_json()['demo_accounts']
    assert accounts and all(a['email'].endswith('@example.com') for a in accounts)
