# 卡 9-33 样例 · 邮件汇总报告（总结 → 逐品种详情 → 虚线分隔 → AI 叙事）

- **输入**：`data/state/latest.json`（9-17 十层日报，注册表 18 个品种）＋ `data/ai/2026-12-22.json`（9-34 按需产物）
- **渲染**：`email_digest.render_digest(rows, now=…, ai=…)`（纯函数；时段/去重逻辑见 `should_fire` / `slot_of`）
- **本封**：`now = 2026-12-22 08:50（北京）`（工作日首个 slot）；真实发信在 `scripts/monitor.py --digest`
- **AI 调用**：读当天已有产物（`called=2`，概览改规则表 0 token）→ 当天后续 15 封复用同一份，**不再调 API**

## 一、主题（subject）

```

[Structure_Sentinel] 十层分析 2026-12-22 08:50（北京）· TRADE 1 / NEED_CONFIRM 0 / WAIT 7 / NO_TRADE 6 / ERROR 4

```

## 二、正文（body）

```text
Structure_Sentinel 十层分析
生成时间（UTC）：2026-12-22T00:50:30Z
生成时间（北京）：2026-12-22 08:50

一、总结
概览：TRADE 1 / NEED_CONFIRM 0 / WAIT 7 / NO_TRADE 6 / ERROR 4
- 入场（TRADE）1 个：msft_b（CRYPTO · MSFTBUSDT）
- 待观察（NEED_CONFIRM / WAIT）7 个：aapl_b（CRYPTO · AAPLBUSDT）、coin_b（CRYPTO · COINBUSDT）、eth（CRYPTO · ETHUSDT）、googl（US_STOCK · GOOGL）、mstr_b（CRYPTO · MSTRBUSDT）、nvda_b（CRYPTO · NVDABUSDT）、tsla_b（CRYPTO · TSLABUSDT）
- 不满足（NO_TRADE）6 个
- 异常（ERROR）4 个

二、逐品种详情

### msft_b（CRYPTO · MSFTBUSDT）· TRADE · TRADE / SHORT
- 理由：-
- 入场 461.75 / 止损 470.985 / 目标 447.592
- R:R 1.53（风险 2.00% · 目标 3.07%）
- 仓位 10.00% / 杠杆 3x / 置信度 1.00
- 参考模型：盈亏比 1.53 ｜ 保本胜率 39.5% ｜ 几何参考胜率 61.1% ｜ 止损概率 38.9% ｜ 期望 +0.55R ｜ 期望幅度 +1.10% ｜ 满 Kelly 35.8%（半 Kelly 17.9%）
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：TREND_PULLBACK/SHORT
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：UP / ADX=34.6 / TREND
  - L2 事件定价：无事件
  - L3 燃料不对称：下方燃料更厚（偏空）
  - L3.5 基本面锚定：无锚定数据
  - L3.6 脆弱性：SKIPPED|NO_INPUT
  - L4 资金面：无资金数据
  - L5 赔率比：33.600 ≥ 门槛 1.5（通过）
  - L5 观察预警：观察预警 5 条
  - L6 确认信号：信号 VOLUME_EXPANSION, RETEST_HELD
  - L7 仓位：仓位 10.00%（size=0.1000）
  - L8 出场：止损 470.99（来源 FIXED）
  - L9 纪律：未启用
  - L10 尾部风险：仓位乘数 1.00
  - L11 组合：未注入组合上下文
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径

- - - - - - - - - - - - - - - - - - - -

### aapl_b（CRYPTO · AAPLBUSDT）· WAIT · WAIT_CONFIRMATION / NONE
- 理由：确认信号不足（等人工确认）
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：-
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：UP / ADX=62.3 / TREND
  - L2 事件定价：无事件
  - L3 燃料不对称：下方燃料更厚（偏空）
  - L3.5 基本面锚定：无锚定数据
  - L3.6 脆弱性：SKIPPED|NO_INPUT
  - L4 资金面：无资金数据
  - L5 赔率比：148.046 ≥ 门槛 1.5（通过）
  - L5 观察预警：观察预警 5 条
  - L6 确认信号：信号 VOLUME_BELOW_THRESHOLD
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径

- - - - - - - - - - - - - - - - - - - -

### coin_b（CRYPTO · COINBUSDT）· WAIT · WAIT_CONFIRMATION / NONE
- 理由：确认信号不足（等人工确认）
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：TREND_PULLBACK/SHORT
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：RANGE / ADX=74.4 / TREND
  - L2 事件定价：无事件
  - L3 燃料不对称：上方燃料更厚（偏多）
  - L3.5 基本面锚定：无锚定数据
  - L3.6 脆弱性：SKIPPED|NO_INPUT
  - L4 资金面：无资金数据
  - L5 赔率比：2.245 ≥ 门槛 1.5（通过）
  - L5 观察预警：观察预警 3 条
  - L6 确认信号：信号 VOLUME_BELOW_THRESHOLD
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径

- - - - - - - - - - - - - - - - - - - -

### eth（CRYPTO · ETHUSDT）· WAIT · WAIT_CONFIRMATION / NONE
- 理由：确认信号不足（等人工确认）
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：TREND_PULLBACK/SHORT
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：UP / ADX=50.4 / TREND
  - L2 事件定价：无事件
  - L3 燃料不对称：下方燃料更厚（偏空）
  - L3.5 基本面锚定：无锚定数据
  - L3.6 脆弱性：SKIPPED|NO_INPUT
  - L4 资金面：无资金数据
  - L5 赔率比：6.333 ≥ 门槛 1.5（通过）
  - L5 观察预警：观察预警 3 条
  - L6 确认信号：信号 VOLUME_BELOW_THRESHOLD
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径

- - - - - - - - - - - - - - - - - - - -

### googl（US_STOCK · GOOGL）· WAIT · WAIT_CONFIRMATION / NONE
- 理由：确认信号不足（等人工确认）
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro
- 波段命中：RSI2_REVERSION/SHORT
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：DOWN / ADX=5.7 / RANGE
  - L2 事件定价：无事件
  - L3 燃料不对称：上方燃料更厚（偏多）
  - L3.5 基本面锚定：无锚定数据
  - L3.6 脆弱性：STABLE x1.00|PARTIAL
  - L4 资金面：信号冲突
  - L5 赔率比：3.354 ≥ 门槛 1.5（通过）
  - L5 观察预警：观察预警 0 条
  - L6 确认信号：信号 VOLUME_BELOW_THRESHOLD
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：-

- - - - - - - - - - - - - - - - - - - -

### mstr_b（CRYPTO · MSTRBUSDT）· WAIT · WAIT_CONFIRMATION / NONE
- 理由：确认信号不足（等人工确认）
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：-
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：UP / ADX=45.5 / TREND
  - L2 事件定价：无事件
  - L3 燃料不对称：下方燃料更厚（偏空）
  - L3.5 基本面锚定：无锚定数据
  - L3.6 脆弱性：SKIPPED|NO_INPUT
  - L4 资金面：无资金数据
  - L5 赔率比：3.392 ≥ 门槛 1.5（通过）
  - L5 观察预警：观察预警 2 条
  - L6 确认信号：信号 VOLUME_BELOW_THRESHOLD
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径

- - - - - - - - - - - - - - - - - - - -

### nvda_b（CRYPTO · NVDABUSDT）· WAIT · WAIT_CONFIRMATION / NONE
- 理由：确认信号不足（等人工确认）
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：TREND_PULLBACK/SHORT
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：UP / ADX=27.9 / TREND
  - L2 事件定价：无事件
  - L3 燃料不对称：上方燃料更厚（偏多）
  - L3.5 基本面锚定：无锚定数据
  - L3.6 脆弱性：SKIPPED|NO_INPUT
  - L4 资金面：无资金数据
  - L5 赔率比：208.484 ≥ 门槛 1.5（通过）
  - L5 观察预警：观察预警 3 条
  - L6 确认信号：信号 VOLUME_BELOW_THRESHOLD
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径

- - - - - - - - - - - - - - - - - - - -

### tsla_b（CRYPTO · TSLABUSDT）· WAIT · WAIT_CONFIRMATION / NONE
- 理由：确认信号不足（等人工确认）
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：-
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：UP / ADX=50.5 / TREND
  - L2 事件定价：无事件
  - L3 燃料不对称：上方燃料更厚（偏多）
  - L3.5 基本面锚定：无锚定数据
  - L3.6 脆弱性：SKIPPED|NO_INPUT
  - L4 资金面：无资金数据
  - L5 赔率比：25.085 ≥ 门槛 1.5（通过）
  - L5 观察预警：观察预警 3 条
  - L6 确认信号：信号 VOLUME_BELOW_THRESHOLD
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径

- - - - - - - - - - - - - - - - - - - -

### btc（CRYPTO · BTCUSDT）· NO_TRADE · NO_TRADE / NONE
- 理由：赔率低于门槛
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：-
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：RANGE / ADX=54.8 / TREND
  - L2 事件定价：无事件
  - L3 燃料不对称：上方燃料更厚（偏多）
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：SKIPPED|NO_INPUT
  - L4 资金面：无资金数据
  - L5 赔率比：未通过（L5_ODDS_BELOW_THRESHOLD：赔率低于门槛）
  - L5 观察预警：观察预警 4 条
  - L6 确认信号：—（未评估）
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径

- - - - - - - - - - - - - - - - - - - -

### msft（US_STOCK · MSFT）· NO_TRADE · NO_TRADE / NONE
- 理由：燃料不对称没有方向（对称 / 未知）
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro
- 波段命中：-
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：RANGE / ADX=40.0 / TREND
  - L2 事件定价：无事件
  - L3 燃料不对称：未知
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：STABLE x1.00|PARTIAL
  - L4 资金面：信号冲突
  - L5 赔率比：—（未评估）
  - L5 观察预警：观察预警 1 条
  - L6 确认信号：—（未评估）
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：-

- - - - - - - - - - - - - - - - - - - -

### nvda（US_STOCK · NVDA）· NO_TRADE · NO_TRADE / NONE
- 理由：燃料不对称没有方向（对称 / 未知）
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro
- 波段命中：RSI2_REVERSION/SHORT
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：DOWN / ADX=26.4 / TREND
  - L2 事件定价：无事件
  - L3 燃料不对称：未知
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：STABLE x1.00|PARTIAL
  - L4 资金面：信号冲突
  - L5 赔率比：—（未评估）
  - L5 观察预警：观察预警 0 条
  - L6 确认信号：—（未评估）
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：-

- - - - - - - - - - - - - - - - - - - -

### paxg（CRYPTO · PAXGUSDT）· NO_TRADE · NO_TRADE / NONE
- 理由：赔率低于门槛
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：-
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：DOWN / ADX=24.3 / RANGE
  - L2 事件定价：无事件
  - L3 燃料不对称：下方燃料更厚（偏空）
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：SKIPPED|NO_INPUT
  - L4 资金面：无资金数据
  - L5 赔率比：未通过（L5_ODDS_BELOW_THRESHOLD：赔率低于门槛）
  - L5 观察预警：观察预警 7 条
  - L6 确认信号：—（未评估）
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径

- - - - - - - - - - - - - - - - - - - -

### tsla（US_STOCK · TSLA）· NO_TRADE · NO_TRADE / NONE
- 理由：燃料不对称没有方向（对称 / 未知）
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro
- 波段命中：TREND_PULLBACK/LONG
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：UP / ADX=54.2 / TREND
  - L2 事件定价：无事件
  - L3 燃料不对称：未知
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：STABLE x1.00|PARTIAL
  - L4 资金面：信号冲突
  - L5 赔率比：—（未评估）
  - L5 观察预警：观察预警 1 条
  - L6 确认信号：—（未评估）
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：-

- - - - - - - - - - - - - - - - - - - -

### xaut（CRYPTO · XAUTUSDT）· NO_TRADE · NO_TRADE / NONE
- 理由：燃料不对称没有方向（对称 / 未知）
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 参考模型：-（缺价位，算不出）
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：-
- 逐层：
  - L0 趋势：区间震荡（降级：这次没看宏观）
  - L0.5 市况：DOWN / ADX=21.7 / RANGE
  - L2 事件定价：无事件
  - L3 燃料不对称：上下对称（无方向）
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：SKIPPED|NO_INPUT
  - L4 资金面：无资金数据
  - L5 赔率比：—（未评估）
  - L5 观察预警：观察预警 6 条
  - L6 确认信号：—（未评估）
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径

- - - - - - - - - - - - - - - - - - - -

### gold（METAL · XAUUSD）· ERROR · - / -
- 理由：-
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 -
- 参考模型：-（缺价位，算不出）
- 闸门 -：-
- 缺失层：-
- 波段命中：-
- 逐层：
  - L0 趋势：—（未评估）
  - L0.5 市况：—（未评估）
  - L2 事件定价：—（未评估）
  - L3 燃料不对称：—（未评估）
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：—（未评估）
  - L4 资金面：—（未评估）
  - L5 赔率比：—（未评估）
  - L5 观察预警：—（未评估）
  - L6 确认信号：—（未评估）
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：-
- 错误：DataSourceError: 网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1018)

- - - - - - - - - - - - - - - - - - - -

### rebar（COMMODITY · RB）· ERROR · - / -
- 理由：-
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 -
- 参考模型：-（缺价位，算不出）
- 闸门 -：-
- 缺失层：-
- 波段命中：-
- 逐层：
  - L0 趋势：—（未评估）
  - L0.5 市况：—（未评估）
  - L2 事件定价：—（未评估）
  - L3 燃料不对称：—（未评估）
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：—（未评估）
  - L4 资金面：—（未评估）
  - L5 赔率比：—（未评估）
  - L5 观察预警：—（未评估）
  - L6 确认信号：—（未评估）
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：-
- 错误：DataSourceError: 网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1018)

- - - - - - - - - - - - - - - - - - - -

### soybean_meal（COMMODITY · M）· ERROR · - / -
- 理由：-
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 -
- 参考模型：-（缺价位，算不出）
- 闸门 -：-
- 缺失层：-
- 波段命中：RSI2_REVERSION/SHORT
- 逐层：
  - L0 趋势：—（未评估）
  - L0.5 市况：—（未评估）
  - L2 事件定价：—（未评估）
  - L3 燃料不对称：—（未评估）
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：—（未评估）
  - L4 资金面：—（未评估）
  - L5 赔率比：—（未评估）
  - L5 观察预警：—（未评估）
  - L6 确认信号：—（未评估）
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：-
- 错误：DataSourceError: 网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1018)

- - - - - - - - - - - - - - - - - - - -

### xag（METAL · XAGUSD）· ERROR · - / -
- 理由：-
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 -
- 参考模型：-（缺价位，算不出）
- 闸门 -：-
- 缺失层：-
- 波段命中：-
- 逐层：
  - L0 趋势：—（未评估）
  - L0.5 市况：—（未评估）
  - L2 事件定价：—（未评估）
  - L3 燃料不对称：—（未评估）
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：—（未评估）
  - L4 资金面：—（未评估）
  - L5 赔率比：—（未评估）
  - L5 观察预警：—（未评估）
  - L6 确认信号：—（未评估）
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：-
- 错误：DataSourceError: 网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1018)

三、AI 叙事（DeepSeek）

- AI 调用：2 次 · 未送 AI（数据缺失）：68 个

规则概览（0 token，确定性）：
| symbol | asset | bars | last_close | change_pct | tier | decision | gate | data_gaps |
|---|---|---|---|---|---|---|---|---|
| BTCUSDT | crypto | OK | 45047.5 | -44.5155 | NO_TRADE | NO_TRADE | APPROVE | - |
| ETHUSDT | crypto | OK | 1487.46 | -37.7006 | WAIT | WAIT_CONFIRMATION | APPROVE | - |
| BNBUSDT | crypto | OK | 441.4 | -40.3183 | MISSING | MISSING | MISSING | ten_layer |
| XRPUSDT | crypto | OK | 0.7544 | -41.7452 | MISSING | MISSING | MISSING | ten_layer |
| SOLUSDT | crypto | OK | 58.03 | -43.578 | MISSING | MISSING | MISSING | ten_layer |
| TRXUSDT | crypto | OK | 0.2778 | -15.8437 | MISSING | MISSING | MISSING | ten_layer |
| HYPEUSDT | crypto | OK | 65.25 | -15.4135 | MISSING | MISSING | MISSING | ten_layer |
| ZECUSDT | crypto | OK | 610.2 | -48.4184 | MISSING | MISSING | MISSING | ten_layer |
| LINKUSDT | crypto | OK | 7.697 | -34.9366 | MISSING | MISSING | MISSING | ten_layer |
| ADAUSDT | crypto | OK | 0.1261 | -40.2086 | MISSING | MISSING | MISSING | ten_layer |
| AAPL | us | GAPS | 342.01 | 1.06678 | MISSING | MISSING | MISSING | ten_layer |
| GOOGL | us | GAPS | 290.16 | -15.3435 | WAIT | WAIT_CONFIRMATION | APPROVE | - |
| GOOG | us | GAPS | 285.87 | -15.7123 | MISSING | MISSING | MISSING | ten_layer |
| MSFT | us | GAPS | 458.76 | -9.90927 | NO_TRADE | NO_TRADE | APPROVE | - |
| NVDA | us | GAPS | 141.44 | -38.198 | NO_TRADE | NO_TRADE | APPROVE | - |
| AMZN | us | GAPS | 269.62 | 9.53484 | MISSING | MISSING | MISSING | ten_layer |
| SPCX | us | GAPS | 151.77 | 4.33079 | MISSING | MISSING | MISSING | ten_layer |
| ANT | us | GAPS | 148.5 | 52.8249 | MISSING | MISSING | MISSING | ten_layer |
| AVGO | us | GAPS | 399.79 | 14.3662 | MISSING | MISSING | MISSING | ten_layer |
| META | us | GAPS | 722.49 | 0.960007 | MISSING | MISSING | MISSING | ten_layer |
| TSM | us | GAPS | 358.04 | -20.9415 | MISSING | MISSING | MISSING | ten_layer |
| TSLA | us | GAPS | 391.54 | 9.537 | NO_TRADE | NO_TRADE | APPROVE | - |
| LLY | us | GAPS | 1314.47 | 10.9463 | MISSING | MISSING | MISSING | ten_layer |
| BRK_A | us | GAPS | 868527 | 15.2084 | MISSING | MISSING | MISSING | ten_layer |
| BRK_B | us | GAPS | 577.74 | 14.8383 | MISSING | MISSING | MISSING | ten_layer |
| WMT | us | GAPS | 121.66 | 11.8918 | MISSING | MISSING | MISSING | ten_layer |
| SKHY | us | GAPS | 131.37 | -27.7869 | MISSING | MISSING | MISSING | ten_layer |
| MU | us | GAPS | 800 | -24.0972 | MISSING | MISSING | MISSING | ten_layer |
| AMD | us | GAPS | 504.94 | -16.9329 | MISSING | MISSING | MISSING | ten_layer |
| JPM | us | GAPS | 305.93 | -9.10901 | MISSING | MISSING | MISSING | ten_layer |
| V | us | GAPS | 432.7 | 17.6647 | MISSING | MISSING | MISSING | ten_layer |
| XOM | us | GAPS | 155.9 | -4.07334 | MISSING | MISSING | MISSING | ten_layer |
| JNJ | us | GAPS | 254.43 | -6.44236 | MISSING | MISSING | MISSING | ten_layer |
| MA | us | GAPS | 658.99 | 15.9663 | MISSING | MISSING | MISSING | ten_layer |
| ASML | us | GAPS | 1408.56 | -20.4837 | MISSING | MISSING | MISSING | ten_layer |
| CSCO | us | GAPS | 131.5 | 23.1966 | MISSING | MISSING | MISSING | ten_layer |
| ABBV | us | GAPS | 287.33 | 7.90521 | MISSING | MISSING | MISSING | ten_layer |
| PLTR | us | GAPS | 207.04 | 10.4331 | MISSING | MISSING | MISSING | ten_layer |
| COST | us | GAPS | 1030.56 | 11.663 | MISSING | MISSING | MISSING | ten_layer |
| PANW | us | GAPS | 493.26 | 25.8027 | MISSING | MISSING | MISSING | ten_layer |
| CVX | us | GAPS | 204.29 | -1.0079 | MISSING | MISSING | MISSING | ten_layer |
| PG | us | GAPS | 173.06 | 16.1243 | MISSING | MISSING | MISSING | ten_layer |
| KO | us | GAPS | 92.78 | 6.42349 | MISSING | MISSING | MISSING | ten_layer |
| ORCL | us | GAPS | 120.98 | -8.7632 | MISSING | MISSING | MISSING | ten_layer |
| GE | us | GAPS | 349.22 | 9.73479 | MISSING | MISSING | MISSING | ten_layer |
| MRK | us | GAPS | 136.08 | -8.48073 | MISSING | MISSING | MISSING | ten_layer |
| HD | us | GAPS | 327.56 | 12.9946 | MISSING | MISSING | MISSING | ten_layer |
| BAC | us | GAPS | 46.9 | -15.4498 | MISSING | MISSING | MISSING | ten_layer |
| INTC | us | GAPS | 59.2 | -48.9787 | MISSING | MISSING | MISSING | ten_layer |
| UNH | us | GAPS | 348.73 | -7.70188 | MISSING | MISSING | MISSING | ten_layer |
| ANET | us | GAPS | 230.67 | 12.5659 | MISSING | MISSING | MISSING | ten_layer |
| PM | us | GAPS | 180.68 | -6.75062 | MISSING | MISSING | MISSING | ten_layer |
| NVS | us | GAPS | 146.82 | -0.0408497 | MISSING | MISSING | MISSING | ten_layer |
| RTX | us | GAPS | 205.41 | 9.4586 | MISSING | MISSING | MISSING | ten_layer |
| TXN | us | GAPS | 299.03 | 7.44494 | MISSING | MISSING | MISSING | ten_layer |
| SHEL | us | GAPS | 95.28 | -1.23354 | MISSING | MISSING | MISSING | ten_layer |
| AZN | us | GAPS | 173.85 | 4.63437 | MISSING | MISSING | MISSING | ten_layer |
| TMO | us | GAPS | 721.57 | 6.33215 | MISSING | MISSING | MISSING | ten_layer |
| CAT | us | GAPS | 581.44 | -29.0884 | MISSING | MISSING | MISSING | ten_layer |
| IBM | us | GAPS | 281.44 | 27.5389 | MISSING | MISSING | MISSING | ten_layer |
| M | commodity | GAPS | 2961 | -13.3197 | ERROR | - | - | - |
| RB | commodity | GAPS | 2948 | -5.33076 | ERROR | - | - | - |
| HC | commodity | GAPS | 3108 | -5.78963 | MISSING | MISSING | MISSING | ten_layer |
| MA | commodity | GAPS | 3240 | 10.0543 | MISSING | MISSING | MISSING | ten_layer |
| TA | commodity | GAPS | 5964 | -4.94103 | MISSING | MISSING | MISSING | ten_layer |
| SA | commodity | GAPS | 1033 | 1.57325 | MISSING | MISSING | MISSING | ten_layer |
| FG | commodity | GAPS | 911 | -2.25322 | MISSING | MISSING | MISSING | ten_layer |
| V | commodity | GAPS | 5180 | 8.89216 | MISSING | MISSING | MISSING | ten_layer |
| CF | commodity | GAPS | 15245 | -3.45155 | MISSING | MISSING | MISSING | ten_layer |
| I | commodity | GAPS | 618.5 | -12.6412 | MISSING | MISSING | MISSING | ten_layer |
| SR | commodity | GAPS | 5170 | -3.36449 | MISSING | MISSING | MISSING | ten_layer |
| PP | commodity | GAPS | 8538 | -0.512701 | MISSING | MISSING | MISSING | ten_layer |
| EG | commodity | GAPS | 5022 | -6.16592 | MISSING | MISSING | MISSING | ten_layer |
| JM | commodity | GAPS | 1383 | -8.92328 | MISSING | MISSING | MISSING | ten_layer |
| LH | commodity | GAPS | 8815 | -19.3873 | MISSING | MISSING | MISSING | ten_layer |
| AG | commodity | GAPS | 9874 | -38.0902 | MISSING | MISSING | MISSING | ten_layer |
| AL | commodity | GAPS | 19200 | -20.7921 | MISSING | MISSING | MISSING | ten_layer |
| OI | commodity | GAPS | 9231 | -9.65942 | MISSING | MISSING | MISSING | ten_layer |
| UR | commodity | GAPS | 1872 | 6.24291 | MISSING | MISSING | MISSING | ten_layer |
| CU | commodity | GAPS | 91150 | -18.1189 | MISSING | MISSING | MISSING | ten_layer |

重点（AI 叙事）：
- ETHUSDT · 中性 · 置信度 0.35
  - thesis：ADX=50.4趋势UP但layer_0为RANGE|DEGRADED，量能低于阈值，方向NONE，等确认。
  - trigger：放量突破1542.78或跌破1458.39后再评估
  - invalidation：跌破1458.39则反弹结构失效
  - levels：入场 - / 止损 - / 目标 -
- GOOGL · 中性 · 置信度 0.30
  - thesis：ADX=5.7区间震荡，资金面conflict，量能不足，方向NONE，等确认。
  - trigger：放量站上296.69或跌破288.48
  - invalidation：跌破288.48则反弹结构失效
  - levels：入场 - / 止损 - / 目标 -
- ANT · 不确定 · 置信度 0.20
  - thesis：ten_layer缺失，仅见放量大涨后回落，无法给出程序结论。
  - trigger：ten_layer数据补齐后再评估
  - invalidation：MISSING
  - levels：入场 - / 止损 - / 目标 -
- INTC · 不确定 · 置信度 0.20
  - thesis：ten_layer缺失，仅见低位反弹，无法给出程序结论。
  - trigger：ten_layer数据补齐后再评估
  - invalidation：MISSING
  - levels：入场 - / 止损 - / 目标 -
- ZECUSDT · 不确定 · 置信度 0.20
  - thesis：ten_layer缺失，末根大幅下挫，无法给出程序结论。
  - trigger：ten_layer数据补齐后再评估
  - invalidation：MISSING
  - levels：入场 - / 止损 - / 目标 -
- SOLUSDT · 不确定 · 置信度 0.20
  - thesis：ten_layer缺失，反弹后回落，无法给出程序结论。
  - trigger：ten_layer数据补齐后再评估
  - invalidation：MISSING
  - levels：入场 - / 止损 - / 目标 -
- XRPUSDT · 不确定 · 置信度 0.20
  - thesis：ten_layer缺失，反弹后回落，无法给出程序结论。
  - trigger：ten_layer数据补齐后再评估
  - invalidation：MISSING
  - levels：入场 - / 止损 - / 目标 -
- BNBUSDT · 不确定 · 置信度 0.20
  - thesis：ten_layer缺失，反弹后回落，无法给出程序结论。
  - trigger：ten_layer数据补齐后再评估
  - invalidation：MISSING
  - levels：入场 - / 止损 - / 目标 -
- ADAUSDT · 不确定 · 置信度 0.20
  - thesis：ten_layer缺失，反弹后回落，无法给出程序结论。
  - trigger：ten_layer数据补齐后再评估
  - invalidation：MISSING
  - levels：入场 - / 止损 - / 目标 -
- AG · 不确定 · 置信度 0.20
  - thesis：ten_layer缺失，末根回落，无法给出程序结论。
  - trigger：ten_layer数据补齐后再评估
  - invalidation：MISSING
  - levels：入场 - / 止损 - / 目标 -
- LINKUSDT · 不确定 · 置信度 0.20
  - thesis：ten_layer缺失，反弹后回落，无法给出程序结论。
  - trigger：ten_layer数据补齐后再评估
  - invalidation：MISSING
  - levels：入场 - / 止损 - / 目标 -
- CAT · 不确定 · 置信度 0.20
  - thesis：ten_layer缺失，仅见连续反弹，无法给出程序结论。
  - trigger：ten_layer数据补齐后再评估
  - invalidation：MISSING
  - levels：入场 - / 止损 - / 目标 -

跨品种观察：
- ETHUSDT与GOOGL均判中性：趋势或区间信号与量能、方向不一致，需等确认。
- 多数品种因ten_layer缺失判不确定，程序结论无法给出，属数据缺口而非方向判断。
- 不确定品种的可见线索多为反弹后回落或末根下挫，仅描述形态，不构成结论。
- 摘要中仅ETHUSDT、GOOGL有明确verdict，其余均为不确定，覆盖度明显偏低。

校验问题：0 条

四、口径与免责

- 加密：funding=n/a、macro=n/a；L3 燃料 = volume_profile(proxy)（成交密集区代理，不是清算热图）。
- 美股：gex=n/a、etf=n/a、macro=n/a、funding=n/a；L3 燃料 = volume_profile(proxy)。
- 口径：默认阈值在 7-x 回测 FAIL（修正 R 基准后样本外最好 PF≈1.17）→ 本报告是待观察池 / 结构监控，不构成任何买卖建议。
- 商品期货：只认主力连续（RB0 / M0），不考虑换月，合约月份由人工处理。
- 参考模型（价位几何换算，不是胜率预测）：保本胜率 = 1/(1+盈亏比)；几何参考胜率 = 对数空间零漂移先到目标的概率；期望 = 胜率×盈亏比 − 止损概率；Kelly = 满 Kelly 截断到 [0,1]（半 Kelly 才考虑）。假设：零漂移 / 无成本 / 不看波动率。
- AI 只在 packet 数据内叙事，不构成买卖建议；程序判定（decision / gate / tier）未被改写。
```

