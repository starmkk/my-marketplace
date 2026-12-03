"""pm_kit.estimate·pm_plan estimate 테스트(1.0.37 계획 §5.6 — 비용 추정·기능 목록)."""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any

import pm_plan
from pm_kit import estimate
from port_metrics import schema
from tests import helpers

Obj = dict[str, Any]

CAMPAIGN = Path(__file__).resolve().parent / "fixtures" / "campaign.json"
AUDIO_SEC = 8604.0  # 2.39 h
SCOPE: Obj = {
    "stages": ["S1", "S2", "S3", "S4", "S5"],
    "purposes": [],
    "model_types": [],
    "input_kind": "audio",
}
CALIBRATION: Obj = {
    "source": "experiments/pilot/report.md",
    "rtf_max": {"S1": 0.02, "S3": 0.05, "S4": 0.03, "S5": 0.03},
    "load_sec": 5,
    "cooldown_sec": {"max": 900, "realtime": 0},
    "warmup_per_block": [0, 4],
    "warmup_sec": 300,
}


def one_pass(pass_id: str = "K1", **changes: Any) -> Obj:
    """S5 perf 실시간 1회 패스에 changes 를 덮어쓴 계획 항목."""
    base: Obj = {
        "id": pass_id,
        "stage": "S5",
        "run_kind": "perf",
        "pacing": "realtime",
        "manifest": "m",
        "repeat": 1,
        "judged": True,
    }
    base.update(changes)
    return base


def plan(*passes: Obj, **changes: Any) -> Obj:
    """보정값이 든 캠페인 계획."""
    base: Obj = {
        "schema": "port-metrics-campaign/1",
        "campaign": "kor",
        "manifests": {"m": {"audio_sec": AUDIO_SEC, "n_inputs": 60}},
        "calibration": helpers.clone(CALIBRATION),
        "passes": list(passes),
        "incident_margin_pct": 20,
    }
    base.update(changes)
    return base


def thresholds(scope: Obj | None = None, **top: Any) -> Obj:
    """scope 의 카탈로그 기본 thresholds(미동결)에 최상위 키를 덮어쓴 것."""
    out = schema.default_thresholds(helpers.catalog(), scope or SCOPE)
    out.update(top)
    return out


def names(features: list[estimate.Feature]) -> list[str]:
    """기능 목록의 기능 이름."""
    return [feature.key for feature in features]


class EstimateTest(unittest.TestCase):
    def test_estimate_realtime_equals_audio(self) -> None:
        out = estimate.estimate(plan(one_pass(repeat=3)), SCOPE)
        row = out.rows[0]
        self.assertEqual((row.runs, row.run_sec), (3, AUDIO_SEC + 5))
        self.assertEqual(row.low_sec, 3 * AUDIO_SEC + 3 * 5)
        self.assertAlmostEqual(3 * AUDIO_SEC / 3600, 7.17, places=2)
        self.assertEqual((out.device.low, out.device.high), (row.low_sec, row.low_sec))

    def test_estimate_max_uses_rtf(self) -> None:
        out = estimate.estimate(plan(one_pass(stage="S4", pacing="max")), SCOPE)
        row = out.rows[0]
        self.assertAlmostEqual(row.run_sec, AUDIO_SEC * 0.03 + 5, places=9)
        self.assertEqual(row.cooldown_sec, 900)
        self.assertAlmostEqual(row.low_sec, AUDIO_SEC * 0.03 + 5 + 900, places=9)

    def test_estimate_realtime_cooldown_default_zero(self) -> None:
        calibration = helpers.clone(CALIBRATION)
        calibration["cooldown_sec"] = {"max": 900}
        out = estimate.estimate(
            plan(one_pass(repeat=2), calibration=calibration), SCOPE
        )
        self.assertEqual(out.rows[0].cooldown_sec, 0)
        self.assertEqual(out.rows[0].low_sec, 2 * (AUDIO_SEC + 5))

    def test_estimate_abba_counts_pairs(self) -> None:
        block = {"block": "kn4", "pairs": 3, "noise": True}
        out = estimate.estimate(plan(one_pass(repeat=2, abba=block)), SCOPE)
        self.assertEqual(out.rows[0].runs, 12)

    def test_estimate_warmup_range(self) -> None:
        block = {"block": "kn4", "pairs": 3}
        out = estimate.estimate(plan(one_pass(abba=block)), SCOPE)
        row = out.rows[0]
        runs_sec = 6 * (AUDIO_SEC + 5)
        self.assertEqual((row.warmup_low_sec, row.warmup_high_sec), (0, 1200))
        self.assertEqual((row.low_sec, row.high_sec), (runs_sec, runs_sec + 1200))
        self.assertEqual((out.device.low, out.device.high), (runs_sec, runs_sec + 1200))
        self.assertAlmostEqual(out.device_with_margin.high, (runs_sec + 1200) * 1.2)

    def test_estimate_aux_listed_separately(self) -> None:
        out = estimate.estimate(
            plan(one_pass("K1"), one_pass("K9", repeat=2, judged=False)), SCOPE
        )
        once = AUDIO_SEC + 5
        self.assertEqual((out.judged.low, out.aux.low, out.device.low), (once, 2 * once, 3 * once))

    def test_estimate_host_stages_excluded_from_device(self) -> None:
        passes = (
            one_pass("H1", stage="S1", run_kind="accuracy", pacing=None),
            one_pass("H3", stage="S3", pacing="max"),
            one_pass("K1"),
        )
        out = estimate.estimate(plan(*passes), SCOPE)
        self.assertEqual(out.device.low, AUDIO_SEC + 5)
        self.assertAlmostEqual(out.host_sec, AUDIO_SEC * 0.07 + 10, places=9)
        self.assertEqual([row.device for row in out.rows], [False, False, True])
        self.assertEqual(out.rows[1].cooldown_sec, 0)

    def test_abba_order_three_pairs(self) -> None:
        self.assertEqual(estimate.abba_order(3), ["A", "B", "B", "A", "A", "B"])
        self.assertEqual(estimate.abba_order(4)[6:], ["B", "A"])

    def test_abba_order_rejects_two(self) -> None:
        with self.assertRaises(ValueError):
            estimate.abba_order(2)


class FeaturesTest(unittest.TestCase):
    def test_features_s4_only_perf(self) -> None:
        out = estimate.required_features(
            plan(one_pass(stage="S4", pacing="max")), thresholds()
        )
        self.assertEqual(names(out), ["identity", "thermal", "detach"])
        self.assertEqual(
            estimate.required_features(plan(one_pass(stage="S3")), thresholds()), []
        )

    def test_features_with_sampler_abba_remeasure(self) -> None:
        passes = (
            one_pass("K1", abba={"block": "b", "pairs": 3}),
            one_pass("K2", run_kind="sampler", pacing="max"),
        )
        frozen = thresholds(remeasure={"codes": ["R1"], "max_per_role": 1})
        out = estimate.required_features(plan(*passes), frozen)
        self.assertEqual(
            names(out),
            ["identity", "thermal", "abba", "sampler_split", "remeasure", "detach"],
        )

    def test_features_streaming_realtime_adds_s9(self) -> None:
        streaming = thresholds(SCOPE | {"model_types": ["streaming"]})
        out = estimate.required_features(plan(one_pass()), streaming)
        self.assertEqual(names(out), ["identity", "thermal", "realtime_t0", "detach"])
        out = estimate.required_features(plan(one_pass(pacing="max")), streaming)
        self.assertNotIn("realtime_t0", names(out))


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def write(self, name: str, obj: Obj) -> Path:
        path = self.tmp / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        return path

    def run_estimate(self, plan_obj: Obj, frozen: Obj | None = None) -> tuple[int, str, str]:
        plan_path = self.write("campaign.json", plan_obj)
        frozen_path = self.write("thresholds.json", frozen or thresholds())
        args = ["estimate", "--plan", str(plan_path), "--thresholds", str(frozen_path)]
        return self.call(args)

    def call(self, args: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = pm_plan.main(args)
        return rc, out.getvalue(), err.getvalue()

    def test_estimate_uncalibrated_marked(self) -> None:
        rc, text, _ = self.run_estimate(plan(one_pass()))
        self.assertEqual(rc, 0)
        self.assertNotIn("미보정 추정", text)
        self.assertIn("## 단말 시간 추정", text)
        self.assertIn("## 필요한 하네스 기능", text)
        for change in ({"calibration": None}, {"calibration": CALIBRATION | {"source": None}}):
            obj = plan(one_pass())
            if change["calibration"] is None:
                del obj["calibration"]
            else:
                obj.update(change)
            rc, text, _ = self.run_estimate(obj)
            self.assertEqual(rc, 0)
            self.assertIn("미보정 추정", text.split("## 단말 시간 추정")[0])
            self.assertIn("보정 단계", text.split("## 위험")[1])

    def test_estimate_non_audio_requires_wall_est_rc2(self) -> None:
        other = thresholds(SCOPE | {"input_kind": "other"})
        obj = plan(one_pass(pacing="max"), manifests={"m": {"n_inputs": 60}})
        rc, _, err = self.run_estimate(obj, other)
        self.assertEqual(rc, 2)
        self.assertIn("wall_sec_est", err)
        obj["passes"][0]["wall_sec_est"] = 100
        rc, text, _ = self.run_estimate(obj, other)
        self.assertEqual(rc, 0)
        self.assertIn("| 105 |", text)

    def test_plan_unknown_manifest_rc2(self) -> None:
        rc, out, err = self.run_estimate(plan(one_pass(manifest="none")))
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("manifest", err)

    def test_plan_stage_outside_scope_rc2(self) -> None:
        frozen = thresholds(SCOPE | {"stages": ["S1", "S2", "S3", "S4"]})
        rc, out, err = self.run_estimate(plan(one_pass(stage="S5")), frozen)
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("scope", err)

    def test_plan_bad_schema_rc2(self) -> None:
        rc, _, err = self.run_estimate(plan(one_pass(), schema="port-metrics-campaign/2"))
        self.assertEqual(rc, 2)
        self.assertIn("schema", err)
        for broken in ({"repeat": 0}, {"abba": {"block": "b", "pairs": 2}}, {"pacing": None}):
            rc, _, _ = self.run_estimate(plan(one_pass(**broken)))
            self.assertEqual(rc, 2, broken)
        path = self.tmp / "broken.json"
        path.write_text("{", encoding="utf-8")
        frozen_path = self.write("thresholds.json", thresholds())
        rc, _, _ = self.call(
            ["estimate", "--plan", str(path), "--thresholds", str(frozen_path)]
        )
        self.assertEqual(rc, 2)

    def test_plan_abba_pairs_differs_from_frozen_rc2(self) -> None:
        frozen = thresholds()
        frozen["validity"]["abba_pairs"] = 5
        obj = plan(one_pass(abba={"block": "b", "pairs": 3}))
        problems = estimate.plan_problems(obj, frozen)
        self.assertEqual(len(problems), 1)
        self.assertIn("abba_pairs 5", problems[0])
        obj["passes"][0]["abba"]["pairs"] = 5
        self.assertEqual(estimate.plan_problems(obj, frozen), [])
        obj["passes"][0]["abba"]["pairs"] = 3
        rc, out, err = self.run_estimate(obj, frozen)
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("abba_pairs", err)

    def test_risk_section_states_campaign_total(self) -> None:
        block = {"block": "kn4", "pairs": 3}
        rc, text, _ = self.run_estimate(plan(one_pass(abba=block)))
        self.assertEqual(rc, 0)
        risk = text.split("## 위험")[1]
        # 6 × (8604 + 5) = 51654 s = 14.35 h, 예열 상한 1200 s 포함 14.68 h
        self.assertIn("14.35~14.68 h", risk)
        self.assertIn("캠페인 전체 재측정", risk)
        self.assertIn("preflight", risk)

    def test_estimate_campaign_flag_resolves(self) -> None:
        obj = json.loads(CAMPAIGN.read_text(encoding="utf-8"))
        plan_path = self.write("campaign.json", obj)
        self.write("experiments/port-metrics/kor/thresholds.json", thresholds())
        out_path = self.tmp / "estimate.md"
        cwd = Path.cwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, cwd)
        rc, out, _ = self.call(
            ["estimate", "--plan", str(plan_path), "--campaign", "kor", "-o", str(out_path)]
        )
        self.assertEqual((rc, out), (0, ""))
        self.assertIn("## 단말 시간 추정", out_path.read_text(encoding="utf-8"))
        rc, _, _ = self.call(["estimate", "--plan", str(plan_path), "--campaign", "Kor"])
        self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
