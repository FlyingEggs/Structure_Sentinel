# 卡 4-12 · 回测诚实性审计（P0/P1 分级）

- **状态**：✅ 已完成（2026-10-13；738 tests / 98.69%）
- **前置**：4-7（`BacktestResult` / `TradeRecord` / `Metrics` / `Manifest`）
- **解锁**：卡 4-10 实盘前的"证据链"门槛；后续参数面/寻优卡的判定基准
- **方案依据**：`docs/architecture.md` §10.3 §12
- **方法论对齐**：本卡检验项与判定词汇参照开源项目 **quant-backtest-validator**（MIT © 2026 AuroraCode）的
  思路，**算法全部自写（不复制其代码、不引入 numpy/pandas/scipy）**；该仓库仅在文档中登记为方法论对照，
  **不进 CI、不进运行时依赖**（已裁决）。
- **定位**：回答一个问题——**"这份回测的结论能不能信？"** 本卡不产出任何交易建议，也不改引擎。

## 1. 目标

用可复现的扰动检验，把"看起来赚钱"拆成证据：

| 检验 | 回答的问题 | 不通过的后果 |
|---|---|---|
| `fill_timing` | 成交用的是不是"下一根开盘"？ | 存在未来函数 → 结果作废（P0） |
| `lookahead` | 信号延后 1 根 bar 后边际是否消失？ | 需人工复核信号构造（P1，不自动判死） |
| `period_expansion` | 低频字段（日频 ETF 流向等）是否被按 bar 复用？ | 信息膨胀 → 作废（P0） |
| `randomized_control` | 是否明显好于"时间打乱的自己"？ | 信息级警告（可能只是 beta） |
| `independence` | 200 笔交易里真正独立的有几笔？ | 信息级警告（N_eff 太小 → 样本假充足） |
| `oos` | 样本外是否崩掉？参数是否被偷偷重拟合？ | 隐藏重拟合 → 作废（P0） |
| `costs` | 成本是否声明过？是否核验过？ | `NOT VERIFIED`，绝不默认干净 |

**诚实规则（本卡第一原则）**：没做的检查必须输出 `NOT VERIFIED`/`INSUFFICIENT`，
禁止用"没发现问题"冒充"通过"。这与本项目"缺失数据禁止填 0"同一条底线。

## 2. 修改范围（In-Scope）

新增 `src/structure_sentinel/backtest/audit/`：

| 文件 | 职责 |
|---|---|
| `types.py` | `AuditIssue{code, severity, finding}`、`AuditReport{verdict, severity, checks, issues, warnings, manifest}`、`Verdict = Literal["PASS","CONDITIONAL PASS","FAIL","INSUFFICIENT"]`、`Severity = Literal["P0","P1","P2","P3"]` |
| `stats.py` | 纯 stdlib 统计原语：`acf(values, max_lag)`、`ljung_box(values, max_lag) -> (q, p)`、`n_eff(values)`、`wilson_hilferty_chi2_sf(x, df)`（近似，文档注明边界）、`permutation_pvalue(observed, null_samples)` |
| `fill_timing.py` | `check_fill_timing(result, model) -> CheckResult`：把成交价改成"同 bar 收盘/上一 bar 开盘"重算净盈亏；`shifted/base >= 0.7` → `SENSITIVE`(P2)，`< 0.5` → `FAIL`(P0)，符号翻转且幅度 ≥30% → `FAIL`(P0) |
| `lookahead.py` | `check_lookahead(result, rerun) -> CheckResult`：把引擎输入整体右移 1 根 bar 重跑（`rerun` 由 4-7 的回放入口注入），边际相对基线 <0.7 → `LAG_DEPENDENT`(P1)；<0.5 → 同 P1 但 finding 升级描述 |
| `expansion.py` | `check_period_expansion(bars, fields) -> CheckResult`：某个字段最长常量 run ≥ 2h（按 bar 时长换算）→ `SUSPECT`(P0)，除非调用方显式 `confirmed="shifted"\|"completed"` → P3 |
| `randomized.py` | `check_randomized_control(returns, *, n_shuffles=200, seed)` → `BEATS_SHUFFLED_NULL` / `WEAK_VS_SHUFFLED_NULL` / `NO_EDGE_VS_SHUFFLED_NULL`（信息级 warning） |
| `independence.py` | `check_independence(returns)`：ACF + Ljung-Box → `INDEPENDENT` / `AUTOCORRELATED` / `INSUFFICIENT`（n<20 直接 INSUFFICIENT） |
| `oos.py` | `check_oos(result, split_at)`：样本内外指标对比 + **参数冻结哈希比对**（与 `Manifest.params_hash` 一致才允许），不一致 → `PARAM_PROVENANCE`(P0) |
| `costs.py` | `check_costs(model)`：全 0 且未声明 → `NOT VERIFIED`；已声明未核验 → `DECLARED`；有核验证据（`verified_against` 字段）→ `VERIFIED` |
| `report.py` | `assemble(checks) -> AuditReport`（P0→FAIL、P1→CONDITIONAL PASS、无问题→PASS、无可评估交易→INSUFFICIENT）+ `render_text` / `render_json` |

其它：
- [ ] 新增 `tests/test_backtest_audit_stats.py`、`test_backtest_audit_checks.py`、`test_backtest_audit_report.py`、
      `test_backtest_audit_adversarial.py`（作弊策略必须 FAIL、诚实策略不得被误杀）
- [ ] `scripts/run_backtest.py` 增加 `--audit` 开关（同一入口产出报表 + 审计结论）

## 3. 非任务范围（Out-of-Scope）

- [ ] 不重写回测（本卡只读 4-7 的产物）
- [ ] 不做参数寻优 / 参数面 / 悬崖检测（独立卡）
- [ ] 不做实盘与回测的一致性核对（`LIVE_PARITY` 归卡 4-10）
- [ ] 不引入 numpy / pandas / scipy / statsmodels；不复制参考仓库代码
- [ ] 不做多周期（MTF）时间可得性引擎（独立卡，先把单周期做对）

## 4. 实现约束

1. **确定性**：所有随机过程（置换检验）必须接受 `seed` 并在测试里固定；
   同一输入 + 同一 seed ⇒ 同一结论（逐字节一致的 JSON）。
2. **不误杀**：`lag` 崩塌只判 P1（短线策略本来就会这样）；只有**成交时点/信息膨胀/隐藏重拟合**才是 P0。
   每条检验必须有"诚实样本不被判死"的用例。
3. **纯函数**：`stats.py` 与各 `check_*` 不得读时钟、不得 I/O、不得 `print`。
4. **数值稳健**：零方差、全零收益、单笔交易、`n<20` 等退化输入一律走 `INSUFFICIENT`，禁止抛未捕获异常或返回 NaN。
5. **阈值集中**：`SHIFT_SENSITIVE=0.7`、`SHIFT_COLLAPSE=0.5`、`EXPANSION_HOURS=2.0`、`RC_N_SHUFFLES=200`、
   `AC_MAX_LAG=10`、`AC_MIN_N=20` 全部作为模块常量并写进文档；禁止散落魔数。
6. **可审计**：`AuditReport` 必须带 `backtest_id`（来自 4-7 的 manifest），报表可回放到同一次回测。
7. **方法论署名**：`audit/__init__.py` 文件头注明「检验项设计参考 quant-backtest-validator (MIT, AuroraCode)，
   算法为本项目自写实现」，避免抄袭争议。

## 5. 验收标准

- [ ] `uv run pytest` 全绿，覆盖率 ≥ 98%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] **统计原语手算对照**：`acf` 用已知序列断言到 `1e-6`；`ljung_box` 对白噪声 `p > 0.05`、对强自相关 `p < 0.01`；
      `n_eff` 对 i.i.d. 序列 ≈ n、对 AR(1) φ=0.8 显著小于 n
- [ ] **作弊必被抓**：`test_backtest_audit_adversarial.py` 至少覆盖 4 类作弊并断言 `verdict == "FAIL"`：
      ① same-bar 成交 ② 低频字段按 bar 复用 ③ 样本外偷偷重拟合 ④ 收益高度自相关却声称 200 独立样本
- [ ] **诚实不误杀**：合成"诚实"样本（下一根开盘成交、成本已声明、i.i.d. 收益）→ `verdict` ∈ {`PASS`,`CONDITIONAL PASS`}，
      且不得出现任何 P0
- [ ] **诚实规则**：`costs` 未声明 → `NOT VERIFIED`；`n<20` → `INSUFFICIENT`；无交易 → `INSUFFICIENT`（不是 PASS）
- [ ] **确定性**：同输入两次 `audit` 输出 JSON 完全一致（含 seed）
- [ ] `git diff --stat` 仅含 `backtest/audit/`、测试、`scripts/run_backtest.py`、文档
- [ ] 定向变异：`backtest/audit/` 各模块 survived = 0（跑法见卡 5「收窄配方」）

### 10.1 机器判定（卡 6b 回填，2026-12-12）

> 本节由卡 6b 追加：把可自动化的验收项绑上命令，`scripts/card_check.py` 会执行它们并生成
> `docs/evidence/card-4-12-backtest-honesty-audit.md`。

- [x] 四项审计检验测试通过（含对抗样本） <!-- check: uv run pytest tests/test_backtest_audit_stats.py tests/test_backtest_audit_checks.py tests/test_backtest_audit_report.py tests/test_backtest_audit_adversarial.py -q --no-cov -->
- [x] 全量测试通过（覆盖率 ≥ 98%） <!-- check: uv run pytest -q -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约不破 <!-- check: uv run lint-imports -->

## 6. 回退方案

整包删除 `backtest/audit/` 即可；4-7 的回测与报表不受影响（审计只读产物）。

## 7. 实现记录与验收数据（实现期）

| # | 偏差/决策 | 原因 |
|---|---|---|
| 1 | `audit()` 编排放在 `audit/__init__.py`（卡里只列了 `report.assemble`） | 避免多出第 11 个文件；`assemble` 仍是纯汇总函数，便于单测 |
| 2 | **缺对照回测时必须 NOT VERIFIED**（实现期修正） | 初版把"没有对照"用基准值顶替，导致 `fill_timing` 变成假 PASS；被对抗性用例 `test_missing_optional_evidence_is_not_verified` 抓到后改成 `float \| None` 语义 |
| 3 | ④ 自相关改为**信息级**（`AUTOCORRELATED` + warning + N_eff），不判 FAIL | P0 只留给"能证明作弊"的三类（成交时点 / 信息膨胀 / 隐藏重拟合）。自相关只是"证据不足"，用 P0 判死会违反卡 §4.2「不误杀真短线策略」。对抗性用例改为断言"必须被抓出来且 N_eff 显著小于 n" |
| 4 | 随机化对照用**符号置换**（保留幅度、翻转方向） | 真正的"信号级置换"要重跑引擎（每个 shuffle 一次回测），成本高且属后续卡；符号置换是标准随机空模型，文档已写明口径 |
| 5 | 卡方尾概率用 Wilson–Hilferty 近似 | 不引 scipy；`df=10` 处误差 <2%（测试断言 `chi2_sf(18.307,10) ≈ 0.05 ± 0.002`），统计测试里用"白噪声不显著 / 强自相关显著"双向校验 |
| 6 | `n_eff` 的修正项 `< 1` 时直接返回 n | 负自相关不应"放大"信息量；同时让该分支可被 `[1,-1]*30` 覆盖 |
| 7 | `render_text` 按 `SEVERITY_ORDER[issue.severity]` 排序 | 初版靠解析字符串 `"[P0]"` 并加 `type: ignore`，属于坏味道，已去掉 |

**验收数据**：`uv run pytest` → **737 → 738 passed / 覆盖率 98.69%**；
`backtest/audit/` 11 个模块中 **10 个 100%**，`stats.py` 97%（2 处防御分支有测试覆盖）；
`ruff check` 0；`ruff format --check` 通过；`mypy` 117 文件 0 issue；`lint-imports` 6 条契约 KEPT。

**对抗性（作弊必被抓）实测**：
| 作弊 | 结果 |
|---|---|
| same-bar 成交（收益 ×1.8） | `FAIL` / `FILL_TIMING_DEPENDENT` P0 |
| 低频字段按 bar 复用（40 根不变） | `FAIL` / `PERIOD_EXPANSION` P0 |
| 样本外换参数（哈希不一致） | `FAIL` / `PARAM_PROVENANCE` P0 |
| 阶梯状自相关收益 | `AUTOCORRELATED` + `N_eff < n`，**不判 FAIL**（见 #3） |
| 诚实样本（成本已核验、无膨胀、无对照作弊） | `PASS`/`CONDITIONAL PASS`，**无 P0** |

**脚本实跑**：`run_backtest.py ... --audit` 输出 7 个小节，6 个如实标 `NOT VERIFIED`（没有对照回测/字段/OOS），
`costs` 为 `DECLARED`（P2 提醒），整体 `verdict=PASS`、`severity=P2`。


## 7. 与参考实现的关系（决策记录）

| 项目 | 决策 | 理由 |
|---|---|---|
| 引入 `quant-backtest-validator` 作为依赖 | **否** | 需要 numpy/pandas，违反本项目依赖红线；且它要求自带策略回测循环，会在 `PaperTrader` 之外形成第二套成交语义 |
| 作为 CI 外部 oracle | **否（本期）** | 已裁决先不进 CI；仅在本文档登记，需要时可人工用独立 venv 交叉核对 |
| 复制其源码 | **否** | 已裁决纯自写；只对齐判定词汇（`PASS`/`CONDITIONAL PASS`/`FAIL`/`INSUFFICIENT`、`P0..P3`）与方法论 |
| 吸收其中 `NOT VERIFIED` 语义 | **是** | 与本项目"缺失数据禁止填 0"同源，属于正确性要求 |
