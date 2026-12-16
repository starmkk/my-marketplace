"""gate 모듈 시험(G1~G13) — 주입 조건 승인·신원·②③④ 판정(판독 실패는 모두 불통과)과 재시도 표시."""

from __future__ import annotations

import unittest

from session_coordinator.claude_files import SessionInfo
from session_coordinator.gate import CheckResult, Observation, evaluate, is_retryable
from session_coordinator.procs import Proc
from session_coordinator.registry import SessionEntry

ENTRY = SessionEntry(name="ui-dev", pane="%2", worktree="/w/repo-ui", step2=None)
READY_SCREEN = "출력\n\x1b[39m❯ \n──\n  ███ 71% | $1 |\n"
HEAD = "25de3670aaaa"
APPROVED = "2026-11-28 사용자 상시 승인"


def obs(**over: object) -> Observation:
    base: dict[str, object] = {
        "session": SessionInfo(pid=30, session_id="abc", cwd="/w/repo-ui", status="idle"),
        "screen_raw": READY_SCREEN,
        "head": HEAD,
        "blocking": [],
    }
    base.update(over)
    return Observation(**base)  # type: ignore[arg-type]


def failed(
    o: Observation, entry: SessionEntry = ENTRY, head: str = HEAD, approved: str = APPROVED
) -> list[str]:
    return [r.name for r in evaluate(o, entry, head, approved) if not r.ok]


class EvaluateTest(unittest.TestCase):
    def test_g1_all_pass(self) -> None:
        results: list[CheckResult] = evaluate(obs(), ENTRY, "25de367", APPROVED)
        self.assertEqual([r.name for r in results if not r.ok], [])
        self.assertEqual(
            [r.name for r in results], ["승인", "신원", "입력 대기", "HEAD", "실행 중 0"]
        )

    def test_g2_missing_session_fails_identity_input_and_procs(self) -> None:
        self.assertEqual(
            failed(obs(session=None, blocking=None)), ["신원", "입력 대기", "실행 중 0"]
        )

    def test_g3_busy_fails(self) -> None:
        busy = SessionInfo(pid=30, session_id="abc", cwd="/w/repo-ui", status="busy")
        self.assertEqual(failed(obs(session=busy)), ["입력 대기"])

    def test_g4_dialog_fails(self) -> None:
        raw = READY_SCREEN + "  Enter to select · Esc to cancel\n"
        self.assertEqual(failed(obs(screen_raw=raw)), ["입력 대기"])

    def test_g5_typed_or_unknown_input_fails(self) -> None:
        self.assertEqual(failed(obs(screen_raw="\x1b[39m❯ 사용자가 친 글\n")), ["입력 대기"])
        self.assertEqual(failed(obs(screen_raw="빈 화면\n")), ["입력 대기"])

    def test_g6_cwd_mismatch_fails_identity(self) -> None:
        other = SessionInfo(pid=30, session_id="abc", cwd="/w/repo-other", status="idle")
        self.assertEqual(failed(obs(session=other)), ["신원"])
        moved = SessionEntry(
            name="demo", pane="%20", worktree="/w/repo-demo", step2=None, cwd="/w/repo-ui"
        )
        self.assertEqual(failed(obs(), entry=moved), [])

    def test_g7_head_mismatch_or_unreadable_fails(self) -> None:
        self.assertEqual(failed(obs(), head="1c5f4acb"), ["HEAD"])
        self.assertEqual(failed(obs(head=None)), ["HEAD"])
        self.assertEqual(failed(obs(), head="25d"), ["HEAD"])

    def test_g8_blocking_process_fails(self) -> None:
        procs = [Proc(60, 1, "/w/repo-ui", "python measure.py")]
        results = evaluate(obs(blocking=procs), ENTRY, HEAD, APPROVED)
        self.assertEqual([r.name for r in results if not r.ok], ["실행 중 0"])
        self.assertIn("60", results[-1].detail)

    def test_g9_missing_approval_fails(self) -> None:
        self.assertEqual(failed(obs(), approved=""), ["승인"])
        self.assertEqual(failed(obs(), approved="   "), ["승인"])

    def test_g10_unread_processes_fail(self) -> None:
        self.assertEqual(failed(obs(blocking=None)), ["실행 중 0"])


def retryable(o: Observation, head: str = HEAD, approved: str = APPROVED) -> bool:
    return is_retryable(evaluate(o, ENTRY, head, approved))


def status(value: str) -> SessionInfo:
    return SessionInfo(pid=30, session_id="abc", cwd="/w/repo-ui", status=value)


class RetryableTest(unittest.TestCase):
    """기다리면 풀릴 수 있는 불통과(차례 진행·답 대기·일 실행 중)만 재시도 — 모르면 막는 쪽."""

    def test_g11_busy_waiting_dialog_and_blocking_are_retryable(self) -> None:
        self.assertTrue(retryable(obs(session=status("busy"))))
        self.assertTrue(retryable(obs(session=status("waiting"))))
        dialog = READY_SCREEN + "  Enter to select · Esc to cancel\n"
        self.assertTrue(retryable(obs(screen_raw=dialog)))
        work = [Proc(60, 1, "/w/repo-ui", "python measure.py")]
        self.assertTrue(retryable(obs(blocking=work)))

    def test_g12_typed_unknown_and_unread_are_not_retryable(self) -> None:
        self.assertFalse(retryable(obs(screen_raw="\x1b[39m❯ 사용자가 친 글\n")))
        self.assertFalse(retryable(obs(screen_raw="빈 화면\n")))
        self.assertFalse(retryable(obs(blocking=None)))
        self.assertFalse(retryable(obs(session=status(""))))
        self.assertFalse(retryable(obs(session=None, blocking=None)))

    def test_g13_hard_failure_mixed_in_or_all_pass_is_not_retryable(self) -> None:
        self.assertFalse(retryable(obs(session=status("busy")), head="1c5f4acb"))
        self.assertFalse(retryable(obs(session=status("busy")), approved=""))
        self.assertFalse(retryable(obs()))


if __name__ == "__main__":
    unittest.main()
