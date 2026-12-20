"""卡 9-21：`scripts/probe_commodity_sources.py` —— 商品真源探测（离线：注入 getter / clock）。"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import pytest

from scripts import probe_commodity_sources as probe
from structure_sentinel.services.sources import sina_futures

HTTP_OK = 200
HTTP_NOT_FOUND = 404
ELAPSED_250_MS = 250
LONG_HEAD = 500
SITE_TARGETS = ("shfe", "dce", "czce")
KLINE_TARGETS = ("113.rbm", "114.mm")


def _probe(key: str = "sina_quote", target: str = "RB0") -> probe.Probe:
    return probe.Probe(
        key=key,
        target=target,
        url="https://x.test/path",
        params={"a": "b"},
        headers={"Referer": "https://x.test/"},
    )


def _getter(
    status: int = 200, body: bytes = b"ok", calls: list[dict[str, object]] | None = None
) -> probe.HttpGetter:
    def get(
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
        timeout: float,
    ) -> tuple[int, bytes]:
        if calls is not None:
            calls.append(
                {
                    "url": url,
                    "params": dict(params),
                    "headers": dict(headers),
                    "timeout": timeout,
                }
            )
        return status, body

    return get


def _clock(values: Sequence[float]) -> Callable[[], float]:
    iterator = iter(values)
    return iterator.__next__


def _by_key() -> dict[str, list[probe.Probe]]:
    grouped: dict[str, list[probe.Probe]] = {}
    for item in probe.build_probes():
        grouped.setdefault(item.key, []).append(item)
    return grouped


# ------------------------------------------------------------------ 清单与常量


def test_build_probes_covers_six_classes_in_order() -> None:
    """6 类候选齐全且顺序固定（清单顺序 = 输出顺序，便于证据复现）。"""
    seen = tuple(dict.fromkeys(item.key for item in probe.build_probes()))
    assert seen == probe.PROBE_CLASSES


def test_build_probes_sina_quotes_reuse_referer_headers() -> None:
    by_key = _by_key()
    (quote,) = by_key["sina_quote"]
    assert quote.url == "https://hq.sinajs.cn/list=RB0,M0"
    assert quote.params == {}
    assert quote.headers == sina_futures.HEADERS
    (month,) = by_key["multi_month"]
    assert month.url == "https://hq.sinajs.cn/list=RB2605,M2605"
    assert month.headers["Referer"] == "https://finance.sina.com.cn/"


def test_build_probes_exchange_and_receipt_cover_three_sites() -> None:
    by_key = _by_key()
    assert tuple(item.target for item in by_key["exchange_rank"]) == SITE_TARGETS
    assert tuple(item.target for item in by_key["warehouse_receipt"]) == SITE_TARGETS
    for item in (*by_key["exchange_rank"], *by_key["warehouse_receipt"]):
        assert item.url.startswith("http")
        assert item.params == {}
        assert item.headers == {}


def test_build_probes_eastmoney_seats_uses_datacenter_report() -> None:
    (seats,) = _by_key()["eastmoney_seats"]
    assert seats.url == probe.EM_DATACENTER_URL
    assert seats.params["reportName"] == probe.SEAT_REPORT
    assert seats.headers == probe.EM_HEADERS


def test_build_probes_eastmoney_kline_probes_both_secids() -> None:
    kline = _by_key()["eastmoney_kline"]
    assert tuple(item.target for item in kline) == KLINE_TARGETS
    assert [item.params["secid"] for item in kline] == list(KLINE_TARGETS)
    assert all(item.url == probe.EM_KLINE_URL for item in kline)
    assert all(item.params["klt"] == probe.DAILY_KLT for item in kline)


# -------------------------------------------------------------------- probe_one


def test_probe_one_ok_records_status_bytes_elapsed_head() -> None:
    result = probe.probe_one(
        _probe(),
        getter=_getter(200, b"hello world"),
        clock=_clock([10.0, 10.012]),
    )
    assert result == probe.ProbeResult(
        key="sina_quote",
        target="RB0",
        status=200,
        elapsed_ms=12,
        bytes=11,
        head="hello world",
    )


def test_probe_one_keeps_non_200_status() -> None:
    result = probe.probe_one(_probe(), getter=_getter(HTTP_NOT_FOUND, b"not found"))
    assert result.status == HTTP_NOT_FOUND
    assert result.bytes == len(b"not found")
    assert result.head == "not found"


def test_probe_one_maps_exception_to_err_name() -> None:
    def boom(
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
        timeout: float,
    ) -> tuple[int, bytes]:
        raise TimeoutError("slow")

    result = probe.probe_one(_probe(), getter=boom, clock=_clock([1.0, 1.250]))
    assert result.status == "ERR:TimeoutError"
    assert result.elapsed_ms == ELAPSED_250_MS
    assert result.bytes == 0
    assert result.head == probe.DASH


def test_probe_one_passes_timeout_params_headers() -> None:
    calls: list[dict[str, object]] = []
    probe.probe_one(_probe(), getter=_getter(200, b"ok", calls))
    assert calls[0]["url"] == "https://x.test/path"
    assert calls[0]["params"] == {"a": "b"}
    assert calls[0]["headers"] == {"Referer": "https://x.test/"}
    assert calls[0]["timeout"] == probe.TIMEOUT_S


def test_probe_one_decodes_gbk_head() -> None:
    """新浪 hq 是 GBK：utf-8 失败要回退 gb18030（只影响 head，不影响状态码）。"""
    body = 'var hq_str_RB0="螺纹钢;2947;2951";'.encode("gbk")
    result = probe.probe_one(_probe(), getter=_getter(200, body))
    assert result.status == HTTP_OK
    assert result.head == 'var hq_str_RB0="螺纹钢;2947;2951";'


def test_probe_one_decodes_utf8_chinese_head() -> None:
    result = probe.probe_one(_probe(), getter=_getter(200, "东财席位=空".encode()))
    assert result.head == "东财席位=空"


# ------------------------------------------------------------------- head_text


def test_head_text_collapses_whitespace_and_truncates() -> None:
    body = ("line1\nline2\r\n\t" + "x" * LONG_HEAD).encode("utf-8")
    head = probe.head_text(body)
    assert "\n" not in head
    assert "\r" not in head
    assert len(head) == probe.HEAD_CHARS
    assert head.startswith("line1 line2 x")


def test_head_text_falls_back_to_gb18030() -> None:
    gbk = "新浪期货：螺纹钢 RB0 报价".encode("gbk")
    assert probe.head_text(gbk) == "新浪期货：螺纹钢 RB0 报价"


def test_head_text_replaces_undecodable_bytes() -> None:
    assert "\ufffd" in probe.head_text(b"\xff\xfe")


# ---------------------------------------------------------- probe_all / render


def test_probe_all_keeps_manifest_order() -> None:
    items = (_probe("sina_quote", "a"), _probe("multi_month", "b"))
    results = probe.probe_all(items, getter=_getter(200, b"ok"))
    assert [(item.key, item.target) for item in results] == [
        ("sina_quote", "a"),
        ("multi_month", "b"),
    ]


def test_render_json_shape_and_round_trip() -> None:
    results = (probe.ProbeResult("sina_quote", "RB0,M0", 200, 12, 11, "ok"),)
    text = probe.render_json(results, probed_at="2026-12-20T05:00:00Z")
    payload = json.loads(text)
    assert payload == {
        "probed_at": "2026-12-20T05:00:00Z",
        "results": [
            {
                "key": "sina_quote",
                "target": "RB0,M0",
                "status": 200,
                "elapsed_ms": 12,
                "bytes": 11,
                "head": "ok",
            }
        ],
    }
    assert text == json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def test_render_text_line_format() -> None:
    results = (
        probe.ProbeResult("sina_quote", "RB0,M0", 200, 12, 11, "ok"),
        probe.ProbeResult(
            "exchange_rank", "dce", "ERR:ConnectError", 250, 0, probe.DASH
        ),
    )
    lines = probe.render_text(results).splitlines()
    assert lines[0] == "sina_quote/RB0,M0 status=200 elapsed_ms=12 bytes=11 head=ok"
    assert lines[1] == (
        "exchange_rank/dce status=ERR:ConnectError elapsed_ms=250 bytes=0 head=-"
    )


# ------------------------------------------------------------------------- main


def test_main_ok_prints_summary_and_writes_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "nested" / "commodity.json"
    calls: list[dict[str, object]] = []
    code = probe.main(["--out", str(target)], getter=_getter(200, b"ok", calls))
    out = capsys.readouterr().out
    expected = len(probe.build_probes())
    assert code == probe.EXIT_OK
    assert len(out.splitlines()) == expected
    assert len(calls) == expected  # 每项一次 GET（不重试）
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert len(payload["results"]) == expected
    assert payload["results"][0]["key"] == "sina_quote"
    assert payload["results"][0]["status"] == HTTP_OK
    assert payload["probed_at"].endswith("Z")


def test_main_one_success_is_enough() -> None:
    """个别失败也算探测完成（只有全部没有 200 才判 1）。"""

    def get(
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
        timeout: float,
    ) -> tuple[int, bytes]:
        return (200, b"ok") if url == probe.EM_DATACENTER_URL else (404, b"nope")

    assert probe.main([], getter=get) == probe.EXIT_OK


def test_main_all_failed_returns_exit_1() -> None:
    def boom(
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
        timeout: float,
    ) -> tuple[int, bytes]:
        raise ConnectionError("down")

    assert probe.main([], getter=boom) == probe.EXIT_ALL_FAILED


def test_main_uses_sys_argv_when_argv_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "commodity.json"
    monkeypatch.setattr(
        sys, "argv", ["probe_commodity_sources.py", "--out", str(target)]
    )
    code = probe.main(None, getter=_getter(200, b"ok"))
    assert code == probe.EXIT_OK
    assert target.is_file()


def test_main_rejects_unknown_option() -> None:
    with pytest.raises(SystemExit) as excinfo:
        probe.main(["--nope"], getter=_getter(200, b"ok"))
    assert excinfo.value.code == probe.EXIT_INPUT_ERROR
