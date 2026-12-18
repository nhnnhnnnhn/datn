def test_update_profile_changes_name_and_daily_goal(client):
    res = client.patch("/auth/me", json={"name": "  Lan  ", "dailyGoal": 25})
    assert res.status_code == 200, res.text
    assert res.json()["name"] == "Lan" and res.json()["dailyGoal"] == 25
    me = client.get("/auth/me").json()
    assert me["name"] == "Lan" and me["dailyGoal"] == 25


def test_update_profile_partial_keeps_other_field(client):
    client.patch("/auth/me", json={"dailyGoal": 40})
    res = client.patch("/auth/me", json={"name": "Mai"})
    assert res.json()["name"] == "Mai" and res.json()["dailyGoal"] == 40


def test_update_profile_rejects_blank_name_and_goal_out_of_range(client):
    assert client.patch("/auth/me", json={"name": "   "}).status_code == 400
    assert client.patch("/auth/me", json={"dailyGoal": 0}).status_code == 400
    assert client.patch("/auth/me", json={"dailyGoal": 101}).status_code == 400
    assert client.get("/auth/me").json()["name"] == "A"


def test_update_profile_requires_login(client):
    client.headers.pop("Authorization")
    assert client.patch("/auth/me", json={"name": "X"}).status_code == 401


def test_change_password_then_login_with_new_one(client):
    res = client.post(
        "/auth/change-password", json={"currentPassword": "secret12", "newPassword": "newpass99"}
    )
    assert res.status_code == 204
    for password, expected in (("newpass99", 200), ("secret12", 401)):
        res = client.post("/auth/login", json={"email": "a@test.local", "password": password})
        assert res.status_code == expected


def test_change_password_rejects_wrong_current_and_short_new(client):
    wrong = client.post(
        "/auth/change-password", json={"currentPassword": "nope-nope", "newPassword": "newpass99"}
    )
    assert wrong.status_code == 400
    short = client.post(
        "/auth/change-password", json={"currentPassword": "secret12", "newPassword": "123"}
    )
    assert short.status_code == 400
    ok = client.post("/auth/login", json={"email": "a@test.local", "password": "secret12"})
    assert ok.status_code == 200


def test_change_password_requires_login(client):
    client.headers.pop("Authorization")
    res = client.post(
        "/auth/change-password", json={"currentPassword": "secret12", "newPassword": "newpass99"}
    )
    assert res.status_code == 401
