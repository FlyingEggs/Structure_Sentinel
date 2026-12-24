# 卡 9-46 样例 · 行情源「健康记忆 + 退避重试」与来源诚实标注

- 场景：2026-12-24 08:20 全量扫描暴露的同一刻故障 —— 东财 `push2his` / `push2` 限流断连
  （`Server disconnected`）+ 新浪 `stock2` TLS EOF（`SSL: UNEXPECTED_EOF_WHILE_READING`），**三级全挂**。
- 口径：本轮故障发生在供应商侧、本机复跑不一定重现，所以样例用**离线替身**复刻
  （三级源一律抛 `DataSourceError`），读数只数「打了多少次请求」。真网复跑口径见卡 §7.2。
- 不猜数据（D1）：熔断只是**不再去问**已知坏掉的源；三级全挂照样 ERROR（不填 0、不编价）。

## 一、请求数：逐品种重试 vs 熔断记忆

`uv run python _read_946.py`（临时读数脚本，读数后删除；等价逻辑见
`tests/test_sources_exchange.py::test_breaker_opens_after_threshold`）：

| 层级 | 9-43 行为（无记忆，每品种从主源重试） | 9-46（熔断 120 s，连续 2 次失败打开） |
|---|---|---|
| `ExchangeClient.fetch`（20 次，`attempts=3`） | **180** 次请求（`push2his` 60 / `push2` 60 / `sina` 60） | **18** 次请求（6 / 6 / 6，**−90%**） |
| `CommodityAdapter.fetch_engine_input`（20 个商品各一次） | **180** 次（同上：报价这步就断了，没走到席位/日线） | **18** 次（6 / 6 / 6） |
| 判定结果 | 20/20 ERROR | 20/20 ERROR（**一字不变**：熔断只是不去问，不猜价） |

读法：第 1 个品种把三级各打 3 次（`BACKOFF_S` 两刻度 + 首试），第 2 个品种把三级各打到
`FAIL_THRESHOLD=2` → 三个源同时熔断 120 s；第 3 个品种起**一个请求都不发**，直接 ERROR。
没有记忆时（9-43 行为）每个品种都要重来一遍 9 次。

## 二、来源诚实标注（D4）

| 真实负载 | `quote["source"]` | 商品行 `notes` |
|---|---|---|
| `push2his` 日线正常 | `push2his` | `bars_source=push2his` |
| 日线被限流 → `push2` 快照 | `push2` | `bars_source=push2` |
| 东财两级都挂 → 新浪日线 | `sina` | `bars_source=sina` |

- 三例由 `tests/test_sources_exchange.py::test_source_is_declared_for_every_level` 与
  `tests/test_adapters_commodity.py::test_source_is_declared_in_row_notes` 钉住；
- 行 `notes` 的并线在组合根 `app/decision.py::_adapter_notes`（适配器 `notes()` 是**可选能力**，
  其余适配器不受影响）；没取到报价 → 不写来源（不假装）。 

## 三、分类重试 vs 结构错不重试（D2）

| 失败类型 | 例子 | 行为 |
|---|---|---|
| 传输层（限流/断连/SSL） | `网络请求失败：SSL: UNEXPECTED_EOF_WHILE_READING` | 退避重试 `BACKOFF_S = (0.5, 1.5)` 秒 |
| 响应结构（源变了） | `exchange.klines 为空` / `数值非法` / `字段不足` / `sina 日线为空` | **不重试**，立刻降级下一源 |

由 `tests/test_sources_exchange.py::test_transport_error_retries_structure_error_does_not` 钉住
（断言：退避列表 == `[0.5, 1.5]`，结构错时退避列表为空）。

## 四、复现

```bash
uv run pytest tests/test_sources_exchange.py tests/test_adapters_commodity.py -q --no-cov
uv run pytest tests/test_sources_exchange.py -q --no-cov -k "breaker or retries or source_order or source_is_declared"
```
