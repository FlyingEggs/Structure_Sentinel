# 卡 9-57 · `notes` 可观测性：取数与 `notes()` 必须同一个适配器实例

- **状态**：📝 待批准 → **已批准并实现**（2026-12-25 用户「按照 1-2-3 顺序做」，其中 2 = 本卡）
  → **✅ 已完成**
- **前置**：9-46（`notes()` 可选能力协议）、9-47/9-48（金属适配器也实现了 `notes()`）
- **预估**：0.25d

## 0. 背景（卡 9-48 §7.1 遗留）

`watchlist_report` 出的行里，**金属/原油的 `notes` 列恒为空**
（`MetalAdapter.notes()` 单独探针里明明返回 `bars_source=binance:PAXGUSDT`）。

根因（读 `app/decision.py` + `services/decision.py` 就能看到）：

| 步骤 | 代码 | 结果 |
|---|---|---|
| 组合根建适配器 | `run_decision` → `adapter_for(...)`（实例 A） | 只用来读 `params` / `session_state` / **`notes()`** |
| 取数 | `build_engine_input(...)` → **再建一次** `adapter_for(...)`（实例 B） | 真正 `fetch_engine_input()` 的是 B |
| 报备注 | `_adapter_notes(adapter)` → 实例 A 的 `notes()` | A 从没取过数 ⇒ `self._source is None` ⇒ **恒空** |

既有用例没抓到：`test_run_decision_merges_adapter_source_notes` 用的桩适配器
`notes()` 返回常量字符串，**与是否取过数无关** ⇒ 掩盖了「两个实例」这件事。

## 1. 目标

1. `services.decision.build_engine_input` 增加**可选**参数 `adapter`：
   传入则直接用它取数（不再 `adapter_for`）；不传时行为与现在完全一致（向后兼容）；
2. `app.decision.run_decision` 把自己建好的那个实例传给 `build_engine_input`
   （`adapter=adapter`）⇒ 取数与 `notes()` 变成同一个实例；
3. 钉住这个不变量：`run_decision` 转发的 `adapter` 必须**就是** `adapter_for` 返回的那个对象。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/decision.py`：`build_engine_input(..., adapter=None)` + 复用
- [ ] `src/structure_sentinel/app/decision.py`：`run_decision` 传 `adapter=adapter`
- [ ] `tests/test_decision.py`：① 传 `adapter` 时不再调 `adapter_for`；② 转发用例断言 `adapter` 同一实例
- [ ] 文档：本卡 + 证据 + README 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `_SourceNotes` 协议、不改任何适配器的 `notes()` 内容
- [ ] 不改 `data_gaps` / 判定 / 闸门 / 阈值 / 引擎
- [ ] 不加新依赖、不改 `pyproject.toml` / `uv.lock`

## 4. 裁决 (Constraints)

- **D1｜可选参数不改默认行为**：不传 `adapter` 的调用方（回测、脚本、旧用例）走的还是原来的
  `adapter_for(...)` 分支 ⇒ 无需改任何既有调用点；
- **D2｜只修「同一个实例」这一件事**：不顺手改 `notes()` 的文案、也不把 `notes` 塞进 `EngineInput`
  （那是另一个数据结构决定，本卡不动）；
- **D3｜不靠打桩掩盖**：新用例断言**对象身份**（`created[0]`），不是断言「有 notes 就算过」。

## 5. 验收标准 (Acceptance Criteria)

- [x] 传 `adapter` 时不再调用 `adapter_for` <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k reuses_injected_adapter -->
- [x] `run_decision` 把同一实例交给 `build_engine_input` <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k forwards_request_to_dependencies -->
- [x] notes 并入决策视图（既有口径不变）<!-- check: uv run pytest tests/test_decision.py -q --no-cov -k merges_adapter_source_notes -->
- [x] 引擎 / 阈值 / 闸门 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

删掉 `adapter=adapter` 这一个关键字参数即可回到 9-48 的行为（`notes` 列重新变空，其它不受影响）。

## 7. 读数

- 真网 `watchlist_report --instruments gold,crude_oil`：
  `gold → ["bars_source=binance:PAXGUSDT"]`、`crude_oil → ["bars_source=yahoo:CL=F"]`（改前两行都是空）；
  两行 `data_gaps` 仍为空（9-56 的战果不受影响），决策仍 `NO_TRADE`；
- 全量 **4662 passed**，分支覆盖 **99.25%**；ruff / ruff format / mypy（318 文件）/ lint-imports 全 0；
  `card_check --strict` 9/9 PASS（证据入库）。

## 8. 修订记录

- 2026-12-25 立项（卡 9-48 §7.1 遗留：金属行 `notes` 恒空，根因是两次 `adapter_for`）。
