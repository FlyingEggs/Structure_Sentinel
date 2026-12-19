"""卡 8-16：FINRA 每日卖空量（日文件解析 / 客户端 / 镜像读取）。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.finra import (
    DAILY_HEADER,
    MIRROR_HEADERS,
    MIRROR_URL,
    REQUEST_HEADERS,
    FinraMirrorClient,
    FinraShortVolumeClient,
    MirrorPayload,
    ShortVolumeFact,
    ShortVolumeRow,
    mirror_url,
    parse_daily_file,
    parse_mirror,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "finra_cnms_sample.txt"
DAY = date(2026, 12, 17)
SAMPLE_ROWS = (
    ShortVolumeRow(
        day="2026-12-17",
        symbol="NVDA",
        short_volume=1_200_000.0,
        short_exempt_volume=5_000.0,
        total_volume=3_000_000.0,
        short_ratio=0.4,
    ),
    ShortVolumeRow(
        day="2026-12-17",
        symbol="MSFT",
        short_volume=800_000.0,
        short_exempt_volume=0.0,
        total_volume=1_600_000.0,
        short_ratio=0.5,
    ),
    ShortVolumeRow(
        day="2026-12-17",
        symbol="ZERO",
        short_volume=0.0,
        short_exempt_volume=0.0,
        total_volume=0.0,
        short_ratio=None,
    ),
)


class _TextTransport:
    """返回固定文本的假传输（实现 HttpTextTransport）。"""

    def __init__(self, text: str) -> None:
        self._text = text
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        self.calls.append((url, dict(params), dict(headers)))
        return self._text


class _JsonTransport:
    """返回固定 payload 的假传输（实现 HttpTransport）。"""

    def __init__(self, payload: Mapping[str, Any]) -> None:
        self._payload = payload
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls.append((url, dict(params), dict(headers)))
        return self._payload


def _daily(*rows: str) -> str:
    return "\n".join([DAILY_HEADER, *rows]) + "\n"


# —— parse_daily_file ——————————————————————————————————————————————————


def test_fixture_daily_file_parses_exactly() -> None:
    """真格式 fixture 逐字段相等（total=0 的行 short_ratio 为 None）。"""
    assert parse_daily_file(FIXTURE.read_text(encoding="utf-8")) == SAMPLE_ROWS


def test_blank_lines_are_ignored() -> None:
    """空行被忽略（不报错、不产出行）。"""
    text = "\n" + _daily("20261217|NVDA|1|0|2|CNMS") + "\n"

    rows = parse_daily_file(text)

    assert len(rows) == 1
    assert rows[0].symbol == "NVDA"


def test_tiny_positive_total_volume_still_gives_ratio() -> None:
    """total 在 (0, 1] 也是合法总量（只有 <= 0 才判 None，不是 <= 1）。"""
    rows = parse_daily_file(_daily("20261217|NVDA|0.25|0|0.5|CNMS"))

    assert rows[0].short_ratio == pytest.approx(0.5)


@pytest.mark.parametrize("text", ["", "Date|Symbol\n20261217|NVDA\n"])
def test_bad_or_missing_header_is_rejected(text: str) -> None:
    """表头必须逐字相符（空文件 / 错表头都报错）。"""
    with pytest.raises(DataSourceError) as error:
        parse_daily_file(text)

    assert str(error.value) == f"finra 日文件表头不符（期望 {DAILY_HEADER}）"


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("20261217|NVDA|1|2|3", "finra 第 2 行 必须是 6 列"),
        ("20261301|NVDA|1|0|2|CNMS", "finra 第 2 行 日期不合法：20261301"),
        ("20261217||1|0|2|CNMS", "finra 第 2 行 缺 symbol 或 market"),
        ("20261217|NVDA|1|0|2|", "finra 第 2 行 缺 symbol 或 market"),
        ("20261217|NVDA|x|0|2|CNMS", "finra 第 2 行 ShortVolume 必须是数字"),
        ("20261217|NVDA|1|x|2|CNMS", "finra 第 2 行 ShortExemptVolume 必须是数字"),
        ("20261217|NVDA|1|0|x|CNMS", "finra 第 2 行 TotalVolume 必须是数字"),
        ("20261217|NVDA|1|-1|2|CNMS", "finra 第 2 行 ShortExemptVolume 不能为负"),
    ],
)
def test_bad_daily_rows_are_rejected(row: str, message: str) -> None:
    """坏行 → 精确错误（带 1 起算行号与列名）。"""
    with pytest.raises(DataSourceError) as error:
        parse_daily_file(_daily(row))

    assert str(error.value) == message


# —— FinraShortVolumeClient ————————————————————————————————————————————


def test_client_builds_daily_url_and_headers() -> None:
    """URL 用 YYYYMMDD；请求头逐字；返回解析后的行。"""
    transport = _TextTransport(FIXTURE.read_text(encoding="utf-8"))

    rows = FinraShortVolumeClient(transport).fetch_daily(DAY)

    assert rows == SAMPLE_ROWS
    assert transport.calls == [
        (
            "https://cdn.finra.org/equity/regsho/daily/CNMSshvol20261217.txt",
            {},
            dict(REQUEST_HEADERS),
        )
    ]


def test_client_url_template_can_be_overridden() -> None:
    """url_template 可覆盖（镜像 / 测试）。"""
    transport = _TextTransport(_daily("20261217|NVDA|1|0|2|CNMS"))

    FinraShortVolumeClient(
        transport, url_template="https://finra.local/{day}.txt"
    ).fetch_daily(DAY)

    assert transport.calls[0][0] == "https://finra.local/20261217.txt"


# —— 镜像：mirror_url / parse_mirror / FinraMirrorClient ————————————————————


def test_mirror_url_defaults_and_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """缺省 = MIRROR_URL；env FINRA_MIRROR_URL 优先。"""
    monkeypatch.delenv("FINRA_MIRROR_URL", raising=False)
    assert mirror_url() == MIRROR_URL
    monkeypatch.setenv("FINRA_MIRROR_URL", "https://mirror.local/latest.json")
    assert mirror_url() == "https://mirror.local/latest.json"


def test_parse_mirror_returns_uppercased_facts() -> None:
    """symbol 键统一大写；字段逐项相等；short_ratio 可为 null。"""
    payload = {
        "date": "2026-12-17",
        "symbols": {
            "nvda": {
                "short_volume": 1_200_000.0,
                "short_exempt_volume": 5_000.0,
                "total_volume": 3_000_000.0,
                "short_ratio": 0.4,
            },
            "MSFT": {
                "short_volume": 0.0,
                "short_exempt_volume": 0.0,
                "total_volume": 0.0,
                "short_ratio": None,
            },
        },
    }

    mirror = parse_mirror(payload)

    assert mirror == MirrorPayload(
        day="2026-12-17",
        symbols={
            "NVDA": ShortVolumeFact(
                short_volume=1_200_000.0,
                short_exempt_volume=5_000.0,
                total_volume=3_000_000.0,
                short_ratio=0.4,
            ),
            "MSFT": ShortVolumeFact(
                short_volume=0.0,
                short_exempt_volume=0.0,
                total_volume=0.0,
                short_ratio=None,
            ),
        },
    )


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({}, "finra 镜像 date 必须是 YYYY-MM-DD 字符串"),
        ({"date": "20261217"}, "finra 镜像 date 必须是 YYYY-MM-DD 字符串"),
        ({"date": "2026-13-01"}, "finra 镜像 date 必须是 YYYY-MM-DD 字符串"),
        ({"date": "2026-12-17", "symbols": []}, "finra 镜像 symbols 必须是对象"),
        (
            {"date": "2026-12-17", "symbols": {"NVDA": 1}},
            "finra 镜像 symbols.NVDA 必须是 JSON 对象",
        ),
        (
            {
                "date": "2026-12-17",
                "symbols": {
                    "NVDA": {
                        "short_volume": "1",
                        "short_exempt_volume": 0,
                        "total_volume": 2,
                    }
                },
            },
            "finra 镜像 symbols.NVDA.short_volume 必须是数字",
        ),
        (
            {
                "date": "2026-12-17",
                "symbols": {
                    "NVDA": {
                        "short_volume": 1,
                        "short_exempt_volume": "x",
                        "total_volume": 2,
                    }
                },
            },
            "finra 镜像 symbols.NVDA.short_exempt_volume 必须是数字",
        ),
        (
            {
                "date": "2026-12-17",
                "symbols": {
                    "NVDA": {
                        "short_volume": 1,
                        "short_exempt_volume": 0,
                        "total_volume": "x",
                    }
                },
            },
            "finra 镜像 symbols.NVDA.total_volume 必须是数字",
        ),
        (
            {
                "date": "2026-12-17",
                "symbols": {
                    "NVDA": {
                        "short_volume": 1,
                        "short_exempt_volume": 0,
                        "total_volume": 2,
                        "short_ratio": "x",
                    }
                },
            },
            "finra 镜像 symbols.NVDA.short_ratio 必须是数字或 null",
        ),
    ],
)
def test_bad_mirror_payloads_are_rejected(
    payload: Mapping[str, Any], message: str
) -> None:
    """坏镜像结构 → 精确错误消息。"""
    with pytest.raises(DataSourceError) as error:
        parse_mirror(payload)

    assert str(error.value) == message


def test_mirror_client_uses_default_url_and_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """默认读 MIRROR_URL 且带 JSON Accept 头。"""
    monkeypatch.delenv("FINRA_MIRROR_URL", raising=False)
    transport = _JsonTransport({"date": "2026-12-17", "symbols": {}})

    mirror = FinraMirrorClient(transport).fetch_latest()

    assert mirror == MirrorPayload(day="2026-12-17", symbols={})
    assert transport.calls == [(MIRROR_URL, {}, dict(MIRROR_HEADERS))]


def test_mirror_client_accepts_explicit_url() -> None:
    """显式 url 覆盖默认值。"""
    transport = _JsonTransport({"date": "2026-12-17", "symbols": {}})

    FinraMirrorClient(transport, url="https://mirror.local/x.json").fetch_latest()

    assert transport.calls[0][0] == "https://mirror.local/x.json"
