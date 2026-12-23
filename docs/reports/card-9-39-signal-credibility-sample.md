# 卡 9-39 样例 · 信号可信度（数据完整性折扣）· 2026-12-23

- **输入**：`data/state/latest.json`（26 个注册表品种，与 9-33/9-36 D 的日报同源）
- **口径**：`赔率置信度 = min(1, 赔率/3)`（引擎原样，未改）；`信号可信度` 由 `data_gaps` / `notes` / `reasoning` 推导
  （`capital` 缺 + L3 代理 → `SPECULATIVE ×0.30`；缺 ≥2 层或 L3 代理 → `LOW ×0.45`；缺 1 层 → `MEDIUM ×0.70`；齐全 → `HIGH ×1.00`）
- **命令**：`uv run python -c "…parse_report + signal_credibility…"`（只读本地 JSON，不联网）

## A. 分档 × 评级（26 个品种）

| tier | 评级 | 数量 |
|---|---|---|
| TRADE | **SPECULATIVE** | **4** |
| WAIT | HIGH | 2 |
| WAIT | SPECULATIVE | 6 |
| NO_TRADE | HIGH | 2 |
| NO_TRADE | SPECULATIVE | 8 |
| ERROR | HIGH | 4 |

## B. 4 个 TRADE 的对照（用户诊断的正是这几行）

| 品种 | tier | decision | 赔率置信度（引擎） | 信号可信度 | 折扣 | 参考置信度 | 证据完整度 | 缺口 | 建议 |
|---|---|---|---|---|---|---|---|---|---|
| bnb | TRADE | TRADE | **1.00** | **SPECULATIVE** | ×0.30 | **0.30** | 0/3 | L4 资金面 / L3.6 脆弱性 / L3 代理 | 仅候选（不下单） |
| eth | TRADE | TRADE | **1.00** | **SPECULATIVE** | ×0.30 | **0.30** | 0/3 | L4 资金面 / L3.6 脆弱性 / L3 代理 | 仅候选（不下单） |
| mstr_b | TRADE | TRADE | **1.00** | **SPECULATIVE** | ×0.30 | **0.30** | 0/3 | L4 资金面 / L3.6 脆弱性 / L3 代理 | 仅候选（不下单） |
| zec | TRADE | TRADE | **1.00** | **SPECULATIVE** | ×0.30 | **0.30** | 0/3 | L4 资金面 / L3.6 脆弱性 / L3 代理 | 仅候选（不下单） |

- **四个 TRADE 的 `confidence` 全是 1.00，但证据完整度是 0/3**（L4 无数据、L3.6 SKIPPED、L3 走 volume_profile 代理）。
  评级口径下它们不再是「可执行 TRADE」，而是 **`SPECULATIVE` = 仅候选（不下单）**。
- 对照组：`googl / msft`（WAIT）三层齐全 → `HIGH`（×1.00，不改动）；说明评级不是「一律降级」。

## C. 邮件里的前后对照（`render_digest`）

改前（一、总结 + 卡片）：

```text
- 入场（TRADE）4 个：bnb（CRYPTO · BNBUSDT）、…
### bnb（CRYPTO · BNBUSDT）· TRADE · TRADE / SHORT
- 仓位 10.00% / 杠杆 3x / 置信度 1.00
```

改后：

```text
- 数据完整性提示：入场信号评级 SPECULATIVE（缺层导致可信度折扣；SPECULATIVE = 仅候选、不建议直接执行）
- 入场候选（TRADE）4 个：bnb（CRYPTO · BNBUSDT）[SPECULATIVE]、…
### bnb（CRYPTO · BNBUSDT）· TRADE · TRADE / SHORT
- 仓位 10.00% / 杠杆 3x / 置信度 1.00（赔率口径 min(1, 赔率/3)）
- 信号可信度 SPECULATIVE（折扣 ×0.30 · 建议 仅候选（不下单）） · 参考置信度 0.30
- 证据完整度 0/3（缺：L4 资金面, L3.6 脆弱性, L3 代理）
```

- **顺序**：先「数据完整性提示」再点名（用户要求「先看到数据不完整，再看到信号」）。
- **未动**：引擎 `confidence`（仍 1.00）、`decision`/`tier`（仍 TRADE）、闸门、AI 段。
