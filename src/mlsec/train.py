"""Entrenamiento: datos -> validacion -> modelo -> metricas -> artefactos."""
from __future__ import annotations

import json
import os
import subprocess  # nosec B404
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import yaml
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split

from mlsec import data, tracking


def load_params(path: str = "params.yaml") -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def build_model(cfg: dict, seed: int):
    if cfg["type"] == "random_forest":
        return RandomForestClassifier(
            n_estimators=cfg.get("n_estimators", 200), max_depth=cfg.get("max_depth"),
            class_weight=cfg.get("class_weight"), n_jobs=-1, random_state=seed)
    return HistGradientBoostingClassifier(
        max_iter=cfg.get("max_iter", 200), learning_rate=cfg.get("learning_rate", 0.1),
        max_depth=cfg.get("max_depth"), class_weight=cfg.get("class_weight"), random_state=seed)


def model_version() -> str:
    sha = os.getenv("GITHUB_SHA")
    if not sha:
        try:
            sha = subprocess.check_output(  # nosec B603 B607
                ["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL, text=True
            ).strip()
        except Exception:  # noqa: BLE001
            sha = "local"
    return f"{sha[:8]}-{datetime.now(timezone.utc):%Y%m%d%H%M}"


def p95_latency_ms(model, X, n: int = 200) -> float:
    times = []
    for i in range(min(n, len(X))):
        row = X.iloc[[i]]
        t0 = time.perf_counter()
        model.predict_proba(row)
        times.append((time.perf_counter() - t0) * 1000)
    return float(np.percentile(times, 95))


def run(params: dict, out_dir: str = "models", metrics_path: str = "metrics/metrics.json",
        reference_path: str = "data/reference.csv", log_to_mlflow: bool = True) -> dict:
    d, m = params["data"], params["model"]
    df = data.make_synthetic(d["n_samples"], d["attack_ratio"], d["seed"])
    errors = data.validate(df)
    if errors:
        raise ValueError(f"Datos invalidos: {errors}")

    X = data.add_features(df)[data.FEATURES]
    y = df[data.LABEL]
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=d["test_size"], stratify=y, random_state=d["seed"])

    model = build_model(m, d["seed"]).fit(X_tr, y_tr)
    threshold = m["decision_threshold"]
    proba = model.predict_proba(X_te)[:, 1]
    pred = (proba >= threshold).astype(int)

    version = model_version()
    metrics = {
        "recall": float(recall_score(y_te, pred)),
        "precision": float(precision_score(y_te, pred)),
        "f1": float(f1_score(y_te, pred)),
        "roc_auc": float(roc_auc_score(y_te, proba)),
        "p95_latency_ms": p95_latency_ms(model, X_te),
        "n_train": int(len(X_tr)), "n_test": int(len(X_te)),
        "threshold": threshold, "model_type": m["type"],
        "model_version": version, "data_hash": data.data_hash(df),
    }

    Path(out_dir).mkdir(parents=True, exist_ok=True)
    Path(metrics_path).parent.mkdir(parents=True, exist_ok=True)
    Path(reference_path).parent.mkdir(parents=True, exist_ok=True)
    model_path = str(Path(out_dir) / "model.joblib")
    joblib.dump({"model": model, "features": data.FEATURES, "threshold": threshold,
                 "version": version, "metrics": {k: metrics[k] for k in ("recall", "precision", "f1", "roc_auc")}},
                model_path)
    X_tr.sample(n=min(5000, len(X_tr)), random_state=d["seed"]).to_csv(reference_path, index=False)
    Path(metrics_path).write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    if log_to_mlflow:
        metrics["mlflow_run_id"] = tracking.log_run(params, metrics, model_path, register=True)
        Path(metrics_path).write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


if __name__ == "__main__":
    result = run(load_params())
    print(json.dumps(result, indent=2))
    sys.exit(0)
