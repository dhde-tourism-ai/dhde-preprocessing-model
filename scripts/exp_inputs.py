#!/usr/bin/env python3
"""
Experiments A1 (experiments/PREREG_1216.md, Addendum A): extra inputs for the
existing 7-day backtest. Adds candidates to forecast.MODELS in this process only,
saves every backtest row to output/exp_bt_rows.csv (the RL stacker reads it).

    cross  other Fukui nodes' lag-7 deviation from their own 28-day level
    wx     Open-Meteo archived forecasts (see PREREG), plus cross

Usage:
    python scripts/exp_inputs.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from statsmodels.tsa.statespace.structural import UnobservedComponents

import exp_ssm
from dhde_preprocessing import forecast as fc

WX_DIR = Path.home() / "work" / "dhde-data" / "openmeteo_hf"  # overridden by --wx-dir
WX_RAW = {"temperature_2m_max": "wx_tmax", "temperature_2m_min": "wx_tmin", "precipitation_sum": "wx_prcp",
          "snowfall_sum": "wx_snow", "wind_speed_10m_max": "wx_wind", "sunshine_duration": "wx_sun"}
WX = list(WX_RAW.values())
CROSS = ["cross_dev7"]
EXISTING = ["baseline", "lightgbm", "regression"]


def add_inputs(feats: pd.DataFrame) -> pd.DataFrame:
    feats = feats.copy()
    dev = (feats["lag7"] - feats["roll28"]).where(feats["lag7"].notna() & feats["roll28"].notna())
    wide = dev.groupby([feats["date"], feats["node_key"]]).first().unstack("node_key")
    total, n = wide.sum(axis=1), wide.notna().sum(axis=1)
    cross = (wide.rsub(total, axis=0)).div((n.to_numpy()[:, None] - wide.notna().astype(int)).replace(0, np.nan))
    feats = feats.merge(cross.stack().rename("cross_dev7").reset_index(), on=["date", "node_key"], how="left")
    frames = []
    for node_key in feats["node_key"].unique():
        d = pd.DataFrame(json.loads((WX_DIR / f"{node_key}.json").read_text())["daily"])
        d = d.rename(columns=WX_RAW).rename(columns={"time": "date"})
        d["date"] = pd.to_datetime(d["date"])
        d["node_key"] = node_key
        frames.append(d)
    return feats.merge(pd.concat(frames), on=["date", "node_key"], how="left")


def _scale(train: pd.DataFrame, df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    mu, sd = train[cols].mean(), train[cols].std().replace(0, 1).fillna(1)
    return ((df[cols] - mu) / sd).fillna(0.0)


def lgb_model(extra: list[str]):
    def fit_predict(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
        def X(df):
            out = df[fc.FEATURES + extra].copy()
            out["node"] = df["node_key"].astype(pd.CategoricalDtype(sorted(fc.TARGETS)))
            return out
        m = lgb.LGBMRegressor(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=20,
                              subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=0, verbose=-1)
        m.fit(X(train), np.log1p(train["y"]))
        return np.expm1(m.predict(X(test)))
    return fit_predict


def ridge_model(extra: list[str]):
    def fit_predict(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
        out = pd.Series(np.nan, index=test.index)
        for node_key, te in test.groupby("node_key"):
            tr = train[train["node_key"] == node_key]
            ahead = list(fc.KNOWN_AHEAD.get(node_key, {}))

            def X(df, tr=tr, ahead=ahead):
                x = fc._regression_matrix(df, [])
                for col in ahead:
                    b = df[col]
                    x[col], x[f"{col}_missing"], x[f"{col}_is_zero"] = b.fillna(0), b.isna().astype(float), (b == 0).astype(float)
                return pd.concat([x, _scale(tr, df, extra)], axis=1)
            xtr = X(tr)
            ok = xtr.notna().all(axis=1)
            m = Ridge(alpha=1.0).fit(xtr[ok], np.log1p(tr.loc[ok, "y"]))
            xte = X(te)
            use = xte.notna().all(axis=1)
            out[te.index[use.to_numpy()]] = np.expm1(m.predict(xte[use]))
        return out.to_numpy()
    return fit_predict


def ssm_wx(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    out = pd.Series(np.nan, index=test.index)
    for node_key, te in test.groupby("node_key"):
        tr = train[train["node_key"] == node_key]
        try:
            out[te.index] = _ssm_node(tr, te, node_key in fc.KNOWN_AHEAD)
        except Exception as e:  # noqa: BLE001
            exp_ssm.FAILURES.append(f"ssm_wx {node_key} {te['date'].min().date()}: {e!r}")
    return out.to_numpy()


def _ssm_node(tr: pd.DataFrame, te: pd.DataFrame, has_booked: bool) -> np.ndarray:
    last_train, last_test = tr["date"].max(), te["date"].max()
    dates = pd.date_range(tr["date"].min(), last_test, name="date")
    both = pd.concat([tr, te]).drop_duplicates("date").set_index("date")
    x = exp_ssm._exog(dates, both["booked_lead7"] if has_booked else None)
    wx = _scale(tr, both.reindex(dates), WX)
    x = pd.concat([x, wx.set_index(dates)], axis=1)
    train_dates = dates[dates <= last_train]
    y = np.log1p(tr.set_index("date")["y"]).reindex(train_dates)
    model = UnobservedComponents(y, level="local level", freq_seasonal=[{"period": 7, "harmonics": 3}],
                                 exog=x.loc[train_dates], mle_regression=True)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = model.fit(disp=False, maxiter=100)
        future = dates[dates > last_train]
        pred = res.get_forecast(steps=len(future), exog=x.loc[future]).predicted_mean
    return pd.Series(np.expm1(pred.to_numpy()), index=future).reindex(te["date"]).to_numpy()


def wape_table(bt: pd.DataFrame) -> pd.DataFrame:
    err = (bt["predicted"] - bt["actual"]).abs()
    g = bt.assign(err=err).groupby(["node_key", "model"])
    return (g["err"].sum() / g["actual"].sum()).unstack("model")


def main() -> None:
    global WX_DIR
    parser = argparse.ArgumentParser()
    parser.add_argument("--weeks", type=int, default=fc.BACKTEST_WEEKS)
    parser.add_argument("--input", default="output/integrated_fukui_train.parquet")
    parser.add_argument("--full", default="output/integrated_fukui.parquet")
    parser.add_argument("--wx-dir", default=str(WX_DIR), help="folder of per-node weather JSON")
    parser.add_argument("--tag", default="", help="suffix for output files, so reruns do not overwrite")
    parser.add_argument("--only", default="", help="comma list of candidates to run (default: all)")
    args = parser.parse_args()
    WX_DIR = Path(args.wx_dir)

    table = pd.read_parquet(args.input)
    full = pd.read_parquet(args.full) if Path(args.full).exists() else None
    feats = add_inputs(fc.feature_table(table, extra_days=fc.HORIZON, full=full))
    candidates = {
        "ssm": exp_ssm.fit_predict_ssm,
        "ssm_wx": ssm_wx,
        "lgb_cross": lgb_model(CROSS),
        "lgb_wx": lgb_model(CROSS + WX),
        "ridge_cross": ridge_model(CROSS),
        "ridge_wx": ridge_model(CROSS + WX),
    }
    if args.only:
        candidates = {k: v for k, v in candidates.items() if k in args.only.split(",")}
    fc.MODELS.update(candidates)
    bt = fc.backtest(feats, weeks=args.weeks)
    bt.to_csv(f"output/exp_bt_rows{args.tag}.csv", index=False)
    scores = fc.score(bt)
    scores.to_csv(f"output/exp_inputs_scores{args.tag}.csv", index=False)

    ok = bt.groupby(["origin", "node_key", "date"])["predicted"].transform(lambda p: p.notna().all())
    bt = bt[ok]
    origins = sorted(bt["origin"].unique())
    half = len(origins) // 2
    parts = {"all": bt, "first": bt[bt["origin"].isin(origins[:half])], "second": bt[bt["origin"].isin(origins[half:])]}
    tables = {k: wape_table(v) for k, v in parts.items()}
    tables = {k: t.reindex(index=tables["all"].index, columns=tables["all"].columns) for k, t in tables.items()}
    print("\nWAPE, all origins:")
    print(tables["all"].round(3).to_string())
    print("\nRange coverage on later days:")
    print(scores.pivot(index="node_key", columns="model", values="coverage_holdout").round(2).to_string())
    print("\nAdoption rule: gain over best existing (baseline/lightgbm/regression) >= 0.01; half-split = both halves")
    cands = [c for c in tables["all"].columns if c not in EXISTING]
    for c in cands:
        print(f"\n{c}:")
        for node in tables["all"].index:
            gains = {k: t.loc[node, EXISTING].min() - t.loc[node, c] for k, t in tables.items()}
            if gains["all"] >= 0.01:
                verdict = "ADOPT (both halves)" if min(gains["first"], gains["second"]) >= 0.01 else "ADOPT (one half only)"
            else:
                verdict = "no evidence"
            print(f"  {node}: best existing {tables['all'].loc[node, EXISTING].min():.3f}, {c} {tables['all'].loc[node, c]:.3f}, "
                  f"gain {gains['all']:+.3f} [first {gains['first']:+.3f}, second {gains['second']:+.3f}] -> {verdict}")
    if exp_ssm.FAILURES:
        print(f"\n{len(exp_ssm.FAILURES)} ssm fit failure(s):")
        for f in exp_ssm.FAILURES[:10]:
            print("  ", f)


if __name__ == "__main__":
    main()
