"""API de inferencia (FastAPI) con metricas Prometheus y log de auditoria."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
import uuid

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel, Field

from mlsec import data

audit_log = logging.getLogger("audit")
if not audit_log.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(message)s"))
    audit_log.addHandler(_h)
    audit_log.setLevel(logging.INFO)


class Flow(BaseModel):
    duration: float = Field(ge=0)
    src_bytes: float = Field(ge=0)
    dst_bytes: float = Field(ge=0)
    packets_per_s: float = Field(ge=0)
    syn_flag_ratio: float = Field(ge=0, le=1)
    unique_dst_ports: float = Field(ge=0, le=65535)
    failed_logins: float = Field(ge=0)
    payload_entropy: float = Field(ge=0, le=8)
    conn_rate: float = Field(ge=0)


def create_app(model_path: str | None = None) -> FastAPI:
    model_path = model_path or os.getenv("MODEL_PATH", "models/model.joblib")
    bundle = joblib.load(model_path) if os.path.exists(model_path) else None
    registry = CollectorRegistry()  # registro propio: evita duplicados en tests
    requests = Counter("mlsec_requests_total", "Peticiones", ["endpoint", "status"], registry=registry)
    preds = Counter("mlsec_predictions_total", "Predicciones por clase", ["label"], registry=registry)
    latency = Histogram("mlsec_predict_latency_seconds", "Latencia de /predict",
                        buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1), registry=registry)
    info = Gauge("mlsec_model_info", "Version del modelo cargado", ["version"], registry=registry)
    if bundle:
        info.labels(version=bundle["version"]).set(1)

    app = FastAPI(title="Intrusion Detection API", version="0.1.0")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        if bundle is None:
            raise HTTPException(503, "modelo no cargado")
        return {"status": "ready", "model_version": bundle["version"]}

    @app.post("/predict")
    def predict(flow: Flow):
        if bundle is None:
            requests.labels("predict", "503").inc()
            raise HTTPException(503, "modelo no cargado")
        t0 = time.perf_counter()
        row = data.add_features(pd.DataFrame([flow.model_dump()]))[bundle["features"]]
        score = float(bundle["model"].predict_proba(row)[0, 1])
        label = int(score >= bundle["threshold"])
        elapsed = time.perf_counter() - t0
        latency.observe(elapsed)
        preds.labels("attack" if label else "normal").inc()
        requests.labels("predict", "200").inc()
        request_id = str(uuid.uuid4())
        # Auditoria: se registra un hash de la entrada, NO los datos crudos (privacidad)
        audit_log.info(json.dumps({
            "ts": time.time(), "request_id": request_id, "model_version": bundle["version"],
            "input_sha256": hashlib.sha256(flow.model_dump_json().encode()).hexdigest(),
            "score": round(score, 4), "label": label, "latency_ms": round(elapsed * 1000, 2)}))
        return {"request_id": request_id, "label": label, "score": score,
                "model_version": bundle["version"]}

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
