# 卡 9-66 · 仓单 / 库存进 packet 证据（`inventory`，币圈没有的「供给端」）

- **状态**：✅ 已完成（2026-12-26；用户「顺序开工」；读数见 §7）
- **前置**：9-25（东财 `RPT_FUTU_STOCKDATA` 仓单/库存真源 + `scripts/commodity_inventory.py`）、9-63（按资产类导出）,
  9-60（`flow` 证据先例）、9-17、9-30、9-61（证据进 packet 的先例）
- **预估**：0.5–1d（纯喂料 + 缓存；**不改判定**）

## 0. 背景

- 商品的「供给端」是币圈完全没有的维度：**交易所仓单 / 库存**的绝对量与增减，直接决定
  contango/backwardation 能不能持续（9-63 §9.1）；AI 现在只能靠联网搜「某品种库存」这类二手说法；
- 9-25 已接了真源：`services/sources/eastmoney_inventory.py`（`RPT_FUTU_STOCKDATA`，
  列 `SECURITY_CODE` / `TRADE_DATE` / `ON_WARRANT_NUM` 仓单量 / `ADDCHANGE` 增减，日频），
  但**只做了读数脚本**（原文：「`CapitalFlow` 目前没有库存字段，接引擎是另一张卡的事」）；
- 库存**不是**资金流 ⇒ 不进 `CapitalFlow.flow`，单独作为 `inventory` 证据（与 `liquidations` 并列）。

## 1. 目标

1. `models/analysis.InventoryEvidence{date, warrant, change, days}`（`days` = 取到的连续日数；缺 → `None`）；
2. 商品行取「最近一个交易日」仓单项（复用 9-25 客户端）→ 9-17 行 JSON 键 `inventory`；
3. `market_packet.TEN_LAYER_KEYS` 增 `inventory`（packet / AI prompt 可见）；
4. 取不到（品种未配码表 / 报表空 / 网络失败）→ `None` + warning（**不造 0**）；
5. **不改判定**（`engine`/`thresholds`/`tier_of` 不动）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/models/analysis.py`（`InventoryEvidence` + `inventory_evidence()`）
- [ ] `src/structure_sentinel/services/watchlist_report.py`（`InstrumentRow.inventory` + `_row_payload`）
- [ ] `scripts/watchlist_report.py`（`local_inventory()` 取数 + 注入点，照 9-61 `local_liquidations` 写法）
- [ ] `src/structure_sentinel/services/market_packet.py`（`TEN_LAYER_KEYS` 增 `inventory`）
- [ ] 测试：`tests/test_services_watchlist_report.py`、`tests/test_services_market_packet.py`、`tests/test_watchlist_report.py`
- [ ] 本卡 + 证据 + `docs/task-cards/README.md`

## 3. 非任务范围 — 绝对不要碰

- [ ] 不改 `services/sources/eastmoney_inventory.py` 的报表口径（9-25 已定）
- [ ] 不把库存塞进 `CapitalFlow` 或 `flow`（不是资金流）；不进引擎判定
- [ ] 不改币圈 / 金属 / 美股路径；不加依赖；不改 `engine/**`、`execution/**`、`thresholds.py`

## 4. 裁决（待批准时确认）

- **D1｜只取「最近一日 + 近 N 日」**：`date` / `warrant` / `change` / `days`；不落库、不做历史回测口径；
- **D2｜每轮请求数受控**：只对**已配码表的商品行**取数，进程内共享 TTL 缓存（复用 9-49 的 FRED 缓存先例）；
  失败只 warning、不阻断整行；
- **D3｜字段名 `inventory`**（与 `flow` / `liquidations` 并列）；缺 → `null`；
- **D4｜判定零改动**：`def tier_of` / `decision=` / `gate_status=` 不得进 diff。

## 5. 验收标准 (Acceptance Criteria)

- [x] `inventory` 进 9-17 行 JSON 与 packet（有数据 → 值；无数据 → `null`） <!-- check: uv run pytest tests/test_services_watchlist_report.py tests/test_services_market_packet.py -q --no-cov -k "inventory" -->
- [x] 取数失败 / 未配码 / 空报表 → `None` + warning（不造 0） <!-- check: uv run pytest tests/test_watchlist_report.py -q --no-cov -k "inventory" -->
- [x] 程序判定零改动 <!-- check: uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)" -->
- [x] 引擎 / 执行 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/funding_flow.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

单提交 `git revert`：只加字段与注入点，缺省 `None` 时旧行为不变，判定未动。

## 7. 读数（实现期回填）

### 7.1 真网一轮（2026-12-26 本机；`--out-json data/state/latest.json`）

- 商品 21 行里 **`inventory` 非空 20 行**；样例：
  `M`(豆粕) → `{date: 2026-12-25, warrant: 47715.0, change: 0.0, days: 22}`、
  `HC`(热卷) → `warrant=139041.0`、`MA`(甲醇) → `warrant=4405.0, change=-105.0`、`RB` → `warrant=0.0`（停割/交割后归零，**如实 0，不造假**）；
- 唯一没有的 `WTIUSD`（原油，走**金属**适配器口径，不在商品码表 / 也不该取仓单）；
- **币圈 / 美股 / 金属行不再取库存**（`asset_class == COMMODITY` 才调 sink，见 §8）：
  首版未加门控时每轮多出 20 条「找不到品种」告警 → 已用资产类门控消掉。

### 7.2 门禁读数（2026-12-26 本机）

- 单测 **+8**：`tests/test_watchlist_report.py` 7（取最后一日 + days / 失败告警 + None / 空点 → None /
  `build_inventory_sink` 成功与码表失败 / `build_row` 携带 / `_collect` 只喂商品行 / `main` 注入）、
  `tests/test_services_watchlist_report.py` +1（`inventory` 进 JSON）、`tests/test_services_market_packet.py` +1（十层投影）；
- 既有 `render_json` 金标补 `"inventory": None`；全量 **4832 passed / 分支覆盖 99.20%**；
- 证据：`docs/evidence/card-9-66-commodity-inventory-evidence.md`。

### 7.3 实现期说明

- sink 以**品种代码**（`params.symbol`，如 `RB`）调用 `resolve_product`（首版误传品种名 `rebar` → 全部失败，已修）；
- 品种码表一轮取一次（`build_inventory_sink`），每商品再来 1 次库存请求（近 30 天窗口 → `days`）；
- **未加跨轮 TTL 缓存**（与 9-65 同）：如需再按 9-49 先例加。

## 8. 修订记录

- 2026-12-26 立项（9-63 §9 论证：库存是商品「供给端」真证据，9-25 有源没接）；按顺序开工。
