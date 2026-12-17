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
thresholds_hash: cfce4962e05cdb8734e02a2721e4e95da0cad0cb89a62cd3a7859fa80ea6f308
audit_verdict: PASS

-- 样本内网格（9 点）--
min_reward_risk=2, odds_threshold=1.2, trail_trigger_r=1, volume_multiplier=1.5 :: trades=592 win_rate=0.4916 profit_factor=1.0511 expectancy=0.0062 max_drawdown=0.0432 final_equity=103.6546
min_reward_risk=2, odds_threshold=1.2, trail_trigger_r=1, volume_multiplier=2.5 :: trades=267 win_rate=0.4944 profit_factor=1.1052 expectancy=0.0130 max_drawdown=0.0333 final_equity=103.4824
min_reward_risk=2, odds_threshold=1.2, trail_trigger_r=1, volume_multiplier=4 :: trades=81 win_rate=0.4938 profit_factor=1.0477 expectancy=0.0070 max_drawdown=0.0316 final_equity=100.5658
min_reward_risk=2, odds_threshold=1.5, trail_trigger_r=1, volume_multiplier=1.5 :: trades=580 win_rate=0.4879 profit_factor=1.0410 expectancy=0.0049 max_drawdown=0.0377 final_equity=102.8479
min_reward_risk=2, odds_threshold=1.5, trail_trigger_r=1, volume_multiplier=2.5 :: trades=254 win_rate=0.4882 profit_factor=1.0960 expectancy=0.0118 max_drawdown=0.0316 final_equity=102.9951
min_reward_risk=2, odds_threshold=1.5, trail_trigger_r=1, volume_multiplier=4 :: trades=78 win_rate=0.5000 profit_factor=1.0622 expectancy=0.0090 max_drawdown=0.0285 final_equity=100.7046
min_reward_risk=2, odds_threshold=2, trail_trigger_r=1, volume_multiplier=1.5 :: trades=572 win_rate=0.4930 profit_factor=1.0603 expectancy=0.0072 max_drawdown=0.0657 final_equity=104.1433
min_reward_risk=2, odds_threshold=2, trail_trigger_r=1, volume_multiplier=2.5 :: trades=239 win_rate=0.4854 profit_factor=1.0977 expectancy=0.0121 max_drawdown=0.0314 final_equity=102.8954
min_reward_risk=2, odds_threshold=2, trail_trigger_r=1, volume_multiplier=4 :: trades=74 win_rate=0.5000 profit_factor=1.0398 expectancy=0.0059 max_drawdown=0.0285 final_equity=100.4333

chosen: min_reward_risk=2, odds_threshold=1.2, trail_trigger_r=1, volume_multiplier=2.5
in_sample: trades=267 win_rate=0.4944 profit_factor=1.1052 expectancy=0.0130 max_drawdown=0.0333 final_equity=103.4824
out_of_sample: trades=55 win_rate=0.5636 profit_factor=1.2185 expectancy=0.0255 max_drawdown=0.0221 final_equity=101.4012
