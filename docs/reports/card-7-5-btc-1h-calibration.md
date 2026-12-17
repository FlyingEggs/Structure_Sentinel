== 卡 7-5 · 策略验收（§10.3） ==
instrument: btc
data: data/history/btc_1h.csv
data_sha256: 2ce44f6d4c2a3a48465dd14b238f8158cb06f3d0d1442cd97697fe3a6d95293f
rows: 35424
first: 2022-12-01T00:00:00+00:00
last: 2026-12-16T00:00:00+00:00
span_days: 1476.00
verdict: FAIL
reasons: WIN_RATE_BELOW_45, PROFIT_FACTOR_BELOW_1_5, OOS_DEGRADED
span_days: 1476.00
thresholds_hash: d7031369a1ad1c2e8c721f7b9b95c1395bf2aa0264bad09f115b667799d2c301
audit_verdict: PASS

-- 样本内网格（6 点）--
odds_threshold=1.2, volume_multiplier=1.5 :: trades=1553 win_rate=0.3696 profit_factor=0.2007 expectancy=-0.0123 max_drawdown=0.1916 final_equity=80.8412
odds_threshold=1.2, volume_multiplier=2 :: trades=810 win_rate=0.3975 profit_factor=0.2192 expectancy=-0.0135 max_drawdown=0.1095 final_equity=89.0569
odds_threshold=1.5, volume_multiplier=1.5 :: trades=1482 win_rate=0.3698 profit_factor=0.1993 expectancy=-0.0124 max_drawdown=0.1837 final_equity=81.6288
odds_threshold=1.5, volume_multiplier=2 :: trades=770 win_rate=0.3974 profit_factor=0.2115 expectancy=-0.0138 max_drawdown=0.1066 final_equity=89.3421
odds_threshold=2, volume_multiplier=1.5 :: trades=1379 win_rate=0.3691 profit_factor=0.1970 expectancy=-0.0127 max_drawdown=0.1757 final_equity=82.4325
odds_threshold=2, volume_multiplier=2 :: trades=714 win_rate=0.3908 profit_factor=0.2001 expectancy=-0.0148 max_drawdown=0.1058 final_equity=89.4304

chosen: odds_threshold=1.2, volume_multiplier=1.5
in_sample: trades=1553 win_rate=0.3696 profit_factor=0.2007 expectancy=-0.0123 max_drawdown=0.1916 final_equity=80.8412
out_of_sample: trades=388 win_rate=0.2887 profit_factor=0.1599 expectancy=-0.0141 max_drawdown=0.0562 final_equity=94.5266
