import pytest
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.main import app
from app.models.tables import User
from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.conftest import token

A = "/api/v1/auth"
GOOD = {"full_name": "Asha", "email": "Local@Example.com", "password": "forest-trail-42"}


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setattr(get_settings(), "sign_in", "accounts")
    make = lambda: TestClient(app, headers={"X-Zenora-Client": "web"})
    return make


def test_register_login_and_password_change(local):
    c = local()
    assert c.get(f"{A}/config").json()["mode"] == "accounts"
    r = c.post(f"{A}/register", json=GOOD)
    assert r.status_code == 201 and r.json()["user"]["email"] == "local@example.com"
    assert c.get(f"{A}/me").status_code == 200
    with SessionLocal() as db:
        h = db.scalar(select(User.password_hash).where(User.email == "local@example.com"))
    assert h.startswith("scrypt$") and GOOD["password"] not in h
    d = local()
    assert d.post(f"{A}/register", json=GOOD).status_code == 409
    wrong = d.post(f"{A}/login", json={"email": GOOD["email"], "password": "nope"})
    unknown = d.post(f"{A}/login", json={"email": "who@example.com", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json()
    assert d.post(f"{A}/login", json={"email": "local@example.com", "password": GOOD["password"]}).status_code == 200
    assert c.post(f"{A}/password", json={"current_password": "bad", "new_password": "new-forest-77"}).status_code == 403
    assert (
        c.post(
            f"{A}/password", json={"current_password": GOOD["password"], "new_password": "new-forest-77"}
        ).status_code
        == 204
    )
    assert c.get(f"{A}/me").status_code == 200 and d.get(f"{A}/me").status_code == 401  # other devices signed out
    assert d.post(f"{A}/login", json={"email": GOOD["email"], "password": GOOD["password"]}).status_code == 401


@pytest.mark.parametrize("password", ["short1", "onlyletterslong", "1234567890123"])
def test_weak_passwords(local, password):
    assert (
        local().post(f"{A}/register", json={**GOOD, "email": "w@example.com", "password": password}).status_code == 422
    )


def test_only_the_first_account_is_administrator(local):
    local().post(f"{A}/register", json={**GOOD, "email": "someone@example.com"})
    assert (
        local().post(f"{A}/register", json={**GOOD, "email": "second@example.com"}).json()["user"]["account_type"]
        == "individual"
    )
    # an unverified email must not unlock ADMIN_EMAILS
    assert local().post(f"{A}/register", json={**GOOD, "email": "admin@example.com"}).status_code in (201, 409)
    r = local().post(f"{A}/register", json={**GOOD, "email": "third@example.com", "account_type": "administrator"})
    assert r.status_code == 422


def test_firebase_mode_closes_the_built_in_doors(client_for):
    c = client_for("fbmode")
    assert (
        c.post(f"{A}/register", json=GOOD).status_code == 404
        and c.post(f"{A}/login", json={"email": "a@b.co", "password": "x"}).status_code == 404
    )


def test_built_in_account_can_move_to_firebase(local, monkeypatch):
    c = local()
    old = c.post(f"{A}/register", json={**GOOD, "email": "mover@example.com"}).json()["user"]
    monkeypatch.setattr(get_settings(), "sign_in", "firebase")
    d = local()
    r = d.post(f"{A}/session", json={"id_token": token("fb-mover", "mover@example.com")})
    assert r.status_code == 200 and r.json()["user"]["id"] == old["id"] and c.get(f"{A}/me").status_code == 401


@pytest.mark.parametrize(
    "q,expect",
    [
        ("Which sensors were unreliable in BLIND01?", "DRONE B"),
        ("Where should the units go in BLIND02?", "U1"),
        ("What did Blazewatch reconstruction find?", "Fire 1"),
        ("How fast is Fire 1 spreading?", "New in 60 min"),
    ],
)
def test_copilot_knows_blazewatch(client_for, q, expect):
    m = client_for("dispatch").post("/api/v1/copilot/ask", json={"question": q}).json()["messages"][1]
    assert expect in m["content"] and m["evidence"][0]["kind"] == "blazewatch"


def test_source_files_can_be_opened(client_for):
    c = client_for("files")
    for f in c.get("/api/v1/blazewatch").json()["inputs"]:
        assert c.get(f"/api/v1/blazewatch/inputs/{f['name']}").status_code == 200
    assert c.get("/api/v1/blazewatch/inputs/..%2f..%2fzenora_inferno.db").status_code == 404


def test_open_sign_in_accepts_anything(monkeypatch):
    monkeypatch.setattr(get_settings(), "sign_in", "open")
    make = lambda: TestClient(app, headers={"X-Zenora-Client": "web"})
    c = make()
    assert c.get(f"{A}/me").status_code == 401  # still has to sign in
    u = c.post(f"{A}/login", json={"email": "Kanisha99@example.com", "password": "x", "role": "administrator"}).json()[
        "user"
    ]
    assert (u["full_name"], u["account_type"], u["onboarded"]) == ("Kanisha", "administrator", False)
    again = make().post(f"{A}/login", json={"email": "kanisha99@example.com", "password": "something else"})
    assert again.json()["user"]["id"] == u["id"]
    assert make().post(f"{A}/login", json={"email": "not an email", "password": "1"}).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(User.password_hash).where(User.id == u["id"])) is None
    assert make().post(f"{A}/session", json={"id_token": token("open", "o@example.com")}).status_code == 404


def test_open_sign_in_is_the_default_but_never_in_production():
    from app.core.config import Settings

    fb = dict(firebase_project_id="demo-zenora", firebase_api_key="demo-key")
    assert (
        Settings(
            _env_file=None, app_env="development", sign_in="", firebase_auth_emulator_host="127.0.0.1:9099", **fb
        ).auth_mode
        == "open"
    )  # leftover settings do not matter
    ok = dict(
        _env_file=None, app_env="production", allowed_origins="https://z.example", firebase_auth_emulator_host="", **fb
    )
    assert Settings(sign_in="", **ok).auth_mode == "firebase"
    for bad in ("open", "accounts"):
        with pytest.raises(ValueError):
            Settings(sign_in=bad, **ok)


def test_role_photo_and_details(monkeypatch):
    import base64

    monkeypatch.setattr(get_settings(), "sign_in", "open")
    c = TestClient(app, headers={"X-Zenora-Client": "web"})
    login = lambda role: c.post(f"{A}/login", json={"email": "role@example.com", "password": "x", "role": role}).json()[
        "user"
    ]
    assert login("student")["account_type"] == "student" and "admin" not in login("student")["capabilities"]
    assert c.get("/api/v1/experiments").status_code == 200 and c.get("/api/v1/admin/users").status_code == 403
    assert login("administrator")["account_type"] == "administrator" and c.get("/api/v1/admin/users").status_code == 200
    assert c.put(f"{A}/role", json={"role": "researcher"}).json()["account_type"] == "researcher"
    assert c.post(f"{A}/login", json={"email": "role@example.com", "password": "x", "role": "king"}).status_code == 422
    png = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n" + b"0" * 50).decode()
    me = c.patch(
        f"{A}/me",
        json={"photo": png, "job_title": "Student", "institution": "PSG", "location": "Coimbatore", "bio": "Hi"},
    ).json()
    assert (me["photo_url"], me["institution"], me["bio"], me["onboarded"]) == (png, "PSG", "Hi", True)
    assert c.patch(f"{A}/me", json={"photo": ""}).json()["photo_url"] is None
    for bad in (
        "data:image/svg+xml;base64,PHN2Zz4=",
        "data:image/png;base64,PHN2Zz4=",
        "https://example.com/x.png",
        "data:image/png;base64," + base64.b64encode(b"\x89PNG" + b"0" * 410_000).decode(),
    ):
        assert c.patch(f"{A}/me", json={"photo": bad}).status_code == 422


def test_roles_cannot_be_chosen_outside_open_sign_in(client_for):
    c = client_for("norole")
    assert c.put(f"{A}/role", json={"role": "administrator"}).status_code == 403
