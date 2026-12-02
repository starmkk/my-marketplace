"""handoff 모듈 시험(H1~H5) — §10 재개 프롬프트 추출. 규칙은 project-handoff verify 와 같음."""

from __future__ import annotations

import unittest
from pathlib import Path

from session_coordinator.handoff import build_resume_input, extract_resume_prompt

TEMPLATE = (
    Path(__file__).resolve().parents[3] / "project-handoff" / "assets" / "handoff-template.md"
)


def doc(*lines: str) -> str:
    return "\n".join(lines) + "\n"


class ExtractResumePromptTest(unittest.TestCase):
    def test_h1_project_handoff_template(self) -> None:
        text = TEMPLATE.read_text(encoding="utf-8")
        prompt = extract_resume_prompt(text)
        lines = text.splitlines()
        self.assertEqual(lines[prompt.start_line - 2], "```text")
        self.assertEqual(lines[prompt.end_line], "```")
        self.assertEqual(prompt.body, "\n".join(lines[prompt.start_line - 1 : prompt.end_line]))
        self.assertNotIn("```", prompt.body)

    def test_h2_heading_inside_fence_ignored(self) -> None:
        text = doc(
            "## 6. 환경",
            "```bash",
            "## 10. 다음 세션 시작 프롬프트 (펜스 안 — 제목 아님)",
            "```",
            "## 10. 다음 세션 시작 프롬프트",
            "```text",
            "진짜 프롬프트",
            "## 프롬프트 안의 제목 같은 줄",
            "```",
        )
        prompt = extract_resume_prompt(text)
        self.assertEqual(prompt.body, "진짜 프롬프트\n## 프롬프트 안의 제목 같은 줄")
        self.assertEqual((prompt.start_line, prompt.end_line), (7, 8))

    def test_h3_no_block_in_section_does_not_take_next_section(self) -> None:
        text = doc(
            "## 10. 다음 세션 시작 프롬프트",
            "블록 없음",
            "## 11. 부록",
            "```text",
            "다른 절의 블록",
            "```",
        )
        with self.assertRaisesRegex(ValueError, "text"):
            extract_resume_prompt(text)

    def test_h4_unterminated_block(self) -> None:
        text = doc("## 10. 다음 세션 시작 프롬프트", "```text", "안 닫힘")
        with self.assertRaisesRegex(ValueError, "닫히지"):
            extract_resume_prompt(text)

    def test_h4b_empty_block(self) -> None:
        text = doc("## 10. 다음 세션 시작 프롬프트", "```text", "```")
        with self.assertRaisesRegex(ValueError, "비어"):
            extract_resume_prompt(text)

    def test_h5_missing_heading(self) -> None:
        with self.assertRaisesRegex(ValueError, "제목"):
            extract_resume_prompt(doc("## 9. 재개 절차", "```text", "x", "```"))


class BuildResumeInputTest(unittest.TestCase):
    def test_header_first_line_then_body(self) -> None:
        self.assertEqual(build_resume_input("[재개]", "본문\n둘째"), "[재개]\n본문\n둘째\n")


if __name__ == "__main__":
    unittest.main()
