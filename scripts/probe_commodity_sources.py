"""商品期货真源探测（卡 9-21）：6 类候选源各一次 GET，只出结论、不改适配器。

用法::

    uv run python scripts/probe_commodity_sources.py
    uv run python scripts/probe_commodity_sources.py --out data/probe/commodity.json

口径（卡 9-21 D1–D3）：

- 6 类候选：``sina_quote``（新浪实时报价，GBK）/ ``eastmoney_seats``（东财席位候选报表）/
  ``exchange_rank``（三大交易所持仓排名入口）/ ``warehouse_receipt``（仓单 / 库存页）/
  ``multi_month``（新浪多月份合约报价）/ ``eastmoney_kline``（东财日线，对照 9-13 已知断连）；
- 每项**只发一次** GET（不重试）、``timeout=12s``、跟随重定向；
- 记录 ``status``（HTTP 码或 ``ERR:<异常类名>``）、``elapsed_ms``、``bytes``、
  ``head``（去空白后前 80 字；utf-8 解码失败回退 gb18030 —— 新浪 hq 是 GBK）；
- 只留摘要、**不落全文**；**不改任何数据源 / 适配器**（接入是后续卡的事）；
- 退出码：``0`` 探测完成（个别失败也算）；``1`` 全部条目失败（无任何 200）；``2`` 参数非法。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol, runtime_checkable

import httpx

from structure_sentinel.services.sources import sina_futures

EXIT_OK = 0
EXIT_ALL_FAILED = 1
EXIT_INPUT_ERROR = 2

TIMEOUT_S = 12.0
HEAD_CHARS = 80
DASH = "-"
ERROR_PREFIX = "ERR:"
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
HTTP_OK = 200

# 6 类候选源（顺序 = 清单顺序；每类可多 URL）
PROBE_CLASSES: tuple[str, ...] = (
    "sina_quote",
    "eastmoney_seats",
    "exchange_rank",
    "warehouse_receipt",
    "multi_month",
    "eastmoney_kline",
)

# 新浪实时报价（hq.sinajs.cn，GBK；须带 Referer，卡 9-13 实测 200）
SINA_QUOTE_URL = "https://hq.sinajs.cn/list={symbols}"
QUOTE_SYMBOLS = "RB0,M0"
MONTH_SYMBOLS = "RB2605,M2605"

# 东财：席位候选报表（datacenter）+ 日线（push2his，对照 9-13 已知 RemoteDisconnected）
EM_DATACENTER_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
EM_KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
EM_HEADERS: dict[str, str] = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Referer": "https://quote.eastmoney.com/",
}
SEAT_REPORT = "RPT_FUTU_POSITIONRANK"
KLINE_FIELDS1 = "f1,f2,f3,f4,f5,f6"
KLINE_FIELDS2 = "f51,f52,f53,f54,f55,f56"
DAILY_KLT = "101"
FQFQ = "1"
KLINE_SECIDS: tuple[str, ...] = ("113.rbm", "114.mm")

# 三大交易所：官网入口（持仓排名页的上级）与仓单 / 库存页（候选）
EXCHANGE_SITES: tuple[tuple[str, str], ...] = (
    ("shfe", "https://www.shfe.com.cn/"),
    ("dce", "http://www.dce.com.cn/"),
    ("czce", "http://www.czce.com.cn/"),
)
RECEIPT_PAGES: tuple[tuple[str, str], ...] = (
    ("shfe", "https://www.shfe.com.cn/statements/dataview.html?paramid=dailystock"),
    ("dce", "http://www.dce.com.cn/publicweb/quotesdata/wbillWeeklyQuotes.html"),
    ("czce", "http://www.czce.com.cn/cn/datas/dailystock.htm"),
)


@dataclass(frozen=True, slots=True)
class Probe:
    """一条探测项：类别 key + 类内标签 target + URL + 查询参数 + 请求头。"""

    key: str
    target: str
    url: str
    params: Mapping[str, str]
    headers: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class ProbeResult:
    """一条探测结果（JSON 的每一项）。"""

    key: str
    target: str
    status: int | str
    elapsed_ms: int
    bytes: int
    head: str


@runtime_checkable
class HttpGetter(Protocol):
    """最小探测端口：一次 GET → (状态码, 响应体字节)。"""

    def __call__(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
        timeout: float,
    ) -> tuple[int, bytes]: ...


def httpx_get(
    url: str,
    *,
    params: Mapping[str, str],
    headers: Mapping[str, str],
    timeout: float,
) -> tuple[int, bytes]:
    """默认 getter：真实 httpx（跟随重定向；非 200 也照实返回状态码）。"""
    response = httpx.get(
        url,
        params=dict(params),
        headers=dict(headers),
        timeout=timeout,
        follow_redirects=True,
    )
    return response.status_code, response.content


def build_probes() -> tuple[Probe, ...]:
    """6 类候选清单（每类可多 URL；新浪两处复用 ``sina_futures.HEADERS`` 防漂移）。"""
    probes: list[Probe] = [
        Probe(
            "sina_quote",
            QUOTE_SYMBOLS,
            SINA_QUOTE_URL.format(symbols=QUOTE_SYMBOLS),
            {},
            sina_futures.HEADERS,
        ),
        Probe(
            "eastmoney_seats",
            "datacenter",
            EM_DATACENTER_URL,
            {
                "reportName": SEAT_REPORT,
                "columns": "ALL",
                "pageNumber": "1",
                "pageSize": "5",
                "sortColumns": "TRADE_DATE",
                "sortTypes": "-1",
            },
            EM_HEADERS,
        ),
    ]
    probes.extend(
        Probe("exchange_rank", target, url, {}, {}) for target, url in EXCHANGE_SITES
    )
    probes.extend(
        Probe("warehouse_receipt", target, url, {}, {}) for target, url in RECEIPT_PAGES
    )
    probes.append(
        Probe(
            "multi_month",
            MONTH_SYMBOLS,
            SINA_QUOTE_URL.format(symbols=MONTH_SYMBOLS),
            {},
            sina_futures.HEADERS,
        )
    )
    probes.extend(
        Probe(
            "eastmoney_kline",
            secid,
            EM_KLINE_URL,
            {
                "secid": secid,
                "fields1": KLINE_FIELDS1,
                "fields2": KLINE_FIELDS2,
                "klt": DAILY_KLT,
                "fqt": FQFQ,
                "lmt": "2",
            },
            EM_HEADERS,
        )
        for secid in KLINE_SECIDS
    )
    return tuple(probes)


def probe_one(
    probe: Probe,
    *,
    getter: HttpGetter = httpx_get,
    clock: Callable[[], float] = time.perf_counter,
) -> ProbeResult:
    """跑一条探测：网络异常折成 ``ERR:<类名>``（不重试、不抛）。"""
    started = clock()
    try:
        status, body = getter(
            probe.url,
            params=dict(probe.params),
            headers=dict(probe.headers),
            timeout=TIMEOUT_S,
        )
    except Exception as exc:  # 探测要覆盖任何网络异常，并如实记录异常类名（同 9-16）
        elapsed = _elapsed_ms(clock() - started)
        return ProbeResult(
            probe.key,
            probe.target,
            f"{ERROR_PREFIX}{type(exc).__name__}",
            elapsed,
            0,
            DASH,
        )
    return ProbeResult(
        probe.key,
        probe.target,
        int(status),
        _elapsed_ms(clock() - started),
        len(body),
        head_text(body),
    )


def probe_all(
    probes: Sequence[Probe],
    *,
    getter: HttpGetter = httpx_get,
    clock: Callable[[], float] = time.perf_counter,
) -> tuple[ProbeResult, ...]:
    """逐条探测（顺序与清单一致，便于证据复现）。"""
    return tuple(probe_one(probe, getter=getter, clock=clock) for probe in probes)


def head_text(body: bytes) -> str:
    """响应体前 80 字（空白压平）；utf-8 解码失败回退 gb18030（新浪 hq 是 GBK）。"""
    flat = " ".join(_decode(body).split())
    return flat[:HEAD_CHARS]


def _decode(body: bytes) -> str:
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        return body.decode("gb18030", errors="replace")


def _elapsed_ms(seconds: float) -> int:
    return round(seconds * 1000)


def render_text(results: Sequence[ProbeResult]) -> str:
    """人读摘要：一条一行（``key/target status=… elapsed_ms=… bytes=… head=…``）。"""
    return "\n".join(
        f"{result.key}/{result.target} status={result.status} "
        f"elapsed_ms={result.elapsed_ms} bytes={result.bytes} head={result.head}"
        for result in results
    )


def render_json(results: Sequence[ProbeResult], *, probed_at: str) -> str:
    """机读 JSON（键稳定、``sort_keys=True``、``json.loads`` 可回读）。"""
    payload = {
        "probed_at": probed_at,
        "results": [asdict(result) for result in results],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="商品期货真源探测（6 类候选源各一次 GET）"
    )
    parser.add_argument("--out", type=Path, help="JSON 落盘路径（缺省只打摘要）")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    getter: HttpGetter = httpx_get,
    clock: Callable[[], float] = time.perf_counter,
) -> int:
    """跑完 6 类候选探测并输出；退出码见模块 docstring。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    results = probe_all(build_probes(), getter=getter, clock=clock)
    sys.stdout.write(render_text(results) + "\n")
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        probed_at = datetime.now(timezone.utc).strftime(STAMP_FORMAT)
        args.out.write_text(
            render_json(results, probed_at=probed_at) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    ok = any(result.status == HTTP_OK for result in results)
    return EXIT_OK if ok else EXIT_ALL_FAILED


if __name__ == "__main__":
    raise SystemExit(main())
