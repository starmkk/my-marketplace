---
name: disk-manage
description: >
  macOS 디스크 사용량을 기록하고 이전 기록과 비교해 늘어난 경로를 찾은 뒤, 불필요한 파일을 사용자 승인 후에만
  정리하는 스킬 — scripts/disk_snapshot.sh·disk_diff.sh·disk_candidates.sh·disk_clean.sh. "디스크 점검해줘",
  "디스크 정리", "용량 확보", "왜 용량이 늘었어", "디스크 상태", "저장 공간 부족", "disk usage",
  "free up space" 가 언급될 때 사용하라.
---

# disk-manage — 디스크 점검·정리

**기록 → 비교 → 후보 검색 → 승인 → 정리 → 재기록** 순서로 진행하고, 보고에 실제로 확보된 용량을 넣는다.

```bash
S="${CLAUDE_PLUGIN_ROOT}/skills/disk-manage/scripts"
bash "$S/disk_snapshot.sh"                       # 현재 사용량 기록 (읽기 전용, 몇 분)
bash "$S/disk_diff.sh" [<이전.tsv> [<이후.tsv>]]  # 비교 (인자가 없으면 직전 ↔ 최신)
bash "$S/disk_candidates.sh" [--dup]             # 정리 후보 (읽기 전용, --dup 은 큰 파일 중복까지)
bash "$S/disk_clean.sh" <목록.txt>               # 미리보기 (기본 동작, 지우지 않음)
bash "$S/disk_clean.sh" <목록.txt> --apply --count <N> [--permanent]
```

- 기록 위치: `${DISK_MANAGE_DIR:-~/Documents/claude/disk}` — `snapshots/`(사용량) · `reports/`(후보) ·
  `logs/clean.log`(정리 이력) · `BASELINE.md`(있으면 먼저 읽음 — 기준 기록, 외장 원본 위치 등 이 기기의 정보)
- 첫 기록은 몇 분 걸림 — Bash `timeout` 을 600000 으로 주거나 백그라운드로 실행

## 절차

1. `BASELINE.md` 가 있으면 읽고 `disk_snapshot.sh` 로 현재 상태를 기록
2. `disk_diff.sh` 로 비교 — `BASELINE.md` 에 기준 기록이 있으면 그 파일과도 한 번 비교
3. `disk_candidates.sh` 로 후보 검색
4. 늘어난 경로와 원인, 정리 후보(전체 경로·크기·지우면 잃는 것)를 표로 보고
5. AskUserQuestion 으로 지울 경로를 승인받음 — 질문 전에 전체 경로와 크기를 먼저 출력
6. 승인된 경로만 `reports/approved-<YYYYMMDD-HHMMSS>.txt` 에 한 줄에 하나씩 적고 미리보기 실행
7. 미리보기가 승인 내용과 같으면 `--apply --count <N>` 실행
8. `disk_snapshot.sh` 를 다시 실행해 실제 확보량을 보고

## 안전 규칙

- 승인 없이 지우지 않음. 지난 대화의 승인은 이번 정리에 쓰지 않음
- `rm` · `find -delete` · `diskutil erase*` 를 직접 쓰지 않고 `disk_clean.sh` 만 사용
- 기본은 휴지통 이동. `--permanent` 는 되돌릴 수 없음을 알리고 따로 승인받은 경우에만 사용
- 휴지통 비우기는 사용자가 Finder 에서 직접 함 — 비우기 전에는 여유 공간이 늘지 않음을 알림
- 외장 디스크(`/Volumes`)는 대상이 아님(스크립트가 홈 폴더 밖을 거부)
- 학습된 모델·체크포인트·음성 데이터·`.git` 은 다시 만들기 어려우므로 기본 제외
- 외장 원본이 있는 작업 파일은 지우기 전에 원본에 같은 파일이 있는지 확인해 함께 보고
- 확인 창을 강제하려면 사용자 `settings.json` 의 `permissions.ask` 에 `Bash(*disk_clean.sh*--apply*)` 추가를 권함

## 후보 분류

| 분류 | 뜻 | 처리 |
|---|---|---|
| A | 캐시·`node_modules` 등 다시 만들 수 있음 | 먼저 제안. 다음 빌드가 느려질 수 있음을 알림 |
| B | 빌드 결과·가상환경·큰 파일·압축 파일 | 하나씩 용도를 확인하고 판단을 받음 |
| C | 7일 넘게 쓰지 않은 Claude 임시 폴더·휴지통 | 진행 중인 세션이 없는지 확인 후 제안 |

## 해석 주의

- **실제 증가량은 「여유 공간 변화」로 판단** — 경로 증가 합계가 이보다 훨씬 크면 「전체 디스크 접근 권한」을
  새로 켜서 안 보이던 폴더가 집계된 것일 수 있음(실측: `Library` +1.5GB 중 약 1.4GB, 실제 증가는 0.4GB)
- 권한 상태가 다른 기록끼리 비교하지 않음 — 권한을 바꿨으면 새로 기록해 기준으로 삼음
- 10MB 미만 폴더는 기록하지 않아, 이 크기를 넘는 순간 0 에서 늘어난 것으로 표시됨
- APFS 는 복제한 파일이 공간을 공유하므로 지운 크기보다 확보량이 적을 수 있음
- Time Machine 로컬 스냅샷이 공간을 붙잡을 수 있음: `tmutil listlocalsnapshots /`
- 검증: `bash skills/disk-manage/scripts/test-disk-manage.sh`
