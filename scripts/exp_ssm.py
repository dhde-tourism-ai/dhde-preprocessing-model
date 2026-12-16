#!/usr/bin/env python3
"""
Experiment H10 (experiments/PREREG_1216.md): a state space model as one more
candidate in the existing 7-day backtest. Does not change forecast.py: it adds
the candidate to forecast.MODELS in this process only.

Per node: UnobservedComponents on log1p(target) = local level + weekly
harmonics + regressors (calendar flags, annual Fourier terms, and for nodes
with week-ahead bookings, those bookings). Missing target days stay missing.

Usage:
    python scripts/exp_ssm.py
    python scripts/exp_ssm.py --weeks 26
"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np
import pandas as pd
from statsmodels.tsa.statespace.structural import UnobservedComponents

from dhde_preprocessing import forecast as fc

CAL_COLS = ["is_day_off", "prev_day_off", "next_day_off", "off_run_len", "is_golden_week", "is_obon", "is_new_year"]
FAILURES: list[str] = []


def _exog(dates: pd.DatetimeIndex, booked: pd.Series | None) -> pd.DataFrame:
    x = fc.calendar(dates)[CAL_COLS].astype(float)
    doy = dates.dayofyear.to_numpy() / 365.25 * 2 * np.pi
    for k in (1, 2):
        x[f"sin{k}"], x[f"cos{k}"] = np.sin(k * doy), np.cos(k * doy)
    if booked is not None:
        b = booked.reindex(dates)
        x["booked"] = b.fillna(0.0).to_numpy()
        x["booked_missing"] = b.isna().astype(float).to_numpy()
    return x


def _fit_predict_node(tr: pd.DataFrame, te: pd.DataFrame, has_booked: bool) -> np.ndarray:
    first, last_train, last_test = tr["date"].min(), tr["date"].max(), te["date"].max()
    all_dates = pd.date_range(first, last_test, name="date")
    booked = None
    if has_booked:
        both = pd.concat([tr, te]).drop_duplicates("date").set_index("date")["booked_lead7"]
        booked = both
    x = _exog(all_dates, booked)
    train_dates = all_dates[all_dates <= last_train]
    y = np.log1p(tr.set_index("date")["y"]).reindex(train_dates)
    model = UnobservedComponents(y, level="local level", freq_seasonal=[{"period": 7, "harmonics": 3}],
                                 exog=x.loc[train_dates], mle_regression=True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = model.fit(disp=False, maxiter=100)
        future = all_dates[all_dates > last_train]
        pred = res.get_forecast(steps=len(future), exog=x.loc[future]).predicted_mean
    pred = pd.Series(np.expm1(pred.to_numpy()), index=future)
    return pred.reindex(te["date"]).to_numpy()


def fit_predict_ssm(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    out = pd.Series(np.nan, index=test.index)
    for node_key, te in test.groupby("node_key"):
        tr = train[train["node_key"] == node_key]
        try:
            out[te.index] = _fit_predict_node(tr, te, node_key in fc.KNOWN_AHEAD)
        except Exception as e:  # noqa: BLE001 - recorded, and the day is dropped from every model's score
            FAILURES.append(f"{node_key} {te['date'].min().date()}: {e!r}")
    return out.to_numpy()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--weeks", type=int, default=fc.BACKTEST_WEEKS)
    parser.add_argument("--input", default="output/integrated_fukui_train.parquet")
    parser.add_argument("--full", default="output/integrated_fukui.parquet")
    parser.add_argument("--out", default="output/exp_h10_scores.csv")
    args = parser.parse_args()

    table = pd.read_parquet(args.input)
    full = pd.read_parquet(args.full) if Path(args.full).exists() else None
    feats = fc.feature_table(table, extra_days=fc.HORIZON, full=full)
    fc.MODELS["ssm"] = fit_predict_ssm
    scores = fc.score(fc.backtest(feats, weeks=args.weeks))
    scores.to_csv(args.out, index=False)

    wape = scores.pivot(index="node_key", columns="model", values="wape")
    print("\nWAPE (lower is better):")
    print(wape.round(3).to_string())
    print("\nRange coverage on later days:")
    print(scores.pivot(index="node_key", columns="model", values="coverage_holdout").round(2).to_string())
    existing = wape.drop(columns="ssm").min(axis=1)
    gain = existing - wape["ssm"]
    print("\nAdoption rule: ssm adopted where gain over the best existing model >= 0.01")
    for node_key in wape.index:
        verdict = "ADOPT" if gain[node_key] >= 0.01 else "no evidence"
        print(f"  {node_key}: best existing {existing[node_key]:.3f}, ssm {wape.loc[node_key, 'ssm']:.3f}, "
              f"gain {gain[node_key]:+.3f} -> {verdict}")
    if FAILURES:
        print(f"\n{len(FAILURES)} fit failure(s); those days are dropped from every model's score:")
        for f in FAILURES[:10]:
            print("  ", f)


if __name__ == "__main__":
    main()
