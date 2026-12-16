#!/usr/bin/env python3
"""
Experiment A2 (experiments/PREREG_1216.md, Addendum A): an RL stacker over
saved backtest predictions, with controls.

Reads output/exp_bt_rows.csv (written by scripts/exp_inputs.py). Base models are
fixed in advance: lightgbm, regression, ssm. Per (node, day) a small MLP policy
gives softmax weights over them; trained with REINFORCE (sampled model, reward
= -|pred - actual| / node mean) on origins < k, evaluated on origin k, k = 9..26.
Controls: best_online, mean3, invwape.

Usage:
    python scripts/exp_rl.py
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np
import pandas as pd
import torch
from torch import nn

from dhde_preprocessing import forecast as fc

BASE = ["lightgbm", "regression", "ssm"]
FIRST_EVAL = 8  # 0-based index of the 9th origin
SEEDS = (0, 1, 2)
EPOCHS, SAMPLES, LR, ENTROPY = 300, 16, 3e-3, 0.01


def load(path: str) -> tuple[pd.DataFrame, list]:
    bt = pd.read_csv(path, parse_dates=["origin", "date"])
    bt = bt[bt["model"].isin(BASE)]
    wide = bt.pivot_table(index=["origin", "node_key", "date"], columns="model", values="predicted", aggfunc="first")
    act = bt.groupby(["origin", "node_key", "date"])["actual"].first()
    df = wide.join(act).dropna().reset_index()
    df["horizon"] = (df["date"] - df["origin"]).dt.days
    return df, sorted(df["origin"].unique())


def trailing_wape(hist: pd.DataFrame) -> pd.DataFrame:
    err = pd.DataFrame({m: (hist[m] - hist["actual"]).abs() for m in BASE})
    num = err.groupby(hist["node_key"]).sum()
    return num.div(hist.groupby("node_key")["actual"].sum(), axis=0).clip(lower=1e-3)


def context(df: pd.DataFrame, tw: pd.DataFrame, nodes: list[str]) -> np.ndarray:
    parts = [pd.get_dummies(df["node_key"].astype(pd.CategoricalDtype(nodes))).to_numpy(float)]
    parts.append(pd.get_dummies(df["date"].dt.dayofweek.astype(pd.CategoricalDtype(range(7)))).to_numpy(float))
    off = fc._days_off(pd.DatetimeIndex(df["date"])).to_numpy(float)
    parts.append(off[:, None])
    parts.append((df["horizon"].to_numpy(float) / 7)[:, None])
    parts.append(np.log(tw.reindex(df["node_key"]).to_numpy()))
    p = np.log1p(df[BASE].clip(lower=0).to_numpy())
    parts.append(p - p.mean(axis=1, keepdims=True))
    return np.concatenate(parts, axis=1).astype(np.float32)


def train_policy(x: np.ndarray, preds: np.ndarray, actual: np.ndarray, scale: np.ndarray, seed: int) -> nn.Module:
    torch.manual_seed(seed)
    net = nn.Sequential(nn.Linear(x.shape[1], 32), nn.ReLU(), nn.Linear(32, 32), nn.ReLU(), nn.Linear(32, len(BASE)))
    opt = torch.optim.Adam(net.parameters(), lr=LR)
    xt = torch.tensor(x)
    reward = -torch.tensor(np.abs(preds - actual[:, None]) / scale[:, None], dtype=torch.float32)  # (n, models)
    for _ in range(EPOCHS):
        logp = torch.log_softmax(net(xt), dim=1)
        probs = logp.exp()
        a = torch.multinomial(probs, SAMPLES, replacement=True)  # (n, SAMPLES)
        r = reward.gather(1, a)
        adv = r - r.mean(dim=1, keepdim=True)
        loss = -(adv.detach() * logp.gather(1, a)).mean() - ENTROPY * (-(probs * logp).sum(1).mean())
        opt.zero_grad()
        loss.backward()
        opt.step()
    return net


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", default="output/exp_bt_rows.csv")
    args = parser.parse_args()
    df, origins = load(args.rows)
    nodes = sorted(df["node_key"].unique())
    out = []
    for k in range(FIRST_EVAL, len(origins)):
        hist, test = df[df["origin"].isin(origins[:k])], df[df["origin"] == origins[k]].copy()
        if test.empty:
            continue
        tw = trailing_wape(hist)
        P = test[BASE].to_numpy()
        pt = P.copy()
        tw_t = tw.reindex(test["node_key"]).to_numpy()
        res = {m: test[m].to_numpy() for m in BASE}
        res["mean3"] = P.mean(axis=1)
        w = 1 / tw_t
        res["invwape"] = (P * w).sum(axis=1) / w.sum(axis=1)
        res["best_online"] = P[np.arange(len(P)), tw_t.argmin(axis=1)]
        x_tr, x_te = context(hist, tw, nodes), context(test, tw, nodes)
        scale = hist.groupby("node_key")["actual"].mean().reindex(hist["node_key"]).to_numpy()
        for seed in SEEDS:
            net = train_policy(x_tr, hist[BASE].to_numpy(), hist["actual"].to_numpy(), scale, seed)
            with torch.no_grad():
                wts = torch.softmax(net(torch.tensor(x_te)), dim=1).numpy()
            res[f"rl_s{seed}"] = (pt * wts).sum(axis=1)
        out.append(pd.DataFrame({"origin": test["origin"].to_numpy(), "node_key": test["node_key"].to_numpy(),
                                 "actual": test["actual"].to_numpy(), **res}))
        print(f"origin {k + 1}/{len(origins)} done", flush=True)
    r = pd.concat(out, ignore_index=True)
    r.to_csv("output/exp_rl_rows.csv", index=False)
    methods = [c for c in r.columns if c not in ("origin", "node_key", "actual")]

    def wape(sub: pd.DataFrame) -> pd.DataFrame:
        err = pd.DataFrame({m: (sub[m] - sub["actual"]).abs() for m in methods})
        return err.groupby(sub["node_key"]).sum().div(sub.groupby("node_key")["actual"].sum(), axis=0)

    w = wape(r)
    w["rl_mean"] = w[[f"rl_s{s}" for s in SEEDS]].mean(axis=1)
    w["rl_min"] = w[[f"rl_s{s}" for s in SEEDS]].min(axis=1)
    w["rl_max"] = w[[f"rl_s{s}" for s in SEEDS]].max(axis=1)
    print(f"\nWAPE on origins {FIRST_EVAL + 1}..{len(origins)} (same days for every method; lower is better):")
    print(w[BASE + ["best_online", "mean3", "invwape", "rl_mean", "rl_min", "rl_max"]].round(3).to_string())
    print("\nRule 1: RL (mean of 3 seeds) beats BOTH mean3 and best_online by >= 0.01")
    print("Rule 2 (reported): best controls vs best single base model, gain >= 0.01")
    for node in w.index:
        c = min(w.loc[node, "mean3"], w.loc[node, "best_online"])
        g_rl = c - w.loc[node, "rl_mean"]
        single = w.loc[node, BASE].min()
        g_ctrl = single - min(w.loc[node, ["mean3", "invwape", "best_online"]])
        print(f"  {node}: RL gain over best control {g_rl:+.3f} -> {'RL USEFUL' if g_rl >= 0.01 else 'RL adds nothing'}; "
              f"best control vs best single {g_ctrl:+.3f} -> {'ensemble helps' if g_ctrl >= 0.01 else 'no evidence'}")


if __name__ == "__main__":
    main()
