import io

import httpx
import pytest
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.models.tables import Dataset, Experiment, User
from app.services import copilot

V = "/api/v1"
CSV = "latitude,longitude,acq_date,confidence\n" + "\n".join(
    f"{11 + i / 100},{76 + i / 100},2023-03-{i % 28 + 1:02d},n" for i in range(50)
)


@pytest.fixture
def res(client_for):
    return client_for("api-res", account_type="researcher")


def upload(c, name, content, **form):
    return c.post(
        f"{V}/datasets",
        files={"file": (name, io.BytesIO(content if isinstance(content, bytes) else content.encode()))},
        data={"name": "Mine", **form},
    )


def test_health_and_docs(client_for):
    c = client_for("h")
    assert c.get("/api/health").json()["database"] == "ok"
    assert c.get("/api/openapi.json").json()["info"]["title"] == "ZENORA INFERNO API"
    assert c.get("/api/nope").status_code == 404
    assert c.get("/..%2f..%2fbackend%2falembic.ini").text.find("[alembic]") == -1


def test_upload_process_and_delete(res, client_for):
    r = upload(res, "../fires.csv", CSV, provider="Test")
    assert r.status_code == 201, r.text
    d = r.json()
    assert (d["status"], d["kind"], d["row_count"], d["raw_name"]) == ("ready", "fire_points", 50, "fires.csv")
    assert [j["stage"] for j in d["history"]] == ["Validation", "Cleaning", "Feature engineering", "Storage"] and all(
        j["status"] == "succeeded" for j in d["history"]
    )
    assert res.get(f"{V}/fires", params={"dataset_id": d["id"]}).json()["total"] == 50
    other = client_for("api-other", account_type="researcher")
    assert other.get(f"{V}/datasets/{d['id']}").status_code == 404
    assert other.get(f"{V}/fires", params={"dataset_id": d["id"]}).json()["total"] == 0
    assert res.delete(f"{V}/datasets/{d['id']}").status_code == 204
    assert res.get(f"{V}/datasets/{d['id']}").status_code == 404


def test_failed_stage_is_reported_and_later_stages_skipped(res):
    d = upload(res, "x.csv", "a,b\n1,2\n").json()
    assert d["status"] == "failed"
    assert [j["status"] for j in d["history"]] == ["succeeded", "succeeded", "failed", "skipped"]
    assert "latitude" in d["history"][2]["error"]


def test_raw_file_is_checked_before_reprocessing(res):
    d = upload(res, "fires.csv", CSV).json()
    with SessionLocal() as db:
        from app.services.ingest import resolve

        raw = resolve(db.get(Dataset, d["id"]).raw_path)
    assert res.post(f"{V}/datasets/{d['id']}/process").json()["status"] == "ready"
    raw.chmod(0o644)
    raw.write_text(CSV + "\n1,1,2020-01-01,n")
    assert res.post(f"{V}/datasets/{d['id']}/process").json()["status"] == "failed"


def test_upload_limits(res, monkeypatch):
    assert upload(res, "x.exe", b"MZ").status_code == 422
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    assert upload(res, "x.csv", CSV).status_code == 413


def test_shared_data_cannot_be_deleted(res, shared):
    assert res.delete(f"{V}/datasets/{shared['dataset']}").status_code == 403


def test_simulate_verify_brief_export(res, client_for, shared):
    land = res.get(f"{V}/landscapes/{shared['landscape']}").json()
    p = res.post(
        f"{V}/predictions",
        json={"model_id": shared["model"], "scope": "landscape", "landscape_id": shared["landscape"]},
    )
    assert p.status_code == 201, p.text
    p = p.json()
    assert (
        len(p["result"]["score"]) == 4096
        and "synthetic" in p["limitations"][0].lower()
        and sum(p["summary"]["categories"].values()) == p["summary"]["places"]
    )
    s = res.post(
        f"{V}/simulations",
        json={
            "landscape_id": shared["landscape"],
            "ignitions": [land["suggested_ignition"]],
            "strategy": "constraint_aware",
            "seed": 5,
            "prediction_id": p["id"],
        },
    )
    assert s.status_code == 201, s.text
    s = s.json()
    assert (
        s["allocations"]
        and s["metrics"]["area_avoided_ha"] == s["metrics"]["reference_burned_area_ha"] - s["metrics"]["burned_area_ha"]
    )
    assert len(s["agent_tracks"]) == len(s["series"]["burning"])
    assert res.post(f"{V}/simulations/{s['id']}/verify").json()["identical"] is True
    b = res.get(f"{V}/simulations/{s['id']}/brief").json()
    assert (
        b["trade_offs"]
        and b["missing"]
        and {r["source"] for x in b["regions"] for r in x["reasons"]} <= {"Assumption", "Prediction", "Simulation"}
    )
    assert res.get(f"{V}/exports/simulations/{s['id']}.csv").text.count("\n") == 4097
    assert client_for("nosy").get(f"{V}/simulations/{s['id']}").status_code == 404
    assert (
        "seed: 5"
        in res.post(f"{V}/reports", json={"subject": "simulation", "subject_id": s["id"]}).json()["markdown"].lower()
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"ignitions": []},
        {"ignitions": [[64, 0]]},
        {"max_steps": 1000},
        {"strategy": "magic"},
        {"weather": {"temperature": 500}},
        {"surprise": 1},
    ],
)
def test_simulation_input_is_validated(res, shared, bad):
    r = res.post(f"{V}/simulations", json={"landscape_id": shared["landscape"], "ignitions": [[30, 30]], **bad})
    assert r.status_code == 422 and r.json()["error"]["message"]


@pytest.fixture
def experiment(res, shared):
    land = res.get(f"{V}/landscapes/{shared['landscape']}").json()
    r = res.post(
        f"{V}/experiments",
        json=dict(
            landscape_id=shared["landscape"],
            name="=Compare",
            ignitions=[land["suggested_ignition"]],
            runs=8,
            scenarios=[
                {"name": "No resources"},
                {"name": "Copy"},
                {"name": "Nearest", "strategy": "baseline"},
                {"name": "Both", "strategy": "baseline", "weather": {"wind_speed": 40}},
            ],
        ),
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_experiment(res, experiment):
    base, copy, near, both = experiment["results"]["scenarios"]
    assert copy["per_seed"] == base["per_seed"] and "same settings" in copy["explanation"]  # no change, no difference
    d = near["difference"]["burned_area_ha"]
    mean = sum(b - a for a, b in zip(base["per_seed"]["burned_area_ha"], near["per_seed"]["burned_area_ha"])) / 8
    assert d["mean"] == pytest.approx(mean, abs=1e-3) and d["clear"] and d["high"] < 0
    assert "More than one setting" in both["explanation"]
    csv = res.get(f"{V}/exports/experiments/{experiment['id']}.csv").text
    assert csv.count("\n") == 33
    assert experiment["name"] == "=Compare" and res.get(f"{V}/experiments/{experiment['id']}").status_code == 200
    rep = res.post(f"{V}/reports", json={"subject": "experiment", "subject_id": experiment["id"]}).json()
    assert near["explanation"] in rep["markdown"]


def test_dashboard_counts_are_real(client_for, shared):
    c = client_for("dash")
    a = c.get(f"{V}/dashboard").json()
    land = c.get(f"{V}/landscapes/{shared['landscape']}").json()
    c.post(
        f"{V}/simulations",
        json={"landscape_id": shared["landscape"], "ignitions": [land["suggested_ignition"]], "max_steps": 6},
    )
    assert c.get(f"{V}/dashboard").json()["counts"]["simulations"] == a["counts"]["simulations"] + 1


def test_full_pipeline(res, shared):
    r = res.post(
        f"{V}/pipeline/run", json={"dataset_id": shared["dataset"], "landscape_id": shared["landscape"]}
    ).json()
    assert r["succeeded"], r
    assert [s["stage"] for s in r["stages"]] == [
        "Data check",
        "Model training",
        "Risk prediction",
        "Fire simulation",
        "Resource optimisation",
        "Dashboard",
    ]
    d = upload(res, "fires.csv", CSV).json()
    r = res.post(f"{V}/pipeline/run", json={"dataset_id": d["id"], "landscape_id": shared["landscape"]}).json()
    assert not r["succeeded"] and [s["status"] for s in r["stages"]][4:] == ["failed"] + ["skipped"] * 4
    assert "label" in r["stages"][4]["error"]


def test_resources_belong_to_their_owner(client_for, shared):
    a, b = client_for("ra"), client_for("rb")
    r = a.post(f"{V}/resources", json={"name": "Mine", "kind": "crew", "row": 1, "col": 1}).json()
    assert r["capacity"] == 3 and b.delete(f"{V}/resources/{r['id']}").status_code == 404
    system = next(x for x in a.get(f"{V}/resources").json() if x["shared"])
    assert a.delete(f"{V}/resources/{system['id']}").status_code == 403


@pytest.mark.parametrize(
    "q",
    [
        "What are the highest-risk regions?",
        "Explain the current simulation",
        "What factors contributed to this risk classification?",
        "Compare these two scenarios",
        "Why did the optimiser allocate resources this way?",
        "What limitations affect this prediction?",
        "Summarise the experiment results",
        "Generate a research report",
        "Which datasets do I have?",
        "hello",
    ],
)
def test_copilot_without_records_invents_nothing(client_for, shared, q):
    r = client_for("fresh").post(f"{V}/copilot/ask", json={"question": q})
    assert r.status_code == 200 and r.json()["messages"][1]["engine"] == "Built-in answers"
    if "simulation" in q or "scenarios" in q:
        assert "yet" in r.json()["messages"][1]["content"]


def test_copilot_uses_stored_numbers(res, experiment):
    m = res.post(
        f"{V}/copilot/ask", json={"question": "Compare these scenarios", "experiment_id": experiment["id"]}
    ).json()["messages"][1]
    assert (
        f"{experiment['results']['scenarios'][0]['stats']['burned_area_ha']['mean']:,.0f}" in m["content"]
        and m["evidence"][0]["id"] == experiment["id"]
    )


def test_copilot_external_model_and_fallback(res, experiment, monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "k")
    sent = []

    def ok(req):
        sent.append(req)
        return httpx.Response(200, json={"content": [{"type": "text", "text": "From evidence."}]})

    with SessionLocal() as db:
        u = db.get(User, db.get(Experiment, experiment["id"]).user_id)
        a = copilot.answer(db, u, "Compare", {}, [], httpx.Client(transport=httpx.MockTransport(ok)))
        assert (
            a["content"] == "From evidence."
            and b"<evidence>" in sent[0].content
            and sent[0].headers["x-api-key"] == "k"
        )
        a = copilot.answer(
            db, u, "Compare", {}, [], httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
        )
        assert a["engine"] == "Built-in answers"


def test_conversations_are_private(client_for):
    c = client_for("talk").post(f"{V}/copilot/ask", json={"question": "hello"}).json()["conversation_id"]
    other = client_for("listen")
    assert other.get(f"{V}/copilot/conversations/{c}").status_code == 404
    assert other.post(f"{V}/copilot/ask", json={"question": "hello", "conversation_id": c}).status_code == 404


def test_uploaded_data_can_start_a_simulation(res):
    """Upload, set up a fire where the data says, then run it."""
    rows = "latitude,longitude,date,temperature,relative_humidity,fire\n" + "".join(
        f"{11 + (i % 5) / 100},{77 + (i % 7) / 100},2021-03-{1 + i % 28:02d},{34 if i % 2 else 20},{20 if i % 2 else 80},{i % 2}\n"
        for i in range(60)
    )
    d = res.post(
        f"{V}/datasets", files={"file": ("w.csv", rows)}, data={"name": "Mine", "provenance": "synthetic"}
    ).json()
    s = res.post(f"{V}/datasets/{d['id']}/scenario")
    assert s.status_code == 201, s.text
    s = s.json()
    assert s["weather"]["temperature"] == 34 and s["weather"]["relative_humidity"] == 20  # the days with fires
    assert set(s["weather_from_data"]) == {"temperature", "relative_humidity"}
    land = res.get(f"{V}/landscapes/{s['landscape_id']}").json()
    assert abs(land["latitude"] - 11) < 0.1 and abs(land["longitude"] - 77) < 0.1
    run = res.post(
        f"{V}/simulations",
        json={
            "landscape_id": land["id"],
            "ignitions": [land["suggested_ignition"]],
            "weather": s["weather"],
            "strategy": "constraint_aware",
        },
    )
    assert run.status_code == 201 and run.json()["metrics"]["burned_area_ha"] >= 1
    assert res.post(f"{V}/datasets/{d['id']}/scenario").json()["landscape_id"] == land["id"]  # no duplicates
