# 卡 9-55 · 扫荡候选卡接线：monitor 观察提醒区 + digest 观察段（**只加展示**）

- **状态**：📝 待批准（2026-12-25 由卡 9-52 §8 修订 1 拆出）
- **前置**：9-52（`sweep_relay` 三态 + `render_reminder`）、9-22（monitor 冷却）、9-26/9-33（digest）
- **预估**：0.5d

## 0. 背景（为什么单独一卡）

9-52 已交付 `services/sweep_relay.py`（三态 + 候选卡渲染）与 `scripts/sweep_reminder.py`（可运行入口）；
把它们塞进 **9-22 monitor** 与 **9-26 digest** 还需要：这两处现在**只吃 `latest.json` 的行**
（`run_cycle` 读 `run_report` 的输出、`render_digest` 读 `InstrumentRow`），**没有 K 线与资金面**。
要在「观察区」放候选卡，就得给它们**逐品种取 bars + `free_funding()`**（新增注入点 + 渲染层契约测试）。

## 1. 目标

1. `scripts/monitor.py`：`run_cycle` 增**观察提醒区**（复用 9-22 冷却；只对 `tier ∈ {TRADE, NEED_CONFIRM}`
   或最近 10 根内有扫荡的品种取 bars，控制请求数）；候选卡用 `sweep_relay.render_reminder` 的**原样三行**；
2. `services/email_digest.py`：`render_digest` 增「观察」段（**只加**，不改既有段与金标）；
3. 文案硬约束不变（D3）：候选 / 三态 / 9-51 无统计优势；
4. 不做：不进 `decision/gate/tier`；不发「立即入场」；不改 `engine/**`、不改阈值。

## 2. 修改范围 (In-Scope)

- [ ] `scripts/monitor.py`（观察提醒区 + 注入 point：bars 取数 / 资金面，便于单测）
- [ ] `src/structure_sentinel/services/email_digest.py`（观察段）+ 既有 digest 金标测试同步
- [ ] 测试：`tests/test_monitor.py` / `tests/test_services_email_digest.py`（新观察段契约）
- [ ] 本卡 + 证据 + README

## 3. 非任务范围 — 绝对不要碰

- [ ] 不改 `engine/**`、`execution/**`、`services/thresholds.py`、`services/evidence.py`
- [ ] 不改 9-52 的三态口径与文案（只能调用 `render_reminder`）
- [ ] 不加依赖、不接付费源

## 4. 裁决（待批准时确认）

- **D1｜只加展示**：观察区不改变 tier / decision / gate；
- **D2｜请求预算**：每轮最多取 `OBSERVE_TOP_N`（如 10）个品种的 bars + 资金面，其余不取（避免 90 品种打爆）；
- **D3｜冷却**：同一品种同一档位（kind×side）在 `cooldown` 内只提醒一次（复用 9-22 机制）。

## 5. 验收标准（待批准后补齐 `<!-- check: ... -->`）

- [ ] monitor 观察区契约（含冷却与预算上限）；[ ] digest 观察段契约（既有段零改动）；
      [ ] 引擎/闸门/阈值零改动；[ ] lint/format/mypy/lint-imports/全量测试通过

## 6. 回退方案

删两处观察区代码 + 新测试；引擎零改动，回退无副作用。

## 7. 读数（实现期回填）

## 8. 修订记录

- 2026-12-25 立项（由卡 9-52 §8 修订 1 拆出）：只加展示、带预算上限与冷却；开卡待批准。
