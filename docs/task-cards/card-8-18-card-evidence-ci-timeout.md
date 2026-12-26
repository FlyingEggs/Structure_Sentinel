# 卡 8-18 · `card-evidence` CI 超时修复（同命令跨卡去重 + 超时上调）

- **状态**：✅ 已完成（2026-12-19）｜`--all` 下同命令跨卡只跑一次（实测 **423 → 196** 次 `run_item`）+ `card-evidence` job 超时 **10 → 30** 分钟；`tests/test_card_check.py` 57 passed；全量 2756 passed / 分支覆盖 99.64%
- **前置**：6b（卡片即代码门禁）、6c（`--evidence-only`）
- **预估**：0.5d（1 个 workflow 数字 + `scripts/card_check.py` 一个 memo + 4 个用例 + 2 处文档）

## 0. 问题（2026-12-19 实测）

| 事实 | 数据 |
|---|---|
| PR #27 的失败项 | `card-evidence / card-evidence` → **CANCELLED**（run `50445772958` / job `155652364406`）；同 run 的 `quality-gate` = SUCCESS、`pr-review` = SUCCESS |
| 日志 | step `Check cards (strict)` `04:54:04` 开始 → `05:04:10` `##[error]The operation was canceled.` = **10m06s**，正好撞上 `.github/workflows/card-evidence.yml:23` 的 `timeout-minutes: 10` |
| 对照（12-17 同 step 是绿的） | run `50185496226`（`c53a2f97`）**7m00s** / 25 张 ✅ 卡 / 221 条 check；run `50056131047` **7m16s** → 平均 ~1.9 s/条 |
| 现在 | 52 张 ✅ 卡 / **423 条 check**，其中**唯一命令只有 196 条**（去重可省 227 次子进程 = **-54%**）：`uv run pytest -q` ×43、`uv run mypy .` ×35、`uv run lint-imports` ×28、`uv run ruff check .` ×19、`uv run ruff format --check .` ×16、pytest 子集 197 条（144 个唯一）、注册表 `python -c` ×17、`git diff --quiet` ×43 |
| 连续失败 | 12-18 起 5 个 run 全 cancelled：`12e047b7` / `85dd168a` / `18c5dd36` / `0883fbac` / `01139680` |
| 结论 | 没有一条 check 是 exit≠0；这是「卡变多 → 总耗时 > 10 min」的**容量**问题 |

## 1. 目标

`card_check --all --strict` 在 CI 的 10 分钟限制内稳定跑完且门禁**不被削弱**：
同一次运行里**同一条命令只执行一次**（跨卡复用结果），并把 job 超时提到 30 分钟做余量
（按 12-17 实测 ~1.9 s/条 + 去重后 196 条估算 ≈ 6–7 分钟）。

## 2. 修改范围 (In-Scope)

- [ ] `.github/workflows/card-evidence.yml`：`timeout-minutes: 10` → `30`（加一行注释说明原因）
- [ ] `scripts/card_check.py`：
  - 新增 `_run_or_reuse(item, *, timeout, memo)`：命中 `memo[item.command]` → `replace(cached, item=item)` 复用；否则 `run_item` 后写入 memo；
  - `run_checks(card, *, timeout=..., memo=None)` 与 `process_card(card_path, options, *, memo=None)` 透传；
  - `process_done_cards`（`--all`）创建**一个** `memo: dict[str, CheckResult]` 传给每张卡；
  - `memo=None`（单卡 `--card` 与既有测试）时**逐字等价于现状**
- [ ] `tests/test_card_check.py`（4 个新用例）：
  - 两张卡同命令 → `run_item` 只被调用 **1** 次（包装 `run_item` 计数）；
  - 复用结果的 `item` 是**当前卡**的（`--all --write-evidence` 时两张卡证据各带自己的验收项文案）；
  - 两条不同命令各跑一次（去重不合并「同前缀不同参数」）；
  - 单卡 `--card` 不共享 memo（两张卡分别校验仍各跑 1 次）
- [ ] 文档：`docs/quality-gates.md` 门禁矩阵第 10 行补一句（`card-evidence` job 超时 30 分钟 + 同命令去重口径）；`docs/task-cards/README.md` 索引加 8-18 行
- [ ] 证据：`card_check --card ... --strict --write-evidence`

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改任何卡片的 check 内容 / 勾选状态；不改 `--evidence-only` 语义；不改 pre-commit 钩子；不改 `ci.yml` 的 job 结构
- [ ] **不改 `run_item`**（退出码、`output_sha`、超时、递归保护保持原样）
- [ ] 不引入并行执行、不做磁盘缓存、不新增依赖、不改 `pyproject.toml` / `uv.lock`
- [ ] 不改 `scripts/` 下的其它脚本（含 `mutmut_scope.py`）与 `src/**`

## 4. 裁决 (Constraints)

- **D1｜去重只作用于同一次进程运行内的 `--all`**：memo 由 `process_done_cards` 创建；`--card` 与其它入口 `memo=None`（行为不变）；
- **D2｜复用时必须 `dataclasses.replace(cached, item=item)`**：`CheckResult.item` 属于「哪张卡的哪条验收项」，直接复用会把首卡文案写进别卡的证据；
- **D3｜memo 键 = `item.command` 原文**：不做归一化（空白/参数不同视为不同命令），避免把语义不同的命令合并；
- **D4｜超时 30 分钟**：现状 ~13–16 分钟的 2 倍余量（依 12-17 实测 1.9 s/条 + 去重后 196 条估算 6–7 分钟）；
- **D5｜门禁不被削弱**：同一条命令的退出码与指纹与「跑 43 次」完全一致（同一 commit、同一环境、同进程串行）；CI 仍跑 `--all --strict`（**不是** `--evidence-only`）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 同命令跨卡只执行一次 + 复用不串卡 + 单卡不受影响 <!-- check: uv run pytest tests/test_card_check.py -q --no-cov -->
- [x] job 超时 30 分钟 <!-- check: uv run python -c "import pathlib; t=pathlib.Path('.github/workflows/card-evidence.yml').read_text(encoding='utf-8'); assert 'timeout-minutes: 30' in t and 'timeout-minutes: 10' not in t" -->
- [x] `src/**` 与依赖零改动 <!-- check: git diff --quiet -- src/ pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异：本卡不改 `src/`（`scripts/` 不在 mutmut 范围内），无批次；按既有卡片惯例不勾

## 6. 回退方案

回退 workflow 的 `timeout-minutes` 与 `scripts/card_check.py` 的 memo + 4 个用例；
回退后 `--all --strict` 回到 423 条命令、CI 仍会在 10 分钟超时（即回到本卡要修的问题）。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `.github/workflows/card-evidence.yml`：`timeout-minutes: 10` → `30`（+2 行注释说明原因）；
- `scripts/card_check.py`：`from dataclasses import dataclass, replace`；新增 `_run_or_reuse(item, *, timeout, memo)`（命中
  `memo[item.command]` → `replace(cached, item=item)` 复用，否则 `run_item` 后写入 memo）；`run_checks(..., memo=None)` 与
  `process_card(..., *, memo=None)` 透传；`process_done_cards`（`--all`）创建**一份** `memo: dict[str, CheckResult]` 传给每张卡；
  `memo=None` 时行为与改动前逐字相同；
- `tests/test_card_check.py`：新增 `OTHER_PASS_CMD`、`_count_run_item`（包装 `run_item` 计数，仍调原实现）+
  4 个用例（跨卡去重 / 复用不串卡 / 参数不同不合并 / 单卡不共享 memo）；
- `docs/quality-gates.md`：门禁矩阵第 10 行引入卡加 **8-18**，表后补一段 job 容量口径；
- `docs/task-cards/README.md`：索引加 8-18 行。

### 7.2 裁决执行

- **D1**：memo 只由 `process_done_cards` 创建，`--card` 传 `None`（`test_single_card_does_not_share_memo`：两次 `--card` → 2 次执行）；
- **D2**：复用走 `replace(cached, item=item)`（`test_reused_result_carries_current_card_item`：`--all --strict --write-evidence`
  下 `card-b.md` 证据含「乙项」、不含「甲项」）；
- **D3**：memo 键 = `item.command` 原文（`test_distinct_commands_are_not_collapsed`：只差参数的两条命令各执行 1 次）；
- **D4**：超时 30 分钟（见 7.4 的时间估算）；
- **D5**：`run_item` 未改；CI 仍跑 `--all --strict`（不是 `--evidence-only`）。

### 7.3 实测：改动后 `--all --strict` 真正调用 `run_item` 的次数

走生产代码路径（`process_done_cards`），把 `run_item` 换成「不执行、直接返回成功」的桩来计数：

```
cards=52 run_item_calls=196 unique=196 codes={0}
```

即 **423 → 196**（-53.7%，省掉 227 次子进程；`uv run pytest -q` 43 → 1、mypy 35 → 1、lint-imports 28 → 1）。

### 7.4 验证数据

- `tests/test_card_check.py`：**57 passed**（含新增 4 条）；
- 全量 `uv run pytest -q`：**2756 passed / 分支覆盖 99.64%**（阈值 97%）；
- `ruff check .` → All checks passed；`ruff format --check .` → 345 files already formatted；
  `mypy .` → Success: no issues found in 214 source files；`lint-imports` → 11 kept, 0 broken；
- `card_check --all --strict --evidence-only` → rc=0（52 张 ✅ 卡 / 豁免卡全部合规，本卡证据随提交纳入）；
- CI 实测（见 7.6）：去重后 196 条 check 用 **2m08s**（09:37:32Z → 09:39:40Z），job 上限 30 分钟余量充足。

### 7.5 备注

- 变异：无批次（本卡不改 `src/`；`scripts/` 不在 mutmut 范围内）；
- 首轮 `ruff format .` 重排 1 个文件（换行），无逻辑变更。

### 7.6 CI 实测（提交 `dd2b1be`，run `50471655664`）

| job | 结论 | 时间（UTC） |
|---|---|---|
| `quality-gate / quality-gate` | SUCCESS | 09:37:25Z → 09:38:11Z |
| `card-evidence / card-evidence` | **SUCCESS** | 09:37:25Z → 09:39:42Z（step `Check cards (strict)` **09:37:32Z → 09:39:40Z = 2m08s**） |
| `pr-review` | SUCCESS | 09:37:26Z → 09:37:39Z |

对照：同一 step 改动前（423 条 check）在 run `50445772958` 撞 10 分钟被 cancel；
12-17 的 221 条已用 7m00s。→ **2m08s / 196 条**（≈0.65 s/条），10 分钟限制本可满足，超时上调到 30 分钟是余量。
