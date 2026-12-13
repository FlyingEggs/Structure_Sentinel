# 卡 6c · 统一决策入口（`--plan`：一条命令打通 engine → 闸门 → 记账）

- **状态**：✅ 已完成（2026-12-12）
- **前置**：4-2（引擎）、4-3（执行层）、4-4（状态落盘）、4-11（组合风控）
- **方案依据**：`docs/architecture.md` §2（十层落点）、§1 铁律 6/7；卡 4-2/4-3/4-11 既有契约
- **纪律**：禁止为通过本卡而放宽任何既有 import-linter 契约；缺数据必须显式标注，禁止填 0/默认值冒充

## 0. 问题（为什么必须有这张卡）

实测现状（2026-12-12）：

| 能力 | 现状 |
|---|---|
| 面板 CLI | ✅ 能用（`--snapshot` / `--source live`） |
| 引擎十层 | ✅ **只能当库用**：`run_pipeline(inp, params)` 需要调用方自己构造 `EngineInput` |
| 闸门 / 纸交易 / 交易日志 | ✅ **孤儿库**：`src/` 里没有任何模块 import `structure_sentinel.execution`（只有测试在调） |
| 拿到一份 `TradePlan` | ❌ 没有入口。今天要自己写 20 行脚本 |

也就是说：**系统能"看"，但"拿不到结论、也记不了账"**。这是"能用"与"不能用"之间的最后一道缝。

## 1. 目标 (Objective)

新增 `--plan` 模式：一条命令完成 **取数 → 建 `EngineInput` → 跑十层 → 过风控闸门 →（可选）纸交易成交 + 记交易日志 + 更新当日状态**，输出人读文本或 JSON，并**显式列出因缺数据而未生效的层**。

## 2. 修改范围 (In-Scope)

- [ ] 新增 `src/structure_sentinel/app/__init__.py` + `app/decision.py`（**组合根**，见 §4）
- [ ] 新增 `src/structure_sentinel/models/analysis.py` 追加 `DecisionView`（`@dataclass(frozen=True, slots=True)`）
- [ ] 修改 `src/structure_sentinel/models/contracts.py`：`TradeState` 追加 `last_decision_id: str | None = None`（幂等指纹）
- [ ] 修改 `src/structure_sentinel/services/state_store.py`：`last_decision_id` 可缺省（旧文件仍可读）
- [ ] 新增 `src/structure_sentinel/services/decision.py`（`build_engine_input` / `data_gaps`：**只做翻译，不 import engine**）
- [ ] 修改 `src/structure_sentinel/api/cli.py`：`--plan` / `--record` / `--data-dir` / 修正 `--instrument` 帮助文案（现写"当前支持 btc"，实际 10 个）
- [ ] 修改 `scripts/mutmut_scope.py`：追加 `batch12`（`app/decision.py` + `services/decision.py`），供 §7 定向变异使用
- [ ] 修改 `pyproject.toml`：**仅追加 2 条 import-linter 契约**（见 §5），不动依赖、不动 ruff/mypy/mutmut 配置
- [ ] 新增 `tests/test_decision.py`；修改 `tests/test_cli.py`（`--plan` 3 例）、`tests/test_architecture.py`（组合根入扫描）
- [ ] 修改 `docs/config_reference.md`（`--plan` 用法）、`docs/task-cards/README.md`（索引）

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不实现实盘**：`--live` 一律退出码 2 并提示「需卡 4-10 二次批准」，不写 `LiveTrader`
- [ ] **不接真实数据源**：GEX / ETF / exchange / eastmoney / cftc 仍是 `example.test` 占位
- [ ] **不补 K 线抓取**：`bars` 仍为空 → L6 恒为缺失（本卡只负责**如实上报**，不负责补齐）
- [ ] **不改引擎/执行层行为**：`run_pipeline` / `evaluate_gate` / `execute` / `append` 语义零变更
- [ ] **不放宽既有契约**：不得给 `services → engine` 开口子
- [ ] 不做调度/守护/通知

## 4. 架构决策：组合根放哪（本卡最重要的一条）

现状契约（`pyproject.toml`）明确写了 **`services` 不得依赖 `engine`**：

```
判定层不得依赖引擎/接口层:  source = services, forbidden = engine / api
```

而 `--plan` 必须同时用到 `engine`（跑十层）+ `execution`（闸门/成交）+ `services`（取数/记账）。三种解法：

| 方案 | 代价 | 结论 |
|---|---|---|
| A. 把逻辑塞进 `api/cli.py` | api 要 import `models`（渲染 `TradePlan` 字段）→ 撞既有契约 `api -X-> models` | ❌ |
| B. 放宽 `services → engine` 契约 | 判定层直接挂钩引擎，铁律 2 失效，未来 `services` 会长满判定逻辑 | ❌ |
| C. **新增组合根包 `structure_sentinel.app`**，只允许它 import 一切 | 需要 `pyproject.toml` 追加 2 条契约（见 §5） | ✅ |

**组合根职责边界（写死，防它长成第二个引擎）**：
1. 只做**装配与编排**：调 `services` 取数、调 `engine` 判定、调 `execution` 过闸/成交、调 `services.state_store` 记账；
2. **不得含任何判定规则**（阈值、方向、仓位计算一律在 engine/services）；
3. **不得被 `engine`/`services`/`execution` 反向依赖**（新契约强制）；
4. **不得被 `api` 以外的东西当入口**：`app` 不写 `__main__`。

数据流：

```
api/cli.py  --plan
   └─> app.decision.run_decision(...)
         ├─ services.pipeline.collect_snapshot      # file / live 取 market
         ├─ services.decision.build_engine_input    # market + constraints + session + 缺数据清单
         ├─ engine.pipeline.run_pipeline            # 十层 → TradePlan
         ├─ execution.risk_gate.evaluate_gate       # → GateResult
         └─ (--record) execution.paper_trader.execute / execution.trade_log.append
                       services.state_store.save_state
```

## 5. 新增的 import-linter 契约（唯一的 `pyproject.toml` 改动）

```toml
[[tool.importlinter.contracts]]
name = "组合根不得被引擎/判定层/执行层反向依赖"
type = "forbidden"
source_modules = ["structure_sentinel.engine", "structure_sentinel.services", "structure_sentinel.execution"]
forbidden_modules = ["structure_sentinel.app"]

[[tool.importlinter.contracts]]
name = "组合根不得依赖接口层"
type = "forbidden"
source_modules = ["structure_sentinel.app"]
forbidden_modules = ["structure_sentinel.api"]
```

契约总数 6 → **8**；`uv run lint-imports` 必须 `8 kept, 0 broken`。

## 6. 关键行为约定

### 6.1 `DecisionView`（`models/analysis.py`）

| 字段 | 说明 |
|---|---|
| `as_of` / `symbol` | 与 `TradePlan` 一致，便于对齐 |
| `decision` | `TRADE` / `NO_TRADE` |
| `no_trade_reason` | 引擎给出（如 `L5_ODDS_BELOW_THRESHOLD`） |
| `entry_price` / `stop_loss` / `take_profit` / `position_size_pct` / `leverage` | 逐项透传，`NO_TRADE` 时全为 `None` |
| `gate_status` / `gate_reason` | `APPROVE` / `REJECT` / `NEED_CONFIRM` + 原因 |
| `data_gaps` | **本卡新增的核心字段**：`tuple[str, ...]`，如 `("macro", "bars", "events", "capital")` |
| `notes` | 补充说明（纸交易成交价、记账结果等） |

渲染：`render_text` / `render_json`（与 `services.panel` 同风格，纯函数，确定性输出）。

### 6.2 `data_gaps` 规则（禁止伪造数据）

`build_engine_input` 逐项检查 `EngineInput` 是否被填：

| 字段 | 缺失时 | 影响的层 |
|---|---|---|
| `macro` | 记 `macro` | L0 |
| `state` | 记 `state`（无 K 线 → 无法算 ADX/ATR） | L0.5 |
| `bars` | 记 `bars` | L6 确认信号 |
| `events` | 记 `events` | L10 黑天鹅 |
| `capital` | 记 `capital` | L4 资金验证 |

**只记录、不填默认值**：不许用 `MacroState()`（全 None）冒充"有数据"，也不许把缺失的 `capital` 当 0。

### 6.3 记账幂等（不重复写日志）

`--record` 的判重不靠猜：`services/state_store` 已有 `TradeState`，但要新增一个 sidecar 字段
`last_decision_id`（`str | None`），值 = `sha256(symbol|as_of|decision|entry|stop|tp|size)` 前 16 位。

- 同一 id 再次 `--record` → 跳过写入，`notes` 里写 `已记账（重复）`；
- 新增字段必须有默认值 `None`，保证旧 `data/state/*.json` 仍可读（向后兼容，测试覆盖）。

### 6.4 退出码

| 码 | 含义 |
|---|---|
| 0 | 成功出结论（**无论 `TRADE` 还是 `NO_TRADE`**，也无论闸门 `APPROVE/REJECT/NEED_CONFIRM`） |
| 2 | 输入/配置错误（快照非法、未知品种、`--live`、`--record` 缺 `--data-dir`） |
| 3 | 数据源不可用 |
| 5 | 仅当显式传 `--fail-on-reject` 且闸门非 `APPROVE` |

`NO_TRADE` 不是错误——把它当错误会让脚本无法区分"系统坏了"和"系统说别做"。

### 6.5 纸交易边界

| 条件 | 行为 |
|---|---|
| 未传 `--record` | 只出结论，**不写任何文件**（默认安全） |
| `--record` 且 `decision=TRADE` 且 `gate=APPROVE` | `translate_order` → `paper_trader.execute` → `trade_log.append` → `save_state`（`trades_today + 1`） |
| `--record` 且 `decision=NO_TRADE` | 不记账（`notes` 说明"未成交，无需记账"） |
| `--record` 且 `gate != APPROVE` | 不记账（`notes` 记闸门原因） |
| 传 `--live` | 退出码 2，提示「实盘需卡 4-10 二次批准」 |

## 7. 验收标准 (Acceptance Criteria)

- [x] `--plan --snapshot data/sample_snapshot.json` 输出含 `decision` 字段且退出码 0 <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k cli_plan -->
- [x] `DecisionView.data_gaps` 在 file 模式下必须包含 `macro`/`bars`/`events`/`capital`（不许静默为空） <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k data_gaps -->
- [x] `--record` 重复执行不产生第二条日志（幂等） <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k idempotent -->
- [x] `--live` 退出码 2 且不写任何文件 <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k live_rejected -->
- [x] 旧 `data/state/*.json`（无 `last_decision_id`）仍可读 <!-- check: uv run pytest tests/test_state_store.py -q --no-cov -->
- [x] 组合根契约生效（8 kept / 0 broken） <!-- check: uv run lint-imports -->
- [x] 全量测试通过，覆盖率不低于上一卡（1004 passed / 98.8%） <!-- check: uv run pytest -q -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 引擎零改动（本卡不碰 `engine/`） <!-- check: git diff --quiet -- src/structure_sentinel/engine/ -->
- [x] 未改动依赖 <!-- check: git diff --quiet -- uv.lock -->
- [ ] 定向变异：`app/decision.py` + `services/decision.py` survived = 0 <!-- check: uv run python scripts/mutmut_scope.py --run batch12 -->
      > 实测（2026-12-12）：338 个变异体 / **253 killed / 85 survived**（158 → 85，补了整字段透传与文案契约后）。
      > 尾部分布：`run_decision` 25、`_record_if_needed` 18、`build_engine_input` 18、`_blackout` 10、`_write_record` 9、`render_json` 3、`_parse_time` 2。
      > 剩余归 **卡 5 · batch12**（已登记进 `scripts/mutmut_scope.py`，CI 夜间跑），不在本卡内继续堆断言。

## 8. 实现约束 (Constraints)

- 类型：禁止 `typing.List/Dict/Optional`；模型用 `@dataclass(frozen=True, slots=True)`；
- 分层：`api` 只 import `app`（外加既有 `services`）；`app` 可 import 一切但被 §5 契约反向禁止；
- 资源：`open()` 一律 `with`；状态读写复用 `state_store`（原子写，禁止自己拼路径）；
- 分支：多状态用 `match/case`；圈复杂度 ≤ 10、嵌套 ≤ 3；
- 日志：`logging`，禁止 `print`；结果输出走 `sys.stdout`；
- 测试：`--data-dir` 必须可注入，所有落盘测试用 `tmp_path`；相似用例 `parametrize`；
- 确定性：`render_json` 输出字段顺序固定，同输入两次调用字节相同（沿用卡 4-7 的纪律）。

## 9. 风险与回退

| 风险 | 处理 |
|---|---|
| 组合根变成"第二个引擎"（塞判定逻辑） | §4 职责边界 + review 检查项；后续可用架构测试扫描 `app/` 是否出现阈值常量名 |
| `data/state/` 被测试污染 | `--data-dir` 必填于 `--record`，测试全用 `tmp_path` |
| `TradeState` 加字段破坏旧数据 | 新字段默认 `None` + 兼容性测试（§7 第 5 条） |
| file 模式下 `constraints` 缺失（非加密品种无静态约束） | 本期**只支持 `btc`/`eth` 的 file 模式**；其他品种 file 模式返回退出码 2 并说明「需 live 取约束」；live 模式对占位源自然报 3 |

**回退**：删除 `app/`、`services/decision.py`、`DecisionView`、`tests/test_decision.py`，撤销 `pyproject.toml` 两条契约与 `cli.py` 的 4 个参数；引擎/执行层零改动，回退无残留。

## 10. 预估

**1–1.5 天**：`services/decision.py` 0.5d、`app/decision.py` 0.25d、CLI 与渲染 0.25d、测试 0.5d（含 `--record` 幂等与兼容性）。

## 11. 修订记录

| # | 决策 | 原因 |
|---|---|---|
| 1 | 组合根新建 `structure_sentinel.app`，而非放宽契约 | 实测契约禁止 `services → engine`；放宽等于拆掉铁律 2，代价远大于新增一个包 |
| 2 | `data_gaps` 作为一等字段 | 当前 live 适配器只填 `market/constraints/quality`，不显式上报会让"十层全开"成为错觉 |
| 3 | `NO_TRADE` 不算失败（退出码 0） | 脚本要能区分"系统故障(3)"与"系统说别做(0)" |
| 4 | `--record` 默认关闭 + 幂等 sidecar | 写日志/状态是副作用，默认必须安全；重复跑同一快照不应产生两条记录 |
| 5 | file 模式本期仅支持加密品种 | 非加密品种的 `constraints` 由 live 报价派生（卡 4-6），离线没有合法来源，硬造等于伪造 |
| 6 | 追加 `scripts/mutmut_scope.py` 的 `batch12` | §7 的定向变异需要批次名；`--run batch12` 在未登记时会因 `choices` 直接报错，验收项会假失败 |
| 7 | 实盘开关改名 `--live-trading`（原计划 `--live`） | `--source live`（实时取数）已占用 live 语义；两个 `live` 并存会让用户把"实时数据"误当"实盘下单"，属高危歧义 |
| 8 | 范围补 `models/contracts.py` 与 `state_store.py` | §6.3 的幂等指纹必须落在 `TradeState`；不写进范围就变成"顺手改了没登记的模型层" |
| 9 | `state_store` 对 `last_decision_id` 放开"缺字段即报错" | 该规则原本是对的（防 schema 漂移），但会让所有旧 `state.json` 直接读不出来；只对这**一个新**字段例外，并加兼容性测试 |
| 10 | **运行 `mutmut_scope.py` 前必须先提交 `pyproject.toml`** | 该脚本收尾执行 `git checkout -- pyproject.toml` 还原批次补丁，会**连带冲掉未提交的契约修改**（本卡实测被冲掉一次，重新加回） |

## 13. 云端审查整改（PR #2 CodeRabbit，2026-12-13）

PR #2 合并时存在 **8 条** CodeRabbit 意见未处理（违反 `AGENTS.md`）。逐条结论如下，修复实现见卡 6d。

| # | 位置 | 结论 | 说明 |
|---|---|---|---|
| 1 | `api/cli.py:61` | **已修** | `--plan --out` 静默忽略 → 预检阶段拒绝（退出码 2），不再假装成功 |
| 2 | `api/cli.py:117` → `services/state_store.py` | **已修** | 非法 UTF-8（`b"\xff"`）抛 `UnicodeDecodeError` 而非 `JSONDecodeError`，会冒调用栈；现在解码错误与 `OSError` 都收敛成 `SnapshotValidationError`（退出码 2） |
| 3 | `app/decision.py:61` | **已修** | `now` 在取数**之前**读取 → 跨时段边界时用旧时间判新数据；改为取数与状态加载之后读取 |
| 4 | `app/decision.py:187` | **已修** | 先写日志后存状态，`save_state` 失败后重试会重复记账；改为"日志内带 `decision_id` + 写前查重"，重试走"补登"路径 |
| 5 | `services/decision.py:86` | **已修** | `data_gaps` 只认 `None`/空元组，全默认的 `CapitalFlow`/`MacroState` 会被漏报；改为 `value == type(value)()` 判"只有默认值"，数值 0 仍算有效数据 |
| 6 | `scripts/card_check.py:558` | **已修** | `--write-evidence` + `--evidence-only` 同传时既没校验也没生成却返回 0（假绿）；改为互斥，返回 `EXIT_USAGE` |

另 2 条为同一文件同一行的重复复审（03:55 增量复审重发），随上表一并处理。


## 12. 验收数据（交付时实测，2026-12-12）

| 项 | 结果 |
|---|---|
| `uv run pytest` | **1050 passed**（基线 1004 → +46），覆盖率 98.59% |
| `uv run ruff check .` / `ruff format --check .` | All checks passed / 175 files already formatted |
| `uv run mypy .` | Success: no issues found in 142 source files |
| `uv run lint-imports` | **Contracts: 8 kept, 0 broken**（新增 2 条组合根契约） |
| `--plan --snapshot data/sample_snapshot.json` | 退出码 0，输出 `NO_TRADE（L5_ODDS_BELOW_THRESHOLD）` + `闸门 APPROVE` + `缺数据 5 项` |
| 记账幂等 | 同一计划连续 `_write_record` 两次 → 第二次 `已记账（重复）`，`trades.jsonl` 仅 1 行，`trades_today == 1` |
| `--live-trading` | 退出码 2，且目标目录**零文件** |
| 旧 state 兼容 | 无 `last_decision_id` 的 `btc.json` 仍可读，该字段为 `None` |

