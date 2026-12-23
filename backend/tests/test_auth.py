import pytest
from app.core import security
from app.core.config import Settings
from app.database.session import SessionLocal
from app.main import app
from app.models.tables import User, UserSession, now
from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.conftest import token

S = "/api/v1/auth/session"


@pytest.fixture
def anon():
    with TestClient(app, headers={"X-Zenora-Client": "web"}) as c:
        yield c


def test_google_sign_in_creates_profile_once(client_for):
    c = client_for("g1", "Grace@Example.com", name="Grace H", picture="https://example.com/g.png")
    me = c.get("/api/v1/auth/me").json()
    assert (me["full_name"], me["email"], me["photo_url"], me["auth_provider"], me["account_type"]) == (
        "Grace H",
        "grace@example.com",
        "https://example.com/g.png",
        "google",
        "individual",
    )
    again = client_for("g1", "grace@example.com").get("/api/v1/auth/me").json()
    assert again["id"] == me["id"]


def test_same_email_from_another_identity_is_refused(client_for, anon):
    client_for("dup1", "dup@example.com")
    r = anon.post(S, json={"id_token": token("dup2", "dup@example.com")})
    assert r.status_code == 409 and r.json()["error"]["code"] == "account_exists"
    with SessionLocal() as db:
        assert len(db.scalars(select(User).where(User.email == "dup@example.com")).all()) == 1


def test_linked_method_keeps_one_account(client_for):
    a = client_for("link", provider="google.com").get("/api/v1/auth/me").json()
    b = client_for("link", provider="password").get("/api/v1/auth/me").json()
    assert a["id"] == b["id"] and b["auth_provider"] == "google,password"


@pytest.mark.parametrize(
    "kw,status,code",
    [
        (dict(verified=False, provider="password"), 403, "email_not_verified"),
        (dict(provider="anonymous"), 403, "provider_not_allowed"),
        (dict(project="another-project"), 401, "invalid_token"),
    ],
)
def test_bad_sign_ins(anon, kw, status, code):
    r = anon.post(S, json={"id_token": token("bad", "bad@example.com", **kw)})
    assert (r.status_code, r.json()["error"]["code"]) == (status, code)
    assert "zenora_session" not in r.cookies


def test_garbage_token(anon):
    assert anon.post(S, json={"id_token": "x" * 40}).status_code == 401


@pytest.fixture
def real_firebase(monkeypatch):
    """The production verification path: no emulator, with Google's certificate download replaced by a test certificate."""
    import datetime as dt

    import firebase_admin
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from google.auth import crypt, jwt
    from google.oauth2 import id_token

    key = rsa.generate_private_key(65537, 2048)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "test")])
    t = dt.datetime.now(dt.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(t - dt.timedelta(days=1))
        .not_valid_after(t + dt.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    pem = lambda k: k.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()
    )
    monkeypatch.setattr(
        id_token, "_fetch_certs", lambda *a, **k: {"k1": cert.public_bytes(serialization.Encoding.PEM).decode()}
    )
    monkeypatch.delenv("FIREBASE_AUTH_EMULATOR_HOST", raising=False)
    fb = firebase_admin.initialize_app(security.TokenCheckOnly(), {"projectId": "demo-zenora"}, name="real")
    monkeypatch.setattr(security, "_firebase_app", lambda: fb)

    def sign(uid, project="demo-zenora", age=0, other_key=False):
        import time

        now_s = int(time.time()) - age
        signer = crypt.RSASigner.from_string(
            pem(rsa.generate_private_key(65537, 2048) if other_key else key), key_id="k1"
        )
        return jwt.encode(
            signer,
            {
                "iss": f"https://securetoken.google.com/{project}",
                "aud": project,
                "sub": uid,
                "user_id": uid,
                "auth_time": now_s,
                "iat": now_s,
                "exp": now_s + 3600,
                "email": f"{uid}@example.com",
                "email_verified": True,
                "firebase": {"sign_in_provider": "google.com"},
            },
        ).decode()

    yield sign
    firebase_admin.delete_app(fb)


def test_production_token_checks(anon, real_firebase):
    post = lambda t: anon.post(S, json={"id_token": t}).status_code
    assert post(real_firebase("signed")) == 200
    assert post(real_firebase("expired", age=7200)) == 401
    assert post(real_firebase("wrongproject", project="someone-else")) == 401
    assert post(real_firebase("forged", other_key=True)) == 401
    assert post(token("unsigned")) == 401


def test_production_refuses_unsafe_settings():
    ok = dict(
        _env_file=None,
        app_env="production",
        firebase_project_id="p",
        firebase_api_key="k",
        allowed_origins="https://zenora.example",
    )
    Settings(**{**ok, "firebase_auth_emulator_host": ""})
    for bad in (
        {"firebase_auth_emulator_host": "localhost:9099"},
        {"firebase_auth_emulator_host": "", "firebase_project_id": ""},
        {"firebase_auth_emulator_host": "", "allowed_origins": "http://zenora.example"},
    ):
        with pytest.raises(ValueError):
            Settings(**{**ok, **bad})


def test_cookie_flags_and_hashed_storage(anon):
    r = anon.post(S, json={"id_token": token("cookie", "cookie@example.com")})
    header = r.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header
    with SessionLocal() as db:
        assert db.scalar(select(UserSession).where(UserSession.token_hash == r.cookies["zenora_session"])) is None


def test_sign_out_kills_the_session_on_the_server(client_for):
    c = client_for("out")
    cookie = c.cookies["zenora_session"]
    assert c.delete(S).status_code == 204
    c.cookies.set("zenora_session", cookie)
    assert c.get("/api/v1/auth/me").status_code == 401


def test_expired_session(client_for):
    c = client_for("exp")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.firebase_uid == "exp"))
        for s in db.scalars(select(UserSession).where(UserSession.user_id == u.id)):
            s.expires_at = now()
        db.commit()
    assert c.get("/api/v1/auth/me").status_code == 401


def test_revoke_other_sessions(client_for):
    a, b = client_for("multi"), client_for("multi")
    assert len(a.get("/api/v1/auth/sessions").json()) == 2
    assert a.post("/api/v1/auth/sessions/revoke-others").status_code == 204
    assert a.get("/api/v1/auth/me").status_code == 200 and b.get("/api/v1/auth/me").status_code == 401


PUBLIC = {
    ("GET", "/api/v1/auth/config"),
    ("POST", "/api/v1/auth/session"),
    ("GET", "/api/v1/login-scene"),
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/login"),
    ("GET", "/api/health"),
}


def test_every_other_endpoint_needs_a_session(anon):
    checked = 0
    for path, ops in app.openapi()["paths"].items():
        for method in ops:
            if (method.upper(), path) in PUBLIC:
                continue
            url = (
                path.replace("{id_}", "x")
                .replace("{invite_id}", "x")
                .replace("{member_id}", "x")
                .replace("{user_id}", "x")
                .replace("{name}", "x")
                .replace("{scenario}", "x")
                .replace("{cutoff}", "1")
            )
            kw = {} if method in ("get", "delete") else {"json": {}}
            expected = (
                404 if path.endswith("/auth/password") else 401
            )  # built-in passwords do not exist in Firebase mode
            assert anon.request(method, url, **kw).status_code == expected, f"{method} {path} is open"
            checked += 1
    assert checked > 50


def test_cross_site_requests_are_blocked(client_for):
    c = client_for("csrf")
    assert c.patch("/api/v1/auth/me", json={"full_name": "X"}, headers={"X-Zenora-Client": ""}).status_code == 403
    assert (
        c.patch("/api/v1/auth/me", json={"full_name": "X"}, headers={"Origin": "https://evil.example"}).status_code
        == 403
    )
    assert (
        c.patch("/api/v1/auth/me", json={"full_name": "X"}, headers={"Origin": "http://localhost:5173"}).status_code
        == 200
    )


def test_nobody_can_make_themselves_administrator(client_for):
    c = client_for("sneaky")
    assert c.patch("/api/v1/auth/me", json={"account_type": "administrator"}).status_code == 422
    assert c.patch("/api/v1/auth/me", json={"disabled": False}).status_code == 422
    assert c.get("/api/v1/admin/users").status_code == 403


def test_roles(client_for, shared):
    solo, res = client_for("solo"), client_for("res", account_type="researcher")
    assert solo.get("/api/v1/experiments").status_code == 403 and res.get("/api/v1/experiments").status_code == 200
    assert solo.post("/api/v1/models", json={"dataset_id": shared["dataset"]}).status_code == 403
    assert solo.get(f"/api/v1/datasets/{shared['dataset']}/download").status_code == 403
    assert res.get(f"/api/v1/datasets/{shared['dataset']}/download").status_code == 200
    assert res.get("/api/v1/team").status_code == 403


def test_admin_flow(client_for):
    admin, user = client_for("root", "admin@example.com"), client_for("victim")
    assert admin.get("/api/v1/auth/me").json()["account_type"] == "administrator"
    uid = user.get("/api/v1/auth/me").json()["id"]
    assert (
        admin.patch(f"/api/v1/admin/users/{uid}", json={"account_type": "researcher"}).json()["account_type"]
        == "researcher"
    )
    assert admin.patch(f"/api/v1/admin/users/{uid}", json={"disabled": True}).status_code == 200
    assert user.get("/api/v1/auth/me").status_code == 401
    r = user.post(S, json={"id_token": token("victim", "victim@example.com")})
    assert r.json()["error"]["code"] == "account_disabled"
    assert (
        admin.patch(
            f"/api/v1/admin/users/{admin.get('/api/v1/auth/me').json()['id']}", json={"account_type": "individual"}
        ).status_code
        == 409
    )
    assert any(e["action"] == "admin.user_changed" for e in admin.get("/api/v1/admin/activity").json()["events"])


def test_team_and_sharing(client_for, shared):
    boss = client_for("boss", account_type="organisation", organisation_name="Forest Lab")
    mate, stranger = client_for("mate"), client_for("stranger", account_type="researcher")
    assert boss.post("/api/v1/team/invitations", json={"email": "Mate@example.com"}).status_code == 201
    assert boss.post("/api/v1/team/invitations", json={"email": "mate@example.com"}).status_code == 409
    inv = mate.get("/api/v1/auth/me").json()["invitations"][0]
    assert stranger.post(f"/api/v1/auth/invitations/{inv['id']}/accept").status_code == 404
    assert mate.post(f"/api/v1/auth/invitations/{inv['id']}/accept").json()["organisation"]["name"] == "Forest Lab"
    assert mate.post("/api/v1/team/invitations", json={"email": "x@example.com"}).status_code == 403

    land = boss.get(f"/api/v1/landscapes/{shared['landscape']}").json()
    e = boss.post(
        "/api/v1/experiments",
        json=dict(
            landscape_id=shared["landscape"],
            name="E",
            ignitions=[land["suggested_ignition"]],
            runs=5,
            max_steps=12,
            scenarios=[{"name": "A"}, {"name": "B", "weather": {"wind_speed": 40}}],
        ),
    ).json()
    url = f"/api/v1/experiments/{e['id']}"
    assert mate.get(url).status_code == 404
    boss.put(url + "/sharing", json={"shared": True})
    assert mate.get(url).status_code == 200 and stranger.get(url).status_code == 404
    assert mate.delete(url).status_code == 403
    assert boss.patch("/api/v1/auth/me", json={"account_type": "individual"}).status_code == 409  # team not empty
    member = next(m for m in boss.get("/api/v1/team").json()["members"] if not m["is_owner"])
    assert boss.delete(f"/api/v1/team/members/{member['id']}").status_code == 204
    assert mate.get(url).status_code == 403 and mate.get("/api/v1/auth/me").json()["account_type"] == "individual"
    assert boss.patch("/api/v1/auth/me", json={"account_type": "researcher"}).json()["organisation"] is None


def test_admin_moving_a_member_to_student_ends_membership(client_for):
    admin = client_for("root", email="admin@example.com")
    boss = client_for("chief", account_type="organisation", organisation_name="Ridge Lab")
    mate = client_for("deputy")
    boss.post("/api/v1/team/invitations", json={"email": "deputy@example.com"})
    me = mate.get("/api/v1/auth/me").json()
    mate.post(f"/api/v1/auth/invitations/{me['invitations'][0]['id']}/accept")
    changed = admin.patch(f"/api/v1/admin/users/{me['id']}", json={"account_type": "student"}).json()
    assert changed["account_type"] == "student" and changed["organisation"] is None
