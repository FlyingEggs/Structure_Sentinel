# 卡 8-15b · DoltHub 历史 IV 回填（冷启动脚本；口径标注近似）

- **状态**：✅ 已完成（2026-12-18）｜DoltHub 逐日窄查询 → 近 30 天 ATM IV（`dolthub_atm30_approx` 近似口径）→ 只补缺失日写入 `data/history/iv/<SYMBOL>.jsonl`；`batch41` 213:8（全等价）；全量 2652 passed / 99.62%
- **前置**：8-15（`iv_history.py` / `data/history/iv/<SYMBOL>.jsonl` 格式）
- **预估**：0.5–1d
- **来源**：卡 8-15 §0 调研

## 0. 问题

- 8-15 的 `MIN_SAMPLES = 20` ⇒ 新环境要等约 1 个月才能出 `iv_percentile`。
- 免费历史：DoltHub `post-no-preference/options`（表 `option_chain(date, act_symbol, expiration, strike, call_put, bid, ask, vol(IV 小数), delta, gamma, theta, vega, rho)`；
  数据 2019-02-09 → 2026-12-17）。
- **本机实测（2026-12-18）**：
  - 单日窄查询 **200**：NVDA 2026-12-17 的 calls（delta 0.45–0.55）里 2027-01-15 C140 `vol=0.5607`、`delta=0.5047`；
    2026-12-31 C139 `vol=0.5678`；2027-02-19 C140 `vol=0.5431`；
  - **区间查询（两个月）→ `context deadline exceeded`（55s）** ⇒ 只能**逐日**窄查询；
  - 与 CBOE `iv30` 对比：同日 NVDA CBOE `iv30 = 50.5`（百分点）vs Dolt 近 30 天 ATM ≈ **56.1** ⇒ 系统偏差约 +5.6 点（~10% 相对）。

## 1. 目标

新增离线脚本：逐交易日查 DoltHub「近 30 天、delta≈0.5 的 call」的 IV → ×100 成百分点 → 追加进
`data/history/iv/<SYMBOL>.jsonl`（**只补缺失日**），每条打 `src` 标注为近似口径。

## 2. 修改范围 (In-Scope)

- [ ] 新增 `src/structure_sentinel/services/sources/dolthub.py`：
  - 常量 `DEFAULT_BASE_URL = "https://www.dolthub.com/api/v1alpha1/post-no-preference/options/master"`；
  - `OptionRow`（`@dataclass(frozen=True, slots=True)`：`expiration: date` / `strike: float` / `vol: float` / `delta: float`）；
  - `atm30_query(symbol: str, day: date) -> str`：校验 `symbol`（`^[A-Z][A-Z0-9.]*$`）与 `day`（ISO），拼
    `select expiration, strike, vol, delta from option_chain where act_symbol='<SYM>' and date='<YYYY-MM-DD>' and call_put='Call' and delta between 0.45 and 0.55 order by expiration, strike`；
    非法参数 → `ValueError`（不拼进 SQL）；
  - `DoltHubOptionsClient(DataSourceBase)`：`fetch_calls(symbol, day) -> tuple[OptionRow, ...]`（`get_json(url, params={"q": sql}, headers=...)`；
    `rows` 非数组 / 缺列 / 数值非法 → `DataSourceError`；DoltHub 用**字符串**表示数字（`"0.5607"`）→ `float`）
- [ ] 新增 `src/structure_sentinel/services/iv_backfill.py`（纯函数 + 落盘）：
  - `pick_atm30_iv(rows, day) -> float | None`：候选 = `20 ≤ (expiration − day).days ≤ 45` 且 `vol > 0`；
    取 `abs(delta − 0.5)` 最小；并列 → 到期更近 → strike 更小（确定性）；返回 `vol × 100`；无候选 → `None`
  - `samples_from_rows(rows, day) -> dict[str, float]`（单日 → `{day_iso: iv_percent}` 或空）
  - `merge_history(text: str, samples: Mapping[str, float]) -> str`：解析同 8-15 的 JSONL（`date`/`iv30`；多余键忽略；坏行 → `ValueError`）；
    **仅追加 `date` 不存在的记录**（已有值一律不覆盖）；新增行固定 `{"date": …, "iv30": …, "src": "dolthub_atm30_approx"}`；
    保持原顺序、输出逐字稳定
  - `record_samples(path: Path, samples) -> tuple[int, int]`（新增数/跳过数）：读现有文件（不存在 = 空）→ `merge_history` →
    临时文件 + `Path.replace` 原子写（与 8-15 同法，目录不存在则创建）
- [ ] 新增 `scripts/backfill_iv_history.py`（argparse；`sys.stdout.write` 摘要）：
  - `--symbol`（必填，可多次/逗号分隔）、`--days 30`（从 `--end` 往前数**自然日**，跳过周末；30 ≈ `MIN_SAMPLES=20` 的 1.5×）、
    `--end`（默认今天 UTC）、`--out-dir`（默认 `IV_HISTORY_DIR` 或 `data/history/iv`）、`--sleep 0.3`、`--dry-run`；
  - 逐日 `fetch_calls → pick → 收集`，最后按 symbol 一次 `record_samples`；单日 `DataSourceError` → 跳过并计数；
  - stdout 一行：`symbol=NVDA days=30 picked=27 skipped=3 added=27 total=27 first=… last=…`；退出码：参数/全失败 0→2
- [ ] 测试：
  - `tests/test_sources_dolthub.py`：`atm30_query` 逐字 + 非法 symbol/day 拒；`fetch_calls` 的 URL/params/headers；
    rows 字符串数字解析；`rows` 非数组 / 缺列 / 非数字 → 精确错误
  - `tests/test_iv_backfill.py`：`pick` 矩阵（20/45 天边界、窗口外忽略、`vol<=0` 忽略、delta 并列取近到期/低行权价、×100）；
    `merge_history`（跳过已有日期、坏行 `ValueError`、重复运行幂等、行格式逐字、忽略 `src` 等多余键）；`record_samples` 原子写
  - `tests/test_backfill_iv_history_cli.py`：FakeTransport 注入——跨周末跳过、`--dry-run` 不写盘、摘要与退出码
- [ ] `scripts/mutmut_scope.py`：`batch41`（`services/sources/dolthub.py` + `services/iv_backfill.py`；
  测试：上述 3 个测试文件）
- [ ] 文档：`data/history/README.md`（加「IV 回填」命令 + 近似口径说明）、`docs/config_reference.md`（8-15 段补「冷启动回填」）、
  `docs/task-cards/README.md` 8-15b 行、卡片 + 证据

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] 不改 live 链路：`us_stock.py` / `iv_history.py` / `gex.py` 零改动；不改 `models/**`、`engine/**`、`thresholds.py`、`api/**`
- [ ] 不引新依赖（DoltHub 走现有 `httpx`/`DataSourceBase`）
- [ ] **不在 CI / 定时任务里跑回填**（DoltHub 慢：单日查询 10–40s；区间查询会 deadline exceeded）——只作离线手工命令
- [ ] 不做全量 2019→今（默认只回 30 天；`--days` 可加大但耗时长，文档写明）
- [ ] **不做任何「按 CBOE 口径校正」的系数**（不发明系数；只如实标近似 + 写偏差）

## 4. 裁决 (Constraints)

- **D1**：近似口径 `dolthub_atm30_approx`（到 `day+20..45` 天到期窗内、`|Δ−0.5|` 最小 call 的 `vol×100`）；
  与 CBOE `iv30` 有系统偏差（实测同日 NVDA 56.1 vs 50.5，约 +10%）——**只用于冷启动**；随 live `iv30` 累积逐步稀释；
  分位为相对排名，对常值偏差不敏感，但**不写校正系数、不改 8-15 的口径**
- **D2**：只补缺失日；已有日期一律不覆盖（live 值永远优先）；重复运行幂等
- **D3**：**逐日**窄查询（区间查询会 `context deadline exceeded`，已实测）；`--sleep 0.3` 节流；
  单日失败跳过并计数、不中断；单 symbol 全失败不写该文件
- **D4**：写盘格式与 8-15 完全一致（`date` / `iv30`），额外 `src` 标注；`iv_history` 的读取忽略多余键（现状已如此，不改）
- **D5**：退出码：参数错 / 全失败 → 2；部分日跳过 → 0（摘要 `skipped=` 如实写）

## 5. 验收标准 (Acceptance Criteria)

- [x] dolthub 客户端 / 查询用例 <!-- check: uv run pytest tests/test_sources_dolthub.py -q --no-cov -->
- [x] 回填纯函数用例 <!-- check: uv run pytest tests/test_iv_backfill.py -q --no-cov -->
- [x] CLI 用例 <!-- check: uv run pytest tests/test_backfill_iv_history_cli.py -q --no-cov -->
- [x] 8-15 回归（iv_history / us_stock） <!-- check: uv run pytest tests/test_iv_history.py tests/test_adapters_us_stock.py -q --no-cov -->
- [x] 模型 / 引擎 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/engine/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch41`：survived = 0 或逐条记录等价/补测


## 6. 回退方案

删 `services/sources/dolthub.py`、`services/iv_backfill.py`、`scripts/backfill_iv_history.py`、3 个测试文件与文档行/卡片/证据；
回退后 8-15 行为不变（回填只是往 gitignore 的 `data/history/iv/*.jsonl` 追加记录）。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- 新增 `services/sources/dolthub.py`：`DEFAULT_BASE_URL` / `REQUEST_HEADERS` / `SYMBOL_PATTERN` / `DELTA_LOW|HIGH`；
  `OptionRow`（frozen+slots）；`atm30_query(symbol, day)`（symbol/day 先校验，非法 `ValueError`）；
  `DoltHubOptionsClient(DataSourceBase)`：`fetch_calls(symbol, day)`（`get_json` + `params={"q": sql}`）；
  `query_execution_status != "Success"` → `DataSourceError("dolthub 查询失败：…")`；rows/行/数字解析（字符串数字 → float）；
- 新增 `services/iv_backfill.py`：`MIN_DAYS_TO_EXPIRY=20`/`MAX_DAYS_TO_EXPIRY=45`/`TARGET_DELTA=0.5`/`SRC_TAG`；
  `pick_atm30_iv`（窗口 + `vol>0` + `|Δ−0.5|` 最小 → 并列取近到期 → 再取低行权价；`×100`）；
  `samples_from_rows`；`existing_days`；`merge_history`（原行保留 + 缺失日升序追加 `src` 标注）；
  `record_samples`（原子写 `Path.replace`，返回 (added, skipped)）；
- 新增 `scripts/backfill_iv_history.py`：`--symbol/--days 30/--end/--out-dir/--sleep 0.3/--base-url/--dry-run`；
  `_validate` / `_weekdays`（`WEEKEND_START=5` 跳过周末）/ `_collect` / `_persist` / `_Outcome`（一行摘要）；
  单日失败或候选为空 → 计 `skipped` 不中断；至少取到一日 → exit 0，否则 2；
- 测试：`tests/test_sources_dolthub.py`（20 条）、`tests/test_iv_backfill.py`（21 条）、`tests/test_backfill_iv_history_cli.py`（10 条）；
- `scripts/mutmut_scope.py`：`batch41`（`dolthub.py` + `iv_backfill.py`；3 个测试文件）；
- 文档：`data/history/README.md` §7（命令 + 口径/偏差 + 慢查询说明）、`docs/config_reference.md`（8-15b 段）、README 8-15b 行。

### 7.2 裁决执行与备注

- **D1/D2** 按卡：近似口径 `dolthub_atm30_approx`（+10% 偏差如实写进卡/文档），只补缺失日、live 值不覆盖；
- **D3** 按卡：逐日窄查询（区间查询失败已在 §0 记录）；`--sleep` 默认 0.3s；单日失败/无候选计 `skipped`；
- 实现期修正：首版脚本触发 ruff 4 条（`C901`/`PLR0912`/`PERF203`/`PLR2004`）→ 拆分为 `_validate/_collect/_persist/_Outcome/_Settings`
  并把循环内 try 抽到 `_rows_or_none`；另：一次 PowerShell 文本替换把 `iv_backfill.py` 中文写成乱码 → 用编辑器整文件重写并复核；
- 未做（按 §3）：不改 live 链路、不在 CI 跑回填、不做校正系数。

### 7.3 变异 `batch41`（`dolthub.py` + `iv_backfill.py`，213 变异体）

- **213 变异体 / 205 killed / survived = 8**（2.87 mutations/s）；首轮 survived=11 → 处置：
  - 新增精确断言杀掉 3 个：`atm30_query` 的 `raise ValueError(None)`（坏 day 的错误消息要逐字）、
    `DoltHubOptionsClient.__init__` 漏传 `attempts`（补「`attempts=2` → 传输被调用 2 次」用例）、
    `existing_days` 把空行 `continue` 改 `break`（补「空行之后仍有有效行」用例）；
- 重跑后 8 个幸存体**均为等价**（历史 JSONL 内容纯 ASCII ⇒ 编码 / 转义开关不可观测，与 8-15 同源结论）：
  - `iv_backfill.merge_history__mutmut_9 / _11 / _12`：`json.dumps(..., ensure_ascii=None / 省略 / True)`；
  - `iv_backfill.record_samples__mutmut_4 / _6`：`read_text(encoding=None / "UTF-8")`；
  - `iv_backfill._write_atomic__mutmut_11 / _13 / _15`：`write_text(text, encoding=None / 省略 / "UTF-8")`。

### 7.4 验证数据

- 全量 `uv run pytest -q`：**2652 passed / 分支覆盖 99.62%**；
  `ruff check`（All checks passed）/ `ruff format --check`（332 files）/ `mypy`（204 files）/
  `lint-imports`（11 kept, 0 broken）全绿；
- 期间修正两处：① ruff 4 条（脚本 `C901`/`PLR0912`/`PERF203`/`PLR2004`）→ 脚本重构为
  `_validate/_collect/_persist/_Outcome/_Settings`，循环内 try 抽到 `_rows_or_none`；
  ② `tests/test_architecture.py::test_engine_layer_has_no_instrument_names` 红 —— `iv_backfill.py` docstring 里写了品种名
  → 改成「该标的」后复验绿；
- 另有一次误操作：PowerShell `Get-Content`/`Set-Content` 往返把 `iv_backfill.py` 中文写成乱码 → 用编辑器整文件重写并复跑 53 测试通过。

