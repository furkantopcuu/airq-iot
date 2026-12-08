"""The two tables behind the dataset and model slides (dataset_columns, feature_groups)."""

import numpy as np
import pandas as pd

from airq.data.clean import WIND_DEG, clean
from airq.data.load import VALUE_COLS
from airq.pipelines.data import COLUMNS, dataset_columns, feature_groups, split_summary

START, N = "2016-03-01 00:00", 300
CFG = {
    "forecast": {
        "horizons": [1, 6, 24],
        "pm25_lags": [0, 1, 24],
        "copoll_lags": [0, 1],
        "rolling_windows": [3, 24],
        "neighbor_k": [0, 2],
    }
}


def frame() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    ts = pd.date_range(START, periods=N, freq="h")
    parts = []
    for s in ("A", "B", "C"):
        d = pd.DataFrame({"station": s, "ts": ts})
        for c in VALUE_COLS:
            d[c] = rng.normal(50, 5, N)
        d["wd"] = rng.choice(list(WIND_DEG), N)
        d.loc[d.index[10:20], "co"] = np.nan  # a known gap: 10 of 300 = 3.333 %
        parts.append(d)
    end = str(ts[-1])
    return clean(pd.concat(parts, ignore_index=True), START, end, ffill_limit=3)


def test_dataset_columns_lists_every_measured_column_with_its_gap_share():
    t = dataset_columns(frame())
    assert list(t["variable"]) == [c[0] for c in COLUMNS]
    assert t.loc[t.variable == "pm25", "role"].item() == "target"
    assert t.loc[t.variable == "co", "missing_pct"].item() == 3.333
    assert t.loc[t.variable == "temp", "missing_pct"].item() == 0.0
    assert np.isnan(t.loc[t.variable == "wd", "missing_pct"].item())  # only sin/cos survive clean()


def test_feature_groups_add_up_to_the_total():
    t = feature_groups(frame(), CFG)
    total = t.loc[t.group == "total", "n_features"].item()
    assert total == t.loc[t.group != "total", "n_features"].sum()
    assert t.loc[t.group == "pm25_lags", "n_features"].item() == 3
    assert t.loc[t.group == "neighbors", "n_features"].item() > 0


def test_split_summary_counts_station_hours_and_observed_targets():
    df = frame()
    df["split"] = np.where(
        df["ts"] < pd.Timestamp(START) + pd.Timedelta(hours=200), "train", "test"
    )
    t = split_summary(df).set_index("split")
    assert t.loc["train", "rows"] == 600 and t.loc["test", "rows"] == 300
    assert t.loc["val", "rows"] == 0
    assert t.loc["train", "share_pct"] == 66.7
    assert t.loc["train", "pm25_observed"] == 600  # the synthetic gap is in CO, not in PM2.5
