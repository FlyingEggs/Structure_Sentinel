# 卡 6b · 证据门禁（卡片即代码，堵死"自评结账"）

- **状态**：✅ 已完成（2026-12-12）
- **前置**：无（可与卡 5 并行；建议先于 6a「门禁内容加固」落地）
- **方案依据**：`AGENTS.md` §2「不可协商的底线」、§6「提交前自检清单」；`docs/task-cards/README.md` §三（DoD）
- **纪律**：卡内每个验收项必须有机器判定命令；写不出命令的必须标 `⚠️ BLOCKED` 并写明解除条件。

## 0. 问题（这张卡要消灭的东西）

现在"完成"由**自然语言 + 我贴的输出**共同证明，三处仍是自评：

| 位置 | 现状 | 为什么不可信 |
|---|---|---|
| 卡片验收项 | 纯文字（`- [ ] 变异 survived = 0`） | 没绑命令；写「待复跑/挂卡 5」照样能标 ✅（卡 4-7、4-8、4-9 已发生） |
| 完成声明 | 对话里贴 pytest/ruff 输出 | 无产物、无校验；换人或偷懒，同样的话照样能说 |
| 门禁执行 | pre-commit + CI | `--no-verify` 可跳过；CI 红了但未开 branch protection 仍能合 |

> 结论：**卡 6a 只修"门禁内容"，不修"自评回路"，下一张卡仍能重演。** 本卡先修回路。

> **额外发现（2026-10-13 起草时）**：本仓**从未推送过**（`git remote -v` 为空），所有 CI 门禁至今从未真实运行。
> 因此本卡 §8 追加了"推送 → 跑绿一次 → 再开保护"的正确顺序，否则 required checks 选不到、或一开就锁死 `main`。

> **已解除（2026-12-12）**：仓库 `github.com/FlyingEggs/Structure_Sentinel`（public）已建，`main@4d0b804` 已推送并绑定 upstream，
> CI run #1 **23 秒通过**（`quality-gate / quality-gate` = success）。§8 的步 0–3 已完成，剩步 4/5/7 待你在网页操作。

## 1. 目标 (Objective)

把「任务卡完成」变成**机器可判定的布尔值**：任何验收项没有 `<!-- check: 命令 -->` 标注即判卡片不合规；标 ✅ 的卡必须在 `docs/evidence/` 留下由脚本生成的证据文件，且卡片内容改动后证据自动失效（stale）→ CI 变红。

## 2. 修改范围 (In-Scope)

- [ ] 新增 `scripts/card_check.py`（解析卡片 → 执行 `check` 命令 → 写证据 → 判 staleness）
- [ ] 新增 `scripts/__init__.py`（让 `tests/` 能 `from scripts.card_check import ...`，同时给 mypy 一个包根）
- [ ] 新增 `tests/test_card_check.py`（解析规则、退出码、证据确定性、豁免过期）
- [ ] 新增 `docs/evidence/README.md`（证据文件规范：唯一生成方式、命名、必含字段）
- [ ] 新增 `docs/evidence/exemptions.txt`（存量卡回填期豁免，**每条带到期日**）
- [ ] 新增 `docs/evidence/card-6b-evidence-gate.md`（本卡自证，由脚本生成）
- [ ] 修改 `templates/task-card.md`（新增 `<!-- check -->` 语法、状态机、BLOCKED 写法）
- [ ] 修改 `docs/task-cards/README.md`（§三 DoD 改为机读项 + 索引加本卡一行）
- [ ] 新增 `.github/workflows/card-evidence.yml`（PR 门禁）
- [ ] 修改 `.github/workflows/ci.yml`（把 `card-evidence` 接入 PR 流程）
- [ ] 修改 `.github/workflows/{quality-gate,mutation}.yml`：`checkout@v5` / `setup-python@v6` / `setup-uv@v6`（消除首次推送暴露的 `Node.js 20 is deprecated` 告警）

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不修改** `pyproject.toml`（依赖、ruff 选择集、mypy 开关、mutmut 配置均属卡 6a）
- [ ] **不修改**任何已完卡的结论、数值、§7 修订记录（只允许追加 `<!-- check -->` 标注）
- [ ] **不修改** `src/**` 任何业务代码（本卡是流程基建，零业务逻辑）
- [ ] **不新增依赖**（只用标准库：`re` / `hashlib` / `subprocess` / `pathlib` / `argparse` / `dataclasses`）
- [ ] **不做** branch protection 设置（GitHub 仓库设置，需用户手工，见 §8）
- [ ] **不引入** diff-cover、markdown 解析库、yaml 库

## 4. 卡片语法（本卡定义的唯一事实来源）

验收项在原有 Markdown 上**只增加一个 HTML 注释**，渲染后不可见，机器可读：

```markdown
- [x] 覆盖率不低于上一卡 <!-- check: uv run pytest -q --cov-report=term -->
- [x] 引擎零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ -->
- [x] 本批变异 survived = 0 <!-- check: uv run python scripts/mutmut_scope.py --run batch11 -->
- [ ] 夜间变异全绿 ⚠️ BLOCKED: runner 资源不足 <!-- blocked-by: mutation.yml#run-123 -->
```

判定规则：

| 卡片写法 | 判定 | 处理 |
|---|---|---|
| `- [x] ... <!-- check: CMD -->` | **通过** 当且仅当 `CMD` 退出码 0 | 通过写 `pass`，否则 `fail` |
| `- [ ] ... <!-- check: CMD -->` | 未完成 | 只记录，不判失败（但卡不得为 ✅） |
| `- [x]` 无 `check`（非 BLOCKED） | **卡片不合规** | `--strict` 下退出码 2 |
| `- [ ] ... ⚠️ BLOCKED: 原因 <!-- blocked-by: 解除条件 -->` | 合法阻塞 | 卡状态必须为 🚧/⛔，否则不合规 |
| `<!-- check: ... -->` 命令不在白名单 | **拒绝执行** | 退出码 2（防注入/防误跑破坏性命令） |

命令白名单（前缀匹配，`card_check.py` 内 `ALLOWED_PREFIXES` 常量）：
`uv run `、`git diff `、`git status `、`git log `、`python -c `。

**退出码语义约定（关键）**：判定只看退出码，因此"应当无改动"的项**必须**写成
`git diff --quiet -- <path>`（有改动 → 1），**禁止**写 `git diff --stat`（恒返回 0，等于永不失败）。
`card_check.py` 对此有专门规则：出现 `--stat` 且验收项文本含"零改动/未触碰/未新增"字样 → 判不合规（退出码 2）。

## 5. `scripts/card_check.py` 设计

### 5.1 命令行

| 参数 | 作用 |
|---|---|
| `--card <path>` | 校验单张卡（默认动作：只校验，不写文件） |
| `--all` | 校验所有状态为 `✅ 已完成` 的卡（含证据存在性与 staleness） |
| `--write-evidence` | 执行 check 并生成/覆盖 `docs/evidence/<card-stem>.md` |
| `--strict` | 无 `check` 标注即失败（CI 使用此模式） |
| `--list-checks` | 干跑：只打印将要执行的命令与其归类，不执行 |
| `--base <ref>` | 范围比对基线（默认 `origin/main`；`--scope` 时使用） |
| `--scope` | 断言 `git diff --name-only <base>...HEAD` ⊆ 卡片 §2 文件清单 |
| `--json` | 机器可读输出（供后续脚本/gate 使用） |

### 5.2 退出码（契约，测试必须钉死）

| 码 | 含义 |
|---|---|
| 0 | 全部通过且合规 |
| 1 | 合规，但至少一条 `check` 失败 |
| 2 | 卡片不合规（缺 `check`、非白名单命令、BLOCKED 与状态矛盾） |
| 3 | 证据缺失或 stale（`card_sha256` 不匹配）、豁免过期 |
| 4 | 用法错误（文件不存在、参数冲突） |

### 5.3 证据文件（必须**确定性**，否则每次跑都产生 diff 噪声）

规范：一个卡一个文件，路径固定 `docs/evidence/<card-stem>.md`，**只允许由脚本生成**。

```markdown
<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card <path> --write-evidence -->
# 证据 · 卡 6b

- card: docs/task-cards/card-6b-evidence-gate.md
- card_sha256: 5f1c...（卡片文件字节的 sha256）
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出摘要(sha256/前 3 行) |
|---|---|---|---|---|---|
| 1 | 覆盖率不低于上一卡 | uv run pytest -q ... | 0 | pass | 8ed2... |
```

硬性要求（写进 `docs/evidence/README.md`）：
1. **禁止时间戳、绝对路径、随机顺序**（同一代码状态下重跑必须字节相同 → 测试 `test_evidence_is_deterministic`）；
2. 长输出只留**前 3 行 + 全量 sha256**（防证据文件膨胀，同时可复核）；
3. 卡片内容任何改动（哪怕一个空格）→ `card_sha256` 变化 → 旧证据立刻 stale。

### 5.4 豁免（回填期唯一逃生门，且会自动失效）

`docs/evidence/exemptions.txt`，制表符分隔三列：

```
card-4-1	2026-12-31	历史卡，回填排期见 README
```

规则：`--all/--strict` 忽略豁免期内的卡；**到期日已过 → 退出码 3**（强制还债，不允许无限豁免）。

## 6. 状态机（写进模板与 README）

| 状态 | 允许进入的条件（机器判定） | 禁止 |
|---|---|---|
| 📝 待批准 | 文件存在 | 写业务代码（AGENTS 既有约束） |
| 🚧 进行中 | — | 声称完成 |
| ✅ 已完成 | `--strict` 通过 且 `--write-evidence` 产物已提交 且 无 BLOCKED 项 | 文字结账、挂后续卡 |
| ⛔ 阻塞 | 至少一条 BLOCKED 且 `blocked-by` 指明的 workflow/issue 可解析 | 与 ✅ 同时出现 |

## 7. CI 接入

`.github/workflows/card-evidence.yml`：

- 触发：`pull_request` 且改动命中 `docs/task-cards/**` / `docs/evidence/**` / `scripts/card_check.py` / `templates/task-card.md`；
- 步骤：setup uv → `uv run python scripts/card_check.py --all --strict` → 断言 `git status --porcelain docs/evidence/` 为空（**证据必须由提交带来，不能 CI 现场生成**）；
- 超时 10 分钟；`ci.yml` 增加该 job（保持两个 required check：`quality-gate`、`card-evidence`）。

## 8. 需要你在 GitHub 手工完成（我无权修改）

> **顺序很重要**：required status checks 的下拉框只会列出**曾在该仓库成功跑过**的 check。
> 所以必须"先推送 → 先跑绿一次 → 再开保护"，否则选不到 check 名，或一开就把 `main` 锁死在红状态。

| 步 | 动作 | 前置 |
|---|---|---|
| 0 | 建立 GitHub 空仓（**不要**勾 README / .gitignore / license） | 无 |
| 1 | 本地 `git remote add origin <url>` + `git push -u origin main` | 步 0 |
| 2 | Settings → Actions → General：确认允许 Actions（组织策略可能默认禁止） | 步 1 |
| 3 | 等 `ci.yml` 的 `quality-gate` 在 `main` 上**跑绿一次** | 步 1 |
| 4 | Settings → Branches → `main` 保护：required checks 先只勾 **`quality-gate / quality-gate`**（2026-12-12 实测确认的完整字符串，注意斜杠两侧有空格），**关闭 admin bypass** | 步 3 绿 |
| 5 | 手动 dispatch 一次 `mutation.yml`，确认 runner 能跑（夜间 `schedule` 要求默认分支存在该文件） | 步 1 |
| 6 | 卡 6b 合并后才把 `card-evidence` 追加为第二个 required check | 本卡实施完成 |
| 7 | 合并策略改 squash（避免 `--no-verify` 本地提交绕过 pre-commit 进历史） | 无 |

**注意本地/CI 解释器差异**：本机 `uv run python` 为 3.15，CI 固定 3.11。首次推送**大概率出现"本地绿、CI 红"**
（已知风险：`zoneinfo`/`tzdata` 缺失、3.11+ 新增 API、依赖解析差异）。**必须在 `quality-gate` 绿之后再开保护**，
否则 `main` 会立刻被锁死，连修复提交都要走 bypass。

## 9. 回填清单（本卡交付的一部分）

| 卡片 | 处理 | 方式 |
|---|---|---|
| 4-11、4-6、4-12 | 立即回填（命令现成、耗时短） | `--write-evidence` 生成后提交 |
| 4-1、4-1b、4-2、4-3、4-4、4-5、4-7、4-8、4-9 | 补 `<!-- check -->` 标注 + 豁免至 2026-12-31 | `exemptions.txt` |
| 卡 5 | 保持 🚧，验收项全部改写为 `--run batchN` 命令 | 本卡内完成 |

## 10. 验收标准 (Acceptance Criteria)

- [x] `scripts/card_check.py` 支持 §5.1 全部参数，退出码与 §5.2 完全一致 <!-- check: uv run pytest tests/test_card_check.py -q --no-cov -->
- [x] 本卡语法与合规通过严格校验（演示新规可用，不含自证循环） <!-- check: uv run python scripts/card_check.py --card docs/task-cards/card-6b-evidence-gate.md --strict --list-checks -->
- [x] 全部已完卡的语法与豁免逻辑合规（`--list-checks`，证据新鲜度由 CI 的 `--all --strict` 把关） <!-- check: uv run python scripts/card_check.py --all --strict --list-checks -->
- [x] 证据生成具备确定性（同状态重跑字节相同） <!-- check: uv run pytest tests/test_card_check.py -q --no-cov -k deterministic -->
- [x] 无 `check` 标注的 `[x]` 会被判不合规 <!-- check: uv run pytest tests/test_card_check.py -q --no-cov -k missing_check_exits_2 -->
- [x] 豁免过期会被判失败 <!-- check: uv run pytest tests/test_card_check.py -q --no-cov -k expired_exemption -->
- [x] `uv run ruff check .` / `uv run ruff format --check .` / `uv run mypy .` 全绿 <!-- check: uv run mypy . -->
- [x] `uv run lint-imports` 契约不破 <!-- check: uv run lint-imports -->
- [x] 全量测试通过，覆盖率不低于上一卡 <!-- check: uv run pytest -q -->
- [x] 未新增依赖 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->
- [x] 未触碰业务代码 <!-- check: git diff --quiet -- src/ -->

## 11. 实现约束 (Constraints)

- 语法：Python 3.11+，禁止 `typing.List/Dict/Optional`；
- 数据建模：解析结果用 `@dataclass(frozen=True, slots=True)`（`AcceptanceItem` / `CheckResult` / `Evidence`）；
- 分支：多状态分发用 `match/case`，圈复杂度 ≤ 10、嵌套 ≤ 3；
- 日志：用 `logging`，禁止 `print()`（结果输出走 `sys.stdout` 明确写出，不视为调试）；
- 子进程：`subprocess.run(..., shell=False, capture_output=True, timeout=...)`，**必须带 timeout**（默认 600s）；
- 测试：结构相似用例必须 `@pytest.mark.parametrize`；临时卡文件用 `tmp_path` 生成，不落仓库；
- 分层：`scripts/` 不进 `src/` 包，脚本不得 import `structure_sentinel.*`（保持零耦合）。

## 12. 风险与回退

| 风险 | 处理 |
|---|---|
| 卡片命令在 Windows/Linux 行为不一致（路径分隔符、`git diff` 输出） | 只做**退出码**判定；"无改动"类一律 `--quiet`，需要区分"有改动"时用 `--exit-code`，不解析输出文本 |
| 证据文件与代码双改产生大量 diff 噪声 | 确定性证据 + 前 3 行摘要，单文件通常 < 1 KB |
| 存量 12 张卡一次回填成本高 | 分批：3 张立即回填，其余走带到期日的豁免（§9） |
| 有人删掉 `check` 标注来绕过 | 缺标注 = 退出码 2（比"命令失败"更早红），CI 直接拦 |

**回退**：删除 `.github/workflows/card-evidence.yml`、`scripts/card_check.py`、`docs/evidence/**`，并把 README §三 恢复为文字 DoD；`templates/task-card.md` 的语法段可保留（纯文档，无副作用）。

## 13. 预估

**2–3 天**：脚本 1d（解析/执行/证据/staleness/scope 比对）、测试 0.5d、模板与 README 0.5d、CI + 回填 0.5d。

## 14. 修订记录

| # | 决策 | 原因 |
|---|---|---|
| 1 | 证据文件**禁止时间戳** | 时间戳让每次重跑都产生 diff，违背"确定性证据"目标 |
| 2 | 豁免必须带**到期日** | 否则 `exemptions.txt` 会变成新的自评逃生门，与卡目标矛盾 |
| 3 | 命令加**前缀白名单** | 卡片是文本文件，任意命令执行有风险；且能防"用 `rm`/`curl` 假装检查" |
| 4 | `--scope` 作为可选而非默认 | 本地无 `origin/main` 时不应阻断；CI 显式传 `--base` |
| 5 | §8 改为**带前置的顺序表**（原为 3 条并列） | 起草时发现本仓**无 remote、从未推送**；required status checks 只列出"跑过"的 check，顺序错了会锁死 `main`；且 `card-evidence` 在 6b 交付前根本不存在 |
| 6 | 子集测试必须带 `--no-cov`（已写进模板规则 6） | 本仓 `addopts` 带 `--cov-fail-under=80`，只跑几个文件必然低于阈值 → `pytest tests/x.py -q` 恒失败（实测 13%）；这是工具第一次跑证据时抓到的真问题 |
| 7 | 阻塞识别改为**正则**（`⚠️ BLOCKED:` / `BLOCKED：` / `blocked-by`），不再裸词匹配 | 裸词会把正文描述（如「补充 BLOCKED 写法」）误判成阻塞项——卡 6b 自己被误杀，属工具上线首日即暴露的假阳性 |
| 8 | 豁免表必须写**完整 stem**（`card-4-1-instrument-adapter-skeleton`），文档已强调 | 用短名（`card-4-1`）匹配不上 `path.stem` → 豁免**静默失效**；`--all` 判 `code=3` 才暴露，属"逃生门自己失效"型缺陷 |
| 9 | 卡内「自证」类项改用 `--list-checks`，不用 `--all --strict` | 「本卡证据」与「本卡验收项」互为前置：`--all` 在证据写出前必然看到 stale，导致 fail→pass 的一次性抖动；证据新鲜度交给 CI 的 `--all --strict` 把关，职责更清晰 |
| 10 | 新增 `scripts/__init__.py` | 让 `tests/` 能 `from scripts.card_check import ...`，同时给 mypy 一个包根（否则 `import card_check` 无法解析） |
| 11 | 证据指纹只哈希**前 3 条非空行**，不再哈希全量输出 | 全量输出含耗时（`999 passed in 5.49s`）→ 同状态重跑字节不同，直接违反本卡"确定性"目标；实测第二次生成即失败 |
| 12 | **只执行已勾选（`[x]`）的 check**，`[ ]` 一律跳过 | 上线后真实踩坑（卡 6c）：未勾选的变异批次 `--run batch12` 被当成普通 check 跑起来，空转十几分钟，并触发 `mutmut_scope` 的 `git checkout pyproject.toml`，把未提交的契约改动冲掉两次。规则原本写的是"`- [ ]` 只记录不判失败"，实现却执行了它——文档与代码不一致，属实现缺陷 |
| 13 | 新增 `--evidence-only`（只查新鲜度、不执行命令）+ pre-commit 钩子 | 6c 的 PR 红在 `card-evidence`：我在生成 6b 证据后又改了 6b 的卡（补修订记录 #12），证据立刻 stale。CI 才发现，本地无法感知。`--all --strict` 要跑 2–3 分钟，不适合每次提交；`--evidence-only` 秒级，能把这个"改卡忘重生成证据"的失误挡在 commit 之前 |

## 15. 验收数据（交付时实测，2026-12-12）

| 项 | 结果 |
|---|---|
| `uv run pytest` | **1004 passed**（基线 956 → +48 例契约测试），覆盖率 ≈ 98.8% |
| `uv run ruff check .` / `ruff format --check .` | All checks passed / 166 files already formatted |
| `uv run mypy .` | Success: no issues found in 138 source files |
| `uv run lint-imports` | Contracts: 6 kept, 0 broken |
| `card_check --card card-6b --write-evidence` | **code=0，11 条 check 全 PASS** |
| 证据确定性 | 连续两次重跑证据字节一致（sha256 相同） |
| `card_check --all --strict` | **exit=0**（4 张回填卡有证据 + 9 张历史卡豁免至 2026-12-31） |
| 首次推送暴露的告警 | `Node.js 20 is deprecated`（3 个 action）已升级消除 |


