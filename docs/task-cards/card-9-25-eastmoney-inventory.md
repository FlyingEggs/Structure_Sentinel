# 卡 9-25 · 商品供给端：东财库存（`RPT_FUTU_POSITIONCODE` / `RPT_FUTU_STOCKDATA`）+ 库存读数脚本

- **状态**：✅ 已完成（2026-12-20；`services/sources/eastmoney_inventory.py` 133 stmts / 42 branches **100%** + `scripts/commodity_inventory.py`（`--products/--days/--out/--json`）；真机读数 RB 15 条（12-18 仓单归零）、M 15 条（12-18 `warrant=47715`）；样例 `docs/reports/card-9-25-inventory-2026-12-20.md`；全量 **3512 passed / 99.61%**；`batch56` 277:0）
- **前置**：9-21（仓单探测判 BLOCKED 的卡）、9-10（「只客户端」先例）、9-19/9-20（`--products/--out/--json` 报表脚本先例）、8-14（缺数据降级口径）
- **预估**：0.5–1d

## 0. 背景（2026-12-20 二次调研）

用户明确要「供应和消费需求端」。9-21 的仓单探测因 **SHFE 旧 `.dat` 已于 2025-11-18 下线（404）**、
**DCE/CZCE 页面路由 412** 而全判 BLOCKED。二次调研找到一条**本机 200 的绕行路**：东财 datacenter 的库存报表
（akshare `futures_inventory_em.py` 同款），且返回的是干净 JSON：

| 报表 | 请求要点 | 本机实测 |
|---|---|---|
| `RPT_FUTU_POSITIONCODE` | `columns=TRADE_MARKET_CODE,TRADE_CODE,TRADE_TYPE`、`filter=(IS_MAINCODE="1")` | **200**（品种码表：`TRADE_TYPE` 中文名 ↔ `TRADE_CODE`） |
| `RPT_FUTU_STOCKDATA` | `columns=SECURITY_CODE,TRADE_DATE,ON_WARRANT_NUM,ADDCHANGE`、`filter=(SECURITY_CODE="RB")(TRADE_DATE>='2026-12-01')`、`sortTypes=-1&sortColumns=TRADE_DATE` | **200**（RB 有数据：`ON_WARRANT_NUM` 仓单量、`ADDCHANGE` 增减、`TRADE_DATE`） |

> 交易所侧（另卡，不在本卡）：SHFE 新仓单页 `…/stockdata/dailystock_{date}/ZH/all.html` 本机 200；
> CZCE `…/FutureDataWhsheet.xlsx` 本机 200（需 xlsx 解析）；DCE 全站 412（瑞数反爬，不投入）。

## 1. 目标

1. 新增 `services/sources/eastmoney_inventory.py`：品种码表 + 库存/仓单历史（**只读客户端，不改适配器**——
   `CapitalFlow` 目前没有库存字段，接引擎是另一张卡的事）；
2. 新增 `scripts/commodity_inventory.py`：按品种打印近 N 日「仓单量 / 增减」表（Markdown / `--json` / `--out`），
   让「供给端」先能被看见；
3. 实测读数写进本卡 §7。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/eastmoney_inventory.py`（新）：`DATACENTER_URL` / `HEADERS` /
  `PRODUCT_CODES_REPORT` / `STOCK_REPORT` / `MAX_PAGES`（=10）/ `InventoryPoint`（date / warrant / change）/
  `parse_product_codes(payload)` / `parse_inventory(payload)` /
  `EastmoneyInventoryClient(transport).fetch_product_codes()` / `.resolve_product(name_or_code)` /
  `.fetch_inventory(product, *, since)`；
- [ ] `scripts/commodity_inventory.py`（新）：`main(argv, *, fetch=…, clock=…)`；`--products`（默认 `RB,M`）、
  `--days`（默认 20）、`--out`、`--json`；
- [ ] `tests/test_sources_eastmoney_inventory.py`（新）、`tests/test_commodity_inventory.py`（新）；
- [ ] `scripts/mutmut_scope.py`：新增 `batch56`（源 + 测试）；
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-25 行 + 样例 `docs/reports/card-9-25-inventory-2026-12-20.md`。

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改** `services/adapters/commodity.py`、`services/sources/exchange.py`、`services/sources/eastmoney.py`；
- [ ] 不改 `engine/**`、`models/**`（`CapitalFlow` 不加字段）、`services/thresholds.py`、`pyproject.toml` / `uv.lock`；
- [ ] 不做 SHFE 新仓单页 / CZCE xlsx / DCE / 仓单货位；不做实时推送、定时、落库；
- [ ] 不引新依赖；不把任何 key 写进仓库（东财 datacenter 走 `source=WEB&client=WEB`，**无 key**）。

## 4. 裁决 (Constraints)

- **D1｜东财 datacenter 口径**：`DATACENTER_URL = https://datacenter-web.eastmoney.com/api/data/v1/get`，GET；
  公共参数 `source=WEB`、`client=WEB`；头带 `Referer: https://data.eastmoney.com/` 与浏览器 UA；**无 key**；
- **D2｜品种码表**：`reportName=RPT_FUTU_POSITIONCODE`、`columns=TRADE_MARKET_CODE,TRADE_CODE,TRADE_TYPE`、
  `filter=(IS_MAINCODE="1")`、`pageNumber=1`、`pageSize=500`；`success` 必须 `true`、`result.data` 必须数组；
  返回 `Mapping[str, str]`（中文名 → 代码）；空表 → `DataSourceError("eastmoney_inventory.positioncode …")`；
- **D3｜库存/仓单**：`reportName=RPT_FUTU_STOCKDATA`、`columns=SECURITY_CODE,TRADE_DATE,ON_WARRANT_NUM,ADDCHANGE`、
  `filter=(SECURITY_CODE="{code}")(TRADE_DATE>='{since}')`、`sortTypes=-1`、`sortColumns=TRADE_DATE`、
  `pageSize=500`、`pageNumber` 从 1 翻到 `pages`；`pages > MAX_PAGES(10)` → `DataSourceError`（**不静默截断**）；
  `success != true` 或 `result.data` 非数组 → `DataSourceError`；
- **D4｜行解析（不填 0）**：`TRADE_DATE[:10]` 必须 `YYYY-MM-DD`；`ON_WARRANT_NUM` / `ADDCHANGE` 为字符串数字 → `float`，
  `None` 保留 `None`；坏值 / 缺键 → `DataSourceError("eastmoney_inventory.stockdata[i].…")`；返回按日期**升序**
  （东财原序是降序）；
- **D5｜入参**：`resolve_product(name_or_code)` 接受中文名（`螺纹钢`）或品种码（`RB` / `rb`）→ 先查码表；
  解析不到 → `DataSourceError`；`since` 必须 `YYYY-MM-DD`（否则 `SnapshotValidationError`，**不请求网络**）；
- **D6｜脚本**：`scripts/commodity_inventory.py`：`--products`（逗号分隔，默认 `RB,M`）、`--days`（默认 20，
  `since = 今天 − days`，由注入 `clock` 算）、`--out`（JSON 落盘）、`--json`（stdout JSON）；缺 `--out` 且非 `--json`
  → Markdown 逐品种表（日期 / 仓单量 / 增减）打 stdout；JSON `{"generated_at", "products": [{"product", "rows":
  [{"date", "warrant", "change"}]}]}`（`sort_keys=True`、`ensure_ascii=False`）；单品种失败不阻断（该品种 `error` 行）；
  退出码 `0` 产出 / `1` 全部品种失败 / `2` 参数非法（如 `--days < 1`）；
- **D7｜只读、不缓存、不落库**（`--out` 路径由用户指定）；输出不含任何密钥（本接口本来也不需要）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 源与脚本单测通过 <!-- check: uv run pytest tests/test_sources_eastmoney_inventory.py tests/test_commodity_inventory.py -q --no-cov -->
- [x] 脚本 `--help` 可用（不触网） <!-- check: uv run python scripts/commodity_inventory.py --help -->
- [x] 真实读数写入本卡 §7 且样例已归档 <!-- check: uv run python -c "import pathlib,sys; c=pathlib.Path('docs/task-cards/card-9-25-eastmoney-inventory.md').read_text(encoding='utf-8'); r=pathlib.Path('docs/reports/card-9-25-inventory-2026-12-20.md'); sys.exit(0 if 'eastmoney_inventory' in c and c.count('warrant=') >= 2 and r.exists() else 1)" -->
- [x] 适配器 / 占位源未触碰 <!-- check: git diff --quiet -- src/structure_sentinel/services/adapters/ src/structure_sentinel/services/sources/exchange.py src/structure_sentinel/services/sources/eastmoney.py -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch56`：survived = 0（或全部等价并逐条记录；变异不写 `check`，按惯例不勾）

## 6. 回退方案

删 `services/sources/eastmoney_inventory.py`、`scripts/commodity_inventory.py`、两个测试文件与样例报告；
`mutmut_scope.py` 去 `batch56`；`docs/task-cards/README.md` 去 9-25 行。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/sources/eastmoney_inventory.py`（新）：`DATACENTER_URL` / `HEADERS` /
  `PRODUCT_CODES_REPORT` / `STOCK_REPORT` / `PAGE_SIZE`(500) / `MAX_PAGES`(10) / `InventoryPoint` /
  `parse_product_codes` / `parse_inventory` / `resolve_product` / `EastmoneyInventoryClient(transport)`
  （`fetch_product_codes` / `resolve_product` / `fetch_inventory(product, since=…)`）；
  内部一条校验链 `_result`（信封）→ `_rows`（`result.data`）→ `_points`（行 → 日期升序点），
  报表别名 `STOCK_ALIAS` / `CODES_ALIAS` 提为常量（来由见 §7.4 变异第一跑）；
- `scripts/commodity_inventory.py`（新）：`main(argv, *, fetch=…, clock=…)`、`--products`（默认 `RB,M`）、`--days`（默认 20）、
  `--out`、`--json`；`ProductInventory` / `InventoryReport` / `render_markdown` / `render_json` / `INVENTORY_NOTES`；
- 测试：`tests/test_sources_eastmoney_inventory.py`、`tests/test_commodity_inventory.py`（具体例数见 §7.3）；
- `scripts/mutmut_scope.py`：新增 `batch56`（源 + 测试）；
- 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-25 行 + 样例 `docs/reports/card-9-25-inventory-2026-12-20.md`。

### 7.2 真实读数（2026-12-20 09:5xZ，`uv run python scripts/commodity_inventory.py --products RB,M --days 20`）

- 品种码表 `eastmoney_inventory` `RPT_FUTU_POSITIONCODE`：**75 个品种**，`螺纹钢 → RB`、`豆粕 → M`；
- `RB` 近 20 天（since 2026-11-30）**15 条**：`warrant=10058 change=0 date=2026-12-16` →
  `warrant=8839 change=-1219 date=2026-12-17` → `warrant=0 change=-8839 date=2026-12-18`（12-17/12-18 连续注销，仓单归零）；
- `M` **15 条**：11-30 `warrant=0`（前值 -33549 已出清）→ 12 月起持续流入 → `warrant=47715 change=0 date=2026-12-18`；
- 样例全文：`docs/reports/card-9-25-inventory-2026-12-20.md`（表头：日期 / 仓单量（手） / 增减；带口径与免责）；
- ⚠️ 口径：东财上游原样（`ON_WARRANT_NUM` / `ADDCHANGE`），**只读快照**，不接引擎阈值（`CapitalFlow` 无库存字段）。

### 7.3 验证数据

- 子集：`uv run pytest tests/test_sources_eastmoney_inventory.py tests/test_commodity_inventory.py -q --no-cov` → **52 passed**（0.16s；补完 §7.4 的用例后）；
- 全量：`uv run pytest -q --cov-report=json` → **3512 passed / 99.61%**（分支覆盖门槛 97%）；
  `services/sources/eastmoney_inventory.py` **100%**（133 stmts / 42 branches）；
  `scripts/coverage_guard.py`（逐文件 ≥90%）与 `scripts/diff_coverage.py`（改动行 ≥95%）均退出码 0；
- `uv run python scripts/commodity_inventory.py --help` → 可用（不触网）；
- `uv run ruff check .` → **All checks passed**；`uv run ruff format --check .` → **443 files already formatted**；
  `uv run mypy .` → **Success: no issues found in 261 source files**；
  `uv run lint-imports` → **116 files / 369 dependencies / 11 contracts kept / 0 broken**。

### 7.4 变异 `batch56`（`eastmoney_inventory.py`）

四跑才清零，过程与修法（**只去重实现 + 补/强化断言**，没有 skip / 删断言 / mock 核心逻辑）：

1. **第 1 跑**：269 个变异体，`survived = 10`，三类缺口：
   - `SnapshotValidationError` 的 `detail` 被改 `None` / 包成 `XX…XX`（`resolve_product` / `_since_date` / `_product`）
     —— 旧用例只断言了 `field` → 补 `detail` 断言；
   - 边界条件 `len(...) < DATE_LENGTH` → `<=`、`pages > MAX_PAGES` → `>=` —— 缺「正好 10 位纯日期」
     与「`pages == MAX_PAGES`」两个**成功**用例 → 补；
   - 翻页循环里的 `code=code` / `since=day` 被改 `None` —— 只断言了第 1 页参数 → 改成对**每一页**的 `filter` 断言。
2. **第 2 跑**：273 个变异体，`survived = 3`，全部落在 `fetch_inventory` 里**重复校验信封**的 `report="stockdata"` 上
   （`parse_inventory` 已先校验过 → 这句永远走不到报错分支，**不可观测**）→ 拆出
   `_result`（信封）→ `_rows`（`result.data`）→ `_points`（行 → 日期升序点）一条校验链，
   `fetch_inventory` 只校验一次；报表别名提成模块常量 `STOCK_ALIAS` / `CODES_ALIAS`，同一串字面量不再散落多处；
   同时把 `parse_product_codes` 的用例断言从「片段」升级成带前缀的整句（钉死 `eastmoney_inventory.positioncode`）。
3. **第 3 跑**：277 个变异体，`survived = 1` —— 「第 2 页信封坏掉」的分支无用例
   → 补 `test_client_fetch_inventory_rejects_bad_envelope_on_later_page`。
4. **第 4 跑**：277 个变异体，**`survived = 0`**（无等价变异体）。

> 按仓库惯例，变异行不写 `check`、不勾选。
