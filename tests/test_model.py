"""Pruebas de modelo, quality gate y drift."""
import json
import os
import tempfile

import numpy as np

from mlsec import data, drift, gate, train

PARAMS = train.load_params("params.yaml")


def _small_params():
    p = json.loads(json.dumps(PARAMS))
    p["data"]["n_samples"] = 6000
    p["model"]["max_iter"] = 80
    return p


def test_training_meets_quality_and_saves_artifacts():
    with tempfile.TemporaryDirectory() as tmp:
        m = train.run(_small_params(), out_dir=f"{tmp}/models", metrics_path=f"{tmp}/m.json",
                      reference_path=f"{tmp}/ref.csv", log_to_mlflow=False)
        assert os.path.exists(f"{tmp}/models/model.joblib")
        assert os.path.exists(f"{tmp}/ref.csv")
        assert m["recall"] >= 0.85 and m["roc_auc"] >= 0.93
        assert m["model_version"] and m["data_hash"]   # trazabilidad


def test_gate_fails_below_threshold():
    bad = {"recall": 0.5, "precision": 0.99, "f1": 0.7, "roc_auc": 0.99, "p95_latency_ms": 5}
    assert any("recall" in f for f in gate.evaluate(bad, PARAMS["gate"]))


def test_gate_fails_on_latency():
    slow = {"recall": 0.99, "precision": 0.99, "f1": 0.99, "roc_auc": 0.99, "p95_latency_ms": 500}
    assert any("latency" in f for f in gate.evaluate(slow, PARAMS["gate"]))


def test_gate_detects_regression_against_baseline():
    base = {"recall": 0.99, "precision": 0.99, "f1": 0.99, "roc_auc": 0.99}
    new = {"recall": 0.95, "precision": 0.99, "f1": 0.99, "roc_auc": 0.99, "p95_latency_ms": 5}
    assert any("regresiona" in f for f in gate.evaluate(new, PARAMS["gate"], base))


def test_psi_low_for_same_distribution_high_for_shift():
    rng = np.random.default_rng(0)
    a, b = rng.normal(0, 1, 5000), rng.normal(0, 1, 5000)
    assert drift.psi(a, b) < 0.1
    assert drift.psi(a, rng.normal(1.5, 1, 5000)) > 0.25


def test_drift_report_flags_simulated_drift():
    ref = data.add_features(data.make_synthetic(4000, seed=1))[data.FEATURES]
    same = data.add_features(data.make_synthetic(4000, seed=2))[data.FEATURES]
    shifted = data.add_features(data.make_synthetic(4000, seed=3, drift=0.8))[data.FEATURES]
    assert drift.drift_report(ref, same, PARAMS["drift"])["overall"] == "ok"
    assert drift.drift_report(ref, shifted, PARAMS["drift"])["overall"] == "alert"
