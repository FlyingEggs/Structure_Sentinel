# 卡 9-22 样例：一次模拟触发的提醒邮件

> 生成方式：**离线模拟**（`services.alerting.parse_rows` → `tier_alerts` → `render_email`），
> 不连 SMTP、不发信；输入行形状与 9-17 `scripts/watchlist_report.py --out-json` 的 `instruments[]` 一致。
> 逐字复现见 `tests/test_services_alerting.py::test_render_email_subject_and_body_verbatim`。

- 生成时间（UTC）：2026-12-20T05:00:00Z
- 触发条数：1（`nvda`：首次 → `TRADE`）
- 冷却：120 分钟（`--cooldown-minutes` 默认值）

## 一、邮件标题

```text
[Structure_Sentinel] 触发提醒 1 条 · nvda
```

## 二、邮件正文

```text
Structure_Sentinel 实时提醒
生成时间（UTC）：2026-12-20T05:00:00Z

### nvda：首次 → TRADE
- 决策：TRADE / 方向：LONG
- 入场 140 / 止损 132 / 目标 152
- R:R 1.50（风险 5.71% · 目标 8.57%）
- 闸门 APPROVE：APPROVED
- 缺失层：macro
- 备注：l2

免责与口径：
- 加密：funding=n/a、macro=n/a；L3 燃料 = volume_profile(proxy)（成交密集区代理，不是清算热图）。
- 美股：gex=n/a、etf=n/a、macro=n/a、funding=n/a；L3 燃料 = volume_profile(proxy)。
- 口径：默认阈值在 7-x 回测 FAIL（修正 R 基准后样本外最好 PF≈1.17）→ 本报告是待观察池 / 结构监控，不构成任何买卖建议。
- 商品期货：只认主力连续（RB0 / M0），不考虑换月，合约月份由人工处理。
```

## 三、只有「跃迁」才提醒（D1）

| 情形 | 是否产事件 |
|---|---|
| 首次落在 `TRADE` / `NEED_CONFIRM` | 是 |
| `WAIT` → `TRADE`（或 `NEED_CONFIRM`） | 是 |
| `TRADE` → `TRADE`（同档未变） | 否 |
| `WAIT` / `NO_TRADE` / `ERROR`（任何跃迁） | 否（只更新 state 供下次比较） |
| 跃迁但距上次提醒 < `--cooldown-minutes` | 否（冷却） |
| 跃迁且已过冷却 / 上次时间不可解析 | 是 |

## 四、发信失败不丢事件

1. 第一轮：跃迁成立 → `send` 抛 `OSError` / `SMTPException` → `logging.warning`（只记 `type(exc).__name__`，**不含密码**）
   → state 里**保留旧 tier**、不写 `last_alert_at`；
2. 第二轮：同一条跃迁仍成立（旧 tier ≠ 新 tier）→ 重发 → 成功后写 `last_alert_at` 并推进 tier。

复现见 `tests/test_monitor.py::test_run_cycle_mail_failure_keeps_event_for_next_round`。

## 五、`--no-mail` 冒烟输出

一轮内若产生事件，`--no-mail` 只把标题打到 stdout（不读 SMTP 环境变量、不发信）：

```text
[no-mail] [Structure_Sentinel] 触发提醒 1 条 · nvda
```
