"""screen 모듈 시험(S1~S9) — tmux capture-pane 화면 판독."""

from __future__ import annotations

import unittest

from session_coordinator import screen

STATUS = (
    "─────────────────────────── SoundAI-Lite-ui-dev ─\n"
    "❯ \n"
    "──────────────────────────────────────────────────\n"
    "    [Opus 5.5] 📁 SoundAI.Lite-ui-de…\n"
    "    ███████░░░ 71% | $63.16 | ⏱️  193…\n"
    "  ⏵⏵ bypass permissions on\n"
)
DIM = "\x1b[2m"
RESET = "\x1b[0m"


class ParseContextPctTest(unittest.TestCase):
    def test_s1_reads_status_line_percent(self) -> None:
        self.assertEqual(screen.parse_context_pct(STATUS), 71)

    def test_s2_takes_last_match_when_body_also_has_percent(self) -> None:
        text = "보고: 이전 회차 52% | 표\n" + STATUS
        self.assertEqual(screen.parse_context_pct(text), 71)

    def test_s3_null_percent_is_none(self) -> None:
        self.assertIsNone(screen.parse_context_pct("    ░░░░ null% | $0.00 |"))

    def test_s4_no_status_line_is_none(self) -> None:
        self.assertIsNone(screen.parse_context_pct("Enter to select · Esc to cancel"))


class DialogAndLimitTest(unittest.TestCase):
    def test_s5_dialog_markers(self) -> None:
        self.assertTrue(screen.has_dialog("  Enter to select · ↑/↓ to navigate · Esc to cancel"))
        self.assertFalse(screen.has_dialog(STATUS))

    def test_s9_usage_limit_only_in_tail(self) -> None:
        old = "You've hit your weekly limit\n" + "\n" * 30 + STATUS
        self.assertFalse(screen.has_usage_limit(old))
        self.assertTrue(
            screen.has_usage_limit(STATUS + "You've hit your weekly limit · resets 3pm\n")
        )


class InputStateTest(unittest.TestCase):
    def test_s6_empty_prompt(self) -> None:
        self.assertEqual(screen.input_state("x\n\x1b[39m❯ \n──"), "empty")

    def test_s7_dim_suggestion(self) -> None:
        raw = f"\x1b[39m❯ {DIM}계속 진행해줘{RESET}\n──"
        self.assertEqual(screen.input_state(raw), "suggestion")

    def test_s8_typed_text(self) -> None:
        self.assertEqual(screen.input_state("\x1b[39m❯ /clear\n──"), "typed")

    def test_s8b_dim_closed_before_text_is_typed(self) -> None:
        raw = f"\x1b[39m❯ {DIM}{RESET}직접 친 글\n"
        self.assertEqual(screen.input_state(raw), "typed")

    def test_s8c_last_prompt_line_wins(self) -> None:
        raw = "❯ 예전에 보낸 입력\n출력\n❯ \n"
        self.assertEqual(screen.input_state(raw), "empty")

    def test_s9b_no_prompt_line_is_unknown(self) -> None:
        self.assertEqual(screen.input_state("Enter to select\n"), "unknown")


if __name__ == "__main__":
    unittest.main()
