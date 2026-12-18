== 卡 7-5 · 策略验收（§10.3） ==
instrument: btc
data: data/history/btc_1h.csv
data_sha256: 2ce44f6d4c2a3a48465dd14b238f8158cb06f3d0d1442cd97697fe3a6d95293f
rows: 35424
first: 2022-12-01T00:00:00+00:00
last: 2026-12-16T00:00:00+00:00
span_days: 1476.00
stop_method: ATR
atr_multiplier: 2
stop_distance_pct: 0.02
verdict: FAIL
reasons: WIN_RATE_BELOW_45, PROFIT_FACTOR_BELOW_1_5
span_days: 1476.00
thresholds_hash: b24a94fd26ddb23d22df0cfcb924309b026b8ee53e3ed30ef3e3d1e2905c5243
audit_verdict: PASS

-- 样本内网格（3 点）--
min_reward_risk=1 :: trades=889 win_rate=0.4522 profit_factor=0.8347 expectancy=-0.0135 max_drawdown=0.1264 final_equity=87.9730
min_reward_risk=1.5 :: trades=763 win_rate=0.3696 profit_factor=0.8507 expectancy=-0.0147 max_drawdown=0.1290 final_equity=88.8076
min_reward_risk=2 :: trades=644 win_rate=0.3339 profit_factor=0.9101 expectancy=-0.0096 max_drawdown=0.1011 final_equity=93.8450

chosen: min_reward_risk=2
in_sample: trades=644 win_rate=0.3339 profit_factor=0.9101 expectancy=-0.0096 max_drawdown=0.1011 final_equity=93.8450
out_of_sample: trades=160 win_rate=0.3750 profit_factor=0.9631 expectancy=-0.0038 max_drawdown=0.0353 final_equity=99.3843
