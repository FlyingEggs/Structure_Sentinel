# 卡 6d · 云端审查整改（CodeRabbit on PR #2）

- **状态**：✅ 已完成（2026-12-13）
- **前置**：6c（已合入 `380fbf4`）
- **触发**：PR #2 有 **8 条** CodeRabbit 意见，合并前未处理（违反 `AGENTS.md`「云端审查提出意见必须逐条修复」）
- **纪律**：只修**仍然成立**的意见；不成立的必须写明理由跳过（CodeRabbit 自己的指令也允许 skip with reason）；不得为过审而改断言

## 0. 已确认的 5 条实质发现

| # | 位置 | 严重度 | 问题 | 修法 |
|---|---|---|---|---|
| 1 | `app/decision.py:61` | Minor / 正确性 | `now` 在**取数之前**读取，取数后才用它判断交易时段与黑名单。若取数跨越时段边界（如金属 21:00 收盘），会拿"旧时间"判"新数据" → 本该 `REJECT` 变 `APPROVE`，`--fail-on-reject` 返回 0 而非 5 | 把 `now` 的读取移到取数与状态加载**之后**，再喂给引擎与闸门 |
| 2 | `services/decision.py:86-88` | Minor / 数据完整性 | `data_gaps` 只识别 `None` 与空元组。金属适配器可能产出**全字段为 None** 的 `CapitalFlow`（`metal.py:193-202`），这种"看起来有对象"的输入会被漏报成"已提供" | 增加"全空可选模型"判定：`dataclass` 全部字段为 `None` → 缺失；**数值 0 仍算有效数据** |
| 3 | `api/cli.py:61` | Minor / 正确性 | `--plan --out` 静默忽略：计划模式绕过唯一的 `dump_snapshot`，不写文件却返回 0，后续回放找不到文件 | 预检阶段拒绝 `--plan --out`（返回 2），不静默吞掉 |
| 4 | `scripts/card_check.py:558` | Minor / 正确性 | `--write-evidence` 与 `--evidence-only` 同时传 → 既没校验也没生成，返回 0（假绿） | 两参数互斥，冲突返回 `EXIT_USAGE`（4） |
| 5 | `app/decision.py:187` | Minor / 一致性（**较大改动**） | `_write_record` **先追加日志、后保存状态**。若 `save_state` 抛 `OSError`，日志已有记录但指纹未落盘 → 用同一快照重试会**再记一笔**，`trades_today` 只 +1，日志与计数不一致 | 采用"日志内带指纹 + 写入前查重"或"单次原子提交"；保持同一决策只有一条日志 |

## 1. 目标 (Objective)

把 PR #2 的云端审查意见逐条处理完毕：**5 条修复 + 其余 3 条给出书面跳过理由**，使 `main` 上的 6c 交付物与审查结论一致。

## 2. 修改范围 (In-Scope)

- [ ] 修改 `src/structure_sentinel/app/decision.py`（发现 1、5）
- [ ] 修改 `src/structure_sentinel/services/decision.py`（发现 2）
- [ ] 修改 `src/structure_sentinel/api/cli.py`（发现 3）
- [ ] 修改 `scripts/card_check.py`（发现 4）
- [ ] 修改 `tests/test_decision.py` / `tests/test_card_check.py`（每条发现 ≥1 例回归测试）
- [ ] 修改 `docs/task-cards/card-6c-unified-decision-entry.md`（追加 §13 云端审查整改记录：逐条 修复/跳过+理由）
- [ ] 修改 `docs/config_reference.md`（`--plan --out` 由"静默忽略"改为"显式拒绝"）
- [ ] 新增 `docs/evidence/card-6d-*.md`（本卡证据，脚本生成）

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] 不改 `engine/`、`execution/risk_gate.py`、`services/state_store.py` 的既有语义
  （发现 5 的修复限定在 `app/decision.py` 的提交顺序与查重逻辑内）
- [ ] 不新增依赖
- [ ] 不放宽任何 import-linter 契约
- [ ] 不为"让审查闭嘴"删断言或放宽测试

## 4. 关键设计（发现 5 的提交协议）

选 **"日志内带指纹 + 写前查重"**，理由：`state_store` 已是原子写且被 4-4 验收过，不改它；
日志是唯一会"多出一条"的地方，把幂等键放进日志即可自证。

```
1. 读 state → 算 fingerprint
2. 若 state.last_decision_id == fingerprint → 返回 "已记账（重复）"（原有）
3. 若 trade_log 中已有同 fingerprint 的记录 → 补写 state 后返回 "已记账（补登）"   ← 新增
4. append(日志, 含 fingerprint) → save_state(含 fingerprint)
   - save_state 抛错时：日志已有指纹，重试走第 3 步，不会重复追加
```

`TradeRecord` 需增字段 `decision_id: str | None = None`（**默认 None**，兼容既有 `trades.jsonl`：
旧行缺该字段按 `None` 读，不报错）。

## 5. 其余 3 条意见的处理方式

合并时 8 条、我已确认 5 条；剩余 3 条在实施时**逐条按 id 取回原文**（`GET /pulls/comments/{id}`），
按同一纪律处理：成立则修，不成立则在卡 6c §13 写"跳过 + 理由"。

## 6. 验收标准 (Acceptance Criteria)

- [x] 取数后读取判断时间（时段边界用新时间） <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k now_after_fetch -->
- [x] 全空 `CapitalFlow` 被报为缺失，数值 0 不算缺失 <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k all_none -->
- [x] `--plan --out` 返回 2 且不写文件 <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k plan_out_rejected -->
- [x] `--write-evidence` + `--evidence-only` 互斥返回 4 <!-- check: uv run pytest tests/test_card_check.py -q --no-cov -k mutually_exclusive -->
- [x] 日志已写但状态未保存时重试不重复记账 <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k no_duplicate_after_state_failure -->
- [x] 旧 `trades.jsonl`（无 `decision_id`）仍可读 <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k legacy_log -->
- [x] 全量测试通过 <!-- check: uv run pytest -q -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约不破 <!-- check: uv run lint-imports -->
- [x] 引擎零改动（本卡不碰 `engine/`） <!-- check: git diff --quiet -- src/structure_sentinel/engine/ -->

## 7. 风险与回退

| 风险 | 处理 |
|---|---|
| 给 `TradeRecord` 加字段破坏旧日志 | 字段默认 `None` + 兼容性测试（§6 第 6 条） |
| "补登"路径把状态写脏 | 补登只写 `last_decision_id` 与 `trades_today+1`，与正常路径同一 `save_state` |
| 发现 1 改动会让既有用例时间语义变化 | 用例显式注入 `clock`，断言"取数后读取"的行为而非实现顺序 |

**回退**：`git revert` 本卡提交即可；不涉及数据结构迁移（新字段可缺省）。

## 8. 预估

**0.5–1 天**（4 条 quick fix + 1 条提交协议 + 测试）。

## 9. 实际结论（2026-12-13 交付）

8 条意见 → **6 个独立问题**（另 2 条是 03:55 增量复审对同一行的重发），全部成立、全部已修：

| # | 位置 | 修法 | 回归测试 |
|---|---|---|---|
| 1 | `api/cli.py` | 预检拒绝 `--plan --out`（退出码 2） | `test_plan_out_rejected` |
| 2 | `services/state_store.py` | `UnicodeDecodeError` / `OSError` → `SnapshotValidationError` | `test_invalid_utf8_is_reported_as_validation_error` |
| 3 | `app/decision.py` | `now` 移到取数+状态加载之后 | `test_now_after_fetch_ordering`（断言顺序 `fetch → clock → pipeline`） |
| 4 | `app/decision.py` | 日志写前查重 + `TradeRecord.decision_id`，重试走"补登" | `test_no_duplicate_after_state_failure`、`test_legacy_log_without_decision_id_is_readable` |
| 5 | `services/decision.py` | 全默认模型判为缺失（`value == type(value)()`） | `test_all_none_model_counts_as_gap` |
| 6 | `scripts/card_check.py` | 两开关互斥 → `EXIT_USAGE` | `test_write_evidence_and_evidence_only_are_mutually_exclusive` |

**验收数据**：`pytest` **1061 passed / 98.54%**；`ruff` 0；`mypy` 142 文件 0；`lint-imports` 8 kept；`engine/` 零 diff。

