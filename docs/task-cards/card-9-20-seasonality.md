# 卡 9-20 · 商品季节性统计（月份效应，仅参考注释）

- **状态**：✅ 已完成（2026-12-20；`services/seasonality.py` 115 stmts / 24 branches **100%**；真实读数 RB0/M0 各 12 个月（样本 16–17 ≥ 5）；全量 3265 passed / 99.64%；`batch52` 见 §7.4）
- **前置**：9-13（新浪商品期货日线，RB0 自 2009、M0 自 2006）、9-19（品种池，可选）
- **预估**：0.5d

## 0. 背景（用户 2026-12-20 的诉求）

> 同时商品期货要考虑季节，供应和消费需求端的情况。

核查结论：全仓库搜 `season/季节` = **0 处**——系统**没有**季节性模型；
供需面只有 `term_structure`/`roll_yield`/席位等「有字段无数据」（数据源占位，见卡 9-21）。

**能立刻用现有数据做的只有季节性**：用 RB0/M0 十几年日线算「月份效应」（每个日历月的历史收益均值/胜率/样本数）——
纯数据驱动、不依赖任何新源；**只作为日报/报告的参考注释，不接引擎阈值、不做硬开关**（避免拿小样本统计当信号）。

## 1. 目标

1. 新增 `src/structure_sentinel/services/seasonality.py`（**纯函数、零 I/O**）：
   - `monthly_returns(bars) -> tuple[float, ...]`：把日线折成**自然月收益序列**（月末最后收盘价比上月，首月不计）；
   - `monthly_effects(returns_by_month) -> tuple[MonthStat, ...]`：每个日历月（1–12）的 `count` / `mean_pct` / `win_rate` / `median_pct`；
   - `render_markdown` / `render_json`；
2. 新增 `scripts/seasonality_report.py`：对 `--symbols`（默认 `RB,M`，显示为新浪连续合约 `RB0`/`M0`）拉新浪日线 → 算月份效应 → 输出报告（Markdown / `--json`）；
3. 报告里**必须写明「仅供参考、样本不足不下结论」**（`count < 5` 的月份标 `样本不足`，不给均/胜率）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/seasonality.py`（新）：`MonthStat` / `SeasonalityReport` / `monthly_returns` /
  `monthly_effects` / `MIN_SAMPLES`（=5）/ `render_markdown` / `render_json`
- [ ] `scripts/seasonality_report.py`（新）：`main(argv, *, fetch=…, clock=…)`；`--symbols`（默认 `RB,M`，根代码）、`--bars`（默认 4000）、`--out`、`--json`
- [ ] `tests/test_services_seasonality.py`（新）：单月收益精确值（跨年）、月份归类、胜率/中位数、样本不足 → 空值、渲染逐字/JSON 往返
- [ ] `tests/test_seasonality_report.py`（新）：注入 fake fetch → 多品种、单品种失败不阻断、`--out`/`--json`、退出码 0/1/2
- [ ] `scripts/mutmut_scope.py`：新增 `batch52`
- [ ] 文档：本卡 + 证据 + README 9-20 行 + 读数样例 `docs/reports/card-9-20-seasonality-2026-12-20.md`

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml` / `uv.lock`
- [ ] **不把季节性接进引擎/阈值/闸门**（本卡只出统计报告）
- [ ] 不改 `services/sources/sina_futures.py`、`scripts/watchlist_report.py`、`scripts/commodity_universe.py`
- [ ] 不做库存/仓单/USDA 供需（属卡 9-21 探测）；不做监控/提醒（9-22）

## 4. 裁决 (Constraints)

- **D1｜月收益口径**：按 `date` 的年-月分组，取**每月最后一根**的 `close`；月收益 = `本月末 / 上月末 − 1`（×100 记百分点）；
  只保留有上月对照的月份；**首月不计**、**不补缺月**（跨月直接衔接，缺月不改口径）；
- **D2｜样本不足不猜**：某日历月 `count < MIN_SAMPLES(5)` → 该月 `mean_pct` / `win_rate` / `median_pct` 全 `None`，
  渲染写「样本不足」；`win_rate` = 正收益月数 ÷ count（收益为 0 记为负向）；
- **D3｜只读**：纯函数；脚本只读新浪日线（`SinaFuturesClient`），单品种失败 → 该品种 `error` 行，不阻断；
- **D4｜免责**：报告固定带「季节性仅为历史统计参考，样本小、结构会变，**不构成买卖建议、不作为引擎开关**」；
- **D5｜输出**：`--out` 写 JSON（`{"generated_at", "symbols": [{"symbol","bars","months":[...],"error"}], "notes"}`，
  `sort_keys=True`、`ensure_ascii=False`）；缺 `--out` → Markdown 打 stdout；退出码 `0` 产出 / `1` 全部品种失败 / `2` 参数非法。

## 5. 验收标准 (Acceptance Criteria)

- [x] 纯函数 + 编排单测通过 <!-- check: uv run pytest tests/test_services_seasonality.py tests/test_seasonality_report.py -q --no-cov -->
- [x] 脚本 `--help` 可用（不触网） <!-- check: uv run python scripts/seasonality_report.py --help -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 未把季节性接入引擎/日报（只读断言） <!-- check: git diff --quiet -- src/structure_sentinel/engine/ scripts/watchlist_report.py src/structure_sentinel/services/watchlist_report.py -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch52`：待回填（见 §7.4；变异不写 `check`，按惯例不勾）

## 6. 回退方案

删 `services/seasonality.py`、`scripts/seasonality_report.py`、两个测试文件与样例报告；
`mutmut_scope.py` 去 `batch52`；`docs/task-cards/README.md` 去 9-20 行。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/seasonality.py`（新，纯函数）：`MonthStat` / `SymbolSeasonality` /
  `SeasonalityReport` / `MIN_SAMPLES`(=5) / `SEASONALITY_NOTES` / `monthly_returns` / `monthly_effects` /
  `render_markdown` / `render_json`；
- `scripts/seasonality_report.py`（新）：`main(argv, *, fetch=…, clock=…)`、`_fetch`（新浪 `SinaFuturesClient`）、
  `_one`（单品种失败 → `error` 行不阻断）、`_symbols` / `_parse` / `_write`；
- 测试：`tests/test_services_seasonality.py`（**24 例**）+ `tests/test_seasonality_report.py`（**11 例**）；
- `scripts/mutmut_scope.py`：新增 `batch52`；
- 文档：本卡 + `docs/evidence/card-9-20-seasonality.md` + `docs/task-cards/README.md` 9-20 行 +
  `docs/reports/card-9-20-seasonality-2026-12-20.md`。

### 7.2 验证数据

- 子集：`uv run pytest tests/test_services_seasonality.py tests/test_seasonality_report.py -q --no-cov` → **35 passed**；
- 全量：`uv run pytest -q` → **3265 passed / 分支覆盖 99.64%**；`services/seasonality.py` **100%**（115 stmts / 24 branches）；
- `ruff check .` 0 error / `ruff format --check .` 通过 / `mypy .` 0 issue（247 files）/ `lint-imports` 11 kept；
- `uv run python scripts/seasonality_report.py --help` → 可用（不触网）。

### 7.3 真实读数（2026-12-20 04:57Z，`uv run python scripts/seasonality_report.py --symbols RB,M`）

- `RB0`（4000 根）12 个月全覆盖（样本 16–17 ≥ 5）：1 月 +2.69% / 胜率 68.8%、5 月 −3.35% / 18.8%、
  8 月 −2.74% / 29.4%、12 月 +2.85% / 64.7%；
- `M0`（4000 根）12 个月全覆盖：4 月 +1.94% / 62.5%、7 月 +1.81% / 68.8%、11 月 −3.80% / 35.3%；
- 报告固定带免责（不作为引擎开关）；样例全文：`docs/reports/card-9-20-seasonality-2026-12-20.md`。

### 7.4 变异 `batch52`（`services/seasonality.py`）

- **首轮**：**190 变异体 / 173 killed / survived = 17**（16 个测试缺口 + 1 个等价）：
  - `x_monthly_returns__mutmut_13/15`：`prev_close <= 0.0` / `cur_close <= 0.0` → `<= 1.0` —— 没有「(0,1] 区间收盘价」用例
    → 新增 `test_monthly_returns_accepts_sub_unit_closes`（0.5 → 1.0 → 0.5）；
  - `x_monthly_returns__mutmut_14`：`cur_close <= 0.0` → `< 0.0` —— 没有「当月收盘价 = 0」用例 →
    `test_monthly_returns_rejects_non_positive_close` 参数化补 (1.0, 0.0) 等 4 组；
  - `x_monthly_returns__mutmut_17/20`、`x__month_key__mutmut_7/14/22`：`SnapshotValidationError` 的 `detail` 未逐字断言 →
    全部改为断言 `detail`（`"收盘价必须为正"` / `f"日期必须是 YYYY-MM：{day!r}"` / `"月份越界：'2026-13-01'"`）；
  - `x__month_key__mutmut_2`（`len(day) < 7` → `<= 7`）→ 新增 `test_monthly_returns_accepts_short_and_december_dates`
    （7 字符 `2026-11` 合法）；`x__month_key__mutmut_20`（`<= 12` → `< 12`）→ 同一用例覆盖 12 月；
  - `x_monthly_effects__mutmut_20`：`MonthStat(month=month)` → `month=None` —— 样本充足分支未断言 `.month` → 补断言；
  - `x_render_markdown__mutmut_7`、`x__symbol_block__mutmut_2/4/8`：空报告 / 取数失败 / 无月份三种块的空行被改 →
    三个渲染用例改成**逐字断言整份 Markdown**；
  - `x__cell__mutmut_2`：`DASH if value is None` → `... and False` —— 公开路径永不传 `None` → 新增私有纯函数单测
    `test_cell_maps_none_to_dash`；
  - `x_render_json__mutmut_11`：`ensure_ascii=False` → `None`（**等价**，同 9-14 §7.5 / 9-17 §7.5 / 9-19 §7.4）。
  - 另：`_day` 的 `else stamp` 是等价死代码（同 9-19）→ 与 9-19 一起简化为 `return stamp[:DAY_LENGTH]`（跑 batch52 之前完成）。
- **复跑**（清 `mutants/`）：**190 变异体 / 189 killed / survived = 1**（仅上述等价变异）。

结论：本卡新代码**非等价幸存 = 0**。
