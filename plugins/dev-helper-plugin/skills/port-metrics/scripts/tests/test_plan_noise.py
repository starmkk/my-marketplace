"""pm_kit.noise·pm_plan noise 테스트(1.0.37 계획 §5.6 — A↔A 쌍 수 사전 산정)."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import pm_plan
from pm_kit import noise
from port_metrics import schema
from tests import helpers

METRIC = "SPD.rtf_max"


class PlanPairsTest(unittest.TestCase):
    def test_noise_min_pairs(self) -> None:
        out = noise.plan_pairs([0.5, -0.4, 1.0, -1.2, 0.2, 5.0, -5.0], 5.0, 0.95)
        self.assertEqual([row.k for row in out.rows], [3, 5, 7, 9, 11])
        self.assertEqual({row.probability for row in out.rows}, {Fraction(1)})
        self.assertEqual(out.min_k, 3)

    def test_noise_needs_more_pairs(self) -> None:
        # 6쌍 중 1쌍이 허용폭 밖: k=3 → 200/216 ≈ 0.926, k=5 → 7500/7776 ≈ 0.965
        out = noise.plan_pairs([0.5, -0.4, 1.0, -1.2, 0.2, 5.1], 5.0, 0.95)
        self.assertEqual(out.rows[0].probability, Fraction(200, 216))
        self.assertEqual(out.rows[1].probability, Fraction(7500, 7776))
        self.assertEqual(out.min_k, 5)


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def deltas(self, values: list[float]) -> str:
        path = self.tmp / "deltas.txt"
        path.write_text("".join(f"{v}\n" for v in values) + "\n", encoding="utf-8")
        return str(path)

    def call(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = pm_plan.main(["noise", "--metric", METRIC, *args])
        return rc, out.getvalue(), err.getvalue()

    def test_noise_width_insufficient_rc1(self) -> None:
        path = self.deltas([6.0, 7.0, 8.0, -0.1, 0.1, 0.2])
        rc, text, _ = self.call("--deltas", path, "--limit-pct", "5")
        self.assertEqual(rc, 1)
        self.assertIn("허용폭 부족", text)

    def test_noise_too_few_deltas_rc2(self) -> None:
        path = self.deltas([0.1, 0.2, 0.3, 0.4, 0.5])
        rc, text, err = self.call("--deltas", path, "--limit-pct", "5")
        self.assertEqual((rc, text), (2, ""))
        self.assertIn("6", err)

    def test_noise_limit_from_thresholds_or_flag(self) -> None:
        path = self.deltas([0.5, -0.4, 1.0, -1.2, 0.2, 5.1])
        scope = {"stages": ["S4"], "purposes": ["regress"], "model_types": []}
        draft = schema.default_thresholds(
            helpers.catalog(), scope | {"input_kind": "audio"}
        )
        self.assertEqual(draft["abba_limits_pct"][METRIC], 5.0)
        frozen = self.tmp / "thresholds.json"
        frozen.write_text(json.dumps(draft), encoding="utf-8")
        by_file = self.call("--deltas", path, "--thresholds", str(frozen))
        by_flag = self.call("--deltas", path, "--limit-pct", "5.0")
        self.assertEqual(by_file[:2], by_flag[:2])
        self.assertEqual(by_flag[0], 0)
        self.assertIn("| 5 | 0.9645 |", by_flag[1])
        self.assertIn("최소 k = 5", by_flag[1])
        rc, text, err = self.call("--deltas", path)
        self.assertEqual((rc, text), (2, ""))
        self.assertIn("--limit-pct", err)
        rc, _, _ = self.call("--deltas", path, "--thresholds", str(frozen), "--metric", "X.y")
        self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
