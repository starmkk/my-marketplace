---
name: port-metrics
description: |
  원본 PyTorch 모델을 MNN 으로 포팅하는 5 단계(S1 PT CUDA → S2 pymnn → S3 C++ CLI → S4 단말 CLI →
  S5 단말 Java 앱, GPU 변형 포함)에서 측정할 공통 지표를 정의하고, 측정 전 임계 동결·필수 지표
  체크리스트·결과 JSON 검증·판정·표준 markdown 리포트 생성까지 하는 스킬. 프로젝트(모델)에 종속되지 않음.

  다음 상황에서 반드시 사용하라:
  - 새 모델의 PT → MNN 변환·포팅을 시작하거나 측정 계획을 세울 때 ("측정 지표", "성능 지표", "측정 계획")
  - PT 대비 MNN 동등성·정확도·속도·메모리를 측정·보고할 때 ("PT vs MNN", "parity", "RTF", "PSS", "리포트")
  - MNN 패치·C++ 수정 후 회귀를 확인할 때 ("패치 회귀", "ABBA", "성능 회귀")
  - 정밀도 프로파일(fp16·w8a·precision·memory)을 비교하거나 단말·앱 출하 게이트를 판정할 때
  - MNN 결과가 PT 와 안 맞아 원인을 찾을 때 ("불일치 원인", "어느 단계에서 틀어졌나")

  관련: `device-settings`(단말 설정 기록·복원), on-device-ai-plugin `mnn`(MNN API·변환·빌드)·
  `mnn-source-inspector` 에이전트(MNN 소스로 동작 확정)
---

# port-metrics — PT → MNN 포팅 공통 측정 지표

프로젝트마다 지표 정의가 달라 다시 측정하는 일을 막기 위해 **무엇을·어떤 정의로·어떤 조건에서** 잴지를
측정 전에 고정하고, 결과를 같은 형식의 리포트로 만듦. 근거는 Zipformer·SpeechLM·SoundAI(Granite)·Nemotron
4 사례의 재측정 원인과 VoiceGuard 2 모델 파이프라인 사례(references/case-evidence.md).

## 핵심 구조

- **단계**: S1 PT(CUDA, 정확도 기준 + CPU fp32 골든) → S2 pymnn → S3 C++ CLI → S4 단말 CLI → S5 단말 앱(출하 상태). GPU 는 `backend` 변형
- **비교(이중 기준)**: 정확도는 항상 S1 대비 누적 열화, 텐서·출력 동등성은 인접 단계끼리 — 어느 단계에서 틀어졌는지 바로 드러남
- **지표 = 코어 + 목적 + 유형**: 코어(항상) + `convert`·`regress`·`optimize`·`ship` + `streaming`·`llm`·`classifier`
- **정의 정본**: `assets/catalog.json`(45 지표). 시간·자원 지표는 생성기가 원자료 행에서 계산, 텐서·정확도는 프로젝트가 값 제공
- **판정 상태**: `pass`·`fail`·`invalid`(측정 무효)·`not_established`(판정 불성립)·`record_only`
- **예상 fail**: 구조적으로 fail 하는 회차 지표(SPD·RES·PWR·THM)를 **측정 전** 규칙에 `expected_fail`(사유)로 등록 — 원판정은 fail 그대로 싣고
  종합 판정·rc 에서만 pass 로 봄. 리포트 §0·체크리스트에 등록 규칙을 매번 표시

## 절차

```
S="${CLAUDE_PLUGIN_ROOT}/skills/port-metrics/scripts/make_report.py"   # 설치본(동결 전)
P="${CLAUDE_PLUGIN_ROOT}/skills/port-metrics/scripts/pm_plan.py"       # 추정·쌍 수 산정
R="${CLAUDE_PLUGIN_ROOT}/skills/port-metrics/scripts/pm_run.py"        # 참조 단말 실행기(선택)
G=experiments/port-metrics/<캠페인>/generator/scripts/make_report.py    # 동결 뒤 = 동결 때 남긴 생성기 사본
```

- **동결 파일 위치**: 캠페인이 하나면 기본 `experiments/port-metrics/thresholds.json`, 둘 이상이면 `--campaign <이름>` →
  `experiments/port-metrics/<이름>/thresholds.json`(프로젝트 루트에서 실행). `--thresholds`·`--campaign` 을 생략하면 후보
  (기본 파일 ∪ `experiments/port-metrics/*/thresholds.json`)가 1개일 때만 그 파일, **2개 이상이면 rc 2**. 형제 폴더
  (`experiments/port-metrics-<x>/`)는 탐색하지 않음 — 그때만 프로젝트 CLAUDE.md 에 `--thresholds <경로>` 한 줄
- 기존 동결 파일이 있으면 그것을 씀. `init-thresholds` 를 다시 실행하지 않음(기존 파일이 있으면 rc 2 로 거부됨)
- **동결 뒤 `checklist`·`report`·`preflight` 는 생성기 사본(`$G` = `<동결 폴더>/generator/scripts/make_report.py`)으로 실행** —
  동결 파일의 `generator.files_sha256` 과 실행 생성기가 다르면 rc 2(우회 없음). 설치 판본이 바뀌어도 동결 판본으로 재현

1. **범위·임계 동결(측정 전)**
   ```bash
   python3 "$S" init-thresholds --campaign kor --stages S1,S2,S3,S4,S5 --purposes convert,ship \
       --model-types streaming --input-kind audio   # → experiments/port-metrics/kor/thresholds.json + generator/
   ```
   - `--campaign` 생략 = 기본 위치. 파일과 함께 생성기 사본 `generator/`(make_report·port_metrics·catalog)와 `generator` 키를 남김 —
     **둘 다 커밋**, 프로젝트 lint·형식 도구에서 `**/port-metrics/**/generator*/` 제외(사본을 고치면 sha 불일치) → references/thresholds.md §3
   - `limit: null` 을 제품 KPI·잡음 바닥으로 채우고 `reason` 기입, 기록만 할 항목은 `op: "record"`(규칙 삭제 금지)
   - `convert` 면 잡음 바닥(thread 1↔4·eager↔sdpa·CPU↔GPU)을 재서 S1-S2 NUM 규칙 `noise_floor` 기입
   - 기본 임계로 구조적으로 fail 하는 지표(예: 2 모델 파이프라인의 `SPD.jitter`)는 임계를 풀지 말고 규칙에 `expected_fail: "<구조 사유·선례>"` 등록 →
     references/thresholds.md §6. A ↔ B′ ABBA 블록이 있으면 a·b 쪽 fail 수 균형을 생성기가 대조(`regress` 는 대조 블록이 없으면 not_established)
   - 선택 한도: `validity.abba_start_battery_min_c`(ABBA 시작 온도 대역 하한)·`validity.abba_pairs`(ABBA 쌍 수 — 같은 빌드 A↔A 파일럿 ≥ 6쌍으로
     `python3 "$P" noise --deltas <파일> --metric <ID> --limit-pct <L>` 산정, references/thresholds.md §7.1)
   - 선택 키 `remeasure = {codes, max_per_role}`: 쓸 재측정 사유 코드(R1~R7·D)와 역할당 상한을 동결 → references/measurement-control.md §8
   - 덜 통제는 동결 전에 고름(목적별 필수/선택 표) → references/control-profiles.md
   - 호환 변경: 1.0.25 부터 thresholds `validity` 의 모르는 키 = 형식 오류(rc 2)
   - 호환 변경(1.0.37): ① regress 쌍 두 회차 `pacing` 다름 = 그 쌍 항목 invalid ② ABBA 쪽(a·b) 동질성에 `backend`·`binary_sha256`·`bundle_files_sha256`·
     `apk_sha256`·`so_sha256` 추가 — 다르면 블록 invalid ③ `validity.abba_pairs` 가 든 동결본은 1.0.36 이하 생성기에서 rc 2 ④ 최상위 `generator`·`remeasure`
     (thresholds)·`excluded`·`errata`(results)는 1.0.36 이하가 조용히 무시 — ③④ 는 동결 사본으로 실행하면 무관 → references/version-impact.md
   - 절차 2 의 체크리스트·추정을 본 뒤 `frozen_at` 기록 → 동결 파일·사본을 프로젝트 저장소에 커밋 → references/thresholds.md
   - 재동결(범위·임계 변경)은 사용자 승인 후 `--force` — 이전 판본은 `thresholds.json.<N>.bak`·`generator.<N>.bak/`(같은 번호, 덮어쓰지 않음)과
     git 이력에 남고, 이전 회차는 sha 불일치로 invalid 가 되므로 재측정
2. **체크리스트·비용 추정**
   ```bash
   python3 "$G" checklist -o checklist.md                         # 생략 = 후보 1개일 때 그 파일(또는 --campaign kor)
   python3 "$P" estimate --plan campaign.json --campaign kor     # 단말 시간·필요한 하네스 기능·무효 위험
   ```
   - 단계별로 잴 지표·필요한 원자료 키·회차 종류(accuracy·perf·sampler)를 측정 전에 확인
   - `campaign.json`(`port-metrics-campaign/1`, 예: `assets/example-1.0.37/campaign.json`) = manifest 오디오 길이·패스·반복·ABBA 쌍·판정 밖 보조 회차.
     보정값(`calibration.source`)이 없으면 `미보정 추정` — 본 측정 전 소규모 열 실측(대표 패스 1~2개 + 예열 1회)으로 채우고 다시 추정
   - 둘 다 `frozen_at` 기록 전에도 실행됨 — 비용이 크면 `frozen_at` 전에 범위(stage·반복·manifest)를 줄여 `--force` 로 다시 만든 뒤 동결.
     통제를 줄여 시간을 맞추지 않음
   - **호스트 예행(단말 측정 전, 단말 0)**: 계획의 모든 회차 종류(perf·sampler·accuracy)를 1개 이상 담은 합성 원자료를
     실제 조립기 → `results.json` → `report` 까지 실행. 미리 사유를 적은 항목 밖의 invalid·누락 = 0 이어야 함
     (smoke 갈래가 `results.json` 을 생략하면 예행으로 치지 않음)
     - 비교하는 두 쪽의 실행 설정(프로파일·예열·번들 기본값)을 파싱해 대조하고 산출에 기록. `null` = 번들 기본값으로 풀어서 비교
     - 합성 원자료의 키 꼴은 실물 산출이 있으면 거기서 가져옴. 실기 스레드·열·프로세스 종료는 못 보므로 첫 단말 패스 1개를
       회수 즉시 조립해 확인
3. **측정**: references/measurement-control.md 의 통제를 지킴
   - **패스 시작 전마다 `python3 "$G" preflight [--campaign kor] [--json-out <git 무시 파일>]` rc 0** — 동결·결속·사본·HEAD 대조·`git_dirty`
     (추적 파일만). rc ≠ 0 이면 시작 금지. 측정 중 진행 기록(로그·dev-log 초안·대장)은 **git 무시 파일에만**, 추적 문서는 캠페인 종료 뒤 커밋
   - 단말 패스 참조 실행기(선택): `python3 "$R" pass --plan pass.json --out <git 무시 폴더> --serial <S>` — preflight·신원·시작 판정·분리 발사·
     단말 셸 열 감독·종료 코드 회수. rc 0 회수 / 4 시작 안 함(회차 아님) / 5 미회수·재부팅(사유 코드 대상) / 2 형식 → references/device-runner.md
   - 회차마다 `identity`(단계별 필수 키 + `thresholds_sha256`)·`started_at`·실효 프로파일(`effective`) 기록
   - 단말: 회차 시작 배터리 ≤ 34 °C ∧ 상한 클럭 복구, 45 °C 정지 / 38 °C 재개, 정지 구간 행 `paused`
   - perf 회차와 sampler 회차 분리(nonce 결속), A/B 는 같은 세션 ABBA ≥ 3 쌍(`validity.abba_pairs` 동결 시 정확히 그 수) —
     순서 = `pm_kit.estimate.abba_order()`, 시작 대역 하한 미만이면 `warmup: true` 예열 패스를 따로 돌린 뒤 시작
   - 잡음 대조: A ↔ A 블록을 `noise_for: "<대상 블록>"` 으로 실으면 양방향(|중앙값| ≤ 허용폭) 판정 — 미통과면 대상 블록의 pass 는 `not_established`
   - 끊긴 회차 = 사유 코드로 무효 + 재측정(래퍼 중간 재개는 요구하지 않음)
4. **결과 JSON 조립**: 프로젝트 어댑터가 references/results-format.md 형식으로 `results.json` + `timing.jsonl`·`samples.jsonl` 작성
   - 재측정·제외 사유는 `pm_kit.reasons.derive_all()` 로 원자료에서 도출(닫힌 코드 R1~R7·D·`warmup`·`target_fail`) → references/assembly.md
   - 재측정으로 대체된 회차는 지우지 않고 `superseded_by`·`superseded_reason`(`<코드>: <증거>`)으로 남김(판정 제외, 리포트 §1 표시).
     `runs[]` 에 싣지 않는 예열·미적재 패스는 `excluded[]`(부록 A), 동결 규칙 설명 문구 오기는 `errata[]`(부록 B — 판정 불변)
5. **리포트**
   ```bash
   python3 "$G" report results.json -o report.md                     # rc 0 = 전부 pass(예상 fail 포함)
   python3 "$G" report results.json --partial S1,S2 -o report.md     # 개발 중 부분
   ```
   - rc 0 = 판정 대상 ≥ 1 ∧ 모든 판정 항목이 pass 또는 사전 등록 예상 fail
   - rc 1 = 예상 밖 fail·invalid·not_established 존재(누락 지표 포함) 또는 판정 대상 0, rc 2 = 형식 오류(생성기 결속 불일치 포함), rc 3 = 예외
   - rc 를 최종 판정으로 쓸 수 없는 항목(regress 비저하 미확립 등)만 측정 전 고정한 「rc 밖 판정 표」로 → references/assembly.md §5
6. **fail 이면 원인 추적**: 임계 완화 대신 references/root-cause.md — 첫 이탈 단계 → 모듈·op → 원인, 패치했으면 `regress` 로 재측정

## 채택 시점 안내

- **측정 중·동결 완료 캠페인은 그 동결 판본 그대로 종료**(판본 교체 = 재동결 + 전 회차 재측정). 1.0.25 로 동결한 캠페인은 1.0.25 로 끝냄
- 새 판본(1.0.37) 채택은 **다음 캠페인의 동결 전에**. 하네스 구현 전 채택 약 1일(eng) ↔ 구현 중 채택 약 6일(kor) — references/version-impact.md §3
- 개정마다 version-impact.md 의 영향표(하네스 변경·재동결·재측정)를 보고 판단

## 금지 규칙(재측정을 만든 실제 원인)

1. 측정 후 임계 완화 금지(강화만, 그것도 새 동결 파일로 재측정). fail 원판정은 보존
2. 요청값으로 실측 필드를 채우지 않음 — `effective`·`threads_effective` 는 엔진이 적용한 값
3. PT-CUDA(TF32 기본 on)를 텐서 골든으로 쓰지 않음 — 골든은 CPU fp32
4. 호스트(x86) 결과로 단말 fp16 품질을 판단하지 않음 — x86 `precision=low` 는 no-op
5. RTF 를 방식 수식어 없이 쓰지 않음 — `rtf_max`(최대 속도 투입)·`rtf_rt`(실시간 투입), Σwall ÷ Σaudio
6. 다른 세션 단일 수치로 회귀를 판정하지 않음 — 같은 세션 ABBA, 허용폭 사전 동결
7. 샘플러 병행 회차의 RTF·지연을 SoT 로 쓰지 않음
8. MB(10^6)·MiB 혼용 금지 — 메모리는 MiB, 원자료는 kB
9. smoke 결과로 판정하지 않음 — 전수 또는 사전 고정 표본
10. S4↔S5 성능 차를 "JNI 오버헤드"로 해석하지 않음 — S5 는 출하 프로세스 상태라 코어 집합이 다름(JNI + 프로세스 상태 합산)
11. 예상 fail 사후 등록 금지 — `expected_fail` 은 동결 전에만 넣음. 측정 뒤 추가 = 사후 완화(동결 파일 sha 가 바뀌어 전 회차 invalid → 재동결·재측정).
    정확도·동등성(ACC·DEC·NUM·STB·CNV)과 pair·ABBA 지표는 예상 fail 로 덮지 못함(rc 2)

## 참조

| 문서 | 내용 |
|---|---|
| references/metric-catalog.md | 지표별 정의·이유·주의 + 생성 표(기본 임계) |
| references/stage-matrix.md | 단계·S1 두 산출물·비교 쌍·목적별 범위·회차 구성 예 |
| references/profiles.md | 프로파일 ID·실효 3 필드·x86/arm64 차이·precision 적용 증거 |
| references/measurement-control.md | 신원 필수 키·`preflight`·열 통제·ABBA(잡음 블록·연속 세션·쌍 수·예열)·회차 분리·단위·분위수·재측정(사유 코드·대체·제외)·실시간 lag 기준 시각·하네스 종료 규칙 |
| references/thresholds.md | 임계 결정 방법·잡음 바닥·동결 절차(캠페인 위치·생성기 사본)·상태 5 종·예상 fail 등록 요건·A↔A 쌍 수 산정 |
| references/root-cause.md | 불일치 원인 추적(단계 사슬·op 덤프·교차 주입·α 스윕·귀속) |
| references/results-format.md | results.json·thresholds.json·timing·samples 형식, `excluded[]`·`errata[]`, 어댑터 체크 |
| references/case-evidence.md | 4 사례 대조와 근거 경로, 5 번째 사례(2 모델 파이프라인 — 예상 fail·합성 검증), kor·eng 측정 운용 비용(1.0.37 근거) |
| references/control-profiles.md | 목적별 필수·선택 통제 표(경량 프로필) — 덜 것은 통제이지 정의가 아님 |
| references/device-runner.md | 참조 단말 실행기 `pm_run.py pass` 계획 키·rc·산출 폴더·단말 셸 열 감독·S5 `app_process` 템플릿·한계·실기 스모크 |
| references/assembly.md | `pm_kit` facts·reasons 사용법·사유 코드·입력 분류·조립기 몫 체크·「rc 밖 판정 표」 템플릿 |
| references/version-impact.md | 판본별 생성기 sha·개정 영향표(하네스 변경·재동결·재측정)·채택 시점 |

## 리포트 구성

0 요약(상태 집계·fail 목록 — 예상 fail 이 있으면 예상 밖 fail 과 나눠 표시·등록 규칙·대체 회차 수·생성기 결속·제외 회차 수) / 1 측정 신원(호출 경로·입력 집합·대체 표시 포함) /
2 단계 사슬 동등성 / 3 태스크 정확도 / 4 속도 / 5 자원 / 6 A/B(잡음 블록·예상 fail 균형 포함) / 7 측정 조건(열·cpuset) / 8 판정 상세 / 9 누락 지표 /
부록 A 제외 회차(`excluded[]` 가 있을 때) / 부록 B 동결 사유 정정(`errata[]` 가 있을 때 — 판정 불변)

## 유지보수

- 지표 추가·기본값 변경은 `assets/catalog.json` 만 고치고 `python3 "$S" catalog-md --write` 로 생성 표 갱신
- **생성기 sha 범위** = `scripts/make_report.py`·`scripts/port_metrics/*.py`·`assets/catalog.json`(목록 정본 `port_metrics/pin.py`
  `generator_files` — sha·사본이 같은 목록을 씀). `pm_kit`·`pm_run.py`·`pm_plan.py`·`device/`·문서는 범위 밖(바꿔도 sha 불변, 사본에 없음)
  - 생성기를 바꾸면 `python3 "$S" generator-sha` 값을 references/version-impact.md §1 끝 행으로 더하고 §2 영향표를 씀(시험이 강제)
  - 의존 방향: `make_report.py`·`port_metrics` 는 `pm_kit` 을 import 하지 않음(정적 시험). 도구 → 생성기 단방향
- 프로젝트 쪽 안내: lint·형식 도구에서 `**/port-metrics/**/generator*/` 제외
- 새 선택 키 예제 `assets/example-1.0.37/`(원자료는 `../example/` 참조). 골든 `assets/example/` 은 고치지 않음
- 검증: `env -u PYTHONPATH python3 -m unittest discover -s scripts/tests -t scripts` (스킬 디렉터리에서)
