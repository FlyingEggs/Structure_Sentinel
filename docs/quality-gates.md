# 质量门禁一览（卡 6a 起）

> 一句话：**每条硬规则都必须绑一个能返回非 0 的命令**，写不出命令的规则不算规则。

## 一、门禁矩阵

| # | 规则 | 命令 | 拦住什么 | 引入卡 |
|---|---|---|---|---|
| 1 | Lint（含禁 `print` / 禁裸 ignore） | `uv run ruff check .` | 死代码、未用导入、`print` 调试、裸 `# type: ignore`、圈复杂度 > 10 | 4-1、**6a** |
| 2 | 格式化 | `uv run ruff format --check .` | 风格漂移（单独提交，混进功能提交会被卡） | 4-1 |
| 3 | 类型检查（4 个严格开关） | `uv run mypy .` | 过期 `type: ignore`、隐式 Optional、裸泛型、产品代码里类型不相交的比较 | 4-1、**6a** |
| 4 | 分层契约（11 条） | `uv run lint-imports` | 引擎依赖适配层、判定层依赖数据层、执行层依赖适配层、回测依赖面板… | 4-2、4-3、6c、**6a** |
| 5 | 测试 + **分支**覆盖 ≥97% | `uv run pytest -q` | 测试挂掉；分支覆盖退步（含 `if x is None` 的另一半） | 4-1、**6a** |
| 6 | **逐文件**覆盖 ≥90% | `uv run python scripts/coverage_guard.py` | 「整个模块 0% 覆盖」被全局均值掩护（allowlist 仅 `api/__main__.py`，须写理由） | **6a** |
| 7 | **改动行**覆盖 ≥95% | `uv run python scripts/diff_coverage.py --base origin/main` | 老代码 98% 掩护新代码 0% | **6a** |
| 8 | 架构铁律（单测版） | `uv run pytest tests/test_architecture.py` | 品种名泄漏到 engine/app/execution/backtest、回测复制判定阈值 | 4-1、6c、**6a** |
| 9 | 品种参数金标 | `uv run pytest tests/test_instrument_params_snapshot.py` | 改 `data/instruments/*.json` 没人知道（新增文件/新增键/改数值三种漂移） | **6a** |
| 10 | 卡片即代码 | `uv run python scripts/card_check.py --card <卡>` | 卡片用文字结账；✅ 卡缺机读证据 | 6b、**8-18** |
| 11 | 审查闭环 | `uv run python scripts/pr_review_check.py` | 云端 review 意见未回应就想合 | 6e |
| 12 | 变异测试（按批次） | `uv run python scripts/mutmut_scope.py --run <batch>` | 测试写得"能过但抓不住 bug" | 卡 5 |
| 13 | 测试环境隔离 | `uv run pytest tests/test_env_isolation.py` | 用例偷偷依赖宿主环境变量（本地绿、CI 红） | 6f |

> 卡 8-18（`card-evidence` job 的容量口径）：CI 跑 `--all --strict` 时**同一条命令跨卡只执行一次**
> （进程内 memo，单卡 `--card` 不变），52 张 ✅ 卡 423 条 check → 196 条；job `timeout-minutes`
> 由 10 调到 30（12-17 实测 221 条已用 7m00s；10 分钟不够 → 2026-12-19 连续 5 个 run cancelled）。

## 二、三道覆盖率闸的分工（别重复，也别互相掩护）

```
pytest --cov-branch --cov-fail-under=97    ← 总量：整体不许退步
      ↓
coverage_guard.py --min 90                 ← 局部：不许有"没人管的模块"
      ↓
diff_coverage.py --min 95                  ← 增量：本次改动必须自带测试
```

- 只有**总量**：一个 5 行的新模块 0% 覆盖，全局只掉 0.1pp（历史真事：`api/__main__.py` 长期 0%）；
- 只有**逐文件**：老文件本来 100%，你往里加 20 行没测的，它还是 92%，看不出来；
- 只有**改动行**：整体重构/移动文件时噪音大 → 所以 `可执行改动行 < 5` 不判。

## 三、常见问题

**Q：覆盖率掉了但我觉得是等价分支，怎么办？**
先补测试或删掉死分支。真的无法覆盖时，唯一合法出口是 `coverage_guard.ALLOWLIST`（必须写理由 + 会被 tests 校验理由非空），**不允许**改成更低的阈值。

**Q：`diff_coverage.py` 为什么不用 `diff-cover`？**
AGENTS 明令"不新增依赖"，而它只值 60~80 行逻辑（`git diff -U0` + `coverage.json` 求交）。自写版有 10 例契约测试（`tests/test_quality_gates.py`）。

**Q：本地怎么复现 CI 的三道覆盖闸？**
```bash
uv run pytest -q --cov-report=json          # 产出 coverage.json（已 gitignore）
uv run python scripts/coverage_guard.py --coverage-json coverage.json --min 90
uv run python scripts/diff_coverage.py --base origin/main --coverage-json coverage.json
```

**Q：为什么 `RUF001/002/003` 被忽略？**
中文全角标点（`：`、`（）`）在 docstring/注释里会误报 1700+ 处，与质量无关。

**Q：为什么 `PERF203` 对两个数据源文件整文件豁免？**
重试循环必须**逐次捕获**异常（异常不能带出循环），这是刻意控制流；豁免理由写在 `pyproject.toml` 里。

## 四、新增一条门禁的标准动作

1. 规则能写成一条命令且退出码有意义；
2. 有对应的**契约测试**（门禁自己也要被测）；
3. 写进本文件 + `AGENTS.md` 的验证命令清单；
4. CI 里跑一次，确认在"故意改坏"时真的变红（不是恒绿）。
