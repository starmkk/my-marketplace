"""자동 재개 주입 조건 승인·신원·②③④ 판정(순수 함수). 판독하지 못한 값은 모두 불통과.

조건 ①([준비됨] 통지)은 메시지라서 여기서 검사하지 않음 — 조율 세션이 확인.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from session_coordinator import screen
from session_coordinator.claude_files import SessionInfo
from session_coordinator.procs import Proc
from session_coordinator.registry import SessionEntry

MIN_SHA_CHARS = 7
# 기다리면 idle 로 돌아오는 상태(차례 진행·답 대기) — 그 밖의 값은 재시도하지 않음
RETRYABLE_STATUSES = frozenset({"busy", "waiting"})


@dataclass(frozen=True)
class Observation:
    session: SessionInfo | None
    screen_raw: str
    head: str | None
    blocking: list[Proc] | None  # None = 판독 못 함


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str
    retryable: bool = False  # 불통과가 기다리면 풀릴 수 있는가 — 모르면 False(막는 쪽)


def _approval(approved: str) -> CheckResult:
    if not approved.strip():
        return CheckResult(
            "승인", False, "대장 approved 비어 있음 — 사용자 상시 승인 없이는 주입하지 않음"
        )
    return CheckResult("승인", True, approved.strip()[:80])


def _identity(obs: Observation, entry: SessionEntry) -> CheckResult:
    if obs.session is None:
        return CheckResult("신원", False, "pane 의 claude 세션 파일을 찾지 못함")
    want = os.path.realpath(entry.identity_cwd)
    got = os.path.realpath(obs.session.cwd)
    if got != want:
        return CheckResult(
            "신원", False, f"cwd {got} ≠ 대장 {want} — pane id 가 다른 세션일 수 있음"
        )
    return CheckResult("신원", True, f"pid {obs.session.pid} · 세션 {obs.session.session_id[:8]}")


def _input_ready(obs: Observation) -> CheckResult:
    if obs.session is None:
        return CheckResult("입력 대기", False, "세션 상태를 읽지 못함")
    if obs.session.status != "idle":
        return CheckResult(
            "입력 대기",
            False,
            f"상태 {obs.session.status or '없음'}(idle 아님)",
            retryable=obs.session.status in RETRYABLE_STATUSES,
        )
    if screen.has_dialog(obs.screen_raw):
        return CheckResult(
            "입력 대기",
            False,
            "질문 대화 상자 열림 — 사용자 결정, 대신 답하지 않음",
            retryable=True,
        )
    state = screen.input_state(obs.screen_raw)
    if state not in ("empty", "suggestion"):
        return CheckResult("입력 대기", False, f"입력란 {state} — 사람이 친 글이거나 판독 불가")
    return CheckResult("입력 대기", True, f"idle · 입력란 {state}")


def _head(obs: Observation, expected: str) -> CheckResult:
    if obs.head is None:
        return CheckResult("HEAD", False, "worktree HEAD 를 읽지 못함")
    if len(expected) < MIN_SHA_CHARS or not obs.head.startswith(expected):
        return CheckResult("HEAD", False, f"HEAD {obs.head[:12]} ≠ 통지 {expected}")
    return CheckResult("HEAD", True, obs.head[:12])


def _idle_procs(obs: Observation) -> CheckResult:
    if obs.blocking is None:
        return CheckResult("실행 중 0", False, "프로세스를 판독하지 못함")
    if obs.blocking:
        shown = "; ".join(f"{p.pid} {p.cmdline[:80]}" for p in obs.blocking[:5])
        return CheckResult("실행 중 0", False, f"{len(obs.blocking)}개 — {shown}", retryable=True)
    return CheckResult("실행 중 0", True, "worktree·claude 자손에 일하는 프로세스 없음")


def evaluate(
    obs: Observation, entry: SessionEntry, expected_head: str, approved: str
) -> list[CheckResult]:
    """승인 → 신원 → 입력 대기(②) → HEAD(③) → 실행 중 0(④). 모두 ok 여야 주입 가능."""
    return [
        _approval(approved),
        _identity(obs, entry),
        _input_ready(obs),
        _head(obs, expected_head),
        _idle_procs(obs),
    ]


def is_retryable(results: list[CheckResult]) -> bool:
    """불통과가 있고 모두 기다리면 풀릴 수 있는 것일 때만 True — 하나라도 아니면 즉시 멈춤."""
    failures = [r for r in results if not r.ok]
    return bool(failures) and all(r.retryable for r in failures)
