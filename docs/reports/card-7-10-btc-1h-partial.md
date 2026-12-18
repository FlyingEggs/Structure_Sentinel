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
reasons: PROFIT_FACTOR_BELOW_1_5
span_days: 1476.00
thresholds_hash: 8ce188531fa3156288477856e5d278d8f95a4e629a5aedd67b567605c30e33e2
audit_verdict: PASS

-- 样本内网格（6 点）--
min_reward_risk=2, partial_fraction=0.5, partial_take_profit_r=0, trail_trigger_r=1 :: trades=514 win_rate=0.4961 profit_factor=1.0706 expectancy=0.0081 max_drawdown=0.0346 final_equity=104.1890
min_reward_risk=2, partial_fraction=0.5, partial_take_profit_r=1, trail_trigger_r=1 :: trades=514 win_rate=0.5253 profit_factor=1.0301 expectancy=0.0034 max_drawdown=0.0400 final_equity=101.7667
min_reward_risk=2, partial_fraction=0.5, partial_take_profit_r=1.5, trail_trigger_r=1 :: trades=514 win_rate=0.4961 profit_factor=1.0468 expectancy=0.0054 max_drawdown=0.0361 final_equity=102.7714
min_reward_risk=2, partial_fraction=0.75, partial_take_profit_r=0, trail_trigger_r=1 :: trades=514 win_rate=0.4961 profit_factor=1.0706 expectancy=0.0081 max_drawdown=0.0346 final_equity=104.1890
min_reward_risk=2, partial_fraction=0.75, partial_take_profit_r=1, trail_trigger_r=1 :: trades=514 win_rate=0.5253 profit_factor=1.0097 expectancy=0.0011 max_drawdown=0.0448 final_equity=100.5662
min_reward_risk=2, partial_fraction=0.75, partial_take_profit_r=1.5, trail_trigger_r=1 :: trades=514 win_rate=0.4961 profit_factor=1.0350 expectancy=0.0040 max_drawdown=0.0389 final_equity=102.0662

chosen: min_reward_risk=2, partial_fraction=0.5, partial_take_profit_r=0, trail_trigger_r=1
in_sample: trades=514 win_rate=0.4961 profit_factor=1.0706 expectancy=0.0081 max_drawdown=0.0346 final_equity=104.1890
out_of_sample: trades=132 win_rate=0.5455 profit_factor=1.1753 expectancy=0.0181 max_drawdown=0.0374 final_equity=102.3878
