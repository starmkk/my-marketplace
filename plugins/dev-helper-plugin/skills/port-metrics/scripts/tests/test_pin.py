"""pin 모듈 테스트(1.0.37 계획 §3.5 — 생성기 목록·sha·동결 파일 해석)."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from port_metrics import pin, schema
from tests import helpers

SHELL_COMMAND = (
    "LC_ALL=C sha256sum scripts/make_report.py scripts/port_metrics/*.py "
    "assets/catalog.json | sha256sum"
)


class PinBase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def copy_tree(self, name: str = "skill") -> Path:
        """생성기 파일만 든 임시 사본 트리(스킬 루트와 같은 상대 배치)."""
        dest = self.tmp / name
        pin.copy_generator(helpers.ROOT, dest)
        return dest


class GeneratorShaTest(PinBase):
    def test_pin_matches_shell_command(self) -> None:
        root = self.copy_tree()
        files = pin.generator_files(root)
        self.assertEqual(files[0], "scripts/make_report.py")
        self.assertEqual(files[-1], "assets/catalog.json")
        middle = files[1:-1]
        self.assertIn("scripts/port_metrics/pin.py", middle)
        self.assertEqual(middle, sorted(middle, key=str.encode))
        # 사본과 원본은 같은 목록·같은 sha(목록 함수 공용)
        self.assertEqual(files, pin.generator_files(helpers.ROOT))
        sha = pin.generator_sha256(root)
        self.assertEqual(sha, pin.generator_sha256(helpers.ROOT))
        if shutil.which("sha256sum") is None:
            self.skipTest("sha256sum 없음")
        done = subprocess.run(
            ["bash", "-c", SHELL_COMMAND],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(done.stdout.split()[0], sha)

    def test_pin_ignores_pycache_and_appledouble(self) -> None:
        root = self.copy_tree()
        before = pin.generator_sha256(root)
        package = root / "scripts" / "port_metrics"
        (package / "__pycache__").mkdir()
        (package / "__pycache__" / "pin.cpython-310.pyc").write_bytes(b"\x00")
        (package / "__pycache__" / "extra.py").write_text("x = 1\n", encoding="utf-8")
        (package / "._pin.py").write_bytes(b"\x00\x05\x16\x07")
        (root / "scripts" / "._make_report.py").write_bytes(b"\x00")
        (root / "assets" / "._catalog.json").write_bytes(b"\x00")
        self.assertEqual(pin.generator_sha256(root), before)
        self.assertFalse([f for f in pin.generator_files(root) if "._" in f])
        # 사본에도 실리지 않음
        again = self.tmp / "again"
        pin.copy_generator(root, again)
        copied = sorted(p.name for p in again.rglob("*") if p.is_file())
        self.assertEqual(copied, sorted(Path(f).name for f in pin.generator_files(root)))

    def test_pin_changes_on_catalog_edit(self) -> None:
        root = self.copy_tree()
        before = pin.generator_sha256(root)
        catalog = root / "assets" / "catalog.json"
        catalog.write_bytes(catalog.read_bytes() + b" ")
        self.assertNotEqual(pin.generator_sha256(root), before)

    def test_version_unreadable_is_unknown(self) -> None:
        root = self.copy_tree()
        self.assertEqual(pin.skill_version(root), "unknown")
        plugin = self.tmp / "plug" / "skills" / "port-metrics"
        pin.copy_generator(helpers.ROOT, plugin)
        meta = self.tmp / "plug" / ".claude-plugin"
        meta.mkdir()
        (meta / "plugin.json").write_text('{"version": "9.8.7"}', encoding="utf-8")
        self.assertEqual(pin.skill_version(plugin), "9.8.7")
        (meta / "plugin.json").write_text('{"version": 3}', encoding="utf-8")
        self.assertEqual(pin.skill_version(plugin), "unknown")
        (meta / "plugin.json").write_text("{", encoding="utf-8")
        self.assertEqual(pin.skill_version(plugin), "unknown")
        # 판본을 못 읽어도 명령은 rc 0(표시용 — 결속 대상 아님)
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        script = str(root / "scripts" / "make_report.py")
        done = subprocess.run(
            [sys.executable, script, "generator-sha", "--json"],
            cwd=self.tmp,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertEqual(out["skill_version"], "unknown")
        self.assertEqual(out["files_sha256"], pin.generator_sha256(root))
        self.assertEqual([f["path"] for f in out["files"]], pin.generator_files(root))
        first = (root / out["files"][0]["path"]).read_bytes()
        self.assertEqual(out["files"][0]["sha256"], hashlib.sha256(first).hexdigest())
        plain = subprocess.run(
            [sys.executable, script, "generator-sha"],
            cwd=self.tmp,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual((plain.returncode, plain.stdout), (0, out["files_sha256"] + "\n"))


class ResolveTest(PinBase):
    def put(self, relative: str) -> Path:
        path = self.tmp / "experiments" / "port-metrics" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}", encoding="utf-8")
        return path

    def test_resolve_single_default(self) -> None:
        with self.assertRaises(schema.FormatError):
            pin.resolve_thresholds(self.tmp)
        path = self.put("thresholds.json")
        self.assertEqual(pin.resolve_thresholds(self.tmp), path)

    def test_resolve_single_campaign(self) -> None:
        path = self.put("kor/thresholds.json")
        self.assertEqual(pin.resolve_thresholds(self.tmp), path)
        self.assertEqual(pin.campaign_thresholds("kor", self.tmp), path)

    def test_resolve_two_candidates_rc2(self) -> None:
        default = self.put("thresholds.json")
        campaign = self.put("kor/thresholds.json")
        with self.assertRaises(schema.FormatError) as caught:
            pin.resolve_thresholds(self.tmp)
        lines = str(caught.exception).splitlines()
        self.assertEqual([line.strip() for line in lines[1:]], [str(default), str(campaign)])
        self.assertIn("--campaign", lines[0])
        self.assertIn("--thresholds", lines[0])

    def test_resolve_ignores_bak_appledouble_generator(self) -> None:
        path = self.put("thresholds.json")
        self.put("thresholds.json.1.bak")
        self.put("._kor/thresholds.json")
        self.put("generator/thresholds.json")
        self.put("generator.1.bak/thresholds.json")
        self.put("old.bak/thresholds.json")
        self.put("kor/._thresholds.json")
        self.assertEqual(pin.resolve_thresholds(self.tmp), path)


class DependencyTest(unittest.TestCase):
    def test_generator_does_not_import_pm_kit(self) -> None:
        for relative in pin.generator_files(helpers.ROOT):
            if not relative.endswith(".py"):
                continue
            tree = ast.parse((helpers.ROOT / relative).read_text(encoding="utf-8"))
            names: list[str] = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names += [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names.append(node.module or "")
            bad = [n for n in names if n.split(".")[0] == "pm_kit"]
            self.assertEqual(bad, [], relative)


if __name__ == "__main__":
    unittest.main()
