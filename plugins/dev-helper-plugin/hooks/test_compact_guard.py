"""compact_guard.py 시험 — 전사 줄은 Claude Code 2.1.355 실제 줄의 모양에서 값만 바꾼 것."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from typing import Any

import compact_guard as cg

HOOK = Path(__file__).resolve().parent / "compact_guard.py"
HOOKS_JSON = Path(__file__).resolve().parent / "hooks.json"
SECTION_TITLE = "## 압축 뒤 다시 확인할 것"
COORDINATOR = "demo-main-web"


def envelope(cwd: str, **fields: Any) -> dict[str, Any]:
    return {
        "parentUuid": "00000000-0000-0000-0000-000000000001",
        "isSidechain": False,
        "uuid": "00000000-0000-0000-0000-000000000002",
        "timestamp": "2026-01-01T00:00:00.000Z",
        "userType": "external",
        "entrypoint": "cli",
        "cwd": cwd,
        "sessionId": "00000000-0000-0000-0000-000000000003",
        "version": "2.1.355",
        "gitBranch": "main",
        **fields,
    }


class CompactGuardTest(unittest.TestCase):
    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = os.path.realpath(holder.name)
        self.handoffs = os.path.join(self.root, "docs", "handoffs")
        os.makedirs(self.handoffs)
        self.transcript = os.path.join(self.root, "session.jsonl")

    # --- fixture ---

    def make_file(self, name: str, text: str = "본문\n") -> str:
        path = os.path.join(self.handoffs, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        Path(path).write_text(text, encoding="utf-8")
        return path

    def make_state(self, text: str = f"조율 세션: {COORDINATOR}\n\n- 보류: X 카나리\n") -> str:
        return self.make_file("demo/coordination-state.md", text)

    def tool(self, name: str, path: str, **fields: Any) -> dict[str, Any]:
        """모델이 직접 부른 파일 도구 줄."""
        block = {"type": "tool_use", "id": "toolu_01", "name": name, "input": {"file_path": path}}
        message = {"role": "assistant", "type": "message", "content": [block]}
        return envelope(self.root, type="assistant", message=message, **fields)

    def virtual_tool(self, name: str, path: str) -> dict[str, Any]:
        """REPL 이 부른 파일 도구 줄 — isVirtual 은 줄 머리에 붙음."""
        record = self.tool(name, path, isVirtual=True, isApiErrorMessage=False)
        record["message"]["model"] = "<synthetic>"
        record["message"]["content"][0]["id"] = "repl_00000000-0000-0000-0000-000000000004"
        return record

    def user(self, content: Any, **fields: Any) -> dict[str, Any]:
        message = {"role": "user", "content": content}
        return envelope(self.root, type="user", message=message, **fields)

    def human(self, text: str) -> dict[str, Any]:
        return self.user([{"type": "text", "text": text}], origin={"kind": "human"})

    def write_transcript(self, *records: dict[str, Any]) -> None:
        lines = [json.dumps(record, ensure_ascii=False) for record in records]
        Path(self.transcript).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def scan(self, *records: dict[str, Any]) -> cg.SessionFiles:
        self.write_transcript(*records)
        return cg.scan_transcript(self.transcript)

    def restart(self, title: str | None = None) -> str:
        """지금 전사로 SessionStart(compact) 를 돌려 안내 본문을 꺼냄."""
        data = {
            "hook_event_name": "SessionStart",
            "source": "compact",
            "transcript_path": self.transcript,
        }
        if title is not None:
            data["session_title"] = title
        output = json.loads(cg.run(json.dumps(data)))
        return str(output["hookSpecificOutput"]["additionalContext"])

    # --- 경로 꼴 ---

    def test_path_shapes(self) -> None:
        for path in (
            "/w/docs/handoffs/2026-01-01-a-handoff.md",
            "/w/docs/superpowers/handoffs/a-handoff.md",
            unicodedata.normalize("NFD", "/w/docs/handoffs/한글-handoff.md"),
        ):
            self.assertTrue(cg.is_handoff_path(path), path)
        for path in (
            "docs/handoffs/a-handoff.md",
            "/w/docs/handoffs/._a-handoff.md",
            "/w/docs/handoffs/a-handoff/part-handoff.md",
            "/w/docs/handoffs/README.md",
            "/w/docs/handoffs/a-handoff.md.bak",
            "/w/notes/a-handoff.md",
        ):
            self.assertFalse(cg.is_handoff_path(path), path)
        self.assertTrue(cg.is_state_path("/w/x/coordination-state.md"))
        for path in (
            "coordination-state.md",
            "/w/x/._coordination-state.md",
            "/w/x/my-coordination-state.md",
            "/w/coordination-state.md/other.md",
        ):
            self.assertFalse(cg.is_state_path(path), path)

    # --- 전사 훑기 ---

    def test_scan_last_write_is_own_handoff(self) -> None:
        a, b = self.make_file("a-handoff.md"), self.make_file("b-handoff.md")
        files = self.scan(
            self.tool("Write", a),
            self.tool("Edit", b),
            self.tool("Read", a),
            self.tool("Edit", os.path.join(self.root, "src.py")),
        )
        self.assertEqual(files.own_handoff, b)

    def test_scan_first_read_is_entry_handoff(self) -> None:
        a, b = self.make_file("a-handoff.md"), self.make_file("b-handoff.md")
        files = self.scan(self.tool("Read", a), self.tool("Read", b))
        self.assertEqual(files, cg.SessionFiles(None, a, None))

    def test_scan_ignores_sidechain_and_other_tools(self) -> None:
        a, state = self.make_file("a-handoff.md"), self.make_state()
        bash = self.tool("Bash", a)
        bash["message"]["content"][0]["input"] = {"command": f"cat {a} {state}"}
        files = self.scan(
            bash,
            self.tool("Write", a, isSidechain=True),
            self.tool("Read", state, isSidechain=True),
        )
        self.assertEqual(files, cg.SessionFiles(None, None, None))

    def test_scan_state_file_any_touch(self) -> None:
        state = self.make_state()
        for name in ("Read", "Write", "Edit"):
            with self.subTest(name):
                self.assertEqual(self.scan(self.tool(name, state)).state_file, state)

    def test_scan_tolerates_broken_or_missing(self) -> None:
        a = self.make_file("a-handoff.md")
        good = json.dumps(self.tool("Read", a)).encode()
        broken = [
            b'{"type":"assistant","x":"a-handoff.md"',
            b'{"type":"assistant","x":"\xff\xfe a-handoff.md"}',
            b'["a-handoff.md"]',
            b'{"type":"assistant","message":"a-handoff.md"}',
            b'{"type":"assistant","message":{"content":[null,{"type":"tool_use","name":"Read",'
            b'"input":{"file_path":["a-handoff.md"]}}]}}',
            b'{"type":"user","origin":"human","message":{"content":"a-handoff.md"}}',
        ]
        Path(self.transcript).write_bytes(b"\n".join([*broken, good]))
        self.assertEqual(cg.scan_transcript(self.transcript).entry_handoff, a)
        empty = cg.SessionFiles(None, None, None)
        self.assertEqual(cg.scan_transcript(os.path.join(self.root, "none.jsonl")), empty)
        self.assertEqual(cg.scan_transcript(self.root), empty)

    def test_scan_counts_virtual_tools(self) -> None:
        a, b, state = (
            self.make_file("a-handoff.md"),
            self.make_file("b-handoff.md"),
            self.make_state(),
        )
        files = self.scan(
            self.virtual_tool("Read", a),
            self.virtual_tool("Write", b),
            self.virtual_tool("Read", state),
        )
        self.assertEqual(files, cg.SessionFiles(b, a, state))

    def test_scan_entry_from_human_input_only(self) -> None:
        a, b = self.make_file("a-handoff.md"), self.make_file("b-handoff.md")
        noise = [
            self.user([{"type": "text", "text": f"스킬 본문 {a}"}], isMeta=True),
            self.user(f"압축 요약 {a}", isCompactSummary=True),
            self.user(f"알림 {a}", origin={"kind": "task-notification"}),
            self.user([{"type": "tool_result", "tool_use_id": "t", "content": f"결과 {a}"}]),
        ]
        self.assertIsNone(self.scan(*noise).entry_handoff)
        # 사람 입력이 있으면 앞선 Read 보다 우선함
        files = self.scan(
            *noise, self.tool("Read", a), self.human(f"먼저 읽어라:\n- {b}\n그리고 {a}")
        )
        self.assertEqual(files.entry_handoff, b)

    def test_scan_entry_from_queued_human_input(self) -> None:
        a, b = self.make_file("a-handoff.md"), self.make_file("b-handoff.md")

        def queued(prompt: Any, kind: str) -> dict[str, Any]:
            attachment = {"type": "queued_command", "prompt": prompt, "origin": {"kind": kind}}
            return envelope(self.root, type="attachment", attachment=attachment)

        files = self.scan(
            queued(f"알림 {a}", "task-notification"),
            queued([{"type": "text", "text": f"{b} 를 읽어"}], "human"),
        )
        self.assertEqual(files.entry_handoff, b)

    def test_scan_resolves_relative_path_by_line_cwd(self) -> None:
        a = self.make_file("a-handoff.md")
        for text in ("docs/handoffs/a-handoff.md 읽어", "@docs/handoffs/a-handoff.md"):
            with self.subTest(text):
                self.assertEqual(self.scan(self.human(text)).entry_handoff, a)
        files = self.scan(self.tool("Edit", "docs/handoffs/a-handoff.md"))
        self.assertEqual(files.own_handoff, a)

    def test_scan_missing_human_entry_falls_back_to_read(self) -> None:
        read = self.make_file("2026-01-02-real-handoff.md")
        human = self.user(
            "docs/gone/docs/handoffs/gone-handoff.md 를 읽어", origin={"kind": "human"}
        )
        self.write_transcript(human, self.tool("Read", read))
        self.assertEqual(cg.scan_transcript(self.transcript).entry_handoff, read)

    def test_scan_strips_trailing_particle_and_punctuation(self) -> None:
        a = self.make_file("a-handoff.md")
        for text in (
            f"{a}를 읽어",
            f"「{a}」을 읽어",
            f"`{a}`.",
            f"({a}), 다음",
            f"경로:{a}.",
            f"**{a}**",
        ):
            with self.subTest(text):
                self.assertEqual(self.scan(self.human(text)).entry_handoff, a)
        self.assertIsNone(self.scan(self.human(f"{a}.bak 과 {a}x")).entry_handoff)

    # --- 요약 지시 ---

    def test_precompact_has_section_title_and_paths(self) -> None:
        a, b, state = (
            self.make_file("a-handoff.md"),
            self.make_file("b-handoff.md"),
            self.make_state(),
        )
        text = cg.build_precompact(cg.SessionFiles(b, a, state), in_subagent=False)
        self.assertTrue(text.startswith("[compact-guard] 요약 지시\n"))
        self.assertIn(SECTION_TITLE, text)
        for mark in ("①", "②", "③", "④", "⑤", "⑥", "⑦", a, b, state, "없음"):
            self.assertIn(mark, text)
        self.assertLessEqual(len(text), 3000)

    def test_precompact_subagent_static(self) -> None:
        a = self.make_file("a-handoff.md")
        self.write_transcript(self.tool("Write", a))
        data = {"hook_event_name": "PreCompact", "transcript_path": self.transcript}
        self.assertIn(a, cg.run(json.dumps(data)))
        text = cg.run(json.dumps({**data, "agent_id": "agent-1"}))
        self.assertIn(SECTION_TITLE, text)
        self.assertNotIn(self.root, text)

    # --- 압축 직후 안내 ---

    def test_restart_worker_lists_handoff(self) -> None:
        a, b = self.make_file("a-handoff.md"), self.make_file("b-handoff.md")
        self.write_transcript(self.tool("Read", a), self.tool("Write", b))
        lines = self.restart("demo-worker").splitlines()
        self.assertEqual(lines[0], "[compact-guard] 압축 직후 안내")
        self.assertTrue(lines[1].startswith("판정: 작업 · 근거: "), lines[1])
        self.assertTrue(any(b in line and "이 세션이" in line for line in lines))
        self.assertTrue(any(a in line and "이 세션의 것인지 먼저 확인" in line for line in lines))
        self.assertNotIn("coordination-state.md", "\n".join(lines))

    def test_restart_coordinator_embeds_state(self) -> None:
        state = self.make_state()
        os.utime(state, (1767225600, 1767225600))
        self.write_transcript(self.tool("Read", state))
        text = self.restart(COORDINATOR)
        self.assertTrue(text.splitlines()[1].startswith("판정: 조율 · 근거: "))
        self.assertIn(state, text)
        self.assertIn("- 보류: X 카나리", text)
        self.assertIn(cg.format_mtime(1767225600), text)
        self.assertIn("다르면 파일부터 고침", text)
        self.assertNotIn("이 세션이 조율 세션일 때만", text)

    def test_restart_state_truncated_marked(self) -> None:
        state = self.make_state(f"조율 세션: {COORDINATOR}\n" + "가" * 9000 + "끝표시")
        own = self.make_file("가" * 60 + "-handoff.md")
        self.write_transcript(self.tool("Edit", own), self.tool("Edit", state))
        read = cg.read_state(state, 6000)
        assert read is not None
        self.assertEqual((len(read.text), read.truncated), (6000, True))
        text = self.restart(COORDINATOR)
        self.assertIn("잘림", text)
        self.assertIn("파일을 읽을 것", text)
        self.assertNotIn("끝표시", text)
        self.assertLessEqual(len(text), 8000)

    def test_restart_general_is_short(self) -> None:
        self.write_transcript(self.human("안녕"))
        text = self.restart()
        self.assertTrue(text.splitlines()[1].startswith("판정: 일반 · 근거: "))
        self.assertIn("조율 세션인데", text)
        self.assertNotIn("/", text.replace("/clear", ""))
        self.assertLessEqual(len(text.splitlines()), 6)

    def test_restart_skips_missing_files(self) -> None:
        gone = os.path.join(self.handoffs, "gone-handoff.md")
        entry = self.make_file("a-handoff.md")
        files = cg.SessionFiles(gone, entry, None)
        for text in (cg.build_restart(files, None, None), cg.build_precompact(files, False)):
            self.assertNotIn(gone, text)
            self.assertIn(entry, text)
        self.assertIn("판정: 일반", cg.build_restart(cg.SessionFiles(gone, None, None), None, None))

    def test_restart_other_session_state_not_embedded(self) -> None:
        a, state = self.make_file("a-handoff.md"), self.make_state()
        self.write_transcript(self.tool("Read", state))
        text = self.restart("demo-worker")
        self.assertIn("판정: 일반", text)
        self.write_transcript(self.tool("Read", state), self.tool("Edit", a))
        text = self.restart("demo-worker")
        self.assertIn("판정: 작업", text)
        self.assertIn(COORDINATOR, text.splitlines()[1])
        self.assertNotIn("카나리", text)
        self.assertNotIn("파일부터 고침", text)

    def test_restart_unknown_name_is_conditional(self) -> None:
        condition = "이 세션이 조율 세션일 때만 따름, 아니면 이 파일을 고치지 말 것"
        self.write_transcript(self.tool("Read", self.make_state()))
        text = self.restart(None)
        self.assertIn(condition, text)
        self.assertTrue(text.splitlines()[1].startswith("판정: 미확인 · 근거: "))
        self.assertIn("카나리", text)
        self.make_state("# 머리에 이름 줄 없음\n- 보류: X 카나리\n")
        text = self.restart(COORDINATOR)
        self.assertIn(condition, text)
        self.assertTrue(text.splitlines()[1].startswith("판정: 미확인 · 근거: "))
        self.assertIn("카나리", text)

    def test_restart_reports_vanished_state(self) -> None:
        state = os.path.join(self.handoffs, "demo", "coordination-state.md")
        self.write_transcript(self.tool("Read", state))
        text = self.restart(COORDINATOR)
        self.assertIn(f"상태 파일 없음: {state}", text)
        self.assertIn("판정: 일반", text)

    # --- 입출력 ---

    def test_run_sessionstart_compact_emits_single_json(self) -> None:
        data = {"hook_event_name": "SessionStart", "source": "compact"}
        output = json.loads(cg.run(json.dumps(data)))
        self.assertEqual(list(output), ["hookSpecificOutput"])
        self.assertEqual(output["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("판정: 일반", output["hookSpecificOutput"]["additionalContext"])

    def test_run_silent_cases(self) -> None:
        for text in (
            "",
            "{broken",
            "[]",
            "{}",
            '{"hook_event_name": "SessionStart", "source": "startup"}',
            '{"hook_event_name": "SessionStart"}',
            '{"hook_event_name": "Stop", "source": "compact"}',
            "[" * 100000,
        ):
            with self.subTest(text[:60]):
                self.assertEqual(cg.run(text), "")

    def test_cli_always_exit0(self) -> None:
        self.write_transcript(self.tool("Read", self.make_file("한글-handoff.md")))
        base = {"transcript_path": self.transcript}
        cases = [
            (json.dumps({**base, "hook_event_name": "PreCompact"}).encode(), "요약 지시"),
            (
                json.dumps(
                    {**base, "hook_event_name": "SessionStart", "source": "compact"}
                ).encode(),
                "hookSpecificOutput",
            ),
            (b"\xff\xfe{broken", ""),
        ]
        for payload, expected in cases:
            with self.subTest(expected):
                done = subprocess.run(
                    [sys.executable, "-I", str(HOOK)],
                    input=payload,
                    capture_output=True,
                    env={"PATH": os.environ["PATH"], "LC_ALL": "C"},
                    check=False,
                )
                self.assertEqual((done.returncode, done.stderr), (0, b""))
                self.assertIn(expected, done.stdout.decode("utf-8"))
                self.assertEqual(bool(done.stdout), bool(expected))

    def test_hooks_json_wiring(self) -> None:
        hooks = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))["hooks"]
        # 스크립트가 없으면 python 이 2 로 끝나 PreCompact 가 압축을 막음 → '|| true' 로 0 을 보장
        command = 'python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/compact_guard.py" || true'
        missing_root = {**os.environ, "CLAUDE_PLUGIN_ROOT": "/nonexistent"}
        done = subprocess.run(["sh", "-c", command], env=missing_root, capture_output=True)
        self.assertEqual((done.returncode, done.stdout), (0, b""))
        guard = [{"type": "command", "command": command, "timeout": 10}]
        self.assertEqual(hooks["PreCompact"], [{"hooks": guard}])
        alert, compact = hooks["SessionStart"]
        self.assertNotIn("matcher", alert)
        self.assertIn("insights_alert.py", alert["hooks"][0]["command"])
        self.assertEqual(compact, {"matcher": "compact", "hooks": guard})


if __name__ == "__main__":
    unittest.main()
