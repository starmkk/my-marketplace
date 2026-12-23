# 세션 대장 형식

조율 세션이 감시하는 세션 목록·문턱·보호 규칙을 담는 프로젝트별 JSON. 예시 = `assets/session-registry.example.json`.
위치는 프로젝트가 정함(조율 세션 handoff §10 에 경로를 적음). 검증 = `scripts/session_coordinator/registry.py`.

## 최상위 키

| 키 | 필수 | 뜻 |
|---|---|---|
| `coordinator` | 예 | 조율 세션 이름(`ListAgents` 이름) — 재개 머리 줄에 씀 |
| `approved` | 아니오 | 사용자 상시 승인 기록(시각·범위·어느 창에서). 비어 있으면 `check` 의 「승인」 이 불통과 — 감시·통지만. 예시 파일은 일부러 비워 둠(복사만으로 승인되지 않게) |
| `sessions` | 예 | 감시 대상 목록(아래) |
| `thresholds` | 아니오 | `notify_pct`(65) · `remind_pct`(85) · `defer_max_pct`(33 — 600K 창에서 약 200K) — `0 < defer < notify < remind ≤ 100`. `idle_compact_min_tokens`(200000) — 유휴 압축 최소 문맥, `≥ 100000`(Claude Code 하한). 세션들의 `CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS` 와 맞춤 — snapshot `▲유휴압축` 문턱. `coordinator_notify_pct`·`coordinator_remind_pct`(선택) — 조율 세션 자신의 handoff 통지·재촉 문턱: 두 키 없음 = 40·60%, 둘 다 정수 = 그 값(`0 < notify < remind ≤ 100`), 둘 다 null = 끔(자동 압축에 맡김). 한쪽만 적지 않음 — `registry.py` 는 이 두 키를 검사하지 않음 |
| `forbidden_cmdline_patterns` | 아니오 | 조율 세션 자신의 명령줄에도 넣지 않을 글자(측정 하네스가 대기하는 이름 등) — 사람·모델이 지키는 목록 |
| `allow_cmdline_patterns` | 아니오 | 조건 ④ 에서 「일하는 프로세스」 로 세지 않을 추가 정규식(기본 = MCP·언어 서버). `python` 같은 넓은 패턴은 측정 프로세스를 숨기므로 쓰지 않음 |
| `protections` | 아니오 | 프로젝트 보호 규칙 메모(측정 중 금지 사항·단말 배정·빌드 차례 규칙) — 통지·판단 때 읽음 |

## `sessions[]`

| 키 | 필수 | 뜻 |
|---|---|---|
| `name` | 예 | `ListAgents` 이름(SendMessage 주소) |
| `pane` | 예 | tmux pane id(`%2` 꼴). 세션 이름·`세션:0.0` 꼴은 받지 않음 |
| `worktree` | 예 | 그 세션이 일하는 git worktree 절대 경로 — HEAD·실행 중 프로세스 판정 기준 |
| `cwd` | 아니오 | claude 가 뜬 폴더가 worktree 와 다를 때(절대 경로로 다른 트리에서 일함) — 신원 검사 기준 |
| `step2` | 아니오 | `/clear` 뒤 §10 전에 입력할 명령(예: `/dev-helper-plugin:model-profile opus`, `/effort ultracode`). `/effort <단계>`·`/autocompact` 는 다른 세션까지 바꾸므로 쓰지 않음(띄울 때 인자로 — SKILL.md §1). 없으면 null |
| `notes` | 아니오 | 사람이 읽는 메모 |

이름·pane 중복, pane 꼴 오류, 상대 경로는 ValueError(`coordinator.py` exit 2).

## 고칠 때

- 세션 추가·제외는 사용자 지시 때만 — 대장, 감시 예약 문구, 프로젝트 기억을 같은 회차에 고침
- 회차마다 바뀌는 값(측정 pid·로그 경로·예상 시각)은 대장에 넣지 않음 — 조율 기록·handoff 에
- pane id 는 tmux 세션을 다시 만들면 바뀜 → `tmux list-panes -a -F '#{pane_id} #{session_name} #{pane_current_path}'`
  로 확인 뒤 고침. `check` 의 신원 검사가 낡은 id 를 잡아 줌
