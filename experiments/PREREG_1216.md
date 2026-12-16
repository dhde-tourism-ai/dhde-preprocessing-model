# Pre-registration: daily-forecast model candidates (2026-12-16)

Written and committed BEFORE any candidate is run. Baseline numbers below are
the current models' backtest on this exact data (26 weekly origins, WAPE),
reproduced on 2026-12-16 with `scripts/build_forecast.py`.

| node | baseline | lightgbm | regression |
|---|---|---|---|
| awara_onsen | 0.196 | 0.056 | 0.026 |
| fukui_station | 0.188 | 0.146 | 0.155 |
| katsuyama | 0.666 | 0.222 | 0.127 |
| rainbow_line | 0.557 | 0.419 | 0.441 |
| tojinbo | 0.417 | 0.297 | 0.287 |

## Rules (same for every candidate)

- Same rolling-origin backtest and WAPE as `forecast.backtest` / `forecast.score`;
  no future data; candidate added to `MODELS`, existing models untouched.
- A candidate is adopted at a node only if its WAPE is at least 0.01 (1 point,
  absolute) below the best existing model's WAPE at that node, in the same run.
  Selection is per node, so a node where it does not win keeps its model.
- A gain of less than 0.01, or a win at one node only by a margin inside the
  spread of the existing models, is reported as "no evidence", not as a win.
- All runs are reported, including losses. Nothing here is a claim until
  the full backtest is rerun on a later period (data keeps growing daily).

## Candidates, in order

1. H10: state space model (statsmodels UnobservedComponents, log1p target,
   local level + weekly harmonics + calendar/annual-Fourier regressors, plus
   week-ahead bookings at Katsuyama and Awara Onsen).
2. H3: quantile LightGBM (compare range coverage, not only WAPE).
3. H1: added features (past weather forecasts, neighbour-node lags).

Predictions (before seeing results): H10 will not beat Ridge at awara_onsen
(0.026) or katsuyama (0.127); it may beat LightGBM at fukui_station or
rainbow_line by under 1 point. Expected: no adoption at most nodes.

---

# Addendum A (2026-12-16, written before running): H10 result, input extensions, RL stacker

## H10 result (already seen, run before this addendum)
ssm vs best existing WAPE: fukui_station 0.126 vs 0.146 (gain 0.020, passes the 1-point rule),
awara_onsen 0.032 vs 0.026, katsuyama 0.172 vs 0.127, rainbow_line 0.442 vs 0.419, tojinbo 0.313 vs 0.287.

## Multiple-comparison note and one extra check
Addendum A runs 5 more input-extension candidates and 4 RL / ensemble candidates, i.e. dozens of
(node, candidate) comparisons on one 26-week window. Some "ADOPT" labels will appear by chance.
So every ADOPT verdict is also reported with a **half-split check**: the gain must be >= 0.01 in BOTH
halves of the backtest origins (first 13 / last 13). ADOPT without it is labelled "one half only".
Nothing becomes a claim until rerun on later data.

## A1. Input extensions (scripts/exp_inputs.py)
Candidates added to `MODELS`: `lgb_cross`, `lgb_wx`, `ridge_cross`, `ridge_wx`, `ssm_wx`.
- `cross`: other Fukui nodes' lag-7 deviation from their own 28-day level (mean over the other nodes); known >= 7 days ahead.
- `wx`: Open-Meteo *archived forecasts* (historical-forecast API, daily tmax/tmin/precip/snow/wind/sunshine
  at each site's coordinates), plus `cross`. Caveat: the archive holds forecasts of lead about 0-1 days,
  not 7 days, so wx results are an upper bound on what a 7-day-ahead forecast input would give. JMA actual
  weather is NOT used (that would leak).
- Ridge candidates fill missing week-ahead bookings with 0 plus a missing flag (instead of the existing
  two-fit fallback), so they differ from `regression` in that detail too.

Predictions: (a) `wx` helps rainbow_line by >= 0.01 (about 50%); helps tojinbo (30%); others no.
(b) `cross` alone helps no node by >= 0.01 (75%). (c) `ssm_wx` beats `ssm` at >= 2 nodes (50%).

## A2. RL stacker (scripts/exp_rl.py), run on saved backtest rows
Base set fixed in advance: lightgbm, regression, ssm (not the A1 candidates, to avoid chasing).
Per (node, day) a policy outputs softmax weights over the base models; prediction = weighted mean.
Policy = small MLP trained by REINFORCE (reward = -|pred - actual| / node mean actual), expanding window:
trained on origins < k, evaluated on origin k, k = 9..26. Context: node one-hot, dow, is_day_off, horizon,
each base model's trailing WAPE at that node over origins < k. Controls, same origins and same rule:
`best_online` (pick the lowest trailing-WAPE model), `mean3` (equal-weight mean of the three),
`invwape` (weights proportional to 1 / trailing WAPE). RL counts as useful only if it beats
BOTH `mean3` and `best_online` by >= 0.01 at a node; otherwise "RL adds nothing over the controls".
Honest framing: the reward is differentiable in the weights, so supervised stacking would also work; RL
is used because it was requested, and the controls decide whether it earns its place.

Predictions: `mean3` beats the best single model at >= 2 nodes by >= 0.01 (60%); RL does not beat `mean3`
by >= 0.01 at any node (80%).

---

# Addendum B (2026-12-16, written before the data is downloaded): weather at the real 7-day lead

Addendum A's weather results used Open-Meteo's historical-forecast API, which stitches the first hours of
each model run (the docs say it "closely tracks actual conditions"), so it is near-analysis, not a 7-day-ahead
forecast. Its gains (rainbow_line 0.419 -> 0.304, tojinbo 0.287 -> 0.229) are an upper bound.

B repeats the weather candidates with `*_previous_day7` variables from the Previous Runs API
(value predicted 168 h before the valid time), aggregated hourly -> daily by
`scripts/fetch_openmeteo_day7.py` (tmax, tmin, precip sum, snowfall sum, wind max, and the daily sum of
shortwave radiation in place of sunshine). Candidates: `lgb_wx`, `ridge_wx`, `ssm_wx`, run by
`scripts/exp_inputs.py --wx-dir ... --tag _day7 --only lgb_wx,ridge_wx,ssm_wx`.
Same rule as Addendum A: gain >= 0.01 over the best existing model at the node, reported with the half-split.
The best existing model is the same as before (baseline / lightgbm / regression, no weather).

Predictions: (a) the gain at rainbow_line shrinks: best weather candidate WAPE stays below 0.419 but above 0.33 (60%);
(b) tojinbo's gain falls below 0.02 (60%); (c) at least one of the two outdoor sites keeps an ADOPT with both
halves (60%); (d) awara_onsen and katsuyama still show no gain (85%).
If the API leaves many days empty at day-7 lead, the missing share is reported and missing values are
filled with the training mean (zero after standardising); results are then labelled by that share.
