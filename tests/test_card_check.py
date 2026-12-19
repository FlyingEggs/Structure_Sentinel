"""卡 6b §5 的契约测试：退出码、解析规则、证据确定性、豁免过期。

这些用例同时是卡 6b 「10. 验收标准」里 `-k` 过滤器的目标，
函数名不要随意改（``deterministic`` / ``missing_check_exits_2`` / ``expired_exemption``）。
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

card_check: Any = importlib.import_module("scripts.card_check")

DONE = "✅ 已完成（2026-12-12）"
WIP = "📝 待批准"
PASS_CMD = 'uv run python -c "raise SystemExit(0)"'
FAIL_CMD = 'uv run python -c "raise SystemExit(3)"'


def make_card(
    tmp_path: Path,
    items: str,
    *,
    status: str = WIP,
    name: str = "card-test.md",
) -> Path:
    """写一张最小可解析的卡片（§2 声明一个文件，§10 放验收项）。"""
    path = tmp_path / name
    path.write_text(
        "# 测试卡\n\n"
        f"- **状态**：{status}\n\n"
        "## 2. 修改范围\n\n"
        "- [ ] 文件：`src/example.py`（新增）\n\n"
        "## 10. 验收标准\n\n"
        f"{items}\n",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """把卡片目录 / 证据目录 / 豁免表都指到临时目录。"""
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    monkeypatch.setattr(card_check, "CARDS_DIR", tmp_path)
    monkeypatch.setattr(card_check, "EVIDENCE_DIR", evidence)
    monkeypatch.setattr(card_check, "EXEMPTIONS", evidence / "exemptions.txt")
    return tmp_path


@pytest.mark.parametrize(
    ("line", "checked", "has_command"),
    [
        (f"- [x] 通过 <!-- check: {PASS_CMD} -->", True, True),
        (f"- [ ] 未做 <!-- check: {PASS_CMD} -->", False, True),
        ("- [x] 无命令", True, False),
        ("## 2. 修改范围", False, False),
    ],
)
def test_parse_items_reads_mark_and_command(
    line: str, checked: bool, has_command: bool
) -> None:
    """只识别清单行；命令与勾选状态要分别取对。"""
    items = card_check.parse_items(line)

    if not items:
        assert not checked and not has_command
        return
    assert items[0].checked is checked
    assert (items[0].command is not None) is has_command


def test_parse_items_ignores_fenced_examples() -> None:
    """围栏代码块里的示例不是验收项（否则卡里的语法示例会被真的执行）。"""
    text = f"- [x] 真验收 <!-- check: {PASS_CMD} -->\n\n```markdown\n- [x] 示例\n```\n"

    items = card_check.parse_items(text)

    assert len(items) == 1
    assert items[0].text == "真验收"


def test_passing_check_returns_zero(tmp_path: Path) -> None:
    """命令退出码 0 → 整体 0。"""
    card = make_card(tmp_path, f"- [x] 通过 <!-- check: {PASS_CMD} -->")

    assert card_check.main(["--card", str(card), "--strict"]) == card_check.EXIT_OK


def test_failing_check_returns_one(tmp_path: Path) -> None:
    """命令退出码非 0 → 1（合规但失败）。"""
    card = make_card(tmp_path, f"- [x] 失败 <!-- check: {FAIL_CMD} -->")

    assert card_check.main(["--card", str(card)]) == card_check.EXIT_CHECK_FAILED


def test_missing_check_exits_2(tmp_path: Path) -> None:
    """`--strict` 下 [x] 没有 check 标注 → 2。"""
    card = make_card(tmp_path, "- [x] 我声称做完了")

    assert (
        card_check.main(["--card", str(card), "--strict"])
        == card_check.EXIT_INCOMPLIANT
    )


def test_unchecked_item_without_command_is_allowed(tmp_path: Path) -> None:
    """未勾选的条目不需要命令（否则新卡没法起草）。"""
    card = make_card(tmp_path, "- [ ] 还没做")

    assert card_check.main(["--card", str(card), "--strict"]) == card_check.EXIT_OK


@pytest.mark.parametrize(
    "command",
    ["rm -rf /", "curl http://x.test", "powershell -Command 1", "pytest tests/"],
)
def test_non_whitelisted_command_exits_2(tmp_path: Path, command: str) -> None:
    """白名单外命令一律拒绝执行（即使它手滑写进了卡片）。"""
    card = make_card(tmp_path, f"- [x] 危险 <!-- check: {command} -->")

    assert card_check.main(["--card", str(card)]) == card_check.EXIT_INCOMPLIANT


@pytest.mark.parametrize(
    "wording", ["引擎零改动", "未触碰业务代码", "未新增依赖", "零 diff"]
)
def test_stat_flag_with_no_change_wording_exits_2(tmp_path: Path, wording: str) -> None:
    """`git diff --stat` 恒返回 0；「无改动」类必须用 --quiet。"""
    card = make_card(
        tmp_path, f"- [x] {wording} <!-- check: git diff --stat -- src/ -->"
    )

    assert card_check.main(["--card", str(card)]) == card_check.EXIT_INCOMPLIANT


def test_blocked_item_on_done_card_exits_2(tmp_path: Path) -> None:
    """✅ 卡不允许留 BLOCKED（挂后续卡结账从此不可能）。"""
    card = make_card(
        tmp_path,
        "- [ ] 变异全绿 ⚠️ BLOCKED: 资源不足 <!-- blocked-by: mutation.yml#1 -->",
        status=DONE,
    )

    assert card_check.main(["--card", str(card)]) == card_check.EXIT_INCOMPLIANT


def test_blocked_item_on_wip_card_is_allowed(tmp_path: Path) -> None:
    """进行中的卡允许写阻塞项。"""
    card = make_card(
        tmp_path,
        "- [ ] 变异全绿 ⚠️ BLOCKED: 资源不足 <!-- blocked-by: mutation.yml#1 -->",
    )

    assert card_check.main(["--card", str(card)]) == card_check.EXIT_OK


def test_evidence_is_deterministic(tmp_path: Path, sandbox: Path) -> None:
    """同一代码状态下重跑，证据文件必须字节相同（禁时间戳/绝对路径）。"""
    card = make_card(tmp_path, f"- [x] 通过 <!-- check: {PASS_CMD} -->", status=DONE)

    assert (
        card_check.main(["--card", str(card), "--write-evidence"]) == card_check.EXIT_OK
    )
    evidence = sandbox / "evidence" / f"{card.stem}.md"
    first = evidence.read_bytes()
    assert (
        card_check.main(["--card", str(card), "--write-evidence"]) == card_check.EXIT_OK
    )

    assert evidence.read_bytes() == first


def test_evidence_has_no_timestamp_or_absolute_path(
    tmp_path: Path, sandbox: Path
) -> None:
    """证据里不得出现绝对路径（否则跨机器 diff 永不稳定）。"""
    card = make_card(tmp_path, f"- [x] 通过 <!-- check: {PASS_CMD} -->", status=DONE)

    card_check.main(["--card", str(card), "--write-evidence"])
    text = (sandbox / "evidence" / f"{card.stem}.md").read_text(encoding="utf-8")

    assert str(ROOT) not in text
    assert ROOT.as_posix() not in text
    assert f"card_sha256: {card_check.parse_card(card).sha256}" in text


def test_evidence_missing_exits_3(tmp_path: Path, sandbox: Path) -> None:
    """✅ 卡没有证据文件 → 3。"""
    card = make_card(tmp_path, f"- [x] 通过 <!-- check: {PASS_CMD} -->", status=DONE)

    assert card_check.main(["--card", str(card)]) == card_check.EXIT_STALE


def test_evidence_stale_after_card_edit(tmp_path: Path, sandbox: Path) -> None:
    """卡片改一个字，旧证据立刻失效 → 3。"""
    card = make_card(tmp_path, f"- [x] 通过 <!-- check: {PASS_CMD} -->", status=DONE)
    card_check.main(["--card", str(card), "--write-evidence"])
    with card.open("a", encoding="utf-8") as handle:
        handle.write("\n补充说明。\n")

    assert card_check.main(["--card", str(card)]) == card_check.EXIT_STALE


def test_all_only_audits_done_cards(
    tmp_path: Path, sandbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`--all` 只审 ✅ 卡：进行中的卡缺证据也不算失败。"""
    make_card(tmp_path, f"- [x] 通过 <!-- check: {PASS_CMD} -->", name="card-wip.md")
    monkeypatch.setattr(card_check, "CARDS_DIR", tmp_path)

    assert card_check.main(["--all", "--strict"]) == card_check.EXIT_OK


def test_expired_exemption(tmp_path: Path, sandbox: Path) -> None:
    """豁免到期即失败（不允许无限豁免）。"""
    make_card(
        tmp_path,
        f"- [x] 通过 <!-- check: {PASS_CMD} -->",
        status=DONE,
        name="card-legacy.md",
    )
    (sandbox / "evidence" / "exemptions.txt").write_text(
        "card-legacy\t2020-01-01\t历史卡\n", encoding="utf-8"
    )

    assert card_check.main(["--all", "--strict"]) == card_check.EXIT_STALE


def test_active_exemption_skips_card(
    tmp_path: Path, sandbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """豁免期内的卡跳过，但必须打印 SKIP（不静默）。"""
    make_card(
        tmp_path,
        f"- [x] 通过 <!-- check: {PASS_CMD} -->",
        status=DONE,
        name="card-legacy.md",
    )
    (sandbox / "evidence" / "exemptions.txt").write_text(
        "card-legacy\t2099-12-31\t回填排期\n", encoding="utf-8"
    )

    code = card_check.main(["--all", "--strict"])

    assert code == card_check.EXIT_OK
    assert "SKIP" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("card-a\t2099-01-01\t原因", ("card-a", 2099)),
        ("card-b\tnot-a-date\t原因", None),
        ("card-c\t2099-01-01", None),
        ("", None),
    ],
)
def test_parse_exemption(line: str, expected: tuple[str, int] | None) -> None:
    """豁免行必须三列 + 合法日期，否则忽略。"""
    entry = card_check.parse_exemption(line)

    if expected is None:
        assert entry is None
        return
    assert (entry.card, entry.until.year) == expected


def test_usage_error_for_missing_card_exits_4(tmp_path: Path) -> None:
    """卡不存在 → 用法错误 4。"""
    assert (
        card_check.main(["--card", str(tmp_path / "nope.md")]) == card_check.EXIT_USAGE
    )


def test_conflicting_arguments_exit_4() -> None:
    """`--card` 与 `--all` 互斥，argparse 的用法错误也必须是 4。"""
    with pytest.raises(SystemExit) as error:
        card_check.main(["--card", "x.md", "--all"])

    assert error.value.code == card_check.EXIT_USAGE


def test_list_checks_does_not_execute(tmp_path: Path) -> None:
    """`--list-checks` 只打印：即使命令会失败也返回 0。"""
    card = make_card(tmp_path, f"- [x] 会失败 <!-- check: {FAIL_CMD} -->")

    assert card_check.main(["--card", str(card), "--list-checks"]) == card_check.EXIT_OK


def test_scope_flags_out_of_scope_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """改动文件越出 §2 声明 → 不合规。"""
    card = card_check.parse_card(make_card(tmp_path, "- [ ] 待办"))
    monkeypatch.setattr(
        card_check, "changed_files", lambda base: ("src/example.py", "src/other.py")
    )

    problems = card_check.scope_problems(card, "origin/main")

    assert problems == ("越界改动：src/other.py",)


def test_scope_allows_process_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """卡片与证据文件属流程产物，不算越界。"""
    card = card_check.parse_card(make_card(tmp_path, "- [ ] 待办"))
    monkeypatch.setattr(
        card_check,
        "changed_files",
        lambda base: ("docs/evidence/card-test.md", "docs/task-cards/card-test.md"),
    )

    assert card_check.scope_problems(card, "origin/main") == ()


def test_scope_reports_git_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`git diff` 失败必须报错，不能静默当成「没有改动」。"""
    card = card_check.parse_card(make_card(tmp_path, "- [ ] 待办"))
    monkeypatch.setattr(card_check, "changed_files", lambda base: None)

    problems = card_check.scope_problems(card, "origin/main")

    assert problems and "无法计算改动范围" in problems[0]


def test_recursion_guard_skips_self_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """子进程里不再执行「用本脚本校验自己」的条目，避免无限递归。"""
    card = make_card(
        tmp_path,
        "- [x] 自检 <!-- check: uv run python scripts/card_check.py --card x.md -->",
    )
    monkeypatch.setenv(card_check.DEPTH_ENV, "1")

    assert card_check.main(["--card", str(card)]) == card_check.EXIT_OK


def test_blocked_word_in_prose_is_not_blocking() -> None:
    """正文里提到「BLOCKED 写法」不是阻塞项（否则卡 6b 会被自己误判）。"""
    items = card_check.parse_items("- [ ] 修改模板：补充 BLOCKED 与状态机说明")

    assert items[0].blocked is False


@pytest.mark.parametrize(
    "line",
    [
        "- [ ] 变异全绿 ⚠️ BLOCKED: 资源不足",
        "- [ ] 变异全绿 BLOCKED：资源不足",
        "- [ ] 变异全绿 <!-- blocked-by: mutation.yml -->",
    ],
)
def test_blocked_forms_are_recognised(line: str) -> None:
    """三种合法阻塞写法都要被识别。"""
    assert card_check.parse_items(line)[0].blocked is True


def test_output_sha_covers_summary_lines_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """指纹只覆盖摘要行：含耗时的全量输出不能让证据每天抖动。"""
    item = card_check.parse_items('- [x] x <!-- check: python -c "print(1)" -->')[0]

    result = card_check.run_item(item)

    assert result.output_sha == card_check.sha256_text("\n".join(result.head))


def test_unchecked_item_is_not_executed(tmp_path: Path) -> None:
    """未勾选的条目不许被执行（否则「还没做」的变异批次会被偷偷拉起）。"""
    marker = tmp_path / "ran.txt"
    card = make_card(
        tmp_path,
        f"- [ ] 未做 <!-- check: python -c \"open(r'{marker}', 'w').close()\" -->",
    )

    assert card_check.main(["--card", str(card)]) == card_check.EXIT_OK
    assert not marker.exists()


def test_list_checks_skips_unchecked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """干跑清单也只列已勾选的条目。"""
    card = make_card(
        tmp_path,
        f"- [x] 已做 <!-- check: {PASS_CMD} -->\n- [ ] 未做 <!-- check: {FAIL_CMD} -->",
    )

    assert card_check.main(["--card", str(card), "--list-checks"]) == card_check.EXIT_OK
    out = capsys.readouterr().out

    assert PASS_CMD in out
    assert FAIL_CMD not in out


def test_evidence_only_does_not_execute(tmp_path: Path, sandbox: Path) -> None:
    """`--evidence-only` 只查新鲜度：命令一个都不跑（供 pre-commit 秒级拦截）。"""
    marker = tmp_path / "ran.txt"
    card = make_card(
        tmp_path,
        f"- [x] 会写文件 <!-- check: python -c \"open(r'{marker}', 'w').close()\" -->",
        status=DONE,
    )

    code = card_check.main(["--card", str(card), "--evidence-only"])

    assert code == card_check.EXIT_STALE
    assert not marker.exists()


def test_evidence_only_passes_when_fresh(tmp_path: Path, sandbox: Path) -> None:
    """证据新鲜时 `--evidence-only` 必须 0，且同样不执行命令。"""
    card = make_card(tmp_path, f"- [x] 通过 <!-- check: {PASS_CMD} -->", status=DONE)
    assert (
        card_check.main(["--card", str(card), "--write-evidence"]) == card_check.EXIT_OK
    )

    assert (
        card_check.main(["--card", str(card), "--evidence-only"]) == card_check.EXIT_OK
    )


def test_write_evidence_and_evidence_only_are_mutually_exclusive(
    tmp_path: Path,
) -> None:
    """两者同传必须报用法错误：否则「既没校验也没生成」还返回 0（假绿）。"""
    card = make_card(tmp_path, f"- [x] 通过 <!-- check: {PASS_CMD} -->", status=DONE)

    code = card_check.main(["--card", str(card), "--write-evidence", "--evidence-only"])

    assert code == card_check.EXIT_USAGE


@pytest.mark.parametrize(
    ("codes", "expected"),
    [
        ((0, 0), 0),
        ((0, 1), 1),
        ((1, 3), 3),
        ((1, 2), 2),
        ((2, 4), 4),
        ((), 0),
    ],
)
def test_worst_picks_most_severe(codes: tuple[int, ...], expected: int) -> None:
    """多卡汇总取最严重：4 > 2 > 3 > 1 > 0。"""
    assert card_check.worst(codes) == expected


# --- 卡 8-18：`--all` 下同一条命令跨卡只执行一次（CI 423 条 → 196 条） ---

# 与 PASS_CMD 只差参数的「另一条命令」：去重按原文精确匹配，不能合并
OTHER_PASS_CMD = 'uv run python -c "import sys; sys.exit(0)"'


def _count_run_item(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """包装 `run_item` 记录每次真实执行（仍调用原实现，不改语义）。"""
    calls: list[str] = []
    original = card_check.run_item

    def counting(item: Any, *, timeout: float = card_check.DEFAULT_TIMEOUT_S) -> Any:
        calls.append(item.command or "")
        return original(item, timeout=timeout)

    monkeypatch.setattr(card_check, "run_item", counting)
    return calls


def test_duplicate_commands_run_once_across_cards(
    tmp_path: Path, sandbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """卡 8-18：`--all` 下两张卡写同一条命令 → 只执行 1 次（结果跨卡复用）。"""
    first = make_card(
        tmp_path, f"- [x] 甲 <!-- check: {PASS_CMD} -->", status=DONE, name="card-a.md"
    )
    second = make_card(
        tmp_path, f"- [x] 乙 <!-- check: {PASS_CMD} -->", status=DONE, name="card-b.md"
    )
    assert (
        card_check.main(["--card", str(first), "--write-evidence"])
        == card_check.EXIT_OK
    )
    assert (
        card_check.main(["--card", str(second), "--write-evidence"])
        == card_check.EXIT_OK
    )
    calls = _count_run_item(monkeypatch)

    code = card_check.main(["--all", "--strict"])

    assert code == card_check.EXIT_OK
    assert calls == [PASS_CMD]


def test_reused_result_carries_current_card_item(
    tmp_path: Path, sandbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """复用结果时 `CheckResult.item` 必须是当前卡的验收项（否则证据会串卡文案）。"""
    make_card(
        tmp_path,
        f"- [x] 甲项 <!-- check: {PASS_CMD} -->",
        status=DONE,
        name="card-a.md",
    )
    make_card(
        tmp_path,
        f"- [x] 乙项 <!-- check: {PASS_CMD} -->",
        status=DONE,
        name="card-b.md",
    )
    _count_run_item(monkeypatch)

    code = card_check.main(["--all", "--strict", "--write-evidence"])

    assert code == card_check.EXIT_OK
    text_b = (sandbox / "evidence" / "card-b.md").read_text(encoding="utf-8")
    assert "乙项" in text_b
    assert "甲项" not in text_b


def test_distinct_commands_are_not_collapsed(
    tmp_path: Path, sandbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """去重按命令原文精确匹配：参数不同就是两条命令，各跑一次。"""
    card = make_card(
        tmp_path,
        f"- [x] 甲 <!-- check: {PASS_CMD} -->\n- [x] 乙 <!-- check: {OTHER_PASS_CMD} -->",
        status=DONE,
        name="card-a.md",
    )
    assert (
        card_check.main(["--card", str(card), "--write-evidence"]) == card_check.EXIT_OK
    )
    calls = _count_run_item(monkeypatch)

    assert card_check.main(["--all", "--strict"]) == card_check.EXIT_OK
    assert calls == [PASS_CMD, OTHER_PASS_CMD]


def test_single_card_does_not_share_memo(
    tmp_path: Path, sandbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`--card` 不传 memo：同一张卡校验两次就真的跑两次。"""
    card = make_card(tmp_path, f"- [x] 通过 <!-- check: {PASS_CMD} -->", status=DONE)
    assert (
        card_check.main(["--card", str(card), "--write-evidence"]) == card_check.EXIT_OK
    )
    calls = _count_run_item(monkeypatch)

    assert card_check.main(["--card", str(card)]) == card_check.EXIT_OK
    assert card_check.main(["--card", str(card)]) == card_check.EXIT_OK
    assert calls == [PASS_CMD, PASS_CMD]
