"""Deteccion de data drift (PSI + KS) entre datos de referencia y trafico actual."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp

from mlsec import data
from mlsec.train import load_params


def psi(reference: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index con cortes por cuantiles de la referencia."""
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        return 0.0
    edges[0], edges[-1] = -np.inf, np.inf
    ref_pct = np.histogram(reference, edges)[0] / len(reference)
    cur_pct = np.histogram(current, edges)[0] / len(current)
    ref_pct, cur_pct = np.clip(ref_pct, 1e-6, None), np.clip(cur_pct, 1e-6, None)
    return float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))


def drift_report(reference: pd.DataFrame, current: pd.DataFrame, cfg: dict) -> dict:
    features = {}
    for col in data.FEATURES:
        p = psi(reference[col].to_numpy(), current[col].to_numpy())
        ks = ks_2samp(reference[col], current[col])
        status = "alert" if p >= cfg["psi_alert"] else "warn" if p >= cfg["psi_warn"] else "ok"
        features[col] = {"psi": round(p, 4), "ks_pvalue": float(ks.pvalue), "status": status}
    statuses = [f["status"] for f in features.values()]
    overall = "alert" if "alert" in statuses else "warn" if "warn" in statuses else "ok"
    return {"overall": overall, "features": features}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", default="data/reference.csv")
    ap.add_argument("--current", help="CSV con trafico reciente")
    ap.add_argument("--simulate", type=float, default=None,
                    help="genera trafico con drift de esta magnitud (p. ej. 0.6)")
    ap.add_argument("--out", default="metrics/drift.json")
    args = ap.parse_args()

    ref = pd.read_csv(args.reference)
    if args.simulate is not None:
        cur = data.add_features(data.make_synthetic(5000, 0.2, seed=7, drift=args.simulate))[data.FEATURES]
    elif args.current:
        cur = pd.read_csv(args.current)
    else:
        ap.error("indica --current o --simulate")

    report = drift_report(ref, cur, load_params()["drift"])
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    for col, f in report["features"].items():
        print(f"  {col:18s} PSI={f['psi']:.3f}  [{f['status']}]")
    print(f"DRIFT: {report['overall'].upper()}")
    return 1 if report["overall"] == "alert" else 0


if __name__ == "__main__":
    sys.exit(main())
