# 卡 9-11 · L3.6 阈值的分布口径实测（不改默认值）

- **状态**：✅ 已完成（2026-12-19）｜BTC 1h（1,416 个 100 根窗口样本）实测：`compression ≤15` 触发 **21.26%**（目标 ~15% → 偏松，`≤10` 为 15.89%）、`deviation ≥95` **6.14%**（目标 ~5% ✅）；`crowding` 未测、`decay_multiplier` 非阈值 → **不改默认**，建议另卡
- **前置**：7-3 / 7-4（L3.6 与 `fragility_metrics`）、7-5（§10.3 口径）、9-6（回放无 fragility 输入）、9-8 / 9-9（deviation / metrics）
- **预估**：0.5d（只出报告；**零代码改动**）

## 0. 问题

卡 7-4 §5 的三个分位阈值（`fragility_compression_below=15`、`fragility_crowding_above=90`、
`fragility_deviation_above=95`）都是**未校准假设值**；`fragility_decay_multiplier=1.0` 只留标签。
9-6 已证明回放（`services/backtest_inputs`）**不产生 fragility 输入** → `calibrate.py` 的收益口径网格无法校准它们；
能做的只有「**分布口径**」（按目标触发频率核阈值）——本卡做这件事。

## 1. 目标

用真实 BTC 1h bars（生产同口径：窗口 100 根、同一个 `fragility_metrics` 函数）统计
`compression_percentile` / `deviation_percentile` 的分布与默认阈值下的**触发率**，与卡 7-4 §5 的设计目标对照，
给出「保留 / 建议调整」的结论；**不改任何默认值**。

## 2. 修改范围 (In-Scope)

- [ ] 新增 `docs/reports/card-9-11-fragility-threshold-distribution.md`：方法（复算代码可直接粘贴）、分布表、触发率 vs 目标、结论；
- [ ] `docs/task-cards/README.md`：索引加 9-11 行
- [ ] 本卡 + 证据

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改 `services/thresholds.py` 默认值**（改默认牵动金标/回测结论 → 另卡）
- [ ] 不改 `engine/**`、`models/**`、`services/**`、`scripts/**`、`data/**`
- [ ] 不跑 `calibrate.py` 网格（9-6 已证明 inert）；不补 `crowding` 实测（需 metrics 多日拉取 → 另卡）

## 4. 裁决 (Constraints)

- **D1｜口径必须与 live 一致**：样本 = 100 根窗口（= `bars_required`）、调用 `fragility_metrics` 的原函数，不自写公式；
- **D2｜样本要足够**：35,496 根、步长 25 → 1,416 个样本（>1000）；
- **D3｜结论只出报告**：不把「建议值」写进代码；
- **D4｜数据指纹进报告**：rows / 时间范围 / sha256（与 9-6 同一份 `btc_1h.csv`）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 只动文档（`src/` 零改动） <!-- check: git diff --quiet -- src/ pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过 <!-- check: uv run pytest -q -->
- [ ] 变异：本卡不改 `src/`，无批次

## 6. 回退方案

删除 `docs/reports/card-9-11-fragility-threshold-distribution.md`、本卡与证据；其余零改动。

## 7. 修订记录与验收数据（实现期）

### 7.1 实测摘要（详见报告）

| 项 | 默认 | 设计目标 | 实测 | 结论 |
|---|---|---|---|---|
| `fragility_compression_below` | 15.0 | ~15% | **21.26%**（`≤10` → 15.89%） | ⚠️ 偏松；建议值 ≈10（另卡改 + 同步金标） |
| `fragility_deviation_above` | 95.0 | ~5% | **6.14%**（`≥90` 11.02%） | ✅ 保留 |
| `fragility_crowding_above` | 90.0 | ~10% | 未测（需多空比历史） | ⚠️ 另卡 |
| `fragility_decay_multiplier` | 1.0 | 只留标签 | 非阈值；回放无 fragility 输入 | 维持 1.0 |

- 样本：`btc_1h.csv`（35,496 行，2022-12-01..2026-12-19，sha256 `f4cee574…`），窗口 100 / 步长 25 → **1,416** 样本；
- 两个分位序列均近似均匀（mean ≈ 50.2 / 51.0）→ 实现无系统偏斜（自洽性检查通过）。

### 7.2 验证数据

- 仅新增文档：`docs/reports/card-9-11-fragility-threshold-distribution.md` + 本卡 + README 行 + 证据（`src/` 零改动）；
- 全量 `uv run pytest -q`：**2851 passed / 分支覆盖 99.60%**；`ruff check .` / `ruff format --check .` /
  `mypy .` / `lint-imports`（11 kept, 0 broken）全绿；
- `card_check --card docs/task-cards/card-9-11-fragility-threshold-distribution.md --strict --write-evidence`：**7/7 PASS**。
