"""卡 9-31：`scripts/ai_report.py` —— packets → 三层 DeepSeek 调用 → 硬校验 → 落盘（替身客户端，不打网络）。"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import ai_report as script
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError
from structure_sentinel.services import ai_narrative as an
from structure_sentinel.services.sources.deepseek import (
    API_KEY_ENV,
    ChatReply,
    Citation,
    DeepseekClient,
)

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
STAMP = "2026-12-21T12:00:00Z"
AS_OF = "2026-12-21"
ONE = 1
TWO = 2
THREE = 3
FOUR = 4


def _packet(
    symbol: str = "NVDA", asset: str = "us", *, tier: str = "WAIT"
) -> dict[str, object]:
    return {
        "version": 1,
        "generated_at": STAMP,
        "asset": asset,
        "symbol": symbol,
        "bars": {
            "status": "OK",
            "fetched_at": STAMP,
            "tail": [],
            "stats": {"last_close": 100.0, "change_pct": 1.0},
        },
        "ten_layer": {
            "tier": tier,
            "decision": "WAIT_CONFIRMATION",
            "direction": "LONG",
            "gate_status": "APPROVE",
            "data_gaps": [],
            "reasoning": {},
        },
        "data_gaps": [],
    }


def _seed(
    tmp_path: Path, packets: list[dict[str, object]], *, as_of: str = AS_OF
) -> Path:
    root = tmp_path / "packets"
    root.mkdir()
    rows = []
    for index, packet in enumerate(packets):
        rel = f"row-{index}.json"
        (root / rel).write_text(
            json.dumps(packet, ensure_ascii=False), encoding="utf-8"
        )
        rows.append({"path": rel})
    manifest = {"as_of": as_of, "rows": rows}
    (root / script.MANIFEST_NAME).write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    return root


class FakeClient:
    """按序返回预设回复的替身；``Exception`` 实例会被抛出（模拟传输失败）。"""

    def __init__(self, replies: list[object]) -> None:
        self.replies = list(replies)
        self.calls: list[list[Mapping[str, str]]] = []

    def chat(self, messages: Sequence[Mapping[str, str]]) -> str:
        self.calls.append(list(messages))
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return str(item)


def _factory(client: FakeClient) -> script.ClientFactory:
    """把替身包成 ``ClientFactory``（key 被忽略）。"""

    def build(_key: str) -> script.ChatClient:
        return client

    return build


def _rows(payload: Mapping[str, object], key: str) -> list[Mapping[str, object]]:
    value = payload[key]
    assert isinstance(value, list)
    return [row for row in value if isinstance(row, Mapping)]


def _overview_reply(symbols: list[str]) -> str:
    items: list[dict[str, object]] = [
        {
            "symbol": symbol,
            "verdict": "偏多",
            "one_liner": f"{symbol} 一句话",
            "priority": 1,
            "missing_ack": [],
        }
        for symbol in symbols
    ]
    return json.dumps({"items": items}, ensure_ascii=False)


def _focus_reply(symbols: list[str]) -> str:
    items: list[dict[str, object]] = [
        {
            "symbol": symbol,
            "verdict": "偏多",
            "thesis": "论点",
            "trigger": "触发",
            "invalidation": "失效",
            "levels": {"entry": None, "stop": None, "target": None},
            "confidence": None,
            "missing_ack": [],
        }
        for symbol in symbols
    ]
    return json.dumps({"items": items}, ensure_ascii=False)


# ------------------------------------------------------------------------- helpers


def test_field_normalises_values() -> None:
    assert script._field(None) == "-"
    assert script._field("  x  ") == "x"
    assert script._field(5) == "5"
    assert script._field("   ") == "-"


def test_utc_now_is_utc_aware() -> None:
    stamp = script._utc_now()

    assert stamp.tzinfo == timezone.utc


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-12-21", True),
        ("2026-12-21T00:00:00Z", False),
        ("2026-13-01", False),
        ("", False),
    ],
)
def test_is_date(text: str, expected: bool) -> None:
    assert script._is_date(text) is expected


# --------------------------------------------------------------------- _load_packets


def test_load_packets_reads_manifest_and_packets(tmp_path: Path) -> None:
    root = _seed(tmp_path, [_packet(), _packet("MSFT")])

    packets, as_of = script._load_packets(root)

    assert [packet["symbol"] for packet in packets] == ["NVDA", "MSFT"]
    assert as_of == AS_OF


def test_load_packets_rejects_missing_manifest(tmp_path: Path) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        script._load_packets(tmp_path)

    assert excinfo.value.field == "ai_report.packets"
    assert "manifest 不存在" in excinfo.value.detail


def test_load_packets_rejects_bad_manifest_json(tmp_path: Path) -> None:
    (tmp_path / script.MANIFEST_NAME).write_text("{bad", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as excinfo:
        script._load_packets(tmp_path)

    assert excinfo.value.detail == "manifest 读不了：JSONDecodeError"


@pytest.mark.parametrize(
    ("payload", "detail"),
    [([], "manifest 必须是 JSON 对象"), ({"rows": "x"}, "manifest.rows 必须是数组")],
)
def test_load_packets_validates_manifest_shape(
    tmp_path: Path, payload: object, detail: str
) -> None:
    (tmp_path / script.MANIFEST_NAME).write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as excinfo:
        script._load_packets(tmp_path)

    assert excinfo.value.detail == detail


def test_load_packets_skips_bad_rows_and_packets(tmp_path: Path) -> None:
    root = _seed(tmp_path, [_packet()])
    (root / "broken.json").write_text("{bad", encoding="utf-8")
    (root / "list.json").write_text("[]", encoding="utf-8")
    manifest = {
        "as_of": AS_OF,
        "rows": [
            "junk",
            {"path": "  "},
            {"path": "broken.json"},
            {"path": "list.json"},
            {"path": "row-0.json"},
        ],
    }
    (root / script.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")

    packets, _ = script._load_packets(root)

    assert [packet["symbol"] for packet in packets] == ["NVDA"]


def test_load_packets_rejects_empty_result(tmp_path: Path) -> None:
    root = _seed(tmp_path, [])
    (root / script.MANIFEST_NAME).write_text(
        json.dumps({"as_of": AS_OF, "rows": []}), encoding="utf-8"
    )

    with pytest.raises(SnapshotValidationError) as excinfo:
        script._load_packets(root)

    assert excinfo.value.detail == "没有可用 packet"


# --------------------------------------------------------------------- _group_focus


def test_group_focus_orders_known_assets_then_others() -> None:
    packets = [
        _packet("ZZZ", "bonds"),
        _packet("RB", "commodity"),
        _packet("AAA", "bonds"),
        _packet("NVDA", "us"),
        _packet("ETHUSDT", "crypto"),
    ]

    grouped = script._group_focus(packets)

    assert [asset for asset, _ in grouped] == ["crypto", "us", "commodity", "bonds"]
    assert [packet["symbol"] for packet in grouped[-1][1]] == ["ZZZ", "AAA"]


# ----------------------------------------------------------- _call_layer / layers


def test_call_layer_returns_reply() -> None:
    client = FakeClient(['{"items": []}'])

    reply, error = script._call_layer(client, [{"role": "user", "content": "x"}])

    assert reply == {"items": []}
    assert error is None


def test_call_layer_converts_failure_to_text() -> None:
    client = FakeClient([DataSourceError("boom")])

    reply, error = script._call_layer(client, [{"role": "user", "content": "x"}])

    assert reply is None
    assert error == "DataSourceError: boom"


def test_call_layer_truncates_long_error() -> None:
    long_text = "x" * (script.ERROR_LIMIT + 50)
    client = FakeClient([DataSourceError(long_text)])

    _, error = script._call_layer(client, [{"role": "user", "content": "x"}])

    assert error is not None
    assert len(error) == len("DataSourceError: ") + script.ERROR_LIMIT


def test_run_layers_full_success() -> None:
    packets = [_packet("NVDA"), _packet("MSFT")]
    client = FakeClient(
        [
            _overview_reply(["NVDA", "MSFT"]),
            _focus_reply(["NVDA", "MSFT"]),
            json.dumps({"observations": ["全局观察"]}, ensure_ascii=False),
        ]
    )

    overview, focus, summary, problems = script._run_layers(
        client, packets, [("us", packets)]
    )

    assert problems == []
    overview_rows = _rows(overview, "items")
    focus_rows = _rows(focus, "groups")
    assert overview_rows[0]["symbol"] == "NVDA"
    assert focus_rows[0]["asset"] == "us"
    assert len(_rows(focus_rows[0], "items")) == TWO
    assert summary["observations"] == ["全局观察"]
    assert len(client.calls) == THREE


def test_run_layers_isolates_group_and_summary_failures() -> None:
    packets = [_packet("NVDA"), _packet("RB", "commodity")]
    client = FakeClient(
        [
            DataSourceError("overview down"),
            _focus_reply(["RB"]),
            DataSourceError("summary down"),
        ]
    )

    overview, focus, summary, problems = script._run_layers(
        client, packets, [("commodity", [packets[1]])]
    )

    assert overview["error"] == "DataSourceError: overview down"
    assert _rows(focus, "groups")[0]["error"] is None
    assert summary["error"] == "DataSourceError: summary down"
    # 卡 9-37：概览按批调用后，失败批会在 problems 里留一条（批号 / 总批数 / 错误文案）
    assert problems == ["overview: 批 1/1 失败（DataSourceError: overview down）"]


def test_run_layers_records_group_error() -> None:
    packets = [_packet("NVDA")]
    client = FakeClient(
        [
            _overview_reply(["NVDA"]),
            DataSourceError("group down"),
            json.dumps({"observations": []}),
        ]
    )

    _, focus, summary, _ = script._run_layers(client, packets, [("us", packets)])

    assert focus["groups"] == [
        {"asset": "us", "items": [], "error": "DataSourceError: group down"}
    ]
    assert summary["observations"] == []


# ------------------------------------------------------ _run_overview（卡 9-37 分批）


def test_run_overview_batches_in_order_and_merges() -> None:
    packets = [_packet("AAA"), _packet("BBB"), _packet("CCC")]
    client = FakeClient(
        [
            _overview_reply(["AAA", "BBB"]),
            _overview_reply(["CCC"]),
        ]
    )

    overview, problems = script._run_overview(client, packets, 2)

    assert problems == []
    assert overview["batches"] == TWO
    assert overview["error"] is None
    assert [row["symbol"] for row in _rows(overview, "items")] == ["AAA", "BBB", "CCC"]
    assert len(client.calls) == TWO


def test_run_overview_single_batch_failure_keeps_other_batches() -> None:
    packets = [_packet("AAA"), _packet("BBB"), _packet("CCC")]
    client = FakeClient([DataSourceError("batch down"), _overview_reply(["CCC"])])

    overview, problems = script._run_overview(client, packets, 2)

    assert overview["error"] == "DataSourceError: batch down"
    assert overview["batches"] == TWO
    assert [row["symbol"] for row in _rows(overview, "items")] == ["CCC"]
    assert problems == ["overview: 批 1/2 失败（DataSourceError: batch down）"]


def test_run_overview_all_batches_failed_reports_first_error() -> None:
    packets = [_packet("AAA"), _packet("BBB"), _packet("CCC")]
    client = FakeClient([DataSourceError("first down"), DataSourceError("second down")])

    overview, problems = script._run_overview(client, packets, 2)

    assert overview["error"] == "DataSourceError: first down"
    assert _rows(overview, "items") == []
    assert problems == [
        "overview: 批 1/2 失败（DataSourceError: first down）",
        "overview: 批 2/2 失败（DataSourceError: second down）",
    ]


def test_run_layers_batches_overview_calls() -> None:
    packets = [_packet("AAA"), _packet("BBB"), _packet("CCC")]
    client = FakeClient(
        [
            _overview_reply(["AAA", "BBB"]),
            _overview_reply(["CCC"]),
            _focus_reply(["AAA"]),
            json.dumps({"observations": []}),
        ]
    )

    overview, _focus, _summary, problems = script._run_layers(
        client, packets, [("us", packets[:1])], overview_batch=2
    )

    assert problems == []
    assert overview["batches"] == TWO
    assert len(_rows(overview, "items")) == THREE
    assert len(client.calls) == FOUR


# --------------------------------------------------------------- _all_layers_failed


def test_all_layers_failed_matrix() -> None:
    ok: dict[str, object] = {"error": None}
    bad: dict[str, object] = {"error": "x"}
    focus_bad: dict[str, object] = {"groups": [{"asset": "us", "error": "x"}]}
    focus_ok: dict[str, object] = {"groups": [{"asset": "us", "error": None}]}
    focus_empty: dict[str, object] = {"groups": []}

    assert script._all_layers_failed(bad, focus_bad, bad) is True
    assert script._all_layers_failed(ok, focus_bad, bad) is False
    assert script._all_layers_failed(bad, focus_ok, bad) is False
    assert script._all_layers_failed(bad, focus_empty, bad) is False
    assert script._all_layers_failed(bad, focus_bad, ok) is False


# ----------------------------------------------------- outputs / emit / dry-run


def test_write_outputs_default_and_override_paths(tmp_path: Path) -> None:
    result = {"packets": 1}
    args = script._parse(["--out-dir", str(tmp_path / "ai")])

    wrote = script._write_outputs(args, AS_OF, result)

    assert wrote == (
        tmp_path / "ai" / "2026-12-21.json",
        tmp_path / "ai" / "2026-12-21.md",
    )
    assert json.loads(wrote[0].read_text(encoding="utf-8")) == {"packets": 1}
    assert wrote[1].read_text(encoding="utf-8").startswith("# DeepSeek 叙事")

    override = script._parse(["--out", str(tmp_path / "custom.json")])
    wrote2 = script._write_outputs(override, AS_OF, result)

    assert wrote2 == (tmp_path / "custom.json", tmp_path / "custom.md")


def test_emit_summary_and_json(capsys: pytest.CaptureFixture[str]) -> None:
    result = {
        "packets": 2,
        "overview": {"items": [{}, {}]},
        "focus": {"groups": [{}]},
        "problems": ["p"],
    }
    args = script._parse([])
    script._emit(args, result, wrote=(Path("a.json"), Path("a.md")))
    out = capsys.readouterr().out
    assert "packets=2 overview_items=2 focus_groups=1 problems=1" in out
    assert "json=a.json" in out and "md=a.md" in out

    script._emit(script._parse(["--json"]), result, wrote=None)
    payload = json.loads(capsys.readouterr().out)
    assert payload["packets"] == TWO

    script._emit(script._parse([]), result, wrote=None)
    assert capsys.readouterr().out.strip().startswith("packets=2 overview_items=2")


def test_summary_line_tolerates_bad_shapes() -> None:
    line = script._summary_line(
        {"packets": None, "overview": "x", "focus": None, "problems": "x"}
    )

    assert line == "packets=- overview_items=0 focus_groups=0 problems=0"


def test_emit_dry_run_json_and_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _seed(tmp_path, [_packet(), _packet("MSFT")])
    packets, _ = script._load_packets(root)
    groups = script._group_focus(packets)

    rc = script._emit_dry_run(script._parse(["--dry-run", "--json"]), packets, groups)
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert payload["dry_run"] is True
    assert payload["packets"] == TWO
    assert payload["focus_calls"] == 1
    assert payload["focus"][0]["asset"] == "us"

    rc2 = script._emit_dry_run(script._parse(["--dry-run"]), packets, groups)
    text = capsys.readouterr().out
    assert rc2 == 0
    assert text.startswith("dry-run: packets=2 overview_bytes=")
    assert "  focus[us] items=2 bytes=" in text


def test_emit_dry_run_reports_overview_batches(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    packets = [_packet("AAA"), _packet("BBB"), _packet("CCC")]
    root = _seed(tmp_path, packets)
    loaded, _ = script._load_packets(root)
    groups = script._group_focus(loaded)
    args = script._parse(["--dry-run", "--json", "--overview-batch", "2"])

    rc = script._emit_dry_run(args, loaded, groups)
    payload = json.loads(capsys.readouterr().out)

    assert rc == 0
    assert payload["overview_batches"] == TWO
    assert [item["items"] for item in payload["overview_chunks"]] == [TWO, ONE]
    assert payload["overview_bytes"] == sum(
        item["bytes"] for item in payload["overview_chunks"]
    )

    rc2 = script._emit_dry_run(
        script._parse(["--dry-run", "--overview-batch", "2"]), loaded, groups
    )
    text = capsys.readouterr().out
    assert rc2 == 0
    assert "overview_batches=2" in text
    assert "  overview[1] items=2 bytes=" in text
    assert "  overview[2] items=1 bytes=" in text


def test_validate_rejects_bad_overview_batch() -> None:
    assert (
        script._validate(script._parse(["--overview-batch", "0"]))
        == f"--overview-batch 必须在 1..{script.MAX_OVERVIEW_BATCH} 之间"
    )
    assert script._validate(script._parse(["--overview-batch", "201"])) is not None
    assert (
        script._validate(
            script._parse(["--overview-batch", str(script.MAX_OVERVIEW_BATCH)])
        )
        is None
    )


# --------------------------------------------------------------- _validate / factory


def test_validate_rejects_bad_limits() -> None:
    assert (
        script._validate(script._parse(["--focus-limit", "0"]))
        == "--focus-limit 必须 ≥ 1"
    )
    assert (
        script._validate(script._parse(["--max-symbols", "0"]))
        == "--max-symbols 必须 ≥ 1"
    )
    assert script._validate(script._parse([])) is None


def test_default_factory_builds_deepseek_client() -> None:
    args = script._parse(["--model", "m1", "--api-base", "https://example.invalid"])

    client = script._default_factory(args)("sk-test")

    assert isinstance(client, DeepseekClient)


# --------------------------------------------------------------------------- main


def test_main_rejects_bad_args(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = script.main(["--focus-limit", "0", "--packets-dir", str(tmp_path)])

    assert rc == script.EXIT_INPUT_ERROR
    assert capsys.readouterr().err.strip() == "--focus-limit 必须 ≥ 1"


def test_main_reports_missing_packets_dir(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = script.main(["--packets-dir", str(tmp_path / "nope")], clock=lambda: NOW)

    assert rc == script.EXIT_INPUT_ERROR
    assert "SnapshotValidationError" in capsys.readouterr().err


def test_main_dry_run_needs_no_key_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _seed(tmp_path, [_packet()])
    out_dir = tmp_path / "ai"

    rc = script.main(
        [
            "--packets-dir",
            str(root),
            "--out-dir",
            str(out_dir),
            "--mode",
            "full",
            "--dry-run",
            "--json",
            "--max-symbols",
            "1",
        ],
        env={},
        clock=lambda: NOW,
    )

    assert rc == script.EXIT_OK
    assert json.loads(capsys.readouterr().out)["packets"] == 1
    assert not out_dir.exists()


def test_main_missing_key_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _seed(tmp_path, [_packet()])

    rc = script.main(
        ["--packets-dir", str(root), "--out-dir", str(tmp_path / "ai")],
        env={},
        clock=lambda: NOW,
    )

    assert rc == script.EXIT_INPUT_ERROR
    assert capsys.readouterr().err == f"缺少环境变量：{API_KEY_ENV}\n"


def test_main_success_writes_json_and_md(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _seed(tmp_path, [_packet()])
    out_dir = tmp_path / "ai"
    keys: list[str] = []
    client = FakeClient(
        [
            _overview_reply(["NVDA"]),
            _focus_reply(["NVDA"]),
            json.dumps({"observations": ["全局观察"]}, ensure_ascii=False),
        ]
    )

    def factory(key: str) -> script.ChatClient:
        keys.append(key)
        return client

    rc = script.main(
        ["--packets-dir", str(root), "--out-dir", str(out_dir), "--mode", "full"],
        env={API_KEY_ENV: " sk-test "},
        clock=lambda: NOW,
        client_factory=factory,
    )

    assert rc == script.EXIT_OK
    assert keys == ["sk-test"]
    payload = json.loads((out_dir / f"{AS_OF}.json").read_text(encoding="utf-8"))
    assert payload["packets"] == 1
    assert payload["overview"]["items"][0]["symbol"] == "NVDA"
    assert payload["summary"]["observations"] == ["全局观察"]
    assert payload["problems"] == []
    md = (out_dir / f"{AS_OF}.md").read_text(encoding="utf-8")
    assert "## 一、概览" in md
    assert "## 三、跨品种观察" in md
    out = capsys.readouterr().out
    assert "packets=1 overview_items=1 focus_groups=1 problems=0" in out


def test_main_json_flag_and_bad_manifest_as_of_falls_back_to_clock(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _seed(tmp_path, [_packet()], as_of="bad-date")
    out_dir = tmp_path / "ai"
    client = FakeClient(
        [
            _overview_reply(["NVDA"]),
            _focus_reply(["NVDA"]),
            json.dumps({"observations": []}),
        ]
    )

    rc = script.main(
        [
            "--packets-dir",
            str(root),
            "--out-dir",
            str(out_dir),
            "--mode",
            "full",
            "--json",
        ],
        env={API_KEY_ENV: "k"},
        clock=lambda: NOW,
        client_factory=_factory(client),
    )

    assert rc == script.EXIT_OK
    assert json.loads(capsys.readouterr().out)["packets"] == 1
    assert (out_dir / f"{AS_OF}.json").is_file()


def test_main_all_layers_failed_exits_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _seed(tmp_path, [_packet()])
    out_dir = tmp_path / "ai"
    client = FakeClient(
        [
            DataSourceError("a"),
            DataSourceError("b"),
            DataSourceError("c"),
        ]
    )

    rc = script.main(
        ["--packets-dir", str(root), "--out-dir", str(out_dir), "--mode", "full"],
        env={API_KEY_ENV: "k"},
        clock=lambda: NOW,
        client_factory=_factory(client),
    )

    assert rc == script.EXIT_ALL_FAILED
    payload = json.loads((out_dir / f"{AS_OF}.json").read_text(encoding="utf-8"))
    assert payload["overview"]["error"] == "DataSourceError: a"
    assert payload["focus"]["groups"][0]["error"] == "DataSourceError: b"
    assert payload["summary"]["error"] == "DataSourceError: c"


# ------------------------------------------------------------- 按需模式（卡 9-34）


def _missing_packet(
    symbol: str = "ETHUSDT", asset: str = "crypto"
) -> dict[str, object]:
    return {
        "version": 1,
        "generated_at": STAMP,
        "asset": asset,
        "symbol": symbol,
        "bars": {"status": "MISSING"},
        "ten_layer": "MISSING",
        "data_gaps": ["bars", "ten_layer"],
    }


def _state_path(out_dir: Path) -> Path:
    return out_dir / "2026-12-21.state.json"


def test_planned_calls_budget_matrix() -> None:
    assert script._planned_calls(0) == 0
    assert script._planned_calls(1) == 1
    assert script._planned_calls(TWO) == TWO


def test_budget_read_write_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "budget.state.json"
    state = script._read_budget(path, "2026-12-21")

    assert state == an.CallBudget(day="2026-12-21")
    script._write_budget(path, an.spend_call(state, symbols=["NVDA"], stamp="t"))
    again = script._read_budget(path, "2026-12-21")

    assert again.day == "2026-12-21"
    assert again.calls == 1
    assert dict(again.symbols) == {"NVDA": "t"}


def test_focus_mode_calls_focus_once_and_writes_state(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _seed(tmp_path, [_packet("NVDA"), _missing_packet("ETHUSDT")])
    out_dir = tmp_path / "ai"
    client = FakeClient([_focus_reply(["NVDA"])])

    rc = script.main(
        ["--packets-dir", str(root), "--out-dir", str(out_dir)],
        env={API_KEY_ENV: "k"},
        clock=lambda: NOW,
        client_factory=_factory(client),
    )

    assert rc == script.EXIT_OK
    assert len(client.calls) == ONE
    payload = json.loads((out_dir / f"{AS_OF}.json").read_text(encoding="utf-8"))
    assert payload["mode"] == an.MODE_FOCUS
    assert payload["called"] == 1
    assert payload["reason"] is None
    assert payload["focus"]["items"][0]["symbol"] == "NVDA"
    assert payload["summary"]["observations"] == []
    assert payload["skipped"] == ["ETHUSDT"]
    assert payload["table"][0] == an.TABLE_HEADER
    state = json.loads(_state_path(out_dir).read_text(encoding="utf-8"))
    assert state == {
        "version": 1,
        "day": AS_OF,
        "calls": 1,
        "symbols": {"NVDA": STAMP},
    }
    assert "packets=2 focus_items=1 skipped=1 called=1 problems=0" in (
        capsys.readouterr().out
    )


def test_focus_mode_calls_summary_only_with_two_items(tmp_path: Path) -> None:
    root = _seed(tmp_path, [_packet("NVDA"), _packet("MSFT")])
    out_dir = tmp_path / "ai"
    client = FakeClient(
        [
            _focus_reply(["NVDA", "MSFT"]),
            json.dumps({"observations": ["观察"]}, ensure_ascii=False),
        ]
    )

    rc = script.main(
        ["--packets-dir", str(root), "--out-dir", str(out_dir)],
        env={API_KEY_ENV: "k"},
        clock=lambda: NOW,
        client_factory=_factory(client),
    )

    assert rc == script.EXIT_OK
    assert len(client.calls) == TWO
    payload = json.loads((out_dir / f"{AS_OF}.json").read_text(encoding="utf-8"))
    assert payload["called"] == TWO
    assert payload["summary"]["observations"] == ["观察"]
    state = json.loads(_state_path(out_dir).read_text(encoding="utf-8"))
    assert state["calls"] == TWO


def test_focus_mode_zero_calls_when_no_focus(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _seed(tmp_path, [_missing_packet("ETHUSDT")])
    out_dir = tmp_path / "ai"
    client = FakeClient([])

    rc = script.main(
        ["--packets-dir", str(root), "--out-dir", str(out_dir)],
        env={},
        clock=lambda: NOW,
        client_factory=_factory(client),
    )

    assert rc == script.EXIT_OK
    assert client.calls == []
    payload = json.loads((out_dir / f"{AS_OF}.json").read_text(encoding="utf-8"))
    assert payload["called"] == 0
    assert payload["reason"] == "no_focus"
    assert payload["skipped"] == ["ETHUSDT"]
    assert not _state_path(out_dir).exists()
    assert "called=0" in capsys.readouterr().out


def test_focus_mode_skips_already_covered_symbols(tmp_path: Path) -> None:
    root = _seed(tmp_path, [_packet("NVDA")])
    out_dir = tmp_path / "ai"
    out_dir.mkdir()
    _state_path(out_dir).write_text(
        json.dumps(
            {"version": 1, "day": AS_OF, "calls": 1, "symbols": {"NVDA": STAMP}}
        ),
        encoding="utf-8",
    )
    client = FakeClient([])

    rc = script.main(
        ["--packets-dir", str(root), "--out-dir", str(out_dir)],
        env={},
        clock=lambda: NOW,
        client_factory=_factory(client),
    )

    assert rc == script.EXIT_OK
    assert client.calls == []
    payload = json.loads((out_dir / f"{AS_OF}.json").read_text(encoding="utf-8"))
    assert payload["called"] == 0
    assert payload["reason"] == "already_covered"


def test_focus_mode_budget_exhausted_skips_call(tmp_path: Path) -> None:
    root = _seed(tmp_path, [_packet("NVDA")])
    out_dir = tmp_path / "ai"
    out_dir.mkdir()
    _state_path(out_dir).write_text(
        json.dumps({"version": 1, "day": AS_OF, "calls": TWO, "symbols": {}}),
        encoding="utf-8",
    )
    client = FakeClient([])

    rc = script.main(
        ["--packets-dir", str(root), "--out-dir", str(out_dir)],
        env={},
        clock=lambda: NOW,
        client_factory=_factory(client),
    )

    assert rc == script.EXIT_OK
    assert client.calls == []
    payload = json.loads((out_dir / f"{AS_OF}.json").read_text(encoding="utf-8"))
    assert payload["reason"] == "budget_exhausted"
    assert payload["skipped_budget"] == ["NVDA"]


def test_focus_mode_failure_exits_1(tmp_path: Path) -> None:
    root = _seed(tmp_path, [_packet("NVDA")])
    out_dir = tmp_path / "ai"
    client = FakeClient([DataSourceError("boom")])

    rc = script.main(
        ["--packets-dir", str(root), "--out-dir", str(out_dir)],
        env={API_KEY_ENV: "k"},
        clock=lambda: NOW,
        client_factory=_factory(client),
    )

    assert rc == script.EXIT_ALL_FAILED
    payload = json.loads((out_dir / f"{AS_OF}.json").read_text(encoding="utf-8"))
    assert payload["focus"]["error"] == "DataSourceError: boom"
    assert payload["called"] == 1


def test_focus_mode_missing_key_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _seed(tmp_path, [_packet("NVDA")])

    rc = script.main(
        ["--packets-dir", str(root), "--out-dir", str(tmp_path / "ai")],
        env={},
        clock=lambda: NOW,
    )

    assert rc == script.EXIT_INPUT_ERROR
    assert capsys.readouterr().err == f"缺少环境变量：{API_KEY_ENV}\n"


def test_focus_dry_run_payload_json_and_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _seed(tmp_path, [_packet("NVDA"), _missing_packet("ETHUSDT")])
    out_dir = tmp_path / "ai"

    rc = script.main(
        [
            "--packets-dir",
            str(root),
            "--out-dir",
            str(out_dir),
            "--dry-run",
            "--json",
        ],
        env={},
        clock=lambda: NOW,
    )

    payload = json.loads(capsys.readouterr().out)
    assert rc == script.EXIT_OK
    assert payload["mode"] == an.MODE_FOCUS
    assert payload["packets"] == TWO
    assert payload["focus_items"] == 1
    assert payload["skipped_items"] == 1
    assert payload["calls_planned"] == 1
    assert payload["focus_bytes"] > 0
    assert not out_dir.exists()

    rc2 = script.main(
        ["--packets-dir", str(root), "--out-dir", str(out_dir), "--dry-run"],
        env={},
        clock=lambda: NOW,
    )
    text = capsys.readouterr().out
    assert rc2 == script.EXIT_OK
    assert text.startswith(
        "dry-run(focus): packets=2 focus_items=1 skipped_items=1 calls_planned=1"
    )


def test_focus_mode_second_run_keeps_existing_outputs(tmp_path: Path) -> None:
    root = _seed(tmp_path, [_packet("NVDA")])
    out_dir = tmp_path / "ai"
    argv = ["--packets-dir", str(root), "--out-dir", str(out_dir)]

    first = FakeClient([_focus_reply(["NVDA"])])
    script.main(
        argv,
        env={API_KEY_ENV: "k"},
        clock=lambda: NOW,
        client_factory=_factory(first),
    )
    before = (out_dir / f"{AS_OF}.json").read_text(encoding="utf-8")

    second = FakeClient([])
    rc = script.main(argv, env={}, clock=lambda: NOW, client_factory=_factory(second))

    assert rc == script.EXIT_OK
    assert second.calls == []
    assert (out_dir / f"{AS_OF}.json").read_text(encoding="utf-8") == before


# ------------------------------------------------- 卡 9-59：联网引用与 --no-web


class _EvidenceClient(FakeClient):
    """带 ``chat_with_evidence`` 的替身：每次回复都带同一引用与搜索次数（验证累加/去重）。"""

    def __init__(
        self,
        replies: list[object],
        *,
        citations: tuple[Citation, ...] = (),
        searches: int = 0,
    ) -> None:
        super().__init__(replies)
        self.citations = citations
        self.searches = searches

    def chat_with_evidence(self, messages: Sequence[Mapping[str, str]]) -> ChatReply:
        content = self.chat(messages)
        return ChatReply(
            content=content, citations=self.citations, searches=self.searches
        )


def test_citations_and_searches_accumulate_and_dedupe(tmp_path: Path) -> None:
    """两次调用各回同一引用 → searches 累加、citations 同 url 只留一条，并落进产物。"""
    root = _seed(tmp_path, [_packet("NVDA"), _packet("MSFT")])
    out_dir = tmp_path / "ai"
    citation = Citation(url="https://a.test/liq", title="清算地图")
    client = _EvidenceClient(
        [
            _focus_reply(["NVDA", "MSFT"]),
            json.dumps({"observations": ["观察"]}, ensure_ascii=False),
        ],
        citations=(citation,),
        searches=2,
    )

    rc = script.main(
        ["--packets-dir", str(root), "--out-dir", str(out_dir)],
        env={API_KEY_ENV: "k"},
        clock=lambda: NOW,
        client_factory=_factory(client),
    )

    assert rc == script.EXIT_OK
    payload = json.loads((out_dir / f"{AS_OF}.json").read_text(encoding="utf-8"))
    assert payload["web_search"] is True
    assert payload["searches"] == FOUR
    assert payload["citations"] == [{"url": "https://a.test/liq", "title": "清算地图"}]
    item = payload["focus"]["items"][0]
    assert item["bias"] == "UNKNOWN"
    assert item["evidence"] == []


def test_no_web_flag_disables_web_search_config() -> None:
    """``--no-web`` → 客户端 config 的 web_search=False（默认 True）。"""
    with_web = script._default_factory(script._parse([]))("sk-test")
    without_web = script._default_factory(script._parse(["--no-web"]))("sk-test")

    assert isinstance(with_web, DeepseekClient)
    assert isinstance(without_web, DeepseekClient)
    assert with_web._config.web_search is True
    assert without_web._config.web_search is False


def test_no_web_flag_records_web_search_false(tmp_path: Path) -> None:
    """``--no-web`` 时产物照实写 web_search=False / searches=0 / citations=[]。"""
    root = _seed(tmp_path, [_packet("NVDA")])
    out_dir = tmp_path / "ai"
    client = FakeClient([_focus_reply(["NVDA"])])

    rc = script.main(
        ["--packets-dir", str(root), "--out-dir", str(out_dir), "--no-web"],
        env={API_KEY_ENV: "k"},
        clock=lambda: NOW,
        client_factory=_factory(client),
    )

    assert rc == script.EXIT_OK
    payload = json.loads((out_dir / f"{AS_OF}.json").read_text(encoding="utf-8"))
    assert payload["web_search"] is False
    assert payload["searches"] == 0
    assert payload["citations"] == []
