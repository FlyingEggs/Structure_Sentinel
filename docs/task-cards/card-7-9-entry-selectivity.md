# 卡 7-9 · 入场侧选择性：在 7-8 出场口径下重扫 L5/L6 阈值

- **状态**：✅ 已完成（2026-12-17）｜**已按修正 R 基准重跑**（见 §7.2 警示）：`volume_multiplier` 收紧反而降 PF（4.0 档 0.87–0.91）；`odds_threshold=2.0` 样本内最好（PF 1.0972）但 OOS 1.0868 < 7-8 的 1.1753 → **FAIL / 不采纳**
- **前置**：7-5（校准脚手架 + 1h 数据）、7-6（R:R 闸门）、7-7（目标/止损口径）、7-8（trailing + 成本敏感性）
- **方案依据**：卡 7-8 §7.2 读法 3（最佳点 `min_reward_risk=2 / trail_trigger_r=1 / ATR×3`：样本内 PF 1.0410、
  **样本外 PF 1.2582 / 期望 +2.68%**，仍 **FAIL**）＋ §7.3 读法 1（成本 2/4 bps 把期望从 +1.54% 打到 +0.46%，
  毛优势只有 ~0.5%/笔 ⇒ **少做几笔、但每笔更强**是唯一还没在 7-8 口径下重扫过的杠杆）
- **预估**：0.5d（只改网格常量 + 9 点复测 ≈ 8 分钟 + 报表/证据）

## 0. 问题（卡 7-8 的数据指到这里）

- 7-8 把样本外 PF 抬到 **1.2582**（历史最好），但离 §10.3 的 **PF > 1.5** 还差 ~20%；
- **入场侧阈值自 7-5 之后没在同一口径下重扫过**：
  - `odds_threshold`（L5：`fuel.asymmetry_ratio` 按方向折算的比值，`< 阈值` → `L5_ODDS_BELOW_THRESHOLD`，见
    `engine/pipeline.py::_resolve_direction`）；
  - `volume_multiplier`（L6：确认窗口最后一根量能必须 `≥ 基线均量 × 倍数`，见
    `engine/layers/confirmation.py::evaluate_confirmation`）；
  - （`bars_confirmation` 是确认窗口长度，本卡先不动，避免一次混三个轴）；
- 卡 7-5 的网格里 `volume_multiplier` 1.5 → 2.0 把成交从 1553 压到 810/714、**期望仍负** ——
  但那是「目标取最近燃料区 + 固定 2% 止损」的旧出场口径；7-7/7-8 换了出场口径之后，L6 收紧的边际效果未知。

## 1. 目标 (Objective)

**零业务代码改动**（只改校准网格常量 + 报表）回答一个问题：
在 7-8 的出场口径下，收紧 L5/L6 的选择性能否把样本外 PF 从 1.26 推到 §10.3 的 1.5？

## 2. 修改范围 (In-Scope)

- 修改 `src/structure_sentinel/services/thresholds.py`：**只改 `CALIBRATION_GRID`**，换成 9 点
  `odds_threshold(1.2, 1.5, 2.0) × volume_multiplier(1.5, 2.5, 4.0)`，并把 7-8 的出场口径**钉成单值轴**
  `min_reward_risk: (2.0,)`、`trail_trigger_r: (1.0,)`（⇒ 9 点共用同一出场口径，只动入场侧）。**任何阈值默认值不动**
- 修改 `tests/test_backtest_calibration.py`：`test_acceptance_thresholds_are_frozen` 的 `DEFAULT_GRID` 断言同步
- 新增 `docs/reports/card-7-9-entry-grid.json`（网格自证）
- 新增 `docs/reports/card-7-9-btc-1h-entry.md` / `.json`（9 点复测，`--stop-method ATR --atr-multiplier 3`，2/4 bps）
- 新增 `docs/evidence/card-7-9-entry-selectivity.md`（`card_check.py --write-evidence` 生成）
- 修改 `docs/task-cards/README.md`：加 7-9 行 + 建议顺序
- 修改 `docs/reports/card-7-5-timeframe-assessment.md` §6：补一句指向本卡读数
- 修改 `docs/architecture.md` §7.4：`CALIBRATION_GRID` 当前 3 轴的说明（若原处有写）

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不改任何业务代码语义**：`engine/`、`backtest/`（除测试快照）、`models/`、`execution/`、`services/` 其余文件零改动
- [ ] **不改任何阈值默认值**（`odds_threshold=1.5`、`volume_multiplier=1.5`、`min_reward_risk=1.5`、`trail_trigger_r=0.0` 保持原样）
- [ ] **不改 §10.3 门槛**（45% / 1.5 / 20% / 1095 天）
- [ ] 不做分批止盈/分段离场（另卡，需契约）；不扫 `trail_distance_r`（避免混轴过拟合）
- [ ] 不动 `bars_confirmation`（留到下一轮）
- [ ] 不引入依赖 / YAML；不使用 `skip` / `xfail` / `mock.patch` 改语义

## 4. 裁决 (Constraints)

- **D1｜固定出场口径**：`min_reward_risk=2.0`、`trail_trigger_r=1.0` 写成**单值轴**进网格，9 个点共用同一出场口径；
  止损口径用命令行的 `--stop-method ATR --atr-multiplier 3`（**不写回** `data/instruments/btc.json`）。
- **D2｜样本不足要如实暴露**：`volume_multiplier=4.0` 可能把样本内成交压到 `MIN_TRADES=20` 以下 → 该点会被
  `INSUFFICIENT` 正确判出；**不许为了点数好看临时放宽门槛**。
- **D3｜诚实判定**：仍 FAIL 就写 FAIL、不采纳为默认；即便某点 PASS，也只进报表，改默认必须另开卡（沿用 7-5 D5）。
- **D4｜可比性**：同一份数据（`sha 2ce44f6d…5293f`，35424 根 / 1476 天）、同一成本（2/4 bps）、同一 ATR×3，
  与 7-5/7-6/7-7/7-8 的读数是同一把尺子。
- **D5｜过拟合护栏**：选优仍按「样本内期望最高 → 成交数 → 键序」，判定看**样本外**；若出现「样本外变好、样本内不动」，
  在 §7 明确写「不可采纳」。

## 5. 验收标准 (Acceptance Criteria)

- [x] 网格是 9 点：`odds_threshold` 3 档 × `volume_multiplier` 3 档，且 `min_reward_risk` / `trail_trigger_r` 为单值轴（按**归档的网格文件**核对——`CALIBRATION_GRID` 已被卡 7-10 换成 6 点，见 §7.3） <!-- check: uv run python -c "import json,pathlib; g=json.loads(pathlib.Path('docs/reports/card-7-9-entry-grid.json').read_text(encoding='utf-8')); assert len(g['odds_threshold'])==3 and len(g['volume_multiplier'])==3 and len(g['min_reward_risk'])==1 and len(g['trail_trigger_r'])==1 and 3*3*1*1==9" -->
- [x] 阈值默认值一个不动 + `DEFAULT_GRID` 冻结快照同步 <!-- check: uv run pytest tests/test_backtest_calibration.py -q --no-cov -k "frozen or untouched" -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 类型检查 / Lint / 分层契约 <!-- check: uv run mypy . -->
- [x] 引擎零品种名、契约/执行层/依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/execution/ pyproject.toml uv.lock -->
- [x] 9 点复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `odds_threshold` / `volume_multiplier`） <!-- check: uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-7-9-btc-1h-entry.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('data_sha256','verdict','expectancy','odds_threshold','volume_multiplier')) else 1)" -->
- [ ] 本卡不改业务代码 ⇒ **当轮未新增 mutmut batch**（只改网格常量）；**注意**：卡 7-10 之后 `batch29` 已加入 `mutmut_scope.py`，本项的历史断言（"batch29 不存在"）已不适用 ⇒ 保留记录、不再勾选（见 §7.3）

## 6. 回退方案

`git checkout -- src/structure_sentinel/services/thresholds.py tests/test_backtest_calibration.py docs/architecture.md`
（只是网格常量 + 快照；报表与证据删除即可）。

## 7. 修订记录与验收数据（实现期）

### 7.1 改了什么

- `services/thresholds.py::CALIBRATION_GRID`：`min_reward_risk(2.0,)`、`trail_trigger_r(1.0,)`（**单值轴**，钉住 7-8 的出场口径）
  × `odds_threshold(1.2, 1.5, 2.0)` × `volume_multiplier(1.5, 2.5, 4.0)` = **9 点**；
- `tests/test_backtest_calibration.py::test_acceptance_thresholds_are_frozen` 的 `DEFAULT_GRID` 快照同步；
- 新增 `docs/reports/card-7-9-entry-grid.json`（复测用的网格自证）与 `docs/reports/card-7-9-btc-1h-entry.{md,json}`；
- **业务代码零改动、阈值默认值零改动、未新增 mutmut batch**。

### 7.2 1h 复测读数（9 点，`min_reward_risk=2 / trail_trigger_r=1` 固定，ATR×3，2/4 bps）

> ⚠️ **2026-12-17 重跑（修正 R 基准缺陷后）**：卡 7-10 实现期发现 `next_trailing_stop` 用「当前止损」算 R 的缺陷
> （见卡 7-10 §7.5.1）。本卡的网格把 `trail_trigger_r=1.0` 钉成单值轴，所以**整张表都受该缺陷影响** ⇒
> 下表为**修正后**重跑；旧读数作废（旧结论「L6 收紧提升 PF」也被推翻）。

`docs/reports/card-7-9-btc-1h-entry.{md,json}`、网格 `docs/reports/card-7-9-entry-grid.json`；
`data_sha256=2ce44f6d…5293f`、`rows=35424`、`span_days=1476.00`、`thresholds_hash=7d1ef4cc…05b4`。

| `odds_threshold` | `volume_multiplier` | 样本内 trades / WR / PF / expectancy / MDD |
|---|---|---|
| 1.2 | 1.5 | 526 / 0.4962 / 1.0510 / 0.0058 / 3.74% |
| 1.2 | 2.5 | 257 / 0.4825 / 1.0066 / 0.0008 / 5.08% |
| 1.2 | 4.0 | 80 / 0.4875 / 0.8841 / −0.0167 / 3.36% |
| 1.5 | 1.5 | 514 / 0.4961 / 1.0706 / 0.0081 / 3.46% |
| 1.5 | 2.5 | 246 / 0.4715 / 0.9776 / −0.0027 / 5.49% |
| 1.5 | 4.0 | 77 / 0.4935 / 0.9059 / −0.0134 / 3.29% |
| **2.0** | **1.5**（选中） | 506 / 0.4980 / **1.0972** / **0.0113** / 5.04% |
| 2.0 | 2.5 | 231 / 0.4675 / 0.9801 / −0.0024 / 5.86% |
| 2.0 | 4.0 | 73 / 0.4932 / 0.8673 / −0.0192 / 3.94% |

`chosen: min_reward_risk=2, odds_threshold=2, trail_trigger_r=1, volume_multiplier=1.5`
→ 样本内 506 笔 / WR 0.4980 / PF 1.0972 / expectancy 0.0113 / MDD 5.04%；
→ **样本外 129 笔 / WR 0.5349 / PF 1.0868 / expectancy 0.0092 / MDD 4.49%**；
`verdict: FAIL`（唯一原因 `PROFIT_FACTOR_BELOW_1_5`），`audit_verdict: PASS`。
（`expectancy` 单位账户币种/笔，≈ 每笔净收益 ÷10；见卡 7-10 §7.5.2。）

读法（四条）：

1. **口径自洽的交叉验证**：表中 `odds_threshold=1.5, volume_multiplier=1.5` 那行（514 笔 / 0.4961 / PF 1.0706 /
   0.0081）与卡 7-8 重跑后的选中点**逐字段相同** ⇒ 两张表用的是同一把尺子（同数据/同成本/同 ATR×3）。
2. **`volume_multiplier` 收紧**在新 R 基准下**变差**（旧读数说变好，是 R 漂移的假象）：
   1.5 → 2.5 时 PF 从 1.05–1.10 掉到 0.98–1.01，→ 4.0 掉到 0.87–0.91；成交数从 506–526 砍到 231–257（2.5）与 73–80（4.0）。
   ⇒ 高量能门槛把「大阳/大阴线后的延续」这类赢家筛掉了，不是提高质量。
3. **`odds_threshold=2.0` 略好**（IS PF 1.0972 vs 1.0706@1.5、vs 1.0510@1.2），但样本外只有 **1.0868** < 7-8 的 1.1753
   ⇒ 按 D5 **不采纳**（`odds_threshold` 保持 1.5）。
4. **`volume_multiplier=4.0` 过度收紧**：PF 0.87–0.91、成交 73–80 笔，三档里最差。

**结论（本卡，修正后）**：入场侧阈值（L5 `odds_threshold` / L6 `volume_multiplier`）在修好 R 基准的口径下**同样**不能把
PF 推到 §10.3 的 1.5（最好样本外 1.0868 < 1.1753）。**阈值旋钮已扫完**。

### 7.3 偏差与说明

- §2 里写的「修改 `docs/architecture.md` §7.4（若原处有写网格）」：核对后 `architecture.md` **并没有列出
  `CALIBRATION_GRID` 的具体内容**（只有 §10.3 一句「`scripts/calibrate.py` 跑网格并落报表」），⇒ **该文件零改动**；
- 新网格的 4 个键都是 `Thresholds` 已有字段（无新阈值），所以**没有改动任何默认值**、也没有新增 mutmut batch；
- 网格为了把 7-8 的出场口径钉住，加了两个单值轴（`min_reward_risk: (2.0,)`、`trail_trigger_r: (1.0,)`），
  因此报表每行会打印 4 个键（比 7-8 的 3 键长），属预期。
- **后续覆盖（2026-12-17，卡 7-10）**：`CALIBRATION_GRID` 已换成 7-10 的 6 点（分批止盈），`mutmut_scope.py` 也新增了
  `batch29`；因此本卡 §5 里「网格是 9 点（查 `CALIBRATION_GRID`）」与「不新增 mutmut batch（查 `batch29` 不存在）」
  两条**历史断言**已不成立 —— 前者改为**核对归档网格文件** `docs/reports/card-7-9-entry-grid.json`，后者保留为未勾选记录。
  本卡的读数（§7.2）本身是归档在 `docs/reports/card-7-9-btc-1h-entry.{md,json}` 里的，不受影响；但它**在 R 基准修正后重跑过**。
