"""卡 9-16：`scripts/probe_sources.py` —— runner 可达性探测（离线：注入 getter / clock）。"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import pytest

from scripts import probe_sources as probe
from structure_sentinel.services.sources import (
    binance,
    eastmoney_us,
    fred,
    gex,
    sina_futures,
    sina_us,
    tencent_us,
)

HTTP_OK = 200
HTTP_FORBIDDEN = 403
ELAPSED_250_MS = 250
EXPECTED_KEYS = (
    "eastmoney_rank",
    "eastmoney_kline",
    "tencent_us",
    "sina_us",
    "sina_futures",
    "cboe_gex",
    "binance_vision",
    "coinlore",
    "fred",
)
LONG_HEAD = 500
SECRET = "s3cret-key-value"


def _probe(key: str, *, needs_key: bool = False) -> probe.Probe:
    return probe.Probe(
        key=key,
        url="https://x.test/path",
        params={"a": "b"},
        headers={"User-Agent": "probe"},
        needs_key=needs_key,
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
            calls.append({"url": url, "params": dict(params), "timeout": timeout})
        return status, body

    return get


def _clock(values: Sequence[float]) -> Callable[[], float]:
    iterator = iter(values)
    return iterator.__next__


# ------------------------------------------------------------------ 清单与常量


def test_build_probes_lists_nine_and_reuses_source_constants() -> None:
    """9 项清单齐全，且 URL 全部与 sources 常量一致（防手抄漂移）。"""
    probes = probe.build_probes()
    assert tuple(item.key for item in probes) == EXPECTED_KEYS
    by_key = {item.key: item for item in probes}
    assert by_key["eastmoney_rank"].url == eastmoney_us.DEFAULT_RANK_URL
    assert by_key["eastmoney_kline"].url == eastmoney_us.DEFAULT_KLINE_URL
    assert by_key["tencent_us"].url == tencent_us.DEFAULT_BASE_URL
    assert by_key["sina_us"].url == sina_us.DEFAULT_BASE_URL
    assert by_key["sina_futures"].url.startswith(sina_futures.DEFAULT_HOST)
    assert by_key["cboe_gex"].url.startswith(gex.DEFAULT_BASE_URL)
    assert by_key["binance_vision"].url.startswith(binance.DEFAULT_BASE_URL)
    assert by_key["coinlore"].url == probe.COINLORE_URL
    assert by_key["fred"].url.startswith(fred.DEFAULT_BASE_URL)
    assert [item.key for item in probes if item.needs_key] == ["fred"]


# -------------------------------------------------------------------- probe_one


def test_probe_one_ok_records_status_bytes_elapsed_head() -> None:
    result = probe.probe_one(
        _probe("demo"),
        getter=_getter(200, b"hello world"),
        clock=_clock([10.0, 10.012]),
    )
    assert result == probe.ProbeResult(
        key="demo", status=200, elapsed_ms=12, bytes=11, head="hello world"
    )


def test_probe_one_keeps_non_200_status() -> None:
    result = probe.probe_one(
        _probe("demo"), getter=_getter(HTTP_FORBIDDEN, b"forbidden")
    )
    assert result.status == HTTP_FORBIDDEN
    assert result.bytes == len(b"forbidden")
    assert result.head == "forbidden"


def test_probe_one_maps_exception_to_err_name() -> None:
    def boom(
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
        timeout: float,
    ) -> tuple[int, bytes]:
        raise TimeoutError("slow")

    result = probe.probe_one(_probe("demo"), getter=boom, clock=_clock([1.0, 1.250]))
    assert result.status == "ERR:TimeoutError"
    assert result.elapsed_ms == ELAPSED_250_MS
    assert result.bytes == 0
    assert result.head == probe.DASH


def test_probe_one_passes_timeout_and_params() -> None:
    calls: list[dict[str, object]] = []
    probe.probe_one(_probe("demo"), getter=_getter(200, b"ok", calls))
    assert calls[0]["params"] == {"a": "b"}
    assert calls[0]["timeout"] == probe.TIMEOUT_S


# ------------------------------------------------------------------- head_text


def test_head_text_collapses_whitespace_and_truncates() -> None:
    body = ("line1\nline2\r\n\t" + "x" * LONG_HEAD).encode("utf-8")
    head = probe.head_text(body)
    assert "\n" not in head
    assert "\r" not in head
    assert len(head) == probe.HEAD_CHARS
    assert head.startswith("line1 line2 x")


def test_head_text_scrubs_secret() -> None:
    body = f"key={SECRET}&ok=1".encode()
    head = probe.head_text(body, SECRET)
    assert SECRET not in head
    assert "***" in head


def test_head_text_without_secret_unchanged() -> None:
    assert probe.head_text(b"plain body") == "plain body"


# ------------------------------------------------------------------------ fred


def test_fred_without_key_is_skipped_and_never_called() -> None:
    calls: list[dict[str, object]] = []
    result = probe.probe_one(
        _probe("fred", needs_key=True),
        getter=_getter(200, b"{}", calls),
        fred_key=None,
    )
    assert result.status == probe.SKIPPED
    assert result.note == "no FRED_API_KEY"
    assert result.elapsed_ms == 0
    assert calls == []


def test_fred_with_key_passes_api_key_and_scrubs_echo() -> None:
    calls: list[dict[str, object]] = []
    body = f'{{"echo":"{SECRET}"}}'.encode()
    result = probe.probe_one(
        _probe("fred", needs_key=True),
        getter=_getter(200, body, calls),
        fred_key=SECRET,
    )
    params = calls[0]["params"]
    assert isinstance(params, dict)
    assert params["api_key"] == SECRET
    assert params["a"] == "b"
    assert SECRET not in result.head
    assert result.status == HTTP_OK


# ---------------------------------------------------------- probe_all / render


def test_probe_all_keeps_manifest_order() -> None:
    items = (_probe("first"), _probe("second"))
    results = probe.probe_all(items, getter=_getter(200, b"ok"))
    assert [item.key for item in results] == ["first", "second"]


def test_render_json_shape_and_round_trip() -> None:
    results = (
        probe.ProbeResult("a", 200, 5, 2, "ok"),
        probe.ProbeResult("fred", probe.SKIPPED, 0, 0, probe.DASH, "no FRED_API_KEY"),
    )
    text = probe.render_json(results, probed_at="2026-12-21T00:00:00Z")
    payload = json.loads(text)
    assert payload == {
        "probed_at": "2026-12-21T00:00:00Z",
        "results": [
            {
                "key": "a",
                "status": 200,
                "elapsed_ms": 5,
                "bytes": 2,
                "head": "ok",
                "note": None,
            },
            {
                "key": "fred",
                "status": "skipped",
                "elapsed_ms": 0,
                "bytes": 0,
                "head": "-",
                "note": "no FRED_API_KEY",
            },
        ],
    }
    assert text == json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def test_render_text_has_note_only_when_present() -> None:
    results = (
        probe.ProbeResult("a", 200, 5, 2, "ok"),
        probe.ProbeResult("fred", probe.SKIPPED, 0, 0, probe.DASH, "no FRED_API_KEY"),
    )
    lines = probe.render_text(results).splitlines()
    assert lines[0] == "a status=200 elapsed_ms=5 bytes=2 head=ok"
    assert lines[1] == (
        "fred status=skipped elapsed_ms=0 bytes=0 head=- note=no FRED_API_KEY"
    )


# ------------------------------------------------------------------------- main


def test_main_ok_prints_summary_and_writes_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "nested" / "latest.json"
    code = probe.main(["--out", str(target)], getter=_getter(200, b"ok"), env={})
    out = capsys.readouterr().out
    assert code == probe.EXIT_OK
    assert len(out.splitlines()) == len(EXPECTED_KEYS)
    assert "fred status=skipped" in out
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert len(payload["results"]) == len(EXPECTED_KEYS)
    assert payload["results"][0]["status"] == HTTP_OK


def test_main_reads_fred_key_from_env() -> None:
    calls: list[dict[str, object]] = []
    code = probe.main(
        [], getter=_getter(200, b"ok", calls), env={probe.FRED_KEY_ENV: SECRET}
    )
    assert code == probe.EXIT_OK
    fred_calls = [
        call
        for call in calls
        if isinstance(call["params"], dict) and "api_key" in call["params"]
    ]
    assert len(fred_calls) == 1
    params = fred_calls[0]["params"]
    assert isinstance(params, dict)
    assert params["api_key"] == SECRET


def test_main_all_failed_returns_exit_1() -> None:
    def boom(
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
        timeout: float,
    ) -> tuple[int, bytes]:
        raise ConnectionError("down")

    code = probe.main([], getter=boom, env={})
    assert code == probe.EXIT_ALL_FAILED


def test_main_uses_sys_argv_when_argv_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "latest.json"
    monkeypatch.setattr(sys, "argv", ["probe_sources.py", "--out", str(target)])
    code = probe.main(None, getter=_getter(200, b"ok"), env={})
    assert code == probe.EXIT_OK
    assert target.is_file()
