"""preflight 명령 테스트(1.0.37 계획 §3.5 — 임시 git 저장소 사용)."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

import make_report
from port_metrics import pin
from tests import helpers

Obj = dict[str, Any]
INIT = ("init-thresholds", "--stages", "S1,S2", "--input-kind", "audio")
FROZEN_AT = "2026-11-10T09:00:00+09:00"


@unittest.skipIf(shutil.which("git") is None, "git 없음")
class PreflightTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / "repo"
        self.repo.mkdir()
        cwd = Path.cwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, cwd)
        self.path = self.repo / "experiments" / "port-metrics" / "thresholds.json"
        self.copy = self.path.parent / "generator"

    def git(self, *args: str) -> str:
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        done = subprocess.run(
            ["git", *identity, "-c", "commit.gpgsign=false", *args],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout.strip()

    def freeze(self, frozen_at: str | None = FROZEN_AT, fill: bool = True) -> None:
        """동결 파일·사본을 만들고(limit 기입·frozen_at 기록) 저장소에 커밋."""
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(make_report.main(list(INIT)), 0)
        thresholds: Obj = json.loads(self.path.read_text(encoding="utf-8"))
        thresholds["frozen_at"] = frozen_at
        if fill:
            for rule in thresholds["rules"]:
                if rule["limit"] is None and rule["op"] != "record":
                    rule["op"] = "record"
        self.path.write_text(json.dumps(thresholds, indent=2), encoding="utf-8")
        (self.repo / "notes.md").write_text("기록\n", encoding="utf-8")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "freeze")

    def preflight(self, *extra: str) -> tuple[int, Obj]:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            rc = make_report.main(["preflight", *extra])
        out: Obj = json.loads(stdout.getvalue()) if stdout.getvalue() else {}
        return rc, out

    def checks(self, out: Obj) -> list[tuple[str, int]]:
        return [(p["check"], p["rc"]) for p in out["problems"]]

    def test_preflight_clean_ok(self) -> None:
        self.freeze()
        rc, out = self.preflight()
        self.assertEqual((rc, out["problems"]), (0, []))
        self.assertIs(out["ok"], True)
        self.assertIs(out["git_dirty"], False)
        self.assertEqual(out["git_sha"], self.git("rev-parse", "HEAD"))
        self.assertEqual(out["thresholds_path"], str(self.path))
        sha = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.assertEqual(out["thresholds_sha256"], sha)
        self.assertEqual(out["generator_sha256"], pin.generator_sha256(helpers.ROOT))
        self.assertEqual(out["skill_version"], pin.skill_version(helpers.ROOT))
        keys = ["ok", "checked_at", "thresholds_path", "thresholds_sha256"]
        keys += ["generator_sha256", "skill_version", "git_sha", "git_dirty", "problems"]
        self.assertEqual(list(out), keys)
        # --json-out: 미추적(무시) 파일에 같은 내용, 그 파일은 dirty 로 세지 않음
        rc, out = self.preflight("--json-out", "preflight.json", "--repo", str(self.repo))
        self.assertEqual(rc, 0)
        saved = json.loads((self.repo / "preflight.json").read_text(encoding="utf-8"))
        self.assertEqual(saved, out)
        self.assertEqual(self.preflight()[0], 0)

    def test_preflight_untracked_only_ok(self) -> None:
        self.freeze()
        (self.repo / "progress.log").write_text("pass 1\n", encoding="utf-8")
        (self.repo / ".gitignore").write_text("ignored/\n", encoding="utf-8")
        (self.repo / "ignored").mkdir()
        (self.repo / "ignored" / "ledger.json").write_text("{}", encoding="utf-8")
        rc, out = self.preflight()
        self.assertEqual((rc, out["ok"], out["git_dirty"]), (0, True, False))

    def test_preflight_tracked_edit_rc1(self) -> None:
        self.freeze()
        with (self.repo / "notes.md").open("a", encoding="utf-8") as handle:
            handle.write("한 줄 추가\n")
        rc, out = self.preflight()
        self.assertEqual((rc, out["ok"], out["git_dirty"]), (1, False, True))
        self.assertEqual(self.checks(out), [("F5", 1)])
        self.assertIn("notes.md", out["problems"][0]["message"])
        # 스테이징만 해도 dirty
        self.git("add", "notes.md")
        self.assertEqual(self.checks(self.preflight()[1]), [("F5", 1)])

    def test_preflight_unfrozen_rc1(self) -> None:
        self.freeze(frozen_at=None)
        rc, out = self.preflight()
        self.assertEqual((rc, out["ok"]), (1, False))
        self.assertEqual(self.checks(out), [("F1", 1)])

    def test_preflight_future_frozen_at_rc1(self) -> None:
        # 리뷰 L7: 미래 시각 동결은 순서 위반
        self.freeze(frozen_at="2999-01-01T00:00:00+09:00")
        rc, out = self.preflight()
        self.assertEqual(rc, 1)
        self.assertEqual(self.checks(out), [("F1", 1)])
        self.assertIn("미래", out["problems"][0]["message"])

    def test_preflight_running_generator_mismatch_rc2(self) -> None:
        # 리뷰 L7: 실행 중 생성기 ≠ 동결 키(F3 rc 2) — 사본도 키와 달라지므로 rc 1 이 함께 나옴
        self.freeze()
        thresholds: Obj = json.loads(self.path.read_text(encoding="utf-8"))
        thresholds["generator"]["files_sha256"] = "0" * 64
        self.path.write_text(json.dumps(thresholds, indent=2), encoding="utf-8")
        self.git("commit", "-q", "-am", "rebind")
        rc, out = self.preflight()
        self.assertEqual((rc, out["ok"]), (2, False))
        self.assertEqual(self.checks(out), [("F3", 2), ("F3", 1)])
        self.assertIn("생성기 결속 불일치", out["problems"][0]["message"])

    def test_preflight_null_limit_rc1(self) -> None:
        self.freeze(fill=False)
        rc, out = self.preflight()
        self.assertEqual(rc, 1)
        self.assertEqual(self.checks(out), [("F2", 1)])
        self.assertIn("limit null", out["problems"][0]["message"])

    def test_preflight_thresholds_uncommitted_rc1(self) -> None:
        self.freeze()
        self.path.write_bytes(self.path.read_bytes() + b"\n")
        rc, out = self.preflight()
        self.assertEqual(rc, 1)
        self.assertEqual(self.checks(out), [("F4", 1), ("F5", 1)])
        self.assertIn(str(self.path), out["problems"][0]["message"])

    def test_preflight_copy_missing_rc1(self) -> None:
        self.freeze()
        shutil.rmtree(self.copy)
        rc, out = self.preflight()
        self.assertEqual(rc, 1)
        self.assertEqual(self.checks(out), [("F3", 1), ("F5", 1)])
        self.assertIn("사본 없음", out["problems"][0]["message"])

    def test_preflight_copy_tampered_rc1(self) -> None:
        self.freeze()
        target = self.copy / "scripts" / "port_metrics" / "judge.py"
        target.write_bytes(target.read_bytes() + b"\n")
        # 변조를 커밋해 git 은 깨끗해도 동결 기록과의 불일치로 잡힘
        self.git("commit", "-q", "-am", "tamper")
        rc, out = self.preflight()
        self.assertEqual(rc, 1)
        self.assertEqual(self.checks(out), [("F3", 1)])
        self.assertIn("동결 기록과 다름", out["problems"][0]["message"])

    def test_preflight_not_a_repo_rc2(self) -> None:
        self.freeze()
        outside = self.repo.parent / "outside"
        outside.mkdir()
        rc, out = self.preflight("--repo", str(outside))
        self.assertEqual((rc, out["ok"]), (2, False))
        self.assertEqual(self.checks(out), [("F6", 2)])
        self.assertIsNone(out["git_sha"])
        self.assertIsNone(out["git_dirty"])

    def test_preflight_json_out_tracked_rc2(self) -> None:
        self.freeze()
        before = (self.repo / "notes.md").read_bytes()
        rc, out = self.preflight("--json-out", "notes.md")
        self.assertEqual(rc, 2)
        self.assertEqual(self.checks(out), [("json-out", 2)])
        self.assertEqual((self.repo / "notes.md").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
