"""Pruebas de la API (requieren fastapi + httpx)."""
import tempfile

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from mlsec import train  # noqa: E402
from mlsec.serve import create_app  # noqa: E402

ATTACK = {"duration": 0.2, "src_bytes": 150, "dst_bytes": 30, "packets_per_s": 90,
          "syn_flag_ratio": 0.9, "unique_dst_ports": 2, "failed_logins": 0,
          "payload_entropy": 4.5, "conn_rate": 20}
NORMAL = {"duration": 1.5, "src_bytes": 400, "dst_bytes": 1100, "packets_per_s": 7,
          "syn_flag_ratio": 0.2, "unique_dst_ports": 3, "failed_logins": 0,
          "payload_entropy": 4.4, "conn_rate": 2.7}


def _client():
    tmp = tempfile.mkdtemp()
    p = train.load_params("params.yaml")
    p["data"]["n_samples"] = 6000
    p["model"]["max_iter"] = 60
    train.run(p, out_dir=tmp, metrics_path=f"{tmp}/m.json", reference_path=f"{tmp}/r.csv",
              log_to_mlflow=False)
    return TestClient(create_app(f"{tmp}/model.joblib"))


def test_health_ready_and_predict():
    c = _client()
    assert c.get("/health").status_code == 200
    assert c.get("/ready").json()["status"] == "ready"
    r = c.post("/predict", json=ATTACK)
    assert r.status_code == 200
    assert r.json()["label"] == 1
    assert c.post("/predict", json=NORMAL).json()["label"] == 0


def test_rejects_invalid_input():
    c = _client()
    assert c.post("/predict", json={**NORMAL, "syn_flag_ratio": 3}).status_code == 422
    assert c.post("/predict", json={"duration": 1}).status_code == 422


def test_metrics_exposed():
    c = _client()
    c.post("/predict", json=NORMAL)
    body = c.get("/metrics").text
    assert "mlsec_predictions_total" in body and "mlsec_predict_latency_seconds" in body


def test_not_ready_without_model():
    c = TestClient(create_app("/no/existe.joblib"))
    assert c.get("/ready").status_code == 503
    assert c.post("/predict", json=NORMAL).status_code == 503
