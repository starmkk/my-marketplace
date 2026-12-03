"""부록 A(제외 회차)·부록 B(동결 사유 정정) 테스트(1.0.37 계획 §4.5)."""

from __future__ import annotations

import unittest
from typing import Any

from port_metrics import render, report, schema
from port_metrics.report import ReportModel
from tests import helpers

Obj = dict[str, Any]


class AppendixBase(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = helpers.catalog()
        self.results, self.thresholds, self.sha = helpers.example()

    def build(self, results: Obj, thresholds: Obj | None = None) -> ReportModel:
        return report.build_report(
            results,
            thresholds or self.thresholds,
            self.sha,
            self.catalog,
            helpers.rows_loader(),
            None,
        )

    def assert_format_error(
        self, results: Obj, needle: str, thresholds: Obj | None = None
    ) -> None:
        """build_report 가 FormatError(CLI 종료 코드 2)로 거부하는지."""
        scope = self.thresholds["scope"]
        self.assertEqual(schema.validate_results(results, self.catalog, scope, None), [])
        with self.assertRaises(schema.FormatError) as caught:
            self.build(results, thresholds)
        self.assertIn(needle, str(caught.exception))


class ExcludedTest(AppendixBase):
    def excluded(self, *entries: tuple[str, str, str]) -> Obj:
        results = helpers.clone(self.results)
        results["excluded"] = [
            {"run_id": run_id, "code": code, "evidence": evidence}
            for run_id, code, evidence in entries
        ]
        return results

    def test_excluded_renders_appendix(self) -> None:
        base = self.build(self.results)
        model = self.build(
            self.excluded(
                ("s4_warm_1", "warmup", "시작 배터리 31.4 < 하한 32.0"),
                ("s4_perf_x", "R5", "회수 못한 입력 3 건, boot_id 불변"),
            )
        )
        self.assertEqual(model.counts, base.counts)
        self.assertEqual((model.overall, model.exit_code), (base.overall, base.exit_code))
        self.assertEqual(model.items, base.items)
        text = render.render_report(model)
        lines = text.splitlines()
        self.assertEqual(lines.count("- 제외 회차 2 건(부록 A)"), 1)
        self.assertLess(lines.index("- 제외 회차 2 건(부록 A)"), lines.index("## 1. 측정 신원"))
        head = lines.index("## 부록 A. 제외 회차")
        self.assertGreater(head, lines.index("## 9. 누락 지표"))
        self.assertEqual(
            lines[head + 2 :],
            [
                "| 회차 | 코드 | 증거 |",
                "|---|---|---|",
                "| s4_warm_1 | warmup | 시작 배터리 31.4 < 하한 32.0 |",
                "| s4_perf_x | R5 | 회수 못한 입력 3 건, boot_id 불변 |",
            ],
        )
        # 키가 없으면 부록·요약 줄도 없고 나머지 본문은 같음
        plain = render.render_report(base)
        self.assertNotIn("부록", plain)
        self.assertNotIn("제외 회차", plain)
        kept = [line for line in lines[: head - 1] if not line.startswith("- 제외 회차")]
        self.assertEqual(kept, plain.splitlines())

    def test_excluded_unknown_code_rc2(self) -> None:
        results = self.excluded(("s4_perf_x", "R9", "임의 사유"))
        self.assert_format_error(results, "excluded[0].code: 'R9'")

    def test_excluded_duplicate_rc2(self) -> None:
        results = self.excluded(("s4_x", "R1", "시작 34.8"), ("s4_x", "R1", "시작 34.9"))
        self.assert_format_error(results, "excluded[1].run_id: s4_x 중복")

    def test_excluded_id_in_runs_rc2(self) -> None:
        results = self.excluded(("s5_perf", "R1", "시작 34.8"))
        self.assert_format_error(results, "excluded[0].run_id: s5_perf 는 runs[] 에 있음")

    def test_excluded_empty_evidence_rc2(self) -> None:
        results = self.excluded(("s4_x", "R1", ""))
        self.assert_format_error(results, "excluded[0].evidence")
        results["excluded"][0] = {"run_id": "s4_x", "code": "R1"}
        self.assert_format_error(results, "excluded[0].evidence: 필수 키 누락")
        results["excluded"][0] = {"run_id": "s4_x", "code": "R1", "evidence": "e", "x": 1}
        self.assert_format_error(results, "미지 키 'x'")

    def test_excluded_codes_follow_frozen_list(self) -> None:
        frozen = helpers.with_remeasure(self.thresholds, ("R1", "R2", "R3"))
        # 동결 목록이 없으면 기본 목록 전체(R4 포함)
        results = self.excluded(("s4_rt_x", "R4", "실시간 패스 열 정지 1 건"))
        self.assertEqual(len(self.build(results).excluded or ()), 1)
        self.assert_format_error(results, "excluded[0].code: 'R4'", frozen)
        # warmup·target_fail 은 목록과 무관하게 허용
        empty = helpers.with_remeasure(self.thresholds, ())
        always = self.excluded(
            ("s4_warm_1", "warmup", "시작 배터리 31.4"),
            ("s4_perf_y", "target_fail", "입력 2 건 종료 코드 139"),
        )
        self.assertEqual(len(self.build(always, empty).excluded or ()), 2)


class ErrataTest(AppendixBase):
    WHEN = {"pair": "S1-S2", "class": "fp"}
    ORIGINAL = "S1 CPU fp32 t1 대 t4 재실행 차"

    def errata(self, **changes: Any) -> Obj:
        entry: Obj = {
            "metric": "NUM.max_abs",
            "when": dict(self.WHEN),
            "field": "noise_source",
            "correction": "S1 CPU fp32 t1 대 t1 재실행 차(t4 는 오기)",
            "recorded_at": "2026-11-20T10:00:00+09:00",
            "approved_by": "사용자 승인 2026-11-20(D-12)",
        }
        entry.update(changes)
        results = helpers.clone(self.results)
        results["errata"] = [entry]
        return results

    def test_errata_renders_appendix_no_judgement_change(self) -> None:
        base = self.build(self.results)
        model = self.build(self.errata())
        self.assertEqual(model.items, base.items)
        self.assertEqual(model.counts, base.counts)
        self.assertEqual((model.overall, model.exit_code), (base.overall, base.exit_code))
        self.assertEqual(model.rule_deviations, base.rule_deviations)
        lines = render.render_report(model).splitlines()
        head = lines.index("## 부록 B. 동결 사유 정정(판정 불변)")
        self.assertEqual(
            lines[head + 2 :],
            [
                "| 규칙 | 필드 | 원문 | 정정 | 기록 시각 | 승인 근거 |",
                "|---|---|---|---|---|---|",
                f"| NUM.max_abs [class=fp, pair=S1-S2] | noise_source | {self.ORIGINAL} | "
                "S1 CPU fp32 t1 대 t1 재실행 차(t4 는 오기) | 2026-11-20T10:00:00+09:00 | "
                "사용자 승인 2026-11-20(D-12) |",
            ],
        )
        self.assertEqual(lines[: head - 1], render.render_report(base).splitlines())
        # 동결 규칙 본문은 그대로
        rule = helpers.by_id(
            [r for r in self.thresholds["rules"] if r["when"] == self.WHEN],
            "metric",
            "NUM.max_abs",
        )
        self.assertEqual(rule["noise_source"], self.ORIGINAL)

    def test_errata_unknown_rule_rc2(self) -> None:
        needle = "errata[0]: (metric, when) 이 동결 규칙과 일치하지 않음"
        self.assert_format_error(self.errata(when={"pair": "S1-S2"}), needle)
        self.assert_format_error(self.errata(metric="NUM.rel_l2", when={}), needle)
        # 규칙은 맞지만 그 규칙에 없는 필드
        self.assert_format_error(self.errata(field="reason"), "그 규칙에 reason 없음")

    def test_errata_judgement_field_rc2(self) -> None:
        for name in ("limit", "op", "when", "noise_floor", "metric"):
            self.assert_format_error(self.errata(field=name), f"errata[0].field: {name!r}")
        self.assert_format_error(self.errata(correction=""), "errata[0].correction")
        self.assert_format_error(self.errata(recorded_at="2026-11-20"), "recorded_at")
        self.assert_format_error(self.errata(approved_by=""), "errata[0].approved_by")


if __name__ == "__main__":
    unittest.main()
