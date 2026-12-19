== 卡 7-5 · 策略验收（§10.3） ==
instrument: btc
data: data/history/btc_1h.csv
data_sha256: f4cee57405b7713d755477d6910dda3f480461e016f9b130567a59048bb63575
rows: 35496
first: 2022-12-01T00:00:00+00:00
last: 2026-12-19T00:00:00+00:00
span_days: 1479.00
stop_method: TECHNICAL
atr_multiplier: 2
stop_distance_pct: 0.02
spread_bps: 2
commission_bps: 4
verdict: FAIL
reasons: WIN_RATE_BELOW_45, PROFIT_FACTOR_BELOW_1_5
span_days: 1479.00
thresholds_hash: 1826c1e3ef8bd933e45877712929b211d4fbda6322d8895768ba3dce827079e7
audit_verdict: PASS

-- 样本内网格（1 点）--
anchor_conflict_odds_multiplier=0.5, anchor_conflict_position_multiplier=0.5, gamma_negative_wall_factor=0.5, gamma_positive_wall_factor=0.5, spiral_position_multiplier=0.5 :: trades=563 win_rate=0.3872 profit_factor=0.9301 expectancy=-0.0087 max_drawdown=0.0838 final_equity=95.1210

chosen: anchor_conflict_odds_multiplier=0.5, anchor_conflict_position_multiplier=0.5, gamma_negative_wall_factor=0.5, gamma_positive_wall_factor=0.5, spiral_position_multiplier=0.5
in_sample: trades=563 win_rate=0.3872 profit_factor=0.9301 expectancy=-0.0087 max_drawdown=0.0838 final_equity=95.1210
out_of_sample: trades=126 win_rate=0.4048 profit_factor=1.0052 expectancy=0.0006 max_drawdown=0.0352 final_equity=100.0801
