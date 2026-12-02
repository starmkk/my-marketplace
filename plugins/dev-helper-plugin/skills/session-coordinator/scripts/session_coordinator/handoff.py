"""handoff §10 「다음 세션 시작 프롬프트」 의 첫 ```text 블록 추출(순수 함수).

제목 규칙·절 경계·펜스 처리는 project-handoff `verify-handoff-integrity.sh` 의 section_body 와 같음.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PROMPT_HEADING_RE = re.compile(r"^## [0-9]+\. 다음 세션 시작 프롬프트")
_FENCE = "```"
_TEXT_FENCE = "```text"


@dataclass(frozen=True)
class ResumePrompt:
    start_line: int  # 블록 본문 첫 줄(1부터, 여는 펜스 다음 줄)
    end_line: int  # 블록 본문 마지막 줄(닫는 펜스 앞 줄)
    body: str


def extract_resume_prompt(md_text: str) -> ResumePrompt:
    """§10 절 안의 첫 ```text 블록. 제목 없음·블록 없음·안 닫힘은 ValueError.

    절 = 제목 다음 줄부터 펜스 밖의 다음 `## ` 줄 전까지. 펜스 안의 제목 꼴 줄은 제목이 아님.
    """
    lines = md_text.splitlines()
    in_fence = False
    in_section = False
    block_start: int | None = None
    for index, line in enumerate(lines):
        if block_start is not None:
            if line.startswith(_FENCE):
                body = "\n".join(lines[block_start:index])
                if not body.strip():
                    raise ValueError("§10 ```text 블록이 비어 있음")
                return ResumePrompt(start_line=block_start + 1, end_line=index, body=body)
            continue
        if line.startswith(_FENCE):
            if in_section and not in_fence and line.strip() == _TEXT_FENCE:
                block_start = index + 1
                continue
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if in_section and line.startswith("## "):
            break
        if not in_section and PROMPT_HEADING_RE.match(line):
            in_section = True
    if block_start is not None:
        raise ValueError("§10 ```text 블록이 닫히지 않음")
    if not in_section:
        raise ValueError("§10 「다음 세션 시작 프롬프트」 제목 없음")
    raise ValueError("§10 절 안에 ```text 블록 없음")


def build_resume_input(header: str, body: str) -> str:
    """주입할 입력 = 머리 줄 + 프롬프트 본문."""
    return f"{header}\n{body}\n"
