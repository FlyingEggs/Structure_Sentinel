# 卡 8-12 · 非加密 `--source live` 入口修正（报告）

> 2026-12-18｜手工实测记录，**不进 CI**（网络相关读数只作留档）；离线契约由单测/变异把关。

## 0. 问题（修正前）

| # | 现象 | 根因 |
|---|---|---|
| 1 | `--plan --instrument nvda --source live` 在无 `COINGLASS_API_KEY` 时直接 `exit 2` | `api/cli.py` 对 `--source live` 无条件要求加密凭证（美股 GEX/日线都不需要 key） |
| 2 | 即便带上 key，NVDA 决策会继承 **BTC 的事件定价与情景** | `services/decision.build_engine_input` live 分支把 `--snapshot`（默认 `data/sample_snapshot.json`）与任何品种 `merge_live`；`merge_live` 只覆盖 `as_of/price/change/zones/funding`，`event/scenarios` 留在 base |
| 3 | 面板 `--source live --instrument nvda` 同样串基准快照 | `services/pipeline.collect_snapshot` live 分支同样 `merge_live(base, live)` |

## 1. 修正

- `api/cli.py`：`--source live` 缺 key 的拦截**仅对 `asset_class == "CRYPTO"`** 生效（`get_params(args.instrument)`）；
  `--snapshot` / `--source` 的 `help` 写明非加密 live 不读快照、不需要 key；
- `services/decision.py::build_engine_input`：live 分支若 `adapter.params.asset_class != CRYPTO_ASSET_CLASS` → 直接 `return live`
  （不读 `snapshot_path`、不 `merge_live`）；加密 live 仍保留基准快照的人工事件/情景；
- `services/pipeline.py::collect_snapshot`：live 分支按 `asset_class` 分流——非加密直接返回 `adapter.fetch_engine_input().market`；
  `file` 与加密 live 行为逐字不变；`merge_live` 本体未改。

## 2. 离线验证（契约）

- 新增用例：`test_cli`（nvda live 无 key 放行 / eth 拦截 / 面板 live 无 key 放行 + parser help 契约）、
  `test_decision`（非加密 live 返回适配器原对象、`collect_snapshot` 不被调用、缺失快照路径也不报错）、
  `test_pipeline`（非加密 live 返回 live.market、不读基准快照）；
- 三文件子集：**119 passed**（`--no-cov`）；
- 变异 `batch36`：见卡 8-12 §7。

## 3. 真网首跑（2026-12-18，本机，手工）

探针（库调用，未改代码）：`UsStockAdapter(get_params("nvda"), HttpxTransport(timeout_s=12)).fetch_engine_input()`
→ `run_pipeline(...)`：

```
decision         = NO_TRADE
no_trade_reason  = L3_NO_DIRECTIONAL_BIAS
data_gaps        = (macro, events, fragility)      # bars/capital 不再是缺口
bars_len         = 100
耗时             = 5.4s
```

（说明：GEX 墙当天在现价下方两侧 → `analyze_fuel` 不给方向偏置 ⇒ L3_NO_DIRECTIONAL_BIAS 是如实结论；
`macro`/`events`/`fragility` 仍是 us_stock 未填充的输入，`data_gaps` 如实上报。）

### 3.1 修正后的 CLI 首跑（无 `COINGLASS_API_KEY`）

```bash
uv run python -m structure_sentinel.api --plan --instrument nvda --source live --format json
```

- **exit 0，4.2s**；stdout（JSON，节选）：

```json
{
  "as_of": "2026-12-18T17:26:33.848226+00:00",
  "symbol": "NVDA",
  "decision": "NO_TRADE",
  "no_trade_reason": "L3_NO_DIRECTIONAL_BIAS",
  "gate_status": "APPROVE",
  "gate_reason": "APPROVED",
  "data_gaps": ["macro", "events", "fragility"],
  "notes": []
}
```

- stderr（ETF 降级 warning，证明占位不再阻断）：

```
ETF 流向不可用，capital.etf_flow 置 None：网络请求失败：[Errno 11001] getaddrinfo failed
```

- 解读：未传 `COINGLASS_API_KEY` 也能跑（卡 8-12 D2）；`event/scenarios` 未串入 BTC 基准快照；
  `data_gaps` 只剩 us_stock 尚未填充的三个输入；结论 `NO_TRADE / L3_NO_DIRECTIONAL_BIAS` 与库调用探针一致。

