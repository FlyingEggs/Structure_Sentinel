# 卡 8-3 · 现货 Top-N 扫描的每小时轮询（已收盘 K 线 + 变化告警 + 状态落盘）

- **状态**：✅ 已完成（2026-12-18）｜`--loop-hours`/`--max-rounds`/`--state` + 丢弃未收盘 K 线（修 8-2 L6 残缺 bar 缺陷）；真实单轮 Top-20：**9 TRADE**（8-2 同口径 0 TRADE）；循环 2 轮 `changed=5 → 0`
- **前置**：8-2（`scripts/scan_spot_market.py` 单次快照）、8-1（`spot_params`）
- **预估**：0.5–1d（1 个脚本扩展 + 1 组单测 + 1 份读数/定时说明；**`src/` 零改动**）

## 0. 问题（实测现状）

- 8-2 只扫「当前一根」：首次 20/20 里 14 个是 `WAIT_CONFIRMATION`（`L6_NOT_CONFIRMED`）。
  单时点快照回答不了用户真正想知道的事：**什么时候变成 `TRADE`**。
- 用户要「有能做的」⇒ 需要**每小时轮询**：盯住 `WAIT_CONFIRMATION` 的币，一旦收盘 K 线出现放量确认就立刻看见。
- **读代码发现的 8-2 隐藏缺陷（本卡必须一起修）**：
  - `_bars` 用 `end_ms = now` 取 klines，Binance 返回的**最后一根是还在形成的 K 线**
    （08:14 UTC 取到的是 08:00–08:14 的残缺 bar，只有约 23% 的时长）；
  - `engine/layers/confirmation.py` 的 L6 直接看 `window[-1].volume` 对基线均量 × 1.5 ⇒
    **在残缺 bar 上量能永远不够**，而且结果随分钟漂移。
  - ⇒ 不修它，轮询一小时看到的还是同一根残缺 bar，`WAIT → TRADE` 几乎不会发生。
- **不承诺「放量必 TRADE」**：L6 过了后面还有 L7/L8（`L8_REWARD_RISK_BELOW_MIN`）与 L9/L10，
  轮询只是把「此刻能不能做」的变化暴露出来。
- 仍然缺资金面/宏观/真清算热图（`funding=n/a`、`macro=n/a`、`fuel=volume_profile(proxy)`），
  且 7-x 默认阈值在 BTC 1h 回测是 **FAIL（PF 1.17）** ⇒ 轮询结果只是**待观察池的监控**，**不是已验证优势，不下单**。

## 1. 目标 (Objective)

一条命令把 8-2 的快照扫描变成**每小时轮询**：每轮只用**已收盘** K 线判定 → 打出本轮的 Top-N 行 →
标出**相对上一轮的变化**（`WAIT_CONFIRMATION → TRADE` 用 `# ALERT` 置顶）→ 可选把上轮决策落盘，
支持「进程内循环（`--loop-hours`）」与「外部定时每次单次跑 + `--state` 记忆」两种用法；
仍然**零 API key、不改注册表、不下单**。

## 2. 修改范围 (In-Scope)

- 修改 `scripts/scan_spot_market.py`：
  - `--loop-hours FLOAT`（默认 `0` = 单次，**保持 8-2 行为**）；`>0` 循环；`--max-rounds N`（默认 `0` = 无限，便于冒烟/测试）；
  - **丢弃未收盘 K 线**：最后一根若 `open_time + interval_ms > now_ms` 就丢掉；`--bars` 语义变成「N 根**已收盘** K 线」；
  - `--state PATH`（可选）：跨进程记忆上轮 `symbol → decision`，原子写（tmp + replace）；不传时只在进程内比较；
  - 输出：每轮头部 `# round=k at=<ISO8601Z>`；行新增 `change`（`-`/`NEW`/`TO_TRADE`/`TO_WAIT_CONFIRMATION`/`TO_NO_TRADE`/`TO_ERROR`）；
    `TO_TRADE` 额外打印 `# ALERT: <symbol> <prev> -> TRADE ...`；汇总行加 `round=`/`changed=`；
  - 循环模式单轮失败记 stderr 并继续；单次模式错误仍 exit 2（8-2 行为）；全部轮都失败才 exit 2；
  - argparse 校验：`--loop-hours < 0`、`--max-rounds < 0`、循环 + `--json` 互斥、坏 `--state` 文件 → exit 2。
- 修改 `tests/test_scan_spot_market.py`（保留既有 10 条且**不改断言**；新增收盘/循环/状态/告警/校验用例）
- 新增 `docs/reports/card-8-3-scan-loop.md`（真实读数 + 离线演示的 `ALERT` 样例 + 两种定时跑法命令 + 「待观察池」声明）
- 修改 `.gitignore`：忽略建议的状态文件 `data/scan_watch.json`
- 修改 `docs/task-cards/README.md`：加 8-3 行
- 新增 `docs/evidence/card-8-3-spot-scan-loop.md`（`card_check.py --write-evidence` 生成）

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不动 `src/structure_sentinel/**`**（引擎 / L6 / `Thresholds` / 适配器 / `state_store` 全零改动）；
      **不修 L6 的口径本身**（放量倍数是否够严是策略问题，另卡）
- [ ] 不接 fapi（永续）/ Coinglass / FRED；**零 API key**
- [ ] 不写 `data/instruments/*.json`、不动 `_REGISTRY`（仍 18 个）；不写 `data/state/`
      （该目录 README 限定只给 `state_store.py` / `trade_log.py`）
- [ ] 不自动下单、不碰 `execution/` / `PaperTrader` / `LiveTrader`
- [ ] 不改 8-2 已归档报告 `docs/reports/card-8-2-scan-top20.md`；不新增依赖；**不引入调度库/线程**
- [ ] 不在代码或报告里给出买卖建议；不把轮询结果标 PASS/FAIL

## 4. 裁决 (Constraints)

- **D1｜循环形态**：`--loop-hours`（小时，可小数）+ `--max-rounds`（`0` = 无限）。
  默认 `--loop-hours 0` = 只跑一轮 = 8-2 行为。轮间 `sleep(loop_hours * 3600)`（不扣本轮耗时：
  形成中的 bar 已丢弃，几秒漂移不影响判定是否正确）；`sleep` 仍可注入（测试替身）。
  `--max-rounds` 只在循环模式下生效。
- **D2｜只判已收盘 K 线**：`_bars(pair, transport, interval, count, now_ms)` 过滤掉
  `open_time + INTERVAL_MS[interval] > now_ms` 的最后一根；多取 `BUFFER_BARS + 1` 根余量。
  已收盘不足 `count` 根 → `SnapshotValidationError`（该 symbol 记 `ERROR`，不拿残缺样本硬跑）。
  这是对 8-2 的**缺陷修正**（8-2 §7.2 的「14 个 L6 未确认」本来就是残缺 bar 上判的）。
- **D3｜变化与告警**：比较键 =「上一轮的 `symbol → decision`」：
  - 上轮没有该 symbol → `NEW`；上轮 == 本轮 → `-`；
  - 本轮 `TRADE` 且上轮 != `TRADE` → `TO_TRADE`，并打印
    `# ALERT: <symbol> <prev> -> TRADE direction=<D> odds=<o> rr=<r>`；
  - 其余 → `TO_<本轮 decision>`（`TO_WAIT_CONFIRMATION` / `TO_NO_TRADE` / `TO_ERROR`）。
  `ERROR` 行如实记入状态；只有 `TO_TRADE` 触发 `# ALERT`。
- **D4｜状态文件**：`--state PATH`（可选）；格式
  `{"version": 1, "round": k, "as_of": "<ISO8601Z>", "decisions": {"BTCUSDT": "WAIT_CONFIRMATION", ...}}`；
  不存在 = 空态；结构不对/坏 JSON → **启动即 exit 2**（不静默当空态，免得把「丢记忆」当「没变化」）；
  原子写照 `services/state_store.py`（`tmp` + `Path.replace`）；`round` 跨进程递增。
  不传 `--state` 时只在进程内存里比较（进程内循环足够）。文档建议路径 `data/scan_watch.json`（已加 `.gitignore`）。
- **D5｜输出兼容**：单次模式每行保留 8-2 全部字段（`decision=/mcap=/reason=/odds=/rr=/fuel=/funding=/macro=`）
  并**只多一个** `change=-`；`--json` 仍是行数组（字段为 8-2 超集）。循环模式 + `--json` **直接拒绝**（exit 2）：
  JSON 数组拼多轮不是合法 JSON，定时场景请用「单次 `--json`」，跨轮比较用 `--state`。
- **D6｜诚实标注**：每轮都打 `# 注意：结构快照，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）`
  与 `funding=n/a / macro=n/a / fuel=volume_profile(proxy)`；报告开头固定写「待观察池」。
- **D7｜定时跑法（写进报告，不写代码）**：
  进程内 `uv run python scripts/scan_spot_market.py --loop-hours 1 --state data/scan_watch.json --top 20`；
  外部定时（Windows 任务计划程序计划任务 / Linux cron `5 * * * *`）跑单次
  `uv run python scripts/scan_spot_market.py --max-rounds 1 --state data/scan_watch.json --top 20`，
  靠 `--state` 做跨轮比较。
- **D8｜每轮重新选榜**：每轮都重取 CoinLore 市值榜 + Binance `exchangeInfo`（每小时 +2 次元数据请求），
  保证「Top-N 是那个时刻的市值榜」；新进榜的 symbol 记 `change=NEW`。

## 5. 验收标准 (Acceptance Criteria)

- [x] 未收盘 K 线被丢弃：注入时钟下，正在形成的最后一根不参与判定（取到的是上一根已收盘 bar） <!-- check: uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "forming or closed" -->
- [x] 循环模式：按 `--loop-hours` 轮询、`--max-rounds` 收敛、轮间 `sleep` 由替身记录、每轮有 `round=` 头 <!-- check: uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "loop" -->
- [x] 状态记忆与告警：`WAIT_CONFIRMATION → TRADE` 标 `change=TO_TRADE` 并出 `# ALERT`；重复/新进/不变分别标 `-`/`NEW` <!-- check: uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "state or transition or alert" -->
- [x] 循环模式单轮失败不中断；全部轮失败才 exit 2；单次模式错误仍 exit 2 <!-- check: uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "round_error or all_failed or single_error" -->
- [x] 参数校验：`--loop-hours<0`、`--max-rounds<0`、循环 + `--json` 互斥、坏状态文件 → exit 2 <!-- check: uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "reject or invalid or mutex" -->
- [x] 8-2 既有 10 条用例**不改断言**仍全过（单次输出是超集） <!-- check: uv run pytest tests/test_scan_spot_market.py -q --no-cov -->
- [x] `src/` 与依赖零改动 <!-- check: git diff --quiet -- src/ pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] `.gitignore` 已忽略建议状态文件 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); sys.exit(0 if 'data/scan_watch.json' in t else 1)" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 读数归档（含 `round=` / `change=` / `待观察池` / 两种定时命令 / `L6` 修复说明） <!-- check: uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-8-3-scan-loop.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('round=','change=','待观察池','--loop-hours','--state','L6')) else 1)" -->
- [ ] 变异：不新增 mutmut batch（脚本不在 mutmut 范围；`src/` 零改动）

## 6. 回退方案

`git checkout -- scripts/scan_spot_market.py tests/test_scan_spot_market.py .gitignore docs/task-cards/README.md`，
删除 `docs/reports/card-8-3-scan-loop.md` 与 `docs/evidence/card-8-3-spot-scan-loop.md`、删 `data/scan_watch.json`；
8-2 的单次扫描能力不受影响。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- 修改 `scripts/scan_spot_market.py`：
  - `--loop-hours`（默认 0 = 单次）/`--max-rounds`（0 = 无限）/`--state PATH`；`main(..., clock=, sleep=)` 可注入；
  - `_bars` 丢弃 `open_time + interval_ms > now` 的最后一根（D2），窗口多取 `BUFFER_BARS + 1` 根；已收盘不足即 `SnapshotValidationError`；
  - 行新增 `change`（`-`/`NEW`/`TO_TRADE`/`TO_<decision>`）+ `TO_TRADE` 打 `# ALERT`；每轮头 `# round=k at=<ISO8601Z>`，汇总行加 `round=`/`changed=`；
  - 状态文件 `{version, round, as_of, decisions}` 原子写（`tmp` + `replace`），坏文件启动即 exit 2；
  - 每轮重取市值榜（D8）；循环模式单轮失败记 stderr 后继续、全部失败 exit 2；单次模式错误仍 exit 2；
  - `ScanContext` 收敛 `scan_one`/`_bars` 参数（PLR0913）；`--json` 与 `--loop-hours` 互斥（D5）。
- 修改 `tests/test_scan_spot_market.py`：既有 10 条**不改断言**；新增 28 条
  （形成中 K 线丢弃 / 已收盘不足→ERROR / 循环 2 轮 sleep 与轮次头 / 单轮失败不中断 / 全部失败 exit 2 / 单次错误 exit 2 /
  状态文件往返与轮号递增 / 跨轮 `TO_*` / 坏状态 5 种 / 参数校验 4 种 / `_change_mark` 8 种 / `# ALERT` 与不重复告警）。
- 新增 `docs/reports/card-8-3-scan-loop.md`；修改 `.gitignore`（`data/scan_watch.json`）；`docs/task-cards/README.md` 索引；
  新增 `docs/evidence/card-8-3-spot-scan-loop.md`（`card_check.py --write-evidence` 生成）。

### 7.2 真实读数（2026-12-18）

- **单轮 Top-20**（00:31 UTC，`--top 20 --sleep 0.3`）：`scanned=20 ok=20 error=0 trade=9 round=1 changed=20`
  —— **9 `TRADE`** / 7 `WAIT_CONFIRMATION`（全 `L6_NOT_CONFIRMED`）/ 4 `NO_TRADE`（全 `L5_ODDS_BELOW_THRESHOLD`）。
  与 8-2 首次扫描「0 TRADE」的差异**几乎全部来自 L6 的输入**：8-2 判的是正在形成的残缺 1h bar。
- **循环 2 轮**（00:32 UTC，`--top 5 --loop-hours 0.005 --max-rounds 2 --state data/scan_watch.json`）：
  round 1 `changed=5`（全 `NEW`）→ 25 s 后 round 2 `changed=0`（全 `-`，同一根已收盘 bar）；状态文件 `round` 1→2。
- 诚实边界照旧：`funding=n/a`、`macro=n/a`、`fuel=volume_profile(proxy)`；默认阈值 BTC 1h 回测 **FAIL（PF 1.17）**
  ⇒ 仍是**待观察池**；`odds`（如 `LINKUSDT 70.899`）在缺 L4/宏观时不稳定，**不可当胜率/期望**。

### 7.5 偏差与说明

- **D2 让读数从 0 TRADE 变 9 TRADE**：这是**查询口径修正**，不是策略变好；8-2 归档报告不改（历史记录），
  但 8-2 报告里「此刻没有可做的」的结论按本卡读法作废。
- **测试替身与重试**：`fetch_json` 默认重试 `DEFAULT_ATTEMPTS`（3）次 ⇒「一整轮 CoinLore 失败」的替身要连挂 3 次调用；
  测试显式引用该常量，避免魔法数字（同时把「重试」这一真实语义钉住）。
- **轮间 sleep 不扣本轮耗时**（D1）：形成中 bar 已丢弃，分钟级漂移不影响判定；演示里 25 s = 18 s sleep + 7 s 本轮耗时。
- `--json` + `--loop-hours` 互斥（D5）：多轮 JSON 数组不是合法 JSON；定时场景用单次 `--json` 或 `--state`。
- **顺带修掉 8-2 的一处 mypy 漏网**：`from structure_sentinel.services import history` 在整仓 `mypy .` 下报
  `attr-defined`（`services/__init__.py` 没导出 `history`；单文件检查时被绕过）⇒ 改为
  `from structure_sentinel.services.history import PAGE_LIMIT, FetchRequest, fetch_range`（`src/` 仍零改动）。

