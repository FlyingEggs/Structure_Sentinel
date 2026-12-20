"""GitHub Actions runner 可达性探测（卡 9-16）。

用法::

    uv run python scripts/probe_sources.py
    uv run python scripts/probe_sources.py --out /tmp/probe/latest.json

口径（卡 9-16 D1–D4）：

- 固定 9 项清单，**URL 全部从 ``structure_sentinel.services.sources.*`` 常量 import**（禁止手抄）；
- 每项**只发一次** GET（不重试）、``timeout=12s``、跟随重定向（CBOE 有 307，卡 8-10）；
- 记录 ``status``（HTTP 码或 ``ERR:<异常类名>``）、``elapsed_ms``、``bytes``、``head``（去空白后前 80 字节）；
- ``fred`` 用环境变量 ``FRED_API_KEY``（缺失 → ``status="skipped"``）；**任何输出都不含 key**；
- 退出码：``0`` 探测完成（个别源失败也算完成）；``1`` 全部条目失败；``2`` 参数非法。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol, runtime_checkable

import httpx

from structure_sentinel.services.sources import (
    binance,
    eastmoney_us,
    fred,
    gex,
    sina_futures,
    sina_us,
    tencent_us,
)
from structure_sentinel.services.sources.eastmoney_us import (
    DAILY_KLT,
    END_DATE,
    FQFQ,
    KLINE_FIELDS1,
    KLINE_FIELDS2,
    MARKETS_QUERY,
    RANK_FIELDS,
)

EXIT_OK = 0
EXIT_ALL_FAILED = 1
EXIT_INPUT_ERROR = 2

TIMEOUT_S = 12.0
HEAD_CHARS = 80
FRED_KEY_ENV = "FRED_API_KEY"
SKIPPED = "skipped"
DASH = "-"
ERROR_PREFIX = "ERR:"
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
COINLORE_URL = "https://api.coinlore.net/api/tickers/"
HTTP_OK = 200


@dataclass(frozen=True, slots=True)
class Probe:
    """一条探测项：key + 目标 URL + 查询参数 + 请求头（+ 是否需要 key）。"""

    key: str
    url: str
    params: Mapping[str, str]
    headers: Mapping[str, str]
    needs_key: bool = False


@dataclass(frozen=True, slots=True)
class ProbeResult:
    """一条探测结果（JSON 的每一项）。"""

    key: str
    status: int | str
    elapsed_ms: int
    bytes: int
    head: str
    note: str | None = None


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
    """固定 9 项清单（URL 全 import 常量，防漂移）。"""
    return (
        Probe(
            "eastmoney_rank",
            eastmoney_us.DEFAULT_RANK_URL,
            {
                "pn": "1",
                "pz": "1",
                "po": "1",
                "np": "1",
                "fltt": "2",
                "invt": "2",
                "fid": "f20",
                "fs": MARKETS_QUERY,
                "fields": RANK_FIELDS,
            },
            eastmoney_us.HEADERS,
        ),
        Probe(
            "eastmoney_kline",
            eastmoney_us.DEFAULT_KLINE_URL,
            {
                "secid": "105.NVDA",
                "fields1": KLINE_FIELDS1,
                "fields2": KLINE_FIELDS2,
                "klt": DAILY_KLT,
                "fqt": FQFQ,
                "beg": "20260101",
                "end": END_DATE,
                "lmt": "2",
            },
            eastmoney_us.HEADERS,
        ),
        Probe(
            "tencent_us",
            tencent_us.DEFAULT_BASE_URL,
            {"param": "usAAPL.OQ,day,,,2,qfq"},
            tencent_us.HEADERS,
        ),
        Probe(
            "sina_us",
            sina_us.DEFAULT_BASE_URL,
            {"symbol": "AAPL"},
            sina_us.HEADERS,
        ),
        Probe(
            "sina_futures",
            sina_futures.DEFAULT_HOST
            + sina_futures.KLINE_PATH_TEMPLATE.format(code="RB0"),
            {"symbol": "RB0"},
            sina_futures.HEADERS,
        ),
        Probe(
            "cboe_gex",
            f"{gex.DEFAULT_BASE_URL}/NVDA.json",
            {},
            gex.REQUEST_HEADERS,
        ),
        Probe(
            "binance_vision",
            f"{binance.DEFAULT_BASE_URL}{binance.KLINES_PATH}",
            {"symbol": "BTCUSDT", "interval": "1d", "limit": "2"},
            {},
        ),
        Probe("coinlore", COINLORE_URL, {}, {}),
        Probe(
            "fred",
            f"{fred.DEFAULT_BASE_URL}{fred.OBSERVATIONS_PATH}",
            {
                "series_id": "DTWEXBGS",
                "file_type": fred.FILE_TYPE,
                "sort_order": "desc",
                "limit": "1",
            },
            {},
            needs_key=True,
        ),
    )


def probe_one(
    probe: Probe,
    *,
    getter: HttpGetter = httpx_get,
    fred_key: str | None = None,
    clock: Callable[[], float] = time.perf_counter,
) -> ProbeResult:
    """跑一条探测：网络异常折成 ``ERR:<类名>``；缺 key 的条目标 ``skipped``。"""
    params = dict(probe.params)
    if probe.needs_key:
        if not fred_key:
            return ProbeResult(probe.key, SKIPPED, 0, 0, DASH, "no FRED_API_KEY")
        params["api_key"] = fred_key
    started = clock()
    try:
        status, body = getter(
            probe.url, params=params, headers=dict(probe.headers), timeout=TIMEOUT_S
        )
    except Exception as exc:  # 探测要覆盖任何网络异常，并如实记录异常类名
        elapsed = _elapsed_ms(clock() - started)
        return ProbeResult(
            probe.key, f"{ERROR_PREFIX}{type(exc).__name__}", elapsed, 0, DASH
        )
    return ProbeResult(
        probe.key,
        int(status),
        _elapsed_ms(clock() - started),
        len(body),
        head_text(body, fred_key),
    )


def probe_all(
    probes: Sequence[Probe],
    *,
    getter: HttpGetter = httpx_get,
    fred_key: str | None = None,
    clock: Callable[[], float] = time.perf_counter,
) -> tuple[ProbeResult, ...]:
    """逐条探测（顺序与清单一致，便于证据复现）。"""
    return tuple(
        probe_one(probe, getter=getter, fred_key=fred_key, clock=clock)
        for probe in probes
    )


def head_text(body: bytes, secret: str | None = None) -> str:
    """响应体前 80 字（空白压平、``secret`` 抹掉）——只留摘要，不落全文。"""
    text = body[: 4 * HEAD_CHARS].decode("utf-8", errors="replace")
    flat = " ".join(text.split())
    if secret:
        flat = flat.replace(secret, "***")
    return flat[:HEAD_CHARS]


def _elapsed_ms(seconds: float) -> int:
    return round(seconds * 1000)


def render_text(results: Sequence[ProbeResult]) -> str:
    """人读摘要：一条一行。"""
    lines = []
    for result in results:
        note = f" note={result.note}" if result.note else ""
        lines.append(
            f"{result.key} status={result.status} elapsed_ms={result.elapsed_ms} "
            f"bytes={result.bytes} head={result.head}{note}"
        )
    return "\n".join(lines)


def render_json(results: Sequence[ProbeResult], *, probed_at: str) -> str:
    """机读 JSON（键稳定、``sort_keys=True``、``json.loads`` 可回读）。"""
    payload = {
        "probed_at": probed_at,
        "results": [asdict(result) for result in results],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="GitHub Actions runner 可达性探测（9 个数据源各一次 GET）"
    )
    parser.add_argument("--out", type=Path, help="JSON 落盘路径（缺省只打摘要）")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    getter: HttpGetter = httpx_get,
    clock: Callable[[], float] = time.perf_counter,
    env: Mapping[str, str] = os.environ,
) -> int:
    """跑完 9 项探测并输出；退出码见模块 docstring。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    results = probe_all(
        build_probes(),
        getter=getter,
        fred_key=env.get(FRED_KEY_ENV) or None,
        clock=clock,
    )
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
