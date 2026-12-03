"""참조 단말 실행기 pm_run.py 테스트(1.0.37 계획 §6.8 — 가짜 adb·임시 git 저장소 사용)."""

from __future__ import annotations

import contextlib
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
from unittest import mock

import make_report
import pm_run
from pm_kit import facts, reasons
from tests.fakes import kit

Obj = dict[str, Any]

FROZEN_AT = "2026-11-10T09:00:00+09:00"
IDENTITY_OUT = "SM-TEST\nfake-soc\n16\nCpus_allowed_list:\t0-7\n"
REQUIRED = ("git", "dash")


@unittest.skipIf(any(shutil.which(tool) is None for tool in REQUIRED), "git·dash 필요")
class RunnerTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.addCleanup(self.reap)
        self.repo = self.tmp / "repo"
        self.work = self.tmp / "work"
        self.device = self.tmp / "device"
        for folder in (self.repo, self.work, self.device):
            folder.mkdir()
        cwd = Path.cwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, cwd)
        self.thresholds = self.repo / "experiments" / "port-metrics" / "thresholds.json"
        self.out = self.repo / "out"
        self.temp = self.work / "battery_temp"
        self.temp.write_text("30\n", encoding="utf-8")
        self.log = self.work / "target.log"
        self.adb = self.work / "adb"
        shutil.copyfile(kit.FAKE_ADB, self.adb)
        self.adb.chmod(0o755)
        self.config_path = self.work / "fake-adb.json"
        self.calls_path = self.work / "calls.jsonl"
        self.intercept: dict[str, Any] = {
            "getprop": IDENTITY_OUT,
            "scaling_max_freq": "1800000 1800000\n2400000 2400000\n",
            "random/boot_id": "boot-1\n",
        }
        self.offline: Obj | None = None
        env = mock.patch.dict(os.environ, {"FAKE_ADB_CONFIG": str(self.config_path)})
        env.start()
        self.addCleanup(env.stop)
        self.freeze()

    def reap(self) -> None:
        self.assertEqual(kit.reap(self.tmp), [], "시험 프로세스가 남음")

    def git(self, *args: str) -> None:
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(
            ["git", *identity, "-c", "commit.gpgsign=false", *args],
            cwd=self.repo,
            capture_output=True,
            check=True,
        )

    def freeze(self) -> None:
        """S4 동결 파일·생성기 사본을 임시 저장소에 커밋(대기 상한 0.3 s·ABBA 하한 28)."""
        init = ["init-thresholds", "--stages", "S4", "--input-kind", "audio"]
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(make_report.main(init), 0)
        frozen: Obj = json.loads(self.thresholds.read_text(encoding="utf-8"))
        frozen["frozen_at"] = FROZEN_AT
        frozen["validity"] |= {"wait_max_sec": 0.3, "abba_start_battery_min_c": 28.0}
        for rule in frozen["rules"]:
            if rule["limit"] is None:
                rule["op"] = "record"
        self.thresholds.write_text(json.dumps(frozen, indent=2), encoding="utf-8")
        self.validity: Obj = frozen["validity"]
        (self.repo / "notes.md").write_text("기록\n", encoding="utf-8")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "freeze")

    def plan(self, inputs: str = "a\t0\n", ticks: int = 1, **changes: Any) -> Obj:
        """per_input 패스 계획. 입력 값 = 그 입력의 가짜 대상 종료 코드."""
        (self.work / "inputs.tsv").write_text(inputs, encoding="utf-8")
        base: Obj = {
            "schema": "port-metrics-pass/1",
            "run_id": "p1",
            "stage": "S4",
            "run_kind": "perf",
            "pacing": "max",
            "nonce": "n-p1",
            "device_dir": str(self.device),
            "command": ["sh", str(kit.TARGET), str(self.log), str(ticks), "{input}"]
            + ["{out}/{id}.txt"],
            "env": {"PM_TEST": "1"},
            "inputs": str(self.work / "inputs.tsv"),
            "inputs_mode": "per_input",
            "thresholds": str(self.thresholds),
            "required_outputs": ["{out}/{id}.txt"],
            "thermal": {
                "period_sec": 0.05,
                "source": {"mode": "file", "path": str(self.temp), "scale": 1},
            },
            "poll_sec": 0.05,
            "collect_max_sec": 20,
        }
        base.update(changes)
        return base

    def run_pass(self, plan: Obj, *extra: str) -> tuple[int, str, str]:
        rules = [{"contains": key, "stdout": value} for key, value in self.intercept.items()]
        config: Obj = {"sh": "dash", "intercept": rules}
        if self.offline is not None:
            config["offline"] = self.offline
        self.config_path.write_text(json.dumps(config), encoding="utf-8")
        plan_path = self.work / f"{plan.get('run_id', 'plan')}.json"
        plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        args = ["pass", "--plan", str(plan_path), "--out", str(self.out)]
        args += ["--adb", str(self.adb), "--serial", "FAKE0001", *extra]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = pm_run.main(args)
        return rc, out.getvalue(), err.getvalue()

    def calls(self) -> list[Obj]:
        if not self.calls_path.is_file():
            return []
        text = self.calls_path.read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines()]

    def shell_calls(self, contains: str) -> list[Obj]:
        return [c for c in self.calls() if c["argv"][2] == "shell" and contains in c["argv"][3]]

    def launches(self) -> int:
        return len(self.shell_calls("pm_detach.sh launch"))

    def read(self, name: str, run_id: str = "p1") -> Obj:
        out: Obj = json.loads((self.out / run_id / name).read_text(encoding="utf-8"))
        return out

    def rc_file(self, input_id: str, run_id: str = "p1") -> str:
        return (self.out / run_id / "exit" / f"{input_id}.rc").read_text(encoding="utf-8")

    def target_log(self) -> list[list[str]]:
        return [line.split() for line in self.log.read_text(encoding="utf-8").splitlines()]

    def test_pass_happy_path_collects_rc(self) -> None:
        rc, _, err = self.run_pass(self.plan("a\t0\nb\t0\n"))
        self.assertEqual(rc, 0, err)
        folder = self.out / "p1"
        for name in ("pass.json", "preflight.json", "identity.json", "start.json", "end.json"):
            self.assertTrue((folder / name).is_file(), name)
        self.assertEqual((self.rc_file("a"), self.rc_file("b")), ("0\n", "0\n"))
        self.assertEqual((folder / "thermal.jsonl").read_text(encoding="utf-8"), "")
        self.assertFalse((folder / "harness-errors.jsonl").exists())
        self.assertTrue((folder / "stdout" / "a.txt").is_file())
        start, end, identity = (self.read(n) for n in ("start.json", "end.json", "identity.json"))
        self.assertEqual((start["boot_id"], end["boot_id_end"]), ("boot-1", "boot-1"))
        self.assertEqual((start["battery_c"], start["clock_restored"]), (30.0, True))
        self.assertEqual(start["input_ids"], ["a", "b"])
        self.assertEqual((end["outputs_checked"], end["outputs_missing"]), (True, []))
        self.assertEqual((identity["device_model"], identity["soc"]), ("SM-TEST", "fake-soc"))
        self.assertEqual((identity["android"], identity["cpus_allowed"]), ("16", "0-7"))
        self.assertEqual(identity["thresholds_sha256"], self.read("preflight.json")["thresholds_sha256"])
        self.assertEqual(len(identity["pushed"]), 4)
        self.assertTrue(all(call["argv"][:2] == ["-s", "FAKE0001"] for call in self.calls()))
        self.assertEqual(self.launches(), 1)

    def test_pass_target_nonzero_still_rc0(self) -> None:
        plan = self.plan("a\t3\nb\t0\n", required_outputs=["{out}/{id}.txt", "{out}/b.txt"])
        rc, _, _ = self.run_pass(plan)
        self.assertEqual(rc, 0)
        self.assertEqual((self.rc_file("a"), self.rc_file("b")), ("3\n", "0\n"))
        end = self.read("end.json")
        self.assertEqual((end["outputs_checked"], end["outputs_missing"]), (True, []))
        self.assertEqual(end["runner_rc"], 0)
        # 종료 코드 0 인데 필수 출력이 없으면 단말 확인으로 드러남(실행기 rc 는 그대로 0)
        plan = self.plan(run_id="p2", required_outputs=["{out}/{id}.missing"])
        rc, _, _ = self.run_pass(plan)
        self.assertEqual(rc, 0)
        self.assertEqual(self.read("end.json", "p2")["outputs_missing"], ["a"])
        derived = reasons.derive(facts.from_pass_dir(self.out / "p2"), self.validity)
        self.assertEqual(derived.code, "target_fail")

    def test_pass_start_too_hot_rc4_no_launch(self) -> None:
        self.temp.write_text("35\n", encoding="utf-8")
        rc, _, err = self.run_pass(self.plan())
        self.assertEqual(rc, 4)
        self.assertIn("시작 조건 불충족", err)
        self.assertGreater(len(self.shell_calls(f"cat {self.temp}")), 1)
        self.assertEqual(self.launches(), 0)
        self.assertFalse((self.out / "p1" / "start.json").exists())
        self.assertIn("35.0", self.read("not-started.json")["reason"])
        # 시작하지 않은 시도는 회차가 아님: 같은 run_id 로 다시 시작할 수 있음
        self.temp.write_text("30\n", encoding="utf-8")
        rc, _, _ = self.run_pass(self.plan())
        self.assertEqual(rc, 0)
        self.assertFalse((self.out / "p1" / "not-started.json").exists())
        # 발사된 패스의 산출 폴더는 덮어쓰지 않음
        rc, _, err = self.run_pass(self.plan())
        self.assertEqual(rc, 2)
        self.assertIn("이미 발사된", err)

    def test_pass_start_clock_not_restored_rc4(self) -> None:
        self.intercept["scaling_max_freq"] = "1800000 1800000\n2000000 2400000\n"
        rc, _, err = self.run_pass(self.plan())
        self.assertEqual(rc, 4)
        self.assertIn("클럭 복구 False", err)
        self.assertEqual(self.launches(), 0)

    def test_pass_start_boundary_equal_starts(self) -> None:
        self.temp.write_text("34\n", encoding="utf-8")
        rc, _, _ = self.run_pass(self.plan())
        self.assertEqual(rc, 0)
        self.assertEqual(self.read("start.json")["battery_c"], 34.0)
        self.assertEqual(len(self.shell_calls(f"cat {self.temp}")), 1)

    def test_pass_abba_below_band_rc4_immediate(self) -> None:
        self.temp.write_text("27\n", encoding="utf-8")
        abba = {"block": "b1", "pair": 1, "side": "a"}
        rc, _, err = self.run_pass(self.plan(abba=abba))
        self.assertEqual(rc, 4)
        self.assertIn(pm_run.WARMUP_HINT, err)
        self.assertEqual(len(self.shell_calls(f"cat {self.temp}")), 1)
        self.assertEqual(self.launches(), 0)

    def test_pass_warmup_flag_skips_lower_bound(self) -> None:
        self.temp.write_text("27\n", encoding="utf-8")
        abba = {"block": "b1", "pair": 1, "side": "a"}
        rc, _, _ = self.run_pass(self.plan(abba=abba, warmup=True))
        self.assertEqual(rc, 0)
        start = self.read("start.json")
        self.assertEqual((start["warmup"], start["battery_c"]), (True, 27.0))
        derived = reasons.derive(facts.from_pass_dir(self.out / "p1"), self.validity)
        self.assertEqual(derived.code, "warmup")

    def test_pass_preflight_dirty_rc4(self) -> None:
        (self.repo / "notes.md").write_text("기록\n측정 중 수정\n", encoding="utf-8")
        rc, _, err = self.run_pass(self.plan())
        self.assertEqual(rc, 4)
        self.assertIn("git_dirty", err)
        self.assertEqual(self.calls(), [])
        self.assertIs(self.read("preflight.json")["git_dirty"], True)

    def test_pass_preflight_format_rc2(self) -> None:
        broken = self.work / "thresholds.json"
        broken.write_text('{"schema": "port-metrics-thresholds/1"}', encoding="utf-8")
        rc, _, err = self.run_pass(self.plan(thresholds=str(broken)))
        self.assertEqual(rc, 2)
        self.assertIn("preflight 형식 오류", err)
        self.assertEqual(self.calls(), [])

    def test_pass_survives_adb_disconnect(self) -> None:
        self.offline = {"after_contains": "pm_detach.sh launch", "calls": 5}
        rc, _, err = self.run_pass(self.plan(ticks=8))
        self.assertEqual(rc, 0, err)
        calls = self.calls()
        launch = self.shell_calls("pm_detach.sh launch")[0]["n"]
        lost = [call["n"] for call in calls if call["offline"]]
        self.assertEqual(lost, [launch + n for n in range(1, 6)])
        self.assertEqual(self.rc_file("a"), "0\n")
        self.assertFalse((self.out / "p1" / "harness-errors.jsonl").exists())
        # 대상은 끊김과 무관하게 한 번 끝까지 실행(받은 신호 0건)
        self.assertEqual([row[0] for row in self.target_log()], ["start", "end"])

    def test_pass_reboot_detected_rc5(self) -> None:
        self.intercept["random/boot_id"] = ["boot-1\n", "boot-2\n"]
        rc, _, _ = self.run_pass(self.plan(ticks=4))
        self.assertEqual(rc, 5)
        end = self.read("end.json")
        self.assertEqual((end["boot_id_start"], end["boot_id_end"]), ("boot-1", "boot-2"))
        self.assertEqual(end["end_reason"], "reboot")
        self.assertEqual(len(self.shell_calls("status --dir")), 0)

    def test_pass_exit_file_missing_rc5_with_error_log(self) -> None:
        self.intercept["status --dir"] = "pm-status gone\n"
        rc, _, _ = self.run_pass(self.plan(ticks=40))
        self.assertEqual(rc, 5)
        self.assertEqual(len(self.shell_calls("status --dir")), 2)
        self.assertFalse((self.out / "p1" / "exit" / "a.rc").exists())
        errors = (self.out / "p1" / "harness-errors.jsonl").read_text(encoding="utf-8")
        self.assertEqual(len(errors.splitlines()), 1)
        self.assertIn("감독 셸 소멸", json.loads(errors)["error"])

    def test_pass_busy_previous_target_alive_rc4(self) -> None:
        # 앞 패스: 감독 소멸로 오인해 rc 5 로 끝났지만 측정 대상은 단말에서 아직 도는 중
        self.intercept["status --dir"] = "pm-status gone\n"
        rc, _, _ = self.run_pass(self.plan(ticks=40))
        self.assertEqual(rc, 5)
        del self.intercept["status --dir"]
        rc, _, err = self.run_pass(self.plan(run_id="p2"))
        self.assertEqual(rc, 4)
        self.assertIn("앞 패스가 아직 도는 중", err)
        self.assertIn(self.read("start.json")["device_pass_dir"], err)
        self.assertEqual(self.launches(), 1)
        self.assertFalse((self.out / "p2" / "start.json").exists())
        # 앞 패스가 끝난 뒤에는 정상 시작
        self.assertTrue(kit.wait_for(lambda: not kit.processes_under(self.device)))
        rc, _, err = self.run_pass(self.plan(run_id="p2"))
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.launches(), 2)

    def test_pass_push_sha_mismatch_rc2(self) -> None:
        self.intercept["sha256sum"] = "0" * 64 + "  x\n"
        rc, _, err = self.run_pass(self.plan())
        self.assertEqual(rc, 2)
        self.assertIn("sha256 불일치", err)
        self.assertEqual(self.launches(), 0)
        self.assertFalse((self.out / "p1" / "start.json").exists())

    def test_pass_one_process_multi_input(self) -> None:
        inputs = "".join(f"call_{n:04d}\t/data/calls/{n:04d}.wav\n" for n in range(5000))
        command = ["sh", str(kit.TARGET), str(self.log), "1", "1", "", "{input_list}"]
        plan = self.plan(inputs, command=command, inputs_mode="one_process", required_outputs=[])
        rc, _, err = self.run_pass(plan)
        self.assertEqual(rc, 0, err)
        self.assertLessEqual(max(c["max_arg_bytes"] for c in self.calls()), 1024)
        self.assertEqual([row[0] for row in self.target_log()], ["start", "end"])
        self.assertEqual(self.rc_file("_process"), "1\n")
        jobs = (self.out / "p1" / "push" / "jobs.txt").read_text(encoding="utf-8")
        self.assertEqual(len(jobs.splitlines()), 1)
        self.assertIn("/inputs.list", jobs)
        item = facts.from_pass_dir(self.out / "p1")
        self.assertEqual((len(item.inputs), item.process_exit_code), (5000, 1))
        self.assertFalse(item.outputs_checked)
        self.assertEqual(len(reasons.classify_inputs(item).failed), 5000)

    def test_pass_per_input_rc_files(self) -> None:
        rc, _, err = self.run_pass(self.plan("a\t0\nb\t1\nc\t0\n"))
        self.assertEqual(rc, 0)
        self.assertNotIn("기본값과 다름", err)
        self.assertEqual([self.rc_file(i) for i in "abc"], ["0\n", "1\n", "0\n"])
        self.assertEqual([row[0] for row in self.target_log()], ["start", "end"] * 3)
        # 기본과 다른 열 정지 값: 경고 1줄 + pass.json 에 그대로
        thermal = self.plan()["thermal"] | {"pause_c": 50, "pause_max_sec": 60}
        rc, _, err = self.run_pass(self.plan(run_id="p2", thermal=thermal))
        self.assertEqual(rc, 0)
        warnings = [line for line in err.splitlines() if "기본값과 다름" in line]
        self.assertEqual(len(warnings), 1)
        self.assertIn("pause_c 50(기본 45)", warnings[0])
        self.assertIn("pause_max_sec 60(기본 1800)", warnings[0])
        self.assertEqual(self.read("pass.json", "p2")["thermal"]["pause_c"], 50)

    def test_remote_arg_over_limit_refused(self) -> None:
        rc, _, err = self.run_pass(self.plan(device_dir="/" + "d" * (40 * 1024)))
        self.assertEqual(rc, 2)
        self.assertIn("32768", err)
        self.assertEqual(self.calls(), [])
        adb = pm_run.Adb(str(self.adb), None)
        with self.assertRaises(pm_run.FormatError):
            adb.shell("echo " + "x" * (40 * 1024))
        self.assertEqual(self.calls(), [])

    def test_adb_stdin_is_devnull(self) -> None:
        source = (kit.DETACH.parent.parent / "pm_run.py").read_text(encoding="utf-8")
        self.assertNotIn("shell=True", source)
        self.assertNotIn("os.system", source)
        self.assertEqual(source.count("subprocess.run("), source.count("stdin=subprocess.DEVNULL"))
        self.assertEqual(source.count("subprocess.run("), source.count("timeout="))
        self.run_pass(self.plan(run_id="dry"), "--dry-run")
        pending = self.work / "stdin.txt"
        pending.write_text("남은 줄 1\n남은 줄 2\n", encoding="utf-8")
        args = [sys.executable, str(kit.DETACH.parent.parent / "pm_run.py"), "pass"]
        args += ["--plan", str(self.work / "dry.json"), "--out", str(self.out)]
        args += ["--adb", str(self.adb)]
        with pending.open("rb") as handle:
            env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1"}
            done = subprocess.run(
                args, stdin=handle, capture_output=True, timeout=60, check=False, env=env
            )
            self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8"))
            # 가짜 adb 는 stdin 을 끝까지 읽음 — 실행기가 /dev/null 을 주므로 남은 줄이 그대로
            self.assertEqual(os.lseek(handle.fileno(), 0, os.SEEK_CUR), 0)
        calls = self.calls()
        self.assertGreater(len(calls), 15)
        self.assertEqual({call["stdin_bytes"] for call in calls}, {0})

    def test_dry_run_makes_no_adb_calls(self) -> None:
        rc, out, _ = self.run_pass(self.plan("a\t0\nb\t0\n"), "--dry-run")
        self.assertEqual(rc, 0)
        summary: Obj = json.loads(out)
        self.assertEqual((summary["inputs"], summary["jobs"]), (2, 2))
        self.assertIn("pm_detach.sh launch --dir", summary["launch"])
        self.assertTrue(summary["device_pass_dir"].endswith("/p1-ATTEMPT"))
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.out.exists())

    def test_plan_missing_key_rc2(self) -> None:
        for key in ("run_id", "thermal", "required_outputs", "collect_max_sec", "command"):
            plan = self.plan()
            del plan[key]
            rc, _, err = self.run_pass(plan)
            self.assertEqual(rc, 2, key)
            self.assertIn(key, err)
        self.assertEqual(self.calls(), [])

    def test_plan_unknown_inputs_mode_rc2(self) -> None:
        rc, _, err = self.run_pass(self.plan(inputs_mode="batch"))
        self.assertEqual(rc, 2)
        self.assertIn("inputs_mode", err)

    def test_plan_bad_thermal_source_rc2(self) -> None:
        sources: tuple[Any, ...] = (
            {"mode": "sysfs"},
            {"mode": "file", "path": "relative/temp", "scale": 1},
            {"mode": "file", "path": "/sys/temp", "scale": 0.5},
            None,
        )
        for source in sources:
            rc, _, err = self.run_pass(self.plan(thermal={"source": source}))
            self.assertEqual(rc, 2, source)
            self.assertIn("thermal.source", err)
        self.assertEqual(self.calls(), [])

    def test_facts_from_runner_output_roundtrip(self) -> None:
        def derive(run_id: str) -> reasons.Derivation:
            return reasons.derive(facts.from_pass_dir(self.out / run_id), self.validity)

        # 조건 0: 코드 없음(R1 없음)
        rc, _, err = self.run_pass(self.plan("a\t0\nb\t0\n", run_id="clean"))
        self.assertEqual(rc, 0, err)
        self.assertEqual(derive("clean"), reasons.Derivation(None, (), ()))
        # 측정 대상 실패: target_fail(실행기 rc 0)
        rc, _, _ = self.run_pass(self.plan("a\t0\nb\t3\n", run_id="failed"))
        self.assertEqual((rc, derive("failed").code), (0, "target_fail"))
        # 회차 중 온도 판독 실패: 열 기록 불완전 → R3
        missing = self.work / "no_such_temp"
        self.intercept[f"cat {missing}"] = "30\n"
        source = {"mode": "file", "path": str(missing), "scale": 1}
        plan = self.plan(run_id="gap", ticks=4, thermal={"period_sec": 0.05, "source": source})
        rc, _, _ = self.run_pass(plan)
        self.assertEqual((rc, derive("gap").code), (0, "R3"))
        # 종료 코드 미회수(thermal.jsonl 은 회수) + 하네스 오류 기록 → R5
        self.intercept["status --dir"] = "pm-status gone\n"
        rc, _, _ = self.run_pass(self.plan(run_id="lost", ticks=40))
        self.assertEqual((rc, derive("lost").code), (5, "R5"))


if __name__ == "__main__":
    unittest.main()
