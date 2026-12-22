"""claude_files 모듈 시험(F1~F15) — 세션 파일·jsonl 판독·유휴 압축 표시."""

from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from session_coordinator import claude_files


def user_text(content: str) -> str:
    return json.dumps({"type": "user", "message": {"role": "user", "content": content}})


def assistant(text: str, ts: str = "2026-12-02T00:40:00.000Z") -> str:
    msg = {"role": "assistant", "content": [{"type": "text", "text": text}]}
    return json.dumps({"type": "assistant", "timestamp": ts, "message": msg})


def compact(ts: str, trigger: str, post_tokens: int | None = 24000) -> str:
    meta: dict[str, object] = {"trigger": trigger, "preTokens": 300000}
    if post_tokens is not None:
        meta["postTokens"] = post_tokens
    return json.dumps(
        {"type": "system", "subtype": "compact_boundary", "timestamp": ts, "compactMetadata": meta}
    )


def usage_rec(ts: str, tokens: tuple[int, int, int, int], **extra: object) -> str:
    """assistant 기록 — tokens = (input, cache_creation, cache_read, output)."""
    keys = (
        "input_tokens",
        "cache_creation_input_tokens",
        "cache_read_input_tokens",
        "output_tokens",
    )
    msg = {
        "role": "assistant",
        "model": extra.pop("model", "claude-opus-5-5"),
        "content": [{"type": "text", "text": "응답"}],
        "usage": dict(zip(keys, tokens)),
    }
    return json.dumps({"type": "assistant", "timestamp": ts, "message": msg, **extra})


def local(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc).astimezone()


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


class ContextTokensTest(unittest.TestCase):
    def test_f9_context_is_last_real_usage_four_key_sum(self) -> None:
        lines = [
            usage_rec("2026-12-05T06:00:00Z", (2, 500, 200000, 1200)),
            usage_rec("2026-12-05T06:01:00Z", (0, 0, 0, 0), model="<synthetic>"),
            usage_rec("2026-12-05T06:02:00Z", (5, 0, 900000, 10), isSidechain=True),
        ]
        s = claude_files.summarize_jsonl(lines)
        self.assertEqual(s.context_tokens, 201702)
        self.assertEqual(s.context_time, local(2026, 12, 5, 6, 0))

    def test_f10_compact_resets_context_to_post_tokens_or_unknown(self) -> None:
        before = usage_rec("2026-12-05T06:00:00Z", (2, 0, 300000, 100))
        s = claude_files.summarize_jsonl([before, compact("2026-12-05T06:54:00Z", "auto")])
        self.assertEqual((s.context_tokens, s.context_time), (24000, local(2026, 12, 5, 6, 54)))
        no_post = compact("2026-12-05T06:54:00Z", "auto", post_tokens=None)
        s = claude_files.summarize_jsonl([before, no_post])
        self.assertEqual((s.context_tokens, s.context_time), (None, local(2026, 12, 5, 6, 54)))


class ActualModelTest(unittest.TestCase):
    def test_f13_last_real_response_model_and_effort(self) -> None:
        tokens, opus = (2, 0, 100, 5), "claude-opus-5-6"
        lines = [
            usage_rec("2026-12-22T06:00:00Z", tokens, effort="xhigh"),
            usage_rec("2026-12-22T06:01:00Z", tokens, model=opus, effort="medium"),
            usage_rec("2026-12-22T06:02:00Z", (0, 0, 0, 0), model="<synthetic>", effort="high"),
            usage_rec("2026-12-22T06:03:00Z", tokens, effort="low", isSidechain=True),
        ]
        s = claude_files.summarize_jsonl(lines)
        self.assertEqual((s.model, s.actual_effort), (opus, "medium"))

    def test_f14_old_record_without_effort_is_none(self) -> None:
        s = claude_files.summarize_jsonl([usage_rec("2026-12-22T06:00:00Z", (2, 0, 100, 5))])
        self.assertEqual((s.model, s.actual_effort), ("claude-opus-5-5", None))

    def test_f15_effort_note_keeps_single_token_contract(self) -> None:
        base = claude_files.JsonlSummary(last_text="", last_time=None, effort=None)
        real = replace(base, model="claude-opus-5-5", actual_effort="xhigh")
        cases = (
            (None, "?"),
            (base, "기본"),
            (replace(base, effort="high"), "high"),
            (real, "claude-opus-5-5/xhigh"),
            (replace(real, effort="ultracode on"), "claude-opus-5-5/xhigh·명령:ultracode on"),
            (replace(real, actual_effort=None), "claude-opus-5-5/?"),
        )
        for summary, expected in cases:
            with self.subTest(expected=expected):
                note = claude_files.effort_note(summary)
                self.assertEqual(note, expected)
                # snapshot 줄을 읽는 외부 스크립트의 effort 칸 형식
                self.assertRegex(note, r"^\S+(?: on| off)?$")


class IdleCompactNoteTest(unittest.TestCase):
    T0 = datetime(2026, 12, 5, 6, 0, tzinfo=timezone.utc)
    BASE = claude_files.JsonlSummary(
        last_text="", last_time=None, effort=None, context_tokens=200000, context_time=T0
    )

    def test_f11_mark_at_threshold_and_floor_below(self) -> None:
        later = self.T0 + timedelta(minutes=12, seconds=59)
        self.assertEqual(
            claude_files.idle_compact_note(self.BASE, later, 200000),
            " 문맥=200k 유휴=12분 ▲유휴압축",
        )
        below = replace(self.BASE, context_tokens=199999)
        self.assertEqual(
            claude_files.idle_compact_note(below, later, 200000), " 문맥=199k 유휴=12분"
        )

    def test_f12_unknown_values_and_clock_skew(self) -> None:
        empty = claude_files.JsonlSummary(last_text="", last_time=None, effort=None)
        self.assertEqual(claude_files.idle_compact_note(empty, self.T0, 200000), " 문맥=? 유휴=?")
        earlier = self.T0 - timedelta(minutes=3)
        self.assertEqual(
            claude_files.idle_compact_note(self.BASE, earlier, 200000),
            " 문맥=200k 유휴=0분 ▲유휴압축",
        )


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
