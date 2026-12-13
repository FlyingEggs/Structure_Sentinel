<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-6e-review-loop-gate.md --write-evidence -->
# 证据 · card-6e-review-loop-gate

- card: docs/task-cards/card-6e-review-loop-gate.md
- card_sha256: 08e3423db818ba15d8423d25d5e64a02bb05f995554e0d86ca1397ca7776acdc
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 未回应的 reviewer 线程 → 退出码 1，且输出含评论 id 与路径 | `uv run pytest tests/test_pr_review_check.py -q --no-cov -k unaddressed` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 有非 bot 回复 → 退出码 0 | `uv run pytest tests/test_pr_review_check.py -q --no-cov -k replied` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 纯指令回复（`/resolve`、`@coderabbitai ignore`）不算回应 | `uv run pytest tests/test_pr_review_check.py -q --no-cov -k command_reply_not_counted` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 已豁免（未到期）→ 退出码 0 且打印 WAIVED | `uv run pytest tests/test_pr_review_check.py -q --no-cov -k waived` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 豁免过期 → 退出码 3 | `uv run pytest tests/test_pr_review_check.py -q --no-cov -k waiver_expired` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 无 token 时 resolved 标 `UNKNOWN` 并按未处理算 | `uv run pytest tests/test_pr_review_check.py -q --no-cov -k unknown_without_token` | 0 | pass | 9ee9203ef08eee18 |
| 7 | API 失败（非 200）→ 退出码 3，不静默放行 | `uv run pytest tests/test_pr_review_check.py -q --no-cov -k api_failure` | 0 | pass | 9ee9203ef08eee18 |
| 8 | `ci.yml` 的 `pr-review` job 只在 `pull_request` 上运行 | `uv run pytest tests/test_pr_review_check.py -q --no-cov -k workflow_gate` | 0 | pass | 9ee9203ef08eee18 |
| 9 | 全量测试通过 | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0115a25e0e09111c |
| 11 | 未新增依赖 | `git diff --quiet -- pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 未回应的 reviewer 线程 → 退出码 1，且输出含评论 id 与路径
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 有非 bot 回复 → 退出码 0
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 纯指令回复（`/resolve`、`@coderabbitai ignore`）不算回应
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 已豁免（未到期）→ 退出码 0 且打印 WAIVED
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 豁免过期 → 退出码 3
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 无 token 时 resolved 标 `UNKNOWN` 并按未处理算
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. API 失败（非 200）→ 退出码 3，不静默放行
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. `ci.yml` 的 `pr-review` job 只在 `pull_request` 上运行
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 9. 全量测试通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 10. 类型检查通过
- exit: 0
- sha256: 0115a25e0e09111c12d7e0383dc7bf17d6e0773a630193687e3b7616c2a302a0
- Success: no issues found in 145 source files

### 11. 未新增依赖
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
