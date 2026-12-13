# Engineering Contract (Python)

## 1. 项目基本信息
- 技术栈：Python 3.11+
- 包管理器：uv (或 pip)
- 测试框架：pytest

## 2. 不可协商的底线（Never）
- 测试失败时，**禁止**使用 `pytest.skip()`、`@pytest.mark.xfail`（除非明确是已知的第三方库bug）、或直接删除断言来让测试“变绿”。
- **禁止**为了通过 `mypy` 类型检查，而大面积使用 `# type: ignore` 或 `Any`。如果确实需要绕过，必须在同一行添加 `# reason: ...` 说明原因。
- **禁止**提交包含 `TODO` / `FIXME` 但未关联 issue 编号的代码。
- **禁止**未经任务明确要求修改 `pyproject.toml` 中的依赖版本或 `uv.lock` / `poetry.lock`。
- **禁止**在代码中使用 `print()` 调试，应使用标准库 `logging`。
- **禁止**在同一个提交中混合“功能变更”与“格式化/重构”。
- **禁止**绕过架构分层（`structure_sentinel.api` 禁止直接导入 `structure_sentinel.models`，`import-linter` 会强制拦截）。
- **禁止**为了凑覆盖率而编写“无意义断言”的假测试。对于核心业务代码（支付、权限等），必须能够通过 `mutmut` 变异测试的考验。

## 3. 质量阈值（量化）
- 函数圈复杂度 ≤ 10；嵌套深度 ≤ 3 层（`ruff` 的 `C90` / `PL` 规则族强制）。
- **分支**覆盖率 ≥ **97%**（`pytest --cov-branch --cov-fail-under=97`，卡 6a 起）。
- **逐文件**覆盖率 ≥ **90%**（`scripts/coverage_guard.py`；allowlist 必须写理由）。
- **改动行**覆盖率 ≥ **95%**（`scripts/diff_coverage.py`；无新依赖，卡 6a 自写）。
- `ruff` 检查必须以 **0 error** 通过（含 `T20` 禁 `print`、`PGH003` 禁裸 `type: ignore`）。
- `mypy` 必须 0 issue（含 `warn_unused_ignores` / `no_implicit_optional` / `disallow_any_generics`；
  `strict_equality` 只对产品代码开启）。
- 新增模块的变异测试 `survived = 0`（等价变异体必须在卡里记录理由）。

## 4. 工作流
- 先读相关文件，再提出修改计划；计划中必须列出将要修改的文件清单。
- 功能变更只做一件事；格式化/重构单独提交。
- 每次任务完成后，必须运行下方【验证命令】中的全部命令，确保绿灯。
- 门禁全景（每条规则对应哪条命令）见 `docs/quality-gates.md`。
- 在新项目第一次提交前，提醒用户运行 uv sync 和 pre-commit install，确保本地门禁已激活。

## 5. 验证命令（原样执行，不得替换）
- Lint：`uv run ruff check .`
- 格式：`uv run ruff format --check .`
- 类型检查：`uv run mypy .`
- 分层契约：`uv run lint-imports`
- 测试（含分支覆盖 ≥97%）：`uv run pytest`
- 逐文件覆盖 ≥90%：`uv run python scripts/coverage_guard.py --coverage-json coverage.json --min 90`
  （先跑 `uv run pytest -q --cov-report=json` 产出 `coverage.json`）
- 改动行覆盖 ≥95%：`uv run python scripts/diff_coverage.py --base origin/main --coverage-json coverage.json`

## 6. 提交前自检清单
- [ ] Lint 0 error (ruff check)
- [ ] 格式检查通过 (ruff format --check)
- [ ] 类型检查通过 (mypy)
- [ ] 分层契约 0 broken (lint-imports)
- [ ] 测试全部通过 (pytest) 且分支覆盖 ≥97%
- [ ] 逐文件覆盖 ≥90%（有豁免必须写理由）
- [ ] 改动行覆盖 ≥95%（改动 >5 行可执行语句时）
- [ ] 变更范围与任务描述一致，没有触碰无关文件

> ⚠️ **云端双重 AI 审查警告**：
> PR 发起后，CodeRabbit（局部深度审查）和 Greptile（全局图谱审查）会自动介入。
> 你在本地写代码时，必须确保逻辑严密、类型清晰。若云端审查提出意见，必须逐条修复，不得忽略。
