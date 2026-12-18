== 卡 7-5 · 策略验收（§10.3） ==
instrument: btc
data: data/history/btc_1h.csv
data_sha256: 2ce44f6d4c2a3a48465dd14b238f8158cb06f3d0d1442cd97697fe3a6d95293f
rows: 35424
first: 2022-12-01T00:00:00+00:00
last: 2026-12-16T00:00:00+00:00
span_days: 1476.00
stop_method: TECHNICAL
atr_multiplier: 2
stop_distance_pct: 0.02
verdict: FAIL
reasons: PROFIT_FACTOR_BELOW_1_5, OOS_DEGRADED
span_days: 1476.00
thresholds_hash: 8f15f23187978a235bc18579f15fed0c8d3e6149704a433594507df77e361660
audit_verdict: PASS

-- 样本内网格（3 点）--
min_reward_risk=1 :: trades=674 win_rate=0.4599 profit_factor=0.9260 expectancy=-0.0080 max_drawdown=0.0816 final_equity=94.5816
min_reward_risk=1.5 :: trades=561 win_rate=0.3850 profit_factor=0.9274 expectancy=-0.0090 max_drawdown=0.0838 final_equity=94.9438
min_reward_risk=2 :: trades=496 win_rate=0.3448 profit_factor=0.9134 expectancy=-0.0115 max_drawdown=0.0967 final_equity=94.2996

chosen: min_reward_risk=1
in_sample: trades=674 win_rate=0.4599 profit_factor=0.9260 expectancy=-0.0080 max_drawdown=0.0816 final_equity=94.5816
out_of_sample: trades=159 win_rate=0.4591 profit_factor=0.9050 expectancy=-0.0106 max_drawdown=0.0344 final_equity=98.3202
