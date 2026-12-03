# 결과 조립 — `pm_kit` 사용법·사유 코드·입력 분류·조립기 몫·rc 밖 판정 표

- 목적: 원자료(참조 실행기 산출 폴더 또는 프로젝트 하네스 출력) → `results.json` 조립에서 **사유 도출을 손으로 다시 짜지 않게** 함
- 경계: `pm_kit` 은 사실 수집·사유 도출·추정까지. pass/fail 은 생성기(`make_report.py report`)만 냄 — `pm_kit` 결과로 판정하지 않음
- 형식 정본: 사실 = `scripts/pm_kit/facts.py` 모듈 설명, 사유 = `scripts/pm_kit/reasons.py`(조건식 고정), 사유 코드 목록 = `port_metrics.schema`(`REMEASURE_CODES`)

---

## 1. `pm_kit` 사용법

- 위치: 설치본 `${CLAUDE_PLUGIN_ROOT}/skills/port-metrics/scripts` 를 `sys.path`(또는 `PYTHONPATH`)에 두고 import. 생성기 사본(`generator/`)에는 없음 — 생성기 sha 범위 밖
- `pm_kit` 은 `port_metrics.schema`·`catalog` 를 import 함(반대 방향 import 금지 — 생성기는 `pm_kit` 을 모름). 동결 판본과 설치 판본이 다르면 사유 코드 목록 검사는 사본으로 돌린 `report` 가 최종

```python
import dataclasses
import json
from pathlib import Path

from pm_kit import facts, reasons

out = Path("<git 무시 산출 폴더>")
passes = [
    facts.from_pass_dir(path)                 # 형식 위반 = FactsError(조용한 기본값 없음)
    for path in sorted(out.iterdir())
    if path.is_dir() and not path.name.startswith("._") and (path / "start.json").is_file()
]
# sampler 품질은 산출 폴더에 없음 — samples 를 읽는 어댑터가 채움
passes = [
    dataclasses.replace(p, sampler=facts.SamplerFacts(n=n_of(p), max_gap_ratio=gap_of(p)))
    if p.run_kind == "sampler" else p
    for p in passes
]
frozen = json.loads(Path("<동결 파일>").read_text(encoding="utf-8"))
codes = (frozen.get("remeasure") or {}).get("codes")    # None = 기본 목록 전부
derived = reasons.derive_all(passes, frozen["validity"], codes)   # run_id → Derivation
```

- `Derivation` = `code`(대표 코드, None = 사유 없음) · `also`(함께 성립한 코드) · `evidence`(근거 줄 — 끝에 코드와 무관한 `참고:` 줄이 붙을 수 있음)
- 한 패스만: `reasons.derive(facts, validity, codes)`(D 제외). 입력 분류만: `reasons.classify_inputs(facts)`
- 자체 하네스도 `PassFacts` 를 만들 수 있으면 `reasons` 를 그대로 씀(`facts.from_pass_dir` 는 참조 실행기 산출 형식 전용)
- 시작 기록이 없는 단말 패스·품질 사실이 없는 sampler 패스 = `ValueError`(도출 불가를 조용히 넘기지 않음)

## 2. 기본 닫힌 사유 코드

| 코드 | 도출 조건(사실 값만) | 대상 |
|---|---|---|
| `target_fail` | 실패 입력 ≥ 1(§3) — **재측정 사유 아님**, 그대로 실패 보고 | S2~S5(S1 이면 R6) |
| `warmup` | 시작 전 기록 `warmup = true`(대역과 무관) | 예열 패스 |
| `R1` | 시작 배터리 > `start_battery_max_c` ∨ 상한 클럭 미복구 ∨ 시작 대기 > `wait_max_sec` | 단말 |
| `R2` | ABBA 패스(예열 아님) 시작 배터리 < `abba_start_battery_min_c` | ABBA |
| `R3` | 열 정지 합계 > 1800 s ∨ 재개 기록 없는 정지 ∨ 정지 상한 도달(`cap` 사건) ∨ 열 기록 불완전(판독 실패·`thermal.jsonl` 미회수) | 단말 |
| `R4` | `pacing = realtime` ∧ 열 정지 ≥ 1건 | 단말 실시간 |
| `R5` | 회수 못한 입력 ≥ 1 ∧ 실패 입력 0 ∧ `boot_id` 시작 == 끝 | 전 회차 |
| `R6` | S1 기준 실행체의 실패 입력(종료 코드 ≠ 0·출력 누락) | S1 |
| `R7` | sampler 품질 위반(`sampler_min_n`·`sampler_max_gap_ratio`) | sampler |
| `D` | (가) ABBA 같은 블록·같은 쌍 상대의 대표 코드가 R1~R5 (나) 같은 nonce 의 perf 가 R1~R5 → 그 sampler(단방향). 근거 = `D(<원인 run_id>): …` | 종속 |

- 우선순위(한 패스에 대표 코드 하나): `target_fail` > `warmup` > R1 > R2 > R3 > R4 > R5 > R6 > R7 > D, 나머지는 `also`
- 한도는 동결 `validity` 에서만 읽음(요청값·하네스 신고값 금지). 열 정지 상한만 상수 1800 s
- 프로젝트는 `remeasure.codes` 로 R1~R7·D 의 부분집합을 고름(예: R4 끄기). **조건식은 바꾸지 못함**. `target_fail`·`warmup` 은 끌 수 없음(기록용)

### 2.1 코드 → results 기록

| 경우 | 기록 |
|---|---|
| code None | 재측정 금지(결과를 보고 고르는 것). 그대로 `runs[]` 에 |
| 재측정해 `runs[]` 에 새 회차를 넣음 | 옛 회차에 `superseded_by` + `superseded_reason` = `"<코드>: <증거>"` 또는 `"D(<원인 id>): …"`(remeasure 동결 시 꼴 검사 — results-format.md §2.1) |
| `runs[]` 에 싣지 않는 패스(예열·미적재) | `excluded[]` 에 `{run_id, code, evidence}` — 리포트 부록 A |
| `target_fail` | 적재할 수 있으면 `runs[]` 에 그대로(값이 판정함), 못 하면 `excluded[]` 에 `target_fail` 로 남기고 보고서에 실패로 적음(재측정으로 덮지 않음) |

- ABBA 는 쌍 단위 재측정: 쌍의 한 패스가 R1~R5 면 상대는 `D` → 쌍을 같은 순서로 다시
- 역할당 재측정 상한(`remeasure.max_per_role`)을 넘는 사슬 = `report` rc 2 — 상한에 닿으면 재측정을 멈추고 사용자 결정

## 3. 입력(통화) 분류

| # | 조건 | 분류 |
|---|---|---|
| (가) | 종료 코드 ≠ 0 · 신호 종료(128 초과) | 실패 |
| (나) | 종료 코드 0 인데 필수 출력 누락(`outputs_checked = true` 인 패스만) | 실패 |
| (다) | 미회수 ∧ 하네스 오류 기록 있음 ∧ `boot_id` 시작 == 끝 | 회수 못함(R5 후보) |
| (라) | 미회수 ∧ 하네스 오류 기록 없음 | 실패 |
| (마) | `boot_id` 끝 ≠ 시작 또는 미획득 | 그 패스의 (다)를 실패로 셈 |

- `one_process` 패스는 프로세스 종료 코드 하나를 전 입력에 적용
- `outputs_checked = false`(필수 출력 목록 없음)이면 (나)를 분류하지 않고 근거 끝에 `참고:` 줄로 밝힘

## 4. 조립기 몫 체크(생성기가 판단하지 않는 것)

- 기준: 모든 프로젝트에 성립 ∧ results 형식 안의 키만으로 판단 가능 → 생성기(1.0.37 에 추가한 regress 쌍 pacing·ABBA 쪽 `backend`·`*_sha256`). 프로젝트 고유 키·역할 이름에 기대면 → 여기

- [ ] chain·base 쌍의 `pacing` — 출력 동등성 비교에서 달라도 정당한 경우가 있어 생성기는 regress 쌍만 봄. 같아야 하는 쌍이면 조립기가 대조
- [ ] base 쌍의 `threads_effective` — S1 은 PT 스레드라 생성기 면제. 프로젝트가 같은 뜻으로 쓰면 대조
- [ ] 모델 고유 신원 키(예: 2 모델의 `zf_threads_effective`) — 생성기가 이름을 모름
- [ ] 쌍 ↔ 블록 빌드 대응 — `pairs[]` 의 회차와 같은 역할의 ABBA 블록 쪽이 같은 빌드(`binary_sha256`·`bundle_files_sha256`)인지
- [ ] 2 모델 신원 표기(예: `mc=…;zf=…`) 형식 — 프로젝트 고유 표기
- [ ] ABBA 블록 연속성 — 블록 회차의 `boot_id` 동일·구간 겹침 없음·블록 사이 블록 밖 단말 측정 없음(measurement-control §3)
- [ ] 실시간 t0 원천 대조(measurement-control §9), 출력 완전성(입력 수 == 결과 수)
- [ ] 하네스 신고 사유와 도출 사유(§2)가 다르면 조립 실패로 멈춤(신고를 믿지 않음)

## 5. 「rc 밖 판정 표」 템플릿(닫힌 목록 — 판정 함수 없음)

- 언제: 생성기 rc 를 그대로 최종 판정으로 쓸 수 없는 경우만 — 예: `regress` 비저하 **미확립**(`not_established`)을 「미확립」 으로 보고하고 나머지로 출하 여부를 정할 때
- 먼저: 구조적 fail 은 이 표가 아니라 동결 전 `expected_fail` 로(thresholds.md §6). 이 표는 `expected_fail` 로 덮지 못하는 항목만
- 고정: **측정 전** 커밋(동결 파일과 같은 커밋 또는 그 전). 측정 뒤 행·허용 상태를 바꾸면 사후 완화 — 바꾸려면 재동결과 같은 절차(사용자 승인 + 재측정)
- 대조는 사람이나 조립 스크립트가 함 — 스킬은 판정 함수를 제공하지 않음(판정 정본은 생성기 하나)

```markdown
## rc 밖 판정 표 — <캠페인>

- 고정 커밋: `<sha>` (동결 파일 sha256 `<앞 12자>`, 고정 시각 <ISO 8601>)
- 입력: 생성기 리포트 `<경로>` — 종료 코드 <n>, §8 판정 상세의 비 pass 항목(fail·invalid·not_established) 전부
- 규칙: 비 pass 항목 집합 ⊆ 허용 목록 → 「목록 안」 / 하나라도 밖 → 「목록 밖」(= 생성기 rc 그대로)

| # | 항목(지표 [when] · 회차/블록) | 허용 상태 | 허용 근거(측정 전) | 결과 상태 | 판정 |
|---|---|---|---|---|---|
| L1 | `<지표>` [<when>] · <블록> | not_established | <비저하 미확립을 보고로 허용하는 근거> | <리포트 값> | 목록 안 / 목록 밖 |

| 결론 | 조건 |
|---|---|
| <목록 안 결론 — 예: 출하 가능, 비저하 미확립 보고> | 목록 밖 0 ∧ invalid 0 |
| <목록 밖 결론 — 예: 출하 불가> | 목록 밖 ≥ 1 또는 invalid ≥ 1 |
```

- invalid 는 허용 목록에 넣지 않음(측정 무효는 판정이 아님 — 재측정)
- 결과 상태 칸은 리포트에서 옮겨 적기만 함(재계산 금지). 표와 리포트 sha 를 보고서에 함께 실음
