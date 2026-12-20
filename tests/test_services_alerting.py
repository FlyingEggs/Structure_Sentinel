"""卡 9-22：`services/alerting.py` —— tier 跃迁判定 / 邮件渲染 / state 读写（纯函数）。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import alerting as al
from structure_sentinel.services.watchlist_report import WATCHLIST_NOTES

NOW = datetime(2026, 12, 20, 5, 0, 0, tzinfo=timezone.utc)
STAMP = "2026-12-20T05:00:00Z"
COOLDOWN = 120
TWO_EVENTS = 2


def _row(instrument: str, tier: str, **extra: object) -> al.MonitorRow:
    return al.MonitorRow(instrument=instrument, tier=tier, **extra)  # type: ignore[arg-type]  # reason: 测试里按 kwargs 传可选字段


def _payload_row() -> dict[str, object]:
    return {
        "instrument": "nvda",
        "tier": "TRADE",
        "decision": "TRADE",
        "direction": "LONG",
        "entry": 140.0,
        "stop_loss": 132.0,
        "take_profit": 152.0,
        "reward_risk": 1.5,
        "risk_pct": 5.71,
        "reward_pct": 8.57,
        "gate_status": "APPROVE",
        "gate_reason": "APPROVED",
        "data_gaps": ["macro"],
        "notes": ["l2"],
        "error": None,
    }


# ------------------------------------------------------------------ parse_rows


def test_parse_rows_full_row() -> None:
    rows = al.parse_rows({"instruments": [_payload_row()]})
    assert rows == (
        al.MonitorRow(
            instrument="nvda",
            tier="TRADE",
            decision="TRADE",
            direction="LONG",
            entry=140.0,
            stop_loss=132.0,
            take_profit=152.0,
            reward_risk=1.5,
            risk_pct=5.71,
            reward_pct=8.57,
            gate_status="APPROVE",
            gate_reason="APPROVED",
            data_gaps=("macro",),
            notes=("l2",),
            error=None,
        ),
    )


def test_parse_rows_minimal_row_defaults() -> None:
    (row,) = al.parse_rows({"instruments": [{"instrument": "btc", "tier": "WAIT"}]})
    assert row.decision == al.DASH
    assert row.direction == al.DASH
    assert row.gate_status == al.DASH
    assert row.gate_reason == al.DASH
    assert row.entry is None
    assert row.data_gaps == ()
    assert row.notes == ()
    assert row.error is None


@pytest.mark.parametrize("payload", [[], "x", None, 3])
def test_parse_rows_rejects_non_mapping(payload: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        al.parse_rows(payload)
    assert excinfo.value.field == "alerting.payload"
    assert excinfo.value.detail == "监控输入必须是 JSON 对象"


@pytest.mark.parametrize("instruments", [{}, "x", None, 3])
def test_parse_rows_rejects_non_list_instruments(instruments: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        al.parse_rows({"instruments": instruments})
    assert excinfo.value.field == "alerting.instruments"
    assert excinfo.value.detail == "instruments 必须是数组"


@pytest.mark.parametrize("item", [[], "row", 3, None])
def test_parse_rows_row_must_be_mapping(item: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        al.parse_rows({"instruments": [item]})
    assert excinfo.value.field == "alerting.instruments[0]"
    assert excinfo.value.detail == "每一行必须是 JSON 对象"


@pytest.mark.parametrize("bad", ["", "  ", 5, None])
def test_parse_rows_requires_instrument(bad: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        al.parse_rows({"instruments": [{"instrument": bad, "tier": "TRADE"}]})
    assert excinfo.value.field == "alerting.instruments[0].instrument"
    assert excinfo.value.detail == "instrument 必须是非空字符串"


@pytest.mark.parametrize("bad", ["", " ", 1, None])
def test_parse_rows_requires_tier(bad: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        al.parse_rows({"instruments": [{"instrument": "nvda", "tier": bad}]})
    assert excinfo.value.field == "alerting.instruments[0].tier"
    assert excinfo.value.detail == "tier 必须是非空字符串"


@pytest.mark.parametrize("key", ["decision", "direction", "gate_status", "gate_reason"])
def test_parse_rows_text_field_type(key: str) -> None:
    row = {"instrument": "nvda", "tier": "WAIT", key: 5}
    with pytest.raises(SnapshotValidationError) as excinfo:
        al.parse_rows({"instruments": [row]})
    assert excinfo.value.field == f"alerting.instruments[0].{key}"
    assert excinfo.value.detail == "必须是字符串或 null"


def test_parse_rows_empty_text_becomes_dash() -> None:
    row = {"instrument": "nvda", "tier": "WAIT", "decision": ""}
    (parsed,) = al.parse_rows({"instruments": [row]})
    assert parsed.decision == al.DASH


@pytest.mark.parametrize("key", al.FLOAT_KEYS)
@pytest.mark.parametrize("bad", [True, "5", [], {}])
def test_parse_rows_numeric_field_type(key: str, bad: object) -> None:
    row = {"instrument": "nvda", "tier": "TRADE", key: bad}
    with pytest.raises(SnapshotValidationError) as excinfo:
        al.parse_rows({"instruments": [row]})
    assert excinfo.value.field == f"alerting.instruments[0].{key}"
    assert excinfo.value.detail == "必须是数字或 null"


def test_parse_rows_int_number_is_accepted_as_float() -> None:
    entry = 140.0
    row = {"instrument": "nvda", "tier": "TRADE", "entry": int(entry)}
    (parsed,) = al.parse_rows({"instruments": [row]})
    assert parsed.entry == entry
    assert isinstance(parsed.entry, float)


@pytest.mark.parametrize("bad", ["x", ["a", 1], 5, {}])
def test_parse_rows_list_field_type(bad: object) -> None:
    row = {"instrument": "nvda", "tier": "TRADE", "notes": bad}
    with pytest.raises(SnapshotValidationError) as excinfo:
        al.parse_rows({"instruments": [row]})
    assert excinfo.value.field == "alerting.instruments[0].notes"
    assert excinfo.value.detail == "必须是字符串数组"


def test_parse_rows_error_field_type() -> None:
    row = {"instrument": "nvda", "tier": "ERROR", "error": 5}
    with pytest.raises(SnapshotValidationError) as excinfo:
        al.parse_rows({"instruments": [row]})
    assert excinfo.value.field == "alerting.instruments[0].error"
    assert excinfo.value.detail == "error 必须是字符串或 null"


def test_parse_rows_preserves_error_text() -> None:
    """错误文案必须原样带过来（不是被默认 None 吞掉）。"""
    row = {"instrument": "nvda", "tier": "ERROR", "error": "DataSourceError: boom"}
    (parsed,) = al.parse_rows({"instruments": [row]})
    assert parsed.error == "DataSourceError: boom"


# ----------------------------------------------------------------- tier_alerts


def _events(*rows: al.MonitorRow) -> tuple[al.AlertEvent, ...]:
    return al.tier_alerts({}, rows, now=NOW)


def test_tier_alerts_first_time_in_alert_tier() -> None:
    rows = (_row("nvda", "TRADE"),)
    (event,) = al.tier_alerts({}, rows, now=NOW)
    assert event.instrument == "nvda"
    assert event.tier == "TRADE"
    assert event.prev_tier is None
    assert event.row is rows[0]


def test_tier_alerts_need_confirm_is_alertable() -> None:
    (event,) = al.tier_alerts({}, (_row("tsla", "NEED_CONFIRM"),), now=NOW)
    assert event.tier == "NEED_CONFIRM"


def test_tier_alerts_tier_transition_records_previous() -> None:
    (event,) = al.tier_alerts({"nvda": "WAIT"}, (_row("nvda", "TRADE"),), now=NOW)
    assert event.prev_tier == "WAIT"
    assert event.tier == "TRADE"


def test_tier_alerts_same_tier_is_silent() -> None:
    assert al.tier_alerts({"nvda": "TRADE"}, (_row("nvda", "TRADE"),), now=NOW) == ()


@pytest.mark.parametrize("tier", ["WAIT", "NO_TRADE", "ERROR"])
def test_tier_alerts_non_alert_tiers_never_fire(tier: str) -> None:
    rows = (_row("nvda", tier),)
    assert al.tier_alerts({}, rows, now=NOW) == ()
    assert al.tier_alerts({"nvda": "TRADE"}, rows, now=NOW) == ()


def test_tier_alerts_keeps_row_order() -> None:
    rows = (_row("tsla", "TRADE"), _row("nvda", "NEED_CONFIRM"))
    events = al.tier_alerts({}, rows, now=NOW)
    assert [event.instrument for event in events] == ["tsla", "nvda"]


def test_tier_alerts_cooldown_suppresses_repeat() -> None:
    recent = "2026-12-20T04:30:00+00:00"  # NOW 前 30 分钟，仍在 120 分钟冷却内
    rows = (_row("nvda", "TRADE"),)
    assert (
        al.tier_alerts(
            {},
            rows,
            now=NOW,
            cooldown_minutes=COOLDOWN,
            last_alert_at={"nvda": recent},
        )
        == ()
    )


def test_tier_alerts_cooldown_expired_allows_alert() -> None:
    old = "2026-12-20T02:00:00+00:00"  # NOW 前 180 分钟，冷却已过
    rows = (_row("nvda", "TRADE"),)
    (event,) = al.tier_alerts(
        {}, rows, now=NOW, cooldown_minutes=COOLDOWN, last_alert_at={"nvda": old}
    )
    assert event.instrument == "nvda"


def test_tier_alerts_zero_cooldown_ignores_last_alert_at() -> None:
    rows = (_row("nvda", "TRADE"),)
    (event,) = al.tier_alerts(
        {}, rows, now=NOW, cooldown_minutes=0, last_alert_at={"nvda": NOW.isoformat()}
    )
    assert event.instrument == "nvda"


def test_tier_alerts_unparseable_stamp_is_alertable() -> None:
    rows = (_row("nvda", "TRADE"),)
    (event,) = al.tier_alerts(
        {},
        rows,
        now=NOW,
        cooldown_minutes=COOLDOWN,
        last_alert_at={"nvda": "not-a-time"},
    )
    assert event.instrument == "nvda"


def test_tier_alerts_naive_stamp_uses_now_timezone() -> None:
    naive = "2026-12-20T04:30:00"  # 无时区 → 按 now 的时区（UTC）解释，仍在冷却期
    rows = (_row("nvda", "TRADE"),)
    assert (
        al.tier_alerts(
            {},
            rows,
            now=NOW,
            cooldown_minutes=COOLDOWN,
            last_alert_at={"nvda": naive},
        )
        == ()
    )


def test_tier_alerts_negative_cooldown_rejected() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        al.tier_alerts({}, (_row("nvda", "TRADE"),), now=NOW, cooldown_minutes=-1)
    assert excinfo.value.field == "alerting.cooldown_minutes"
    assert excinfo.value.detail == "cooldown_minutes 不能为负"


def test_tier_alerts_default_cooldown_is_disabled() -> None:
    """不传 ``cooldown_minutes`` 时默认 0（不冷却）。"""
    rows = (_row("nvda", "TRADE"),)
    (event,) = al.tier_alerts(
        {}, rows, now=NOW, last_alert_at={"nvda": NOW.isoformat()}
    )
    assert event.instrument == "nvda"


def test_tier_alerts_zero_cooldown_ignores_future_stamp() -> None:
    """``cooldown_minutes=0`` 时连「未来时间戳」也不该压制（关掉就是关掉）。"""
    future = (NOW + timedelta(minutes=5)).isoformat()
    rows = (_row("nvda", "TRADE"),)
    (event,) = al.tier_alerts(
        {}, rows, now=NOW, cooldown_minutes=0, last_alert_at={"nvda": future}
    )
    assert event.instrument == "nvda"


def test_tier_alerts_one_minute_cooldown_suppresses_recent() -> None:
    recent = (NOW - timedelta(seconds=30)).isoformat()
    rows = (_row("nvda", "TRADE"),)
    assert (
        al.tier_alerts(
            {}, rows, now=NOW, cooldown_minutes=1, last_alert_at={"nvda": recent}
        )
        == ()
    )


def test_tier_alerts_cooldown_boundary_is_exclusive() -> None:
    """正好过去冷却时长 → 已出冷却（`<` 不是 `<=`）。"""
    edge = (NOW - timedelta(minutes=COOLDOWN)).isoformat()
    rows = (_row("nvda", "TRADE"),)
    (event,) = al.tier_alerts(
        {}, rows, now=NOW, cooldown_minutes=COOLDOWN, last_alert_at={"nvda": edge}
    )
    assert event.instrument == "nvda"


def test_tier_alerts_continues_after_non_alert_row() -> None:
    """被跳过的行不能让循环提前结束（`continue` 不是 `break`）。"""
    rows = (_row("btc", "WAIT"), _row("nvda", "TRADE"))
    events = al.tier_alerts({}, rows, now=NOW)
    assert [event.instrument for event in events] == ["nvda"]


def test_tier_alerts_unchanged_tier_does_not_stop_later_rows() -> None:
    rows = (_row("btc", "TRADE"), _row("nvda", "TRADE"))
    events = al.tier_alerts({"btc": "TRADE"}, rows, now=NOW)
    assert [event.instrument for event in events] == ["nvda"]


def test_tier_alerts_cooled_row_does_not_stop_later_rows() -> None:
    rows = (_row("btc", "TRADE"), _row("nvda", "TRADE"))
    events = al.tier_alerts(
        {"btc": "WAIT"},
        rows,
        now=NOW,
        cooldown_minutes=COOLDOWN,
        last_alert_at={"btc": NOW.isoformat()},
    )
    assert [event.instrument for event in events] == ["nvda"]


def test_tier_alerts_last_alert_at_none_means_no_cooldown() -> None:
    rows = (_row("nvda", "TRADE"),)
    (event,) = al.tier_alerts(
        {}, rows, now=NOW, cooldown_minutes=COOLDOWN, last_alert_at=None
    )
    assert event.instrument == "nvda"


# --------------------------------------------------------------- updated_state


def test_updated_state_tracks_every_tier_but_stamps_only_events() -> None:
    rows = (_row("nvda", "TRADE"), _row("btc", "WAIT"))
    events = al.tier_alerts({}, rows, now=NOW)
    tiers, last = al.updated_state({}, rows, events, now=NOW)
    assert tiers == {"nvda": "TRADE", "btc": "WAIT"}
    assert last == {"nvda": NOW.isoformat()}


def test_updated_state_without_events_keeps_previous_stamps() -> None:
    rows = (_row("nvda", "WAIT"),)
    previous = {"btc": "2026-12-19T00:00:00+00:00"}
    tiers, last = al.updated_state(
        {"btc": "WAIT"}, rows, (), now=NOW, last_alert_at=previous
    )
    assert tiers == {"nvda": "WAIT"}
    assert last == previous


def test_updated_state_reverts_tier_for_undelivered_event() -> None:
    """发信失败：保留旧 tier，下轮才会仍算跃迁（否则事件被静默吞掉）。"""
    rows = (_row("nvda", "TRADE"), _row("btc", "WAIT"))
    events = al.tier_alerts({"nvda": "WAIT"}, rows, now=NOW)
    tiers, last = al.updated_state({"nvda": "WAIT"}, rows, (), now=NOW, pending=events)
    assert tiers == {"nvda": "WAIT", "btc": "WAIT"}
    assert last == {}


def test_updated_state_drops_tier_for_undelivered_first_alert() -> None:
    rows = (_row("nvda", "TRADE"), _row("btc", "WAIT"))
    events = al.tier_alerts({}, rows, now=NOW)
    tiers, last = al.updated_state({}, rows, (), now=NOW, pending=events)
    assert tiers == {"btc": "WAIT"}
    assert last == {}


def test_updated_state_stamps_delivered_and_reverts_pending() -> None:
    rows = (_row("nvda", "TRADE"), _row("tsla", "NEED_CONFIRM"))
    events = al.tier_alerts({}, rows, now=NOW)
    tiers, last = al.updated_state({}, rows, events[:1], now=NOW, pending=events[1:])
    assert tiers == {"nvda": "TRADE"}
    assert last == {"nvda": NOW.isoformat()}


# ---------------------------------------------------------------- render_email


def test_render_email_subject_and_body_verbatim() -> None:
    rows = al.parse_rows({"instruments": [_payload_row()]})
    subject, body = al.render_email(
        al.tier_alerts({}, rows, now=NOW), generated_at=STAMP
    )
    assert subject == "[Structure_Sentinel] 触发提醒 1 条 · nvda"
    assert body.split("\n") == [
        "Structure_Sentinel 实时提醒",
        f"生成时间（UTC）：{STAMP}",
        "",
        "### nvda：首次 → TRADE",
        "- 决策：TRADE / 方向：LONG",
        "- 入场 140 / 止损 132 / 目标 152",
        "- R:R 1.50（风险 5.71% · 目标 8.57%）",
        "- 闸门 APPROVE：APPROVED",
        "- 缺失层：macro",
        "- 备注：l2",
        "",
        "免责与口径：",
        *(f"- {note}" for note in WATCHLIST_NOTES),
    ]


def test_render_email_marks_missing_values_and_previous_tier() -> None:
    events = al.tier_alerts({"btc": "WAIT"}, (_row("btc", "NEED_CONFIRM"),), now=NOW)
    subject, body = al.render_email(events, generated_at=STAMP)
    assert subject == "[Structure_Sentinel] 触发提醒 1 条 · btc"
    assert "### btc：WAIT → NEED_CONFIRM" in body
    assert "- 入场 - / 止损 - / 目标 -" in body
    assert "- R:R -（风险 - · 目标 -）" in body
    assert "- 缺失层：-" in body
    assert "- 备注：-" in body


def test_render_email_without_events_uses_dash() -> None:
    subject, body = al.render_email((), generated_at=STAMP)
    assert subject == "[Structure_Sentinel] 触发提醒 0 条 · -"
    assert body.split("\n")[:3] == [
        "Structure_Sentinel 实时提醒",
        f"生成时间（UTC）：{STAMP}",
        "",
    ]
    assert f"- {WATCHLIST_NOTES[0]}" in body


def test_render_email_joins_multiple_instruments() -> None:
    events = _events(_row("nvda", "TRADE"), _row("btc", "NEED_CONFIRM"))
    subject, body = al.render_email(events, generated_at=STAMP)
    assert subject == f"[Structure_Sentinel] 触发提醒 {TWO_EVENTS} 条 · nvda, btc"
    assert body.count("### ") == TWO_EVENTS


def test_render_email_joins_multiple_gaps_and_notes() -> None:
    """多条缺口 / 备注以 `", "` 连接（单条用例杀不掉连接符变异）。"""
    row = _row("nvda", "TRADE", data_gaps=("macro", "events"), notes=("l2", "proxy"))
    _, body = al.render_email(al.tier_alerts({}, (row,), now=NOW), generated_at=STAMP)
    assert "- 缺失层：macro, events" in body
    assert "- 备注：l2, proxy" in body


# ------------------------------------------------------- parse_state / dump_state


def test_dump_state_round_trips_through_parse_state() -> None:
    stamp = NOW.isoformat()
    text = al.dump_state({"nvda": "TRADE"}, {"nvda": stamp})
    assert json.loads(text) == {
        "version": al.STATE_VERSION,
        "tiers": {"nvda": "TRADE"},
        "last_alert_at": {"nvda": stamp},
    }
    assert al.parse_state(text) == ({"nvda": "TRADE"}, {"nvda": stamp})


def test_dump_state_is_sorted_and_keeps_unicode() -> None:
    stamp = "2026-12-20T05:00:00+00:00"
    text = al.dump_state({"b": "WAIT", "a": "TRADE"}, {"沪深": stamp})
    assert text == json.dumps(
        {
            "version": al.STATE_VERSION,
            "tiers": {"a": "TRADE", "b": "WAIT"},
            "last_alert_at": {"沪深": stamp},
        },
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    )


@pytest.mark.parametrize("text", ["not json", "", "[]", "3", '"x"', "null"])
def test_parse_state_bad_json_is_empty(text: str) -> None:
    assert al.parse_state(text) == ({}, {})


@pytest.mark.parametrize(
    "payload",
    [{}, {"tiers": [], "last_alert_at": "x"}, {"tiers": None, "last_alert_at": 3}],
)
def test_parse_state_non_mapping_sections_are_empty(payload: dict[str, object]) -> None:
    assert al.parse_state(json.dumps(payload)) == ({}, {})


def test_parse_state_drops_non_string_entries() -> None:
    payload = {
        "tiers": {"a": "TRADE", "b": 3},
        "last_alert_at": {"a": "t", "b": None},
    }
    assert al.parse_state(json.dumps(payload)) == ({"a": "TRADE"}, {"a": "t"})
