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
thresholds_hash: 7d1ef4cccfb9a160d11195668107b027da0ee1420bfcb3e8f75fa825d11405b4
audit_verdict: PASS

-- 样本内网格（9 点）--
min_reward_risk=2, odds_threshold=1.2, trail_trigger_r=1, volume_multiplier=1.5 :: trades=526 win_rate=0.4962 profit_factor=1.0510 expectancy=0.0058 max_drawdown=0.0374 final_equity=103.0585
min_reward_risk=2, odds_threshold=1.2, trail_trigger_r=1, volume_multiplier=2.5 :: trades=257 win_rate=0.4825 profit_factor=1.0066 expectancy=0.0008 max_drawdown=0.0508 final_equity=100.1992
min_reward_risk=2, odds_threshold=1.2, trail_trigger_r=1, volume_multiplier=4 :: trades=80 win_rate=0.4875 profit_factor=0.8841 expectancy=-0.0167 max_drawdown=0.0336 final_equity=98.6634
min_reward_risk=2, odds_threshold=1.5, trail_trigger_r=1, volume_multiplier=1.5 :: trades=514 win_rate=0.4961 profit_factor=1.0706 expectancy=0.0081 max_drawdown=0.0346 final_equity=104.1890
min_reward_risk=2, odds_threshold=1.5, trail_trigger_r=1, volume_multiplier=2.5 :: trades=246 win_rate=0.4715 profit_factor=0.9776 expectancy=-0.0027 max_drawdown=0.0549 final_equity=99.3367
min_reward_risk=2, odds_threshold=1.5, trail_trigger_r=1, volume_multiplier=4 :: trades=77 win_rate=0.4935 profit_factor=0.9059 expectancy=-0.0134 max_drawdown=0.0329 final_equity=98.9654
min_reward_risk=2, odds_threshold=2, trail_trigger_r=1, volume_multiplier=1.5 :: trades=506 win_rate=0.4980 profit_factor=1.0972 expectancy=0.0113 max_drawdown=0.0504 final_equity=105.7157
min_reward_risk=2, odds_threshold=2, trail_trigger_r=1, volume_multiplier=2.5 :: trades=231 win_rate=0.4675 profit_factor=0.9801 expectancy=-0.0024 max_drawdown=0.0586 final_equity=99.4396
min_reward_risk=2, odds_threshold=2, trail_trigger_r=1, volume_multiplier=4 :: trades=73 win_rate=0.4932 profit_factor=0.8673 expectancy=-0.0192 max_drawdown=0.0394 final_equity=98.5972

chosen: min_reward_risk=2, odds_threshold=2, trail_trigger_r=1, volume_multiplier=1.5
in_sample: trades=506 win_rate=0.4980 profit_factor=1.0972 expectancy=0.0113 max_drawdown=0.0504 final_equity=105.7157
out_of_sample: trades=129 win_rate=0.5349 profit_factor=1.0868 expectancy=0.0092 max_drawdown=0.0449 final_equity=101.1834
