"""screen 모듈 시험(S1~S15) — tmux capture-pane 화면 판독."""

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
# 호스트 상태줄 꼴 — 문맥 뒤에 5시간·7일 사용률이 이어짐(2.1.355 실제 화면)
HOST_STATUS = (
    "\x1b[39m❯ \n"
    "    \x1b[36m[Opus 5.6] \x1b[90m📁 voiceguard-ops\x1b[39m\n"
    "    \x1b[90mCTX \x1b[32m█████░░░░░ \x1b[90m51% | 5H: {five} | 7D: 16% | "
    "\x1b[33m$2.36\x1b[39m\n"
)
DIM = "\x1b[2m"
GRAY = "\x1b[90m"
DEFAULT_FG = "\x1b[39m"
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

    def test_s10_host_status_reads_context_not_rate_limits(self) -> None:
        for five in ("N/A", "12%"):
            with self.subTest(five=five):
                self.assertEqual(screen.parse_context_pct(HOST_STATUS.format(five=five)), 51)

    def test_s11_null_status_does_not_fall_back_to_body(self) -> None:
        text = "보고: 이전 회차 52% | 표\n    ░░░░ null% | $0.00 |\n"
        self.assertIsNone(screen.parse_context_pct(text))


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

    def test_s12_gray_suggestion(self) -> None:
        raw = f"\x1b[39m❯ {GRAY}git push 해줘{DEFAULT_FG}\n──"
        self.assertEqual(screen.input_state(raw), "suggestion")

    def test_s13_any_plain_visible_text_is_typed(self) -> None:
        for raw in (
            f"❯ {GRAY}{DEFAULT_FG}직접 친 글\n",
            f"❯ {GRAY}장식{DEFAULT_FG} 직접 친 글\n",
            f"❯ {GRAY}장식\x1b[34m/effort\n",
            "\x1b[90m\x1b[47m❯ \x1b[30m지난 입력\n",
        ):
            with self.subTest(raw=raw):
                self.assertEqual(screen.input_state(raw), "typed")

    def test_s14_extended_color_parameters_are_not_dim_codes(self) -> None:
        for codes in ("38;2;10;20;30", "38;5;2", "38;5;90", "48;5;2", "48;2;90;2;90"):
            with self.subTest(codes=codes):
                self.assertEqual(screen.input_state(f"❯ \x1b[{codes}m친 글\n"), "typed")

    def test_s15_faint_and_gray_close_independently(self) -> None:
        for closing in ("22", "39"):
            with self.subTest(closing=closing):
                raw = f"❯ \x1b[2;90m\x1b[{closing}m추천\n"
                self.assertEqual(screen.input_state(raw), "suggestion")

    def test_s9b_no_prompt_line_is_unknown(self) -> None:
        self.assertEqual(screen.input_state("Enter to select\n"), "unknown")


if __name__ == "__main__":
    unittest.main()
