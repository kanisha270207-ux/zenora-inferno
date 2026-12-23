import base64
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="zenora-tests-"))
os.environ.update(
    APP_ENV="test",
    SIGN_IN="firebase",
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{TMP / 'test.db'}",
    DATA_DIR=str(TMP / "data"),
    MODEL_DIR=str(TMP / "models"),
    FIREBASE_PROJECT_ID="demo-zenora",
    FIREBASE_API_KEY="test-key",
    FIREBASE_AUTH_EMULATOR_HOST="localhost:9099",
    ADMIN_EMAILS="admin@example.com",
    ANTHROPIC_API_KEY="",
    FIRMS_MAP_KEY="",
    LOG_LEVEL="ERROR",
    AUTO_MIGRATE="false",
)

import pytest  # noqa: E402
from app.core import security  # noqa: E402
from app.database.migrate import config, upgrade  # noqa: E402
from app.database.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

security.login_limiter.limit = 10_000


def token(
    uid="u1", email="user@example.com", verified=True, provider="google.com", project="demo-zenora", exp=3600, **extra
):
    """An emulator-style ID token. firebase-admin accepts these only while FIREBASE_AUTH_EMULATOR_HOST is set."""
    t = int(time.time())
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    return ".".join(
        [
            enc({"alg": "none", "typ": "JWT"}),
            enc(
                {
                    "iss": f"https://securetoken.google.com/{project}",
                    "aud": project,
                    "auth_time": t,
                    "user_id": uid,
                    "sub": uid,
                    "iat": t - 5,
                    "exp": t + exp,
                    "email": email,
                    "email_verified": verified,
                    "firebase": {"identities": {}, "sign_in_provider": provider},
                    **extra,
                }
            ),
            "",
        ]
    )


@pytest.fixture(scope="session", autouse=True)
def database():
    from alembic import command

    upgrade()
    yield
    command.downgrade(config(), "base")  # proves the downgrade works too
    engine.dispose()
    shutil.rmtree(TMP, ignore_errors=True)


@pytest.fixture(scope="session")
def shared(database):
    """Small system records: sources, resources, a landscape, a synthetic dataset and a model."""
    from app.cli import FLEET
    from app.geospatial.sources import SOURCES
    from app.ml.synthetic import generate
    from app.models.tables import DatasetSource, Resource
    from app.optimisation.allocation import KINDS
    from app.schemas.requests import LandscapeIn
    from app.services import pipeline, science

    with SessionLocal() as db:
        db.add_all(DatasetSource(**s) for s in SOURCES)
        db.add_all(
            Resource(name=n, kind=k, row=r, col=c, capacity=KINDS[k][0], speed=KINDS[k][1]) for n, k, r, c in FLEET
        )
        db.commit()
        land = science.create_landscape(
            db, LandscapeIn(name="Test land", latitude=38.6, longitude=-120.45, seed=11), None
        )
        csv = TMP / "synthetic.csv"
        generate(3000, seed=3).to_csv(csv, index=False)
        ds = pipeline.register(
            db, csv, "synthetic.csv", name="Synthetic", provenance="synthetic", source_key="synthetic"
        )
        assert pipeline.process_dataset(db, ds)
        m = science.train_model(db, ds, None, "Test model", {"n_estimators": 30})
        return {"landscape": land.id, "dataset": ds.id, "model": m.id}


@pytest.fixture
def client_for():
    clients = []

    def make(uid, email=None, account_type=None, organisation_name=None, **kw) -> TestClient:
        c = TestClient(app, headers={"X-Zenora-Client": "web"})
        clients.append(c)
        r = c.post("/api/v1/auth/session", json={"id_token": token(uid, email or f"{uid}@example.com", **kw)})
        assert r.status_code == 200, r.text
        if account_type:
            r = c.patch(
                "/api/v1/auth/me",
                json={"account_type": account_type, "organisation_name": organisation_name}
                if organisation_name
                else {"account_type": account_type},
            )
            assert r.status_code == 200, r.text
        return c

    yield make
    for c in clients:
        c.close()
