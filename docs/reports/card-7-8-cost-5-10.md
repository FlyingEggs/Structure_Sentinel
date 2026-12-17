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
spread_bps: 5
commission_bps: 10
verdict: FAIL
reasons: PROFIT_FACTOR_BELOW_1_5
span_days: 1476.00
thresholds_hash: 5b645a907c79cd548a834858a90e7574ee86060b601c7d2546f66561bdcc56d2
audit_verdict: PASS

-- 样本内网格（1 点）--
min_reward_risk=1.5, trail_trigger_r=1 :: trades=548 win_rate=0.4617 profit_factor=0.9445 expectancy=-0.0066 max_drawdown=0.0522 final_equity=96.3937

chosen: min_reward_risk=1.5, trail_trigger_r=1
in_sample: trades=548 win_rate=0.4617 profit_factor=0.9445 expectancy=-0.0066 max_drawdown=0.0522 final_equity=96.3937
out_of_sample: trades=138 win_rate=0.5072 profit_factor=1.0045 expectancy=0.0005 max_drawdown=0.0258 final_equity=100.0720
