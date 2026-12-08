"""Data stage: raw CSVs -> cleaned parquet, dataset summary, episodes, repro.json."""

from __future__ import annotations

import json
import platform
from importlib import metadata
from pathlib import Path

import pandas as pd

from airq.config import config_hash
from airq.data.clean import clean
from airq.data.episodes import label_all
from airq.data.load import load_raw
from airq.data.splits import assign_split, split_bounds
from airq.env import resolve_paths
from airq.features.build import FeatureConfig, build_features

PACKAGES = ["pandas", "numpy", "pyarrow", "scipy", "scikit-learn", "lightgbm", "paho-mqtt"]


def _find_csv_dir(raw: Path) -> Path:
    hits = sorted((raw / "beijing").rglob("PRSA_Data_*.csv"))
    if not hits:
        raise FileNotFoundError("Raw CSVs not found; run `python -m scripts.download_data` first.")
    return hits[0].parent


def _pkg_versions() -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for name in PACKAGES:
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            out[name] = None
    return out


def dataset_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Per-station and overall summary (Table 1 source)."""

    def row(name: str, g: pd.DataFrame) -> dict:
        obs = g["pm25_raw"].dropna()
        return {
            "station": name,
            "rows": len(g),
            "ts_min": g["ts"].min(),
            "ts_max": g["ts"].max(),
            "pm25_missing_pct": round(100 * g["pm25_raw"].isna().mean(), 3),
            "pm25_mean": round(obs.mean(), 2),
            "pm25_median": round(obs.median(), 2),
            "pm25_p95": round(obs.quantile(0.95), 2),
        }

    rows = [row(s, g) for s, g in df.groupby("station", sort=True)]
    rows.append(row("ALL", df))
    return pd.DataFrame(rows)


# the 12 columns of the Beijing files and what each one is (shown on the slides)
COLUMNS = [
    ("pm25", "µg/m³", "target", "PM2.5 (fine particles): what we forecast"),
    ("pm10", "µg/m³", "input", "PM10 (coarse particles); only the value at <= t"),
    ("so2", "µg/m³", "input", "sulfur dioxide"),
    ("no2", "µg/m³", "input", "nitrogen dioxide"),
    ("co", "µg/m³", "input", "carbon monoxide"),
    ("o3", "µg/m³", "input", "ozone"),
    ("temp", "°C", "input", "air temperature"),
    ("pres", "hPa", "input", "air pressure"),
    ("dewp", "°C", "input", "dew point (humidity)"),
    ("rain", "mm", "input", "rain"),
    ("wspm", "m/s", "input", "wind speed"),
    ("wd", "16 points", "input", "wind direction (encoded as sin and cos)"),
]


def dataset_columns(df: pd.DataFrame) -> pd.DataFrame:
    """One row per measured column: unit, role, share missing before any filling."""
    rows = []
    for var, unit, role, meaning in COLUMNS:
        if var == "wd":  # the text column is dropped by clean(); only its filled sin/cos remain
            pct = None
        else:
            missing = df["pm25_raw"].isna() if var == "pm25" else df[f"{var}_missing"]
            pct = round(100 * float(missing.mean()), 3)
        rows.append(
            {"variable": var, "unit": unit, "role": role, "meaning": meaning, "missing_pct": pct}
        )
    return pd.DataFrame(rows)


def feature_groups(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """How many model inputs each feature group has (the 11-neighbor model, the one in the demo)."""
    k = max(cfg["forecast"]["neighbor_k"])
    sub = df[["station", "ts", "pm25", "pm10", "so2", "no2", "co", "o3", "temp", "pres", "dewp",
              "rain", "wspm", "wd_sin", "wd_cos"]
             + [c for c in df.columns if c.endswith("_missing")]]  # fmt: skip
    sub = sub[sub["station"].isin(sorted(df["station"].unique())[: k + 1])]
    _, meta = build_features(sub, FeatureConfig.from_cfg(cfg, k=k))
    rows = [{"group": g, "n_features": len(cols)} for g, cols in meta.groups.items()]
    rows.append({"group": "total", "n_features": len(meta.feature_names)})
    return pd.DataFrame(rows)


def split_summary(df: pd.DataFrame) -> pd.DataFrame:
    """How much data each part of the chronological split holds (station-hours)."""
    rows = []
    for part in ("train", "val", "test"):
        g = df[df["split"] == part]
        rows.append(
            {
                "split": part,
                "start": g["ts"].min(),
                "end": g["ts"].max(),
                "rows": len(g),
                "share_pct": round(100 * len(g) / len(df), 1),
                "pm25_observed": int(g["pm25_raw"].notna().sum()),
            }
        )
    return pd.DataFrame(rows)


def physical_consistency(df_train: pd.DataFrame) -> pd.DataFrame:
    """Share of rows with observed PM2.5 > PM10 on train (sets the edge rule tolerance, 8.3)."""
    both = df_train.dropna(subset=["pm25_raw", "pm10"]).copy()
    both = both[~both["pm10_missing"]]
    both["excess"] = both["pm25_raw"] - both["pm10"]
    rows = []
    for name, g in [*both.groupby("station", sort=True), ("ALL", both)]:
        rows.append(
            {
                "station": name,
                "n_pairs": len(g),
                "pct_pm25_gt_pm10": round(100 * (g["excess"] > 0).mean(), 4),
                "excess_p99": round(g["excess"].quantile(0.99), 2),
                "excess_p999": round(g["excess"].quantile(0.999), 2),
                "excess_max": round(g["excess"].max(), 2),
            }
        )
    return pd.DataFrame(rows)


def run(cfg: dict, quick: bool = False, force: bool = False) -> dict:
    paths = resolve_paths(cfg["paths"])
    tables = paths["reports"] / "tables"
    metrics = paths["reports"] / "metrics"
    for d in (tables, metrics, paths["processed"], paths["interim"]):
        d.mkdir(parents=True, exist_ok=True)

    raw = load_raw(_find_csv_dir(paths["raw"]))
    stations = cfg["colab"]["quick"]["stations"] if quick else cfg["data"]["stations"]
    raw = raw[raw["station"].isin(stations)]

    start, end = cfg["split"]["train"][0], cfg["split"]["test"][1]
    df = clean(raw, start, end, cfg["data"]["ffill_limit"])
    df["split"] = assign_split(df["ts"], cfg).to_numpy()
    df.to_parquet(paths["processed"] / "clean.parquet", index=False)

    dataset_summary(df).to_csv(tables / "dataset_summary.csv", index=False)
    dataset_columns(df).to_csv(tables / "dataset_columns.csv", index=False)
    split_summary(df).to_csv(tables / "split_summary.csv", index=False)
    if not quick:
        feature_groups(df, cfg).to_csv(tables / "feature_groups.csv", index=False)
    train = df[df["split"] == "train"]
    physical_consistency(train).to_csv(tables / "physical_consistency.csv", index=False)

    train_stats = {
        "pm25_p95_train": float(train["pm25_raw"].quantile(cfg["forecast"]["extreme_quantile"])),
        "pm25_mean_train": float(train["pm25_raw"].mean()),
    }
    (metrics / "train_stats.json").write_text(json.dumps(train_stats, indent=2), encoding="utf-8")

    wide = df.pivot(index="ts", columns="station", values="pm25_raw")
    episodes = label_all(wide, cfg)
    for split in ("train", "val", "test"):
        episodes[episodes["split"] == split].drop(columns="split").to_csv(
            tables / f"episodes_{split}.csv", index=False
        )

    download_json = paths["raw"] / "beijing" / "download.json"
    sha = json.loads(download_json.read_text())["sha256"] if download_json.exists() else None
    repro = {
        "dataset_zip_sha256": sha,
        "config_hash": config_hash(cfg),
        "python": platform.python_version(),
        "packages": _pkg_versions(),
        "quick": quick,
        "rows": int(len(df)),
        "split_bounds": {k: [str(a), str(b)] for k, (a, b) in split_bounds(cfg).items()},
    }
    (paths["reports"] / "repro.json").write_text(json.dumps(repro, indent=2), encoding="utf-8")
    return {"rows": len(df), "episodes": episodes.groupby(["type", "split"]).size().to_dict()}
