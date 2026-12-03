"""make_report CLI 테스트(계획서 §8 45~48)."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

import make_report
from port_metrics import pin, render, schema
from port_metrics.report import build_report
from tests import helpers

Obj = dict[str, Any]


def write_json(path: Path, obj: Obj) -> None:
    """JSON 파일 기록."""
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


class CliBase(unittest.TestCase):
    """임시 폴더와 예제 사본 도우미."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def copy_example(self) -> Path:
        dest = self.tmp / "example"
        shutil.copytree(helpers.EXAMPLE, dest, ignore=shutil.ignore_patterns("._*"))
        return dest

    def report_rc(self, base: Path, *extra: str) -> int:
        args = ["report", str(base / "results.json")]
        args += ["--thresholds", str(base / "thresholds.json")]
        args += ["-o", str(base / "report.md"), *extra]
        return make_report.main(args)


class CliTest(CliBase):
    def test_cli_report_rc(self) -> None:
        base = self.copy_example()
        self.assertEqual(self.report_rc(base), 1)
        text = (base / "report.md").read_text(encoding="utf-8")
        self.assertIn("SPD.jitter", text)
        # §0 에 사용한 동결 파일 절대 경로 표시(엉뚱한 파일 사용을 드러냄)
        self.assertIn(f"- 임계 파일: `{(base / 'thresholds.json').resolve()}`", text)

        # 판정 대상 0 건: S1 만·목적 없음·other 입력 → 필수 지표가 전부 기록 지표
        zero = self.tmp / "zero"
        zero.mkdir()
        rc = make_report.main(
            ["init-thresholds", "--stages", "S1", "--input-kind", "other"]
            + ["-o", str(zero / "thresholds.json")]
        )
        self.assertEqual(rc, 0)
        thresholds: Obj = json.loads((zero / "thresholds.json").read_text("utf-8"))
        thresholds["frozen_at"] = "2026-11-10T09:00:00+09:00"
        write_json(zero / "thresholds.json", thresholds)
        sha = hashlib.sha256((zero / "thresholds.json").read_bytes()).hexdigest()
        rows = [
            {"unit_id": f"u{i}", "wall_ms": 10.0, "kind": "steady", "paused": False}
            | {"units": 5}
            for i in range(4)
        ]
        (zero / "timing.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
        )
        results: Obj = {
            "schema": "port-metrics-results/1",
            "project": {
                "name": "zero",
                "task_metric": {"id": "F1", "unit": "%", "direction": "higher"},
            },
            "runs": [
                {
                    "run_id": "s1_perf",
                    "stage": "S1",
                    "backend": "cpu",
                    "run_kind": "perf",
                    "pacing": "max",
                    "profile": "fp32-high-normal-t4",
                    "effective": {
                        "weight_storage": "fp32",
                        "matmul_accum": "fp32",
                        "activation_quant": "none",
                    },
                    "started_at": "2026-11-11T10:00:00+09:00",
                    "identity": {
                        "git_sha": "abc",
                        "git_dirty": False,
                        "manifest_sha256": "m",
                        "threads_effective": 4,
                        "thresholds_sha256": sha,
                        "torch_version": "2.5.1",
                        "device_name": "cpu",
                        "tf32": False,
                        "checkpoint_sha256": "c",
                        "attn_impl": "eager",
                    },
                    "nonce": "n1",
                    "timing": "timing.jsonl",
                    "meta": {"rss_peak_kb": 1024},
                    "values": [{"metric": "ACC.primary", "value": 90.0}],
                }
            ],
        }
        write_json(zero / "results.json", results)
        model = make_report.load_model(
            zero / "results.json", zero / "thresholds.json", None
        )
        self.assertEqual(model.missing, [])
        judged = sum(n for s, n in model.counts.items() if s != "record_only")
        self.assertEqual(judged, 0)
        self.assertGreater(model.counts["record_only"], 0)
        self.assertEqual(self.report_rc(zero), 1)

    def test_cli_thresholds_tamper(self) -> None:
        base = self.copy_example()
        path = base / "thresholds.json"
        path.write_bytes(path.read_bytes() + b" ")
        model = make_report.load_model(base / "results.json", path, None)
        self.assertEqual(len(model.runs), 22)
        for run in model.runs:
            self.assertTrue(run.problems, run.run_id)
        measured = [i for i in model.items if i.kind != "missing"]
        self.assertTrue(measured)
        self.assertEqual({i.status for i in measured}, {"invalid"})
        self.assertEqual(self.report_rc(base), 1)

    def test_cli_schema_error_rc2(self) -> None:
        base = self.copy_example()
        good = (base / "results.json").read_text(encoding="utf-8")
        (base / "results.json").write_text(good[:-20], encoding="utf-8")
        self.assertEqual(self.report_rc(base), 2)
        (base / "results.json").write_text(
            good.replace('"schema"', '"x": NaN, "schema"', 1), encoding="utf-8"
        )
        self.assertEqual(self.report_rc(base), 2)
        obj: Obj = json.loads(good)
        del obj["runs"][0]["stage"]
        write_json(base / "results.json", obj)
        self.assertEqual(self.report_rc(base), 2)
        (base / "results.json").write_text(good, encoding="utf-8")
        self.assertEqual(self.report_rc(base, "--partial", "S9"), 2)
        self.assertEqual(self.report_rc(base), 1)

    def test_cli_init_and_checklist(self) -> None:
        out = self.tmp / "thresholds.json"
        rc = make_report.main(
            ["init-thresholds", "--stages", "S1,S2,S3,S4,S5"]
            + ["--purposes", "convert,regress,ship", "--model-types", "streaming"]
            + ["--input-kind", "audio", "-o", str(out)]
        )
        self.assertEqual(rc, 0)
        catalog = helpers.catalog()
        thresholds: Obj = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(schema.validate_thresholds(thresholds, catalog), [])
        self.assertIsNone(thresholds["frozen_at"])
        self.assertEqual(thresholds["validity"]["start_battery_max_c"], 34.0)
        checklist = self.tmp / "checklist.md"
        rc = make_report.main(
            ["checklist", "--thresholds", str(out), "-o", str(checklist)]
        )
        self.assertEqual(rc, 0)
        text = checklist.read_text(encoding="utf-8")
        required = catalog.required(thresholds["scope"], None).ids()
        self.assertGreater(len(required), 20)
        for metric_id in sorted(required):
            self.assertIn(f"`{metric_id}`", text)
        self.assertNotIn("SPD.units_per_sec", text)
        self.assertIn("S3~S5 회차마다 identity.call_path", text)
        self.assertIn("S3-S4 chain pair", text)
        # convert 목적: S1-S2 NUM 판정 규칙(record 제외)마다 noise_floor 기입 요구
        self.assertEqual(text.count("noise_floor 기입(convert)"), 4)
        self.assertIn("`NUM.max_abs` [pair=S1-S2, class=fp]: noise_floor", text)
        self.assertNotIn("`NUM.max_abs` [pair=S2-S3]: noise_floor", text)

    def test_cli_default_thresholds_path(self) -> None:
        # 계획 밖 추가(2026-11-18 사용자 요청): 동결 파일 기본 위치·덮어쓰기 거부
        init = ["init-thresholds", "--stages", "S1,S2", "--input-kind", "audio"]
        cwd = Path.cwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, cwd)
        default = self.tmp / "experiments" / "port-metrics" / "thresholds.json"
        self.assertEqual(make_report.main(init), 0)
        self.assertTrue(default.is_file())
        first = default.read_bytes()
        # 재실행은 동결 파일을 덮어쓰지 않음(rc 2, 내용 불변)
        self.assertEqual(make_report.main(init), 2)
        self.assertEqual(default.read_bytes(), first)
        # --force 일 때만 덮어쓰고 이전 판본은 번호 붙은 .bak 으로 보관(반복해도 보존)
        default.write_text("{}", encoding="utf-8")
        self.assertEqual(make_report.main([*init, "--force"]), 0)
        self.assertEqual(default.read_bytes(), first)
        default.write_text('{"x": 1}', encoding="utf-8")
        self.assertEqual(make_report.main([*init, "--force"]), 0)
        bak1 = default.with_name("thresholds.json.1.bak")
        bak2 = default.with_name("thresholds.json.2.bak")
        self.assertEqual(bak1.read_text("utf-8"), "{}")
        self.assertEqual(bak2.read_text("utf-8"), '{"x": 1}')
        # -o - 는 파일 대신 stdout(init·checklist 모두, '-' 파일 생성 없음)
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(make_report.main([*init, "-o", "-"]), 0)
            self.assertEqual(make_report.main(["checklist", "-o", "-"]), 0)
        self.assertIn('"frozen_at": null', stdout.getvalue())
        self.assertFalse((self.tmp / "-").exists())
        # checklist 는 --thresholds 생략 시 기본 위치를 읽고 사용 경로를 알림
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(make_report.main(["checklist", "-o", "c.md"]), 0)
        self.assertTrue((self.tmp / "c.md").is_file())
        self.assertIn(f"임계 파일: {default.resolve()}", stderr.getvalue())
        default.unlink()
        self.assertEqual(make_report.main(["checklist", "-o", "c.md"]), 2)
        # 기본 위치가 .gitignore 대상이면 커밋 누락 경고(git 없는 환경은 이 구간 생략)
        if shutil.which("git") is None:
            return
        repo = self.tmp / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / ".gitignore").write_text("experiments/\n", encoding="utf-8")
        os.chdir(repo)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(make_report.main(init), 0)
        self.assertIn(".gitignore 대상", stderr.getvalue())

    # ------------------------------------------------ 1.0.25(계획 §4 T19·T20)

    def test_example_report_matches_golden(self) -> None:
        # T19: 새 키가 없는 입력은 1.0.24(HEAD 371be19)와 리포트 바이트·rc 동일
        golden = helpers.SCRIPTS / "tests" / "golden"
        results, thresholds, sha = helpers.example()
        model = build_report(
            results, thresholds, sha, helpers.catalog(), helpers.rows_loader(), None
        )
        text = render.render_report(model).encode("utf-8")
        self.assertEqual(text, (golden / "example_report_1.0.24.md").read_bytes())
        rc = (golden / "example_rc_1.0.24.txt").read_text(encoding="utf-8")
        self.assertEqual(model.exit_code, int(rc))

    def test_cli_expected_fail_only_rc0(self) -> None:
        # T20: CLI 경로 확인 — thresholds 를 고쳤으므로 회차 thresholds_sha256 을 다시 씀
        base = self.copy_example()
        _, thresholds, _ = helpers.example()
        changed = helpers.expect_fail(thresholds, "SPD.jitter", "S5", regress=False)
        write_json(base / "thresholds.json", changed)
        sha = hashlib.sha256((base / "thresholds.json").read_bytes()).hexdigest()
        results: Obj = json.loads((base / "results.json").read_text(encoding="utf-8"))
        for run in results["runs"]:
            run["identity"]["thresholds_sha256"] = sha
        write_json(base / "results.json", results)
        self.assertEqual(self.report_rc(base), 0)
        text = (base / "report.md").read_text(encoding="utf-8")
        self.assertIn("- 종합 판정: **pass** (종료 코드 0) — 예상 fail 1 건", text)


class Generator137Test(CliBase):
    """1.0.37 계획 §3.5 — 생성기 판본 고정·사본·캠페인 위치."""

    INIT = ("init-thresholds", "--stages", "S1,S2", "--input-kind", "audio")

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            rc = make_report.main(list(args))
        return rc, stdout.getvalue(), stderr.getvalue()

    def chdir_tmp(self) -> None:
        cwd = Path.cwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, cwd)

    def bound_example(self, files_sha256: str) -> Path:
        """예제 사본의 동결 파일에 generator 키를 넣고 회차 thresholds_sha256 을 다시 씀."""
        base = self.copy_example()
        _, thresholds, _ = helpers.example()
        thresholds["generator"] = {
            "skill_version": "1.0.37",
            "files_sha256": files_sha256,
            "method": "listing-v1",
        }
        write_json(base / "thresholds.json", thresholds)
        sha = hashlib.sha256((base / "thresholds.json").read_bytes()).hexdigest()
        results: Obj = json.loads((base / "results.json").read_text(encoding="utf-8"))
        for run in results["runs"]:
            run["identity"]["thresholds_sha256"] = sha
        write_json(base / "results.json", results)
        return base

    def test_init_writes_generator_key_and_copy(self) -> None:
        out = self.tmp / "frozen" / "thresholds.json"
        rc, _, stderr = self.run_cli(*self.INIT, "-o", str(out))
        self.assertEqual(rc, 0)
        thresholds: Obj = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(schema.validate_thresholds(thresholds, helpers.catalog()), [])
        generator = thresholds["generator"]
        self.assertEqual(sorted(generator), ["files_sha256", "method", "skill_version"])
        self.assertEqual(generator["method"], "listing-v1")
        self.assertEqual(generator["skill_version"], pin.skill_version(helpers.ROOT))
        self.assertEqual(generator["files_sha256"], pin.generator_sha256(helpers.ROOT))
        copy = out.parent / "generator"
        self.assertTrue((copy / "scripts" / "make_report.py").is_file())
        self.assertTrue((copy / "scripts" / "port_metrics" / "pin.py").is_file())
        self.assertTrue((copy / "assets" / "catalog.json").is_file())
        self.assertEqual(pin.generator_sha256(copy), generator["files_sha256"])
        self.assertIn(f"생성기 사본: {copy.resolve()}", stderr)

    def test_init_copy_runs_standalone(self) -> None:
        # D1 핵심 경로: generator 키가 든 동결본을 사본으로 실행 = 설치본과 같은 리포트
        out = self.tmp / "frozen" / "thresholds.json"
        self.assertEqual(self.run_cli(*self.INIT, "-o", str(out))[0], 0)
        copy = out.parent / "generator"
        base = self.bound_example(pin.generator_sha256(copy))
        tampered = self.tmp / "tampered"
        shutil.copytree(copy, tampered)
        with (tampered / "scripts" / "port_metrics" / "judge.py").open("ab") as handle:
            handle.write(b"\n")
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        env["PYTHONDONTWRITEBYTECODE"] = "1"

        def run(root: Path, name: str) -> tuple[int, bytes | None]:
            target = base / name
            done = subprocess.run(
                [sys.executable, str(root / "scripts" / "make_report.py"), "report"]
                + [str(base / "results.json")]
                + ["--thresholds", str(base / "thresholds.json"), "-o", str(target)],
                cwd=self.tmp,
                env=env,
                capture_output=True,
                check=False,
            )
            return done.returncode, target.read_bytes() if target.exists() else None

        copied = run(copy, "copy.md")
        self.assertEqual(copied, run(helpers.ROOT, "installed.md"))
        self.assertEqual(copied[0], 1)
        assert copied[1] is not None
        self.assertEqual(copied[1].decode("utf-8").count("— 동결 결속 일치"), 1)
        # 1바이트 바뀐 사본은 실행 생성기 불일치로 리포트를 내지 않음
        self.assertEqual(run(tampered, "tampered.md"), (2, None))

    def test_init_leftover_generator_dir_rc2(self) -> None:
        out = self.tmp / "frozen" / "thresholds.json"
        (out.parent / "generator").mkdir(parents=True)
        (out.parent / "generator" / "keep.txt").write_text("x", encoding="utf-8")
        for extra in ((), ("--force",)):
            rc, _, stderr = self.run_cli(*self.INIT, "-o", str(out), *extra)
            self.assertEqual(rc, 2)
            self.assertIn("생성기 사본만 남아", stderr)
        self.assertFalse(out.exists())
        self.assertEqual(
            [p.name for p in (out.parent / "generator").iterdir()], ["keep.txt"]
        )

    def test_init_stdout_makes_no_copy(self) -> None:
        self.chdir_tmp()
        rc, stdout, stderr = self.run_cli(*self.INIT, "-o", "-")
        self.assertEqual(rc, 0)
        self.assertIn("files_sha256", json.loads(stdout)["generator"])
        self.assertEqual(list(self.tmp.iterdir()), [])
        self.assertIn("사본(generator/)은 만들지 않음", stderr)

    def test_init_force_rotates_copy(self) -> None:
        out = self.tmp / "frozen" / "thresholds.json"
        self.assertEqual(self.run_cli(*self.INIT, "-o", str(out))[0], 0)
        first = out.read_bytes()
        copy = out.parent / "generator"
        # 이전 사본임을 알아볼 표식(다시 만든 사본에는 없어야 함)
        (copy / "assets" / "catalog.json").write_bytes(b"old")
        self.assertEqual(self.run_cli(*self.INIT, "-o", str(out), "--force")[0], 0)
        self.assertEqual(out.with_name("thresholds.json.1.bak").read_bytes(), first)
        old = out.parent / "generator.1.bak"
        self.assertEqual((old / "assets" / "catalog.json").read_bytes(), b"old")
        self.assertTrue((old / "scripts" / "make_report.py").is_file())
        self.assertEqual(pin.generator_sha256(copy), pin.generator_sha256(helpers.ROOT))
        # 한 번 더: 같은 번호 2 로 함께 밀림
        self.assertEqual(self.run_cli(*self.INIT, "-o", str(out), "--force")[0], 0)
        self.assertTrue(out.with_name("thresholds.json.2.bak").is_file())
        self.assertTrue((out.parent / "generator.2.bak" / "scripts").is_dir())
        self.assertEqual((old / "assets" / "catalog.json").read_bytes(), b"old")

    def test_report_generator_match_adds_line(self) -> None:
        plain = self.copy_example()
        self.assertEqual(self.report_rc(plain), 1)
        self.assertNotIn("생성기", (plain / "report.md").read_text(encoding="utf-8"))
        shutil.rmtree(plain)
        sha = pin.generator_sha256(helpers.ROOT)
        base = self.bound_example(sha)
        thresholds = ["--thresholds", str(base / "thresholds.json")]
        rc, _, stderr = self.run_cli(
            "report", str(base / "results.json"), *thresholds, "-o", str(base / "report.md")
        )
        self.assertEqual(rc, 1)
        self.assertNotIn("생성기 결속: 미기록", stderr)
        lines = (base / "report.md").read_text(encoding="utf-8").splitlines()
        found = [i for i, line in enumerate(lines) if line.startswith("- 생성기:")]
        self.assertEqual(len(found), 1)
        self.assertEqual(
            lines[found[0]], f"- 생성기: 1.0.37 (sha256 {sha[:12]}) — 동결 결속 일치"
        )
        self.assertTrue(lines[found[0] - 1].startswith("- 임계 파일: `"))
        self.assertTrue(lines[found[0] + 1].startswith("- thresholds sha256: `"))

    def test_report_generator_mismatch_rc2(self) -> None:
        base = self.bound_example("0" * 64)
        thresholds = ["--thresholds", str(base / "thresholds.json")]
        rc, _, stderr = self.run_cli(
            "report", str(base / "results.json"), *thresholds, "-o", str(base / "r.md")
        )
        self.assertEqual(rc, 2)
        self.assertFalse((base / "r.md").exists())
        self.assertIn("생성기 결속 불일치", stderr)
        self.assertIn("동결 판본 1.0.37 (sha256 000000000000)", stderr)
        self.assertIn(pin.generator_sha256(helpers.ROOT)[:12], stderr)
        copy = base.resolve() / "generator" / "scripts" / "make_report.py"
        self.assertIn(str(copy), stderr)
        rc, _, _ = self.run_cli("checklist", *thresholds, "-o", str(base / "c.md"))
        self.assertEqual(rc, 2)
        self.assertFalse((base / "c.md").exists())

    def test_generator_key_malformed_rc2(self) -> None:
        good = pin.generator_sha256(helpers.ROOT)
        for key, value in (("files_sha256", good[:63]), ("method", "listing-v9")):
            base = self.bound_example(good)
            path = base / "thresholds.json"
            thresholds: Obj = json.loads(path.read_text(encoding="utf-8"))
            thresholds["generator"][key] = value
            write_json(path, thresholds)
            rc, _, stderr = self.run_cli(
                "report", str(base / "results.json"), "--thresholds", str(path)
            )
            self.assertEqual(rc, 2, key)
            self.assertIn(f"generator.{key}", stderr)
            shutil.rmtree(base)

    def test_campaign_init_path(self) -> None:
        self.chdir_tmp()
        self.assertEqual(self.run_cli(*self.INIT, "--campaign", "kor")[0], 0)
        folder = self.tmp / "experiments" / "port-metrics" / "kor"
        self.assertTrue((folder / "thresholds.json").is_file())
        self.assertTrue((folder / "generator" / "scripts" / "make_report.py").is_file())
        self.assertFalse((folder.parent / "thresholds.json").exists())
        # 기존 파일 거부는 현행, checklist 의 --campaign 은 그 경로의 축약
        self.assertEqual(self.run_cli(*self.INIT, "--campaign", "kor")[0], 2)
        rc, _, stderr = self.run_cli("checklist", "--campaign", "kor", "-o", "c.md")
        self.assertEqual(rc, 0)
        self.assertIn(f"임계 파일: {(folder / 'thresholds.json').resolve()}", stderr)
        both = ("--campaign", "kor", "--thresholds", str(folder / "thresholds.json"))
        self.assertEqual(self.run_cli("checklist", *both, "-o", "c.md")[0], 2)

    def test_campaign_bad_name_rc2(self) -> None:
        self.chdir_tmp()
        for name in ("Kor", "kor/eng", "_kor", "kor_1", "..", ""):
            self.assertEqual(self.run_cli(*self.INIT, "--campaign", name)[0], 2, name)
            self.assertEqual(self.run_cli("checklist", "--campaign", name)[0], 2, name)
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_campaign_generator_prefix_rc2(self) -> None:
        # 리뷰 M1: 사본 폴더와 겹치는 이름은 후보 탐색에서 빠지므로 만들 때 거부
        self.chdir_tmp()
        for name in ("generator", "generator-kor", "generator2"):
            rc, _, stderr = self.run_cli(*self.INIT, "--campaign", name)
            self.assertEqual(rc, 2, name)
            self.assertIn("'generator' 로 시작", stderr)
        self.assertEqual(list(self.tmp.iterdir()), [])
        self.assertEqual(self.run_cli(*self.INIT, "--campaign", "kor-generator")[0], 0)

    def test_campaign_with_output_rc2(self) -> None:
        self.chdir_tmp()
        for output in ("t.json", "-"):
            rc, stdout, _ = self.run_cli(*self.INIT, "--campaign", "kor", "-o", output)
            self.assertEqual((rc, stdout), (2, ""))
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_resolve_two_candidates_rc2(self) -> None:
        self.chdir_tmp()
        self.assertEqual(self.run_cli(*self.INIT)[0], 0)
        self.assertEqual(self.run_cli("checklist", "-o", "c.md")[0], 0)
        self.assertEqual(self.run_cli(*self.INIT, "--campaign", "kor")[0], 0)
        (self.tmp / "c.md").unlink()
        rc, _, stderr = self.run_cli("checklist", "-o", "c.md")
        self.assertEqual(rc, 2)
        self.assertFalse((self.tmp / "c.md").exists())
        base = Path("experiments") / "port-metrics"
        self.assertIn(f"\n  {base / 'thresholds.json'}\n", stderr)
        self.assertIn(f"\n  {base / 'kor' / 'thresholds.json'}\n", stderr)
        self.assertEqual(self.run_cli("checklist", "--campaign", "kor", "-o", "c.md")[0], 0)


if __name__ == "__main__":
    unittest.main()
