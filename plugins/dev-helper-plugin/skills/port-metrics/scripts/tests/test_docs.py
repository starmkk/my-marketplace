"""문서·판본·새 키 예제 테스트(1.0.37 계획 §8 단계 E)."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

import make_report
from tests import helpers

Obj = dict[str, Any]

EXAMPLE_1037 = helpers.ROOT / "assets" / "example-1.0.37"
VERSION_IMPACT = helpers.ROOT / "references" / "version-impact.md"
MAX_DOC_LINES = 500
# version-impact.md 「판본·생성기 sha」 표의 행: | 판본 | … | `<sha256 64자>` |
_SHA_ROW = re.compile(r"^\| (?P<version>[0-9][0-9.~]*) \|.*\| `(?P<sha>[0-9a-f]{64})` \|")


def _subprocess_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


class DocsTest(unittest.TestCase):
    def test_skill_md_under_500_lines(self) -> None:
        docs = [helpers.ROOT / "SKILL.md"]
        docs += sorted(
            path
            for path in (helpers.ROOT / "references").glob("*.md")
            if not path.name.startswith("._")
        )
        for path in docs:
            with self.subTest(doc=path.name):
                lines = path.read_text(encoding="utf-8").count("\n")
                self.assertLessEqual(lines, MAX_DOC_LINES)

    def test_version_impact_sha_matches_generator(self) -> None:
        # 표의 마지막(최신) 판본 행 = 지금 생성기 — 생성기를 바꾸면 새 행을 더해야 통과
        text = VERSION_IMPACT.read_text(encoding="utf-8")
        rows = [found for line in text.splitlines() if (found := _SHA_ROW.match(line))]
        self.assertTrue(rows, "version-impact.md 에 판본·생성기 sha 행이 없음")
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            rc = make_report.main(["generator-sha"])
        self.assertEqual(rc, 0)
        self.assertEqual(rows[-1]["sha"], stdout.getvalue().strip(), rows[-1]["version"])


class Example1037Test(unittest.TestCase):
    """assets/example-1.0.37 — 새 선택 키(remeasure·abba_pairs·excluded·errata) 예제."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def run_script(self, script: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(script), *args],
            cwd=self.tmp,
            env=_subprocess_env(),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_example_1037_report_rc0(self) -> None:
        # 예제 자산끼리 결속(동결 파일 sha == 회차 thresholds_sha256)
        asset_sha = hashlib.sha256((EXAMPLE_1037 / "thresholds.json").read_bytes()).hexdigest()
        asset: Obj = json.loads((EXAMPLE_1037 / "results.json").read_text(encoding="utf-8"))
        self.assertEqual({r["identity"]["thresholds_sha256"] for r in asset["runs"]}, {asset_sha})

        # 사용자 절차: 캠페인 동결(generator 키 + 사본) → 본문 기입 → 사본으로 report
        init = self.run_script(
            helpers.SCRIPTS / "make_report.py",
            *("init-thresholds", "--campaign", "ex", "--stages", "S1", "--input-kind", "audio"),
        )
        self.assertEqual(init.returncode, 0, init.stderr)
        frozen = self.tmp / "experiments" / "port-metrics" / "ex" / "thresholds.json"
        generator = json.loads(frozen.read_text(encoding="utf-8"))["generator"]
        body: Obj = json.loads((EXAMPLE_1037 / "thresholds.json").read_text(encoding="utf-8"))
        self.assertNotIn("generator", body)
        body["generator"] = generator
        frozen.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        sha = hashlib.sha256(frozen.read_bytes()).hexdigest()

        # 원자료는 형제 폴더 example/ 을 참조하므로 두 폴더를 같은 배치로 복사
        assets = self.tmp / "assets"
        for name in ("example", "example-1.0.37"):
            shutil.copytree(
                helpers.ROOT / "assets" / name,
                assets / name,
                ignore=shutil.ignore_patterns("._*"),
            )
        results_path = assets / "example-1.0.37" / "results.json"
        for run in asset["runs"]:
            run["identity"]["thresholds_sha256"] = sha
        results_path.write_text(json.dumps(asset, ensure_ascii=False, indent=2), encoding="utf-8")

        copy = frozen.parent / "generator" / "scripts" / "make_report.py"
        report = self.tmp / "report.md"
        done = self.run_script(
            copy, "report", str(results_path), "--campaign", "ex", "-o", str(report)
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = report.read_text(encoding="utf-8").splitlines()
        self.assertIn("- 제외 회차 2 건(부록 A)", lines)
        self.assertEqual(sum(line.endswith("— 동결 결속 일치") for line in lines), 1)
        self.assertIn("## 부록 A. 제외 회차", lines)
        self.assertIn("## 부록 B. 동결 사유 정정(판정 불변)", lines)

    def test_example_1037_campaign_estimate_rc0(self) -> None:
        # 고정 목록 밖: 새 자산 campaign.json 이 pm_plan.py 계약과 어긋나도 조용히 남는 것을 막음
        done = self.run_script(
            helpers.SCRIPTS / "pm_plan.py",
            "estimate",
            *("--plan", str(EXAMPLE_1037 / "campaign.json")),
            *("--thresholds", str(EXAMPLE_1037 / "thresholds.json")),
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("## 단말 시간 추정", done.stdout)
        self.assertNotIn("미보정 추정", done.stdout)


if __name__ == "__main__":
    unittest.main()
