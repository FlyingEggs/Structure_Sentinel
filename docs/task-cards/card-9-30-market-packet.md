# 卡 9-30 · 标准化输入包（每品种一份 `packet.json`，供 9-31 LLM）

- **状态**：📝 待批准（2026-12-21）
- **前置**：9-29（`data/pools/watchlist.json`，230 品种池）、9-28（`data/bars/<asset>/<SYMBOL>.json` 缓存 + `bars_pool.parse_bars` / `detect_gaps`）、9-17（`watchlist_report.py --out-json` 的十层日报 JSON 形状）
- **预估**：0.5d

## 0. 背景（9-28/9-29 之后的下一步）

架构定位（用户 2026-12-21 拍板）：**程序采集 + 标准化 → AI 在硬约束内叙事 → 人工决策**。

- 9-28 给了**日线**（230 品种批量缓存 + 缺口/过期检测）；
- 9-29 给了**品种池**（`data/pools/watchlist.json`，10/200/20）；
- 9-17 给了**十层日报 JSON**（`--out-json`，含 `tier/decision/direction/价位/R:R/闸门/缺失层/波段/逐层 reasoning/参考 model`）。

**本卡把三者按品种汇成一份「干净、带缺失标记」的输入包**，9-31 的 LLM 层直接吃它——程序不在包里做任何叙事或决策，
缺什么就显式写 `MISSING`，**不联网、不猜、不填 0**。

## 1. 目标

1. **`src/structure_sentinel/services/market_packet.py`（新，纯函数、零 I/O）**：
   `tail_bars` / `bar_stats` / `packet_bars` / `packet_ten_layer` / `build_packet` / `build_manifest` / `render_markdown`；
2. **`scripts/build_packets.py`（新）**：读池 + 日线缓存（+ 可选 9-17 JSON）→ 逐品种写 `data/packets/<asset>/<SYMBOL>.json` + `manifest.json`；
3. **落库样例**：`docs/reports/card-9-30-packet-sample.md`（用现有 3 份真实缓存：BTCUSDT / NVDA / RB）；
4. **`.gitignore` 加 `data/packets/`**（运行时产物，可复算；样例走 docs）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/market_packet.py`（新）：`PACKET_VERSION=1`、`MISSING="MISSING"`、`DEFAULT_TAIL_BARS=60`、
  `TEN_LAYER_KEYS`（白名单）＋上述 7 个函数
- [ ] `scripts/build_packets.py`（新）：CLI `--pool` / `--bars-dir` / `--watchlist-json` / `--out-dir` / `--out` / `--tail` /
  `--asset` / `--symbols` / `--dry-run` / `--json`；原子写；退出码 0/1/2
- [ ] `tests/test_services_market_packet.py`、`tests/test_build_packets.py`（新）
- [ ] `docs/reports/card-9-30-packet-sample.md`（新，真实样例）
- [ ] `.gitignore`：加 `data/packets/`
- [ ] `scripts/mutmut_scope.py`：新增 `batch61`（`market_packet.py` + 其单测；脚本层按惯例不进变异）
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-30 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不接 LLM**（DeepSeek 是 9-31）；不做 Prompt 生成；不做 AI 输出的约束校验（9-31）
- [ ] **不联网**（`build_packets.py` 不 import 任何 HttpTransport/client；取数是 9-28 的职责）
- [ ] 不改 9-28/9-29 交付物：`bars_pool.py` / `bars_provider.py` / `pool_registry.py` / `crypto_universe.py` /
  `scripts/batch_bars.py` / `scripts/build_pool.py`（只 import 复用）
- [ ] 不改 `engine/**`、`models/**`、`services/adapters/**`、`services/thresholds.py`、`services/watchlist_report.py`、
  `scripts/watchlist_report.py`、`scripts/scan_*.py`、`scripts/commodity_*.py`、`data/instruments/**`、`pyproject.toml` / `uv.lock`；
  **不引新依赖**
- [ ] 不做席位/期限结构/库存/季节性块（9-23/24/25/20 尚无统一 JSON 落盘口径；后续按「新增顶层块 + `MISSING` 口径」扩展）
- [ ] 不做定时调度（按需重建）；不落数据库；不把任何 key 写进仓库

## 4. 裁决 (Constraints)

- **D1｜输入 / 输出布局**：输入 = `--pool`（默认 `data/pools/watchlist.json`）、`--bars-dir`（默认 `data/bars`，
  `<asset>/<SYMBOL>.json` 由 9-28 写）、`--watchlist-json`（可选：9-17 `watchlist_report.py --out-json` 的产物）；
  输出 = `<out-dir>/<asset>/<SYMBOL>.json`（默认 `data/packets/…`，**gitignore**）+ `<out-dir>/manifest.json`
  （或 `--out` 覆盖）；**原子写**（`.tmp` + `replace`）+ 末尾换行 + `ensure_ascii=False` / `sort_keys=True` / `indent=2`。
  `--watchlist-json` 显式给了但读不了/坏 JSON → **退出码 2**（不静默降级为 MISSING）。
- **D2｜packet 形状（9-31 的输入契约）**：
  ```json
  {"version": 1, "generated_at": "<UTC Z>", "asset": "us", "symbol": "NVDA",
   "pool": {"asset": "us", "symbol": "NVDA", "market": 105},
   "bars": {"status": "OK|STALE|GAPS|EMPTY|MISSING", "source": "tencent", "fetched_at": "…Z",
            "count": 400, "first": "2025-05-19", "last": "2026-12-18",
            "missing_count": 15, "missing_dates": ["…"], "missing_more": 0,
            "stale_days": 3, "tail_bars": 60,
            "tail": [{"date","open","high","low","close","volume"}],
            "stats": {"last_close": 0.0, "change_pct": 0.0, "period_high": 0.0, "period_low": 0.0, "avg_volume": 0.0}},
   "ten_layer": { …9-17 行的白名单投影… } 或 "MISSING",
   "data_gaps": ["bars"|"ten_layer", …]}
  ```
  `bars` 缺失 → **`bars: {"status": "MISSING"}`**（不是省略键）；`ten_layer` 缺失 → `"ten_layer": "MISSING"`；
  `data_gaps` = **包级**缺失清单（`"bars"` / `"ten_layer"`），行内缺层仍留在 `ten_layer.data_gaps` 原样（不混）。
- **D3｜bars 块**：读 `<bars-dir>/<asset>/<SYMBOL>.json` → `bars_pool.parse_bars`（文件不存在 / 坏缓存 → 当 `MISSING` + warning）；
  有缓存 → `status` 由 `bars_pool.detect_gaps(bars, asset=pool.asset, as_of=…, …)` 给（`as_of` 来自注入 clock 的 UTC 日期，卡 9-28 D5 口径不变）；
  `tail` = 末 `--tail`（默认 60）根；`stats` **基于 tail 窗口**（与 LLM 看到的是同一批数据）：`last_close`（末根 close）、
  `change_pct`（首→末，首根 close ≤ 0 → `None`）、`period_high` / `period_low`（窗口内 high / low）、`avg_volume`（窗口均量）；
  空窗口 → `stats` 的数值全 `None`（不填 0）。`tail < 1` → `SnapshotValidationError`。
- **D4｜ten_layer 投影**：只取白名单 24 键（固定顺序，缺键 → `None`）：
  `tier, instrument, asset_class, symbol, decision, direction, no_trade_reason, entry, stop_loss, take_profit,
  reward_risk, risk_pct, reward_pct, position_size_pct, leverage, confidence, gate_status, gate_reason,
  data_gaps, swing_hits, notes, error, reasoning, model`；**值原样透传**（不改写、不重算、不丢 `reasoning`/`model`）；
  9-17 JSON 按 `symbol`（大写）建索引；找不到该 symbol（或未给 `--watchlist-json`）→ `"MISSING"`。
- **D5｜退出码与失败语义**：逐品种失败（坏缓存 / 写盘失败）不阻断其它品种；**写出 ≥1 份 packet → 0**；0 份 → 1；
  参数非法 / 池非法 / `--watchlist-json` 显式给却读不了 → 2。缺缓存是正常状态（`MISSING`），**不算失败**。
- **D6｜manifest**：`{version, generated_at, as_of, pool_size, written, with_bars, with_ten_layer,
  rows: [{asset, symbol, path, bars_status, bars_count, missing_count, stale_days, ten_layer: true|false, data_gaps}]}`；
  `--json` 把 manifest 打到 stdout（默认打摘要表）；`--dry-run` 不写盘只打表/manifest。
- **D7｜过滤（冒烟用）**：`--asset {crypto,us,commodity}` + `--symbols A,B`（同 9-28 风格）；同时给 → 交集；
  给了 `--symbols` 无 `--asset` → 2。
- **D8｜`render_markdown(packet)`**：人读摘要（标题、池、bars 状态/统计/末几根、ten_layer 关键字段与逐层、data_gaps、口径），
  给样例报告与排障用；固定文案逐字可测（黄金文本）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_services_market_packet.py tests/test_build_packets.py -q --no-cov -->
- [x] 脚本 `--help` 可用（不触网） <!-- check: uv run python scripts/build_packets.py --help -->
- [x] 不联网：脚本不 import 任何 HttpTransport/client <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('scripts/build_packets.py').read_text(encoding='utf-8'); bad=[k for k in ('HttpxTransport','HttpxJsonTransport','SinaFuturesClient','EastmoneyUsClient','fetch_json','httpx') if k in t]; sys.exit(0 if not bad else 1)" -->
- [x] 端到端冒烟：全池 230 品种跑通（无缓存 → MISSING 也算出包；dry-run 不落盘） <!-- check: uv run python scripts/build_packets.py --dry-run --json -->
- [x] 真实读数写入本卡 §7（≥3 行 `bars_status=`，含 `tail=` 与 `ten_layer=`） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-30-market-packet.md').read_text(encoding='utf-8'); sys.exit(0 if t.count('bars_status=') >= 3 and 'tail=' in t and 'ten_layer=' in t else 1)" -->
- [x] `data/packets/` 已 gitignore <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); sys.exit(0 if 'data/packets/' in t else 1)" -->
- [x] 9-28 / 9-29 交付物零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/bars_pool.py src/structure_sentinel/services/bars_provider.py src/structure_sentinel/services/pool_registry.py src/structure_sentinel/services/sources/crypto_universe.py scripts/batch_bars.py scripts/build_pool.py -->
- [x] 引擎 / 模型 / 适配器 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/watchlist_report.py pyproject.toml uv.lock -->
- [x] 其它既有脚本与注册表未触碰 <!-- check: git diff --quiet -- scripts/watchlist_report.py scripts/scan_spot_market.py scripts/scan_us_market.py scripts/commodity_universe.py scripts/commodity_inventory.py scripts/daily_report.py scripts/fetch_history.py data/instruments/ -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch61`：survived = 0（或全部等价并逐条记录；变异行不写 `check`、按惯例不勾）

## 6. 回退方案

删 `services/market_packet.py`、`scripts/build_packets.py`、两个新测试、`docs/reports/card-9-30-packet-sample.md`、`data/packets/`；
`.gitignore` 去 `data/packets/`；`mutmut_scope.py` 去 `batch61`；README 去 9-30 行。

## 7. 使用方式（交付后）

```powershell
# 1) 全池出包（默认 out-dir = data/packets；manifest 同目录）
uv run python scripts/build_packets.py

# 2) 接上十层日报 JSON（9-17 产物）→ ten_layer 块不再是 MISSING
uv run python scripts/watchlist_report.py --out-json data/packets/watchlist.json
uv run python scripts/build_packets.py --watchlist-json data/packets/watchlist.json

# 3) 冒烟（只看有缓存的品种；dry-run 不落盘）
uv run python scripts/build_packets.py --asset us --symbols NVDA --dry-run --json
```

### 7.1 实测读数（2026-12-21，全池 230，`build_packets.py`）

```text
us/NVDA          bars_status=GAPS  count=400  tail=60  close=141.22  gaps=15  stale=3  ten_layer=MISSING  data_gaps=ten_layer
commodity/RB     bars_status=GAPS  count=400  tail=60  close=2947.0  gaps=29  stale=3  ten_layer=MISSING  data_gaps=ten_layer
crypto/BTCUSDT   bars_status=OK    count=400  tail=60  close=46442.97 gaps=0  stale=1  ten_layer=MISSING  data_gaps=ten_layer
crypto/ETHUSDT   bars_status=MISSING count=None tail=0 ten_layer=MISSING  data_gaps=bars,ten_layer
manifest: pool_size=230 · written=230 · with_bars=3 · with_ten_layer=0
```

- 230 份 packet + `manifest.json` 落在 `data/packets/`（gitignore）；样例报告 `docs/reports/card-9-30-packet-sample.md`。
- 未给 `--watchlist-json` → 全部 `ten_layer=MISSING`（`data_gaps` 同记 `ten_layer`）；接上 9-17 日报 JSON 后可填 18 个注册表品种。
- `gaps=15 / 29` 是 9-28 D5 已知的节假日误报，`bars_status` 原样透传（不修饰）。
- 缺缓存（其余 227 个）是正常状态 → `bars=MISSING`，**不算失败**，`written=230`。

## 8. 修订记录与验收数据（实现期）

### 8.1 交付清单

- 新增 `src/structure_sentinel/services/market_packet.py`（纯函数）：`tail_bars` / `bar_stats` / `packet_bars` / `packet_ten_layer` /
  `build_packet` / `manifest_row` / `build_manifest` / `render_markdown`（`tail_bars` 与 `bar_stats` 各自只做一件事，便于变异覆盖）；
- 新增 `scripts/build_packets.py`：`_read_cache` / `_watchlist_index` / `_load_watchlist` / `_entries` / `_process_entry` / `_emit` / `main`；
- 新增 `tests/test_services_market_packet.py`（44）、`tests/test_build_packets.py`（19）；
- 新增 `docs/reports/card-9-30-packet-sample.md`；`.gitignore` 加 `data/packets/`；`scripts/mutmut_scope.py` 加 `batch61`。

### 8.2 实现期修正（如实记录）

1. **manifest 表的 `tail` 列去掉**：最初 `TABLE_HEADER` 写了 `tail`，但 D6 的 manifest 行没有 `tail_bars` 字段 →
   表头与 `ManifestRow` 对齐为 8 列（`asset symbol bars_status count gaps stale ten_layer data_gaps`）；
2. **`manifest_row` 的 `ten_layer` 判定收紧**：从 `!= MISSING` 改为 `isinstance(..., Mapping)`——缺键（`{}`）不能算“有十层”；
   `data_gaps` 也要排除 `str/bytes`（否则字符串会被逐字符拆成 tuple）；
3. `market_packet` 里 `_num/_price/_volume/_pct/_change_pct/_fraction_pct/_leverage` 统一把 `bool` 与坏类型收敛为 `DASH`（不猜）；
4. `build_packets._validate` 用 `(条件, 文案)` 表驱动（同 9-29 先例）；`main` 的逐品种处理抽 `_process_entry`（控制 `C901`）；
5. 测试里浮点比较改用 `BAR_B.close` 等夹具字段 / `pytest.approx`，回调参数不用多余 lambda（`PLR2004` / `PLW0108`）。

### 8.3 门槛与变异

- 变异 `batch61`：**615 变异体，首轮 survived=26 → 终轮 survived=0**（无等价变异体，见 §8.4）。

### 8.4 变异 `batch61`（首轮 615:26 → 白盒补测试 → 终轮 615:0）

首轮 26 个 survivor 全部是「夹具太规整」造成的盲区，逐条补测（`## 变异补齐（batch61）` 段，11 条新测试）：

1. `bar_stats` 的 `first > 1.0`：首收盘在 (0, 1] 的窗口没测 → 加 0.5→2.0（+300%）用例；
2. `packet_bars` 的 `bars[+1].date`：只有 2 根时 `bars[1] == bars[-1]` 巧合相等 → 加 3 根夹具（`last == 第三根`）；
3. `build_packet` 的 `dict(ten_layer) if … and False`：`packet_ten_layer` 本就返回 dict → 用 `MappingProxyType` 作输入，断言输出仍是 `dict` 且可 `json.dumps`；
4. `manifest_row` 的 `missing_count` 四个变异（恒 0）：夹具缺线数全是 0 → 加 `missing_count=2` 的 case；
5. `build_manifest` 的 `with_bars` 取反（`== MISSING`）：夹具正好 1 有 1 无 → 改 (full, full, missing) 断言 `with_bars==2`；
6. `_bars_block` 的 `isinstance(…) or True`：非 mapping 的 `bars` 没进渲染 → 加 `bars="oops"` → `- 状态：-`；
7. `_bars_block` 的 `_len_of(None)/get(None)/XXmissing_datesXX/MISSING_DATES`：非空 `missing_dates` 没被渲染 → 加 crypto 缺 12-19 的 GAPS 夹具，断言 `（列前 1）`；
8. `_tail_table` 的 `or True` / `or not isinstance(…)`：`tail` 用 str 时两式退化成空 → 改用 `tail=123`（不可迭代）：原实现给 `（无）`，变异体 `TypeError`；
9. `_ten_layer_block` 的 `error` 四个变异（`_text(None)`/`get(None)`/`XXerrorXX`/`ERROR`）：`error=None` 时全等价 → 加 `error="boom"` 断言 `· 错误：boom`；
10. `_reasoning_block` / `_model_block` 的 `and`：真值非 mapping 会 `AttributeError` → 加 `reasoning=["x"], model="y"` 两个 `（无）`；
11. `_text` 的 `or True` / `_cell` 的 `\r` 两式 / `_change_pct` 的 `and` / `_join_list` 的 `", ".join`：分别加 `_text("  ")=="-"`、`_cell("a\rb\nc|d")=="a b c\\|d"`、`(_change_pct, True, "-")`、双元素 `_join_list` 与 notes/data_gaps 双元素渲染断言。

终轮 **615:0**（无等价变异体）。注：两轮都先删 `mutants/` 再 `--run batch61`；`mutmut_scope --restore` 已还原 `pyproject.toml`。

### 8.5 最终门禁（2026-12-21）

- `uv run pytest -q --cov-report=json`：**4056 passed**，总分支覆盖 **99.56%**；`services/market_packet.py` 190 stmts / 50 branches **100%**；
- `ruff check .` / `ruff format --check .`（479 files）/ `mypy .`（282 files）/ `lint-imports`（11 kept, 0 broken）：全绿；
- `coverage_guard --min 90`：退出 0（123 文件全 ≥90%）；`diff_coverage --base origin/main`：退出 0（**99.77%**，441/442，≥95%）；
- `build_packets.py --dry-run --json`：退出 0（manifest 136982 字节）；
- `card_check --card … --strict --write-evidence`：**14/14 pass**，证据 `docs/evidence/card-9-30-market-packet.md`。
