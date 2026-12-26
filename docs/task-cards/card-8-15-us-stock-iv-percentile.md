# 卡 8-15 · 美股 IV 分位接入（CBOE `iv30` → 自建滚动历史 → `CapitalFlow.iv_percentile`）

- **状态**：✅ 已完成（2026-12-18）｜CBOE `iv30` → 本地滚动历史 `data/history/iv/<SYMBOL>.jsonl` → `CapitalFlow.iv_percentile`（严格小于、不含当日、`MIN_SAMPLES=20`）；`batch39` 1093 变异体 / 15 等价（逐条记录）；全量 2599 passed / 分支覆盖 99.62%
- **前置**：8-9 / 8-10（GEX 真源）、8-13（us_stock 数据补齐模式）、7-4（分位口径先例）
- **预估**：0.5–1d
- **来源**：卡 8-14 遗留调研（本机 2026-12-18 实测，见 §0）

## 0. 问题 + 调研依据

- `CapitalFlow.iv_percentile` 自卡 4-5 起恒 `None`（8-9 的归一化只输出 `price`/`levels`/`gamma_flip`/`put_call_ratio`）。
- IV 分位 = **当前 IV** 在**历史序列**中的位置，两半都要补：
  - **当前 IV**：CBOE 延迟期权链 `data.iv30`（本机实测 2026-12-18：NVDA **50.497**、SPY **13.739** —— **百分点单位**，50.5 即 50.5%）。
    `normalize_chain` 目前把该字段丢掉；`tests/fixtures/gex_nvda.json` 里也有 `iv30: 0.58`。
  - **历史序列**：免费渠道没有「按票 IV 历史」现成 API（CBOE 只给快照，完整历史付费；ORATS/Polygon 付费）。
    调研到 DoltHub `post-no-preference/options.option_chain`（2019 起，`vol` = IV；本机窄查询 200、宽查询会
    `context deadline exceeded`）→ 只适合**离线回填**（留 8-15b），不能当每轮 live 的依赖。
  - **本卡采用（D1/D2）**：自建滚动历史 —— 每次 `us_stock` live 运行把当日 `iv30` 追加到
    `data/history/iv/<SYMBOL>.jsonl`；分位 = 当前值在「当日之前的历史」中的严格小于分位
    （与 `fragility_metrics.percentile_rank` 同口径）；样本不足 `MIN_SAMPLES = 20` → `None`（不猜）。

## 1. 目标 (Objective)

1. `gex.normalize_chain` 输出补 `iv30`（缺 → `None`；非数 / 负 → `DataSourceError`）。
2. 新增 `services/iv_history.py`：纯函数 `percentile_of` + 落盘函数 `record_and_percentile`（读 / 同日去重 / 追加 / 原子写 / 分位）。
3. `us_stock` 把 `iv30` 记入历史并填 `CapitalFlow.iv_percentile`；任何 IO / 文件格式错误 → warning + `None`（不阻断）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/gex.py`：`normalize_chain` 输出加 `"iv30"`（缺失 → `None`；非数/负 → `DataSourceError`），
      更新模块 docstring 的输出契约
- [ ] 新增 `src/structure_sentinel/services/iv_history.py`（纯 stdlib）：
  - `MIN_SAMPLES = 20`
  - `percentile_of(values, current, *, minimum=MIN_SAMPLES) -> float | None`：`len(values) < minimum → None`；
    否则 `100 × #{v < current} / len(values)`（**严格小于**，与卡 7-4 `fragility_metrics` 同口径）
  - `record_and_percentile(path, *, day, iv30, minimum=MIN_SAMPLES) -> float | None`：读 jsonl
    （每行 `{"date": "YYYY-MM-DD", "iv30": 50.497}`；文件不存在 = 空；坏行 → `ValueError`）→ **同日重跑覆盖旧值** →
    分位用「当日之前」的值算（不含当日）→ 落盘（临时文件 + `os.replace` 原子替换；目录不存在时创建）
- [ ] `src/structure_sentinel/services/adapters/us_stock.py`：
  - 模块函数 `_iv_history_path(symbol) -> Path`（env `IV_HISTORY_DIR`，缺省 `data/history/iv`；**测试打桩点**）
  - `_capital_of(gex, etf_flow, iv_percentile=None)` → 写 `CapitalFlow.iv_percentile`（新参默认 `None`，既有调用不变）
  - `_iv_percentile(symbol, gex)`：读 `gex.get("iv30")`；`None` → `None`；否则 `record_and_percentile(...)`，
    捕获 `(OSError, ValueError)` → `logging.warning` + `None`
  - `fetch_engine_input()`：`capital=_capital_of(gex, etf_flow, self._iv_percentile(gex))`
- [ ] `tests/conftest.py`：`offline_market_data` 追加 `us_stock._iv_history_path` 打桩到临时目录（测试**不写仓库**）
- [ ] 测试：
  - `tests/test_iv_history.py`（新）：`percentile_of` 真值表（样本不足 → `None`；最小 / 最大 / 中间 / 全平 / 严格小于边界）；
    `record_and_percentile`（空目录起步仍落盘但返回 `None`；同覆盖；追加顺序；坏行 `ValueError`；文件内容逐字）
  - `tests/test_sources_gex.py`：`iv30` 正常值、缺失 → `None`、非数/负 → 精确错误信息
  - `tests/test_adapters_us_stock.py`：预置 20 条历史 → 出分位（逐值断言）；<20 条 → `None` 但仍落盘；
    IO 失败 → `None` + warning；既有 `iv_percentile is None` 断言保持（无历史时）
- [ ] `.gitignore`：加 `data/history/iv/`（运行期落盘，不入库；与 `data/history/*.csv` 同精神）
- [ ] `scripts/mutmut_scope.py`：`batch39`（`services/iv_history.py` + `services/sources/gex.py` + `services/adapters/us_stock.py`；
      测试：`test_iv_history.py` / `test_sources_gex.py` / `test_adapters_us_stock.py`）
- [ ] 文档：`docs/config_reference.md`（`IV_HISTORY_DIR` + `iv_percentile` 口径 / `MIN_SAMPLES`）、
      `docs/architecture.md`（数据源表补 `iv30`）、`docs/task-cards/README.md` 8-15 行、卡片 + 证据

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不接 DoltHub 回填**（= 8-15b，另行立卡）；不引新依赖（`pyproject.toml` / `uv.lock` 零改动）
- [ ] **不把 `iv_percentile` 接入任何判定**（L4 / L5 / 阈值都不动；`capital` 目前只被 `_flip_level` 读的现状不变）
- [ ] 不改 `models/**`（`CapitalFlow.iv_percentile` 已存在）、`engine/**`、`services/thresholds.py`
- [ ] 不写 ETF / 短卖空（8-16 待立）；不改 `panel.py`、`decision.py`、`app/**`、`api/**`、`scripts/**`（除 `mutmut_scope.py`）
- [ ] 不改 `tests/fixtures/gex_nvda.json` 现有字段（`iv30` 已在文件里，直接可用）

## 4. 裁决 (Constraints)

- **D1**：历史**自建**（本地 jsonl），不依赖第三方历史 API —— DoltHub 宽查询会 `context deadline exceeded`，只留作 8-15b 回填
- **D2**：用 CBOE 官方 `iv30`（30 天 IV，**百分点单位**）而不是自选 delta 档算 ATM IV：字段自带、口径可引用、无 delta 插值
- **D3**：分位口径 = 严格小于、**不含当日**（当日值不参与自己的分母，与 `fragility_metrics.percentile_rank` 对齐）；
  `MIN_SAMPLES = 20` 是**起步门槛（非校准值）**——卡里写明，将来校准另卡
- **D4**：失败降级：`iv30` 缺失 → `None`；历史 IO / 格式问题 → `warning` + `None`（**不阻断** `fetch_engine_input`）
- **D5**：落盘路径 `data/history/iv/<SYMBOL>.jsonl`（大写代码，与 `InstrumentParams.symbol` 一致；`IV_HISTORY_DIR` 可覆盖；gitignore）

## 5. 验收标准 (Acceptance Criteria)

- [x] `iv_history` 纯函数 / 落盘用例 <!-- check: uv run pytest tests/test_iv_history.py -q --no-cov -->
- [x] gex 归一化用例 <!-- check: uv run pytest tests/test_sources_gex.py -q --no-cov -->
- [x] 适配器用例 <!-- check: uv run pytest tests/test_adapters_us_stock.py -q --no-cov -->
- [x] 决策 / 面板 / CLI 不回归 <!-- check: uv run pytest tests/test_decision.py tests/test_panel.py tests/test_panel_render.py tests/test_cli.py -q --no-cov -->
- [x] 模型 / 引擎 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/engine/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch39`：survived = 0 或逐条记录等价/补测


## 6. 回退方案

删 `services/iv_history.py`、`gex.py` 的 `iv30` 输出、`us_stock` 的 `_iv_history_path` / `_iv_percentile` 与 `_capital_of` 新参、
`conftest.py` 打桩与 `.gitignore` 行、测试 / README / 卡片 / 证据；回退后 `iv_percentile` 回到 `None`，其余行为不变。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `services/sources/gex.py`：`normalize_chain` 输出加 `iv30`（`_optional_iv(data)`：缺失 → `None`；非数 / bool / 负 → `DataSourceError`）；
  模块 docstring 输出契约已更新；
- 新增 `services/iv_history.py`：`MIN_SAMPLES = 20`、`IvSample`、`percentile_of`（严格小于分位）、
  `record_and_percentile`（读 JSONL → 同日覆盖 → 用「当日之前」历史算分位 → 临时文件 + `Path.replace` 原子写回）；
- `services/adapters/us_stock.py`：常量 `IV_HISTORY_DIR_ENV` / `IV_HISTORY_DIR` / `IV_HISTORY_SUFFIX`；
  模块函数 `_iv_history_path(symbol)`（env 覆盖 + 大写代码）；方法 `_iv_percentile(gex)`（缺数 / IO / 坏行 → warning + `None`）；
  `_capital_of(gex, etf_flow, iv_percentile=None)` 透传进 `CapitalFlow`；`fetch_engine_input()` 调用；
- `tests/conftest.py`：`DENY_EXACT` 加 `IV_HISTORY_DIR`；`offline_market_data` 用 `setenv` 把历史目录指到临时目录
  （**不替换函数本体**，这样 env 读取分支也被覆盖）；
- 测试：新增 `tests/test_iv_history.py`（18 条，含坏行精确消息与 1 起算行号）；`tests/test_sources_gex.py` 加 5 组
  （`iv30` 正常 / 缺 / 0.0 合法 / 坏 3 参数 + 缺 `data` 段精确消息）；`tests/test_adapters_us_stock.py` 加 7 组
  （含默认 `IV_HISTORY_DIR` 路径、降级 warning 精确断言）；
- `.gitignore`：加 `data/history/iv/`；
- `scripts/mutmut_scope.py`：新增 `batch39`（`iv_history.py` + `sources/gex.py` + `adapters/us_stock.py`）；
- 文档：`docs/config_reference.md`（§11.5 加 `IV_HISTORY_DIR` 行 + 卡 8-15 IV 分位口径段）、
  `docs/architecture.md`（数据源表 GEX 行补 `iv30`）、`docs/task-cards/README.md` 8-15 行。

### 7.2 裁决执行与备注

- **D1/D2** 按卡：用 CBOE 官方 `data.iv30`（实测 2026-12-18：NVDA 50.497 / SPY 13.739，百分点）；不打 delta 档内插；
- **D3** 按卡：分位严格小于、**不含当日**；`MIN_SAMPLES = 20`（起步门槛，非校准值）；
- **D4** 按卡：`iv30` 缺失 → `None`；历史不可写 / 坏行 → `warning` + `None`（专测覆盖两种失败）；
- **D5** 按卡：`data/history/iv/<SYMBOL>.jsonl`（`IV_HISTORY_DIR` 可覆盖；gitignore）；
- 期间修过一处：`os.replace` 被 `ruff PTH105` 拦下 → 改用 `Path.replace`（并删掉多余 `import os`）；
- 未做（按 §3）：DoltHub 回填（8-15b）、判定接线、ETF/短卖空。

### 7.3 变异 `batch39`（`iv_history.py` + `sources/gex.py` + `adapters/us_stock.py`，1093 变异体）

- **1093 变异体 / 1061 killed / 10 suspicious（import 期 TypeError，与历次批次同源）/ survived = 15**（1.71 mutations/s）
- 首轮 39 存活 → 处置：
  - `batch39` 测试集漏了 `tests/test_sources_clients.py`（`GexClient` 接线/默认缓存/自定义 attempts/window_days 透传都在那）→ 已补进测试集；
  - 变异快照早于两条补测（`iv30=0` 合法值、默认 `IV_HISTORY_DIR` 路径）→ 重跑后全被杀；
  - 新增精确消息断言：`iv_history` 坏行消息（`NVDA.jsonl:1 …`，含 1 起算行号）、`gex.data 必须是 JSON 对象`
    （`section` 前缀/大小写）、`_iv_percentile` 降级 warning（带异常与定位信息）→ 共杀掉 8 + 4 + 3 = 15 个存活体；
- 重跑后 15 个幸存体**均为等价**（逐条理由）：

| 变异体 | 改动 | 等价理由 |
|---|---|---|
| `iv_history._read_history__mutmut_3 / _5` | `read_text(encoding=None / "UTF-8")` | 历史文件内容为纯 ASCII（ISO 日期 + 浮点）⇒ 三种 encoding 读到的字符串逐字节相同 |
| `iv_history._write_history__mutmut_9 / _11 / _12` | `json.dumps(..., ensure_ascii=None / 省略 / True)` | 同上：内容纯 ASCII ⇒ 转义开关不影响输出 |
| `iv_history._write_history__mutmut_17 / _19 / _25` | `write_text(..., encoding=None / 省略 / "UTF-8")` | 纯 ASCII 内容 ⇒ 字节相同（`Path.replace` 前的临时文件内容不变） |
| `gex._expiry_of__mutmut_15` | `int(digits[4:7])` vs `[4:6]` | OCC 到期段恒 6 位（`YYMMDD`）⇒ 对 6 位串切片 `[4:7]==[4:6]` |
| `gex._gamma_flip__mutmut_18` | `prior_strike: float \| None = ""` | 首轮 `prior_strike is not None` 变为真，但 `before=0.0` ⇒ `before < 0.0` 恒假，插值不会提前触发；次轮起被赋值为 float ⇒ 轨迹相同 |
| `us_stock.fetch_engine_input__mutmut_55 / _56` | 删 `staleness_seconds=0.0` / `completeness=COMPLETE` | `DataQuality` 默认值就是 `0.0` / `1.0`（卡 8-14 已记录同源等价） |
| `us_stock._fetch_daily_bars__mutmut_37` | `cast(None, transport)` | `typing.cast` 运行时恒等（卡 8-14 已记录） |
| `us_stock._zone_of__mutmut_30` | 删 `consumed_ratio=RATIO_MIN` | `LiquidationZone.consumed_ratio` 默认即 `RATIO_MIN`（卡 8-14 已记录） |
| `us_stock._nth_sunday__mutmut_13` | `% 8` vs `% 7` | `6 − weekday ∈ [0,6]`，对 0..6 `%7==%8`（卡 8-14 已记录） |

### 7.4 验证数据

- 全量 `uv run pytest -q`：**2599 passed / 分支覆盖 99.62%**；`ruff check`（All checks passed）/
  `ruff format --check`（322 files）/ `mypy`（198 files）/ `lint-imports`（11 kept, 0 broken）全绿；
- 覆盖：`services/iv_history.py` **100%**（57 语句 / 12 分支）、`services/sources/gex.py` **100%**（145 / 46）、
  `services/adapters/us_stock.py` 99%（未覆盖 4 行为既有分支）；
- 模型 / 引擎 / 阈值 / 依赖零改动（`git diff --quiet -- models/ engine/ services/thresholds.py pyproject.toml uv.lock` 通过）；
- 仓库无副作用：`data/history/iv/` 未被创建（测试全部走临时目录；`repo_iv_dir=False`）。
