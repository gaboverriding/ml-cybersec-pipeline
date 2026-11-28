"""Registro de experimentos con MLflow (opcional: si no esta instalado, se omite)."""
from __future__ import annotations

import inspect
import os

try:
    import mlflow
    import mlflow.sklearn
except ImportError:  # pragma: no cover
    mlflow = None


# Tipos que skops (formato de serializacion de MLflow 3.x) marca como "no confiables".
# Es seguro confiar en ellos aqui: el modelo lo entrena este mismo pipeline, no viene de fuera.
TRUSTED_TYPES = ["sklearn.ensemble._hist_gradient_boosting.predictor.TreePredictor"]


def _flatten(d: dict, prefix: str = "") -> dict:
    flat = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            flat.update(_flatten(v, key + "."))
        else:
            flat[key] = v
    return flat


def log_run(params: dict, metrics: dict, model_path: str, register: bool = False) -> str | None:
    if mlflow is None:
        print("[tracking] mlflow no instalado: se omite el registro")
        return None
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    mlflow.set_experiment(params["mlflow"]["experiment"])
    with mlflow.start_run() as run:
        mlflow.log_params(_flatten({k: v for k, v in params.items() if k != "gate"}))
        mlflow.log_metrics({k: v for k, v in metrics.items() if isinstance(v, (int, float))})
        mlflow.set_tags({"model_version": metrics["model_version"], "data_hash": metrics["data_hash"],
                         "git_sha": os.getenv("GITHUB_SHA", "local")})
        mlflow.log_artifact(model_path)
        if register:  # Model Registry: se registra el modelo sklearn como "logged model"
            try:
                import joblib
                sk_model = joblib.load(model_path)["model"]
                accepted = inspect.signature(mlflow.sklearn.log_model).parameters
                kwargs = {"registered_model_name": params["mlflow"]["model_name"]}
                kwargs["name" if "name" in accepted else "artifact_path"] = "model"
                if "skops_trusted_types" in accepted:
                    kwargs["skops_trusted_types"] = TRUSTED_TYPES
                mlflow.sklearn.log_model(sk_model, **kwargs)
            except Exception as exc:  # noqa: BLE001
                print(f"[tracking] no se pudo registrar el modelo: {exc}")
        return run.info.run_id
