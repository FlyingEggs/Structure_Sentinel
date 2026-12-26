# 卡 8-16 · FINRA 每日卖空量：GitHub Actions 自建镜像 + `CapitalFlow` 字段

- **状态**：✅ 已完成（2026-12-18）｜GitHub Actions 自建镜像（`data/finra` 分支）+ `HttpTextTransport` + `finra.py`（解析/客户端）+ `CapitalFlow.short_volume_ratio/date`；`batch40` 896:6（全等价）；全量 2746 passed / 99.64%；**workflow 待合入 main 后手工 dispatch 真验**
- **前置**：8-13（us_stock 数据补齐）、8-15（CapitalFlow 透传模式）
- **预估**：1d
- **来源**：卡 8-14 遗留调研（FINRA `cdn.finra.org` 被 Cloudflare/重定向环挡；`kovagent/shortkit` 的
  `nightly.yml` 证明 **GitHub runner（美国）能直取 FINRA** ⇒ 自建镜像）

## 0. 问题

- 美股「卖空占比」（`shortVolume / totalVolume`）是 L4「还债 vs 建仓」缺少的事实之一：FINRA 每日免费发
  `cdn.finra.org/equity/regsho/daily/CNMSshvolYYYYMMDD.txt`（合并 NMS；字段 `Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market`）。
- 本机实测（2026-12-18）：`cdn.finra.org` → `TooManyRedirects`；`regsho.finra.org` → 403（Cloudflare）；
  `api.finra.org` → TooManyRedirects；`ews.fip.finra.org` → 403。**被渠道防爬挡住，不是 DNS 不通**。
- 现成镜像都不理想：`LuxAlgo/market-trackers-data`（CC0）停更在 **2026-09-05**；`kovagent/shortkit` 是 61MB/年 parquet
  （要 parquet 依赖）。而 GitHub Actions 的 runner 能直取 FINRA ⇒ **自建每日镜像**（零 key、零新依赖、可控）。

## 1. 目标

1. 新增 workflow（`.github/workflows/finra-short-volume.yml`）：工作日定时 + 手动触发，拉 FINRA 当日文件 →
   只保留仓库 instruments 的 symbol → 写 `finra/short_volume/latest.json` → 推到一个**独立数据分支 `data/finra`**
   （不污染 `main`、不触发 CI；本机从 `raw.githubusercontent.com` 读）。
2. 新增 `services/sources/finra.py`：解析 FINRA 日文件（纯函数）+ 客户端 + 镜像读取。
3. `us_stock` 从镜像读本 symbol 的卖空占比，填进 `CapitalFlow` 新可选字段（默认 `None`，IO 失败 → warning + `None`）。

## 2. 修改范围 (In-Scope)

- [ ] 新增 `.github/workflows/finra-short-volume.yml`：`on: schedule: cron "0 13 * * 1-5"` + `workflow_dispatch`；
  `permissions: contents: write`；steps：checkout → setup-python 3.11 + uv（与现有 workflow 同款）→
  `uv run python scripts/mirror_finra_short_volume.py --out finra/short_volume/latest.json` →
  `git push origin HEAD:data/finra`（`data/finra` 不存在则新建 orphan 分支；已存在则基于它改）
- [ ] 新增 `src/structure_sentinel/services/sources/finra.py`：
  - 常量 `DAILY_URL = "https://cdn.finra.org/equity/regsho/daily/CNMSshvol{day}.txt"`、
    `MIRROR_URL_ENV = "FINRA_MIRROR_URL"`、`MIRROR_URL`（默认 `raw.githubusercontent.com/FlyingEggs/Structure_Sentinel/data/finra/finra/short_volume/latest.json`）、
    `REQUEST_HEADERS`（浏览器 UA + `Accept: text/plain`）
  - `ShortVolumeRow`（`@dataclass(frozen=True, slots=True)`：`symbol/short_volume/short_exempt_volume/total_volume/short_ratio`）
  - `parse_daily_file(text) -> tuple[ShortVolumeRow, ...]`：校验表头；逐行解析；`total_volume <= 0` → `short_ratio = None`（不猜 0）；坏行 → `DataSourceError`
  - `FinraShortVolumeClient`（日文件取文本，D2）+ `FinraMirrorClient`（读 `latest.json`；缺失/坏结构 → `DataSourceError`）+ `parse_mirror`
- [ ] `services/sources/http.py`：照 `HttpValueTransport` 先例新增 **`HttpTextTransport` 协议**（`get_text(url, *, params, headers) -> str`）
  + `HttpxTransport.get_text`（同一异常收敛：HTTP 状态 / 网络错误 → `DataSourceError`）；**不改** `get_json` / `get_json_value` 语义
- [ ] `tests/test_http_transport.py`：`get_text` 的成功 / HTTP 错误 / 网络错误 三条
- [ ] `models/contracts.py`：`CapitalFlow` 追加 `short_volume_ratio: float | None = None`、
  `short_volume_date: str | None = None`（默认值 ⇒ 既有构造零改动）
- [ ] `services/adapters/us_stock.py`：`_short_volume(transport)`（镜像没有该 symbol / 请求失败 → warning + `(None, None)`）；
  `_capital_of(..., short_volume_ratio=None, short_volume_date=None)` 透传；`fetch_engine_input()` 接线
- [ ] 新增 `scripts/mirror_finra_short_volume.py`：`--out`（默认 `finra/short_volume/latest.json`）、
  `--symbols NVDA,MSFT,...`（缺省从 `data/instruments/*.json` 读 `symbol`）、`--days-back 5`（从今天往前找可用日）、
  `--base-url`（测试注入）；stdout 一行摘要（`date=… symbols=… sha256=…`）；退出码 0 / 2
- [ ] 测试：`tests/fixtures/finra_cnms_sample.txt`（真格式表头 + 3 行，含 `total_volume=0` 一行）；
  `tests/test_sources_finra.py`；`tests/test_mirror_finra_short_volume.py`；`tests/test_adapters_us_stock.py` 补用例
- [ ] `scripts/mutmut_scope.py`：`batch40`（`services/sources/finra.py` + `services/adapters/us_stock.py`；
  测试：`test_sources_finra.py` + `test_adapters_us_stock.py` + `test_mirror_finra_short_volume.py`）
- [ ] 文档：`docs/config_reference.md` §11.5（镜像 URL / `FINRA_MIRROR_URL` / 数据分支约定）、
  `docs/architecture.md` 数据源表加一行、`docs/task-cards/README.md` 8-16 行、卡片 + 证据

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不改 `services/funding_flow.py` / `classify_capital_flow`**（L4 的「FINRA 卖空占比」事实行 = 8-16b，另卡）
- [ ] 不做全市场镜像（只镜像 `data/instruments/*.json` 里的 symbol）；不写 `main` 分支数据（只推 `data/finra`）
- [ ] 不引新依赖（不用 pyarrow / 第三方 action；只用现有 uv/py + 已有 httpx）；不改 `engine/**`、`thresholds.py`、`api/**`
- [ ] 不改 `panel.py` / `decision.py`；不改 `gex.py` / `etf_flow.py`
- [ ] 不承诺「本页能端到端验证 workflow」：schedule / workflow_dispatch 只在默认分支生效 → 合入 main 后手工触发一次（记入 §7）

## 4. 裁决 (Constraints)

- **D1**：镜像落在**独立分支 `data/finra`**（孤儿分支，不触发 CI、不动 main；本机读
  `raw.githubusercontent.com/<owner>/<repo>/data/finra/finra/short_volume/latest.json`）—— 已实测本机可达 `raw.githubusercontent.com`
- **D2**：FINRA 日文件是**纯文本**不是 JSON → 照 `HttpValueTransport` 先例新增 `HttpTextTransport` 协议（独立端口，
  **不动** `HttpTransport` 的 `get_json`）；`FinraShortVolumeClient` 依赖 `HttpTextTransport`；测试用实现该口的 Fake
- **D3**：`short_ratio = short_volume / total_volume`；`total_volume <= 0` → `None`（不写 0 冒充）；镜像里没有该 symbol → 字段 `None` + 不阻断
- **D4**：镜像 payload 形状 `{"date": "YYYY-MM-DD", "symbols": {"<SYM>": {"short_volume": .., "short_exempt_volume": .., "total_volume": .., "short_ratio": ..}}}`；
  日期取 FINRA 文件里的交易日（不是 runner 本地日）
- **D5**：`us_stock` 只做字段填充（`CapitalFlow.short_volume_ratio/date`），**不接任何判定**；新字段默认 `None`
- **D6**：`--days-back 5` 回溯（周五文件周一早才能取；美股假日连休）；单 symbol 失败不阻断

## 5. 验收标准 (Acceptance Criteria)

- [x] finra 解析/客户端用例 <!-- check: uv run pytest tests/test_sources_finra.py -q --no-cov -->
- [x] 镜像脚本用例 <!-- check: uv run pytest tests/test_mirror_finra_short_volume.py -q --no-cov -->
- [x] 适配器用例 <!-- check: uv run pytest tests/test_adapters_us_stock.py -q --no-cov -->
- [x] 决策/面板/CLI 不回归 <!-- check: uv run pytest tests/test_decision.py tests/test_panel.py tests/test_panel_render.py tests/test_cli.py -q --no-cov -->
- [x] 引擎/阈值/依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch40`：survived = 6（全部等价，已逐条记入 §7.3；无自动 check 标注，按既有卡片惯例不勾）


## 6. 回退方案

删 workflow、`services/sources/finra.py`、`scripts/mirror_finra_short_volume.py`、`CapitalFlow` 两个新字段、适配器接线与测试/文档，
并删除远端 `data/finra` 分支；回退后 `short_volume_*` 字段消失、us_stock 不读镜像，其它行为不变。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `services/sources/http.py`：新增 **`HttpTextTransport` 协议** + `HttpxTransport.get_text`；把「GET + 状态码检查」抽成
  `_get_response`（`get_json_value` / `get_text` 共用；错误文案 `HTTP xxx：url` / `网络请求失败：…` 不变）；
- `services/sources/finra.py`（新）：常量 `DAILY_URL_TEMPLATE` / `DAILY_HEADER` / `REQUEST_HEADERS` / `MIRROR_HEADERS` /
  `MIRROR_URL` / `MIRROR_URL_ENV`；`ShortVolumeRow` / `ShortVolumeFact` / `MirrorPayload`；
  `parse_daily_file`（表头逐字、6 列、`YYYYMMDD` → ISO、非负、`total<=0` → `short_ratio=None`、带行号的精确错误）；
  `mirror_url()`；`FinraShortVolumeClient.fetch_daily(day)`（走 `get_text`）；`FinraMirrorClient.fetch_latest()`（走 `get_json`）；
  `parse_mirror`（date 必须 ISO、symbols 必须对象、逐字段校验、symbol 键统一大写）；
- `models/contracts.py`：`CapitalFlow` 追加 `short_volume_ratio` / `short_volume_date`（默认 `None`）；
- `services/adapters/us_stock.py`：`_short_volume(transport)`（镜像失败 → warning + `(None, None)`；无该 symbol → `(None, None)`）；
  `_capital_of(...)` 增 `short_volume_ratio` / `short_volume_date`（默认 None）；`fetch_engine_input()` 以 `*self._short_volume(transport)` 透传；
- `scripts/mirror_finra_short_volume.py`（新）：`--out` / `--symbols` / `--instruments-dir` / `--days-back 5` / `--today` / `--base-url`；
  symbol 缺省读 `data/instruments/*.json` 的 `US_STOCK`；周末跳过；回溯找可用日；写 `json.dumps(indent=1, sort_keys=True)+\n`；
  stdout `date=… symbols=N sha256=…`；
- `.github/workflows/finra-short-volume.yml`（新）：工作日 13:00 UTC + `workflow_dispatch`；`permissions: contents: write`；
  跑脚本 → `git checkout --orphan` + `git rm -rf --cached .` → 只提交 `finra/short_volume/latest.json` → `git push --force origin HEAD:data/finra`；
- fixtures：`tests/fixtures/finra_cnms_sample.txt`（真格式 3 行，含 `total=0` 行）、`tests/fixtures/finra_mirror_nvda.json`；
- 测试：`tests/test_sources_finra.py`（25 条）、`tests/test_mirror_finra_short_volume.py`（9 条）、
  `tests/test_http_transport.py` +3（`get_text` 成功 / HTTP 错 / 网络错）、`tests/test_adapters_us_stock.py` +3（镜像命中 / 缺 symbol / 失败降级）；
- `scripts/mutmut_scope.py`：`batch40`（`http.py` + `finra.py` + `us_stock.py`；测试 5 文件，含 `test_sources_clients.py`）；
- 文档：`docs/config_reference.md` §11.5 加 `FINRA_MIRROR_URL` 行、`docs/architecture.md` 数据源表加 FINRA 行、README 8-16 行。

### 7.2 裁决执行与备注

- **D1/D4** 按卡：镜像在独立分支 `data/finra`（orphan + force push，每次只含 `latest.json`）；
  payload `{"date","symbols"}`，解析时 symbol 键统一大写；`date` 取日文件内的交易日（转 ISO）；
- **D2** 按卡：新增独立 `HttpTextTransport` 端口，不动 `HttpTransport.get_json` 既有替身；
- **D3** 按卡：`total <= 0` → `short_ratio=None`；镜像无该 symbol → 两字段 `None`；坏行 / 坏 payload → 精确 `DataSourceError`；
- **D5**：`CapitalFlow` 两个新字段默认 `None`（`decision._value_of` 的「全默认 = 无数据」判定不受影响）；
- **D6**：`--days-back 5` + 周末跳过；缺 symbol 不阻断（`symbols` 可为空对象，仍记录交易日）；
- **未验证（如实登记）**：workflow 的 `schedule` / `workflow_dispatch` 只在默认分支生效 → 本分支无法端到端验证；
  **合入 main 后需手工 `workflow_dispatch` 跑一次确认**（`data/finra` 分支凭空创建 + `latest.json` 可读）。

### 7.3 变异 `batch40`（`http.py` + `finra.py` + `us_stock.py`，896 变异体）

- **896 变异体 / 873 killed / 10 suspicious / survived = 6**（2.27 mutations/s）；首轮 survived=16 → 处置：
  - 新增用例杀掉 10 个：`http.py` 8 个（`params`/`headers` 必须真的发出去、默认 `timeout_s` 不是 None、
    `close()` 真的关闭自建客户端并清空 `_client`）、`finra.py` 2 个（`short_exempt_volume` / `total_volume`
    的错误消息要带 `symbols.<SYM>.<field>` 路径）、`finra.py` 1 个（`total_volume` 在 `(0,1]` 仍算合法总量 → ratio 照算）；
  - 重跑后 6 个幸存体：**us_stock 5 个（既有等价）** + `http.py::HttpxTransport.__init____mutmut_3`
    （`self._owns_client = None` —— `_active_client` 属性在首次取用时会把 `_owns_client` 置回 `True`，
    注入客户端本来也是 falsy ⇒ 行为不可区分，**等价**）；
- 5 个 us_stock 等价与前卡同源：`fetch_engine_input__mutmut_57 / _58`（`DataQuality` 默认值）、
  `_fetch_daily_bars__mutmut_37`（`cast(None, transport)`）、`_zone_of__mutmut_30`（`consumed_ratio` 默认 `RATIO_MIN`）、
  `_nth_sunday__mutmut_13`（`% 8` vs `% 7`）。

### 7.4 验证数据

- 全量 `uv run pytest -q`：**2746 passed / 分支覆盖 99.64%**（含同时进行的 8-17 新文件）；
  `ruff check`（All checks passed）/ `ruff format --check`（343 files）/ `mypy`（214 files）/
  `lint-imports`（11 kept, 0 broken）全绿；
- 受影响子集（finra / http / adapters / mirror-cli / clients）：**207 passed**；
- `models/contracts.py` 只追加两个可选字段（默认 `None`）；`services/adapters/us_stock.py` 多一个依赖
  （`FinraMirrorClient`）但不改既有任何行为（镜像缺失时两字段 `None` + warning）。

