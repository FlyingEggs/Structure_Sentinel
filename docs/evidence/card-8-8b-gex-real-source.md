<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-8b-gex-real-source.md --write-evidence -->
# 证据 · card-8-8b-gex-real-source

- card: docs/task-cards/card-8-8b-gex-real-source.md
- card_sha256: 52f947c620b05fc7711e8073f719b8f1394fd67b870c5e7f338ab51b35768700
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 接入真实 GEX/期权链数据源（`normalize_chain` 输出 `price` / `levels[]` / `gamma_flip` / `put_call_ratio`） | `uv run pytest tests/test_sources_gex.py tests/test_sources_clients.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | `GexClient` 默认 URL 指向真源（含 UA/Referer）并补契约测试 | `uv run python -c "import pathlib,sys; t=pathlib.Path('src/structure_sentinel/services/sources/gex.py').read_text(encoding='utf-8'); sys.exit(0 if 'https://cdn.cboe.com/api/global/delayed_quotes/options' in t and 'Referer' in t and 'example.test' not in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 接入真实 GEX/期权链数据源（`normalize_chain` 输出 `price` / `levels[]` / `gamma_flip` / `put_call_ratio`）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. `GexClient` 默认 URL 指向真源（含 UA/Referer）并补契约测试
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
