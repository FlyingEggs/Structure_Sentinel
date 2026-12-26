# 卡 9-58 · 存量卡 check 口径回填（`len(a())==18` / 依赖行 / 无 key 退出码）→ 让 `card-check` 重新变绿

- **状态**：✅ 已完成（2026-12-26 实现 + 证据；用户「批准：按卡 9-58 修 29 张旧卡的断言 + 重写证据（不动业务代码），提交后再推送」；
  读数见 §7.2）
- **前置**：8-1（注册表 18 个的起点）、9-36 阶段 A / 9-50 / 9-56 / 9-57（扩池：**18 → 91**）、
  9-54 D1=B（加 `websockets`）、9-26/9-30（`data/packets` 进 `.gitignore`）
- **预估**：0.5d（29 张卡改断言 + 重写证据；无业务改动）

## 0. 背景（CI 为什么红）

PR run `51870136395`（2026-12-26，分支 `card/9-30-market-packet`）：

| job | 结论 |
|---|---|
| `pr-review` | ✅ |
| `quality-gate`（ruff / format / mypy / import-linter / pytest + 覆盖守卫） | ✅ |
| `card-evidence`（`card_check --all --strict`） | ❌ **失败** |

`card-evidence` 日志（85 张 ✅ 卡）：**29 张红、卡 9-55 自己 `code=0 checks=18 problems=0`（18/18 绿）**。
红的三类**全是把当时的事实写死在机读断言里**，与实现无关：

1. **`assert len(available_instruments()) == 18`（28 张卡，28 处）**
   —— 注册表在 9-36 阶段 A / 9-50 / 9-56 / 9-57 已按用户要求扩到 **91**（18 加密 + 2 金银 + 1 原油 + 20 商品 + 50 美股）⇒ `==18` 必然失败；
2. **`card-8-7`：`assert 'dependencies = ["httpx>=0.27"]' in pyproject.toml`**
   —— 9-54（D1=B）加了 `websockets>=16.1.1`，`dependencies` 变成多行 ⇒ 字符串整行匹配必然失败；
3. **`card-9-31`：无 `DEEPSEEK_API_KEY` 的 CLI 断言**
   —— `scripts/ai_report.py::main` **先** `_load_packets(args.packets_dir)`（缺目录 → exit 2 + packets 错误）**后**查 key；
   CI 干净检出**没有 `data/packets`**（9-26/9-30 起 gitignore）⇒ stderr 里没有变量名 ⇒ 失败（本机有 `data/packets` 所以一直没暴露）。

> `quality-gate` 55 秒全绿 ⇒ 代码、测试、覆盖率（含本卡 9-55 的 35 个新用例）都没问题。

## 1. 目标

1. 28 张卡的注册表断言改成**不腐的口径「只增不减」**：`assert len(a()) >= 18, a()`（8-1 保留 `need <= names` 子集断言 ⇒ `need <= names and len(a()) >= 18`）；
   验收文案同步（「注册表仍 18 / 未扩容」→「注册表只增不减（≥18；9-36/9-50 扩池后 91）」）；
2. `card-8-7` 的依赖断言改成「httpx 仍在 + websockets 已入（9-54）+ `services.anchor` 在分层契约里」；
3. `card-9-31` 的无 key 断言改成跑**已存在的单测** `uv run pytest tests/test_ai_report.py -q --no-cov -k missing_key_exits_2`
   （`test_main_missing_key_exits_2` + `test_focus_mode_missing_key_exits_2` 已钉住「退出码 2 + 提示变量名」，离线稳定、不依赖本地 `data/packets`）；
4. 重写上述 29 张卡的 `docs/evidence/*.md`（`uv run python scripts/card_check.py --card <file> --write-evidence`）；
5. 让 `uv run python scripts/card_check.py --all --strict` **退出码 0**（干净检出也能绿）。

## 2. 修改范围 (In-Scope)

- [ ] 28 张卡（清单见 §7.1）的 §5 注册表断言：命令 + 文案（**只改这几行**）
- [ ] `docs/task-cards/card-8-7-fuel-interpretation-anchor-spiral.md`：依赖断言一行
- [ ] `docs/task-cards/card-9-31-ai-narrative.md`：无 key 断言一行（改走单测）
- [ ] 29 个 `docs/evidence/card-*.md` 重新生成（`--write-evidence`，本机 Windows 与既有证据同源）
- [ ] 本卡 + `docs/task-cards/README.md` 索引 + 本卡证据

## 3. 非任务范围 — 绝对不要碰

- [ ] **不改任何业务代码 / 测试 / 数据 / 依赖**：`src/**`、`scripts/**`、`tests/**`、`pyproject.toml`、`uv.lock` 零改动
- [ ] **不动 `docs/evidence/exemptions.txt`**（豁免是「还没回填」的延期通道，不用于「断言腐坏」）
- [ ] **不回退注册表**（91 个品种是 9-36/9-50 的既定结果）、不改 `card_check.py` 语义（仍只看退出码）
- [ ] 不改各卡的 §0–§4 正文与 §7 历史读数（历史事实保留；只改机读断言与那一句验收文案）

## 4. 裁决（待批准时确认）

- **D1｜只改机读断言 + 对应文案**：历史「当时 18 个」的事实留在正文/§7，机读断言换成不腐口径；
- **D2｜不用豁免兜底**：`exemptions.txt` 保持零改动（否则红灯被永久掩盖）；
- **D3｜证据必须重写**：卡片改一个字符 → `card_sha256` 变 → 证据必须由脚本重新生成（不手改证据）；
- **D4｜9-31 改走单测**：CLI 子进程断言依赖本地 `data/packets`（CI 干净检出必红），单测已同口径钉死；
- **D5｜一次提交**：纯文档 + 证据，回退 = `git revert`。

## 5. 验收标准 (Acceptance Criteria)

- [x] 28 张卡的注册表断言全部不再写死 `==18`（本卡正文引用除外） <!-- check: uv run python -c "import pathlib,sys; bad=[p.name for p in pathlib.Path('docs/task-cards').glob('card-*.md') if not p.name.startswith('card-9-58') and 'len(a())==18' in p.read_text(encoding='utf-8')]; sys.exit(1 if bad else 0)" -->
- [x] 注册表新断言可跑（只增不减 ≥18，现为 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] `card-8-7` 依赖断言可跑（httpx 仍在 + websockets 已入） <!-- check: uv run python -c "import pathlib; t=pathlib.Path('pyproject.toml').read_text(encoding='utf-8'); assert 'httpx>=0.27' in t and 'websockets>=16.1.1' in t and 'structure_sentinel.services.anchor' in t" -->
- [x] `card-9-31` 无 key 断言可跑（2 例） <!-- check: uv run pytest tests/test_ai_report.py -q --no-cov -k missing_key_exits_2 -->
- [x] 业务代码 / 测试 / 依赖零改动 <!-- check: git diff --quiet -- src/ scripts/ tests/ pyproject.toml uv.lock -->
- [x] 豁免表零改动 <!-- check: git diff --quiet -- docs/evidence/exemptions.txt -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

> **为什么没有「`card_check --all --strict` 全绿」这条机读项**：它要读**本卡自己的证据**，写证据的过程中必然 stale（自引用，exit 3）；
> 该口径由 CI `card-evidence` job 在全量证据齐备后复验，本地读数见 §7.2。

## 6. 回退方案

单次 `git revert`（只动 `docs/task-cards/`、`docs/evidence/`、`docs/task-cards/README.md`）。

## 7. 读数（实现期回填）

### 7.1 需要回填的 28 张卡（注册表断言）

`card-8-1`（子集 + ≥18）、`card-8-2`、`card-8-3`、`card-8-4`、`card-8-5`、`card-8-6`、`card-8-7`、`card-8-8`、`card-8-9`、
`card-8-10`、`card-8-11`、`card-8-12`、`card-8-13`、`card-8-14`、`card-8-15`、`card-8-15b`、`card-8-16`、`card-8-17`、
`card-8-18`、`card-8-19`、`card-9-6`、`card-9-7`、`card-9-8`、`card-9-9`、`card-9-10`、`card-9-11`、`card-9-12`、`card-9-13`
（合计 **28 张 / 28 处** `len(a())==18`）。

另两张：`card-8-7`（+ 依赖行断言）、`card-9-31`（无 key 断言）⇒ 共 **29 张红卡**。

### 7.2 实现期读数（2026-12-26 本机）

- **改动面**：29 张旧卡的 §5 断言（`git diff --stat`：**29 files changed, 30 insertions(+), 30 deletions(-)**，每张只动 1–2 行）；
  - 28 张：`assert len(a())==18, a()` → `assert len(a())>=18, a()`（`card-8-1` 为 `need <= names and len(a())>=18`），
    验收文案「注册表仍 18 / 未扩容（仍 18 个）/ 共 18 个」→「**注册表只增不减（≥18；9-36/9-50 扩池后 91）**」；
  - `card-8-7`：`'dependencies = ["httpx>=0.27"]' in t` → `'httpx>=0.27' in t and 'websockets>=16.1.1' in t`（记录 9-54 已加依赖）；
  - `card-9-31`：CLI 子进程断言 → `uv run pytest tests/test_ai_report.py -q --no-cov -k missing_key_exits_2`（2 例，离线稳定）；
- **证据重写**：`card_check --all --strict --write-evidence` 跑完 85 张 ✅ 卡 → 83 个证据文件被重写 →
  **保留 29 个目标卡的证据（全部 `result: pass`）**，其余 54 个 `git checkout --` 逐字节还原（零 churn）；
- **本地复验**：`card_check --all --strict --evidence-only` → 85 张 `code=0 checks=0 problems=0`（9 张 4-x 豁免 SKIP）；
  改动前本地红卡 **29 张** → 改动后 **0 张**；批量执行（`--all --strict --write-evidence`）时 29 张卡的替换断言逐条 `PASS`；
- **机读项的两处实现期调整**（见 §8）：① 第一条断言排除本卡自身（本卡正文引用了 `len(a())==18` 字样）；
  ② 「`--all --strict` 全绿」不写成机读项 —— 它要读本卡自己的证据，写证据过程必然 stale（自引用 exit 3），
  改为 3 条不依赖自身证据的窄断言（注册表 ≥18 / `card-8-7` 依赖 / `card-9-31` 两例），全量口径交 CI `card-evidence` 复验；
- **CI 预期**：`card-evidence` 的 `card_check --all --strict` 在 Linux 干净检出上，29 张卡的替换断言全部不依赖本地文件
  （`>=18`：91 ✓ / `httpx + websockets` ✓ / `-k missing_key_exits_2`：2 passed ✓）；
- **零改动**：`src/**`、`scripts/**`、`tests/**`、`pyproject.toml`、`uv.lock`、`docs/evidence/exemptions.txt`；
- **注（Windows 本机现象，与 CI 无关）**：`--write-evidence` 批量跑完打印汇总时，GBK 控制台编不出 `✅` 报 `UnicodeEncodeError`
  （`PYTHONIOENCODING=utf-8` 即正常）；`card-6b` 的自引用 check（`card_check --all --strict --list-checks`）在 Windows GBK 下同样因此失败，
  Linux CI 上为 exit 0 —— 本卡的证据保留 6b 原证据（其卡片未改动、证据新鲜）。

## 8. 修订记录

- 2026-12-26 立项（CI run `51870136395` `card-evidence` 红灯）：归因为三类写死断言 + 1 处环境依赖；开卡待批准。
- 2026-12-26 实现（用户批准）：29 张卡断言改写 + 29 个证据重写（另 54 个逐字节还原）；本地 `--all --strict --evidence-only` 85 张全绿；
  **实现期一处调整**：`card-9-31` 的无 key 断言改跑已存在的单测 `-k missing_key_exits_2`（而非另建 CLI 临时 packets 目录），与 D4 一致且离线稳定。
- 2026-12-26 实现期修订（机读项）：① §5 第一条断言排除本卡自身（本卡正文引用了 `len(a())==18` 字样，否则自引用失败）；
  ② 撤掉「`card_check --all --strict --evidence-only` 全绿」这条机读项 —— 它要读本卡自己的证据，写证据时必然 stale（exit 3），
  换成 3 条不依赖自身证据的窄断言（注册表 ≥18 / `card-8-7` 依赖 / `card-9-31` 两例）；全量口径由 CI `card-evidence` job 复验（§7.2 有本地读数）。
