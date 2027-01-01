# vibe-coding-tools

개인 Claude Code 플러그인 마켓플레이스 — AI 개발 워크플로우 자동화 도구 모음

## 마켓플레이스 추가

```shell
/plugin marketplace add starmkk/my-marketplace
```

## 플러그인 목록

| 플러그인 | 버전 | 구성 | 한 줄 설명 |
|---|---|---|---|
| `dev-helper-plugin` | 1.0.60 | 스킬 11종 + 훅 2종 | git 커밋 자동화 + PyTorch 프로젝트 하네스 + 세션 인계 문서·재개 + 모델 프로필 전환 + 리포트 검토 인터뷰 + Notion 이슈 등록 + 단말 설정 기록·복원 + PT→MNN 포팅 측정 지표·리포트 + macOS 디스크 점검·정리 + 압축 보완 훅 |
| `on-device-ai-plugin` | 1.1.13 | 스킬 7종 + 에이전트 1종 | 온디바이스 AI 모델 개발 레퍼런스 |
| `kws-speech-plugin` | 1.0.4 | 스킬 2종 | KWS 학습용 한국어 합성 데이터 파이프라인 |
| `code-quality-plugin` | 1.0.20 | 스킬 4종 + 에이전트 1종 + 훅 5종 | 6원칙 코드 리뷰 + C++/lint 컨벤션 + diff 리뷰 형식 + Serena 우선 검색 + 시스템 python pytest 차단 + pkill/pgrep -f 자기 매칭 차단 + 루트·네트워크 마운트 상위 find 차단 + 빈 변수로 시작하는 쓰기 경로 차단 |
| `research-plugin` | 1.0.3 | 스킬 1종 + 에이전트 3종 | 논문 문헌·특허 선행기술·레퍼런스 구현 조사 + 영상 자료 조사(캡처·노션 문서) |
| `secure-coding-plugin` | 1.0.8 | 스킬 7종 + 에이전트 1종 + 훅 1종 | 한국 전자정부 SW 개발보안(시큐어코딩) 공식 가이드 레퍼런스 + OWASP MASVS·ASVS 국제표준 보완 |
| `project-board` | 1.0.4 | mod(훅 모듈) 1종 | 오른쪽 패널에 로드맵 진행 단계·남은 작업과 예상 소요·개발용어·결정 사항(현재/지난/앞으로)·세션 시작 대비 변경 표시 |
| `workflow-policy-plugin` | 1.0.29 | 스킬 5종 + 에이전트 2종 + 훅 1종 | 전역 CLAUDE.md 상세판 — 서브에이전트 위임·코드 작성 리뷰 절차·문서 정책·AskUserQuestion·macOS 파일 함정 + Agent `subagent_type` 누락 차단·`name`(팀원) 수명 안내 |
| `ios-design-plugin` | 1.0.3 | 스킬 1종 | iOS·iPadOS 화면 설계·구현·검토(Apple HIG) (외부 MIT 스킬을 수정) |

---

## dev-helper-plugin

개발 워크플로우 자동화 스킬 11종을 제공합니다.

### 설치

```shell
/plugin install dev-helper-plugin@vibe-coding-tools
```

### 스킬 한눈에 보기

| 스킬 | 한 줄 설명 |
|---|---|
| `github-commit` | Conventional Commits + emoji 형식의 한국어 커밋 자동화 |
| `pytorch-harness` | Config-Driven + Factory Pattern 기반 PyTorch 프로젝트 하네스 스캐폴딩 |
| `project-handoff` | 토픽별 자기완결 세션 인계(handoff) 문서 작성 — cross-repo / Claude Design 시안 변형 지원 |
| `model-profile` | 서브에이전트 모델 배정 프로필 — 기본 adviser(fable 계획·구현 지침·질의 응답 + opus 구현, 2026-12-10 전역 기본)의 진행·지침 꼴·질의·label 정본, 세션 단위로 opus 위주(fable 은 에스컬레이션 전용) 또는 fable(옛 기본 — fable 핵심 구현)로 전환 — `/dev-helper-plugin:model-profile [opus\|adviser\|fable]` |
| `daily-report` | Notion 리포트 DB 의 미검토 리포트 조치 항목을 AskUserQuestion 으로 결정·적용하고 검토 상태 갱신 — `/dev-helper-plugin:daily-report [날짜\|시작~끝\|weekly\|monthly]` |
| `device-settings` | Android 단말 테스트 전 설정(font_scale·애니메이션 배율 등) 기록과 종료 후 복원 — `scripts/device_settings.sh save\|diff\|restore` |
| `notion-issue` | 요청한 이슈를 Notion 「Claude Code 리포트」 이슈 DB 에 배경·근거·완료 조건과 함께 등록하고, 작업 시 상태(백로그·진행중·보류·완료)·진행 기록 갱신(관련 리포트 🔵 진행중 연동) — "이슈 등록해줘: …" 또는 `/dev-helper-plugin:notion-issue` |
| `port-metrics` | PT→MNN 포팅 5단계(PT·pymnn·C++ CLI·단말 CLI·단말 앱) 공통 측정 지표 — 임계 동결·체크리스트·판정·표준 리포트 생성(`skills/port-metrics/scripts/make_report.py`) |
| `update-plugins` | 원본 미push 커밋 점검(확인 후 gh push) 뒤 vibe-coding-tools plugin 을 호스트에서 갱신하고 claude-insights `--sync-env` 로 voiceguard 컨테이너 user scope 에, `/workspace` project scope 는 직접 반영 — 결과 표(이전·이후·scope·조치) |
| `session-coordinator` | 한 조율 세션이 여러 Claude Code 세션(tmux pane)을 감시·중계·자동 재개 — 컨텍스트 % 판독·통지 문턱(기본 65%) handoff 통지·역할별 effort·자동 압축 창·[준비됨] 조건 검사 뒤 `/clear`·2단계·§10 주입, 빌드·측정 보호 구간 보류·해제, 병합 대조, 작업 세션 쪽 [준비됨] 규약(`scripts/coordinator.py snapshot\|check\|extract`) |
| `disk-manage` | macOS 디스크 사용량 기록·비교로 늘어난 경로를 찾고, 정리 후보를 승인받아 휴지통으로 이동(보호 경로 거부·개수 대조) — "디스크 점검해줘" 또는 `/dev-helper-plugin:disk-manage`, 검증: `skills/disk-manage/scripts/test-disk-manage.sh` |

---

### github-commit

현재 코드 변경사항을 검토하고 Conventional Commits + emoji 형식의 한국어 커밋 메시지로 git에 커밋합니다.

**사용:**
```shell
/dev-helper-plugin:github-commit
```

**트리거 표현:**
- "커밋해줘", "commit", "변경사항 저장", "git commit"

**실행 절차(1.0.11~):** `scripts/collect-changes.sh` 1회 수집 → 커밋 1회 실행(Bash 2회)으로 끝냅니다.

- fork 에이전트(1.0.12~): `workflow-policy-plugin:wf-worker`(Bash·Read·Edit·Write 경량 에이전트) — 범용 에이전트 대비 작업 전 기본 컨텍스트 약 39k → 약 8k. workflow-policy-plugin 이 없으면 범용 에이전트로 대체되어 기존처럼 동작

- 수집 스크립트가 diff 본문 출력을 20,000바이트로 제한하고, 비밀 패턴은 잘리기 전 전체 diff·신규 파일 본문에서 먼저 검사합니다(검출 시 diff 본문 생략·커밋 중단, 값은 출력하지 않고 위치만 보고)
- 커밋은 경로를 한정(`git commit -- <files>`)해 미리 stage 돼 있던 다른 파일을 섞지 않습니다
- 검증: `bash plugins/dev-helper-plugin/skills/github-commit/scripts/test-collect-changes.sh`

**커밋 형식:**

| 타입 | 이모지 | 설명 |
|------|--------|------|
| feat | ✨ | 새로운 기능 추가 |
| fix | 🐛 | 버그 수정 |
| refactor | ♻️ | 코드 리팩토링 |
| docs | 📚 | 문서 업데이트 |
| chore | 🔧 | 빌드/설정 변경 |
| style | 🎨 | 코드 포맷팅 |
| perf | 🚀 | 성능 개선 |
| test | ✅ | 테스트 추가/수정 |

---

### pytorch-harness

새로운 PyTorch 프로젝트를 Config-Driven + Factory Pattern 기반의 5계층 하네스 구조로 스캐폴딩합니다. YAML 설정, Stage 테스트(stage1~4), 하드웨어별 프로파일링이 포함된 전체 프로젝트 템플릿을 생성합니다.

**생성 시 확인 항목:**
1. 프로젝트 이름 (예: `speech-recognition`)
2. 태스크 유형 (ASR, 이미지 분류, 객체 탐지, NLP, 멀티모달 등)
3. 베이스 모델 (예: `google/gemma-4-E2B-it`, `openai/whisper-large-v3`)
4. 데이터셋 (예: LibriSpeech, ImageNet, 커스텀)
5. 타깃 하드웨어 (Mac M4, RTX 3090, A100, 온디바이스 등)
6. 파인튜닝 방식 (LoRA, Full Fine-tuning, QLoRA)

**생성 구조 (5계층 하네스):**
```
<project>/
├── configs/           # YAML 하이퍼파라미터
├── src/
│   ├── models/        # 모델 팩토리
│   ├── data/          # 데이터로더 팩토리 + Preprocessor
│   ├── training/      # Trainer
│   ├── inference/     # Inferencer
│   └── evaluation/    # Evaluator
└── tests/             # stage1~4 단계별 테스트
```

**트리거 표현:**
- "pytorch 프로젝트 템플릿", "신규 프로젝트 생성", "하네스 프로젝트 만들어줘"
- "scaffold", "new project template"
- "Config-Driven", "Factory Pattern", "ExperimentConfig"

---

### project-handoff

세션·마일스톤 작업을 다른 conversation / `/clear` 이후 / 다른 작업자에게 인계하기 위한 **토픽별 자기완결 handoff 문서**를 작성합니다. `docs/handoffs/<YYYY-MM-DD>-<topic>-handoff.md` 파일 1개가 산출물이며, next-turn Claude가 이 파일만 읽고 즉시 작업을 이어갈 수 있어야 함이 설계 기준입니다.

> 구 `resume-handoff` / `enhanced-handoff` 대체 — `RESUME.md` 단일 누적 방식(1164 라인/214KB로 비대화)은 폐기하고, 토픽별 파일이 SoT입니다. 오래된 handoff는 그 자리에 남아 timeline archive 역할을 합니다.

**3가지 변형 (발화·repo 상태로 self-detect):**

| 변형 | 트리거 | 추가 산출물 |
|---|---|---|
| 기본 (session) | "마일스톤 PASS", "진행상황 정리", "다음 세션 인계", "`/clear` 전에 정리" | — |
| cross-repo | "cross-repo", "sibling repo 인계", "여러 repo 걸친 변경", "includeBuild", "vendor 갱신" | multi-repo 스냅샷 표 |
| design-mockup | "시안 도착", "Claude Design", "`.tar.gz` mockup", "inventory 갱신" | `design-mockups/inventory.md` 1행 갱신 |

**표준 골격 (필수 섹션):**

| 섹션 | 핵심 |
|---|---|
| 헤더 | 작성일 / branch / "이 문서만 읽고 진입 가능" 선언 / 진입 순서 / (있으면) 프로젝트 ledger cross-link |
| §1 현재 상태 스냅샷 | branch / HEAD(현재 해시를 맨 앞에, 커밋 직전 HEAD 기준) / commit 범위 / 빌드 상태 / plan·spec refs |
| §2 완료 작업 | 커밋·검증됨 — "건드리지 말 것" commit 표 + 근본원인 |
| §5 다음 작업 ★ | 우선순위 순, 각 항목의 왜 / 어디(파일:라인) / 주의 — next-turn의 진입점 |
| §6 빌드·실행 환경 | 매번 붙이는 프로젝트 빌드·실행 prefix + 명령 |
| §8 참조 인덱스 | spec / plan / ledger 경로(존재 여부는 verify 스크립트가 검사) |
| §9 재개 절차 | next-turn이 그대로 실행 가능한 번호 스텝 |

선택 섹션: §0 한 줄 요약, §3 핵심 설계 결정(동결), §4 핵심 파일 인덱스, §7 함정(신규 발견).

**포함 스크립트 (1.0.17~: 사실 확인 1회 + 검증 1회로 요청 수 축소):**
```shell
# 작성 전 사실 수집 1회 — 오늘 날짜·파일명 접두·§1 스냅샷(capture-repo-state.sh 위임)·미커밋 목록·최근 handoff
bash "${CLAUDE_PLUGIN_ROOT}/skills/project-handoff/scripts/collect-handoff-facts.sh" \
    /path/to/sibling-repo-1

# git 상태 캡처만 → §1 스냅샷 표 markdown 출력 (인자로 sibling repo 추가 시 multi-repo 표)
bash "${CLAUDE_PLUGIN_ROOT}/skills/project-handoff/scripts/capture-repo-state.sh" \
    /path/to/sibling-repo-1 /path/to/sibling-repo-2

# self-review(커밋 전) — §1 HEAD anchor·§10 시작 프롬프트·§8 참조 경로 존재·파일명 날짜·살아 있는 대기 팀원 검사 (FAIL 시 exit 1)
# handoff 를 커밋한 뒤 다시 돌려도 HEAD^ = anchor 이고 HEAD 가 이 handoff 를 포함하면 OK
bash "${CLAUDE_PLUGIN_ROOT}/skills/project-handoff/scripts/verify-handoff-integrity.sh" \
    docs/handoffs/2026-07-22-my-topic-handoff.md
```

**작성 시점:** 마일스톤 경계(게이트 통과·커밋 직후). 인계 요청당 비용 ≈ 호출 시점 문맥 크기라 큰 문맥까지 미루지 않습니다(2026-11-17 실측: 30일 중앙 536k vs 표본 232k~256k)

**결합 스킬:** `dev-helper-plugin:github-commit` (작성 후 커밋 — 직접 `git commit` 금지) · 커밋 직전 실측 검증과 계획서 직접 작성은 전역 CLAUDE.md 규칙을 따름

**사용하지 말아야 할 때:** 단순 typo/1~2줄 패치, 작업 진행 중(TDD step 1~4), `RESUME.md` 복원 요청

---

### daily-report

claude-insights(리포트 v3)가 Notion 「Claude Code 리포트」 DB 에 게시한 일일·주간·월간 리포트를 검토합니다. 생성·게시는 호스트 cron(`scripts/run_reports.py`)이 담당하고, 이 스킬은 미검토 리포트의 조치 항목을 AskUserQuestion 으로 결정(적용·보류·기각)해 적용하고 `decisions.jsonl` 기록과 Notion 검토 상태(🔴 검토필요 · 🟡 검토미정 · 🔵 진행중 · ✅ 검토완료)를 갱신합니다. 🔵 진행중은 연결된 이슈가 진행 중인 리포트로, notion-issue 스킬이 이슈 상태에 맞춰 설정·해제합니다.

**사용:**
```shell
/dev-helper-plugin:daily-report                      # 이 호스트의 미검토 리포트 최신 7건
/dev-helper-plugin:daily-report 어제                  # 날짜 지정 (YYYY-MM-DD 도 가능)
/dev-helper-plugin:daily-report 11/10~11/16          # 기간과 겹치는 미검토 리포트 일괄 인터뷰
/dev-helper-plugin:daily-report weekly --host all    # 최신 주간, 모든 호스트
```

**세션 시작 훅:** claude-insights 의 미해결 알림(재로그인 필요·컨테이너 중지)이 있으면 세션 시작 때 한 줄로 표시합니다(`hooks/insights_alert.py`, 검증 `hooks/test_insights_alert.sh`).

**주의:** 리포트 생성·재생성은 호스트에서만 하며 컨테이너에서는 명령만 안내합니다. CLAUDE.md 절 추가 조치는 묻지 않고 기각합니다(사용자 영구 결정).

---

### port-metrics

원본 PyTorch 모델을 MNN 으로 포팅하는 5단계(S1 PT CUDA → S2 pymnn → S3 C++ CLI → S4 단말 CLI → S5 단말 Java 앱, GPU 는 backend 변형)에서 측정할 공통 지표를 정의하고 리포트를 만듭니다. 프로젝트(모델)에 종속되지 않으며, Zipformer·SpeechLM·SoundAI(Granite)·Nemotron 4개 사례에서 재측정을 만든 원인(지표 정의 불일치·기준점 오선택·잡음 바닥보다 작은 임계·열 교란·앱 코어 배치 등)을 규칙으로 고정했습니다.

- 지표 구성: 코어(항상) + 목적(`convert`·`regress`·`optimize`·`ship`) + 모델 유형(`streaming`·`llm`·`classifier`), 정의 정본 `assets/catalog.json`(45 지표)
- 비교: 정확도는 S1 대비 누적 열화, 텐서·출력 동등성은 인접 단계끼리(이중 기준)
- 판정: `pass`·`fail`·`invalid`·`not_established`·`record_only`, 임계는 측정 전 동결·사후 완화 금지
- 계산: 시간·자원 지표(RTF·nearest-rank 분위수·CPU-s·PSS MiB·ABBA)는 생성기가 원자료 행에서 계산, 텐서·정확도 값은 프로젝트가 제공

**사용 예시:**
```shell
S=skills/port-metrics/scripts/make_report.py
python3 $S init-thresholds --campaign kor --stages S1,S2,S3,S4,S5 --purposes convert,ship \
  --model-types streaming --input-kind audio   # → experiments/port-metrics/kor/thresholds.json + 생성기 사본 generator/
G=experiments/port-metrics/kor/generator/scripts/make_report.py   # 동결 뒤 명령은 이 사본으로(판본 고정)
python3 $G checklist -o checklist.md            # 측정 전 필수 지표 확인(후보가 하나면 --campaign 생략 가능, 2개 이상이면 rc 2)
python3 skills/port-metrics/scripts/pm_plan.py estimate --plan campaign.json --campaign kor   # 단말 시간·필요한 하네스 기능 추정
python3 $G preflight --campaign kor             # 패스 시작 전마다 rc 0(동결·생성기 결속·HEAD 대조·git_dirty)
python3 $G report results.json --campaign kor -o report.md     # rc 0 = 전부 pass(사전 등록 예상 fail 포함)
```

1.0.37 부터 `init-thresholds` 는 동결 파일 옆에 생성기 사본(`generator/`)과 그 목록 sha(`generator` 키)를 남깁니다. 동결 뒤에는 사본으로 실행하므로 스킬 판본이 바뀌어도 동결 판본 그대로 리포트가 재현되고, 실행 생성기가 동결 기록과 다르면 rc 2 로 멈춥니다. 판본별 영향(하네스 변경·재동결·재측정)은 `references/version-impact.md` 에 있습니다.

**참조 단말 실행기:** `scripts/pm_run.py pass --plan pass.json --out <git 무시 폴더> --serial <S>` 가 단말 패스 1개를 preflight → 신원 수집 → 시작 열 판정 → adb 세션에서 분리 발사 → 폴링 회수까지 합니다. 회차 중 열 정지·재개(45/38 °C, 상한 1800 s)는 단말 셸 `scripts/device/pm_detach.sh` 가 맡고, 측정 대상에는 STOP·CONT 외 신호를 보내지 않습니다. 종료 코드 0 = 회수 완료, 4 = 시작 안 함(회차 아님), 5 = 미회수·재부팅(사유 코드 대상)입니다. 패스 순서·재측정은 프로젝트 래퍼 몫이며, 단말 셸 동작은 1회 실기 스모크로 확인해야 합니다(`references/device-runner.md`).

**pm_kit:** `scripts/pm_kit/` 은 조립 보조 라이브러리입니다 — `facts`(실행기 산출 폴더 → 패스 사실), `reasons`(닫힌 사유 코드 R1~R7·D·`warmup`·`target_fail` 을 원자료에서 기계 도출), `estimate`(캠페인 비용·ABBA 순서), `noise`(A↔A 쌍 수 사전 산정 — `pm_plan.py noise`). 판정(pass/fail)은 하지 않고 생성기만 판정하며, 생성기는 `pm_kit` 을 import 하지 않습니다(`references/assembly.md`).

**트리거 표현:**
- "측정 지표", "성능 지표", "측정 계획", "PT vs MNN", "parity"
- "RTF", "PSS", "ABBA", "패치 회귀", "출하 게이트", "리포트"
- "MNN 결과가 PT 와 안 맞음", "어느 단계에서 틀어졌나"

**관련 스킬:** `device-settings` (단말 설정 기록·복원), on-device-ai-plugin `mnn` (MNN API·변환·빌드)·`mnn-source-inspector` 에이전트

### session-coordinator

같은 호스트에서 여러 Claude Code 세션(worktree 마다 tmux pane 1개)을 돌릴 때, 한 「조율 세션」이 나머지를 감시·중계·자동 재개하는 규약입니다. 세션은 자기 컨텍스트 % 를 못 보고 모델은 `/clear` 를 스스로 칠 수 없으므로, 조율 세션이 상태줄을 읽어 통지 문턱(기본 65%)에서 handoff 를 통지하고, 작업 세션이 경계에서 handoff 를 쓰고 `[준비됨]` 을 보내면 조건을 확인한 뒤 tmux 로 `/clear` → 2단계 명령 → handoff §10 프롬프트를 입력해 같은 창에서 이어 가게 합니다. 측정·빌드 같은 보호 구간의 보류·해제 짝, 빌드 차례, 병합 요청·대조, 다른 창 사용자 결정의 원문 확인도 다룹니다. 프로젝트 고유 값(세션·pane·2단계·보호 규칙)은 세션 대장 JSON 에 둡니다.

```bash
S=skills/session-coordinator/scripts/coordinator.py
python3 $S snapshot --registry session-registry.json                 # 세션마다 %·대화 상자·입력란·상태·모델/실제 effort·문맥 토큰·유휴 분(▲유휴압축)·마지막 응답
python3 $S check --registry session-registry.json --session app --expect-head <sha>   # 주입 조건 검사(통과 0·불통과 1)
python3 $S extract docs/handoffs/<handoff>.md --header "[coord 자동 재개 — 사용자 상시 승인 …]" -o resume.txt
```

스크립트는 판독·검사만 하고 tmux 입력은 보내지 않습니다(판단과 입력은 SKILL.md 절차대로 조율 세션이 함). 판독하지 못한 값은 모두 불통과이고, pane 의 claude cwd 가 대장과 다르면(낡은 pane id) 거부합니다. 1.0.39 부터 snapshot 은 jsonl usage 로 실제 문맥 토큰·유휴 분을 함께 보여 주고, 문맥이 대장 `idle_compact_min_tokens`(기본 200k) 이상이면 `▲유휴압축` 을 붙입니다 — 상태줄 70% 전에도 약 54분 유휴 뒤 압축(idleCompaction)되기 때문입니다. 단 진행 중 일 없이 다음 지시만 기다리는 세션은 통지하지 않고 압축에 맡깁니다(1.0.40 — handoff 비용만 들고 잃을 진행 맥락이 없음). 1.0.53 부터 `effort=` 에 마지막 응답의 모델·실제 effort 를 함께 보여 주고, 상태줄은 5H·7D 사용률이 아니라 문맥 % 를 읽으며, 회색(SGR 90) 자동 추천을 빈 입력란으로 봅니다.

**트리거 표현:**
- "세션 감시", "여러 세션 관리", "조율 세션", "자동 재개", "[준비됨]", "65% 통지"
- "다음 경계에서 handoff"(작업 세션이 통지를 받았을 때), "빌드 차례", "gradle 보류·해제", "세션 대장"

**관련 스킬:** `project-handoff` (handoff 작성·§10 프롬프트), `model-profile` (재개 2단계)

---

## on-device-ai-plugin

온디바이스 AI 모델 개발을 위한 레퍼런스 스킬 7종과 에이전트 1종을 제공합니다. 모델 사용법(Gemma 4, Qwen 2.5/3.x)과 추론 프레임워크(LiteRT, LiteRT-LM, TensorFlow/TFLite, MNN), 호스팅 앱(AI Edge Gallery)을 한 묶음으로 다룹니다.

### 설치

```shell
/plugin install on-device-ai-plugin@vibe-coding-tools
```

### 스킬 한눈에 보기

| 스킬 | 카테고리 | 한 줄 설명 |
|---|---|---|
| `gemma4` | 모델 | Google Gemma 4 멀티모달 모델 공식 사용법 레퍼런스 |
| `qwen` | 모델 | Alibaba Qwen 2.5/3.x 멀티모달 (텍스트/이미지/오디오/비디오 + 음성 합성) |
| `litert` | 추론 엔진 | Google LiteRT (구 TensorFlow Lite) 온디바이스 ML 추론 |
| `litert-lm` | 추론 엔진 | Google LiteRT-LM 온디바이스 LLM 추론 |
| `tensorflow` | 추론 엔진 | TensorFlow v2.21 / TFLite C/C++/Python API 및 Delegate 시스템 레퍼런스 |
| `mnn` | 추론 엔진 | Alibaba MNN 모바일 경량 딥러닝 프레임워크 |
| `gallery` | 호스팅 앱 | Google AI Edge Gallery — 온디바이스 LLM Android/iOS 앱 |

### 에이전트

| 에이전트 | 모델 | 한 줄 설명 |
|---|---|---|
| `mnn-source-inspector` | opus | MNN C++ 소스트리를 직접 탐색해 내부 아키텍처·API 규격·커널 선택 로직을 확정 |

`precision`/`memory`/`backend_type` 등 MNN 런타임 동작이나 llmexport 옵션의 의미가 불확실할 때, MNN 관련 오동작을 진단할 때 호출합니다. 추측 대신 소스로 확정하는 것이 목적입니다.

누적 조사 결과는 `$CLAUDE_CODE_TMPDIR/agent-memory/mnn-source-inspector/` 에 사용자 전역으로 저장되며 MNN 을 쓰는 저장소들이 공유합니다.

---

### gemma4

Google Gemma 4 멀티모달 모델 공식 사용법 레퍼런스. 모델 로드/추론/파인튜닝, `apply_chat_template` 입력 구성, 오디오 ASR·이미지·비디오 멀티모달 태스크 구현, Thinking 모드·Function Calling, vLLM/llama.cpp/MLX 서빙을 다룹니다.

### 모델 관리 ($CLAUDE_CODE_TMPDIR/repo)

모델이 필요한 작업이 생기면 사용자에게 먼저 확인합니다. 없다면 `$CLAUDE_CODE_TMPDIR/repo/gemma-4-<variant>`에 자동 다운로드합니다.

**모델 다운로드:**
```shell
huggingface-cli download google/gemma-4-E2B-it --local-dir $CLAUDE_CODE_TMPDIR/repo/gemma-4-E2B-it
```

**환경 설치:**
```shell
bash skills/gemma4/scripts/install.sh
```

**지원 모델:**

| 모델 | 유효 파라미터 | 컨텍스트 | 오디오 지원 |
|------|-------------|---------|-----------|
| Gemma 4 E2B | 2.3B (5.1B with embed) | 128K | O |
| Gemma 4 E4B | 4.5B (8B with embed) | 128K | O |
| Gemma 4 12B | 11.95B (Unified, encoder-free) | 256K | O |
| Gemma 4 26B A4B | 4B activated / 26B total (MoE) | 256K | X |
| Gemma 4 31B | 31B dense | 256K | X |

**트리거 표현:**
- "gemma4", "gemma 4", "E2B", "E4B", "12B", "26B", "31B"
- "apply_chat_template", "멀티모달", "ASR", "transcribe"
- "thinking mode", "function calling"
- "llama.cpp", "MLX", "온디바이스 추론"

**관련 스킬:** `litert-lm` (온디바이스 실행)

---

### qwen

Alibaba Cloud Qwen 2.5/3.x 멀티모달 모델 개발 레퍼런스. 텍스트/이미지/오디오/비디오 입력 + 자연스러운 음성 합성 출력을 단일 end-to-end 모델로 처리합니다. Transformers/vLLM/MNN 백엔드, 양자화(GPTQ-Int4/AWQ/FP16), voice chatting, 모바일/엣지 배포를 다룹니다.

**지원 모델 라인업:**

| 계열 | 모델 | 구분 | 비고 |
|------|------|------|------|
| Qwen2.5-Omni | 3B / 7B | dense | 멀티모달 + 음성(Chelsie/Ethan) |
| Qwen3 (텍스트) | 0.6B~32B / 30B-A3B / 235B-A22B | dense + MoE | thinking·non-thinking 듀얼 모드, 2507 변형은 256K(최대 1M) |
| Qwen3-Omni | 30B-A3B (Instruct/Thinking/Captioner) | MoE | 멀티모달 + 음성, voice에 Aiden 추가, 텍스트 119/음성이해 19/음성생성 10개 언어 |

### 소스 코드 관리 ($CLAUDE_CODE_TMPDIR/repo)

소스코드가 필요한 작업이 생기면 사용자에게 먼저 확인합니다. 없다면 `$CLAUDE_CODE_TMPDIR/repo/Qwen@<version>`에 자동 다운로드합니다.

**환경 설치:**
```shell
bash skills/qwen/scripts/install.sh
```

**트리거 표현:**
- "Qwen2.5-Omni", "qwen omni", "Qwen 3", "Qwen 2.5", "Qwen3-Omni"
- "voice chatting", "speech synthesis", "실시간 음성 응답"
- "GPTQ-Int4", "AWQ", "FP16 양자화"
- "Chelsie voice", "Ethan voice", "Aiden voice"
- "모바일/엣지 배포", "MNN deployment"

**관련 스킬:** `mnn` (모바일 배포 백엔드), `gemma4` (다른 멀티모달 LLM 옵션)

---

### litert

Google LiteRT(구 TensorFlow Lite) 온디바이스 ML 추론 프레임워크 레퍼런스. `.tflite` 모델 로딩/컴파일/실행, `CompiledModel`/`Environment`/`TensorBuffer` API, GPU/NPU delegate, dispatch API, CMake/Bazel 빌드를 다룹니다.

### 소스 코드 관리 ($CLAUDE_CODE_TMPDIR/repo)

소스코드가 필요한 작업이 생기면 사용자에게 먼저 확인합니다. 없다면 `$CLAUDE_CODE_TMPDIR/repo/LiteRT@<version>`에 자동 다운로드합니다.

**환경 설치:**
```shell
bash skills/litert/scripts/install.sh
```

**트리거 표현:**
- "litert", "tflite", "TensorFlow Lite"
- "on-device inference", "온디바이스 추론"
- "delegate", "dispatch", "accelerator", "XNNPACK"
- "CompiledModel", "Environment", "TensorBuffer"

**관련 스킬:** `litert-lm` (LLM 추론), `tensorflow` (SavedModel ↔ tflite 변환), `mnn` (대안 모바일 추론 프레임워크)

---

### litert-lm

Google LiteRT-LM 온디바이스 LLM 추론 프레임워크 레퍼런스. `.litertlm` 모델 로딩/실행, Engine/Conversation/Session API, Gemma·Qwen 등의 온디바이스 실행, function calling/tool use, 멀티모달(vision/audio) 추론을 다룹니다.

### 소스 코드 관리 ($CLAUDE_CODE_TMPDIR/repo)

소스코드가 필요한 작업이 생기면 사용자에게 먼저 확인합니다. 없다면 `$CLAUDE_CODE_TMPDIR/repo/LiteRT-LM@<version>`에 자동 다운로드합니다.

**환경 설치:**
```shell
bash skills/litert-lm/scripts/install.sh
```

**트리거 표현:**
- "litert-lm", "litertlm"
- "on-device LLM", "Gemma inference", "Qwen on-device"
- "Engine API", "Conversation API", "Session API"
- "constrained decoding", "function calling"
- ".litertlm 모델 로딩/실행"

**관련 스킬:** `litert` (하위 추론 엔진), `gemma4` (대표 실행 모델), `gallery` (Android/iOS 호스팅 앱)

---

### tensorflow

TensorFlow v2.21.0-rc0 및 TFLite 핵심 API 레퍼런스. TFLite C/C++/Python API, Delegate(XNNPACK/GPU/CoreML/NNAPI) 시스템, SavedModel → .tflite 변환, SignatureRunner/AsyncRunner, 프로파일링·벤치마크를 다룹니다.

**트리거 표현:**
- "tensorflow", "tflite", "TensorFlow Lite"
- "delegate", "XNNPACK", "CoreML", "NNAPI"
- "quantization", "interpreter", "converter"
- "SavedModel → .tflite 변환"

**관련 스킬:** `litert` (LiteRT/TFLite 온디바이스 추론)

---

### mnn

Alibaba MNN(Mobile Neural Network) 경량 딥러닝 프레임워크 개발 레퍼런스. TensorFlow/Caffe/ONNX/PyTorch → MNN 변환, Android/iOS 통합, MNN-LLM 모바일 LLM 배포, FP16/Int8/Int4 양자화, CPU/GPU/NPU 백엔드 설정, MNN C++/Python API를 다룹니다.

### 소스 코드 관리 ($CLAUDE_CODE_TMPDIR/repo)

소스코드가 필요한 작업이 생기면 사용자에게 먼저 확인합니다. 없다면 `$CLAUDE_CODE_TMPDIR/repo/MNN@<version>`에 자동 다운로드합니다.

**환경 설치:**
```shell
bash skills/mnn/scripts/install.sh
```

**스크립트 사용 예시:**
```shell
# 모델 변환 (ONNX → MNN)
python skills/mnn/scripts/convert_model.py --input model.onnx --output model.mnn \
  --mnn-source $CLAUDE_CODE_TMPDIR/repo/MNN@3.5.0

# LLM 모델 MNN 변환 및 내보내기
python skills/mnn/scripts/export_llm.py --model Qwen/Qwen2.5-7B \
  --mnn-source $CLAUDE_CODE_TMPDIR/repo/MNN@3.5.0

# Android 빌드
bash skills/mnn/scripts/build_android.sh --abi arm64-v8a --gpu \
  --mnn-source $CLAUDE_CODE_TMPDIR/repo/MNN@3.5.0
```

**트리거 표현:**
- "MNN", "Mobile Neural Network", "MNN-LLM"
- "model conversion to MNN", "TensorFlow/ONNX → MNN"
- "FP16/Int8/Int4 quantization", "양자화"
- "Android/iOS MNN 통합"

**관련 스킬:** `qwen` (Qwen 모바일 배포), `litert` (대안 온디바이스 추론 프레임워크)

---

### gallery

Google AI Edge Gallery — 온디바이스 LLM Android/iOS 레퍼런스 앱. 모델 다운로드/관리, LLM 채팅 UI, Agent Skills 시스템 확장, CustomTask 추가, `model_allowlist.json` 수정, Jetpack Compose UI 작업을 다룹니다. 추론 백엔드로 LiteRT-LM을 사용합니다.

### 소스 코드 관리 ($CLAUDE_CODE_TMPDIR/repo)

소스코드가 필요한 작업이 생기면 사용자에게 먼저 확인합니다. 없다면 `$CLAUDE_CODE_TMPDIR/repo/gallery@<version>`에 자동 다운로드합니다.

**환경 설치:**
```shell
bash skills/gallery/scripts/install.sh
```

**트리거 표현:**
- "gallery", "ai edge gallery", "google ai edge"
- "온디바이스 앱", "model download"
- "agent skills", "custom task", "model_allowlist.json"
- "llm chat ui", "Jetpack Compose"

**관련 스킬:** `litert` (ML 추론 백엔드), `litert-lm` (LLM 실행 엔진)

---

## kws-speech-plugin

KWS 학습용 한국어 합성 데이터 생성 파이프라인 스킬 2종을 제공합니다. MeloTTS 단화자 합성부터 OpenVoice V2 다화자 클로닝까지 다루며, 결과물은 wekws 학습용 manifest 로 이어집니다.

### 설치

```shell
/plugin install kws-speech-plugin@vibe-coding-tools
```

### 스킬 한눈에 보기

| 스킬 | 카테고리 | 한 줄 설명 |
|---|---|---|
| `melotts-kws` | 합성 | MeloTTS 한국어 단화자 합성 + speed/pitch augmentation + wekws manifest 생성 |
| `openvoice-v2-kws` | 합성 | OpenVoice V2 tone color cloning으로 다화자 한국어 합성 |

### 전체 파이프라인 흐름

```
[텍스트 키워드 목록]
        │
        ▼
 melotts-kws (단화자 합성 + augmentation)
        │
        ├──────────────────────────────────┐
        ▼                                  ▼
 openvoice-v2-kws (다화자 cloning)   gemma4 ASR QA (품질 검증)
        │                                  │
        └──────────────┬───────────────────┘
                       ▼
               wekws (KWS 모델 학습)
```

---

### melotts-kws

MeloTTS(MyShell.ai) 한국어 단화자 TTS로 KWS 학습/평가용 합성 음성 데이터를 대량 생성하고, speed/pitch/noise/RIR augmentation과 wekws 호환 manifest를 함께 만드는 스킬.

### 소스 코드 관리 ($CLAUDE_CODE_TMPDIR/repo)

MeloTTS 소스코드가 필요한 작업이 생기면 사용자에게 먼저 확인합니다. 없다면 `$CLAUDE_CODE_TMPDIR/repo/MeloTTS@<version>`에 자동 다운로드합니다. venv는 `$CLAUDE_CODE_TMPDIR/venvs/melotts`에 생성됩니다.

**환경 설치:**
```shell
bash skills/melotts-kws/scripts/install.sh
```

**스크립트 사용 예시:**
```shell
# 단일 문장 합성 (테스트/데모)
python skills/melotts-kws/scripts/synthesize.py \
    --text "오케이 케이티" --output ./out/test.wav

python skills/melotts-kws/scripts/synthesize.py \
    --text "헤이 케이티" --output ./out/h.wav --speed 1.2 --sample_rate 16000

# 키워드 리스트 대량 합성
python skills/melotts-kws/scripts/batch_synthesize.py \
    --keywords examples/keywords.txt \
    --out_dir ./synth_raw \
    --sample_rate 16000 \
    --speed 1.2

# speed/pitch/noise/RIR augmentation
python skills/melotts-kws/scripts/augment_audio.py \
    --in_dir ./synth_raw \
    --out_dir ./synth_aug \
    --config examples/augment_config.yaml

# wekws manifest 생성
python skills/melotts-kws/scripts/make_wekws_manifest.py \
    --in_dir ./synth_aug \
    --out_manifest ./train.list
```

**트리거 표현:**
- "MeloTTS", "melo tts", "한국어 TTS", "TTS 합성"
- "KWS 합성 데이터", "키워드 음성 생성", "wakeword 음성 합성"
- "wekws 학습 데이터 만들기", "키워드 데이터셋 합성"

**관련 스킬:** `openvoice-v2-kws` (다화자 확장)

> **주의:** MeloTTS 한국어 모델은 단 1명의 화자(`speaker_ids['KR']`)만 지원합니다. 화자 다양성이 필요하면 `openvoice-v2-kws`를 함께 사용하세요.

---

### openvoice-v2-kws

OpenVoice V2(MyShell.ai) + MeloTTS-Korean을 결합해 AIHub 등 다화자 reference wav 풀에서 N가지 화자로 동일 키워드를 합성하는 스킬. MeloTTS 단화자 한계를 voice cloning으로 극복합니다.

**파이프라인 구조:**
```
[텍스트] ──MeloTTS-KR──▶ [base wav (단일 화자)]
                                │
[reference wav]──se_extractor─▶ [target speaker embedding]
                                │
                       OpenVoice ToneColorConverter
                                │
                                ▼
                        [cloned wav (다화자)]
```

### 소스 코드 관리 ($CLAUDE_CODE_TMPDIR/repo)

OpenVoice 소스코드가 필요한 작업이 생기면 사용자에게 먼저 확인합니다. 없다면 `$CLAUDE_CODE_TMPDIR/repo/OpenVoice@<version>`에 자동 다운로드합니다. 체크포인트는 `checkpoints_v2/`, venv는 `$CLAUDE_CODE_TMPDIR/venvs/openvoice`에 생성됩니다.

**환경 설치:**
```shell
bash skills/openvoice-v2-kws/scripts/install.sh
```

**스크립트 사용 예시:**
```shell
# 단일 문장 + 단일 reference 화자로 voice cloning 합성
python skills/openvoice-v2-kws/scripts/clone_synthesize.py \
    --text "오케이 케이티" \
    --reference /path/to/ref.wav \
    --output ./out/cloned.wav \
    --speed 1.2

# 화자 풀 → speaker embedding 사전 추출
python skills/openvoice-v2-kws/scripts/prepare_speaker_pool.py \
    --pool_dir ~/datasets/kws_speaker_pool \
    --out_embeddings ./speaker_embeddings.pt

# 키워드 × 화자 풀 → 대량 multi-speaker 합성
python skills/openvoice-v2-kws/scripts/batch_multispk_synthesize.py \
    --keywords ../melotts-kws/examples/keywords.txt \
    --speaker_embeddings ./speaker_embeddings.pt \
    --out_dir ./synth_multispk \
    --speakers_per_keyword 20 \
    --speed 1.2 \
    --manifest ./synth_multispk/manifest.csv
```

**트리거 표현:**
- "OpenVoice", "openvoice v2", "tone color cloning"
- "voice cloning", "음성 복제", "화자 복제"
- "multi-speaker 한국어 합성", "다화자 KWS 데이터"

**관련 스킬:** `melotts-kws` (base wav 생성)

---
## code-quality-plugin

코드 구조 품질을 지키는 에이전트 1종·스킬 4종·훅 5종을 제공합니다. 작성 전 설계 협의와 작성 후 구조 리뷰를 한 묶음으로 다룹니다.

### 설치

```shell
/plugin install code-quality-plugin@vibe-coding-tools
```

### 구성 한눈에 보기

| 구성요소 | 종류 | 한 줄 설명 |
|---|---|---|
| `strategic-code-reviewer` | 에이전트 | DRY·KISS·SRP·YAGNI·SoC·Naming 6원칙으로 배치·분해·중복·복잡도·네이밍을 판단 (1.0.10~: 스킬을 frontmatter `skills:` 로 미리 로드, Skill 도구 없음 — 스킬 목록 약 14k 토큰 절감 · 1.0.19~: 프롬프트 요청 상한 준수, 넘을 것 같으면 범위를 좁혀 「미확인」 보고) |
| `strategic-code-reviewer` | 스킬 | 6원칙 판정 기준, 오탐 필터, 우선순위 등급, 보고 형식 |
| `cpp-convention` | 스킬 | C++17 동시성 패턴, NDK r25 전제, include 순서, `compile_commands.json` |
| `lint-test-policy` | 스킬 | 언어별 lint 도구, 테스트 케이스 요건, 세션 연속성 절차 |
| serena-first | 훅 | 재귀 `grep`/`rg` 실행 시 Serena 우선 안내를 사용자 화면·모델 컨텍스트 2채널로 전달 (`PreToolUse`) |
| `review-diff` | 스킬 | diff 리뷰 보고 형식 — 심각도·file:line·근거, 테스트 단언 점검, 재리뷰 대조, 판정(GO·GO-with-fixes·BLOCK) |
| venv-guard | 훅 | 프로젝트에 `.venv` 가 있는데 시스템 python 으로 pytest 실행 시 거부 — 따옴표 속 `|`·heredoc 본문은 명령으로 보지 않음(1.0.18~) (`PreToolUse`, 검증: `hooks/test_venv_guard.sh`) |
| pkill-guard | 훅 | `pkill -f`·`pgrep -f` 패턴이 자기 명령줄에 매칭되면 거부하고 대괄호 대체 패턴 제시 (`PreToolUse`, 검증: `hooks/test_pkill_guard.sh`) |
| root-find-guard | 훅 | 루트(`/`)나 sshfs 등 네트워크 마운트의 상위 경로에서 시작하는 `find` 를 거부 — `-xdev`·`-mount` 는 통과 (1.0.14~, `PreToolUse`, 검증: `hooks/test_root_find_guard.sh`) |
| unset-var-path-guard | 훅 | 비어 있을 변수로 시작하는 쓰기 경로를 거부 — 대입되지 않은 `> $TMPDIR/x`(→ `/x`), `&` 로 끝난 목록에서만 대입된 `S=… && cmd & … > $S/x` (1.0.17~, `PreToolUse`, 검증: `hooks/test_unset_var_path_guard.sh`) |

### 사용 흐름

```
[새 함수·클래스·모듈을 만들려 함]
        │
        ▼
 strategic-code-reviewer (설계 협의 모드)
   ① 이미 있는가  ② 정말 필요한가(YAGNI)
   ③ 어디에 두는가(SoC)  ④ 어떻게 쪼개는가(SRP)
        │
        ▼
     [구현]  ←─ cpp-convention / lint-test-policy 참조
        │
        ▼
 strategic-code-reviewer (구현 리뷰 모드)
   6원칙 스캔 → 오탐 제거 → 우선순위 부여
        │
        ▼
   [lint · test 검증]
```

- 에이전트는 소스를 직접 수정하지 않습니다. 판단만 돌려주며 구현·수정은 메인 세션에서 합니다.
- 버그·보안 취약점 탐지는 이 플러그인의 목적이 아닙니다. `/code-review`·`/security-review` 를 씁니다.
- `cpp-convention`·`lint-test-policy` 는 전역 `~/.claude/CLAUDE.md` 의 상세판입니다. CLAUDE.md 에는 핵심 규약만 두고 상세는 이 스킬을 진실 원천으로 삼아 내용이 어긋나는 것을 막습니다.

### serena-first 훅

`grep -r` / `grep -R` / `grep --include` / `rg` 실행을 감지해 Serena 심볼 검색을 먼저 검토하도록 안내합니다(`PreToolUse`). **차단하지 않습니다** — 정의 찾기는 `find_symbol`, 참조 추적은 `find_referencing_symbols`(grep 으로 대체 불가), 파일 구조는 `get_symbols_overview` 가 정확합니다.

- 안내는 **두 채널로 동시에** 나갑니다. `systemMessage` 는 사용자 화면에만 표시되고, `hookSpecificOutput.additionalContext` 는 모델 컨텍스트에만 주입됩니다 — 도구를 고르는 주체가 모델이므로 안내 본문(도구 선택·도구 검색 방법)은 후자가 본채널입니다.
- 1.0.20 부터 **Serena 플러그인이 켜져 있고(`enabledPlugins`), 주 대화이고, 그 세션의 첫 안내일 때만** 나갑니다. 서브에이전트에는 내지 않고, 문맥 압축으로 안내가 사라져도 다시 내지 않습니다. 세션 표식은 임시 폴더의 `claude-serena-first-<uid>/` 에 남습니다.
- 모델용 문구는 **사실 서술**로 씁니다 — 명령형은 프롬프트 인젝션 방어에 걸려 컨텍스트로 쓰이지 않고 사용자에게 노출됩니다.
- 줄 수 상한은 **모델 5줄·사용자 3줄**로 채널마다 다릅니다. `secure-coding-hint` 훅의 "두 채널 모두 5줄"과 값이 다른데, 훅별 상한이 다른 것은 정상입니다 — 사용자 화면에는 도구 페이로드를 싣지 않기 때문입니다.
- `permissionDecision` 은 출력하지 않습니다 — matcher 가 `Bash` 라 `"allow"` 를 내면 **모든 Bash 호출의 권한 프롬프트가 사라집니다.** "차단하지 않음"은 "권한 확인을 건너뜀"이 아닙니다.

serena 인덱스 밖(외부 저장소, `site-packages`)이거나 비코드 파일(로그·JSON·바이너리)이면 grep 이 정당합니다. 해당하면 이유를 한 줄 밝히고 진행하면 됩니다.

---

## research-plugin

근거 확보가 목적인 조사 전문 에이전트 3종과 영상 자료 조사 스킬 1종을 제공합니다. 세 에이전트 모두 **없는 근거를 만들어내지 않는 것**을 최우선 규율로 삼으며, 확인한 것과 미확인을 구분해 보고합니다.

### 설치

```shell
/plugin install research-plugin@vibe-coding-tools
```

### 영상 자료 조사 스킬

유튜브 강의 같은 영상을 조사해 캡처와 쉬운 설명이 담긴 노션 문서로 정리합니다. 캡처 후보를 먼저 보여 주고, 쓸 컷을 확인받은 뒤 문서를 씁니다.

```shell
/research-plugin:video-research https://www.youtube.com/watch?v=<영상 ID>
```

- 흐름: 자막·화면 확인 → 캡처 후보 HTML → 컷 선택 → 노션 문서 작성("검토 중")
- 필요한 것: 내장 브라우저, 노션 커넥터, `python3`(표준 라이브러리만 사용)
- 저장 위치: 스킬 안의 `references/research-targets.md` 에서 관리합니다. 노션 목록을 이름으로 찾으므로, 다른 컴퓨터에서도 같은 노션 계정만 연결하면 됩니다(1.0.3)
- 검증: `plugins/research-plugin/skills/video-research` 에서 `env -u PYTHONPATH python3 -m unittest discover -s scripts/tests -t scripts`

### 에이전트 한눈에 보기

| 에이전트 | 대상 | 한 줄 설명 |
|---|---|---|
| `quantization-literature-surveyor` | 논문 | 양자화·모델 압축 문헌을 원문까지 열어 직접 인용문을 확보하고 `[인용확정]`/`[미검증]` 을 구분 표기 |
| `patent-prior-art-researcher` | 특허 | 특허 DB 를 검색해 문헌번호·출원인·청구범위를 확인하고 발명 후보별 저촉 위험을 판정 |
| `reference-impl-comparator` | 외부 구현 | llama.cpp·transformers·ggml 등 레퍼런스 소스를 읽어 우리 구현과 대조하고 이식 힌트를 추출 |

### 선택 기준

- 논문 근거가 필요하면 → `quantization-literature-surveyor`
- 직무발명 신고서·출원 준비라면 → `patent-prior-art-researcher`
- "llama.cpp 는 어떻게 하는지" 가 궁금하면 → `reference-impl-comparator`
- MNN **내부** 구조 조사는 이 플러그인이 아니라 `on-device-ai-plugin` 의 `mnn-source-inspector` 를 씁니다

세 에이전트 모두 보고서 전문을 최종 응답으로 돌려줍니다. 백그라운드 실행 시에는 결론 한 줄을 `SendMessage({to: "main"})` 로 먼저 보내 메인 대화가 종료를 모른 채 대기하지 않게 하고, agent teams 팀원으로 실행될 때는 `SendMessage({to: "team-lead"})` 로 전문을 보냅니다.

---

## secure-coding-plugin

한국 전자정부 소프트웨어 개발보안(시큐어코딩) 공식 가이드 6종을 근거로 한 국내 기준 레퍼런스 스킬 5종에, OWASP 국제표준을 근거로 국내 기준의 공백을 보완하는 스킬 2종(모바일 — MASVS v2.1.0 / MASWE v1.0.0 / MASTG v2.0.0, 웹·API — ASVS 5.0.0)을 더한 스킬 7종과 시큐어코딩 리뷰 에이전트 1종, 국내 기준 공백 영역 API 를 감지해 점검을 권하는 훅 1종을 제공합니다. 코드 진단/리뷰, 안전한 코드 작성, 검증 절차 대응에 사용합니다.

### 설치

```shell
/plugin install secure-coding-plugin@vibe-coding-tools
```

### 스킬 한눈에 보기

| 스킬 | 용도 | 근거 문서 |
|---|---|---|
| `secure-coding-kr` | 허브 — 보안약점 진단기준·진단절차, 오탐 판별 | 소프트웨어 보안약점 진단가이드(2021, 612p) |
| `secure-coding-java` | Java/Android 취약→안전 코드 패턴, 착시 조치 판별 | 시큐어코딩(Java) 교안 + Android-JAVA 시큐어 코딩 가이드(2판) |
| `secure-coding-c` | C/C++ 위험함수 매핑, 메모리·정수 안전성 | C 시큐어 코딩 가이드(3판, 222p) |
| `mobile-app-verify` | 전자정부 앱 소스코드 검증 절차·기준 | 모바일 전자정부서비스 앱 소스코드 검증 가이드라인(2021) |
| `crypto-policy-kr` | 암호 알고리즘·키 길이·유효기간 판정 | 암호 알고리즘 및 키 길이 이용 안내서(2018) |
| `owasp-masvs` | 국내 기준 공백 보완 — 모바일 앱 보안 국제표준 (제도 판정 근거 아님) | OWASP MASVS v2.1.0 / MASWE v1.0.0 / MASTG v2.0.0 |
| `owasp-asvs` | 국내 기준 공백 보완 — 웹·API 보안 검증 국제표준 (제도 판정 근거 아님) | OWASP ASVS 5.0.0 |

### 에이전트

| 에이전트 | 동작 모드 | 한 줄 설명 |
|---|---|---|
| `secure-coding-reviewer` | 진단 / 오탐 판정 / 조치 검토 | SW 보안약점 진단원 관점에서 코드를 진단하고 기준번호·CWE·원문 페이지를 병기해 보고서 기재 가능한 판정을 돌려줌 |

보안약점 진단, 정적분석 결과의 오탐/정탐 판정, 보완조치가 착시 조치(반려 대상)인지 확인이 필요할 때 호출합니다. 허브 `secure-coding-kr` 의 라우터 표에 따라 언어·맥락별 판정 기준 스킬을 로드해 쓰며, 코드를 대신 수정하지 않고 보고서 전문을 최종 응답으로 돌려줍니다. **대상 언어는 Java/JSP/Android 와 C/C++ 양쪽입니다** — C/C++ 는 `secure-coding-c` 를 로드해 메모리 버퍼 오버플로우·포맷 스트링·해제 후 사용·취약한 API 를 다루며, NDK 네이티브 모듈도 범위입니다. 다만 보고서 기재값(기준번호·공식 약점명·CWE)의 정본은 49개 기준이고, **C 가이드 58개 체계의 CWE 는 보고서 기재용이 아닙니다** — 두 체계는 번호·명칭·CWE 가 모두 별개입니다. 오탐 판정이 판단 결정적 작업이므로 실행 모델은 `model: opus` 로 고정되어 있습니다(v1.0.2).

국내 기준번호·CWE 기재가 필요 없는 일반 보안 리뷰는 `/security-review`, 버그 탐지는 `/code-review`, 구조 품질 리뷰는 `code-quality-plugin` 의 `strategic-code-reviewer` 를 씁니다.

### secure-coding-hint 훅

Edit/Write 로 쓰인 코드에서 **국내 49개 기준이 덮지 못하는 공백 영역**의 보안 API 를 감지해 OWASP 스킬 점검을 권합니다(`PostToolUse`). **차단하지 않고 경고만** 하며, 판정은 스킬에 위임합니다 — 훅은 "지금 점검하라"는 트리거만 담당합니다.

| 탐지 대상 | 안내 스킬 · 컨트롤/요구사항 ID |
|---|---|
| WebView 설정 (`addJavascriptInterface` 등) | `owasp-masvs` · MASVS-PLATFORM-2 / MASWE-0033~0035 |
| 생체인증 (`BiometricPrompt` 등) | `owasp-masvs` · MASVS-AUTH-2 / MASWE-0020~0022 |
| 인증서 피닝·TLS (`CertificatePinner`·`TrustManager` 등) | `owasp-masvs` · MASVS-NETWORK-2 / MASWE-0028 |
| JWT (`io.jsonwebtoken` 등) | `owasp-asvs` · ASVS V9(Self-contained Tokens) |
| OAuth·OIDC (`code_verifier`·`PKCE` 등) | `owasp-asvs` · ASVS V10(OAuth and OIDC) |
| 브라우저 보안 헤더 (`Content-Security-Policy` 등) | `owasp-asvs` · ASVS V3(Web Frontend Security) |

- 확장자 화이트리스트(`.java`·`.kt`·`.kts`·`.xml`·`.gradle`·`.json`·`.js`·`.ts`)와 테스트·샘플 경로 제외, 행 선두 주석 제외로 오탐을 억제합니다. 특히 `.md` 를 통과시키지 않아 이 플러그인 스킬 문서의 취약 예시 코드에 자기 경고를 쏘지 않습니다.
- 국내 기준이 대응하는 영역(SQL 인젝션·XSS 등)은 훅 대상이 아닙니다 — `secure-coding-java` 등 기존 스킬 소관입니다. 훅 메시지는 "국내 원문 미기재 — 현행 점검 권장(구속력 없음)"을 병기해 제도 판정과 기술 권고를 분리합니다.
- 경고는 **두 채널로 동시에** 나갑니다. `systemMessage` 는 사용자 화면에만 표시되고, `hookSpecificOutput.additionalContext` 는 Claude 컨텍스트에만 주입됩니다 — 둘은 대체재가 아니라 수신자가 다른 별개 채널이라, 한쪽만 내면 상대에게 닿지 않습니다. 스킬 로드를 유도하려면 `additionalContext` 가 필요합니다.
- 모델용 문구는 **사실 서술**로 씁니다 — 명령형은 프롬프트 인젝션 방어에 걸려 컨텍스트로 쓰이지 않고 사용자에게 노출됩니다.
- 메시지는 두 채널 모두 항상 5줄 이내입니다 — 동시 매칭이 3건을 넘으면 초과분을 건수로 접습니다.
- 커버리지 한계가 셋 있어 **훅이 조용하다고 점검이 끝난 것이 아닙니다**: ① 정규식은 존재하는 문자열만 잡으므로 `FLAG_SECURE` 미설정처럼 **부재가 취약점인 항목**은 구조적으로 탐지할 수 없습니다. ② `Bash` 명령이나 외부 프로세스가 파일을 고치면 `Edit`·`Write` matcher 의 `PostToolUse` 훅은 발동하지 않습니다. ③ **C/C++ 는 검사 대상이 아닙니다** — 아래 참조.
- **C/C++ 가 훅 대상이 아닌 이유** (2026-09-18 기준 경계 판정): 누락이 아니라 "공백 영역만" 원칙의 귀결입니다. 자체 암호 알고리즘은 **기준21**(CWE-327, p.330), `rand`/`srand` 키 생성은 **기준25**(CWE-330, p.364 — C `rand()` 를 직접 지명), JNI 자원 누수·Null 역참조·버퍼 복사는 **기준40**(p.445)·**39**(p.433)·**16**(p.303)이 각각 덮는 **국내 대응 영역**이라 `secure-coding-c` 소관입니다. 국내 3개 체계가 모두 침묵하는 유일한 네이티브 영역은 MASVS-RESILIENCE-4(MASWE-0064·0065 디버거·동적분석 탐지 **미구현**)인데 전부 **부재형**이라 한계 ①에 걸려 정규식으로 잡히지 않습니다 — 확장자를 열어도 넣을 패턴이 없습니다. **NDK C/C++ 진단은 훅이 아니라 `secure-coding-reviewer` 에이전트**를 쓰십시오(`secure-coding-c` 를 로드해 정식 지원합니다).

### 설계 특징 — 원문 근거와 현행 모범사례의 분리 병기

이 플러그인은 **원문 근거와 현행 모범사례를 분리해 병기**합니다. 각 항목은 `❌ 취약 코드 → ✅ 권장(현행 모범사례) → 📋 원문 근거(페이지)` 3단 구조입니다.

- **✅ 현행 권고**가 주된 권고입니다. 원문이 낡은 경우(예: 2011년 가이드의 `java.util.Random` 권고) 현행 표준(`SecureRandom`)을 제시하고 출처(NIST/OWASP/CERT)를 명시합니다.
- **📋 원문 근거**는 제도 대응용입니다. 전자정부 앱 검증 등 형식 절차에서는 "어느 문서 몇 페이지가 근거인가"를 정확히 인용해야 하며, 반대로 원문에 없는 항목을 그 문서 근거로 지적하면 안 되기 때문입니다.

또한 각 스킬에는 **원문 범위 밖 항목을 명시하는 절**이 별도로 있어, 원문에 없는 내용을 원문 근거로 과잉 지적하는 일을 방지합니다.

**핵심 수치:**
- 분석·설계단계 보안설계 기준 **20개**, 구현단계 보안약점 **49개** (2021 개정판 — 2019년 이전 판의 47개와 구분)
- C 가이드 3판 보안약점 **58개**, 위험함수→대체함수 매핑 **40건**
- 모바일 앱 검증기준 **51개** (소스코드 보안약점 26 + 기능 보안취약점 FV-1~FV-9 세부 25)
- 암호 권고 기본선 **보안강도 112비트 이상**, 장기(2030년 이후) 사용 시 **128비트 / RSA 3072비트 이상**
- OWASP 국제표준 보완 — MASVS 컨트롤 **24개** / MASWE 약점 **78개** / MASTG-TEST **292개** (CC BY-SA 4.0, 2026-09-17 조회)
- OWASP ASVS 5.0.0 — **17챕터 345요구사항**(L1 70 · L2 183 · L3 92), 그중 국내 설계단계 기준 대응이 전무한 **공백 7챕터 144요구사항** (CC BY-SA 4.0, 2026-09-17 조회)

---

### secure-coding-kr

행정안전부·KISA 「소프트웨어 보안약점 진단가이드」(2021.11 개정판, 총 612페이지) 기반의 허브 스킬. 분석·설계단계 보안설계 기준 20개와 구현단계 보안약점 49개(2019년 이전 판의 47개와 구분)의 진단기준·진단절차를 다루고, 작업 성격에 따라 나머지 4개 스킬로 분기합니다.

**주요 내용:**
- 스킬 라우터 — 언어/작업별로 어떤 스킬로 갈 것인가
- 분석·설계단계 기준 20개 / 구현단계 보안약점 49개 대분류별 개관 (CWE 매핑, 페이지 근거)
- 진단 절차 (착수 → 진단 → 보고 → 종료 / 1차 → 제거 → 2차 → 종료)
- 진단 수행 방법과 오탐(False Positive) 판별
- 원문 편집 오류 주의 사항

**트리거 표현:**
- "보안약점", "보안약점 진단", "소프트웨어 개발보안"
- "시큐어코딩", "진단가이드", "SW 보안약점 진단원"
- "설계단계 보안설계 기준", "구현단계 보안약점", "CWE"

**references:** `design-phase-20.md` (설계 기준 20개 전수), `weakness-49.md` (구현 보안약점 49개 전수)

**관련 스킬:** `secure-coding-java`, `secure-coding-c`, `mobile-app-verify`, `crypto-policy-kr`

---

### secure-coding-java

Java/Android 시큐어코딩 및 SW 보안약점 진단원 관점의 취약→안전 코드 패턴 레퍼런스. 「SW 보안약점 진단원 관점의 시큐어코딩 · Java」 교안(2026, 주력 근거)과 행안부/KISA 「Android-JAVA 시큐어 코딩 가이드(2판)」(2011, 원전)를 발행 시점을 구분해 병기합니다.

**주요 내용:**
- 진단 관점의 핵심 원칙 (Source → 흐름 → Sink, 시프트 레프트)
- 주제별 취약→안전 코드 패턴 (SQL 인젝션, XSS, 경로 조작, 접근통제 등)
- 착시 조치(반려 대상) 패턴 판별 — 이 스킬의 핵심
- Android 특화 항목 (2011 가이드 원전)
- 원문의 시대 지연 항목과 현행 대체 권고, Java 진단 체크리스트

**트리거 표현:**
- "Java 시큐어코딩", "Java 보안약점"
- "SQL 인젝션", "PreparedStatement", "XSS"
- "하드코딩 비밀번호", "SecureRandom"
- "Android 시큐어코딩", "android:exported", "sharedUserId"

**references:** `java-patterns.md` (교안 코드 스니펫 전수), `android-java-2011.md` (2011 가이드 원전)

**관련 스킬:** `secure-coding-kr` (진단기준 허브), `secure-coding-c`, `mobile-app-verify`, `crypto-policy-kr`

---

### secure-coding-c

행정안전부/KISA 「C 시큐어 코딩 가이드(3판)」 보안약점 58개(7개 유형) 기반 C/C++ 시큐어코딩 레퍼런스. 위험 함수 → 안전한 대체 함수 매핑 40건과 메모리·정수 안전성을 다루며, 원문 권고가 현행 기준에 미달하는 경우(`strcpy→strncpy` 등)를 구분해 현행 권장을 제시합니다.

**주요 내용:**
- 위험 함수 → 안전한 대체 함수 매핑 (40건, 현행 기준 함정 경고 포함)
- 유형별 보안약점 58개 개관
- 핵심 항목 심층 (❌ 취약 / ✅ 현행 권장 / 📋 원문 근거 3단 구조)
- 원문 범위 밖 — 현행 필수 점검 (ASan, 컴파일러 하드닝 등)
- C 진단 체크리스트 (grep 패턴)

**트리거 표현:**
- "C 시큐어코딩", "C 보안약점 58개"
- "버퍼 오버플로", "strcpy", "gets", "위험 함수"
- "use after free", "double free", "정수 오버플로"
- "race condition", "TOCTOU", "CERT C"

**references:** `weakness-58.md` (보안약점 58개 전수), `c-code-patterns.md` (코드 패턴 전수)

**관련 스킬:** `secure-coding-kr` (진단기준 허브), `secure-coding-java`, `crypto-policy-kr`

---

### mobile-app-verify

행정안전부·KISA 「모바일 전자정부서비스 앱 소스코드 검증 가이드라인」(2021.10) 기반, 전자정부 앱을 KISA에 소스코드 검증 신청할 때의 검증 절차·검증기준 레퍼런스. 검증기준 51개(소스코드 보안약점 26 + 기능 보안취약점 FV-1~FV-9 세부 25)를 다룹니다.

**주요 내용:**
- 검증 절차 흐름 (제출물 준비·신청 → 소스코드 검증 → 보완조치 확인 → 배포)
- 검증기준 51개 한눈에 보기
- 모바일 특화 점검 포인트 (앱 위변조, 루팅/탈옥 탐지, 난독화 등)
- 점검 체크리스트, 주의사항 / 문서 미기재 항목

**트리거 표현:**
- "모바일 전자정부", "전자정부 앱", "앱 소스코드 검증"
- "기능 보안취약점", "FV-", "소스코드 보안약점 26개"
- "앱 위변조", "루팅 탐지", "난독화", "ProGuard"
- "KISA 앱 검증 신청", "보안명세서", "보완조치내역서"

**references:** `procedure.md` (검증 절차 상세), `verification-criteria.md` (검증기준 상세)

**관련 스킬:** `secure-coding-kr` (진단기준 허브), `secure-coding-java` (Java/Android 구현), `crypto-policy-kr` (중요정보 암호화 검증), `owasp-masvs` (국내 기준으로 지적할 수 없는 영역의 국제표준 보완 — 방향 반대 항목 주의)

---

### crypto-policy-kr

KISA 「암호 알고리즘 및 키 길이 이용 안내서」(2018) 기반 암호 알고리즘·키 길이·유효기간 판정 레퍼런스. 기본선은 **보안강도 112비트 이상**, 2030년 이후까지 쓸 공개키 암호는 **128비트 강도 = RSA 3072비트 이상**을 권고합니다.

**주요 내용:**
- 보안강도별 권고 키 길이 종합표 / 권고 암호 알고리즘 (SEED, ARIA, LEA 등 국산 포함)
- SHA-1, HAS-160 용도별 사용 가능 여부 정밀 판정 (과잉 지적 방지)
- 암호키 유효기간 (NIST SP 800-57 기반)
- 선택 가이드(의사결정)와 코드 진단용 빠른 판정 체크리스트
- 현행 모범사례 — 안내서 범위 밖 보완 권고 (운영모드·IV·KDF·난수 생성 등)

**트리거 표현:**
- "암호 알고리즘", "키 길이", "보안강도"
- "SEED", "ARIA", "LEA", "KCDSA", "국산 암호"
- "RSA 키 길이", "SHA-1 사용 가능"
- "안전성 유지기간", "암호키 유효기간"

**references:** `algorithm-tables.md` (알고리즘·키 길이 표 전수)

**관련 스킬:** `secure-coding-kr` (진단기준 허브), `secure-coding-java` (Java 암호 API), `secure-coding-c` (C/C++ 암호 구현), `mobile-app-verify` (중요정보 암호화 검증)

---

### owasp-masvs

OWASP **MASVS v2.1.0**(8카테고리 24컨트롤) / **MASWE v1.0.0**(약점 78개) / **MASTG v2.0.0**(TEST 292) 기반 모바일 앱 보안 국제표준 레퍼런스(CC BY-SA 4.0, 2026-09-17 조회). OWASP MAS 생태계 전체를 담은 레퍼런스가 아니라 **국내 기준의 공백을 메우는 보완재**로, 「모바일 전자정부서비스 앱 소스코드 검증 가이드라인」을 근거로는 지적할 수 없는 영역 **확정 6건**(NETWORK-2 인증서 피닝 · PLATFORM-2 WebView · PLATFORM-3 화면캡처·알림·오버레이 · RESILIENCE-4 디버거/후킹 탐지 · AUTH-2 생체인증 · AUTH-3 Step-up 인증)과 **재분류 여지 2건**(PRIVACY-2·PRIVACY-3)을 중심으로 다룹니다. 기존 5종과 달리 **제도 판정 근거가 아니므로**, 이 스킬을 근거로 지적할 때는 출처를 OWASP MASVS/MASWE 로 밝히고 "구속력 없음"을 병기합니다.

> ⚠️ **방향 반대 경고**: `mobile-app-verify` 의 FV-5.1(루팅·탈옥을 유발하는 기능 금지)과 MASWE-0051(루팅·탈옥 탐지 구현 의무)은 같은 단어를 쓰면서 점검 방향이 정반대입니다 — 두 기준을 혼용하면 오판이 됩니다.

**주요 내용:**
- MASVS 8카테고리 24컨트롤 총괄과 MAS 프로파일(L1/L2/R/P) 선택 가이드
- `mobile-app-verify` 와의 경계 — 방향 반대 항목(FV-5.1 ↔ MASWE-0051) 오판 방지 규칙
- 국내 기준으로 지적할 수 없는 영역 확정 6건 + 재분류 여지 2건 (이 스킬의 핵심 부가가치)
- 추적 체인(MASVS → MASWE → MASTG-TEST → DEMO)과 소스 저장소 역참조 검색법
- MAS Checklist 폐지(2026-07) 이후의 대체 점검 워크플로

**트리거 표현:**
- "MASVS", "MASTG", "MASWE", "모바일 앱 보안 국제표준"
- "인증서 피닝", "WebView 보안", "탭재킹"
- "Play Integrity", "App Attest", "앱 어테스테이션"

**references:** `masvs-24-controls.md` (24컨트롤 전수 — ID·원문·연결 MASWE), `maswe-78.md` (MASWE-0001~0078 전수 색인), `mastg-structure.md` (MASTG 구성요소별 규모·상태 실측), `masvs-gap-vs-mobile-app-verify.md` (국내 51항목 ↔ 24컨트롤 전수 매핑)

**관련 스킬:** `mobile-app-verify` (국내 제도 판정 — 방향 반대 항목 주의), `secure-coding-kr` (진단기준 허브), `secure-coding-java` (Java/Android 구현), `crypto-policy-kr` (암호 알고리즘·키 길이), `owasp-asvs` (웹·API 국제표준 — 자매 스킬)

---

### owasp-asvs

OWASP **ASVS 5.0.0**(17챕터 345요구사항 — L1 70 · L2 183 · L3 92) 기반 웹·API 애플리케이션 보안 검증 국제표준 레퍼런스(릴리스 2025-05-30, 공식 한국어 PDF 103p, CC BY-SA 4.0, 2026-09-17 조회). ASVS 전체를 담은 레퍼런스가 아니라 **국내 기준의 공백을 메우는 보완재**로, 국내 설계단계 20개 기준에 대응 항목이 전무한 **공백 7개 챕터 144요구사항**(V3 웹 프런트엔드 31 · V4 API·웹서비스 16 · V9 Self-contained Tokens/JWT 7 · V10 OAuth·OIDC 36 · V13 Configuration 21 · V15 Secure Coding·Architecture 21 · V17 WebRTC 12)을 중심으로 다룹니다. `owasp-masvs` 와 같이 **제도 판정 근거가 아니므로**, 이 스킬을 근거로 지적할 때는 출처를 OWASP ASVS 5.0.0 요구사항 ID 로 밝히고 "구속력 없음"을 병기합니다.

> ⚠️ **정면 충돌 경고**: ASVS **V6.2.5**(L1)는 비밀번호의 문자 종류 **조합 규칙 자체를 금지**하지만, 국내 관행은 문자종류 조합을 강제합니다 — 두 문서가 서로 반대 방향을 요구하는 직접 충돌이므로, 제도 판정은 국내 기준을 따르고 V6.2.5 를 국내 기준 맥락의 조치 근거로 쓰면 안 됩니다.

**주요 내용:**
- 17챕터 345요구사항 총괄과 L1/L2/L3 레벨 재정의(위험 감소 + 구현 노력 기준 — 4.0.3 통념 금지)
- 4.0.3 → 5.0.0 마이그레이션 경고 — 286개 중 11개만 무변경 생존, 109개(38%) 제거, V1 Architecture 삭제와 기호 재사용 함정, L1 46%→20%
- 국내 설계단계 20개(SR1-1~SR4-1) ↔ ASVS 챕터 대응과 공백 7개 챕터 144요구사항 (이 스킬의 핵심 부가가치)
- 국내 기준과 정면 충돌하는 비밀번호 정책(V6.2.5 조합 규칙 금지 · V6.2.10 정기 변경 강제 금지) 판정 규칙
- 태그 `v5.0.0` 고정 조회(flat.json)와 지적 서술 템플릿·점검 체크리스트

**트리거 표현:**
- "ASVS", "JWT 검증", "OAuth", "OIDC"
- "CSP", "CORS", "SameSite", "SRI"
- "WebSocket 보안", "GraphQL 보안", "SBOM"

**references:** `asvs-17-chapters.md` (17챕터 색인 + 국내 공백 7개 챕터의 요구사항 수준 수록), `asvs-sr20-mapping.md` (국내 설계단계 20개 ↔ ASVS 챕터 대응표 — SR 번호별 20행 + 역방향 공백 요약)

**관련 스킬:** `owasp-masvs` (모바일 앱 국제표준 — 자매 스킬), `secure-coding-kr` (진단기준 허브 — 제도 판정), `secure-coding-java` (Java/JSP 구현), `crypto-policy-kr` (암호 알고리즘·키 길이)

---

## project-board

프로젝트 현황판 mod 입니다. Claude Code 오른쪽 패널에 탭 4개를 띄웁니다. 무엇을 읽을지는 프로젝트마다 `.claude/project-board.json` 한 파일로 정하므로 특정 프로젝트에 묶이지 않습니다.

| 탭 | 내용 |
|---|---|
| 개발 현황 | 로드맵 JSON 의 트랙별 진행률(말단 항목 기준)·남은 예상, 남은 작업 표(예상 소요·합계), 전체 단계 표, ▶ 현재 단계·진행 중·다음 착수 가능 항목 |
| 용어 | 답변이 끝날 때마다 대화에 나온 개발용어를 위로 올려 뜻과 함께 표시. 기본 용어 + 프로젝트 용어 |
| 결정 | 현재 결정된 내용 / 앞으로 결정해야 할 내용 / 지난 결정 — 문서의 결정 표(HTML·Markdown)를 정규식 규칙으로 분류 |
| 변경 | 세션 시작 대비 변화. 현황: 로드맵 전 항목(하위 포함)의 상태 변화·추가·삭제, 결정 항목의 추가·삭제·분류 이동·내용 변경(출처+ID 기준). 파일(git): 새 커밋, 변경 파일(추적·미추적), "세션 시작 전부터 변경" 구분 |

### 설치

```shell
/plugin install project-board@vibe-coding-tools
```

설치 뒤 새 세션에서 `/project-board` 로 엽니다. 설정 파일이 있는 프로젝트에서는 세션 시작 때 저절로 열립니다(터미널 폭 144열 이상일 때 옆 패널로). 설정 파일이 없으면 패널에 예시 설정을 보여 줍니다.

| 명령 | 동작 |
|---|---|
| `/project-board`, `/project-board on` | 문서를 다시 읽고 패널 열기 |
| `/project-board off` | 패널 닫기. 이번 세션만 적용되며 상태 파일은 없고, 다음 세션에서는 다시 자동으로 열림. 닫기 표시·키로 직접 닫아도 같음 |

인자는 대소문자·앞뒤 공백을 가리지 않습니다. 그 밖의 인자는 패널을 건드리지 않고 사용법만 알려 줍니다.

**패널 밖 요약**: 설정 파일이 있으면 footer 에 `▦ M3 · 7/12 · 미결 2`(현재 단계 · 전체 완료/전체 · 미결 수)를 늘 붙입니다. 패널을 닫은 상태에서는 프롬프트 위에 제목·현재 단계·진행 중·미결 수 한 줄을 보여 줍니다.

**변화 알림**: 답변이 끝나 문서를 다시 읽었을 때 로드맵 상태 변경, 결정 필요 항목 추가, 결정됨(결정 필요 → 현재 결정)을 toast 로 알립니다(최대 3줄, 넘치면 "외 N건"). 처음 읽을 때와 소스를 읽지 못했거나 비었을 때는 알리지 않습니다.

**남은 작업과 예상 소요**: 개발 현황 탭에 완료가 아닌 말단 항목을 진행 → 착수 가능 → 그 밖 → 보류·결정 필요 순으로 보여 줍니다(같은 묶음은 로드맵 순서, 행 수 제한 없음). 제목 줄에 건수·예상 합계·미기재·해석 불가 수를, 트랙 표의 "남은 예상" 열에 트랙별 합계를 붙입니다. 상태 칸의 "착수 가능"은 "다음 착수 가능" 줄과 같은 규칙(선행 완료 + 상위 없음 또는 상위 진행 중)입니다. 예상 소요는 로드맵 항목의 선택 필드 `estimate` 에서 읽습니다. 미기재는 `—`, 해석할 수 없는 값은 `⚠ 원문` 으로 표시하고 합계에서 뺍니다. 상위(하위가 있는) 항목의 `estimate` 는 하위와 이중으로 세지 않도록 무시하고 패널 위에 노란 주의 줄로 알립니다(변경 비교·알림은 그대로 동작).

**다시 읽기 생략**: 답변 끝에는 설정·소스 파일의 수정 시각·크기가 이전과 같으면 다시 파싱하지 않고 갱신 시각만 바꿉니다. 새로고침(`r`)·`/project-board`·세션 시작은 늘 다시 읽습니다.

**변경 탭의 기준**은 대화 시작 시점입니다. 새 프로세스로 시작하거나 `claude --resume` 으로 재개하면 그 시점이 기준이 되고, 같은 프로세스 안에서 `/clear` 를 하거나 세션을 재개해 새 대화가 되면 그 시점으로 기준·"이번 대화에 나온 용어"를 다시 잡습니다(`classic.SessionStart` 의 `clear`·`resume`). 같은 대화에서 `session.start` 가 다시 불려도 기준은 바뀌지 않습니다. `/clear` 는 패널을 열거나 닫지 않으며, 끈 상태(`off`)는 `/clear` 뒤 엔진의 실제 패널 상태(열려 있는지)로 다시 맞춥니다. 현황 비교는 읽는 소스의 구성이 바뀌거나(설정 변경·이름 변경) 행이 있던 소스가 비면 삭제로 보이는 것을 막으려고 "비교 불가" 로 표시합니다. git 은 기준 HEAD 가 현재 HEAD 의 조상일 때만 새 커밋을 셉니다(브랜치 전환·rebase 면 "HEAD 이동" 으로 표시). 시작 때 변경돼 있던 파일을 되돌리거나 커밋하면 "지금은 깨끗한 파일" 로 보입니다.

**git 실행 비용**: 이 플러그인은 전역 활성이므로, 답변이 끝날 때마다(그리고 세션 시작·새로고침·`on` 때) 설정 파일(`.claude/project-board.json`)이 있고 패널을 끄지 않은 저장소에서만 `git`(읽기 전용, 호출당 20초 제한)을 실행합니다. 설정 파일이 없는 저장소와 `off`(직접 닫은 경우 포함) 상태에서는 실행하지 않습니다. 설정 파일이 없거나 문서를 읽지 못해 기준을 못 잡으면 "비교 불가" 로 표시합니다. 파일 항목은 `git` 을 읽기 전용으로 실행하며(`--no-optional-locks`), git 저장소가 아니면 "해당 없음", git 실패는 오류 문구로 보여 줍니다. 시각은 모두 로컬 시간입니다.

### 설정 `.claude/project-board.json`

```json
{
  "title": "My Project",
  "roadmap": { "file": "docs/roadmap.html", "format": "html-script", "id": "roadmap-data", "stageTracks": ["app"] },
  "decisions": [
    { "file": "docs/roadmap.html", "label": "미결 표", "format": "html-table", "idPrefix": "Q",
      "kind": "classify", "topicColumn": 1, "detailColumn": 3, "decided": "확정|해소", "pending": "결정 필요" },
    { "file": "docs/plan.md", "label": "계획 미결", "format": "md-table", "idPrefix": "U",
      "kind": "classify", "decided": "^\\*\\*결정 \\d{4}-\\d{2}-\\d{2}\\*\\*" },
    { "file": "docs/roadmap.html", "label": "결정 기록", "format": "html-table", "idPrefix": "DR", "kind": "past" }
  ],
  "glossary": [{ "term": "SSH", "meaning": "원격 접속 규약", "match": ["SSH"] }],
  "includeDefaultGlossary": true
}
```

| 키 | 뜻 |
|---|---|
| `roadmap.format` | `html-script`(HTML 안 `<script id="…">` 의 JSON) 또는 `json`(파일 전체가 JSON) |
| 로드맵 JSON | `{ as_of?, tracks: [{key, name}], items: [{id, track, parent, title, deps, status, estimate?}] }`. 하위 항목은 상위의 `deps` 를 물려받음 |
| `items[].estimate` | 선택. 말단 항목의 예상 소요 — 수(정수·소수) 하나와 단위 하나: `m`·`min`·`분` / `h`·`시간` / `d`·`일`(1일 = 8시간). 예 `45m`·`1.5h`·`2일`. `2~3h`·`1h30m`·`3` 처럼 범위·복합·단위 없음은 해석 불가. 합계는 `3h 30m` 처럼 시간·분으로 표시(일 단위로 바꾸지 않음) |
| `roadmap.statuses` | 상태 이름 바꾸기. 기본값 `done 완료 · doing 진행 · waiting 대기 · hold 보류 · decision 결정 필요` |
| `roadmap.stageTracks` | "현재 단계"를 고를 트랙 키(비우면 전체). 진행 중인 상위 항목, 없으면 선행이 모두 끝난 첫 대기 항목 |
| `decisions[].format` | `html-table`(`<tr><td>ID-n</td>…`) 또는 `md-table`(`\| ID-n \| … \|`). 행 경계 안에서만 매칭 |
| `decisions[].kind` | `past` — 모든 행이 지난 결정 / `classify` — 상태 칸이 `decided` 정규식이면 현재 결정, `pending` 이면 앞으로 결정(둘 다 아니면 제외, `pending` 이 없으면 나머지 전부) |
| `*Column` | 0 기반 칸 번호(ID = 0). 음수는 뒤에서부터. 기본 `topic 1 · detail -1 · status -1` |
| `title` | 패널 제목. 없으면 작업 폴더 이름(예: `my-app`) |
| `glossary` | `{ term, meaning, match[] }`. 영문 표기는 단어 경계·대소문자 무시, 한글은 포함 여부로 찾음. 같은 `term` 은 기본 용어를 덮어씀 |

설정이 잘못되면 패널 위에 어느 키가 잘못됐는지 빨간 줄로, 파일이 없으면 노란 줄로 알립니다.

---

## workflow-policy-plugin

작업 절차 정책의 상세 스킬 5종을 제공합니다. 전역 `~/.claude/CLAUDE.md` 에는 매 턴 지켜야 할 핵심 규칙과 트리거 한 줄만 두고, 절차·예시·수치 등 상세 원문은 이 스킬들을 진실 원천으로 삼습니다.

### 설치

```shell
/plugin install workflow-policy-plugin@vibe-coding-tools
```

### 스킬 한눈에 보기

| 스킬 | 사용 시점 | 한 줄 설명 |
|---|---|---|
| `subagent-delegation` | 서브에이전트·워크플로우를 띄우기 전 | 위임 여부 판단, 검증 묶음, 난이도별 모델 배정(haiku·sonnet·opus·fable), 프롬프트·보고 길이, 파일 경유 결과 전달 |
| `code-authoring-review` | 구현 전후, 리뷰 지적 판단 시 | `strategic-code-reviewer` 설계 협의·구현 리뷰 절차, YAGNI 오적용 금지, 리뷰 결과 수용·기각 기준 |
| `docs-policy` | `docs/` 문서·계획서·dev-log 작성 시 | `docs/` 하위폴더 저장 절차, 메인(≤500줄)+상세 분할, 계획서 계약 기술, 일일 dev-log |
| `ask-user-question` | `AskUserQuestion` 호출 전 | 설명 먼저 출력 후 같은 응답에서 호출, 항목별 설명 4요소, 한 번에 묶어 묻기 |
| `macos-file-pitfalls` | 파일 순회·glob·한글 경로 처리 시 | AppleDouble(`._*`) 제외 코드 조각, NFD→NFC 정규화 |

- 각 스킬 본문은 전역 CLAUDE.md 의 해당 절 원문을 그대로 옮긴 것입니다. 전역 요약과 어긋나면 스킬이 기준입니다.
- 6원칙 판정 기준 자체는 `code-quality-plugin` 의 `strategic-code-reviewer` 스킬에 있습니다.

### 경량 에이전트 — Workflow 단계·Agent 도구 위임 (1.0.2~)

| 에이전트 | 도구 | 쓰는 단계 | 지정 |
|---|---|---|---|
| `wf-worker` | Bash · Read · Edit · Write | 구현·수정·실행 | Workflow `agentType` / Agent `subagent_type`: `'workflow-policy-plugin:wf-worker'` |
| `wf-reader` | Bash · Read | 검토·조사·검증·위치 찾기(파일 수정 없음) | Workflow `agentType` / Agent `subagent_type`: `'workflow-policy-plugin:wf-reader'` |

- `agentType` 을 생략하면 범용 workflow-subagent(전 도구 정의 + 스킬 목록, 작업 전 약 48k 토큰)로 뜹니다. Workflow API 에는 호출별 도구 제한 옵션이 없어 이 정의가 유일한 수단입니다
- plugin 접두를 반드시 붙입니다 — Workflow 에서 접두가 없거나 미등록이면 `agent type ... not found` 오류(플러그인 설치 전에 시작한 프로세스도 같음 — 재시작), 스킬 frontmatter `agent:` 에서는 조용히 범용으로 대체됩니다
- 스킬이 필요한 단계는 프롬프트에 SKILL.md 경로를 주어 Read 하게 합니다. `schema` 단계도 동작합니다(하네스가 StructuredOutput 추가)
- 근거: 2026-11-17 voiceguard 30일 workflow 에이전트 468건 분석(입력 환산 326M, 고정분 약 80%), 규칙 상세는 `subagent-delegation` 스킬

### Agent `subagent_type` 누락 차단 훅 (1.0.4~)

- `agent_type_guard.py`(`PreToolUse`, matcher `Agent|Task`): `subagent_type` 이 없거나 null·공백이면 거부하고 선택지를 안내합니다. 생략 시 기본값이 `general-purpose`(첫 요청 약 47k)라서입니다. agent teams 가 켜져 있고(`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` = 1·true·yes·on) `name` 이 있으면 거부 대신 `additionalContext` 로 팀원 수명을 안내합니다(보고 뒤에도 대기·재사용은 `SendMessage(name)`·tmux 모드는 `TaskStop` 뒤 재개 불가·이어 쓰기만이면 `name` 없이 agentId 로 재개 — 권한 흐름은 바뀌지 않음)
- 명시한 값은 무엇이든 통과합니다(`general-purpose`·`fork` 포함). 입력 해석 실패·예외는 통과(fail-open)
- 선택 기준: 편집·실행 `wf-worker`, 읽기·검토·검증·위치 찾기 `wf-reader`(Explore 대비 약 2.0~2.7배 가벼움), URL `web-fetch`, 규칙이 핵심이면 전문 에이전트, `general-purpose` 는 MCP·WebSearch·Skill 도구가 필요할 때만

---

## ios-design-plugin

iOS·iPadOS 화면을 설계·구현·검토할 때 쓰는 스킬 `apple-design` 을 제공합니다. 외부 MIT 스킬을 iOS 에 맞게 고친 것입니다.

### 설치

```shell
/plugin install ios-design-plugin@vibe-coding-tools
```

### 스킬 한눈에 보기

| 스킬 | 한 줄 설명 | 출처 |
|---|---|---|
| `apple-design` | Apple HIG 기준 새 화면 설계·구현과 검토. 화면별로 볼 지침 쪽과 심각도·보고 형식을 정함 | dickwu/apple-design-skill |

### HIG 원문 (~/.claude/repo)

Apple 지침 원문은 MIT 라이선스에 포함되지 않아 이 저장소에 넣지 않습니다. 대신 `apple-design` 이 처음 불릴 때 원본 저장소의 고정 커밋(`1a49b22`)을 `~/.claude/repo/apple-design-skill` 에 받아 읽습니다. 고정 커밋의 파일이 온전하면 네트워크를 쓰지 않고, 빠지거나 바뀐 파일이 있으면 다시 받아 되돌립니다. 받지 못하면 그 사실을 알린 뒤 아는 내용으로 검토합니다.

### 출처와 갱신

- 스킬 폴더에 `LICENSE`(MIT)와 `SOURCE.txt`(저장소·커밋·바꾼 곳)를 함께 둡니다. 수정본입니다
- 자동으로 갱신되지 않습니다. 갱신할 때는 원본의 달라진 곳만 옮기고 `SOURCE.txt` 의 커밋을 고칩니다(통째로 복사하면 고친 내용이 지워집니다). `apple-design` 은 본문의 고정 커밋도 함께 고칩니다
- 1.0.2 에서 바꾼 곳
  - `apple-design`: Apple 원문과 다르던 규칙(재질·버튼 크기·명암비·화면 모드 설정 등)을 원문 세기로 고치고, 새 화면 절차를 더하고, 원문 받기를 파일이 온전한지로 판정하게 바꿈
- 1.0.3 에서 `emil-apple-design`·`break-ui`·`write-swift` 를 뺐습니다(쓰지 않기로 함). 필요하면 1.0.2(`6235927`)에서 되살릴 수 있습니다

---

## 환경변수 전체 목록

각 스킬이 요구하는 환경변수를 한눈에 정리합니다.

> **참고:** 모든 소스코드와 모델은 환경변수 대신 `$CLAUDE_CODE_TMPDIR/repo/` 방식으로 관리됩니다.
> `CLAUDE_CODE_TMPDIR` 미설정 시 `~/.claude` 사용
> Claude Code에게 소스나 모델이 필요하다고 하면 자동으로 다운로드해줍니다.
> 추가로 설정해야 할 환경변수는 없습니다.

| 경로 | 스킬 | 설명 |
|---|---|---|
| `$CLAUDE_CODE_TMPDIR/repo/gemma-4-<variant>` | `gemma4` | Gemma 4 모델 (HuggingFace) |
| `$CLAUDE_CODE_TMPDIR/repo/MeloTTS@<version>` | `melotts-kws` | MeloTTS 소스 |
| `$CLAUDE_CODE_TMPDIR/repo/OpenVoice@<version>` | `openvoice-v2-kws` | OpenVoice V2 소스 + 체크포인트 |
| `$CLAUDE_CODE_TMPDIR/repo/MNN@<version>` | `mnn` | MNN 소스 |
| `$CLAUDE_CODE_TMPDIR/repo/LiteRT@<version>` | `litert` | LiteRT 소스 |
| `$CLAUDE_CODE_TMPDIR/repo/LiteRT-LM@<version>` | `litert-lm` | LiteRT-LM 소스 |
| `$CLAUDE_CODE_TMPDIR/repo/gallery@<version>` | `gallery` | AI Edge Gallery 소스 |
| `$CLAUDE_CODE_TMPDIR/venvs/melotts` | `melotts-kws` | MeloTTS Python venv |
| `$CLAUDE_CODE_TMPDIR/venvs/openvoice` | `openvoice-v2-kws` | OpenVoice Python venv |
| `$CLAUDE_CODE_TMPDIR/agent-memory/mnn-source-inspector/` | `mnn-source-inspector` | MNN 조사 결과 누적 메모리 (사용자 전역, 저장소 간 공유) |

---


## 마켓플레이스 업데이트

```shell
/plugin marketplace update vibe-coding-tools
```
