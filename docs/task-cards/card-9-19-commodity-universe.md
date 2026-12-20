# 卡 9-19 · 商品期货品种池筛选（持仓量 / 成交量 Top-N）

- **状态**：✅ 已完成（2026-12-20；`services/commodity_universe.py` 158 stmts / 30 branches **100%**；31 个候选连续合约；真实读数入选 15 / 淘汰 16 / 失败 0；全量 3265 passed / 99.64%；`batch51` 见 §7.4）
- **前置**：9-13（新浪商品期货日线，带 `open_interest`/`volume`）、9-17（全品种日报 v2）
- **预估**：0.5d

## 0. 背景（用户 2026-12-20 的诉求）

> 国内的商品期货，也要筛选一下，选择持仓量和成交量大的，不然一些小品种会浪费时间。

现状：注册表里商品只有手写的 2 个（`rebar`=RB、`soybean_meal`=M）；**没有**「按持仓量/成交量挑池子」的机制。
数据已经具备：`services/sources/sina_futures.py` 每根日线带 `volume`（`v`，手）与 `open_interest`（`p`，手，可缺 → `None`）；
实测 `RB0` 4306 根（2009-03-27 起，末根 OI 1,860,176 手）、`M0` ≥5000 根（OI 1,912,208 手）。

## 1. 目标

1. 新增 `src/structure_sentinel/services/commodity_universe.py`（**纯函数、零 I/O**）：候选表 + 滚动统计 + 门槛过滤 + 排序取 Top-N + Markdown/JSON 渲染；
2. 新增 `scripts/commodity_universe.py`：按候选表逐个拉新浪日线（单品种失败不阻断）→ 产出「品种池 + 指标」报表，
   `--out` 可落 `data/instruments/commodities_universe.json`（供 9-22 监控 / 后续卡消费）；
3. 默认口径：**近 20 个交易日**的日均持仓量（主排序）、日均成交量（次排序/门槛）、最新收盘、末根日期、
   样本条数；缺 `open_interest` 的品种标注 `oi=missing` 且不猜（只用成交量参与门槛判断）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/commodity_universe.py`（新）：`CANDIDATE_CODES`（约 30 个主流连续合约根代码）、
  `UniverseRow`、`rolling_averages(bars, window)`、`evaluate(row, *, min_oi, min_volume)`、`rank(rows, *, top, sort_by, min_oi, min_volume)`、
  `render_markdown` / `render_json`
- [ ] `scripts/commodity_universe.py`（新）：`main(argv, *, fetch=…, clock=…)`；
  `--top`（默认 15）、`--window`（默认 20）、`--min-oi`（默认 100000 手）、`--min-volume`（默认 100000 手）、
  `--sort {oi,volume}`（默认 `oi`）、`--sleep`（默认 0.3s）、`--out`（JSON）、`--json`
- [ ] `tests/test_services_commodity_universe.py`（新）：滚动均值精确值、缺 OI 不猜、门槛边界、排序/截断、渲染逐字/JSON 往返
- [ ] `tests/test_commodity_universe.py`（新）：注入 fake fetch → 30 品种循环、单品种失败不阻断、`--out`、`--json`、退出码 0/1/2
- [ ] `scripts/mutmut_scope.py`：新增 `batch51`
- [ ] 文档：本卡 + `docs/evidence/card-9-19-commodity-universe.md` + `docs/task-cards/README.md` 9-19 行 +
  真实读数样例 `docs/reports/card-9-19-commodity-universe-2026-12-20.md`

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改注册表（`available_instruments()` 仍 18）、不改 `services/adapters/commodity.py` / `services/sources/sina_futures.py`
- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml` / `uv.lock`
- [ ] 不改 `scripts/watchlist_report.py`（把池子接进日报另卡 9-21/9-22）
- [ ] 不补商品实时行情/席位/仓单真源（那是 9-21）；不做定时/提醒（9-22）

## 4. 裁决 (Constraints)

- **D1｜候选表固定常量**：`CANDIDATE_CODES` 为交易所主流连续合约根代码（RB/M/I/J/JM/RU/HC/SS/CU/AL/ZN/NI/PB/SN/AU/AG/SC/
  TA/MA/PP/V/EG/CF/SR/OI/FG/SA/UR/AP/JD/LH 等，约 30 个）；新浪符号由 `sina_futures_symbol(code)` 生成（`RB`→`RB0`）；
- **D2｜只算不猜**：`open_interest` 缺（`None`）→ 不参与 OI 均值（不填 0），行标 `oi_missing=True`；
  `volume` / `close` 非正或样本不足 `window` → 该行 `ERROR`（带原因）；
- **D3｜口径**：`avg_oi = mean(最近 window 根 open_interest)`；`avg_volume = mean(最近 window 根 volume)`；
  排序 `--sort oi`（默认）或 `volume`，同值按 `avg_oi` 再按 code 字典序稳定排序；
- **D4｜门槛**：`avg_oi`（若可得）≥ `--min-oi` 且 `avg_volume` ≥ `--min-volume` 才进「入选」；
  被门槛剔除的品种进「备选/淘汰」列并带 `rejected_by`（`min_oi`/`min_volume`）；
- **D5｜输出**：`--out` 写 JSON（`{"generated_at", "window", "filters", "candidates", "selected", "notes"}`，
  `sort_keys=True`、`ensure_ascii=False`）；缺 `--out` → Markdown 打 stdout（表格：排名/代码/均OI/均量/最新价/末根日期/结论）；
- **D6｜退出码**：`0` 产出（允许个别品种 ERROR）；`1` 全部候选失败；`2` 参数非法。

## 5. 验收标准 (Acceptance Criteria)

- [x] 纯函数 + 编排单测通过 <!-- check: uv run pytest tests/test_services_commodity_universe.py tests/test_commodity_universe.py -q --no-cov -->
- [x] 脚本 `--help` 可用（不触网） <!-- check: uv run python scripts/commodity_universe.py --help -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 注册表与商品适配器未触碰 <!-- check: git diff --quiet -- src/structure_sentinel/services/adapters/commodity.py src/structure_sentinel/services/sources/sina_futures.py scripts/watchlist_report.py -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch51`：**315:1**（唯一幸存为等价变异，见 §7.4；变异不写 `check`，按惯例不勾）

## 6. 回退方案

删 `services/commodity_universe.py`、`scripts/commodity_universe.py`、两个测试文件与样例报告；
`mutmut_scope.py` 去 `batch51`；`docs/task-cards/README.md` 去 9-19 行。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/commodity_universe.py`（新，纯函数）：`CANDIDATE_CODES`（**31** 个连续合约根代码）、
  `DailyPoint` / `UniverseRow` / `UniverseReport` / `DEFAULT_{WINDOW,TOP,MIN_OI,MIN_VOLUME}` / `SORT_KEYS` /
  `STATUS_*` / `REJECTED_BY_*` / `UNIVERSE_NOTES` / `summarize` / `rank` / `render_markdown` / `render_json`；
- `scripts/commodity_universe.py`（新）：`main(argv, *, fetch=…, clock=…, sleep=…)`、`_fetch`（新浪 `SinaFuturesClient`）、
  `_row`（单品种失败 → `ERROR` 行不阻断）、`_parse` / `_validate` / `_write`；
- 测试：`tests/test_services_commodity_universe.py`（**33 例**）+ `tests/test_commodity_universe.py`（**14 例**）；
- `scripts/mutmut_scope.py`：新增 `batch51`；
- 文档：本卡 + `docs/evidence/card-9-19-commodity-universe.md` + `docs/task-cards/README.md` 9-19 行 +
  `docs/reports/card-9-19-commodity-universe-2026-12-20.md`。

### 7.2 验证数据

- 子集：`uv run pytest tests/test_services_commodity_universe.py tests/test_commodity_universe.py -q --no-cov` → **47 passed**；
- 全量：`uv run pytest -q` → **3265 passed / 分支覆盖 99.64%**；`services/commodity_universe.py` **100%**（158 stmts / 30 branches）；
- `ruff check .` 0 error / `ruff format --check .` 通过 / `mypy .` 0 issue（247 files）/ `lint-imports` 11 kept；
- `uv run python scripts/commodity_universe.py --help` → 可用（不触网）。

### 7.3 真实读数（2026-12-20 04:54Z，`uv run python scripts/commodity_universe.py`）

- 31 个候选**全部取数成功**（取数失败 0）；**入选 15 / 淘汰 16**（`top` 11 + `min_oi` 5）；
- 入选前三：`M`（均OI 1,670,799 手 / 均量 773,883 手 / 最新收盘 2902）、`RB`（1,496,564 / 701,692 / 2947）、
  `HC`（1,351,665 / 517,216 / 3113）；末根日期全为 2026-12-18（20 根样本）；
- 被 `min_oi` 淘汰：ZN（94,646）、PB（63,639）、J（46,618）、SN（35,577）、SC（25,108）；
- 样例全文：`docs/reports/card-9-19-commodity-universe-2026-12-20.md`（JSON 落盘可用
  `--out data/instruments/commodities_universe.json` 供后续卡消费）。

### 7.4 变异 `batch51`（`services/commodity_universe.py`）

- **首轮**：**318 变异体 / 313 killed / survived = 5**：
  - `x__day__mutmut_2`（`or True`）/ `x__day__mutmut_3`（`>=` → `>`）：`_day` 的 `else stamp` 是**等价死代码**
    （`stamp[:10]` 对长度 < 10 的串本来就原样返回）→ 按「等价变异体改结构」把 `_day` 简化为 `return stamp[:DAY_LENGTH]`
    （3 个变异体随之不再存在）；
  - `x__cell__mutmut_20/21`：`replace("\n", " ")` → `replace("XX\nXX", " ")` / `replace("\n", "XX XX")` ——
    转义用例只喂了 `\r` 没喂 `\n` → 补 `error="A|B\rC\nD"` 断言 `| X\|1 | A\|B C D |`；
- **复跑**（清 `mutants/`）：**315 变异体 / 314 killed / survived = 1** →
  `x_render_json__mutmut_25`（`ensure_ascii=False` → `None`，**等价**：同 9-14 §7.5 / 9-17 §7.5，`json` 判
  `if self.ensure_ascii:`，`None` 与 `False` 同为假值 ⇒ 输出逐字节相同）。

结论：本卡新代码**非等价幸存 = 0**。
