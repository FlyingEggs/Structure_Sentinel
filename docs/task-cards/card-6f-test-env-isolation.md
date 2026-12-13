# 卡 6f · 测试环境隔离（禁止依赖宿主环境变量）

- **状态**：✅ 已完成（2026-12-13）
- **前置**：6e（事故来源）
- **方案依据**：卡 6e §11.1 的教训「凡是读取宿主环境变量的代码，其测试必须显式隔离环境」

## 0. 问题（实证）

| 事实 | 说明 |
|---|---|
| PR #4 首跑：`quality-gate` + `card-evidence` 双红 | 本地 Windows（3.15 与 3.11 都试过）全绿 |
| 根因 | 用例 `test_missing_pr_is_usage_error` 断言「缺 `--pr` → 退出码 2」，但 **CI 恒有 `GITHUB_EVENT_PATH`**，脚本从事件载荷读到 PR 号 → 返回 0 |
| 现在的修法 | 只在那**一个**用例里 `monkeypatch.delenv(...)` |
| 为什么还不够 | 这是**点修**：下一个读 `os.environ` 的代码（凭证、CI 标记、代理）会再犯一次，而且仍然只有 CI 才发现 |

## 1. 目标 (Objective)

让「测试依赖宿主环境」在**本地就暴露**：pytest 默认清空一类"环境注入型"变量（CI 标记、GitHub 上下文、API 凭证），需要它们的用例必须显式 `monkeypatch.setenv`。

## 2. 修改范围 (In-Scope)

- [ ] 修改 `tests/conftest.py`：新增 **autouse fixture** `isolated_env`
- [ ] 新增 `tests/test_env_isolation.py`（含 1 例子进程自证）
- [ ] 修改 `docs/task-cards/README.md`（索引）

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不改** `src/**`、`scripts/**`（本卡只动测试基建）
- [ ] **不改** `.github/workflows/**`（CI 行为不变）
- [ ] **不清 `HTTP_PROXY` / `HTTPS_PROXY` / `NO_PROXY`**：`card_check` 的 check 会起 `git` 子进程，
      清代理可能让本地/CI 的网络行为变样（这一类不在"环境注入"范畴）
- [ ] **不清 `GIT_*`**（如 `GIT_DIR`）：同上，会影响 `git diff --quiet` 这类 check
- [ ] 不引入新依赖（只用 `os` / `pytest`）

## 4. 设计（唯一事实来源）

### 4.1 清理清单

| 变量 | 为什么清 |
|---|---|
| `CI` | CI 标记；测试不应因"在 CI 里"而走不同分支 |
| `GITHUB_*`（前缀匹配） | 含 `GITHUB_EVENT_PATH` / `GITHUB_REPOSITORY` / `GITHUB_TOKEN` / `GITHUB_ACTIONS` 等，PR #4 的直接肇事者 |
| `COINGLASS_API_KEY` | 真实凭证；测试必须显式注入，禁止读宿主 |
| `FRED_API_KEY` | 同上 |
| `GITLAB_CI` / `BUILDKITE` / `TRAVIS` / `CIRCLECI` / `JENKINS_URL` | 其它 CI 标记，同类风险 |

实现：`DENY_EXACT`（精确名集合）+ `DENY_PREFIXES = ("GITHUB_",)`；fixture 遍历 `os.environ`，命中即删除，并在结束后**不恢复**（用例内如需用 `monkeypatch.setenv`，它自己的 teardown 会处理）。

### 4.2 顺序与作用域

- `autouse=True`、`scope="function"`：每条用例都从"干净环境"开始；
- 用 `monkeypatch.delenv(..., raising=False)` 实现删除（复用 pytest 的还原机制，避免手写 acquire/release）；
- **只删不设**：不往环境里写任何值，也不伪造"空字符串"（空串不等于不存在，见 `pr_review_check` 的 `token is not None` 判定）。

### 4.3 子进程自证（关键）

```
父进程：设 GITHUB_EVENT_PATH=<临时文件>，跑
        pytest tests/test_env_isolation.py::test_github_event_is_cleared -q --no-cov
期望：子进程里该变量已被 fixture 清掉 → 该用例通过（退出码 0）
```

只选**那一个节点**，避免把子进程用例自身再收集一遍（递归）。

## 5. 验收标准 (Acceptance Criteria)

- [x] `CI` / `GITHUB_*` / `COINGLASS_API_KEY` / `FRED_API_KEY` 在测试内一律不存在 <!-- check: uv run pytest tests/test_env_isolation.py -q --no-cov -k denylist -->
- [x] 子进程注入 `GITHUB_EVENT_PATH` 后仍被清掉（自证接线有效） <!-- check: uv run pytest tests/test_env_isolation.py -q --no-cov -k subprocess -->
- [x] 用例可以显式设置环境（`test_cli` 的「缺 key」用例仍然有效） <!-- check: uv run pytest tests/test_cli.py -q --no-cov -k live -->
- [x] 全量测试通过（1080 例，不得因清理环境而失败） <!-- check: uv run pytest -q -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约不破 <!-- check: uv run lint-imports -->
      > 注：原先还有一条 `card_check --all --strict --evidence-only`，已删除——它会审到**本卡自己**，
      > 而此刻本卡证据尚未生成 → 必然 exit 3（与卡 6b §14 #9 同一个自证循环）；该职责由 CI 的 `card-evidence` job 承担。


## 9. 交付记录（2026-12-13）

| 项 | 结果 |
|---|---|
| 新增 | `tests/test_env_isolation.py`（9 例：1 采样覆盖 + 6 parametrize 清除 + 1 opt-in + 1 子进程自证） |
| 修改 | `tests/conftest.py`：`DENY_EXACT` / `DENY_PREFIXES` + autouse `isolated_env` |
| 关键验证 | **注入 `CI` / `GITHUB_EVENT_PATH` / `GITHUB_REPOSITORY` / `GITHUB_ACTIONS` / `COINGLASS_API_KEY` 后跑全量** → **1089 passed / exit 0**（PR #4 红掉的场景，本地复现即绿） |
| 未清理项 | `HTTP(S)_PROXY`、`GIT_*`（见 §3，避免影响 `card_check` 的 git 子进程） |
| 门禁 | `pytest` 1089 passed / 98.54%；`ruff` 0；`mypy` 145 文件 0；`lint-imports` 8 kept |


## 6. 风险与回退

| 风险 | 处理 |
|---|---|
| 清理后某些用例暴露出隐藏依赖 → 变红 | **这正是目的**：在本地暴露，而不是等 CI。若确实需要，用例内 `monkeypatch.setenv` 并写明理由 |
| 清理影响 `git` 子进程行为 | 只清 `GIT_*` 之外的变量；`GIT_*` 与代理**不在清单内** |
| 子进程自证用例变慢/递归 | 只跑单个 node id；父进程显式传最小 env |

**回退**：删除 `tests/test_env_isolation.py`，并移除 `conftest.py` 里那一个 fixture；零影响 `src/`。

## 7. 预估

**0.5–1 小时**（fixture 10 行 + 3 例测试）。

## 8. 修订记录

| # | 决策 | 原因 |
|---|---|---|
| 1 | 用 `monkeypatch.delenv` 而不是直接 `os.environ.pop` | 复用 pytest 的还原机制；符合 AGENTS「禁止手写 acquire/release」 |
| 2 | 不清代理与 `GIT_*` | `card_check` 的 check 会起 `git` 子进程，清代理可能改变网络行为，属"过度隔离" |
| 3 | 加一例子进程自证 | 只测"变量不在"无法证明 fixture 真的生效（可能是宿主本来就没有） |
| 4 | 删除「跑 `card_check --all --evidence-only`」这条验收项 | 该命令会审到本卡自身，而本卡证据此刻还没生成 → 必然 exit 3；与卡 6b §14 #9 是同一个自证循环，职责交给 CI 的 `card-evidence` |

