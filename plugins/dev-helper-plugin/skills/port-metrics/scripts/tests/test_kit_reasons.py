"""pm_kit.reasons 테스트(1.0.37 계획 §5.6 — 사유 코드 도출·입력 분류)."""

from __future__ import annotations

import dataclasses
import unittest
from typing import Any

from pm_kit import reasons
from pm_kit.facts import AbbaFacts, InputFacts, PassFacts, Pause, SamplerFacts, StartFacts

VALIDITY: dict[str, Any] = {
    "start_battery_max_c": 34.0,
    "wait_max_sec": 600,
    "sampler_min_n": 100,
    "sampler_max_gap_ratio": 2.0,
    "abba_start_battery_min_c": 30.0,
}
ERROR_LOG = ('{"error": "exit 파일 회수 실패"}',)


def start(battery_c: float = 32.0, clock: bool = True, wait_sec: float = 0) -> StartFacts:
    """시작 기록 생성."""
    return StartFacts(battery_c=battery_c, clock_restored=clock, wait_sec=wait_sec)


def one_input(
    exit_code: int | None = 0, outputs_ok: bool = True, input_id: str = "u1"
) -> InputFacts:
    """입력 1건의 사실 생성."""
    signaled = exit_code is not None and exit_code > 128
    return InputFacts(
        id=input_id, exit_code=exit_code, signaled=signaled, outputs_ok=outputs_ok
    )


def facts(run_id: str = "p1", **changes: Any) -> PassFacts:
    """조건 0 인 S4 perf(max) 패스에 changes 를 덮어쓴 사실."""
    base = PassFacts(
        run_id=run_id,
        stage="S4",
        run_kind="perf",
        pacing="max",
        warmup=False,
        start=start(),
        pauses=(),
        inputs=(one_input(),),
        harness_errors=(),
        boot_id_start="boot-1",
        boot_id_end="boot-1",
    )
    return dataclasses.replace(base, **changes)


def abba(pair: int, side: str, block: str = "blk") -> AbbaFacts:
    """ABBA 자리 생성."""
    return AbbaFacts(block=block, pair=str(pair), side=side)


class DeriveTest(unittest.TestCase):
    def derive(self, item: PassFacts, **validity: Any) -> reasons.Derivation:
        return reasons.derive(item, VALIDITY | validity)

    def test_derive_none_for_clean_pass(self) -> None:
        out = self.derive(facts())
        self.assertIsNone(out.code)
        self.assertEqual(out.also, ())
        self.assertEqual(out.evidence, ())

    def test_derive_r1_boundary_equal_is_ok(self) -> None:
        out = self.derive(facts(start=start(battery_c=34.0, wait_sec=600)))
        self.assertIsNone(out.code)

    def test_derive_r1_temp(self) -> None:
        out = self.derive(facts(start=start(battery_c=34.5)))
        self.assertEqual((out.code, out.also), ("R1", ()))
        self.assertEqual(len(out.evidence), 1)
        self.assertIn("34.5", out.evidence[0])

    def test_derive_r1_clock(self) -> None:
        out = self.derive(facts(start=start(clock=False)))
        self.assertEqual((out.code, out.also), ("R1", ()))
        self.assertEqual(len(out.evidence), 1)
        self.assertIn("클럭", out.evidence[0])

    def test_derive_r1_wait(self) -> None:
        out = self.derive(facts(start=start(wait_sec=660)))
        self.assertEqual((out.code, out.also), ("R1", ()))
        self.assertEqual(len(out.evidence), 1)
        self.assertIn("660", out.evidence[0])

    def test_derive_r2_only_for_abba(self) -> None:
        cold = start(battery_c=29.0)
        self.assertIsNone(self.derive(facts(start=cold)).code)
        out = self.derive(facts(start=cold, abba=abba(1, "a")))
        self.assertEqual(out.code, "R2")
        self.assertIn("29.0", out.evidence[0])

    def test_derive_r3_boundary(self) -> None:
        at_cap = (Pause(start=10.0, end=910.0), Pause(start=1000.0, end=1900.0))
        self.assertIsNone(self.derive(facts(pauses=at_cap)).code)
        over = (*at_cap, Pause(start=2000.0, end=2000.5))
        out = self.derive(facts(pauses=over))
        self.assertEqual(out.code, "R3")
        self.assertIn("1800.5", out.evidence[0])
        # 열 기록이 불완전하면 정지가 없었다고 보지 않음
        out = self.derive(facts(thermal_gaps=("thermal.jsonl 미회수",)))
        self.assertEqual(out.code, "R3")
        self.assertIn("열 기록 불완전", out.evidence[0])

    def test_derive_r3_pause_capped(self) -> None:
        # 계획의 정지 상한이 1800 s 보다 작아 누계 규칙에는 안 걸리는 패스
        short = (Pause(start=10.0, end=70.0),)
        self.assertIsNone(self.derive(facts(pauses=short)).code)
        out = self.derive(facts(pauses=short, pause_capped=True))
        self.assertEqual((out.code, out.also), ("R3", ()))
        self.assertEqual(out.evidence, ("R3: 정지 상한 도달 — 이후 열 보호 꺼짐",))

    def test_derive_r4_realtime_only(self) -> None:
        paused = (Pause(start=10.0, end=20.0),)
        self.assertIsNone(self.derive(facts(pauses=paused)).code)
        out = self.derive(facts(pacing="realtime", pauses=paused))
        self.assertEqual(out.code, "R4")

    def test_derive_r5_requires_error_log(self) -> None:
        lost = (one_input(), one_input(None, input_id="u2"))
        out = self.derive(facts(inputs=lost, harness_errors=ERROR_LOG))
        self.assertEqual(out.code, "R5")
        self.assertIn("u2", out.evidence[0])
        out = self.derive(facts(inputs=lost))
        self.assertEqual(out.code, "target_fail")

    def test_derive_r5_reboot_becomes_target_fail(self) -> None:
        lost = (one_input(), one_input(None, input_id="u2"))
        base = facts(inputs=lost, harness_errors=ERROR_LOG)
        for boot_end in ("boot-2", None):
            out = self.derive(dataclasses.replace(base, boot_id_end=boot_end))
            self.assertEqual(out.code, "target_fail", boot_end)
            self.assertNotIn("R5", out.also)

    def test_derive_r6_s1_exit_code(self) -> None:
        host = facts(stage="S1", run_kind="accuracy", pacing=None, start=None)
        self.assertIsNone(self.derive(host).code)
        for bad in (one_input(2), one_input(0, outputs_ok=False)):
            out = self.derive(dataclasses.replace(host, inputs=(bad,)))
            self.assertEqual((out.code, out.also), ("R6", ()))

    def test_derive_r7_sampler_quality(self) -> None:
        item = facts(run_kind="sampler", sampler=SamplerFacts(n=100, max_gap_ratio=2.0))
        self.assertIsNone(self.derive(item).code)
        low = dataclasses.replace(item, sampler=SamplerFacts(n=99, max_gap_ratio=2.0))
        out = self.derive(low)
        self.assertEqual(out.code, "R7")
        self.assertIn("99", out.evidence[0])
        with self.assertRaises(ValueError):
            self.derive(dataclasses.replace(item, sampler=None))

    def test_derive_priority_target_over_all(self) -> None:
        item = facts(
            start=start(battery_c=35.0),
            pacing="realtime",
            pauses=(Pause(start=1.0, end=2.0),),
            inputs=(one_input(1),),
        )
        out = self.derive(item)
        self.assertEqual(out.code, "target_fail")
        self.assertEqual(out.also, ("R1", "R4"))
        self.assertEqual(len(out.evidence), 3)

    def test_derive_priority_warmup_over_r2(self) -> None:
        item = facts(warmup=True, start=start(battery_c=29.0), abba=abba(1, "a"))
        out = self.derive(item)
        self.assertEqual((out.code, out.also), ("warmup", ()))
        self.assertIn("< 하한", out.evidence[0])
        # 시작 전 표시가 있으면 대역 안·하한 미동결이어도 warmup(사실은 evidence 에)
        in_band = dataclasses.replace(item, start=start(battery_c=31.0))
        out = self.derive(in_band)
        self.assertEqual(out.code, "warmup")
        self.assertIn("하한 미만 아님", out.evidence[0])
        no_band = {k: v for k, v in VALIDITY.items() if k != "abba_start_battery_min_c"}
        out = reasons.derive(in_band, no_band)
        self.assertEqual(out.code, "warmup")
        self.assertIn("미동결", out.evidence[0])

    def test_derive_warmup_requires_prestart_flag(self) -> None:
        item = facts(warmup=False, start=start(battery_c=29.0), abba=abba(1, "a"))
        self.assertEqual(self.derive(item).code, "R2")

    def test_derive_d_pair_bidirectional(self) -> None:
        hot = start(battery_c=35.0)
        for bad_side, good_side in (("a", "b"), ("b", "a")):
            passes = [
                facts("bad", abba=abba(1, bad_side), start=hot),
                facts("good", abba=abba(1, good_side)),
                facts("other_pair", abba=abba(2, "a")),
                facts("other_block", abba=abba(1, "a", block="blk2")),
            ]
            out = reasons.derive_all(passes, VALIDITY)
            self.assertEqual(out["bad"].code, "R1")
            self.assertEqual(out["good"].code, "D")
            self.assertIn("D(bad)", out["good"].evidence[0])
            self.assertIsNone(out["other_pair"].code)
            self.assertIsNone(out["other_block"].code)

    def test_derive_d_perf_to_sampler_only(self) -> None:
        quality = SamplerFacts(n=200, max_gap_ratio=1.0)
        passes = [
            facts("perf", nonce="n1", start=start(battery_c=35.0)),
            facts("sampler", nonce="n1", run_kind="sampler", sampler=quality),
            facts("perf2", nonce="n2"),
            facts(
                "sampler2",
                nonce="n2",
                run_kind="sampler",
                sampler=SamplerFacts(n=10, max_gap_ratio=1.0),
            ),
        ]
        out = reasons.derive_all(passes, VALIDITY)
        self.assertEqual(out["sampler"].code, "D")
        self.assertIn("D(perf)", out["sampler"].evidence[0])
        self.assertEqual(out["sampler2"].code, "R7")
        self.assertIsNone(out["perf2"].code)

    def test_derive_disabled_code_not_emitted(self) -> None:
        item = facts(pacing="realtime", pauses=(Pause(start=1.0, end=2.0),))
        enabled = [code for code in reasons.DEFAULT_CODES if code != "R4"]
        out = reasons.derive(item, VALIDITY, enabled)
        self.assertIsNone(out.code)
        self.assertEqual(out.also, ())
        hot = dataclasses.replace(item, start=start(battery_c=35.0))
        out = reasons.derive(hot, VALIDITY, enabled)
        self.assertEqual((out.code, out.also), ("R1", ()))
        with self.assertRaises(ValueError):
            reasons.derive(item, VALIDITY, ["R1", "R9"])

    def test_derive_limits_from_validity(self) -> None:
        item = facts(start=start(battery_c=33.5))
        self.assertIsNone(self.derive(item).code)
        out = self.derive(item, start_battery_max_c=33.0)
        self.assertEqual(out.code, "R1")
        self.assertIn("33.0", out.evidence[0])


class ClassifyTest(unittest.TestCase):
    def test_classify_one_process_applies_rc_to_all(self) -> None:
        inputs = tuple(one_input(None, input_id=f"u{n}") for n in (1, 2, 3))
        item = facts(inputs=inputs, inputs_mode="one_process", process_exit_code=1)
        out = reasons.classify_inputs(item)
        self.assertEqual(out.failed, ("u1", "u2", "u3"))
        self.assertEqual((out.ok, out.uncollected), ((), ()))
        done = dataclasses.replace(item, process_exit_code=0)
        self.assertEqual(reasons.classify_inputs(done).ok, ("u1", "u2", "u3"))

    def test_classify_rc0_missing_output_is_fail(self) -> None:
        inputs = (one_input(0), one_input(0, outputs_ok=False, input_id="u2"))
        out = reasons.classify_inputs(facts(inputs=inputs))
        self.assertEqual((out.ok, out.failed, out.uncollected), (("u1",), ("u2",), ()))
        # 출력 존재를 확인하지 않은 패스는 (나)로 분류하지 않고 그 사실을 evidence 에 남김
        unchecked = facts(inputs=inputs, outputs_checked=False)
        self.assertEqual(reasons.classify_inputs(unchecked).failed, ())
        derived = reasons.derive(unchecked, VALIDITY)
        self.assertIsNone(derived.code)
        self.assertIn("outputs_checked=false", derived.evidence[0])


if __name__ == "__main__":
    unittest.main()
