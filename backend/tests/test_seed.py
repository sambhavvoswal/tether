"""The demo data must be usable through the real sign-in endpoint."""

import pytest
from conftest import API

from app.seed import ACCOUNTS, DEMO_PASSWORD, seed_demo


@pytest.mark.parametrize("who", sorted(ACCOUNTS))
def test_every_demo_account_can_sign_in(who, db, client):
    seed_demo(db)
    r = client.post(f"{API}/auth/login", json={"email": ACCOUNTS[who], "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    me = client.get(f"{API}/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200


def test_seed_is_idempotent(db):
    seed_demo(db)
    seed_demo(db)
