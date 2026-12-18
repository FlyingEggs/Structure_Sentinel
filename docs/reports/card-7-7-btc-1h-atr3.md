== 卡 7-5 · 策略验收（§10.3） ==
instrument: btc
data: data/history/btc_1h.csv
data_sha256: 2ce44f6d4c2a3a48465dd14b238f8158cb06f3d0d1442cd97697fe3a6d95293f
rows: 35424
first: 2022-12-01T00:00:00+00:00
last: 2026-12-16T00:00:00+00:00
span_days: 1476.00
stop_method: ATR
atr_multiplier: 3
stop_distance_pct: 0.02
verdict: FAIL
reasons: PROFIT_FACTOR_BELOW_1_5
span_days: 1476.00
thresholds_hash: 007e3ac782d54ff51022260065969c2a501f31e387ff1feeaf1b8d3cce6d8dcc
audit_verdict: PASS

-- 样本内网格（3 点）--
min_reward_risk=1 :: trades=588 win_rate=0.4626 profit_factor=0.8950 expectancy=-0.0127 max_drawdown=0.0918 final_equity=92.5553
min_reward_risk=1.5 :: trades=489 win_rate=0.4049 profit_factor=0.9476 expectancy=-0.0071 max_drawdown=0.0490 final_equity=96.5382
min_reward_risk=2 :: trades=447 win_rate=0.3781 profit_factor=0.9442 expectancy=-0.0079 max_drawdown=0.0478 final_equity=96.4658

chosen: min_reward_risk=1.5
in_sample: trades=489 win_rate=0.4049 profit_factor=0.9476 expectancy=-0.0071 max_drawdown=0.0490 final_equity=96.5382
out_of_sample: trades=122 win_rate=0.4754 profit_factor=1.1222 expectancy=0.0154 max_drawdown=0.0237 final_equity=101.8807
