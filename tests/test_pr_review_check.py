"""卡 6e：审查闭环门禁的契约测试（零网络，全部注入假 transport）。"""

from __future__ import annotations

import importlib
import json
import sys
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pr_check: Any = importlib.import_module("scripts.pr_review_check")

TODAY = date(2026, 12, 13)
EXPECTED_PR = 7
BOT = "coderabbitai[bot]"
HUMAN = "FlyingEggs"


class FakeTransport:
    """按 URL 返回预置 JSON 的传输替身；记录调用便于断言。"""

    def __init__(
        self,
        comments: Sequence[Mapping[str, Any]],
        *,
        resolved: Mapping[int, bool] | None = None,
    ) -> None:
        self._comments = tuple(comments)
        self._resolved = resolved
        self.urls: list[str] = []

    def get_json(self, url: str, *, headers: Mapping[str, str]) -> Any:
        self.urls.append(url)
        return self._comments

    def post_json(
        self, url: str, *, payload: Mapping[str, object], headers: Mapping[str, str]
    ) -> Any:
        nodes = [
            {
                "isResolved": resolved,
                "comments": {"nodes": [{"databaseId": comment_id}]},
            }
            for comment_id, resolved in (self._resolved or {}).items()
        ]
        return {
            "data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": nodes}}}}
        }


def comment(  # noqa: PLR0913  # reason: 测试构造器，逐字段覆写才能造出差异化 fixture
    comment_id: int,
    *,
    body: str = "这里有个问题，需要处理一下。",
    login: str = BOT,
    user_type: str = "Bot",
    reply_to: int | None = None,
    path: str = "src/app.py",
) -> dict[str, Any]:
    """构造一条 API 形态的评论。"""
    return {
        "id": comment_id,
        "path": path,
        "body": body,
        "user": {"login": login, "type": user_type},
        "in_reply_to_id": reply_to,
        "created_at": f"2026-12-13T03:0{comment_id % 10}:00Z",
    }


def run_with(
    comments: Sequence[Mapping[str, Any]],
    *,
    token: str | None = "t0ken",
    resolved: Mapping[int, bool] | None = None,
) -> Any:
    transport = FakeTransport(comments, resolved=resolved)
    return pr_check.run(
        transport,
        repo="owner/repo",
        pr=2,
        token=token,
        waivers={},
        today=TODAY,
    )


def test_unaddressed_thread_is_pending() -> None:
    """只有 bot 的顶层意见、没人回复也没 resolve → 待处理。"""
    outcomes = run_with([comment(1)])

    assert outcomes[0].status == pr_check.STATUS_UNRESOLVED
    assert not outcomes[0].ok


def test_human_replied_marks_addressed() -> None:
    """线程内有非 bot 的实质回复 → 已处理。"""
    outcomes = run_with(
        [
            comment(1),
            comment(
                2,
                body="已修复，见 6d 卡的提交。",
                login=HUMAN,
                user_type="User",
                reply_to=1,
            ),
        ]
    )

    assert outcomes[0].status == pr_check.STATUS_REPLIED
    assert outcomes[0].ok


def test_bot_reply_does_not_count() -> None:
    """另一个 bot 的回复不算人工回应（否则机器人对话就能放开闸门）。"""
    outcomes = run_with(
        [comment(1), comment(2, body="好的，我来处理这个问题。", reply_to=1)]
    )

    assert not outcomes[0].ok


@pytest.mark.parametrize(
    "body",
    ["/resolve", "@coderabbitai ignore", "  /approve  ", "短"],
)
def test_command_reply_not_counted(body: str) -> None:
    """纯指令或过短的回复不算回应。"""
    assert pr_check.is_substantive(body) is False


@pytest.mark.parametrize(
    "body",
    [
        "已修复：改成取数后再读时间，见 6d。",
        "This is handled in commit abc1234, thanks.",
    ],
)
def test_real_reply_is_substantive(body: str) -> None:
    """正常的人类回复要算数。"""
    assert pr_check.is_substantive(body) is True


def test_resolved_thread_is_addressed() -> None:
    """GraphQL 报 resolved=true → 已处理（无需人工回复）。"""
    outcomes = run_with([comment(1)], resolved={1: True})

    assert outcomes[0].status == pr_check.STATUS_RESOLVED


def test_unknown_without_token_is_pending() -> None:
    """没有 token 就查不到 resolved：必须按未处理算，绝不 fail-open。"""
    outcomes = run_with([comment(1)], token=None, resolved=None)

    assert outcomes[0].status == pr_check.STATUS_UNKNOWN
    assert not outcomes[0].ok


def test_threads_group_replies_under_root() -> None:
    """回复必须归到根评论下，而不是各自成线程。"""
    threads = pr_check.build_threads(
        (
            pr_check.parse_comment(comment(1)),
            pr_check.parse_comment(comment(2, reply_to=1)),
        )
    )

    assert len(threads) == 1
    assert len(threads[0].replies) == 1


def test_waived_thread_prints_waived(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """豁免期内：跳过该线程并打印 WAIVED。"""
    waivers = tmp_path / "waivers.txt"
    waivers.write_text(
        f"1\t{TODAY.isoformat()}\t暂时接受（有后续卡）\n", encoding="utf-8"
    )

    transport = FakeTransport([comment(1)])
    code = pr_check.main(
        [
            "--pr",
            "2",
            "--repo",
            "owner/repo",
            "--token",
            "",
            "--waivers",
            str(waivers),
        ],
        transport=transport,
    )

    out = capsys.readouterr().out
    assert code == pr_check.EXIT_OK
    assert pr_check.STATUS_WAIVED in out


def test_waiver_expired_fails(tmp_path: Path) -> None:
    """豁免过期一律判失败（不允许无限豁免）。"""
    waivers = tmp_path / "waivers.txt"
    waivers.write_text("1\t2020-01-01\t历史豁免\n", encoding="utf-8")

    code = pr_check.main(
        ["--pr", "2", "--repo", "owner/repo", "--waivers", str(waivers)],
        transport=FakeTransport([comment(1)]),
    )

    assert code == pr_check.EXIT_FAIL


def test_api_failure_is_not_silently_green() -> None:
    """API 抛错必须返回 3，不能把"查不到"当"没问题"。"""

    class Boom:
        def get_json(self, url: str, *, headers: Mapping[str, str]) -> Any:
            raise pr_check.ApiError("boom")

        def post_json(
            self, url: str, *, payload: Mapping[str, object], headers: Mapping[str, str]
        ) -> Any:
            raise pr_check.ApiError("boom")

    code = pr_check.main(
        ["--pr", "2", "--repo", "owner/repo", "--token", "t"], transport=Boom()
    )

    assert code == pr_check.EXIT_FAIL


def test_pagination_limit_is_reported() -> None:
    """取满分页仍未结束 → 报错而不是静默截断。"""
    full_page = [comment(index) for index in range(pr_check.PAGE_SIZE)]

    with pytest.raises(pr_check.ApiError, match="分页上限"):
        pr_check.fetch_comments(
            FakeTransport(full_page),
            "owner/repo",
            2,
            token=None,
            max_pages=2,
        )


def test_missing_pr_is_usage_error(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """既没 --pr 也没事件环境 → 用法错误 2。

    卡 6e 事故复盘：CI 里 ``GITHUB_EVENT_PATH`` 一定存在，若不隔离环境变量，
    这条用例会真的读到 PR 号、继续跑网络分支，从而在 CI 上假失败。
    """
    monkeypatch.delenv("GITHUB_EVENT_PATH", raising=False)
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)

    code = pr_check.main(["--repo", "owner/repo"], transport=FakeTransport([]))

    assert code == pr_check.EXIT_USAGE
    assert "PR 号" in caplog.text


def test_pr_from_event_payload(tmp_path: Path) -> None:
    """CI 里从事件载荷取 PR 号。"""
    event = tmp_path / "event.json"
    event.write_text(
        json.dumps({"pull_request": {"number": EXPECTED_PR}}), encoding="utf-8"
    )

    assert pr_check._pr_from_event(event) == EXPECTED_PR  # noqa: SLF001  # reason: 直接验证解析分支


def test_workflow_gate_runs_only_on_pull_request() -> None:
    """ci.yml 的 pr-review job 必须在 pull_request 上运行（push 上无 PR 可查）。"""
    workflow = Path(".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert "pr-review:" in workflow
    assert "github.event_name == 'pull_request'" in workflow
    assert "scripts/pr_review_check.py" in workflow
    assert "pull-requests: read" in workflow
