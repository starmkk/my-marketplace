"""wait 모듈 시험(W1~W8) — check --wait 대기 루프: 통과·재시도 불가·시간 초과·대상 바뀜."""

from __future__ import annotations

import unittest
from collections.abc import Iterable

from session_coordinator.gate import CheckResult
from session_coordinator.wait import (
    NOT_RETRYABLE,
    PASSED,
    TARGET_CHANGED,
    TIMED_OUT,
    Probe,
    WaitOutcome,
    wait_for_pass,
)

OK = [CheckResult("입력 대기", True, "idle · 입력란 empty")]
BUSY = [CheckResult("입력 대기", False, "상태 busy(idle 아님)", retryable=True)]
HARD = [CheckResult("HEAD", False, "HEAD 1c5f4acb ≠ 통지 25de367")]


def probe(results: list[CheckResult], note: str = "", target: str | None = "30:abc") -> Probe:
    return Probe(results=results, notes=[note] if note else [], target=target)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def run(
    probes: Iterable[Probe], wait_s: int, interval_s: float = 5.0
) -> tuple[WaitOutcome, list[float], list[float]]:
    """가짜 시계로 돌림 — 준비한 관측보다 많이 부르면 StopIteration 으로 시험이 깨짐."""
    fake = FakeClock()
    seq = iter(probes)
    called_at: list[float] = []

    def next_probe() -> Probe:
        called_at.append(fake.now)
        return next(seq)

    out = wait_for_pass(next_probe, wait_s, interval_s, clock=fake.clock, sleep=fake.sleep)
    return out, fake.sleeps, called_at


class WaitForPassTest(unittest.TestCase):
    def test_w1_first_round_pass_does_not_sleep(self) -> None:
        out, sleeps, _ = run([probe(OK)], wait_s=60)
        self.assertEqual((out.reason, out.rounds, sleeps), (PASSED, 1, []))
        self.assertTrue(out.passed)

    def test_w2_retry_until_pass_reports_last_snapshot(self) -> None:
        probes = [probe(BUSY, "[정보] 1"), probe(BUSY, "[정보] 2"), probe(OK, "[정보] 3")]
        out, sleeps, _ = run(probes, wait_s=60)
        self.assertEqual((out.reason, out.rounds, sleeps), (PASSED, 3, [5.0, 5.0]))
        self.assertEqual(out.probe.notes, ["[정보] 3"])
        self.assertEqual(out.elapsed_s, 10.0)

    def test_w3_hard_failure_stops_at_once(self) -> None:
        out, sleeps, _ = run([probe(HARD)], wait_s=60)
        self.assertEqual((out.reason, out.rounds, sleeps), (NOT_RETRYABLE, 1, []))
        out, _, _ = run([probe(BUSY), probe(HARD)], wait_s=60)
        self.assertEqual((out.reason, out.rounds, out.probe.results), (NOT_RETRYABLE, 2, HARD))

    def test_w4_timeout_probes_once_more_at_deadline(self) -> None:
        probes = [probe(BUSY, f"[정보] {i}") for i in range(1, 5)]
        out, sleeps, called_at = run(probes, wait_s=12)
        self.assertEqual((out.reason, out.rounds), (TIMED_OUT, 4))
        self.assertEqual(sleeps, [5.0, 5.0, 2.0])
        self.assertEqual(called_at, [0.0, 5.0, 10.0, 12.0])
        self.assertEqual(out.probe.notes, ["[정보] 4"])

    def test_w5_zero_wait_is_single_check(self) -> None:
        out, sleeps, _ = run([probe(BUSY)], wait_s=0)
        self.assertEqual((out.reason, out.rounds, sleeps), (TIMED_OUT, 1, []))

    def test_w6_interval_longer_than_wait_sleeps_only_remaining(self) -> None:
        out, sleeps, _ = run([probe(BUSY), probe(BUSY)], wait_s=3)
        self.assertEqual((out.reason, out.rounds, sleeps), (TIMED_OUT, 2, [3.0]))

    def test_w7_target_change_stops_even_if_new_target_passes(self) -> None:
        out, _, _ = run([probe(BUSY, target="30:abc"), probe(OK, target="31:def")], wait_s=60)
        self.assertEqual((out.reason, out.rounds), (TARGET_CHANGED, 2))
        self.assertTrue(all(r.ok for r in out.probe.results))
        self.assertFalse(out.passed)
        self.assertEqual((out.first_target, out.probe.target), ("30:abc", "31:def"))

    def test_w8_pass_needs_every_check_ok_in_the_same_round(self) -> None:
        a_ok, a_busy = CheckResult("입력 대기", True, "idle"), BUSY[0]
        b_ok = CheckResult("실행 중 0", True, "일 없음")
        b_busy = CheckResult("실행 중 0", False, "1개 — 60 python", retryable=True)
        out, _, _ = run([probe([a_ok, b_busy]), probe([a_busy, b_ok])], wait_s=5)
        self.assertEqual((out.reason, out.rounds, out.passed), (TIMED_OUT, 2, False))


if __name__ == "__main__":
    unittest.main()
