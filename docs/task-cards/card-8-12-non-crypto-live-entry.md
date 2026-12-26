# 卡 8-12 · 非加密 `--source live` 入口修正（按品种取 key + 不混基准快照）

- **状态**：✅ 已完成（2026-12-18）｜CLI live key 仅加密品种校验；`build_engine_input`/`collect_snapshot` 非加密 live 直接用适配器数据（不读/不混基准快照）；`--plan --instrument nvda --source live` 无 key 首跑成功（NO_TRADE / L3_NO_DIRECTIONAL_BIAS / exit 0）；`batch36` **460:0**；全量 2529 passed / 分支覆盖 99.65%
- **前置**：8-11（美股 live 适配器：GEX + bars + ETF 降级）、6c/6d（决策入口与面板）
- **预估**：0.5–1d（2 个服务分支 + 1 个 CLI 校验 + 3 个测试文件 + `batch36`）

## 0. 问题（2026-12-18 实测）

8-11 之后，**库调用**已能用美股 live 数据跑十层（探针：`UsStockAdapter("nvda").fetch_engine_input()` →
`run_pipeline` = `NO_TRADE / L3_NO_DIRECTIONAL_BIAS / gaps=(macro,events,fragility) / bars_len=100`，5.4s），
但 **CLI 入口有两道关卡**：

1. **`api/cli.py:54`**：`--source live` 无条件要求 `COINGLASS_API_KEY`（加密专用凭证）→
   `--plan --instrument nvda --source live` 直接 `EXIT_INPUT_ERROR`，哪怕美股 GEX/日线都不需要 key；
2. **基准快照串品种**：`services/decision.py::build_engine_input` 的 live 分支对**任何**品种都
   `collect_snapshot(source="file")` 读 `--snapshot`（默认 `data/sample_snapshot.json`，**BTC**）再 `merge_live`；
   `merge_live` 只覆盖 `as_of/price/change_24h_pct/zones/funding`，**保留 base 的 `event`/`scenarios`**
   ⇒ NVDA 会继承 BTC 的事件定价与情景（错误数据进 L2/oracle）。
   `services/pipeline.py::collect_snapshot(source="live")`（面板路径）同样 `merge_live(base, live)`。

## 1. 目标

`--plan --instrument nvda --source live` 与面板 `--source live` 对**非加密品种**安全可用：
不要求 `COINGLASS_API_KEY`、不读/不混基准快照；**加密 live 与 file 路径语义逐字不变**。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/api/cli.py`：
  - `--source live` 缺 key 的拦截改为 **仅 `get_params(args.instrument).asset_class == "CRYPTO"`** 时触发
    （错误文案与退出码保持原样 `缺少环境变量 COINGLASS_API_KEY，无法使用 --source live` / `EXIT_INPUT_ERROR`）；
  - `--snapshot` / `--source` 的 `help` 文案补充：非加密 live 不需要 key、不读基准快照（同步更新 parser 契约测试）
- [ ] `src/structure_sentinel/services/decision.py::build_engine_input`：live 分支若
  `adapter.params.asset_class != CRYPTO_ASSET_CLASS` → **直接 `return live`**（不 `collect_snapshot`、不 `merge_live`）；
  加密 live 仍走原 merge 路径（含 `events`/`capital` 等字段复制，逐字不变）
- [ ] `src/structure_sentinel/services/pipeline.py::collect_snapshot`：live 分支改为按 `asset_class` 分流——
  先取 `live = adapter.fetch_engine_input().market`，非加密直接返回 `live`；`file` 与加密 live 才 `load_snapshot` + `merge_live`。
  （未知品种仍最先由 `adapter_for` 校验；`file` 模式仍不需要 `load_snapshot` 以外的任何东西）
- [ ] `tests/test_cli.py`：
  - parser 契约表更新 `--snapshot`/`--source` 的 help 文案；
  - 新增：`--plan --instrument nvda --source live` **无 key 放行**（monkeypatch `cli.run_decision` 捕获 `DecisionRequest`：`api_key is None`、`source=="live"`、`instrument=="nvda"`、`EXIT_OK`）；
  - 新增：`--plan --instrument eth --source live` 无 key 仍被拦（精确文案 + exit 2）；
  - 新增：面板 `--instrument nvda --source live` 无 key 放行（monkeypatch `cli.collect_snapshot` 返回样本快照，断言收到的 `api_key is None` + `EXIT_OK`）
- [ ] `tests/test_decision.py`：新增非加密 live 用例（桩适配器 `params = get_params("nvda")`，`fetch_engine_input` 返回带标记的 `EngineInput`）：
  `build_engine_input(snapshot_path=不存在路径, source="live", instrument="nvda")` 返回**同一对象**且 `collect_snapshot` 不被调用（spy 触发即失败）；加密 live 既有用例保持
- [ ] `tests/test_pipeline.py`：新增非加密 live 用例（monkeypatch `services.pipeline.adapter_for` 返回 US_STOCK 桩）：
  返回 `live.market` 原对象、**不读快照文件**（不存在的路径也不报错）；加密 live 既有用例保持
- [ ] `scripts/mutmut_scope.py`：新增 `batch36`（`api/cli.py` + `services/decision.py` + `services/pipeline.py`；
  测试 `tests/test_cli.py` + `tests/test_decision.py` + `tests/test_pipeline.py`）
- [ ] 文档：`docs/task-cards/README.md` 8-12 行；`docs/config_reference.md` §11 补一句口径；
  新报告 `docs/reports/card-8-12-us-live-decision-entry.md`（记录 live NVDA CLI 首跑命令与读数，手工不进 CI）
- [ ] 证据：`card_check --card ... --write-evidence`

## 3. 非任务范围 (Out-of-Scope)

- [ ] 不改 `engine/**`、`models/**`、`services/adapters/**`（8-11 已定）、`services/sources/**`、`app/decision.py`（`DecisionRequest`/`run_decision` 不变）
- [ ] **不改 `merge_live` 本身**（纯函数，其他调用与测试依赖）；不改加密 live 语义（base 的人工事件/情景仍保留）
- [ ] 不改 `pyproject.toml` / `uv.lock`；不新增依赖；不做 ETF 真源；不填 `macro`/`events`/`fragility`
- [ ] 不改 `--out` 的 file/加密行为；不改面板渲染/引擎阈值

## 4. 裁决 (Constraints)

- **D1｜非加密 live 不混基准快照**：`build_engine_input` 与 `collect_snapshot` 对 `asset_class != "CRYPTO"` 直接使用适配器给的数据；
  `--snapshot` 对非加密 live 不读、不校验（指向不存在的文件也不报错，有测试锁定）；
- **D2｜key 校验按 asset_class**：`api/cli.py` 用 `get_params(args.instrument).asset_class == "CRYPTO"` 判定是否需要 `COINGLASS_API_KEY`；
  加密错误文案/退出码逐字不变；
- **D3｜加密 live 与 file 逐字不变**：既有两个分支的 `merge_live`/字段复制保持原样（`events`/`capital`/`bars`/`fragility` 等）；
- **D4｜面板 live 与 plan live 同一策略**：`collect_snapshot`（面板）与 `build_engine_input`（plan）都按 asset_class 分流，不留口径分叉；
- **D5｜面板 `--out`**：非加密 live 落盘的快照就是 `live.market`（`event/scenarios` 为空是如实行为，不补假值）；
- **D6｜`api/cli.py` 的 key 校验顺序**：仍在 `_preflight` 之前（保持"缺 key 先报"的既有行为，只把判定条件收窄到加密品种）。

## 5. 验收标准 (Acceptance Criteria)

- [x] CLI：live key 校验按品种（nvda 放行 / eth、btc 拦截）+ parser help 契约 <!-- check: uv run pytest tests/test_cli.py -q --no-cov -->
- [x] 决策翻译：非加密 live 不碰快照；加密 live 不变 <!-- check: uv run pytest tests/test_decision.py -q --no-cov -->
- [x] 面板采集：非加密 live 返回 live.market；加密 live 仍 merge <!-- check: uv run pytest tests/test_pipeline.py -q --no-cov -->
- [x] 引擎/模型/来源/阈值/依赖零改动（`services/adapters/**` 的未提交改动属于卡 8-11，故机读断言只覆盖本卡未触碰路径） <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/sources/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch36`：survived = 0 或逐条记录等价/补测

## 6. 回退方案

回退 `api/cli.py`、`services/decision.py`、`services/pipeline.py`、`scripts/mutmut_scope.py`、三个测试文件与文档改动，
删除报告/证据；回退后 CLI live 仍要求 COINGLASS key、仍合并基准快照，其余不变。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/api/cli.py`：
  - 引入 `get_params` 与 `CRYPTO_ASSET_CLASS`；`--source live` 缺 key 拦截加条件 `asset_class == "CRYPTO"`（加密文案/退出码不变）；
  - `--snapshot` / `--source` 的 `help` 补充非加密 live 口径（parser 契约测试同步）；
- `src/structure_sentinel/services/decision.py::build_engine_input`：live 分支 `adapter.params.asset_class != CRYPTO_ASSET_CLASS`
  → 直接 `return live`（不 `collect_snapshot`、不 `merge_live`）；
- `src/structure_sentinel/services/pipeline.py`：新增与本模块同值的 `CRYPTO_ASSET_CLASS` 常量（不能反向 import decision，会循环依赖）；
  `collect_snapshot` 改为 `file` 直接读文件 / live 先取 `adapter.fetch_engine_input().market`，非加密直接返回，加密才 `merge_live(base, live)`；
- `tests/test_cli.py`：parser 契约两处 help 更新；新增 3 个 live key 用例（nvda `--plan` 放行 / eth 拦截 / 面板放行）；
- `tests/test_decision.py`：新增 `_StockLiveAdapter`（US_STOCK 桩）+ 用例（缺失快照路径、`collect_snapshot` 触发即失败、返回同一对象）；
- `tests/test_pipeline.py`：新增 `_StockLiveAdapter` + 用例（非加密 live 返回 live.market、不读缺失快照路径）；
- `scripts/mutmut_scope.py`：新增 `batch36`（cli / decision / pipeline + 三个测试文件）；
- 文档：`docs/config_reference.md` §11（两处口径）、`docs/task-cards/README.md` 8-12 行、`docs/reports/card-8-12-us-live-decision-entry.md`（含 CLI 首跑读数）。

### 7.2 裁决执行

- **D1**：非加密 live 不读/不混基准快照（两个新用例都用**不存在的快照路径**且 spy 断言不调用 `collect_snapshot`）；
- **D2**：key 校验用 `get_params(args.instrument).asset_class == "CRYPTO"`；btc/eth 精确文案与 exit 2 有测试；
- **D3**：加密 live 既有 `merge_live` 路径与 `test_live_mode_overrides_market_data` / `test_live_mode_forwards_dependencies_to_adapter` 保持通过；
- **D4**：`build_engine_input`（plan）与 `collect_snapshot`（面板）同按 `asset_class` 分流（`pipeline.py` 本地常量注释说明循环依赖原因）；
- **D5**：未改 `--out`；非加密 live 的 snapshot 即 live.market（`event/scenarios` 空）；
- **D6**：key 校验仍在 `_preflight` 之前（只收窄条件）。

### 7.3 变异 `batch36`（`api/cli.py` + `services/decision.py` + `services/pipeline.py`）

`uv run python scripts/mutmut_scope.py --run batch36 --max-children 12`：

- **460 变异体 / 460 killed / 0 survived**（首轮即清零，无需补测/等价记录；生成 3 文件 3.0s，速度 2.93 mutations/s）。

### 7.4 验证数据与真网首跑

- 受影响子集（architecture + cli + decision + pipeline）：**126 passed**（`--no-cov`）；
- 全量 `uv run pytest -q`：**2529 passed / 分支覆盖 99.65%**（阈值 97%）；`ruff check` / `ruff format --check`（314 files）/
  `mypy`（196 files）/ `lint-imports`（11 kept, 0 broken）全绿；注册表 18；引擎/模型/来源/阈值/依赖零改动
  （`services/adapters/us_stock.py` 的未提交改动来自卡 8-11，故 §5 机读断言不含 adapters 目录）；
- **首轮 gate 红灯与修正**：`test_architecture.py::test_engine_layer_has_no_instrument_names` 报 `services/decision.py`、`services/pipeline.py`
  新注释里出现品种名 token（`BTC`）→ 把注释改成「默认基准快照属于加密品种」，重跑后全绿（架构铁律生效的正面案例）；
- **CLI 真网首跑**（无 `COINGLASS_API_KEY`）：`uv run python -m structure_sentinel.api --plan --instrument nvda --source live --format json`
  → **exit 0，4.2s**；`decision=NO_TRADE`、`no_trade_reason=L3_NO_DIRECTIONAL_BIAS`、`gate_status=APPROVE`、
  `data_gaps=["macro","events","fragility"]`；stderr 只有一条 ETF 降级 warning（`etf.example.test` DNS 失败 → `etf_flow=None`），
  证明占位不再阻断、且没有把 BTC 基准快照串进 NVDA。


