# 卡 4-1b · 参数外置为 JSON（P0）

- **状态**：✅ 已完成（2026-10-12）
- **前置**：4-1
- **解锁**：4-5、4-6（新品种必须先能外置参数）
- **方案依据**：`docs/architecture.md` §7.2 §7.3
- **关键约束**：参数只能用 **JSON**（`requires-python >=3.10` 无 `tomllib`；`pyyaml` 仅为 dev 传递依赖，禁止用于运行时）

## 1. 目标
把 `InstrumentParams` 从代码常量提升为「代码默认 + `data/instruments/*.json` 覆盖」双层结构，
并把品种选择暴露到 CLI（`--instrument`），实现「改参数不改代码」。

## 2. 修改范围（In-Scope）
- [ ] 新增 `data/instruments/btc.json`（字段与 `InstrumentParams` 一一对应，含 `discipline` 子结构）
      **v2.2 增补字段**：`currency` / `bars_required` / `reduce_on_high_surprise` /
      `blackout_minutes_before|after` / `stop_method` / `atr_multiplier` / `target_method` /
      `fuel_min_strength` / `fuel_max_distance_pct` / `weekly_trend_method` /
      `dxy_rising_block_long` / `programmatic_report_filed`（**允许省略，省略即用代码默认值**）
- [ ] 新增 `src/structure_sentinel/services/adapters/params_io.py`
      `load_instrument_params(path: Path) -> InstrumentParams`
      - 文件缺失 → `SnapshotValidationError("instrument_params", "文件不存在: ...")`
      - JSON 非法 → 结构化错误（含 `msg` 与行号）
      - 未知键 → `SnapshotValidationError("instrument_params.<key>", "未知参数键")`
      - 类型错误 → `SnapshotValidationError(...)`（bool 不算数字，沿用 `snapshot_io` 风格）
      - 数值范围校验：`0 < max_leverage <= 10`、`0 < max_risk_per_trade_pct <= 0.05`、`0 < max_position_pct <= 1`
- [ ] 修改 `src/structure_sentinel/services/adapters/__init__.py`
      `get_params(instrument, *, params_dir: Path | None = None)`：先取代码默认 `INSTRUMENTS[instrument]`，再用 JSON 覆盖
- [ ] 修改 `src/structure_sentinel/api/cli.py`
      新增 `--instrument`（`choices` 来自注册表；默认 `btc`），透传给 `collect_snapshot`；**不 import models**
- [ ] 新增 `tests/test_instrument_params_io.py`
- [ ] 扩充 `tests/test_cli.py`（`--instrument nvda` → 退出码 2 + stderr 含 `instrument`）
- [ ] 新增 `docs/config_reference.md`（参数全表 + JSON 字段语义 + 缺省值 + 允许省略的字段清单）

## 3. 非任务范围（Out-of-Scope）
- [ ] 不改 `Thresholds`（引擎口径仍在代码里，见 §7.4）
- [ ] 不做热加载/文件监视；不做多份配置合并优先级（只做 `代码默认 → JSON` 两层）
- [ ] 不新增 YAML/TOML 支持；不新增依赖
- [ ] 不改面板渲染、不改 L6~L10
- [ ] 不新增第二个品种的 JSON（4-5/4-6 各自加）

## 4. 实现约束
- I/O 风格与 `services/snapshot_io.py` 一致：读文件 → 解析 → 结构校验 → 领域对象，异常统一 `SnapshotValidationError`
- 路径解析必须可注入（`params_dir`），测试用 `tmp_path`，禁止依赖 CWD
- 未知键必须报错（拼写错误静默失效是本项目反模式）
- `get_params` 不得因文件缺失而崩溃在启动路径上（缺失 → 结构化错误，CLI 转退出码 2）

## 5. 验收标准
- [ ] `uv run pytest` 全绿，覆盖率 ≥ 96%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] 改 `data/instruments/btc.json` 的 `max_leverage` 后，`get_params("btc")` 与 CLI 行为随之改变（无需改代码）
- [ ] 未知键 / 非法 JSON / 文件缺失 三种情况均有结构化错误断言（`field` + `detail`）
- [ ] `--instrument nvda` → 退出码 2，且 stderr 指出 `instrument`
- [ ] `git diff --stat` 仅含上述 6 个文件
- [ ] 定向变异：`params_io.py` 新增变异体 survived = 0

## 6. 回退方案
删除 `data/instruments/` 与 `params_io.py`，`get_params` 退回纯代码常量即可；CLI 的 `--instrument` 默认值 `btc` 保证行为不变。

## 7. 修订记录与验收数据（实现期）

| # | 偏差/决策 | 原因 |
|---|---|---|
| 1 | `btc.json` 只写**当前生效字段**（+`discipline`），不含 v2.2 的 13 个字段 | 那些字段由卡 4-2 落地；若提前写进 JSON，`params_io` 会按"未知键"正确拒绝（这正是它的职责） |
| 2 | `InstrumentParams` 新增 `discipline: DisciplineParams`（含 `max_trades_per_day/cooldown_after_loss_minutes/no_trade_after_consecutive_losses`） | 卡片要求 JSON 含 discipline 子结构；卡 4-4 的 L9 直接消费该字段 |
| 3 | `_read_json` 用 `path.read_bytes()` + `json.loads(bytes)`，不再传 `encoding` | 原写法会引入 `encoding="UTF-8"`（编解码别名等价，不可杀）与 `encoding=None`（平台默认，CI 上等价）两个等价变异体；改为字节读取后两者消失 |
| 4 | `get_params(instrument, *, params_dir=None)`：目录/文件缺失 → 返回代码默认值 | 启动不能因缺配置中断；`load_instrument_params` 本身仍对缺失文件严格报错（显式调用者需要知道） |
| 5 | `--instrument` 的 5 个新变异体（argparse 声明块）**不并入本卡** | `api/cli.py` 整体归卡 5 批次 5（75 → 80，因新增参数块） |

**验收数据（回填）**：`uv run pytest` → **268 passed / 覆盖率 97.09%**（基线 230 / 96.76%）；
`ruff check` 0 error；`ruff format --check` 66 文件；`mypy` 44 文件 0 issue；`lint-imports` KEPT；
清缓存全量变异：**2000 变异体 / killed 1626 / survived 373**（本卡三个目标模块 **survived = 0**，全仓 400 → 373）。

