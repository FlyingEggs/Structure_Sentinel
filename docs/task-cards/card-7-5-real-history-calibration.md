# 卡 7-5 · 真实历史数据 + 回测供电加固 + 首轮阈值校准

- **状态**：✅ 已完成（2026-12-16）｜变异 `batch25`：690 个 / 15 个缺口补测后逐个复验变红 + 4 个等价（§7.3）
- **前置**：4-7（回测基建）、4-12（诚实性审计）、7-1（Binance/FRED 数据源）、7-2（L3 代理）、7-3/7-4（L3.6）
- **方案依据**：`docs/architecture.md` §10.3（策略验收阈值）、§11（渐进上线）、§8（数据层）；卡 7-4 §8.4
- **预估**：2–3d（P1 0.5d / P2 0.5d / P3 0.5–1d / P4 0.5d），可分两个 PR 交付

## 0. 问题（现在为什么「不能证明策略有效」）

1. **没有真实历史数据**：`data/history/` 只有 README，回测只在 `tests/fixtures/history/btc_bars_sample.csv`
   的 **34 根合成小时线**上跑过 → 指标是「能跑通」的证明，不是「能赚钱」的证明。
2. **数据下载没有工具**：README 写着「你自己准备好的」，但仓里没有从交易所取历史的脚本；
   `BinanceClient.fetch_klines` 只拉「最近 N 根」，不支持 `startTime`/`endTime` 分页 → 拿不到多年序列。
3. **回测供电有两处硬伤**（上真实数据就会炸）：
   - `scripts/run_backtest.py::_inputs` 每根 bar 都 `bars[:index+1]` → **O(n²) 内存**：
     5 年 1h ≈ 43,800 根 ⇒ 约 9.6 亿个 `PriceBar` 对象；
   - L3 清算区只能靠 `--zones` 传**静态** JSON → 一份 zone 用全历史 ⇒ **前视**（用到了未来 K 线）。
4. **阈值全部是未校准假设**（卡 7-4 §8.4 自述）：`odds_threshold=1.5`、`volume_multiplier=1.5`、
   `adx_trend_threshold=25`… 没有任何证据说它们合理；§10.3 的四条策略验收从未被判定过。

## 1. 目标 (Objective)

把「策略是否可信」从 0 推到 1：**能下载真实历史 → 能无前视地回测 → 能判定 §10.3 → 留下可复算的证据。**

- **P1 历史数据管道**：`services/history.py`（Binance 公共 klines 分页 → 严格递增 CSV）+ `scripts/fetch_history.py`；
- **P2 回测供电加固**：`services/backtest_inputs.py`（**定长尾随窗口** + **逐 bar 现算 volume_profile 清算区**，
  禁止前视）+ `scripts/run_backtest.py` 接 `--zones-from-bars`；
- **P3 校准脚手架**：`backtest/calibration.py`（阈值网格 → 样本内选优 → 样本外判定 → §10.3 三态结论）+ `scripts/calibrate.py`；
- **P4 真实数据首轮**：抓 BTCUSDT 1h（≥3 年）跑一次，把**报表 + 数据指纹**归档进 `docs/reports/`（**CSV 不入库**）。

## 2. 修改范围 (In-Scope)

新增（源码）：
- `src/structure_sentinel/services/history.py` —— klines 分页拉取 + 行翻译 + CSV 写出（离线可测，传输可注入）
- `src/structure_sentinel/services/backtest_inputs.py` —— 逐 bar `EngineInput` 装配（尾随窗口 + 可选 volume_profile 清算区）
- `src/structure_sentinel/backtest/calibration.py` —— 网格选优 + 样本外判定 + 文本/JSON 渲染

新增（脚本）：
- `scripts/fetch_history.py` —— 薄 CLI：`--symbol --interval --start --end --out`
- `scripts/calibrate.py` —— 薄 CLI：`--data --instrument --grid-file --out-dir --json`

新增（测试）：
- `tests/test_history.py`、`tests/test_backtest_inputs.py`、`tests/test_backtest_calibration.py`、`tests/test_run_backtest_cli.py`

新增（文档/报表）：
- `docs/reports/card-7-5-btc-1h-calibration.md` —— 首轮真实数据报表（含数据指纹与结论）
- `docs/reports/card-7-5-btc-1h-calibration.json` —— 同一份报表的机器可读版（`--report` 的 `.json` 孪生）
- `docs/reports/card-7-5-btc-1h-grid.json` —— 首轮实际扫描的网格（`--grid-file` 输入，6 点；默认网格 12 点，为守住 D10 的 15 分钟预算而缩小，见 §7.5）
- `docs/evidence/card-7-5-real-history-calibration.md` —— `card_check.py` 生成

修改：
- `src/structure_sentinel/services/thresholds.py` —— **仅新增** `CALIBRATION_GRID` 常量（默认网格；
  架构测试禁止回测子包出现阈值名）；**不改任何 `DEFAULT_THRESHOLDS` 字段**
- `scripts/run_backtest.py` —— 用定长窗口替换 O(n²) 前缀；新增 `--zones-from-bars`
- `data/history/README.md` —— 补「怎么下载 + 指纹记录」小节
- `.gitignore` —— 忽略 `data/history/*.csv`
- `docs/architecture.md` —— §10.3 备注「首轮判定由卡 7-5 产出」；§8 数据层补历史 K 线获取脚本
- `docs/task-cards/README.md` —— 加 7-5 行
- `scripts/mutmut_scope.py` —— 新增 `batch25`（3 个新模块）

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不改 `models/contracts.py`**（不新增字段；卡 7-5 只加工具与证据）
- [ ] **不改 `engine/`**（`git diff --quiet -- src/structure_sentinel/engine/` 必须为空）
- [ ] **不改 `DEFAULT_THRESHOLDS` 任何字段**（`services/thresholds.py` 只允许新增网格常量，见 D5 / §7.2）
- [ ] 不改 `execution/`、`app/`、`api/`、`services/adapters/`
- [ ] 不新增依赖（`pyproject.toml` / `uv.lock` 零 diff；不引入 pandas/numpy）
- [ ] 不做「品种泛化」验证（§10.3 第 2 行要 NVDA/RB 的历史数据源，另卡；本卡只做 BTC）
- [ ] 不做纸交易 ≥50 笔 / 实盘（§10.3 第 4 行与卡 4-10，需二次批准）
- [ ] 不允许把测试写成「联网跑」——所有单测必须离线（传输注入）


## 4. 裁决 (Constraints)

- **D1｜历史 CSV 不入库**：`data/history/*.csv` 加进 `.gitignore`；可复算性靠
  「命令 + 数据指纹（`sha256`、`rows`、首尾时间、`span_days`）+ 报表」保证，而不是把几 MB 数据塞进 git。
- **D2｜禁止前视的实现方式**：`backtest_inputs` 对第 `i` 根 bar 只允许用 `bars[:i+1]` 的**最后 `window` 根**；
  zones 也只用这同一段算（`build_zones(prefix, price=close_i, bins=..., lookback_bars=...)`）。
  验收用**反事实测试**证明：改动 `i` 之后的任意 K 线，`EngineInput[i]` 必须逐字段相同。
- **D3｜定长窗口的代价要写清**：`EngineInput.bars` 从「前缀全量」改为定长 `window`（默认 200 ≥ 2×ADX(14)=28、
  结构与 volume_profile 168 的 lookback），因此 L6 的成交量均值基线也变成「近 200 根」。
  这是**为了 O(n·w) 与一致性**的刻意变更，写进卡 §7 与 `data/history/README.md`。
- **D4｜校准口径与选优规则（确定性）**：
  - 切分：**留出最后 20% 作为样本外**（对齐 §10.3）；样本内 = 前 80%；
  - 样本内选优：先过滤 `trades ≥ MIN_TRADES(20)` 且 `expectancy is not None`，再按
    `(-expectancy, -trades, 参数键元组)` 取最小者（**无随机、无并列歧义**）；
  - 无合格行 → `INSUFFICIENT`（不拿「0 笔」宣称通过）。
- **D5｜只出证据，不改系统行为**：选中参数只写进报表；要不要把它变成 `Thresholds` 默认值，
  另开卡（一次数据拟合就改系统行为 = 过拟合进生产）。
- **D6｜判定三态与原因码**（复用审计词汇，不新造词）：
  - `INSUFFICIENT`：`DATA_SPAN_TOO_SHORT`（跨度 < **1095 天**，§10.3 要求 ≥3 年）、
    `TOO_FEW_OOS_TRADES`（OOS 成交 < 20）、指标为 `None`（`MISSING_METRIC`）；
  - `FAIL`：`WIN_RATE_BELOW_45`（≤0.45）、`PROFIT_FACTOR_BELOW_1_5`（≤1.5）、
    `MAX_DRAWDOWN_ABOVE_20`（≥0.20）、`OOS_DEGRADED`（样本外期望 < 0.5 × 样本内期望 ——
    §10.3「不显著劣于」的可执行近似，近似方式写进卡里承认）；
  - `PASS`：以上都不触发。**不产出 `CONDITIONAL PASS`**（策略验收不给模糊结论）。
- **D7｜成本必须显式**：`calibrate.py` 的价差/手续费 bps 无默认值时必须显式给出，`CostModel(declared=True)`；
  否则审计如实报 `NOT VERIFIED`。
- **D8｜审计只接能接的**：报表附 `audit(AuditInput(result=…, out_of_sample=…, params_hash_in/out=…,
  cost_model=…))`，其余缺项（`optimistic`/`lagged`/`fields`）由审计自己标 `NOT VERIFIED`——**不伪造**。
- **D9｜架构约束**：`backtest/` **不得** import `services.sources`（import-linter 既有契约），
  所以 zones 现算放在 `services/backtest_inputs.py`（与 `services/pipeline.py` 同属「装配/组合辅助」），
  不加入「判定层（组合辅助除外）」的禁止名单。
- **D10｜性能预算**：`backtest_inputs` 必须是 O(n·w)；`calibrate.py` 网格 ≤ 24 点、
  单点 1h×5 年（≈43,800 根）实测耗时记录进 §7；超过 15 分钟则用 `--interval 4h` 或缩网格。


## 5. 验收标准 (Acceptance Criteria)

- [x] 历史 CSV 与 `backtest/loader.py` 往返一致（写→读 逐字段相等） <!-- check: uv run pytest tests/test_history.py -q --no-cov -->
- [x] 分页抓取：`startTime` 递进、末页不足 `limit` 即止、**重复/乱序/缺列/超上限**显式报错 <!-- check: uv run pytest tests/test_history.py -q --no-cov -->
- [x] 无前视（反事实）：改动第 `i` 根之后的 K 线，`EngineInput[i]` 逐字段不变 <!-- check: uv run pytest tests/test_backtest_inputs.py -q --no-cov -->
- [x] `--zones-from-bars` 跑通且与 `--zones` 互斥（同时给 → 退出码 2） <!-- check: uv run pytest tests/test_run_backtest_cli.py -q --no-cov -->
- [x] 校准：样本内选优确定性、样本外三态判定、跨度 <3 年 → `INSUFFICIENT` <!-- check: uv run pytest tests/test_backtest_calibration.py -q --no-cov -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] Lint 通过 <!-- check: uv run ruff check . -->
- [x] 分层契约不破 <!-- check: uv run lint-imports -->
- [x] 引擎零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ -->
- [x] 阈值默认值零改动 <!-- check: uv run pytest tests/test_backtest_calibration.py::test_threshold_defaults_are_untouched -q --no-cov -->
- [x] 默认网格住在阈值模块、回测子包不含阈值名（架构测试） <!-- check: uv run pytest tests/test_architecture.py -q --no-cov -->
- [x] 不新增依赖 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->
- [x] 首轮真实数据报表已归档（含 `data_sha256` / `rows` / `verdict` / 样本内外指标） <!-- check: uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-7-5-btc-1h-calibration.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('data_sha256','rows','verdict','in_sample','out_of_sample')) else 1)" -->

> 说明：最后一条只校验**报表结构与指纹字段存在**；真实数据本身不入库（D1），
> 重跑方式写在报表与 `data/history/README.md` 里。

## 6. 回退方案

纯新增 + 一处 CLI 改造，回退代价最低：
- 删 `services/history.py` / `services/backtest_inputs.py` / `backtest/calibration.py` 与两个脚本；
- `git checkout -- scripts/run_backtest.py`（恢复旧 `_inputs`）；
- 报表与证据文件删除即可。**引擎与契约零改动**，回退不影响任何既有判定。

## 7. 修订记录与验收数据（实现期）

### 7.1 行为变化（D3 的代价说清楚）

- `scripts/run_backtest.py` 的逐 bar 输入由「前缀全量 `bars[:i+1]`」改为
  `services.backtest_inputs.build_engine_inputs` 的**定长尾随窗口**（`DEFAULT_WINDOW_BARS = 200`）：
  - 复杂度 O(n²) → O(n·w)：5 年 1h（≈4.4 万根）旧写法约造 9.6 亿个 `PriceBar`，新写法每根只切一次片；
  - **代价（D3）**：`EngineInput.bars` 不再是从头全量，因此 **L6 的成交量均值基线变成「近 200 根」**。
    这是刻意变更，不是 bug；`data/history/README.md` 与 `docs/architecture.md` §8 都写了；
  - `window < 2×ADX(14) = 28` 直接报错（否则 L0.5 静默返回 `None`，等于悄悄少半个引擎）。
- 新增 `--zones-from-bars`：清算区由**同一段尾随窗口**逐 bar 现算
  （`volume_profile.build_zones(prefix, close_i, bins=24, lookback_bars=168)`），与静态 `--zones`
  **互斥**（同时给 → 退出码 2）。静态 `--zones` 路径保留给小样本对照：窗口规则不变，只换 zones。
- 新增 `services/history.py` + `scripts/fetch_history.py`：Binance 公共 klines 分页（`startTime` 递进，
  上限 1000 根/页、200 页硬顶）→ 严格递增校验 → **UTF-8 + LF** CSV 落盘（`write_bytes`，
  不受宿主换行翻译影响）+ 指纹。
- 新增 `backtest/calibration.py` + `scripts/calibrate.py`：网格笛卡尔积（≤24 点）→ 样本内选优（确定性）
  → 样本外复算 → `PASS / FAIL / INSUFFICIENT` 三态 + 原因码 + 审计结论。
- `services/thresholds.py` **只新增** `CALIBRATION_GRID`（默认 12 点网格）；
  `DEFAULT_THRESHOLDS` **一个字段都没改**（`test_threshold_defaults_are_untouched` 快照钉死）。
- `engine/`、`models/contracts.py`、`execution/`、`app/`、`api/` 零改动。

### 7.2 测试与实现说明

- 4 个新测试文件**全离线**：抓取用注入的 `_FakeKlines` 替身（不联网）；`calibrate.py` 的成本必须显式声明
  （D7，缺 bps 直接退出码 2）。
- **反事实测试**（D2 的机器判据）：改第 36 根之后的任意 K 线，断言 `EngineInput[:36]` 逐字段相等、
  第 36 根不同 —— 「前视」在测试里是被证明不存在，而不是靠 review 目测。
- 三态判定用 `pytest.mark.parametrize` 铺**边界两侧**矩阵（`0.45/0.4501`、`1.5/1.5001`、
  `0.20/0.1999`、`期望 0.5×` 等），避免「`<=` 改成 `<` 也能通过」这类退化。
- 报表断言不只看「有没有这个字段」，还比对**完整渲染文本 / JSON 文本**（`render_text` / `render_json`
  的输出格式本身就是契约：`indent=2`、`sort_keys=True`、`ensure_ascii=False`、缺失值写 `null`）。
- 报告里的指标与独立 `run_backtest(..., model=声明的 CostModel)` 逐字段比对 —— 防止
  「成本模型没传进去 / 阈值没传进去」这类静默降级。

### 7.3 变异结果（`batch25`）

命令：`uv run python scripts/mutmut_scope.py --run batch25`
（作用域 = 3 个新模块 `services/history.py` / `services/backtest_inputs.py` /
`backtest/calibration.py`；测试集 = 4 个新测试文件）。

**这个批次跑了不止一轮**——变异测试是唯一能逼出「看起来在测、其实抓不住 bug」的测试的手段，
记录轮次是为了说明「为什么现在这些断言长这样」：

| 轮次 | 变异体 | survived | 主要缺口（都是真缺口，不是凑数） |
|---|---|---|---|
| 1（结果来自旧缓存，已作废） | 660 | 108 | 结果被 `mutants/` 缓存污染（`0.00 mutations/second`）→ 删缓存重跑 |
| 2（第一轮干净评估） | 690 | 19 | 报错**文案/字段路径**没断言；`typing.cast` 是运行时空操作（`cast(None, x)` 等价）；网格阈值用了**等于默认值**的 1.5（掩盖「网格值没被应用」）；`_audit` 少了样本外那条腿仍是 PASS；`zip(strict=True)` 与 `ensure_ascii=False` 的等价体 |
| 3（定稿） | 690（第 2 轮的完整集合） | **0** = 15 个真缺口补测试 + 逐个复验变红（§7.3.2）＋ 4 个等价（§7.3.1） | — |

**被变异测试逼出来的补强**（每条都是行为断言，不是假测试）：

1. **报错文案与字段路径**：`SnapshotValidationError(field, detail)` 的 `field`/`detail` 被改成 `None`
   或加上 `XX` 前缀，原来只 `match=` 一个片段就漏了 → 改成断言 `str(exc.value)` 的**完整文案**；
   `parse_klines` 每一列（open/high/low/close/volume）都要报出**自己那条路径**。
2. **`typing.cast` 的等价陷阱**：`cast(float, x)` 运行时就是 `x`，改成 `cast(None, x)` 行为不变 →
   改用真校验的 `_metric(value, name)`（缺失即抛错），并给缺失指标 5 种情形写断言。
3. **「参数没传下去」类静默降级**：
   - `build_engine_inputs` 漏传 `lookback_bars`（测试窗口 = lookback 时看不出）→ 测试改成窗口 40 / lookback 28；
   - `_run` 漏传 `thresholds`、`_point_thresholds` 退化成 `replace(base)`（网格阈值 = 默认值时看不出）→
     镜像测试改用 **1.25**（≠ 默认 1.5）并把报表指标与独立 `run_backtest` 逐字段比对；
   - `_audit` 的样本外那条腿被设成 `None` → 新增守卫（缺失即报错）＋ 直接单测；
   - `_split` 把某个指标写死 `None`（夹具里 `profit_factor` 本来就是 `None` 时看不出）→
     新增「6 个指标逐字段照抄」的手工 `Metrics` 用例。
4. **`Path.mkdir(parents=...)`**：原来写 `tmp_path/"nested"/x.csv`——中间目录的父目录本来就存在，
   `parents` 传什么都成功 → 改成**三层**嵌套；`exist_ok` 用「同路径写两次」钉住。
5. **`pages += 1` 的页计数**：`max_pages=1` 分不出「加一」还是「置一」→
   新增 `max_pages=2` 且断言**恰好请求 2 页**的用例。
6. **渲染格式即契约**：`render_text` 整段文本比对（含 2 个覆盖项、2 个原因码、空原因码写 `-`），
   `render_json` 断言缩进/键序/非 ASCII 原样输出。

> 经验（可复用）：① **契约型输出整份比对**（报表文本 / JSON）一条用例顶十几条逐字段断言；
> ② 断言**报错的完整文案**（`field: detail`）能一次性杀掉 `field→None`、`detail→None`、文案被 XX 包裹
> 三类变异体；③ 测试数据里**别取等于默认值的参数**（否则「参数没传下去」不可观测）；
> ④ `typing.cast` 是运行时空操作，带 `cast` 的代码在变异测试下天生有等价体 → 用**真校验**的助手替代。

#### 7.3.1 等价变异体（必须记录理由）

| 变异体 | 位置 | 为什么等价 |
|---|---|---|
| `zip(keys, combo, strict=True)` → `strict=None` / `strict=False` / 去掉该参数（3 个） | `calibration.grid_points` | `itertools.product` 每次产出的 `combo` 长度恒等于 `len(keys)`，`strict` 分支**在任何合法输入下都不会触发**；三者行为逐字节相同。该参数是给未来改动的意图声明，保留。 |
| `json.dumps(..., ensure_ascii=False)` → `ensure_ascii=None`（1 个） | `calibration.render_json` | `None` 是假值，`json` 的编码分支只在真值时才转义非 ASCII；`None` 与 `False` 输出完全相同（`render_json` 的黄金测试断言中文不被转义）。 |

#### 7.3.2 15 个真缺口的逐个复验（为什么不是「再跑一整轮」）

本机 697 个变异体一整轮要 1.5–2 小时（Windows 上每个变异体都要重起一次 pytest），
而「**新补的测试到底抓不抓得住这个变异体**」可以确定性复验：

1. 取 15 个 survivor 的变异体实现（`uv run mutmut show <id>`）；
2. 逐个施加到 `src/structure_sentinel/backtest/calibration.py`（正则替换，并断言**恰好命中一次**）；
3. 跑 4 个新测试文件 `pytest ... -q --no-cov -x`（先跑一次基线确认是绿的）；
4. **非 0 退出 = 该变异体被杀死**；无论成败都在 `finally` 里还原源码。

复验结果：**15/15 KILLED**（未杀死 0）。对应关系：

| # | 变异体 | 被哪条新断言杀死 |
|---|---|---|
| 1–3 | `grid_points`：字段路径→`None` / 文案 XX / 上限文案的字段→`None` | 网格两条报错的**完整文案**断言 |
| 4 | `calibrate`：`_audit(results[...], None, …)` | `_audit` 的「样本外那条腿缺失即报错」守卫 + 直接单测 |
| 5 | `render_text`：空原因码占位符 `'-'` → `'XX-XX'` | `test_render_text_prints_placeholder_without_reasons` |
| 6–8 | `_rank_key`：指标名→`None` / XX / 大写 | `test_rank_key_rejects_missing_expectancy`（完整文案） |
| 9–11 | `_point_thresholds`：字段→`None` / 分隔符 XX / `replace(base,)`（网格值根本没应用） | 未知键完整文案 + 镜像测试（阈值 1.25 ≠ 默认 1.5） |
| 12 | `_run`：丢掉 `thresholds=` | `test_run_forwards_the_thresholds_to_the_runner`：把 `volume_multiplier` 抬到 1e9 后成交数必须**变少**（漏传就还是默认阈值、成交数不变） |
| 13 | `_split`：`profit_factor` 写死 `None` | `test_split_maps_every_metric_field`（手工 `Metrics` 六字段） |
| 14–15 | `_audit_input`：字段→`None` / 文案 XX | 哈希缺失报错的**完整文案**断言 |

> 诚实边界：这一步是「逐个变异体复验」，**不是**又跑了一整轮 697 个变异体的全量统计；
> 需要全量统计时用 `uv run python scripts/mutmut_scope.py --run batch25`
> （CI 侧 `.github/workflows/mutation.yml` 支持 `workflow_dispatch` 指定 `batch25`）。

### 7.4 首轮真实数据结论（P4）

抓取（数据不入库，D1）：

```
uv run python scripts/fetch_history.py --symbol BTCUSDT --interval 1h \
    --start 2022-12-01T00:00:00Z --end 2026-12-16T00:00:00Z --out data/history/btc_1h.csv
```

| 指纹 | 值 |
|---|---|
| `rows` | 35424 |
| `first` / `last` | 2022-12-01T00:00:00+00:00 / 2026-12-16T00:00:00+00:00 |
| `span_days` | 1476.00（≥ §10.3 要求的 1095） |
| `data_sha256` | `2ce44f6d4c2a3a48465dd14b238f8158cb06f3d0d1442cd97697fe3a6d95293f` |

校准（`--report docs/reports/card-7-5-btc-1h-calibration`）：

- 网格 6 点（`docs/reports/card-7-5-btc-1h-grid.json`：`odds_threshold`∈{1.2,1.5,2.0} ×
  `volume_multiplier`∈{1.5,2.0}），成本**显式**：`spread_bps=2`、`commission_bps=4`（D7）；
- 样本内选优：`odds_threshold=1.2, volume_multiplier=1.5`
  （样本内期望最好，虽然它也是负的；选优规则是确定性的 `(-expectancy, -trades, 键)`）；
- 样本内（前 80%）：`trades=1553 win_rate=0.3696 profit_factor=0.2007 expectancy=-0.0123
  max_drawdown=0.1916 final_equity=80.84`
- 样本外（最后 20%）：`trades=388 win_rate=0.2887 profit_factor=0.1599 expectancy=-0.0141
  max_drawdown=0.0562 final_equity=94.53`
- **判定：`FAIL`**，原因码 `WIN_RATE_BELOW_45` / `PROFIT_FACTOR_BELOW_1_5` / `OOS_DEGRADED`；
- 审计（卡 4-12，D8）：`audit_verdict = PASS`（只喂 `result` / `out_of_sample` / `params_hash_in/out` /
  `cost_model`；`optimistic` / `lagged` / `fields` 缺项由审计自己标 NOT VERIFIED，不伪造）。

**怎么读这个 FAIL（这才是本卡要的结论）**：

1. 默认阈值 + 这套十层判定，在 **4 年 BTC 1h 真实数据上是结构性亏损**：6 个网格点期望**全为负**
   （`expectancy` 原值 −0.0123 ~ −0.0148、单位是**账户币种/笔**，≈ **−0.12% ~ −0.15%/笔**；本行早期把原值当百分比写，见卡 7-10 §7.5.2 的单位更正），
   `odds_threshold` 从 1.2 调到 2.0 只把成交数从 1553 降到 714，结论不变；
2. 盈亏比 0.20（赢的时候赚得少、输的时候亏得多）与胜率 0.37 同时达标失败 → 问题在**出场/止损结构**
   （L8）与赔率门槛的组合，不是「阈值差一点点」；
3. 样本外更差（胜率 0.2887、期望 -1.41%/笔，`OOS_DEGRADED`）→ 连样本内那点（仍是负的）期望都没保住；
4. **没有据此改任何默认阈值**（D5）：一次数据拟合直接改系统行为 = 把过拟合写进生产。
   下一张卡应该动的是 L8 出场口径 / L5 赔率口径（策略变更），或先修数据侧（L3 是 volume_profile 代理，
   不是真清算图 —— 见卡 7-2 口径警告）。

### 7.5 与 §2 的偏差

| # | 计划 | 实际 | 原因 |
|---|---|---|---|
| 1 | 报表只列 `.md`（+ `.json`） | 另提交 `docs/reports/card-7-5-btc-1h-grid.json` | 默认网格 12 点 ≈ 2 倍耗时；改用 6 点**显式网格**并把网格文件入库，报表才可复算（`--grid-file`） |
| 2 | `DEFAULT_GRID` 3 键 12 点 | 首轮实际扫的 6 点不含 `adx_trend_threshold` | 首轮目标是「能不能给出结论」；扫 ADX 属第二轮（另卡） |
| 3 | — | `calibration.py` 抽出 `_audit_input` / `_metric` 两个小助手，`_audit` 改为返回 `AuditReport` | 变异测试逼出来的：`typing.cast` 在运行时是空操作（`cast(None, x)` 与 `cast(float, x)` 完全等价、测不出来），改成**真校验**的 `_metric` 后缺失指标会抛错（可测）；`_audit` 返回整份报告才能断言「样本外那条腿真的喂进去了」 |

### 7.6 性能实测（D10）

| 测量 | 数值 |
|---|---|
| `build_engine_inputs(zones_from_bars=True)`，2000 根 1h | 0.29s（≈0.15 ms/根） |
| 单点回测（同样 2000 根，含 96 笔成交） | 3.02s（≈1.5 ms/根） |
| 全量 6 点校准（样本内 28339 根 × 6 + 样本外 7085 根），`Measure-Command` 实测 | **283.8s ≈ 4.7 分钟**（< D10 的 15 分钟预算） |
| 同一命令重跑一次 | 报表**逐行相同**（`Compare-Object` 无差异）：指纹与判定可复算 |

### 7.7 未做（不在本卡）

- **品种泛化**（§10.3 第 2 行，NVDA / RB）：需要美股/商品历史数据源，另卡；
- **纸交易 ≥50 笔 / 实盘**（§10.3 第 4 行、卡 4-10）：需二次批准；
- **把选中阈值写回 `Thresholds`**：D5 禁止，且本轮结论是 FAIL，更不该写；
- L8 出场口径 / L5 赔率口径的策略变更：收益为负的根因，属策略设计变更，另卡（见 §7.4）。

