"""check --wait 대기 루프 — 한 회차 관측을 통과·재시도 불가·시간 초과·대상 바뀜까지 되풀이.

판정은 gate 가 하고 시계·sleep 은 주입받음(가짜 시계로 시험). 통과는 한 회차의 모든 항목이
OK 일 때만이며, 돌려주는 판정과 [정보] 줄은 마지막 회차 것 그대로임 — 회차를 섞지 않음.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from session_coordinator.gate import CheckResult, is_retryable

PASSED = "통과"
NOT_RETRYABLE = "재시도 불가"
TIMED_OUT = "시간 초과"
TARGET_CHANGED = "대상 바뀜"


@dataclass(frozen=True)
class Probe:
    """한 회차 관측 — 판정, 같은 스냅숏의 [정보] 줄, 대상 claude(`pid:sessionId`, 못 읽음 None)."""

    results: list[CheckResult]
    notes: list[str]
    target: str | None


@dataclass(frozen=True)
class WaitOutcome:
    probe: Probe
    rounds: int
    elapsed_s: float
    reason: str
    first_target: str | None

    @property
    def passed(self) -> bool:
        """주입 가능 판정 — 사유가 통과일 때만(대상 바뀜은 결과가 전부 OK 여도 불통과)."""
        return self.reason == PASSED


def wait_for_pass(
    probe: Callable[[], Probe],
    wait_s: int,
    interval_s: float,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> WaitOutcome:
    """wait_s 초 안에서 interval_s 마다 다시 관측(0 이면 1회) — 마감 시각에 마지막 1회를 더 봄.

    첫 회차와 대상 claude 가 다르면(기다리는 사이 /clear·재시작) 통과여도 멈춤.
    """
    start = clock()
    first = current = probe()
    rounds = 1
    while True:
        elapsed = clock() - start
        if current.target != first.target:
            reason = TARGET_CHANGED
        elif all(r.ok for r in current.results):
            reason = PASSED
        elif not is_retryable(current.results):
            reason = NOT_RETRYABLE
        elif elapsed >= wait_s:
            reason = TIMED_OUT
        else:
            sleep(min(interval_s, wait_s - elapsed))
            current = probe()
            rounds += 1
            continue
        return WaitOutcome(
            probe=current,
            rounds=rounds,
            elapsed_s=elapsed,
            reason=reason,
            first_target=first.target,
        )
