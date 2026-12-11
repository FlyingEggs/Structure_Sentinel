# 卡 4-10 · LiveTrader 与实盘灰度（**高风险，需二次批准**）

- **状态**：**禁止直接开工** —— 需单独评审会 + 明确批准 + 真实资金额度
- **前置**：4-3、4-6、4-7（回测达标）、4-4（L9/L10 生效）
- **方案依据**：`docs/architecture.md` §9 §12
- **红线**：本卡默认**不落地**。任何一行实盘代码都必须在评审通过后、在独立分支上开发。

## 1. 目标
在纸交易与回测均达标后，把 `PaperTrader` 替换为 `LiveTrader`，用最小仓位验证真实链路（滑点、延迟、手续费、部分成交），
并保留全部人工确认节点与合规闸门。

## 2. 准入门槛（**必须先全部满足**，否则不得开工）
- [ ] 卡 4-3/4-4/4-6/4-7 全部完成并通过验收
- [ ] 回测：≥3 年数据，胜率 >45%、盈亏比 >1.5、MDD <20%、样本外 20% 不显著劣于样本内
- [ ] 纸交易：≥50 笔，滑点 <0.1%，信号延迟 <5s
- [ ] 合规：目标品种 `compliance_status` 为 `FREE`，或 `REPORT_REQUIRED` 且已报备（`programmatic_report_filed=true`）
- [ ] 风控：`max_risk_per_trade_pct ≤ 0.01`（实盘首月减半）、`max_leverage ≤ 2`
- [ ] 人工确认：首笔、大仓位（>5%）、合规变更、黑天鹅窗口、解除冷却五类节点全部接入

## 3. 修改范围（In-Scope，评审通过后填细）
- [ ] 新增 `execution/live_trader.py`（`live=True` 显式开关 + 二次确认令牌）
- [ ] 新增 `execution/reconcile.py`（成交回报对账：预期 vs 实际，差异即熔断）
- [ ] 新增 `data/state/live_orders.jsonl`（实盘指令与回报，可回放）
- [ ] 新增 `tests/test_live_trader_dry_run.py`（只测 dry-run，不发真实请求）

## 4. 非任务范围（Out-of-Scope）
- [ ] 不做多账户/资金划转
- [ ] 不做杠杆自动提升
- [ ] 不做无人值守（信号仍需人工确认）
- [ ] 不接入任何未在评审中列明的交易所 API

## 5. 验收标准（评审通过后生效）
- [ ] dry-run 模式：`LiveTrader.execute()` 不发网络请求（用 `MockTransport` 断言零调用）
- [ ] 对账：模拟部分成交 → 触发 `RECONCILE_MISMATCH` 熔断并停止后续下单
- [ ] 合规：`REPORT_REQUIRED + 未报备` → 拒绝，且**不可通过参数绕过**
- [ ] 单笔风险超限 → 拒绝（不是降仓，而是拒绝并告警）
- [ ] 实盘首周：每日人工复盘记录归档到 `data/state/review-YYYYMMDD.md`

## 6. 回退方案
`live=False` 为默认值；实盘开关需环境变量 + 状态文件双重确认。回退 = 关闭开关 + 撤销 API key。
