"""卡 9-14：`services/daily_report.py` —— 解析 / 汇总 / 波段行 / 渲染（纯函数）。"""

from __future__ import annotations

import json

import pytest

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import daily_report as dr
from structure_sentinel.services.swing_setups import (
    evaluate_swing_setups,
    swing_metrics,
)

LLY_MCAP = 1.23708e12
LLY_MCAP_TEXT = "mcap=1237.08B"
AVGO_BARS = 400
AVGO_CLOSE = 391.05
AVGO_BBWPCT = 93.7
EMPTY_TABLES = 2
META = dr.ReportMeta(
    title="每日分析与策略日报 · 2026-12-20", generated_at="2026-12-20T02:56:02Z"
)


def bars(closes: list[float], spread: float = 1.0) -> tuple[PriceBar, ...]:
    """把收盘序列包成带上下影线的 ``PriceBar``（high/low = close ± spread）。"""
    return tuple(
        PriceBar(close=c, volume=100.0, high=c + spread, low=c - spread) for c in closes
    )


def _report(
    sections: tuple[dr.DecisionSection, ...] | None = None,
    swing: tuple[dr.SwingRow, ...] | None = None,
) -> dr.DailyReport:
    return dr.DailyReport(
        meta=META,
        sections=sections if sections is not None else (),
        swing=swing if swing is not None else (),
    )


# ---------------------------------------------------------------- parse_scan_rows


def test_parse_scan_rows_full_row() -> None:
    """完整行逐字段翻译（含 mcap 的 float → ``mcap=…B``）。"""
    rows = dr.parse_scan_rows(
        [
            {
                "rank": 13,
                "symbol": "LLY",
                "decision": "TRADE",
                "direction": "SHORT",
                "no_trade_reason": "-",
                "odds": "5.236",
                "reward_risk": "1.77",
                "market_cap_usd": LLY_MCAP,
                "error": "-",
            }
        ]
    )
    assert rows == (
        dr.DecisionRow(
            rank=13,
            symbol="LLY",
            decision="TRADE",
            direction="SHORT",
            reason="-",
            odds="5.236",
            reward_risk="1.77",
            mcap=LLY_MCAP_TEXT,
            error="-",
        ),
    )


def test_parse_scan_rows_minimal_row_defaults_to_dash() -> None:
    """只有必需键时，可选字段一律回落 ``-``。"""
    (row,) = dr.parse_scan_rows(
        [{"rank": 1, "symbol": "BTCUSDT", "decision": "NO_TRADE"}]
    )
    assert row.direction == dr.DASH
    assert row.reason == dr.DASH
    assert row.odds == dr.DASH
    assert row.reward_risk == dr.DASH
    assert row.mcap == dr.DASH
    assert row.error == dr.DASH


@pytest.mark.parametrize("payload", [{"rank": 1}, "[]", None, 3])
def test_parse_scan_rows_rejects_non_array(payload: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        dr.parse_scan_rows(payload)
    assert excinfo.value.field == "daily_report.payload"
    assert excinfo.value.detail == "扫描输出必须是 JSON 数组"


@pytest.mark.parametrize("item", [[], "row", 7, None])
def test_scan_row_must_be_object(item: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        dr.parse_scan_rows([item])
    assert excinfo.value.field == "daily_report.rows[0]"
    assert excinfo.value.detail == "每一行必须是 JSON 对象"


@pytest.mark.parametrize("rank", ["1", 1.5, True, None])
def test_scan_row_rank_must_be_int(rank: object) -> None:
    """``bool`` 也是 ``int`` 子类，必须显式拒掉。"""
    with pytest.raises(SnapshotValidationError) as excinfo:
        dr.parse_scan_rows([{"rank": rank, "symbol": "X", "decision": "TRADE"}])
    assert excinfo.value.field == "daily_report.rows[0].rank"
    assert excinfo.value.detail == "rank 必须是整数"


@pytest.mark.parametrize("symbol", ["", "   ", 5, None])
def test_scan_row_symbol_must_be_non_empty_str(symbol: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        dr.parse_scan_rows([{"rank": 1, "symbol": symbol, "decision": "TRADE"}])
    assert excinfo.value.field == "daily_report.rows[0].symbol"
    assert excinfo.value.detail == "symbol 必须是非空字符串"


@pytest.mark.parametrize("decision", ["", " ", 1, None])
def test_scan_row_decision_must_be_non_empty_str(decision: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        dr.parse_scan_rows([{"rank": 1, "symbol": "X", "decision": decision}])
    assert excinfo.value.field == "daily_report.rows[0].decision"
    assert excinfo.value.detail == "decision 必须是非空字符串"


def test_scan_row_index_is_reported() -> None:
    """错误定位带行下标（坏的是第 2 行就写 rows[1]）。"""
    good = {"rank": 1, "symbol": "A", "decision": "TRADE"}
    with pytest.raises(SnapshotValidationError) as excinfo:
        dr.parse_scan_rows([good, {"rank": 2, "symbol": "B"}])
    assert excinfo.value.field == "daily_report.rows[1].decision"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (LLY_MCAP, LLY_MCAP_TEXT),
        (1e9, "mcap=1.00B"),
        (1234.0, "mcap=0.00B"),
        (1234, dr.DASH),
        ("1234.0", dr.DASH),
        (None, dr.DASH),
        (True, dr.DASH),
    ],
)
def test_mcap_only_renders_float(value: object, expected: str) -> None:
    """市值只在是 float 时渲染（int / 字符串 / bool 不猜）。"""
    (row,) = dr.parse_scan_rows(
        [{"rank": 1, "symbol": "X", "decision": "TRADE", "market_cap_usd": value}]
    )
    assert row.mcap == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, dr.DASH),
        ("", dr.DASH),
        ("   ", dr.DASH),
        ("L5_ODDS_BELOW_THRESHOLD", "L5_ODDS_BELOW_THRESHOLD"),
        (5.236, "5.236"),
    ],
)
def test_optional_text_fields(value: object, expected: str) -> None:
    """可选文本：缺失 / 空白串 → ``-``；数值原样转文本。"""
    (row,) = dr.parse_scan_rows(
        [{"rank": 1, "symbol": "X", "decision": "TRADE", "odds": value}]
    )
    assert row.odds == expected


@pytest.mark.parametrize(
    ("key", "value", "attr"),
    [
        ("direction", "SHORT", "direction"),
        ("no_trade_reason", "L5_ODDS_BELOW_THRESHOLD", "reason"),
        ("odds", "5.236", "odds"),
        ("reward_risk", "1.77", "reward_risk"),
        ("error", "E-BOOM", "error"),
    ],
)
def test_optional_text_keys_map_one_to_one(key: str, value: str, attr: str) -> None:
    """每个可选键各自映射到对应字段（键写错不能静默变 ``-`` 还通过）。"""
    (row,) = dr.parse_scan_rows(
        [{"rank": 1, "symbol": "X", "decision": "TRADE", key: value}]
    )
    assert getattr(row, attr) == value
    for other in ("direction", "reason", "odds", "reward_risk", "error"):
        if other != attr:
            assert getattr(row, other) == dr.DASH


# ------------------------------------------------------------ summarize_decisions


def test_summarize_decisions_counts() -> None:
    rows = (
        dr.DecisionRow(rank=1, symbol="A", decision="TRADE"),
        dr.DecisionRow(rank=2, symbol="B", decision="ERROR"),
        dr.DecisionRow(rank=3, symbol="C", decision="WAIT_CONFIRMATION"),
    )
    assert dr.summarize_decisions(rows) == "scanned=3 ok=2 error=1 trade=1"


def test_summarize_decisions_empty() -> None:
    assert dr.summarize_decisions(()) == "scanned=0 ok=0 error=0 trade=0"


# ------------------------------------------------------------- swing_row / 失败行


def test_swing_row_matches_915_metrics() -> None:
    """波段行就是 9-15 的指标 + setup（逐字段相等，不另立口径）。

    用 210 根序列让 SMA20/50/200、RSI、ATR、量比、BBW 分位**全部非 None**，
    否则「某字段被替换成 None」的变异体与真实输出无从区分。
    """
    series = bars([100.0 + i * 0.1 for i in range(210)])
    row = dr.swing_row("CRYPTO", "TESTUSDT", series)
    metrics = swing_metrics(series)
    hits = evaluate_swing_setups(series)
    assert row.group == "CRYPTO"
    assert row.symbol == "TESTUSDT"
    assert row.bars == len(series)
    assert row.close == metrics.close
    assert row.sma20 == metrics.sma20
    assert row.sma50 == metrics.sma50
    assert row.sma200 == metrics.sma200
    assert row.rsi14 == metrics.rsi14
    assert row.rsi2 == metrics.rsi2
    assert row.atr_pct == metrics.atr_pct
    assert row.volume_ratio == metrics.volume_ratio
    assert row.compression_percentile == metrics.compression_percentile
    assert row.hits == tuple(f"{hit.name}/{hit.direction}" for hit in hits)
    assert row.error is None
    for value in (
        row.sma20,
        row.sma50,
        row.sma200,
        row.rsi14,
        row.rsi2,
        row.atr_pct,
        row.volume_ratio,
        row.compression_percentile,
    ):
        assert value is not None


def test_swing_row_hit_format() -> None:
    """命中格式 ``NAME/DIRECTION``（唐奇安突破做多）。"""
    closes = [100 + i * 0.1 for i in range(60)] + [110.0]
    row = dr.swing_row("US_STOCK", "AVGO", bars(closes))
    assert "DONCHIAN_BREAKOUT/LONG" in row.hits


def test_failure_swing_row_only_carries_error() -> None:
    row = dr.failure_swing_row("FUTURES", "RB", "DataSourceError: boom")
    assert row.group == "FUTURES"
    assert row.symbol == "RB"
    assert row.bars == 0
    assert row.error == "DataSourceError: boom"
    assert row.close is None
    assert row.hits == ()


# ----------------------------------------------------------------- render_markdown


def _decision_section() -> dr.DecisionSection:
    rows = (
        dr.DecisionRow(
            rank=13,
            symbol="LLY",
            decision="TRADE",
            direction="SHORT",
            odds="5.236",
            reward_risk="1.77",
            mcap=LLY_MCAP_TEXT,
        ),
        dr.DecisionRow(
            rank=7, symbol="SPCX", decision="ERROR", error="bars: 只有 132 根日线"
        ),
    )
    return dr.DecisionSection(
        title="美股 Top-20（东财市值榜 → 日线）",
        rows=rows,
        summary=dr.summarize_decisions(rows),
    )


def _swing_rows() -> tuple[dr.SwingRow, ...]:
    return (
        dr.SwingRow(
            group="US_STOCK",
            symbol="AVGO",
            bars=AVGO_BARS,
            close=AVGO_CLOSE,
            sma20=332.55,
            sma50=334.77,
            sma200=368.24,
            rsi14=73.4,
            rsi2=100.0,
            atr_pct=4.69,
            volume_ratio=2.64,
            compression_percentile=AVGO_BBWPCT,
            hits=("DONCHIAN_BREAKOUT/LONG",),
        ),
        dr.SwingRow(
            group="US_STOCK",
            symbol="SQUEEZE",
            bars=400,
            close=1.0,
            hits=("A/LONG", "B/SHORT"),
        ),
        dr.failure_swing_row("FUTURES", "RB", "DataSourceError: boom"),
    )


def test_render_markdown_structure() -> None:
    """整份 Markdown **逐字相等**（空行 / 标题 / 顺序任一被改动都会红）。"""
    report = _report(sections=(_decision_section(),), swing=_swing_rows())
    expected = "\n".join(
        [
            "# 每日分析与策略日报 · 2026-12-20",
            "",
            "- 生成时间（UTC）：2026-12-20T02:56:02Z",
            "",
            "## 一、结构快照（引擎十层）",
            "",
            "### 1) 美股 Top-20（东财市值榜 → 日线）",
            "",
            dr.DECISION_HEADER,
            dr.DECISION_RULE,
            "| 13 | LLY | TRADE | SHORT | - | 5.236 | 1.77 | mcap=1237.08B | - |",
            "| 7 | SPCX | ERROR | - | - | - | - | - | bars: 只有 132 根日线 |",
            "- scanned=2 ok=1 error=1 trade=1",
            "",
            "## 二、日线波段 setup（卡 9-15）",
            "",
            dr.SWING_HEADER,
            dr.SWING_RULE,
            (
                f"| US_STOCK | AVGO | {AVGO_BARS} | {AVGO_CLOSE} | 332.55 | 334.77 "
                "| 368.24 | 73.4 | 100.0 | 4.69 | 2.64 | 93.7 "
                "| DONCHIAN_BREAKOUT/LONG | - |"
            ),
            (
                f"| US_STOCK | SQUEEZE | {AVGO_BARS} | 1 | - | - | - | - | - | - | - | - "
                "| A/LONG; B/SHORT | - |"
            ),
            (
                "| FUTURES | RB | 0 | - | - | - | - | - | - | - | - | - | - "
                "| DataSourceError: boom |"
            ),
            "",
            "## 三、缺口与免责",
            "",
            *(f"- {note}" for note in dr.DISCLAIMER_LINES),
        ]
    )
    assert dr.render_markdown(report) == expected


def test_render_markdown_section_error_skips_table() -> None:
    """段失败只写失败行，不画结构表（波段段空表仍要写「无行」）——逐字相等。"""
    section = dr.DecisionSection(title="加密 Top-10", error="exit=1")
    expected = "\n".join(
        [
            "# 每日分析与策略日报 · 2026-12-20",
            "",
            "- 生成时间（UTC）：2026-12-20T02:56:02Z",
            "",
            "## 一、结构快照（引擎十层）",
            "",
            "### 1) 加密 Top-10",
            "",
            "- 本段失败：exit=1",
            "",
            "## 二、日线波段 setup（卡 9-15）",
            "",
            dr.EMPTY_TABLE,
            "",
            "## 三、缺口与免责",
            "",
            *(f"- {note}" for note in dr.DISCLAIMER_LINES),
        ]
    )
    assert dr.render_markdown(_report(sections=(section,))) == expected


def test_render_markdown_empty_rows_and_empty_swing() -> None:
    section = dr.DecisionSection(
        title="美股 Top-20", summary="scanned=0 ok=0 error=0 trade=0"
    )
    text = dr.render_markdown(_report(sections=(section,)))
    assert text.count(dr.EMPTY_TABLE) == EMPTY_TABLES
    assert "- scanned=0 ok=0 error=0 trade=0" in text


def test_render_markdown_escapes_pipes_and_newlines() -> None:
    """单元里的 ``|`` 与换行会断表，必须转义 / 压平。"""
    row = dr.DecisionRow(
        rank=1, symbol="A|B\nC\rD", decision="TRADE", reason="line1\nline2"
    )
    section = dr.DecisionSection(title="X", rows=(row,), summary="s")
    text = dr.render_markdown(_report(sections=(section,)))
    assert "| 1 | A\\|B C D | TRADE | - | line1 line2 |" in text


def test_render_markdown_two_sections_are_numbered() -> None:
    first = dr.DecisionSection(title="加密 Top-10", summary="s1")
    second = dr.DecisionSection(title="美股 Top-20", summary="s2")
    text = dr.render_markdown(_report(sections=(first, second)))
    assert "### 1) 加密 Top-10" in text
    assert "### 2) 美股 Top-20" in text


# --------------------------------------------------------------------- render_json


def test_render_json_round_trip() -> None:
    report = _report(sections=(_decision_section(),), swing=_swing_rows())
    text = dr.render_json(report)
    assert "每日分析与策略日报" in text  # ensure_ascii=False
    payload = json.loads(text)
    assert payload["meta"] == {"title": META.title, "generated_at": META.generated_at}
    assert payload["notes"] == list(dr.DISCLAIMER_LINES)
    assert len(payload["sections"]) == 1
    section = payload["sections"][0]
    assert section["title"] == "美股 Top-20（东财市值榜 → 日线）"
    assert section["summary"] == "scanned=2 ok=1 error=1 trade=1"
    assert section["error"] is None
    assert section["rows"][0] == {
        "rank": 13,
        "symbol": "LLY",
        "decision": "TRADE",
        "direction": "SHORT",
        "reason": "-",
        "odds": "5.236",
        "reward_risk": "1.77",
        "mcap": LLY_MCAP_TEXT,
        "error": "-",
    }
    assert section["rows"][1]["error"] == "bars: 只有 132 根日线"
    avgo = payload["swing"][0]
    assert avgo["hits"] == ["DONCHIAN_BREAKOUT/LONG"]
    assert avgo["bars"] == AVGO_BARS
    assert avgo["close"] == AVGO_CLOSE
    assert avgo["compression_percentile"] == AVGO_BBWPCT
    assert payload["swing"][1]["hits"] == ["A/LONG", "B/SHORT"]
    assert payload["swing"][2]["error"] == "DataSourceError: boom"
    # 键排序 + 缩进 + 非 ASCII 原样：与 re-dump 逐字相同（杀 sort_keys / ensure_ascii 变异）
    assert text == json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def test_render_json_swing_error_row_is_nullable() -> None:
    row = dr.failure_swing_row("FUTURES", "RB", "boom")
    payload = json.loads(dr.render_json(_report(swing=(row,))))
    assert payload["sections"] == []
    assert payload["swing"] == [
        {
            "group": "FUTURES",
            "symbol": "RB",
            "bars": 0,
            "close": None,
            "sma20": None,
            "sma50": None,
            "sma200": None,
            "rsi14": None,
            "rsi2": None,
            "atr_pct": None,
            "volume_ratio": None,
            "compression_percentile": None,
            "hits": [],
            "error": "boom",
        }
    ]


def test_render_json_section_error_is_carried() -> None:
    section = dr.DecisionSection(title="加密 Top-10", error="exit=1")
    payload = json.loads(dr.render_json(_report(sections=(section,))))
    assert payload["sections"] == [
        {"title": "加密 Top-10", "summary": dr.DASH, "error": "exit=1", "rows": []}
    ]
