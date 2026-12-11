# 卡 4-3 · 执行层：RiskGate + PaperTrader + trade_log

- **状态**：待批准
- **前置**：4-2（需要 `TradePlan`）
- **解锁**：4-4（L9 需要 trade_log）、4-6（合规闸门验收）
- **方案依据**：`docs/architecture.md` §4 §5.3 §9
- **红线**：**不实现 `LiveTrader`**、不接任何真实下单 API、不引入密钥读取。

## 1. 目标
建立唯一允许出现"下单"语义的执行层：`TradePlan → RiskGate(三态) → OrderTranslator → PaperTrader → OrderResult → trade_log`，
并让合规（`REPORT_REQUIRED`）、交易时段、杠杆上限、单笔风险、黑天鹅乘数五道检查全部可测。

## 2. 修改范围（In-Scope）
- [ ] 修改 `models/contracts.py`：追加 `OrderInstruction`、`GateResult`、`Fill`、`OrderResult`
- [ ] 修改 `services/adapters/__init__.py`：`InstrumentAdapter` 端口追加
      `translate_order(plan: TradePlan) -> OrderInstruction`（品种特有格式：手数/合约月份；
      仅执行层调用，引擎与面板不得触碰）
      `GateResult{decision: Literal["APPROVE","REJECT","NEED_CONFIRM"], reason: str, adjusted_plan: TradePlan | None}`
- [ ] 新增 `src/structure_sentinel/execution/__init__.py`
- [ ] 新增 `execution/risk_gate.py`
      检查顺序（=优先级）：合规 → 交易时段 → 杠杆 → 单笔风险 → 黑天鹅乘数 → 人工确认节点
      - `compliance_status == "REPORT_REQUIRED"` 且 `live=True` → `REJECT("COMPLIANCE_NOT_FILED")`
      - `live=False`（纸交易）→ `APPROVE` 但 `reason="PAPER_BYPASS_COMPLIANCE"`
      - 时段外 → `REJECT("OUTSIDE_TRADING_HOURS")`；`is_holiday_eve` → `REJECT("HOLIDAY_EVE")`
      - 杠杆超限 → 降杠杆（不改方向/仓位比例）
      - 单笔风险超限 → 降仓位至 `max_risk_per_trade_pct`
      - 黑名单窗口 → `position_size_pct *= 0.5` → `NEED_CONFIRM("BLACKOUT_WINDOW")`
- [ ] 新增 `execution/order_translator.py`：`to_instruction(plan, adapter) -> OrderInstruction`（调用 adapter 的 `translate_order`，本卡先用 `PaperAdapter` 的最小实现，商品期货多月份留 4-6）
- [ ] 新增 `execution/paper_trader.py`：`execute(instruction, price) -> Fill`（记录虚拟成交，含滑点参数默认 0）
- [ ] 新增 `execution/trade_log.py`：`append(data_dir: Path, record: TradeRecord) -> None`（JSONL，原子追加）、`load_all(data_dir) -> tuple[TradeRecord, ...]`
- [ ] 新增 `data/state/.gitkeep`（目录占位，状态文件由 4-4 落盘）
- [ ] 新增 `tests/test_risk_gate.py`、`tests/test_paper_trader.py`、`tests/test_trade_log.py`

## 3. 非任务范围（Out-of-Scope）
- [ ] **不实现 LiveTrader / 券商 API / CTP**；不读 `*_API_KEY` 之外的任何凭证
- [ ] 不做 L9 纪律判定（4-4），只提供 `trade_log` 读写
- [ ] 不改 `api/cli.py`（CLI 接入 `--plan` 留 4-4 之后单独卡）
- [ ] 不做滑点模型/手续费模型（先固定 0，回测卡 4-7 再定）
- [ ] 不改面板、不改引擎判定

## 4. 实现约束
- `live: bool` 必须显式传参，**默认 `False`**（纸交易优先，防止误触实盘）
- 所有 `GateResult` 分支必须给出稳定 `reason` 常量，禁止自由文本（便于测试与审计）
- `trade_log` 写入必须原子（先写临时文件再 `os.replace`），损坏行读取时报 `SnapshotValidationError`
- 时钟注入；`trade_log` 记录 UTC 时间戳
- 禁止 `print`，日志用 `logging`

## 5. 验收标准（可机器验证）
- [ ] `uv run pytest` 全绿，覆盖率 ≥ 96%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] 合规：`REPORT_REQUIRED + live=True` → `REJECT/COMPLIANCE_NOT_FILED`；`live=False` → `APPROVE/PAPER_BYPASS_COMPLIANCE`
- [ ] 时段：24×7 通过；`("09:00","15:00")` 之外的 UTC 时刻 → `REJECT/OUTSIDE_TRADING_HOURS`
- [ ] 杠杆：`plan.leverage=3, cap=2` → `adjusted_plan.leverage == 2`
- [ ] 单笔风险：`plan.position_size_pct` 超限 → 降到 `max_risk_per_trade_pct`（`approx`）
- [ ] 黑天鹅：命中窗口 → 仓位 ×0.5 且 `decision == "NEED_CONFIRM"`
- [ ] `trade_log` 追加 2 条 → `load_all()` 顺序与字段一致；写入损坏行 → 结构化报错
- [ ] `grep -r "live_trader" src/` 为空（确认未实现实盘）
- [ ] `git diff --stat` 仅含上述 9 个文件
- [ ] 定向变异：`execution/**` 新增变异体 survived = 0

## 6. 回退方案
执行层未被 CLI 调用；回退 = 删除 `execution/` 与 `data/state/`，`TradePlan` 仍可独立使用（只读分析）。
