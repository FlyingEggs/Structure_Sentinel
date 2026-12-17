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

-- 样本内网格（9 点）--
min_reward_risk=1, trail_trigger_r=0 :: trades=588 win_rate=0.4626 profit_factor=0.8950 expectancy=-0.0127 max_drawdown=0.0918 final_equity=92.5553
min_reward_risk=1, trail_trigger_r=1 :: trades=615 win_rate=0.4894 profit_factor=0.9454 expectancy=-0.0063 max_drawdown=0.0767 final_equity=96.1460
min_reward_risk=1, trail_trigger_r=2 :: trades=588 win_rate=0.4626 profit_factor=0.8950 expectancy=-0.0127 max_drawdown=0.0918 final_equity=92.5553
min_reward_risk=1.5, trail_trigger_r=0 :: trades=489 win_rate=0.4049 profit_factor=0.9476 expectancy=-0.0071 max_drawdown=0.0490 final_equity=96.5382
min_reward_risk=1.5, trail_trigger_r=1 :: trades=551 win_rate=0.4991 profit_factor=1.0671 expectancy=0.0077 max_drawdown=0.0428 final_equity=104.2469
min_reward_risk=1.5, trail_trigger_r=2 :: trades=489 win_rate=0.4049 profit_factor=0.9476 expectancy=-0.0071 max_drawdown=0.0490 final_equity=96.5382
min_reward_risk=2, trail_trigger_r=0 :: trades=447 win_rate=0.3781 profit_factor=0.9442 expectancy=-0.0079 max_drawdown=0.0478 final_equity=96.4658
min_reward_risk=2, trail_trigger_r=1 :: trades=514 win_rate=0.4961 profit_factor=1.0706 expectancy=0.0081 max_drawdown=0.0346 final_equity=104.1890
min_reward_risk=2, trail_trigger_r=2 :: trades=450 win_rate=0.3844 profit_factor=0.9631 expectancy=-0.0052 max_drawdown=0.0540 final_equity=97.6570

chosen: min_reward_risk=2, trail_trigger_r=1
in_sample: trades=514 win_rate=0.4961 profit_factor=1.0706 expectancy=0.0081 max_drawdown=0.0346 final_equity=104.1890
out_of_sample: trades=132 win_rate=0.5455 profit_factor=1.1753 expectancy=0.0181 max_drawdown=0.0374 final_equity=102.3878
