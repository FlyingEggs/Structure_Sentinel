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
thresholds_hash: 9783f63679b6eeb8a2f0f6b103d71e5069eb3534e85fb51b9a2afcd29c98c20f
audit_verdict: PASS

-- 样本内网格（9 点）--
min_reward_risk=1, trail_trigger_r=0 :: trades=588 win_rate=0.4626 profit_factor=0.8950 expectancy=-0.0127 max_drawdown=0.0918 final_equity=92.5553
min_reward_risk=1, trail_trigger_r=1 :: trades=630 win_rate=0.4857 profit_factor=0.9514 expectancy=-0.0058 max_drawdown=0.0915 final_equity=96.3769
min_reward_risk=1, trail_trigger_r=2 :: trades=588 win_rate=0.4626 profit_factor=0.8950 expectancy=-0.0127 max_drawdown=0.0918 final_equity=92.5553
min_reward_risk=1.5, trail_trigger_r=0 :: trades=489 win_rate=0.4049 profit_factor=0.9476 expectancy=-0.0071 max_drawdown=0.0490 final_equity=96.5382
min_reward_risk=1.5, trail_trigger_r=1 :: trades=608 win_rate=0.4868 profit_factor=1.0383 expectancy=0.0046 max_drawdown=0.0492 final_equity=102.7898
min_reward_risk=1.5, trail_trigger_r=2 :: trades=489 win_rate=0.4049 profit_factor=0.9476 expectancy=-0.0071 max_drawdown=0.0490 final_equity=96.5382
min_reward_risk=2, trail_trigger_r=0 :: trades=447 win_rate=0.3781 profit_factor=0.9442 expectancy=-0.0079 max_drawdown=0.0478 final_equity=96.4658
min_reward_risk=2, trail_trigger_r=1 :: trades=580 win_rate=0.4879 profit_factor=1.0410 expectancy=0.0049 max_drawdown=0.0377 final_equity=102.8479
min_reward_risk=2, trail_trigger_r=2 :: trades=450 win_rate=0.3844 profit_factor=0.9628 expectancy=-0.0052 max_drawdown=0.0541 final_equity=97.6430

chosen: min_reward_risk=2, trail_trigger_r=1
in_sample: trades=580 win_rate=0.4879 profit_factor=1.0410 expectancy=0.0049 max_drawdown=0.0377 final_equity=102.8479
out_of_sample: trades=145 win_rate=0.5379 profit_factor=1.2582 expectancy=0.0268 max_drawdown=0.0300 final_equity=103.8790
