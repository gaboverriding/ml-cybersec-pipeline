"""Pruebas de datos: calidad, esquema y reproducibilidad."""
from mlsec import data


def test_synthetic_is_valid_and_reproducible():
    a = data.make_synthetic(2000, 0.2, seed=1)
    b = data.make_synthetic(2000, 0.2, seed=1)
    assert data.validate(a) == []
    assert data.data_hash(a) == data.data_hash(b)
    assert abs(a[data.LABEL].mean() - 0.2) < 0.01


def test_validation_detects_nulls():
    df = data.make_synthetic(2000)
    df.loc[0, "duration"] = None
    assert any("nulos" in e for e in data.validate(df))


def test_validation_detects_out_of_range():
    df = data.make_synthetic(2000)
    df.loc[0, "syn_flag_ratio"] = 1.5
    df.loc[1, "src_bytes"] = -1
    errors = data.validate(df)
    assert any("syn_flag_ratio" in e for e in errors)
    assert any("src_bytes" in e for e in errors)


def test_validation_detects_bad_labels_and_missing_columns():
    df = data.make_synthetic(2000)
    df.loc[0, data.LABEL] = 3
    assert any("0/1" in e for e in data.validate(df))
    assert any("faltantes" in e for e in data.validate(df.drop(columns=["duration"])))


def test_validation_detects_extreme_imbalance():
    df = data.make_synthetic(2000, attack_ratio=0.005)
    assert any("proporcion" in e for e in data.validate(df))


def test_feature_engineering_has_no_nan():
    X = data.add_features(data.make_synthetic(1000))[data.FEATURES]
    assert not X.isna().any().any()
