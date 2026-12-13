# 卡 6a · 门禁内容加固（把散文规则接上机器判定）

- **状态**：✅ 已完成（2026-12-13）｜分支覆盖 98.98% / 11 条契约 / batch14 变异 58:0
- **前置**：6b（证据门禁，✅）、6e（审查闭环，✅）、6f（环境隔离，✅）、7-1（数据供电，✅）
- **业务动机**：6b 解决了「**自评结账**」（没有机器证据的卡标不了 ✅），但**门禁内容本身仍然太松**。

## 0. 实测证据（本机实测，非估计）

| 现状 | 实测值 | 问题 |
|---|---|---|
| 覆盖率门槛 | `addopts = --cov-fail-under=80`，**未开分支** | 80% 的全局阈值让「整个模块 0% 覆盖」也能过：`api/__main__.py` 现在 **0%**，全局仍 98.7% 绿 |
| 分支覆盖 | `--cov-branch` → **98.29%**（3716 语句 / 794 分支 / 27 个半分支未走） | 门禁从未看分支：卡 7-1 实测面板分支覆盖 89%，49 个变异体一次清零——分支没人走，变异体就天然存活 |
| 改动行覆盖 | 无 | 老代码 98% 掩护新代码 0% |
| `ruff` 规则 | `E,W,F,I,C90,PL` | **`T20` 未开** → `scripts/` 现有 **8 处 `print`**（`src` 是 0，纯靠自觉）；`PGH003` 未开 → 裸 `# type: ignore` 拦不住 |
| `mypy` 严格度 | 无 `warn_unused_ignores` | 过期 `type: ignore` 可无声累积；实测加严后只有 **5 处**报错 |
| 分层契约 | 8 条 | `services`（判定层）**可以** import `services.adapters/sources`；`execution` 可以 import `adapters`；`backtest` 无约束 |
| 架构扫描 | `services/*.py` + `engine/**` + `app/**` | `execution/**`、`backtest/**` 不在扫描面（实测这两个目录当前 0 命中品种名，扩面是免费收益） |
| 参数快照 | 只有 `btc`/`eth`/`nvda` 有逐字段断言 | `gold`/`rebar`/`soybean_meal` 的 JSON 覆盖值**改了不影响任何测试** |

## 1. 目标 (Objective)

把 `AGENTS.md` 里**目前靠自觉**的 4 类规则接上机器判定，且**不引入新依赖**：

1. **覆盖率三维**：分支 + 逐文件下限 + 改动行覆盖（自写脚本，不装 `diff-cover`）；
2. **契约补洞**：`services` / `execution` / `backtest` 三条新分层契约；
3. **扫描扩面**：`execution/**`、`backtest/**` 纳入架构铁律扫描；
4. **静态加严**：`ruff` 补 8 个规则族、`mypy` 补 4 个开关，现存 46 + 5 处命中**全部修掉**（不留 baseline 冻结）。

## 2. 修改范围 (In-Scope)

- `pyproject.toml`
  - `addopts`：`--cov-fail-under=80` → **`--cov-branch --cov-fail-under=97`**
  - `[tool.ruff.lint].select` 增加 **`T20, PGH003, PIE, SIM, RET, PERF, PTH, RUF`**；`ignore` 增加 **`RUF001, RUF002, RUF003`**（中文全角标点误报 1786 处，与质量无关）
  - `per-file-ignores`：`tests/**` → `ARG`（桩函数必须匹配签名）；`scripts/**` → `T201`（脚本 stdout 是产品输出）
  - `[tool.mypy]` 增加 `warn_unused_ignores`、`no_implicit_optional`、`strict_equality`、`disallow_any_generics`
  - `[[tool.mypy.overrides]]`：`tests.*` 关闭 `strict_equality`
  - `[[tool.importlinter.contracts]]` +3 条（§4.2）
- 新增 `src/structure_sentinel/models/ports.py`：`InstrumentAdapter` Protocol 从 `services/adapters/__init__.py` 迁入（**纯位移，零行为变化**），`adapters` 侧 re-export 保持兼容
- 新增 `scripts/coverage_guard.py`：逐文件覆盖率下限（读 `coverage.json`，默认 ≥90%），allowlist 只允许 `api/__main__.py` 且**必须写理由**
- 新增 `scripts/diff_coverage.py`：改动行覆盖率 ≥95%（`git diff -U0` + `coverage.json`），**无新依赖**
- `.github/workflows/quality-gate.yml`：`pytest` 改 `--cov-branch --cov-fail-under=97 --cov-report=json`，新增两步跑上面两个脚本
- `tests/test_architecture.py`：扫描面加 `execution/**`、`backtest/**` + 自检用例
- 新增 `tests/test_instrument_params_snapshot.py`：`glob data/instruments/*.json` → 逐个 `get_params()` 整体等于金标
- 新增 `tests/test_quality_gates.py`：两个新脚本的契约测试（脏数据/空改动/allowlist 缺失）
- 修复实测命中：`ruff` **46**（src 8 / tests 29 / scripts 9）、`mypy` **5**
- 新增 `docs/quality-gates.md`：一页表格说清「哪条规则 → 哪个命令 → 拦住什么」
- 更新 `AGENTS.md` / `docs/task-cards/README.md` 的覆盖率基线与 DoD

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- 不新增任何依赖（**明确否决 `diff-cover`**：自写 60~80 行即可）
- 不调整任何阈值**数值**（`thresholds.py` / `data/instruments/*.json` 业务参数一个不动）
- 不动 `src/structure_sentinel/engine/`（引擎零改动）
- 不做 `services.decision`/`services.pipeline` 的搬迁重构（它们是被批准的"组合辅助"，契约用显式模块清单绕开）
- 不追求 `mypy --strict`（只加 4 个开关）
- 不清理 `RUF001/002/003`（中文标点误报）


## 4. 设计要点

### 4.1 覆盖率三维（为什么是 97 + 90 + 95）

| 维度 | 门槛 | 理由 |
|---|---|---|
| 全局分行 + 分支 | **97%**（现 98.29%） | 留 1.3pp 余量：不因一次小改动就红，但掉下 97 一定是真退步 |
| 逐文件行覆盖 | **≥90%** | 堵死「整个模块 0% 也能过」；`api/__main__.py` 5 行进 allowlist，理由：`python -m` 入口，真实行为由 `cli.main` 的 90%+ 覆盖承担 |
| 改动行覆盖 | **≥95%** | 只算本次 PR 新增/修改的行，老代码的高覆盖不再掩护新代码 |

`scripts/diff_coverage.py` 算法（无依赖）：

1. `git diff -U0 <base>...HEAD -- '*.py'` → 解析 `@@ -a,b +c,d @@` 得到新文件改动行区间；
2. 读 `coverage.json`（`pytest --cov-report=json` 产物）每文件的 `executed_lines`；
3. 交集 ÷ 改动行数；**无可执行语句的纯注释/文档行不计入分母**；
4. 无改动 或 改动行 <5 → 直接通过（护住重命名/移动）。

### 4.2 三条新契约

```toml
# 1) 判定层不得依赖数据层/适配层 —— 组合辅助（decision/pipeline）显式豁免
source_modules = [10 个纯模块，逐个列出]
forbidden_modules = ["services.adapters", "services.sources"]

# 2) 执行层不得依赖数据层/适配层
source_modules = ["structure_sentinel.execution"]
forbidden_modules = ["services.adapters", "services.sources"]

# 3) 回测不得依赖接口层/适配层/数据层/面板渲染
source_modules = ["structure_sentinel.backtest"]
forbidden_modules = ["api", "services.adapters", "services.sources", "services.panel"]
```

> **为什么要迁 `InstrumentAdapter`**：`execution/order_translator.py` 现在 `from services.adapters import InstrumentAdapter`（**只为类型注解**）。
> 端口属于领域、不属于实现 → 放 `models/ports.py` 后执行层不再依赖适配层，契约才有意义。
> 纯位移：`Protocol` 是结构化类型，运行时零影响；`adapters.__init__` 继续 re-export 保持 import 兼容。

### 4.3 静态加严的实测成本（已逐条量过）

| 目标 | 命中 | 处理 |
|---|---|---|
| `ruff` src | **8**（`PTH105`3 `PERF203`2 `RUF009`1 `PERF401`1 `RUF046`1） | 全部修实现，不留 baseline |
| `ruff` tests | **29**（`RUF100`11 `RUF005`9 `RUF043`6 `SIM300`2 `RET501`1） | `RUF100` 是"noqa 指向未启用规则"（多为 `SLF001`）→ 删失效标记、**保留 `# reason:`**；其余按规则修 |
| `ruff` scripts | **9**（`T201`8 `PERF401`1） | `T201` 走 per-file-ignores（脚本 stdout 是产品输出并写理由），`PERF401` 修 |
| `mypy` 加严 | **5**（1 个过期 `type: ignore` + 4 个 `comparison-overlap`） | 删过期 ignore；`tests.*` 关 `strict_equality` |

### 4.4 参数快照为什么用 glob

`test_repo_json_matches_code_defaults` 只覆盖「代码默认值 == JSON 覆盖」的**存在性**，不钉住**数值**。
新测试对每个 `data/instruments/*.json` 断言 `get_params(name)` 整体等于金标 dict：
**以后加品种 JSON 而不写金标 → 直接红**（"加参数必须被人看见"）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 全局分支覆盖率 ≥97%，`--cov-branch` 已进 addopts <!-- check: uv run pytest -q -->
- [x] 逐文件覆盖率守卫可用（含 allowlist 理由校验） <!-- check: uv run pytest tests/test_quality_gates.py -q --no-cov -k coverage_guard -->
- [x] 改动行覆盖率守卫可用（无改动→通过；脏行→失败） <!-- check: uv run pytest tests/test_quality_gates.py -q --no-cov -k "parse_diff or evaluate or check_" -->
- [x] 三条新分层契约生效 <!-- check: uv run lint-imports -->
- [x] 执行层不再 import 适配层（Protocol 已迁 `models/ports.py`） <!-- check: uv run pytest tests/test_quality_gates.py -q --no-cov -k port -->
- [x] 架构扫描覆盖 `execution/` 与 `backtest/` <!-- check: uv run pytest tests/test_architecture.py -q --no-cov -->
- [x] 6 个品种 JSON 全部有整体金标 <!-- check: uv run pytest tests/test_instrument_params_snapshot.py -q --no-cov -->
- [x] `ruff` 新规则集 0 error（含 `T20` / `PGH003`） <!-- check: uv run ruff check . -->
- [x] `mypy` 加严后 0 error <!-- check: uv run mypy . -->
- [x] 全量测试通过且覆盖率达标 <!-- check: uv run pytest -q -->
- [x] `uv.lock` 未被改动（无新依赖） <!-- check: git diff --quiet -- uv.lock -->
- [x] 引擎零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ -->
- [x] 业务阈值零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/thresholds.py -->

> `pyproject.toml` **故意不锁**：本卡必须改它（门槛与规则集）。若你要更严的写法（例如只允许 `[tool.*]` 段变化），批准时说一声。

## 6. 风险与回退

| 风险 | 处理 |
|---|---|
| 97% 太紧导致正常 PR 频繁红 | 实测 98.29%，留 1.3pp；若连续因"新增文件未测"红，说明门槛在正常工作（该补测试），不放宽 |
| 逐文件 90% 太松/太紧 | allowlist 只有 `api/__main__.py`；其余最低当前 93%（`snapshot_io`），90 有 3pp 余量 |
| 改动行覆盖误杀（重命名/移动） | 纯移动不新增可执行语句 → 分母 0 → 通过；改动行 <5 不判 |
| 迁移 Protocol 影响 import | 结构化类型 + re-export；`test_architecture` 与 import-linter 双验证 |
| `ruff` 新规则与中文注释冲突 | 已排除 `RUF001/002/003` |
| CI 变慢 | 新增两步只读 json（秒级）；`--cov-branch` 开销 <5% |

**回退**：`git revert` 单个提交；新脚本与测试为纯增量，删掉不影响现有门禁。

## 7. 预估

**2–3 天**：覆盖率三维脚本+测试 1d、契约与 Protocol 位移 0.5d、扫描扩面与参数快照 0.5d、ruff/mypy 51 处修复 0.5d、文档与证据 0.5d。

## 9. 实施记录（2026-12-13）

### 9.1 落地清单

| 项 | 文件 | 结果 |
|---|---|---|
| 覆盖率门槛 | `pyproject.toml` | `--cov-branch --cov-fail-under=97`；`[tool.coverage.report]` 排除 `...` 端口占位 |
| 逐文件守卫 | `scripts/coverage_guard.py`（新增） | 61 个文件全部 ≥90%，allowlist 仅 `api/__main__.py`（含理由，测试校验理由非空） |
| 改动行守卫 | `scripts/diff_coverage.py`（新增） | 无新依赖；`git diff -U0` + `coverage.json` 求交；<5 行不判 |
| 三条契约 | `pyproject.toml`（11 条 KEPT） | 判定层（除 decision/pipeline）、执行层、回测层 |
| 端口位移 | `models/ports.py`（新增）+ `adapters/__init__.py` re-export | 执行层不再 import 适配层；`ReexportedPort is InstrumentAdapter` 有断言 |
| 扫描扩面 | `tests/test_architecture.py` | 加入 `execution/`、`backtest/`（实测 0 命中，纯收益） |
| 参数金标 | `tests/test_instrument_params_snapshot.py`（新增） | 6 个品种全覆盖；新增 JSON/新增键/改数值三种漂移都会红 |
| 门禁自测 | `tests/test_quality_gates.py`（新增 21 例） | 两个脚本 + 端口位移的契约测试 |
| 静态加严 | `pyproject.toml` | ruff 增 8 族（46 处全修，无 baseline）；mypy 增 4 开关（5 处全修） |
| 文档 | `docs/quality-gates.md`（新增）、`AGENTS.md`、卡 README | 每条规则绑命令 + 三道覆盖闸分工 |

### 9.2 实现中发现的两个真相（与卡 §0 的差异）

1. **`panel.py` / `snapshot_io.py` 在分支口径下只有 88.7% / 89.4%**（卡里按行覆盖写的 93%/89%，低估了缺口）。
   处理：**补测试而不是降阈值** —— `tests/test_panel_edges.py`（8 例，覆盖 6 条降级路径）+
   `tests/test_snapshot_io_rejects.py`（13 例，覆盖 10 条校验失败分支），
   两个文件现在都是 **100%（行 + 分支）**。
2. **`fill_price(PRICE, "NONE", ...)` 的 `# type: ignore` 是过期的**（`warn_unused_ignores` 抓到）。
   处理：删掉 ignore、保留原因注释 —— 正是这条开关要防的"忽略注释堆积"。

### 9.3 验收数据

- `uv run pytest` → **1245 passed**，分支覆盖 **98.98%**（基线 98.29% → +0.69pp）
- `uv run ruff check .` → 0 error（新规则集下，含 `T20`/`PGH003`）
- `uv run mypy .` → 0 issue（4 个严格开关开启）
- `uv run lint-imports` → **11 条契约 KEPT**（3 条新增）
- `scripts/coverage_guard.py` → 61 文件全部 ≥90%
- `scripts/diff_coverage.py` → 逻辑 + 11 例契约测试通过
- `git diff --quiet -- src/structure_sentinel/engine/` → 通过（引擎零改动）
- `git diff --quiet -- uv.lock` → 通过（**未新增依赖**）

## 8. 裁决结果（已批准）

| # | 问题 | 采纳 |
|---|---|---|
| 1 | 全局阈值 97% 还是 98%？ | **97%**（留余量，避免噪声红） |
| 2 | 逐文件下限 90% 够不够？ | **90% + 1 个 allowlist**（实施后 61 个文件全部达标，无需放宽） |
| 3 | 三处契约是否现在就加（含 Protocol 位移）？ | **加**（11 条 KEPT） |
