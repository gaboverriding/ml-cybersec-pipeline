"""Quality gate: el CI falla (exit 1) si el modelo no cumple los umbrales o empeora."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mlsec.train import load_params

QUALITY = ["recall", "precision", "f1", "roc_auc"]


def evaluate(metrics: dict, gate: dict, baseline: dict | None = None) -> list[str]:
    failures = []
    for name in QUALITY:
        floor = gate[f"min_{name}"]
        if metrics[name] < floor:
            failures.append(f"{name}={metrics[name]:.4f} < minimo {floor}")
    if metrics["p95_latency_ms"] > gate["max_p95_latency_ms"]:
        failures.append(f"p95_latency_ms={metrics['p95_latency_ms']:.1f} > {gate['max_p95_latency_ms']}")
    if baseline:
        for name in QUALITY:
            drop = baseline[name] - metrics[name]
            if drop > gate["max_regression"]:
                failures.append(f"{name} regresiona {drop:.4f} vs baseline (max {gate['max_regression']})")
    return failures


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--metrics", default="metrics/metrics.json")
    ap.add_argument("--baseline", default="metrics/baseline.json")
    ap.add_argument("--update-baseline", action="store_true",
                    help="promueve las metricas actuales a baseline (tras aprobar el modelo)")
    args = ap.parse_args()

    metrics = json.loads(Path(args.metrics).read_text(encoding="utf-8"))
    bpath = Path(args.baseline)
    baseline = json.loads(bpath.read_text(encoding="utf-8")) if bpath.exists() else None
    failures = evaluate(metrics, load_params()["gate"], baseline)

    for n in QUALITY + ["p95_latency_ms"]:
        base = f" (baseline {baseline[n]:.4f})" if baseline and n in baseline else ""
        print(f"  {n:16s} {metrics[n]:.4f}{base}")
    if failures:
        print("QUALITY GATE: FALLO")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("QUALITY GATE: OK")
    if args.update_baseline:
        bpath.write_text(json.dumps({k: metrics[k] for k in QUALITY}, indent=2), encoding="utf-8")
        print(f"baseline actualizado: {bpath}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
