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
spread_bps: 2
commission_bps: 4
verdict: FAIL
reasons: PROFIT_FACTOR_BELOW_1_5, OOS_DEGRADED
span_days: 1476.00
thresholds_hash: 8182437c17f83279292daaf7c46c16d66c41860acf4367df37ded1bb203b4da7
audit_verdict: CONDITIONAL PASS

-- 样本内网格（1 点）--
min_reward_risk=1.5, trail_trigger_r=1 :: trades=608 win_rate=0.4868 profit_factor=1.0383 expectancy=0.0046 max_drawdown=0.0492 final_equity=102.7898

chosen: min_reward_risk=1.5, trail_trigger_r=1
in_sample: trades=608 win_rate=0.4868 profit_factor=1.0383 expectancy=0.0046 max_drawdown=0.0492 final_equity=102.7898
out_of_sample: trades=149 win_rate=0.5034 profit_factor=1.0165 expectancy=0.0019 max_drawdown=0.0223 final_equity=100.2791
