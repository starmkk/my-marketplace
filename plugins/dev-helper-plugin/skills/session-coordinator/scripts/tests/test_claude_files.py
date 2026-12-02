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


def compact(ts: str, trigger: str) -> str:
    meta = {"trigger": trigger, "preTokens": 300000, "postTokens": 24000}
    return json.dumps(
        {"type": "system", "subtype": "compact_boundary", "timestamp": ts, "compactMetadata": meta}
    )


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

    def test_f7_last_compact_boundary_time_and_trigger(self) -> None:
        lines = [
            compact("2026-12-01T20:32:15Z", "auto"),
            assistant("압축 뒤 응답"),
            compact("2026-12-02T00:57:31Z", "manual"),
        ]
        s = claude_files.summarize_jsonl(lines)
        expected = datetime(2026, 12, 2, 0, 57, 31, tzinfo=timezone.utc).astimezone()
        self.assertEqual((s.last_compact, s.compact_trigger), (expected, "manual"))

    def test_f8_local_command_without_compact_has_no_compact(self) -> None:
        reload = user_text("<command-name>/reload-plugins</command-name>")
        s = claude_files.summarize_jsonl([assistant("응답"), reload])
        self.assertIsNone(s.last_compact)
        self.assertIsNone(s.compact_trigger)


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
