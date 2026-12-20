# 卡 9-26 样例：一封「十层分析」定时邮件（卡 9-27 起含逐层与参考模型）

> 生成方式：**离线模拟**（`services.email_digest.parse_report` → `render_digest`），
> 输入行形状与 9-17 `scripts/watchlist_report.py --out-json` 的 `instruments[]` 一致（含 `reasoning` / `model`）；
> 不连 SMTP、不发信。逐字复现见 `tests/test_services_email_digest.py::test_render_digest_subject_and_body_verbatim`。

- 生成时间（UTC）：2026-12-21T00:50:30Z → 北京时间 2026-12-21 08:50（**周一，窗口内**）
- 该 slot：`2026-12-21T08:50:00+08:00`；下一个 slot：`2026-12-21T09:50:00+08:00`
- 档位计数：TRADE 1 / NEED_CONFIRM 0 / WAIT 1 / NO_TRADE 1 / ERROR 1

## 一、邮件标题

```text
[Structure_Sentinel] 十层分析 2026-12-21 08:50（北京）· TRADE 1 / NEED_CONFIRM 0 / WAIT 1 / NO_TRADE 1 / ERROR 1
```

## 二、邮件正文

```text
Structure_Sentinel 十层分析
生成时间（UTC）：2026-12-21T00:50:30Z
生成时间（北京）：2026-12-21 08:50

概览：TRADE 1 / NEED_CONFIRM 0 / WAIT 1 / NO_TRADE 1 / ERROR 1

重点（TRADE / NEED_CONFIRM / WAIT）：
### nvda（US_STOCK · NVDA）· WAIT · WAIT_CONFIRMATION / LONG
- 理由：确认信号不足（等人工确认）
- 入场 140 / 止损 132 / 目标 152
- R:R 1.50（风险 5.71% · 目标 8.57%）
- 仓位 10.00% / 杠杆 2x / 置信度 0.62
- 参考模型：盈亏比 1.50 ｜ 保本胜率 40.0% ｜ 几何参考胜率 42.0% ｜ 止损概率 58.0% ｜ 期望 +0.05R ｜ 期望幅度 +0.30% ｜ 满 Kelly 2.0%（半 Kelly 1.0%）
- 闸门 APPROVE：APPROVED
- 缺失层：macro
- 波段命中：DONCHIAN_BREAKOUT/long
- 逐层：
  - L0 趋势：上升趋势
  - L0.5 市况：—（未评估）
  - L2 事件定价：—（未评估）
  - L3 燃料不对称：—（未评估）
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：—（未评估）
  - L4 资金面：—（未评估）
  - L5 赔率比：1.842 ≥ 门槛 1.5（通过）
  - L5 观察预警：观察预警 0 条
  - L6 确认信号：未通过（L6_NOT_CONFIRMED：确认信号不足（等人工确认））
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：l2

### rebar（COMMODITY · RB）· TRADE · TRADE / SHORT
- 理由：-
- 入场 3100 / 止损 3160 / 目标 2980
- R:R 2.00（风险 1.94% · 目标 3.87%）
- 仓位 25.00% / 杠杆 1x / 置信度 0.71
- 参考模型：盈亏比 2.00
- 闸门 APPROVE：APPROVED
- 缺失层：capital
- 波段命中：-
- 逐层：
  - L0 趋势：上升趋势（降级：这次没看宏观）
  - L0.5 市况：—（未评估）
  - L2 事件定价：—（未评估）
  - L3 燃料不对称：—（未评估）
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：—（未评估）
  - L4 资金面：—（未评估）
  - L5 赔率比：0.900 < 门槛 1.5（不通过）
  - L5 观察预警：—（未评估）
  - L6 确认信号：—（未评估）
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：组合缩放 0.60（PORTFOLIO_TOTAL_RISK）
- 备注：商品期货：只认主力连续

其余（NO_TRADE / ERROR）：
- btc（CRYPTO · BTCUSDT）· NO_TRADE · NO_TRADE / - · 原因 趋势不确认 · 闸门 APPROVE · 缺失层 macro, events, capital, fragility · 错误 -
- gold（METAL · XAUUSD）· ERROR · - / - · 原因 - · 闸门 - · 缺失层 - · 错误 DataSourceError: HTTP 500

口径与免责：
- 加密：funding=n/a、macro=n/a；L3 燃料 = volume_profile(proxy)（成交密集区代理，不是清算热图）。
- 美股：gex=n/a、etf=n/a、macro=n/a、funding=n/a；L3 燃料 = volume_profile(proxy)。
- 口径：默认阈值在 7-x 回测 FAIL（修正 R 基准后样本外最好 PF≈1.17）→ 本报告是待观察池 / 结构监控，不构成任何买卖建议。
- 商品期货：只认主力连续（RB0 / M0），不考虑换月，合约月份由人工处理。
- 参考模型（价位几何换算，不是胜率预测）：保本胜率 = 1/(1+盈亏比)；几何参考胜率 = 对数空间零漂移先到目标的概率；期望 = 胜率×盈亏比 − 止损概率；Kelly = 满 Kelly 截断到 [0,1]（半 Kelly 才考虑）。假设：零漂移 / 无成本 / 不看波动率。
```

## 三、逐层与参考模型（卡 9-27）

- `逐层`：15 层固定顺序（L0 趋势 … L11 组合）；有标签的写中文结论（含阈值对照），卡住的层写
  `未通过（原因码：中文）`，没走到的层写 `—（未评估）`——**不补假值**；
- `参考模型`：只按价位几何换算的参考值（**不是胜率预测**）——
  保本胜率 = `1/(1+盈亏比)`；几何参考胜率 = 对数空间零漂移先到目标的概率；止损概率 = `1 − 胜率`；
  期望(R) = `p·盈亏比 − (1−p)`；Kelly = 满 Kelly 截断到 `[0,1]`（半 Kelly 才考虑）；
- 免责：`MODEL_DISCLAIMER`（零漂移 / 无成本 / 不看波动率）随邮件尾部一起发。

## 四、时段口径（`services/email_digest.py`）

| 时间（北京，UTC+8） | 是否发 |
|---|---|
| 周一至周五 08:50 / 09:50 / … / 23:50 | **发**（每天 16 个 slot） |
| 周一至周五 00:00–08:49 | 不发 |
| 周六 / 周日全天 | 不发 |
| 同一 slot 内进程重启 | 不发（`data/state/digest_state.json` 的 `last_slot` 相同） |
| 取数 / 解析 / 发信失败 | 不记 slot，短睡 `--interval`（默认 180s）后重试 |
