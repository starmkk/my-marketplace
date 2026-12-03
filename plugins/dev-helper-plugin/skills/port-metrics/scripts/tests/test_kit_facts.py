"""pm_kit.facts 테스트(1.0.37 계획 §5.6 — 패스 산출 폴더 → 사실)."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

from pm_kit import facts

PASS_DIRS = Path(__file__).resolve().parent / "fixtures" / "pass_dirs"


class FromPassDirTest(unittest.TestCase):
    def test_facts_missing_file_is_error(self) -> None:
        with self.assertRaises(facts.FactsError) as caught:
            facts.from_pass_dir(PASS_DIRS / "no_start")
        self.assertIn("start.json", str(caught.exception))

    def test_facts_reads_pass_dir(self) -> None:
        item = facts.from_pass_dir(PASS_DIRS / "k4_a1")
        self.assertEqual((item.run_id, item.stage, item.run_kind), ("k4_a1", "S5", "perf"))
        self.assertEqual((item.pacing, item.warmup, item.nonce), ("realtime", False, "n-k4-a1"))
        self.assertEqual(item.start, facts.StartFacts(31.5, True, 120))
        self.assertEqual(item.pauses, (facts.Pause(start=100.0, end=160.5),))
        self.assertEqual(item.pauses[0].sec, 60.5)
        self.assertEqual(item.abba, facts.AbbaFacts(block="kn4", pair="1", side="a"))
        self.assertEqual((item.boot_id_start, item.boot_id_end), ("boot-0001", "boot-0001"))
        self.assertEqual(
            item.inputs,
            (
                facts.InputFacts("call_001", 0, False, True),
                facts.InputFacts("call_002", 0, False, False),
            ),
        )
        self.assertEqual((item.harness_errors, item.sampler), ((), None))
        # error 사건(온도 판독 실패) = 열 기록 불완전
        self.assertEqual(item.thermal_gaps, ("온도 판독 실패 1건",))
        self.assertTrue(item.outputs_checked)

        one = facts.from_pass_dir(PASS_DIRS / "k1_one")
        self.assertEqual((one.inputs_mode, one.process_exit_code), ("one_process", 1))
        self.assertEqual([i.exit_code for i in one.inputs], [None, None, None])
        self.assertIsNone(one.pacing)
        self.assertEqual(one.thermal_gaps, ())
        # required_outputs 가 빈 패스: 출력 존재 미확인
        self.assertFalse(one.outputs_checked)

        # 종료 코드·thermal.jsonl 미회수: 오류 기록이 있을 때만 읽히고 열 기록 불완전으로 남음
        lost = facts.from_pass_dir(PASS_DIRS / "k5_lost")
        self.assertEqual([i.exit_code for i in lost.inputs], [0, None])
        self.assertEqual(len(lost.harness_errors), 1)
        self.assertEqual(lost.thermal_gaps, ("thermal.jsonl 미회수",))

    def test_facts_rejects_bad_values(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        broken: tuple[tuple[str, str, Any, str], ...] = (
            ("pass.json", "stage", "S9", "stage"),
            ("pass.json", "run_kind", "smoke", "run_kind"),
            ("pass.json", "pacing", "fast", "pacing"),
            ("start.json", "input_ids", [], "input_ids"),
            ("end.json", "outputs_checked", None, "outputs_checked"),
        )
        for number, (name, key, value, expected) in enumerate(broken):
            dest = Path(tmp.name) / str(number) / "k4_a1"
            shutil.copytree(PASS_DIRS / "k4_a1", dest, ignore=shutil.ignore_patterns("._*"))
            obj = json.loads((dest / name).read_text(encoding="utf-8"))
            obj[key] = value
            (dest / name).write_text(json.dumps(obj), encoding="utf-8")
            with self.assertRaises(facts.FactsError) as caught:
                facts.from_pass_dir(dest)
            self.assertIn(expected, str(caught.exception))

    def test_facts_cap_event_sets_pause_capped(self) -> None:
        self.assertFalse(facts.from_pass_dir(PASS_DIRS / "k4_a1").pause_capped)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dest = Path(tmp.name) / "k4_a1"
        shutil.copytree(PASS_DIRS / "k4_a1", dest, ignore=shutil.ignore_patterns("._*"))
        events = (
            {"t_uptime": 100.0, "event": "pause", "temp_c": 46.0},
            {"t_uptime": 160.0, "event": "cap", "temp_c": 46.5},
        )
        (dest / "thermal.jsonl").write_text(
            "".join(json.dumps(event) + "\n" for event in events), encoding="utf-8"
        )
        item = facts.from_pass_dir(dest)
        self.assertTrue(item.pause_capped)
        self.assertEqual(item.pauses, (facts.Pause(start=100.0, end=160.0),))


if __name__ == "__main__":
    unittest.main()
