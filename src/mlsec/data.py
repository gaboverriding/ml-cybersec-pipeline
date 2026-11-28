"""Generacion, validacion y features de datos de flujos de red.

Se usa un dataset sintetico para que el pipeline sea 100% reproducible y no dependa
de descargas. Para usar un dataset real (CIC-IDS2017, UNSW-NB15) basta con sustituir
`load_dataset` por una lectura que devuelva las mismas columnas.
"""
from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

BASE_FEATURES = [
    "duration", "src_bytes", "dst_bytes", "packets_per_s", "syn_flag_ratio",
    "unique_dst_ports", "failed_logins", "payload_entropy", "conn_rate",
]
FEATURES = BASE_FEATURES + ["bytes_ratio"]
LABEL = "label"

# (minimo, maximo) permitido; None = sin limite
RANGES = {
    "duration": (0, None), "src_bytes": (0, None), "dst_bytes": (0, None),
    "packets_per_s": (0, None), "syn_flag_ratio": (0, 1), "unique_dst_ports": (0, 65535),
    "failed_logins": (0, None), "payload_entropy": (0, 8), "conn_rate": (0, None),
}


def make_synthetic(n: int = 20000, attack_ratio: float = 0.2, seed: int = 42,
                   drift: float = 0.0) -> pd.DataFrame:
    """Trafico normal + tres tipos de ataque (dos, portscan, bruteforce).

    `drift` > 0 desplaza la distribucion (simula cambio en el trafico en produccion).
    """
    rng = np.random.default_rng(seed)
    n_att = int(n * attack_ratio)
    df = pd.DataFrame({
        "duration": rng.lognormal(0.5, 1.0, n),
        "src_bytes": rng.lognormal(6.0, 1.5, n),
        "dst_bytes": rng.lognormal(7.0, 1.5, n),
        "packets_per_s": rng.lognormal(2.0, 0.8, n),
        "syn_flag_ratio": rng.beta(2, 8, n),
        "unique_dst_ports": (rng.poisson(3, n) + 1).astype(float),
        "failed_logins": rng.poisson(0.1, n).astype(float),
        "payload_entropy": rng.normal(4.5, 1.0, n),
        "conn_rate": rng.lognormal(1.0, 0.7, n),
    })
    df[LABEL] = 0
    df["attack_type"] = "normal"
    kinds = rng.choice(["dos", "portscan", "bruteforce"], size=n_att, p=[0.4, 0.35, 0.25])
    stealth = rng.random(n_att) < 0.06      # ataques "low and slow": casi indistinguibles
    # trafico legitimo atipico (picos de uso): fuente realista de falsos positivos
    odd = n_att + np.flatnonzero(rng.random(n - n_att) < 0.02)
    df.loc[odd, "packets_per_s"] = rng.lognormal(3.8, 0.8, len(odd))
    df.loc[odd, "conn_rate"] = rng.lognormal(2.5, 0.7, len(odd))
    for i, k in enumerate(kinds):          # las primeras n_att filas son ataques
        if stealth[i]:
            df.loc[i, [LABEL, "attack_type"]] = [1, "stealth"]
            continue
        if k == "dos":
            df.loc[i, ["packets_per_s", "syn_flag_ratio", "src_bytes", "conn_rate"]] = [
                rng.lognormal(4.5, 0.8), rng.beta(8, 2), rng.lognormal(5.0, 1.0),
                rng.lognormal(3.0, 0.7)]
        elif k == "portscan":
            df.loc[i, ["unique_dst_ports", "syn_flag_ratio", "duration", "dst_bytes"]] = [
                float(rng.poisson(40)), rng.beta(6, 3), rng.lognormal(-1.0, 0.8),
                rng.lognormal(3.0, 1.0)]
        else:
            df.loc[i, ["failed_logins", "conn_rate", "payload_entropy"]] = [
                float(rng.poisson(8)), rng.lognormal(2.2, 0.6), rng.normal(5.5, 0.8)]
        df.loc[i, [LABEL, "attack_type"]] = [1, k]
    df[LABEL] = df[LABEL].astype(int)
    df["payload_entropy"] = df["payload_entropy"].clip(0, 8)
    if drift:
        df["packets_per_s"] *= 1 + drift
        df["conn_rate"] *= 1 + drift * 0.5
        df["payload_entropy"] = (df["payload_entropy"] + drift * 0.5).clip(0, 8)
    return df.sample(frac=1.0, random_state=seed).reset_index(drop=True)


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["bytes_ratio"] = out["src_bytes"] / (out["dst_bytes"] + 1.0)
    return out


def validate(df: pd.DataFrame, require_label: bool = True, min_rows: int = 1000,
             attack_ratio_bounds: tuple[float, float] = (0.02, 0.5)) -> list[str]:
    """Pruebas de calidad de datos. Devuelve lista de errores (vacia = datos validos)."""
    errors: list[str] = []
    missing = [c for c in BASE_FEATURES if c not in df.columns]
    if missing:
        return [f"columnas faltantes: {missing}"]
    if require_label and LABEL not in df.columns:
        return [f"falta la columna {LABEL}"]
    if len(df) < min_rows:
        errors.append(f"pocas filas: {len(df)} < {min_rows}")
    nulls = df[BASE_FEATURES].isna().sum()
    for col, cnt in nulls[nulls > 0].items():
        errors.append(f"{col}: {cnt} nulos")
    for col, (lo, hi) in RANGES.items():
        if lo is not None and (df[col] < lo).any():
            errors.append(f"{col}: valores < {lo}")
        if hi is not None and (df[col] > hi).any():
            errors.append(f"{col}: valores > {hi}")
    if require_label:
        if not set(df[LABEL].unique()) <= {0, 1}:
            errors.append("label debe ser 0/1")
        else:
            ratio = float(df[LABEL].mean())
            if not attack_ratio_bounds[0] <= ratio <= attack_ratio_bounds[1]:
                errors.append(f"proporcion de ataques fuera de rango: {ratio:.3f}")
    return errors


def data_hash(df: pd.DataFrame) -> str:
    """Huella del dataset para trazabilidad (linaje datos -> modelo)."""
    return hashlib.sha256(pd.util.hash_pandas_object(df, index=False).values.tobytes()).hexdigest()[:16]
