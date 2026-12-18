# 卡 7-7 · 出场口径：目标顺延到「满足 R:R 的燃料区」+ 止损支持 ATR（关闭卡 7-6 §7.2 的结论）

- **状态**：✅ 已完成（2026-12-17）｜两处口径 + 三组 1h 复测（PF 0.20→0.91–0.95、OOS 首次转正，仍 FAIL）+ `batch27` 变异（114 / 104 killed / 9 复验 KILLED + 1 等价）
- **前置**：4-2（L8 `exit.py`）、7-5（校准脚手架 + 1h 数据）、7-6（`min_reward_risk` + R:R 闸门）
- **方案依据**：卡 7-6 §7.2（9 点全 0 成交 → 结构性 R:R ≈ 0.1–0.25）、§7.4（下一步就是目标/止损口径）；
  `docs/reports/card-7-5-timeframe-assessment.md` §6
- **预估**：1d（两处口径 + 单测 + 3 组 1h 复测 ≈ 8 分钟）

## 0. 问题（卡 7-6 的负结果，实测）

卡 7-6 把 R:R 闸门装上后，同一条 1h 数据（`sha 2ce44f6d…`，35424 根）**9 点网格全部 0 成交**，
连 `min_reward_risk=1.0` 也是 0 —— 而把闸门关掉（`min_reward_risk=0.0`）就**逐项复现卡 7-5** 的读数
（1482 笔 / PF 0.1993 / 期望 −1.24% / FAIL）。原因写得很清楚：

1. **目标太近**：`engine/layers/exit.py` 的止盈只取「**最近**一个」燃料区；24 桶 `volume_profile` 的
   最近一档通常只离现价 **0.2–0.4%**（不足 1 个桶宽），而 BTC 止损恒为 **2%** ⇒ R:R ≈ 0.1–0.25；
2. **止损太死**：只有 `params.stop_distance_pct`（固定 2%）一条路；
   契约里明明有 `stop_method: "TECHNICAL" | "ATR" | "FIXED"`、`atr_multiplier = 2.0`、
   `target_method = "NEXT_FUEL"`（`models/contracts.py:128-130`），**但 `src/` 里从没人读它们**（卡 4-1b 外置了、没接上）。

## 1. 目标 (Objective)

**并行改两处口径，各自跑一组 1h 复测**，看能不能把「能出成交」和「期望为正」同时拿回来：

- **杠杆 A（目标口径）**：止盈不再固定取「最近」燃料区，改为取**同侧第一个满足
  `距离 ≥ min_reward_risk × 止损距离` 的燃料区**；没有合格区时按 `max(2R, min_reward_risk)`
  合成目标（保留原 2R 回退，且必过闸门）；
- **杠杆 B（止损口径）**：真正把 `params.stop_method` 接上——
  `"TECHNICAL" / "FIXED"` = 现状固定 `stop_distance_pct`；`"ATR"` =
  `compute_atr_pct(bars) / 100 × params.atr_multiplier`；**K 线不足（< ADX+1 根）时回退固定距离并留痕 `ATR_FALLBACK`**；
- **只出证据**：BTC 的 `btc.json` 一个字段都不改（默认仍 `TECHNICAL` / 2%），要换口径只在复测命令上覆盖。

## 2. 修改范围 (In-Scope)

- 修改 `src/structure_sentinel/engine/layers/exit.py`：
  - 新增 `StopChoice(distance_pct, source)` + `choose_stop(params, bars)`（`source ∈ {"FIXED","ATR","ATR_FALLBACK"}`）；
  - `build_exit_plan` 增两个**带默认值**的可选参数：`thresholds=DEFAULT_THRESHOLDS`、`stop: StopChoice | None = None`
    （老调用方零改动）；目标按杠杆 A 选；
- 修改 `src/structure_sentinel/engine/pipeline.py`：调 `choose_stop` 再把 `stop` / `thresholds` 传进 L8；
  `reasoning["layer_8_exit"]` 从 `stop=…` 变为 `stop=…|FIXED`/`|ATR`/`|ATR_FALLBACK`（让「止损用了哪条口径」可审计）；
- 修改 `tests/test_engine_exit.py`：ATR / FIXED / ATR_FALLBACK 三态、目标顺延（最近区不够 R:R 时取更远那档）、
  2R 回退回归；
- 修改 `tests/test_engine_pipeline.py`：`layer_8_exit` 标签与「ATR 止损下 R:R 闸门能放行」的端到端用例；
- 修改 `scripts/calibrate.py`：新增 `--stop-method {TECHNICAL,FIXED,ATR}` 与 `--atr-multiplier FLOAT`
  （`replace(params, …)` 覆盖，**不写回 JSON**；写进报表 `meta` 让报告自证口径）；
- 修改 `scripts/mutmut_scope.py`：新增 `batch27`（`engine/layers/exit.py`；`engine/pipeline.py` 本体归已有的 `batch26`）；
- 新增 `docs/reports/card-7-7-btc-1h-target-a.md` / `.json`、`…-atr2.md` / `.json`、`…-atr3.md` / `.json`
  （三组复测：A = 固定止损 + 目标顺延；B1/B2 = ATR×2.0 / ATR×3.0 + 目标顺延）；
- 新增 `docs/reports/card-7-7-min-rr-grid.json`（三组复测共用的 3 点网格：`min_reward_risk ∈ {1.0,1.5,2.0}`；
  收窄网格的理由：卡 7-5/7-6 已证明 `odds`/`volume_multiplier` 轴只是「成交数旋钮」，本轮只扫新的 R:R 轴）；
- 新增 `docs/evidence/card-7-7-exit-target-stop-caliber.md`（`card_check.py` 生成）；
- 修改 `docs/architecture.md`：L8 行（止损/止盈口径）、§7.2 params 表标注 `stop_method` / `atr_multiplier` 已接上；
- 修改 `docs/task-cards/README.md`：加 7-7 行；`docs/reports/card-7-5-timeframe-assessment.md` §6 补一句指向卡 7-7。

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不改 `models/contracts.py`**（`stop_method`/`atr_multiplier`/`target_method` 已有；**不新增 Literal 取值**，`target_method` 保持 `"NEXT_FUEL"`）
- [ ] **不改 `data/instruments/*.json`**（BTC 默认仍 `stop_method=TECHNICAL`、`stop_distance_pct=0.02`）
- [ ] 不改 `Thresholds` 既有字段默认值；不改 §10.3 门槛；不改卡 7-6 的 `min_reward_risk=1.5` 与 R:R 闸门语义
- [ ] 不改 `execution/`、`app/`、`api/`、`backtest/`、`services/`、`services/adapters/`、`services/sources/`
- [ ] 不做多时间框架 / 跨周期（另卡）；不改 `history.py` / `backtest_inputs.py` / `calibration.py`
- [ ] 不引入 YAML / 新依赖；不写 `# pragma: no mutate`；不用 `skip` / `xfail` / `mock.patch`

## 4. 裁决 (Constraints)

- **D1｜目标选择（杠杆 A）**：在同侧燃料区（`fuel.zones` 里 `side` 与方向匹配、且价格在现价正确一侧）中，
  取**距离满足 `distance_pct / 100 ≥ min_reward_risk × 止损距离` 的最近一档**；没有合格档 →
  合成目标 `price × (1 ± max(TWO_R_MULTIPLIER, min_reward_risk) × 止损距离)`。
  依据：卡 7-6 的闸门要求 R:R ≥ `min_reward_risk`，目标侧先按同一门槛挑，闸门才会放行；
  `max(2R, …)` 保住既有「无燃料 → 2R」的行为（`tests/test_engine_exit.py::test_target_falls_back_to_two_r` 零改动）。
- **D2｜止损选择（杠杆 B）**：`stop_method == "ATR"` → `atr_pct / 100 × atr_multiplier`
  （`atr_pct` 来自 `market_state.compute_atr_pct`，单位是**百分比**，与 `stop_distance_pct` 的分数差 100 倍，
  代码里显式 `/ PERCENT`）；K 线不足（`< ADX_PERIOD + 1`）或 ATR 非正 → **回退 `stop_distance_pct`** 并标
  `ATR_FALLBACK`（不抛错：短序列在回测早期很常见，抛错会把整轮回测打断）。
- **D3｜口径必须可审计**：`reasoning["layer_8_exit"]` 追加来源标签（`FIXED` / `ATR` / `ATR_FALLBACK`）；
  报表 `meta` 记录 `stop_method` / `atr_multiplier`，让人不用读命令就知道这份报告用的是哪条口径。
- **D4｜不改生产默认**：`btc.json` 与 `InstrumentParams` 默认值零改动；口径切换只在复测命令上覆盖
  （D5 的老规矩：一次数据拟合不直接改系统行为）。
- **D5｜诚实交付**：三组复测都按 7-5 的三态判定，**仍 FAIL / INSUFFICIENT 就照写**；
  不许为了让某一组过线去调 `min_reward_risk` 网格以外的旋钮或改 §10.3 门槛。
- **D6｜架构**：`exit.py` 与 `pipeline.py` 不出现品种名、不 import 适配层/数据层（import-linter 强制）。

## 5. 验收标准 (Acceptance Criteria)

- [x] `stop_method="ATR"` 用 `atr_pct ÷ 100 × atr_multiplier`；K 线不足 → 回退固定距离（源标 `ATR_FALLBACK`） <!-- check: uv run pytest tests/test_engine_exit.py -q --no-cov -->
- [x] 目标取「同侧第一个满足 R:R 门槛的燃料区」；无合格档 → 合成 `max(2R, min_reward_risk)` 目标 <!-- check: uv run pytest tests/test_engine_exit.py -q --no-cov -k target -->
- [x] 无燃料区时仍是 2R 回退（既有用例零改动通过） <!-- check: uv run pytest tests/test_engine_exit.py -q --no-cov -k two_r -->
- [x] `layer_8_exit` 带口径标签；ATR 止损下 R:R 闸门能放行 <!-- check: uv run pytest tests/test_engine_pipeline.py -q --no-cov -k layer_8 -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 类型检查 / Lint / 分层契约 <!-- check: uv run mypy . -->
- [x] 引擎零品种名 <!-- check: uv run pytest tests/test_architecture.py -q --no-cov -->
- [x] 契约 / 品种参数 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/models/ data/instruments/ pyproject.toml uv.lock -->
- [x] 三组 1h 复测报表已归档（各含 `data_sha256` / `verdict` / `expectancy` / `stop_method`） <!-- check: uv run python -c "import pathlib,sys; names=('card-7-7-btc-1h-target-a.md','card-7-7-btc-1h-atr2.md','card-7-7-btc-1h-atr3.md'); ok=all(all(k in (pathlib.Path('docs/reports')/n).read_text(encoding='utf-8') for k in ('data_sha256','verdict','expectancy','stop_method')) for n in names if (pathlib.Path('docs/reports')/n).exists()); sys.exit(0 if ok else 1)" -->
- [ ] 变异 `batch27`：**114 个 / killed 104 / survived 10** → 9 个逐个复验 KILLED + 1 个等价（§7.3）；
      等价与本卡的「逐个复验」理由已记录（`_target_price__mutmut_15` 在 `sign ∈ {±1}` 时恒等）

## 6. 回退方案

`git checkout -- src/structure_sentinel/engine/layers/exit.py src/structure_sentinel/engine/pipeline.py scripts/calibrate.py`
（`build_exit_plan` 的新参数都带默认值；回退后行为回到卡 7-6 的现状：最近燃料区 + 固定 2% 止损 + R:R 闸门）。

## 7. 修订记录与验收数据（实现期）

### 7.1 行为变化

- **L8 目标（杠杆 A）**：`exit.py` 不再固定取「最近」燃料区，改为同侧**第一个**
  满足 `距离 ≥ min_reward_risk × 止损距离` 的区；无合格区 → 合成 `max(2R, min_reward_risk)` 目标
  （保住既有 2R 回退）。后果：卡 7-6 的**端到端拒绝**（最近区太近 → `NO_TRADE`）不再出现，
  `L8_REWARD_RISK_BELOW_MIN` 变成**防御性不变量**（直接测 `_exit_gate`）。
- **L8 止损（杠杆 B）**：真正读 `params.stop_method`：
  `TECHNICAL`/`FIXED` → `stop_distance_pct`（BTC 默认行为不变）；`ATR` →
  `compute_atr_pct(bars) ÷ 100 × atr_multiplier`；K 线 < 15 根 或 ATR ≤ 0 → 回退固定距离并标 `ATR_FALLBACK`。
- **审计标签**：`reasoning["layer_8_exit"]` 从 `stop=<价>` 变为 `stop=<价>|<FIXED|ATR|ATR_FALLBACK>`。
- **接口**：`build_exit_plan(request: ExitRequest)`（新增 `ExitRequest` dataclass —— 7 个关键字参数会触发
  `PLR0913`；流水线只算一次 `choose_stop` 再传进去，避免 ATR 重复计算）。
- **calibrate CLI**：新增 `--stop-method` / `--atr-multiplier`（**只覆盖本次运行，不写回 JSON**）；
  报表 `meta` 记 `stop_method` / `atr_multiplier` / `stop_distance_pct` 让报告自证口径。
- **不变**：`data/instruments/*.json`、`InstrumentParams` 与 `Thresholds` 的默认值、§10.3 门槛、
  `models/contracts.py`（零改动）。

### 7.2 三组 1h 复测（同一份数据 `sha 2ce44f6d…5293f` · 35424 根；网格 `min_reward_risk ∈ {1.0,1.5,2.0}`）

| 组 | 口径 | 选中 | 样本内 | 样本外 | verdict |
|---|---|---|---|---|---|
| **A** | 固定 2% 止损 + 目标顺延 | rr=1.0 | trades 674 / WR 0.4599 / PF **0.9260** / exp −0.0080 / MDD 0.0816 | 159 / 0.4591 / 0.9050 / −0.0106 | `FAIL`（PROFIT_FACTOR_BELOW_1_5, OOS_DEGRADED） |
| **B1** | ATR×2.0 + 目标顺延 | rr=2.0 | 644 / 0.3339 / 0.9101 / −0.0096 / 0.1011 | 160 / 0.3750 / 0.9631 / −0.0038 | `FAIL`（WIN_RATE_BELOW_45, PROFIT_FACTOR_BELOW_1_5） |
| **B2** | ATR×3.0 + 目标顺延 | rr=1.5 | 489 / 0.4049 / 0.9476 / −0.0071 / 0.0490 | 122 / **0.4754** / **1.1222** / **+0.0154** / MDD 0.0237 | `FAIL`（PROFIT_FACTOR_BELOW_1_5） |

**对照卡 7-5（同数据、默认阈值、最近区目标）**：PF **0.20**、期望 **−1.23%/笔**、MDD 18.4%、trades 1553。

**读法（诚实）**：

1. 两处口径把「结构性赢小亏大」**修掉了一大半**：PF 0.20 → **0.91–0.95**，期望 −1.23% → **−0.7~−1.3%/笔**，
   MDD 降到 5–13%；**但三组都没 PASS**（§10.3 要 PF >1.5、胜率 >45%）；
2. **样本外首次转正**（B2：OOS 期望 **+1.54%/笔**、PF 1.12、胜率 47.5%、MDD 2.4%，而且 `OOS_DEGRADED` 不再触发）
   —— 说明「方向」不是完全无效，**是成本/出场时点在吃收益**：显式成本 2+4 bps 双边 ≈ **0.12%/笔**，
   只能解释 −0.8%/笔 缺口的约 15%，剩下是**目标打到即离场**（没有 trailing / 分批）导致的赢小；
3. 选优结果不是单调旋钮：A 组选中 rr=1.0、B1 选 2.0、B2 选 1.5 —— 下一张卡**不要**再把 R:R 当主旋钮；
4. 下一张卡的候选（**另卡**，不在本卡）：**L8 的 trailing stop / 分批止盈**（把 B2 的正 OOS 兑现成 PF），
   或入场侧 L5/L6 收紧；以及做一次**成本敏感性**（0/2/4 bps）确认结论不被成本假设绑架；
5. 本卡**没有**把 `stop_method=ATR` 写回 `btc.json`（D4）：默认仍是 TECHNICAL/2%。

### 7.3 变异结果（`batch27`：`engine/layers/exit.py`）

`uv run python scripts/mutmut_scope.py --run batch27`（测试集 7 个文件，含 pipeline/fragility/fuel/trend/market_state）：

| 变异体 | killed | survived | 处理 |
|---|---|---|---|
| **114** | **104** | **10** | 9 个逐个复验 **KILLED**（补断言）+ **1 个等价** |

- **首轮 `survived=10` 全在 `_target_price`（6）与 `_is_profit_side`（4）**——都是 7-7 新写的函数，首轮断言没覆盖到：
  1. 边界 `>= required` 被改成 `>`：**浮点把边界抹平了**（`97/100-1` 得 `-0.030000000000000027`，`>` 仍为真）
     → 新增 `test_target_accepts_zone_exactly_at_reward_risk_floor`，用 2 的幂数值
     （`64 → 48`、止损 25%）让边界可判；
  2. `min(candidates, key=…)` 的 `key` 被置 `None` / 去掉 / 写成 `abs(zone.price + price)`
     → 新增 `test_target_picks_the_nearest_qualifying_zone`（**两档都合格**才看得出取最近，SHORT 侧杀 `+ price`）；
  3. `_is_profit_side` 的 `>`→`>=`、`<`→`<=`、`and`→`or`
     → 新增 `test_is_profit_side_matrix`（8 行：同侧/错边/方向反/**恰等于现价**四种情形）。
- **等价 1 个（记录理由）**：`_target_price__mutmut_15`（`(zone.price / price - 1.0) * sign` → `/ sign`）——
  本仓 `direction_sign` 只返回 `1.0` / `-1.0`，对这两个值 `x / s == x * s` 恒成立（`x/1=x`、`x/(-1)=-x`），
  逐字段输出相同。
- 复验方式同卡 7-5 §7.3.2：把 9 个变异体逐个施加回 `exit.py` → 跑测试 → 必须变红（**9/9 KILLED**，未杀死 0）。

### 7.4 未做（不在本卡）

- **不改 `exit.py` 的出场时点**（trailing stop / 分批止盈 / 时间止损口径）—— 见 §7.2 读法 4，另卡；
- **不改入场侧**（L5 赔率 / L6 确认阈值）与 §10.3 门槛；
- **不做多时间框架 / 跨周期**（`docs/reports/card-7-5-timeframe-assessment.md`）；
- **不把 ATR 或选中的 `min_reward_risk` 写回默认**（D4/D5）；`btc.json` 与 `InstrumentParams` 默认值零改动；
- **不做成本敏感性矩阵**（0/2/4 bps 三组）—— 只跑了一组显式成本（2+4 bps），敏感性留给下一张卡。

### 7.5 与 §2 的偏差 / 对既有测试的必要改动

1. 新增 `docs/reports/card-7-7-min-rr-grid.json`（§2 未列）：三组复测共用的 **3 点网格**；收窄理由见 §2。
2. 新增 `ExitRequest` dataclass（`exit.py`）：`build_exit_plan(request)` 从 5 个关键字参数收敛成 1 个
   （再加 `thresholds`/`stop` 会触发 ruff `PLR0913`）；`tests/test_engine_exit.py` 的调用点改用 `_request(...)` 构造器。
3. **改了卡 7-6 的三条端到端用例**（不可避免）：目标规则已保证 R:R ≥ `min_reward_risk`，
   「最近区太近 → NO_TRADE」这条路径**不可达**了：
   - `test_reward_risk_below_threshold_blocks` → `test_near_zone_is_skipped_and_two_r_target_is_synthesized`
     （同一份输入现在应 TRADE、目标合成 96.0、`layer_8_exit == stop=102.00|FIXED`）；
   - `test_reward_risk_threshold_comes_from_thresholds` → `test_exit_gate_uses_the_configured_threshold`
     （直接测 `_exit_gate`：1.5 放行 / 1.6 拒绝）；
   - `BLOCK_CASES["reward_risk"]` 删除（该输入现在会成交），并新增 `test_exit_gate_rejects_low_reward_risk`；
   **闸门本身保留、含义不变**（防御性不变量），阈值为 1.5：`test_reward_risk_boundary_passes`（97.0 正好 1.5R）零改动通过。

### 7.6 验收数据（本地）

- `uv run pytest -q` → **2013 passed**（分支覆盖 **99.57%**，阈值 97%）
- `uv run ruff check .` → `All checks passed!`；`uv run ruff format --check .` → 249 files already formatted
- `uv run mypy .` → **176 source files, 0 issue**
- `uv run lint-imports` → **11 kept, 0 broken**
- `coverage_guard --min 90` → 88 个文件全部 ≥90%；`diff_coverage --base origin/main` → 100%（可执行改动行 0：改动尚未提交）
- 变异 `batch27`：114 个 / killed 104 / survived 10 → **9 个复验 KILLED + 1 个等价**（§7.3）
- 证据：`docs/evidence/card-7-7-exit-target-stop-caliber.md`（`card_check.py --write-evidence --strict`）


