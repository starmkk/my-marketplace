# 개정 영향표 — 판본·생성기 sha·바뀐 규칙의 영향

- 목적: 개정마다 **진행 중·동결 완료 프로젝트**가 해야 할 일(하네스 변경·재동결·재측정)을 미리 보이게 함
- 판본 식별은 plugin 판이 아니라 **생성기 목록 sha**(`make_report.py generator-sha`) — plugin 판은 다른 스킬 변경으로도 오름
- 생성기 sha 범위 = `scripts/make_report.py`·`scripts/port_metrics/*.py`·`assets/catalog.json`(`pin.generator_files` 정본).
  `pm_kit`·`pm_run.py`·`pm_plan.py`·`device/`·문서는 범위 밖(바꿔도 sha 불변)
- 생성기를 바꾸는 판은 아래 §1 표 끝에 행을 더함(시험 `version_impact_sha_matches_generator` 가 마지막 행 == 현 생성기를 강제)

---

## 1. 판본·생성기 sha

- 산출: 스킬 루트에서 `LC_ALL=C sha256sum scripts/make_report.py scripts/port_metrics/*.py assets/catalog.json | sha256sum`
  (= `python3 scripts/make_report.py generator-sha`, 방식 `listing-v1`)

| 판본 | 커밋(my-marketplace) | 생성기 변경 | 생성기 sha256 |
|---|---|---|---|
| 1.0.23 | `d5e6980` | 리포트 보조 표(호출 경로·입력 집합)·체크리스트 단말 안내 | `f4495cceef0d5e8c05a66f138c9f35d93b733da24664361cf9adc196f1be6cff` |
| 1.0.25 | `dad7b11` | 예상 fail·대체 회차·A↔A 잡음 블록·쌍/블록 검사(kor·eng 측정 판본) | `0977132ad03929b48df18aab8ad6595ce7041aac09fd785d2830d6f4839f18f3` |
| 1.0.26~1.0.36 | `81f9695`(1.0.36) | 없음 — port-metrics 생성기 바이트 불변(다른 스킬 변경) | `0977132ad03929b48df18aab8ad6595ce7041aac09fd785d2830d6f4839f18f3` |
| 1.0.37 | (이 판) | 생성기 결속·사본·`--campaign`·`preflight`·추가 검사·부록 A·B | `1645d4bbe2430e574b8c65fe91cba8d2ff6ab62784c40a71f645fd9180cf8ae2` |

- 1.0.37 부터 `init-thresholds` 가 동결 파일에 `generator.files_sha256` 을 기록하고 옆에 사본을 남김 → 동결 뒤 판본 교체와 무관하게 사본으로 재현
- 1.0.36 이하 동결본에는 키가 없음 — 판본 근거 = 동결 커밋 시점의 설치 판본(eng 식 `notes.generator` 기록이 있으면 그 sha)

## 2. 개정 영향표

- 열 뜻: **기존 동결 프로젝트** = 그 판을 설치만 했을 때 이미 동결·측정한 프로젝트에 생기는 일 / **하네스 변경** = 새 규칙을 쓰려면 하네스·조립기에 필요한 일 /
  **재동결**·**재측정** = 동결 파일·회차를 다시 만들어야 하는지

### 2.1 1.0.23 → 1.0.25(소급 기록)

| 바뀐 규칙 | 기존 동결 프로젝트 | 하네스 변경 | 재동결 | 재측정 |
|---|---|---|---|---|
| `validity` 미지 키 = rc 2 | 미지 키가 든 동결본만 rc 2 | 없음 | 미지 키가 있으면 필요 | 재동결하면 필요 |
| 예상 fail 사전 등록(`rules[].expected_fail`) | 선택 키 — 안 쓰면 불변 | 없음(rc 해석만 바뀜) | 쓰려면 필요(동결 전에만) | 재동결하면 필요 |
| 대체 회차(`superseded_by`·`superseded_reason`) | 선택 키 — 안 쓰면 불변 | 재측정 회차를 지우지 않고 남기는 조립 | 불필요 | 불필요 |
| A↔A 잡음 블록(`noise_for`) 양방향 | 선택 키 | 잡음 블록 조립 | 불필요 | 비저하 주장이면 A↔A 블록 측정 |
| 쌍·블록 키 검사(`manifest_sha256`·`threads_effective`·블록 `pacing`) | 위반 results 만 invalid | 없음 | 불필요 | 위반 쌍·블록만 |
| `validity.abba_start_battery_min_c` | 선택 키 | 시작 대역 판정·예열 패스 | 쓰려면 필요 | 재동결하면 필요 |
| measurement-control §8(사유 원자료 도출)·§9(t0)·§10(분리 실행·종료 코드 회수) | 생성기 검사 아님 — 문서 규칙 | **큼** — 닫힌 사유 코드 도출·분리 실행·종료 코드 파일·`boot_id` 기록 | 불필요 | 규칙 채택 전 회차는 근거 부족 |

- 실측 영향(case-evidence.md §7)
  - kor-perf: 하네스 **구현 중** 채택(11-21) → 진행 중 설계 철회·사유 코드·대체 회차 재구현(약 6일)·실행기 분리 실행·임계 재동결·S1 PT 재실행
  - eng-perf: 하네스 **구현 전** 채택 → 채택 설계 + 합성 재검증 4회 + 재동결 2벌(약 1일), 코드 재작업 0

### 2.2 1.0.36 → 1.0.37

| 바뀐 규칙 | 기존 동결 프로젝트 | 하네스 변경 | 재동결 | 재측정 |
|---|---|---|---|---|
| `generator` 결속·사본 | 키 없음 → 대조 안 함(stderr `생성기 결속: 미기록`) | 없음 | 불필요 | 불필요 |
| 후보 2개 이상이면 생략 = rc 2 | `experiments/port-metrics/` 아래 하위 폴더 동결본이 없으면 불변 | 없음 | 불필요 | 불필요 |
| regress 쌍 pacing·ABBA 쪽 `backend`·`*_sha256` | 위반 results 만 invalid 로 바뀜(정상 조립이면 불변) | 없음 | 불필요 | 위반이 드러난 쌍·블록만 |
| `remeasure`·`validity.abba_pairs`·`excluded`·`errata` | 선택 키 — 안 쓰면 불변 | 쓰려면 조립기 수정 | 쓰려면 필요 | 재동결하면 필요 |
| `pm_run.py`·`pm_kit`·`pm_plan.py`·`preflight` | 선택 도구 | 채택 시 | 불필요 | 불필요 |

- 깨지는 곳(옛 판본으로 새 동결본을 읽을 때)
  - `validity.abba_pairs` 가 든 동결본 → 1.0.36 이하 생성기에서 rc 2(`validity` 미지 키)
  - 최상위 `generator`·`remeasure`(thresholds)와 `excluded`·`errata`(results) → 1.0.36 이하가 **조용히 무시**(결속 대조·형식 검사·부록 없음)
  - 둘 다 동결 때 남긴 사본(`<동결 폴더>/generator/scripts/make_report.py`)으로 실행하면 무관
- 작업 사본의 생성기 sha 가 `0977132a…` → `1645d4bb…` 로 바뀜 → 1.0.25 동결본을 새 생성기로 사후 검사(eng 식 `notes.generator` 대조)하면 불일치. 1.0.25 로 측정한 캠페인은 그 판본(설치 캐시)으로 리포트

## 3. 채택 시점 안내

| 시점 | 실측 비용 | 권고 |
|---|---|---|
| 하네스 구현 **전** 채택 | eng 약 1일(설계·합성 재검증·재동결, 코드 재작업 0) | 새 캠페인은 동결 전에 최신 판 채택 |
| 하네스 구현 **중** 채택 | kor 약 6일(설계 철회·재구현·재동결·S1 재실행) | 피함 — 구현이 시작됐으면 그 판본으로 끝냄 |
| 측정 중·동결 완료 | (해당 없음) | **그 동결 판본 그대로 종료**. 판본 교체 = 재동결 + 전 회차 재측정 |

- kor-perf·eng-perf(1.0.25 동결)는 1.0.25 로 종료. 1.0.37 채택은 다음 캠페인의 동결 전에
- 채택 판단 순서: 이 표 §2 의 해당 판 행 → 하네스 변경 열이 「없음」 이면 동결 전 채택 비용은 재동결뿐
