"""claude_files 모듈 시험(F1~F6) — 세션 파일·jsonl 판독."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from session_coordinator import claude_files


def user_text(content: str) -> str:
    return json.dumps({"type": "user", "message": {"role": "user", "content": content}})


def assistant(text: str, ts: str = "2026-12-02T00:40:00.000Z") -> str:
    msg = {"role": "assistant", "content": [{"type": "text", "text": text}]}
    return json.dumps({"type": "assistant", "timestamp": ts, "message": msg})


EFFORT = (
    "<command-message>effort</command-message>\n<command-name>/effort</command-name>\n"
    "<command-args>{}</command-args>"
)


class SummarizeJsonlTest(unittest.TestCase):
    def test_f1_last_assistant_text_and_local_time(self) -> None:
        lines = [assistant("첫 응답", "2026-12-02T00:10:00Z"), assistant("둘째\n응답")]
        s = claude_files.summarize_jsonl(lines)
        self.assertEqual(s.last_text, "둘째 응답")
        expected = datetime(2026, 12, 2, 0, 40, tzinfo=timezone.utc).astimezone()
        self.assertEqual(s.last_time, expected)

    def test_f2_effort_is_last_command_args(self) -> None:
        lines = [user_text(EFFORT.format("high")), user_text(EFFORT.format("ultracode"))]
        self.assertEqual(claude_files.summarize_jsonl(lines).effort, "ultracode")

    def test_f3_effort_words_in_text_are_not_commands(self) -> None:
        lines = [
            user_text("기억: WeSpeaker-cpp = /effort ultracode 로 재개"),
            assistant("2단계는 /effort ultracode 입니다"),
        ]
        self.assertIsNone(claude_files.summarize_jsonl(lines).effort)

    def test_f4_malformed_and_tool_only_lines_skipped(self) -> None:
        tool_only = json.dumps(
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash"}]}}
        )
        lines = [assistant("정상"), "{깨진 줄", "", tool_only]
        s = claude_files.summarize_jsonl(lines)
        self.assertEqual(s.last_text, "정상")


class PathsTest(unittest.TestCase):
    def test_f5_project_dir_name(self) -> None:
        self.assertEqual(
            claude_files.project_dir_name("/workspace/work/research2/SoundAI.Lite"),
            "-workspace-work-research2-SoundAI-Lite",
        )

    def test_f6_read_session_file_missing_or_broken_is_none(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.assertIsNone(claude_files.read_session_file(123, home=home))
            sessions = home / ".claude" / "sessions"
            sessions.mkdir(parents=True)
            (sessions / "124.json").write_text("{깨짐", encoding="utf-8")
            self.assertIsNone(claude_files.read_session_file(124, home=home))
            info = {"pid": 125, "sessionId": "abc", "cwd": "/w", "status": "idle"}
            (sessions / "125.json").write_text(json.dumps(info), encoding="utf-8")
            got = claude_files.read_session_file(125, home=home)
            self.assertIsNotNone(got)
            assert got is not None
            self.assertEqual((got.session_id, got.cwd, got.status), ("abc", "/w", "idle"))
            self.assertEqual(
                claude_files.session_jsonl_path(got, home=home),
                home / ".claude" / "projects" / "-w" / "abc.jsonl",
            )


if __name__ == "__main__":
    unittest.main()
