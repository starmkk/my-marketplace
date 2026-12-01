---
name: lint-test-policy
description: >
  lint·테스트 정책 상세 레퍼런스 — 언어별 lint 도구 목록(clang-tidy·ruff·mypy·ktlint·shellcheck),
  테스트 케이스 요건과 파일 명명 규칙, 개발 작업 시작 시 테스트 파일 우선 확인 절차를 다룬다.
  lint 를 실행할 때, 테스트를 작성할 때, 통합·단말 게이트를 실행하기 전, 개발 작업을 시작하며
  프로젝트 상태를 파악할 때, "lint", "린트", "테스트 작성", "검증", "커버리지" 가 언급될 때 사용하라.
  lint→test→verify 순서와 zero-warning 원칙은 전역 CLAUDE.md 에 있으며 이 스킬은 그 상세판이다.
---

# lint · 테스트 정책 — 상세

전역 `~/.claude/CLAUDE.md` 의 Testing & Quality 섹션이 순서(lint→test→verify)와 zero-warning
원칙을 정의함. 이 문서는 그 상세판임.

## 1. 언어별 lint 도구

| 언어 | 도구 |
| --- | --- |
| C / C++ | `clang-tidy`, `clang-format`, `cppcheck` |
| Python | `ruff`, `mypy` |
| Kotlin | `ktlint`, `detekt` |
| Shell / Bash | `shellcheck` |
| CMake | `cmake-lint` (best effort) |

### 실행 규칙

- 진입점만이 아니라 **수정한 모든 파일**에 lint 를 실행함
- lint 오류는 즉시 수정함. 사용자 승인 없이 억제(suppress)하거나 무시하지 않음
- 경고는 오류로 취급함 — zero warnings 를 통과 기준으로 함

### 검증 실행 런타임 — Python (IMPORTANT)

무슨 도구로 검증하는가만큼 **무슨 런타임으로 검증하는가**가 결과를 바꿈. 두 함정이 실제로 있었음.

- **인터프리터**: 검증·실행은 프로젝트 `.venv` 로 함(`.venv/bin/python`). 시스템 python 에는
  선행 프로젝트가 설치한 휠이 남아 있어, 그것으로 재면 **의도한 것과 다른 대상을 측정**하게 됨.
- **`PYTHONPATH` 오염**: 환경의 `PYTHONPATH` 에 무관한 프로젝트가 들어 있으면 pytest 수집이 그
  트리로 새어나감. 검증은 `env -u PYTHONPATH` 로 실행하거나 `PYTHONPATH=scripts` 로 **덮어씀**
  (기존 값에 누적 금지).
- **voiceguard Python 3.10**: voiceguard 컨테이너는 3.10.17(호스트 3.12.3)이라 3.12 문법이 SyntaxError 로
  실패함 — f-string 식 안 백슬래시·같은 따옴표 중첩 금지, 경로는 argv 로 넘김, 긴 인라인 스크립트는
  `python3 -c`·stdin 대신 Write 로 파일에 쓴 뒤 실행(stdin 실행은 `__file__` 없음)

```bash
env -u PYTHONPATH .venv/bin/python -m pytest
```

두 함정 모두 **조용히 실패**함 — 에러 없이 통과하지만 잰 대상이 틀림. 측정·검증 결과가
납득되지 않으면 먼저 이 둘을 의심함.

### shell 스크립트 열거 방식

```bash
shellcheck -x $(find scripts -name '*.sh')
```

파일명을 하드코딩하지 않고 `find` 로 열거하는 이유: 하드코딩하면 신규 스크립트가 조용히 검증에서
누락됨(실제로 누락 사례 있음).

## 2. 테스트 케이스 요건

- 모든 신규 함수/클래스는 최소 1개 이상의 대응 테스트 케이스를 가짐
- 테스트는 **정상 흐름 · 경계 조건 · 오류 조건**을 모두 다룸
- 테스트 파일 명명
  - C/C++ → `<source-filename>_test.cc`
  - Python → `test_<module>.py`
- 테스트 케이스는 구현과 **함께 커밋**함
- 신규 순수 함수는 TDD(RED→GREEN)로 구현함
- **판정기·분석기 계약 시험**: 다른 프로그램이 만든 기록(jsonl·csv·로그)을 읽는 판정기·분석기는 생산 측 실제 기록
  표본 1개를 파싱해 **읽는 필드가 모두 있는지 단언하는 시험**을 둠. 필드명은 기억이 아니라 표본에서 복사함
  (사례: 기록기의 `kind` 대신 `type` 을 읽어 측정 전체가 무효가 될 뻔함 — 값이 없어도 조용히 통과함)

## 3. 세션 연속성 (IMPORTANT)

저장소에서 개발 작업을 시작할 때 **기존 테스트 파일을 먼저 읽어** 다음을 파악함.

- 이미 구현·검증된 것이 무엇인가
- 무엇이 통과하고 무엇이 실패하는가
- 개발이 현재 어느 지점에 있는가

테스트 파일을 **프로젝트 상태의 진실 원천**으로 취급함. 새 작업이 기존 테스트를 깨뜨린다면
진행 전에 사용자에게 보고함.

## 4. 순수 함수 / I/O 분리

계산이 순수하면 테스트가 mock 없이 성립하며 그것이 곧 검증 가능성임. 파싱·검증 같은 계산 로직과
파일 입출력·네트워크를 같은 함수에 두지 않음.

## 5. 통합·단말 게이트 전 preflight·실패 분류

전체 게이트(통합 빌드·단말 시험·wave gate 등)는 변경 범위 검사가 통과한 뒤에만 실행함. 게이트에서 늦게
드러나는 lint·단위 시험 결함으로 게이트를 반복 실행하는 비용을 막음.

- **preflight** (게이트 직전 1회)
  - 변경 모듈 lint — Kotlin `ktlintCheck`, Python `ruff`·`mypy`, Shell `shellcheck` 등 §1 도구
  - 영향받는 단위 테스트만 먼저 실행
  - 게이트 스크립트 인자·진입점 일치, 필요한 환경 변수 존재
  - 원격 마운트(sshfs 등) 경로 읽기 가능 여부
- **실패 분류** — 보고할 때 둘을 섞지 않음
  - 코드 실패: lint·테스트·빌드 오류 → 수정 후 preflight 재실행
  - 환경 실패: 마운트 읽기 오류(`EPERM`·`cannot read`·`Transport endpoint is not connected`)·인증·네트워크
    → 1회 재시도, 그래도 실패하면 코드를 고치지 않고 환경 실패로 따로 보고
- preflight 가 통과한 경우에만 전체 게이트를 시작함

> 근거(2026-11-15~11-21 주간 리포트): ktlint 위반·테스트 타이밍으로 게이트 4회 반복 세션, aip2 sshfs 읽기
> 오류 11-20 2건 → 11-21 3건
