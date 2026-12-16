## Table 1. WAPE, 26 weekly origins, same days for every model (lower is better)

| node | baseline | lightgbm | regression | ssm | lgb_cross | ridge_cross | lgb_wx | ridge_wx | ssm_wx |
|---|---|---|---|---|---|---|---|---|---|
| awara_onsen | 0.196 | 0.056 | 0.026 | 0.032 | 0.058 | 0.026 | 0.061 | 0.026 | 0.032 |
| fukui_station | 0.188 | 0.146 | 0.155 | 0.126 | 0.148 | 0.153 | 0.157 | 0.153 | 0.120 |
| katsuyama | 0.666 | 0.222 | 0.127 | 0.172 | 0.233 | 0.127 | 0.222 | 0.126 | 0.191 |
| rainbow_line | 0.557 | 0.419 | 0.441 | 0.442 | 0.409 | 0.430 | 0.304 | 0.324 | 0.373 |
| tojinbo | 0.417 | 0.297 | 0.287 | 0.313 | 0.294 | 0.274 | 0.248 | 0.229 | 0.254 |


## Table 2. Candidates vs the best existing model (rule: gain >= 0.01; half-split check)

| node | candidate | best existing | candidate | gain | first half | second half | verdict |
|---|---|---|---|---|---|---|---|
| awara_onsen | ssm | 0.026 | 0.032 | -0.006 | -0.007 | -0.005 | no evidence |
| fukui_station | ssm | 0.146 | 0.126 | +0.020 | +0.025 | +0.014 | ADOPT (both halves) |
| katsuyama | ssm | 0.127 | 0.172 | -0.045 | -0.022 | -0.078 | no evidence |
| rainbow_line | ssm | 0.419 | 0.442 | -0.023 | -0.005 | -0.044 | no evidence |
| tojinbo | ssm | 0.287 | 0.313 | -0.026 | -0.027 | -0.026 | no evidence |
| awara_onsen | lgb_cross | 0.026 | 0.058 | -0.032 | -0.032 | -0.032 | no evidence |
| fukui_station | lgb_cross | 0.146 | 0.148 | -0.002 | +0.007 | -0.013 | no evidence |
| katsuyama | lgb_cross | 0.127 | 0.233 | -0.106 | -0.120 | -0.085 | no evidence |
| rainbow_line | lgb_cross | 0.419 | 0.409 | +0.009 | +0.024 | -0.008 | no evidence |
| tojinbo | lgb_cross | 0.287 | 0.294 | -0.008 | -0.002 | -0.014 | no evidence |
| awara_onsen | ridge_cross | 0.026 | 0.026 | -0.000 | -0.000 | +0.000 | no evidence |
| fukui_station | ridge_cross | 0.146 | 0.153 | -0.007 | -0.014 | -0.001 | no evidence |
| katsuyama | ridge_cross | 0.127 | 0.127 | +0.000 | +0.000 | -0.000 | no evidence |
| rainbow_line | ridge_cross | 0.419 | 0.430 | -0.012 | -0.007 | -0.017 | no evidence |
| tojinbo | ridge_cross | 0.287 | 0.274 | +0.013 | +0.021 | +0.004 | ADOPT (one half only) |
| awara_onsen | lgb_wx | 0.026 | 0.061 | -0.035 | -0.039 | -0.032 | no evidence |
| fukui_station | lgb_wx | 0.146 | 0.157 | -0.011 | -0.004 | -0.020 | no evidence |
| katsuyama | lgb_wx | 0.127 | 0.222 | -0.096 | -0.105 | -0.082 | no evidence |
| rainbow_line | lgb_wx | 0.419 | 0.304 | +0.114 | +0.080 | +0.154 | ADOPT (both halves) |
| tojinbo | lgb_wx | 0.287 | 0.248 | +0.039 | +0.050 | +0.026 | ADOPT (both halves) |
| awara_onsen | ridge_wx | 0.026 | 0.026 | +0.000 | -0.001 | +0.001 | no evidence |
| fukui_station | ridge_wx | 0.146 | 0.153 | -0.008 | -0.008 | -0.007 | no evidence |
| katsuyama | ridge_wx | 0.127 | 0.126 | +0.001 | -0.000 | +0.002 | no evidence |
| rainbow_line | ridge_wx | 0.419 | 0.324 | +0.094 | +0.059 | +0.135 | ADOPT (both halves) |
| tojinbo | ridge_wx | 0.287 | 0.229 | +0.058 | +0.058 | +0.057 | ADOPT (both halves) |
| awara_onsen | ssm_wx | 0.026 | 0.032 | -0.006 | -0.008 | -0.004 | no evidence |
| fukui_station | ssm_wx | 0.146 | 0.120 | +0.025 | +0.036 | +0.013 | ADOPT (both halves) |
| katsuyama | ssm_wx | 0.127 | 0.191 | -0.064 | -0.031 | -0.110 | no evidence |
| rainbow_line | ssm_wx | 0.419 | 0.373 | +0.046 | +0.029 | +0.065 | ADOPT (both halves) |
| tojinbo | ssm_wx | 0.287 | 0.254 | +0.033 | +0.033 | +0.032 | ADOPT (both halves) |


## Table 3. RL stacker vs controls, origins 9-26 (lower is better)

| node | lightgbm | regression | ssm | best_online | mean3 | invwape | rl_mean |
|---|---|---|---|---|---|---|---|
| awara_onsen | 0.057 | 0.026 | 0.031 | 0.026 | 0.031 | 0.028 | 0.027 |
| fukui_station | 0.129 | 0.141 | 0.134 | 0.134 | 0.117 | 0.118 | 0.136 |
| katsuyama | 0.218 | 0.130 | 0.174 | 0.130 | 0.125 | 0.126 | 0.135 |
| rainbow_line | 0.436 | 0.451 | 0.541 | 0.511 | 0.426 | 0.430 | 0.511 |
| tojinbo | 0.302 | 0.308 | 0.353 | 0.321 | 0.296 | 0.298 | 0.321 |

