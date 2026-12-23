from datetime import date

import httpx
import numpy as np
import pandas as pd
import pytest
from app.core.config import ROOT
from app.geospatial import rasters, sources
from app.ml import training
from app.ml.features import engineer
from app.ml.synthetic import generate
from app.services import ingest


def test_cleaning_removes_bad_rows_and_reports_them():
    df, renamed = ingest.standardise(
        pd.DataFrame(
            {
                "Lat": [10, 10, 95, 0, 11],
                "LON": [76, 76, 76, 0, 77],
                "acq_date": ["2020-01-01", "2020-01-01", "2020-01-02", "2020-01-02", "soon"],
                "RH": [40, 40, 50, 50, 140],
                "temp": [30, 30, 31, 31, "hot"],
            }
        )
    )
    assert renamed == {
        "lat": "latitude",
        "lon": "longitude",
        "acq_date": "date",
        "rh": "relative_humidity",
        "temp": "temperature",
    }
    out, q = ingest.clean(df)
    assert len(out) == 2 and q["rows_in"] == 5
    checks = {i["check"]: i["rows"] for i in q["issues"]}
    assert checks == {
        "Exact duplicate rows": 1,
        "Missing or impossible coordinates": 2,
        "Unreadable dates": 1,
        "temperature: not a number": 1,
        "relative_humidity: outside 0 to 100": 1,
    }
    assert pd.isna(out.relative_humidity[1])  # left missing, never invented


def test_labels():
    assert ingest._label(pd.Series(["fire  ", "not fire", "Fire", "?"])).tolist()[:3] == [1, 0, 1]
    assert ingest._label(pd.Series([0, 1, 7])).isna().tolist() == [False, False, True]


@pytest.mark.parametrize(
    "name,content", [("a.exe", b"MZ"), ("a.xlsx", b"not a zip"), ("a.tif", b"hello"), ("a.csv", b"\0\0\0")]
)
def test_wrong_files_are_refused(tmp_path, name, content):
    p = tmp_path / name
    p.write_bytes(content)
    with pytest.raises(ingest.DatasetError):
        ingest.detect_format(p)


def test_safe_names():
    assert (
        ingest.safe_name("../../etc/passwd") == "passwd"
        and ingest.safe_name("..\\..\\x y.csv") == "x_y.csv"
        and ingest.safe_name("...") == "upload"
    )


def test_geojson(tmp_path):
    p = tmp_path / "f.geojson"
    p.write_text(
        '{"type":"FeatureCollection","features":[{"type":"Feature","properties":{"date":"2021-03-01"},"geometry":{"type":"Point","coordinates":[76.5,11.5]}}]}'
    )
    df = ingest.read_table(p, ingest.detect_format(p))
    assert (df.latitude[0], df.longitude[0]) == (11.5, 76.5)


def test_features():
    df, notes = engineer(
        pd.DataFrame({"date": [date(2020, 1, 1)], "temperature": [30.0], "relative_humidity": [np.nan]})
    )
    assert df.fuel_moisture.isna().all() and abs(df.season_sin[0]) < 0.02 and any("not measured" in n for n in notes)


def test_split_is_strictly_chronological():
    df = generate(1000)
    tr, te, cut = training.chronological_split(df)
    d = pd.to_datetime(df.date)
    assert d[tr].max() < d[te].min() and not (tr & te).any() and (tr | te).all()


def test_bundled_history_features_do_not_leak():
    """Recomputes the lag features of the real table from its own labels and checks they only look back."""
    df = pd.read_csv(ROOT / "data/raw/bundled/california_cell_weeks.csv.gz")
    wide = df.pivot_table(index="date", columns=["latitude", "longitude"], values="fire")
    prev = df.pivot_table(index="date", columns=["latitude", "longitude"], values="fires_prev_4w")
    seen = wide.rolling(4).sum().shift(1).iloc[5:]
    assert ((seen > 0) == (prev.iloc[5:] > 0)).all().all()


def test_training_report_and_persistence(tmp_path):
    df, _ = engineer(generate(3000, seed=1))
    bundle, rep = training.train(df, {"n_estimators": 30})
    rf = rep["models"]["Random Forest"]
    assert rf["roc_auc"] > 0.7 and rep["models"]["Constant base rate"]["roc_auc"] == 0.5
    assert sum(rf["confusion"].values()) == rep["split"]["test_rows"] == sum(c["rows"] for c in rep["categories"])
    path = tmp_path / "m.joblib"
    digest = training.save(bundle, path)
    a, b = training.predict(bundle, df[:50]), training.predict(training.load(path, digest), df[:50])
    assert np.array_equal(a["score"], b["score"]) and (a["low"] <= a["high"]).all()
    path.write_bytes(path.read_bytes() + b"x")
    with pytest.raises(RuntimeError):
        training.load(path, digest)


def test_shuffled_labels_give_no_skill():
    df, _ = engineer(generate(4000, seed=2))
    df["fire"] = np.random.default_rng(0).permutation(df.fire.to_numpy())
    _, rep = training.train(df, {"n_estimators": 40})
    assert abs(rep["models"]["Random Forest"]["roc_auc"] - 0.5) < 0.1


@pytest.mark.parametrize("df", [pd.DataFrame({"latitude": [1.0]}), generate(100)])
def test_training_refuses_unsuitable_data(df):
    with pytest.raises(training.TrainingError):
        training.train(df)


def test_firms_connector(monkeypatch):
    from app.core.config import get_settings

    with pytest.raises(sources.SourceError, match="free key"):
        sources.fetch_firms((76, 11, 77, 12), "VIIRS_SNPP_NRT", date(2024, 3, 1), 2)
    monkeypatch.setattr(get_settings(), "firms_map_key", "SECRETKEY")
    seen = []

    def reply(req):
        seen.append(str(req.url))
        return (
            httpx.Response(200, text="latitude,longitude,acq_date\n11.5,76.5,2024-03-01\n")
            if len(seen) == 1
            else httpx.Response(400, text="Invalid MAP_KEY.")
        )

    mk = lambda: httpx.Client(transport=httpx.MockTransport(reply))
    assert sources.fetch_firms((76, 11, 77, 12), "VIIRS_SNPP_NRT", date(2024, 3, 1), 2, mk()).startswith(b"latitude")
    assert seen[0].endswith("/SECRETKEY/VIIRS_SNPP_NRT/76.0000,11.0000,77.0000,12.0000/2/2024-03-01")
    with pytest.raises(sources.SourceError) as e:
        sources.fetch_firms((76, 11, 77, 12), "VIIRS_SNPP_NRT", date(2024, 3, 1), 2, mk())
    assert "SECRETKEY" not in str(e.value)


def test_weather_join_and_absences():
    fires = pd.DataFrame(
        {
            "latitude": np.linspace(36, 40, 60),
            "longitude": np.linspace(-121, -118, 60),
            "date": pd.date_range("2010-05-01", periods=60, freq="9D").date,
        }
    )
    s = sources.sample_with_absences(fires, 40, 1)
    assert s.fire.sum() == 40 and (s.fire == 0).sum() == 40
    body = {
        "elevation": 120.0,
        "daily": {
            "temperature_2m_max": [31.0],
            "relative_humidity_2m_min": [20],
            "wind_speed_10m_max": [15.0],
            "wind_direction_10m_dominant": [200],
            "precipitation_sum": [0.0],
        },
    }
    out = sources.fetch_weather(
        s, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    )
    assert len(out) == 80 and out.temperature.eq(31).all()
    with pytest.raises(sources.SourceError):
        sources.fetch_weather(s, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429))))


def test_raster_sampling(tmp_path):
    import rasterio
    from rasterio.transform import from_bounds

    p = tmp_path / "dem.tif"
    z = np.tile(np.linspace(900, 100, 400)[:, None], (1, 400)).astype("float32")  # higher in the north
    with rasterio.open(
        p,
        "w",
        driver="GTiff",
        width=400,
        height=400,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_bounds(76, 11, 77, 12, 400, 400),
    ) as d:
        d.write(z, 1)
    a = rasters.sample(str(p), 11.5, 76.5)
    assert a.shape == (64, 64) and a[0].mean() > a[-1].mean() and a.mean() == pytest.approx(500, abs=5)
    with pytest.raises(sources.SourceError):
        rasters.sample(str(p), 20, 20)
    assert "N11_00_E076" in rasters.copernicus_dem_url(11.5, 76.5) and "N36W123" in rasters.worldcover_url(38.6, -120.4)


def test_equal_data_gives_an_equal_checksum(shared):
    """Provenance only means something if rebuilding the same file gives the same hash."""
    from app.database.session import SessionLocal
    from app.models.tables import Dataset
    from app.services import pipeline

    with SessionLocal() as db:
        a = db.query(Dataset).filter_by(name="Synthetic").first()
        before = a.processed_sha256
        pipeline.process_dataset(db, a, None)
        b = pipeline.register(db, ingest.resolve(a.raw_path), "copy.csv", name="Copy", provenance="synthetic")
        pipeline.process_dataset(db, b, None)
        assert a.processed_sha256 == before == b.processed_sha256
        db.delete(b)
        db.commit()


def test_starter_repairs_an_empty_app(tmp_path):
    """An app copied without its database, or with a broken model file, puts itself right."""
    import os
    import subprocess
    import sys

    code = """
import sqlite3, sys
from app.services import starter
from app.database.migrate import upgrade
upgrade()
starter.DATASETS = [d for d in starter.DATASETS if d[0] == starter.SYNTH]
starter.MODELS = [("Synthetic landscape risk", starter.SYNTH)]
starter._examples = lambda db, say: None
from app.database.session import SessionLocal
from app.models.tables import ModelVersion
from app.services import ingest
with SessionLocal() as db:
    assert len(starter.missing(db)) > 5
starter.build(quiet=True)
with SessionLocal() as db:
    gaps = starter.missing(db)
    assert not [g for g in gaps if g.startswith(("dataset", "model", "landscape"))], gaps
    m = db.query(ModelVersion).one()
    ingest.resolve(m.artifact_path).write_bytes(b"damaged")
    assert "model Synthetic landscape risk" in starter.missing(db)
    first = m.id
starter.build(quiet=True)
with SessionLocal() as db:
    m = db.query(ModelVersion).one()
    assert m.id == first and starter.opens(m)
print("repaired")
"""
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{tmp_path / 'x.db'}",
        "DATA_DIR": str(tmp_path),
        "MODEL_DIR": str(tmp_path / "m"),
    }
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT / "backend", env=env, capture_output=True, text=True)
    assert "repaired" in out.stdout, out.stderr[-2000:]
