# 참조 단말 실행기 — `pm_run.py pass`·`device/pm_detach.sh`

- 목적: measurement-control.md §1(신원)·§2(열 통제)·§10(분리 실행·종료 코드 회수·`boot_id`)을 프로젝트마다 손으로 구현하지 않게 하는 **패스 1개** 실행기
- 범위: S4·S5 단말 패스 1개의 preflight → 신원 → 시작 판정 → 발사 → 폴링 회수. 패스 순서(ABBA)·재측정·timing/samples 행 생성은 프로젝트 래퍼·어댑터 몫
- 판정하지 않음: 측정 대상의 종료 코드는 파일로 남기고, 실패·사유 판단은 조립(assembly.md — `pm_kit.reasons`)이 함
- 형식 정본: 계획 키 = `pm_run.py` 의 `plan_problems`, 산출 폴더 = `scripts/pm_kit/facts.py` 모듈 설명(이 문서와 다르면 코드가 정본)

---

## 1. 명령·종료 코드

```bash
R="${CLAUDE_PLUGIN_ROOT}/skills/port-metrics/scripts/pm_run.py"
python3 "$R" pass --plan pass.json --out <git 무시 폴더> [--serial S] [--adb adb] [--generator <make_report.py>] [--dry-run]
```

- `--generator`: preflight 를 돌릴 생성기. 기본 = 동결 파일 옆 `generator/scripts/make_report.py`(사본), 없으면 설치본
- `--dry-run`: 계획만 JSON 으로 출력(작업 수·첫 작업 줄·발사 명령·필수 출력 수) — adb·preflight 호출 0, 파일 기록 0

| rc | 뜻 | 회차인가 |
|---|---|---|
| 0 | 패스 실행 ∧ 회수 완료(측정 대상 종료 코드는 `exit/` 파일 — 실패 판단은 조립 몫) | 회차 |
| 4 | **시작 안 함**: preflight rc 1·adb 연결 없음·신원 수집·push 실패·앞 패스 생존·시작 조건 불충족·ABBA 시작 대역 하한 미만·`boot_id` 판독 실패 | 아님(`not-started.json` 만) |
| 5 | 종료 코드 미회수·`boot_id` 변화·감독 소멸·회수 상한 초과·단말 폴더 회수(pull) 실패·필수 출력 확인 실패 | 회차(사유 코드 대상) |
| 2 | 형식 오류 — 계획·입력 목록·preflight rc 2·push sha 불일치·원격 명령 원소 상한 초과·이미 발사된 산출 폴더 | 아님 |
| 3 | 예외 | — |

- 자동 재시도·예열 루프·세션 명령·재개 옵션 없음. 하한 미만 rc 4 의 stderr = 「예열 패스를 `warmup: true` 계획으로 따로 실행」
- 같은 `--out`·`run_id` 로 다시 부르면: 앞 시도가 rc 4(발사 전)면 덮어쓰고 진행, `start.json` 이 있으면(발사됨) rc 2 — 새 `run_id`(예: `-re1`)로

## 2. 패스 계획(`port-metrics-pass/1`)

| 키 | 필수 | 내용 |
|---|---|---|
| `schema` | ○ | `port-metrics-pass/1` |
| `run_id` | ○ | `[A-Za-z0-9][A-Za-z0-9._-]*` — 산출 폴더 이름 |
| `stage` | ○ | `S4`·`S5`(참조 실행기는 단말 단계만) |
| `run_kind` | ○ | `perf`·`sampler`·`accuracy` |
| `pacing` | perf ○ | `max`·`realtime` |
| `nonce` | ○ | perf·sampler 결속 값(measurement-control §4) |
| `device_dir` | ○ | 단말 절대 경로. 시도마다 `<device_dir>/<run_id>-<UTC 시각>-<pid>/` 를 만듦 |
| `command` | ○ | argv 목록. 자리표시 `{input}`·`{id}`(per_input 전용 — one_process 는 채우지 않음)·`{input_list}`(one_process 필수)·`{out}` |
| `env` | — | `{이름: 문자열}` — 작업 줄 앞 `env K=V` 로 붙음 |
| `inputs` | ○ | 호스트 입력 목록 파일. 1줄 = `<id>` 또는 `<id><탭><입력>`(입력 생략 = id), id 중복 금지 |
| `inputs_mode` | ○ | `one_process`(목록 파일을 한 프로세스에 — 종료 코드 1개를 전 입력에 적용) / `per_input`(입력마다 실행, 앞 입력이 실패해도 계속) |
| `push[]` | — | `{host, device}` — push 뒤 단말 `sha256sum` 대조(불일치 rc 2), `identity.json` 에 기록 |
| `pull[]` | — | 회수할 단말 경로(`{out}` 자리표시) → `pull/<번호>-<이름>` |
| `required_outputs` | ○ | 입력별 필수 출력 경로 틀(`{id}`·`{input}`·`{out}`). 빈 목록 = 출력 존재 미확인(`outputs_checked: false`) |
| `thresholds` | ○ | 동결 파일 호스트 경로 — preflight·시작 판정 한도(`validity`) |
| `warmup` | — | `true` = 예열 패스(시작 전 기록, ABBA 하한 검사 면제) |
| `abba` | — | `{block, pair, side}` — 있으면(예열 아님) ABBA 시작 대역 하한 검사 |
| `thermal` | ○ | `{pause_c 45, resume_c 38, pause_max_sec 1800, period_sec 5, source}` — `source` = `{mode: "file", path, scale}`(scale ∈ 1·0.1·0.01·0.001) 또는 `{mode: "dumpsys"}` |
| `poll_sec` | — | 시작 판정·회수 폴링 간격(기본 60) |
| `collect_max_sec` | ○ | 회수 상한(초) — 넘으면 rc 5 |

- `command` 는 **exec 로 이어지는 단일 프로세스**여야 함: 감독은 `sh -c "exec <작업 줄>"` 의 pid 하나에만 STOP·CONT 를 보냄 → 측정 대상이 띄운 자식 프로세스는 멈추지 않음(셸 래퍼·`sh -c` 로 감싼 파이프라인 금지 — 형식으로 검사할 수 없음)
- 입력 목록·작업 줄·필수 출력 목록은 **항상 파일로 push** → 입력 수가 늘어도 원격 명령 길이 불변(eng ELS 5,559 발화 계획 330,597 B 가 `adb shell` argv 상한을 넘은 사건)
- 원격 명령 원소 1개 > 32,768 B(`MAX_REMOTE_BYTES`) = 실행 0, rc 2. adb 는 argv 목록으로만 호출(`shell=True` 없음), 호출마다 타임아웃, stdin = `/dev/null`

## 3. 실행 순서

1. `preflight`(생성기 하위 프로세스, `--thresholds` 로 동결 파일 지정) — rc 1 = rc 4, rc 2 = rc 2. 결과를 `preflight.json` 에
2. 신원 수집: `get-state` → `getprop`(model·soc·android)·`Cpus_allowed_list` → 시도 폴더 생성 → 셸·작업 파일·`push[]` push + 단말 `sha256sum` 대조 → `identity.json`
3. **발사 전 busy 검사**: `device_dir` 아래 완료 표지 없는 앞 패스의 감독·대상이 살아 있으면 rc 4(rc 5 로 끝난 앞 패스의 대상이 아직 도는 채로 겹쳐 띄우지 않음)
4. 시작 판정: 배터리 ≤ `start_battery_max_c` ∧ 전 policy `scaling_max_freq == cpuinfo_max_freq`, `poll_sec` 간격·`wait_max_sec` 까지. `abba` 패스(예열 아님)가 `abba_start_battery_min_c` 미만이면 **즉시** rc 4(열원 없이 기다려도 오르지 않음 — eng K0 시도 상한 소진 사건)
5. `boot_id` 시작 → `start.json`(발사 전에 기록 — 이 파일이 있으면 발사된 패스)
6. `pm_detach.sh launch` 발사(감독 셸 분리)
7. 폴링 — 끝 조건 3가지만: 완료 표지 / `boot_id` 변화 / 감독 소멸 연속 2회 확인(+ `collect_max_sec`). adb 끊김은 판독 실패로 보고 계속 폴링
8. `boot_id` 끝 → 단말 폴더 pull → `exit/`·`stdout/`·`stderr/`·`thermal.jsonl` 제자리 → `pull[]` → 필수 출력 확인 → `end.json`

## 4. 산출 폴더 `<out>/<run_id>/`(git 무시 경로)

| 파일 | 내용 |
|---|---|
| `pass.json` | 계획 사본 |
| `preflight.json` | preflight stdout JSON |
| `identity.json` | `device_model`·`soc`·`android`·`cpus_allowed`·`thresholds_path`·`thresholds_sha256`(측정 시점 값)·`generator_sha256`·`git_sha`·`pushed[]`·`serial` |
| `start.json` | `battery_c`·`clock_restored`·`wait_sec`·`warmup`·`boot_id`·`input_ids`·`started_at`·`device_pass_dir` |
| `thermal.jsonl` | 단말에서 쓰고 회수 — `{t_uptime, event: pause|resume|cap|error, temp_c}` |
| `exit/<입력 id>.rc` · `exit/_process.rc` | per_input · one_process 종료 코드. 128 초과 = 신호 종료 |
| `stdout/`·`stderr/` | 작업별 출력 |
| `end.json` | `boot_id_start`·`boot_id_end`·`ended_at`·`end_reason`(done·gone·reboot·timeout)·`outputs_checked`·`outputs_missing`·`runner_rc` |
| `harness-errors.jsonl` | 하네스 오류 1줄 1건(없으면 파일 없음) |
| `not-started.json` | rc 4 일 때만 — 시작 안 한 까닭 |
| `push/`·`device/`·`pull/` | 올린 파일 사본·회수한 단말 폴더 원본·`pull[]` 결과 |

- `identity.json` 의 `cpus_allowed` 는 **adb shell 프로세스** 값 — 측정 대상 값이 아님. S5 `cpuset`·`proc_state`·`core_distribution` 은 측정 대상이 스스로 기록하거나 프로젝트가 수집(§6)
- timing·samples 행은 만들지 않음 — 프로젝트 어댑터가 `stdout/`·`pull/` 에서 만들고, `thermal.jsonl` 의 정지·재개 시각으로 `paused` 표시
- 사실 읽기: `pm_kit.facts.from_pass_dir(<out>/<run_id>)` → 사유 도출(assembly.md)

## 5. 단말 셸 `pm_detach.sh`(POSIX sh — toybox·mksh·dash 대상)

| 하위 명령 | 출력 |
|---|---|
| `launch --dir D --jobs F --period S --pause-c C --resume-c C --pause-max S (--temp-file P --temp-scale X \| --temp-dumpsys)` | `pm-launch <감독 pid>` — `setsid`(없으면 `nohup`)로 adb 세션에서 분리 |
| `status --dir D` | `pm-status done\|running\|gone` |
| `busy --root R` | 살아 있는 앞 패스마다 `pm-busy <폴더>`, 끝에 `pm-busy-checked <수>` |
| `check --list F` | 없는 경로마다 `pm-missing <경로>`, 끝에 `pm-checked <수>` |

- 감독 셸: 작업 줄을 차례로 실행(`HUP` 무시 — 대상에 상속), 종료 코드를 임시 파일 → rename 으로 `exit/<id>.rc`, 끝나면 `done` 표지
- **열 감독(회차 중)은 단말 셸 주 셸**: `period` 마다 온도를 읽어 > `pause_c` 면 `kill -STOP`, ≤ `resume_c` 면 `kill -CONT`. 정지 누계 > `pause_max` 면 CONT 뒤 그 패스 끝까지 더는 정지시키지 않고 완주(`cap` 사건). 보내는 신호는 STOP·CONT 뿐
  - 기본 45 / 38 °C / 1800 s(measurement-control §2). 계획 값이 다르면 실행기가 stderr 에 경고(값은 `pass.json` 에 남음)
  - `cap` 사건이 난 패스는 완주해도 사유 코드 **R3**(상한 뒤 구간 = 열 통제 밖)
  - 온도 원천: `--temp-file`(sysfs·시험용, 정수 × scale) 또는 `--temp-dumpsys`(`Current temperatures from HAL:` 절의 배터리 `mType=2` — `Cached temperatures` 금지). 판독 실패 = 그 주기 건너뜀 + `error` 줄(정지시키지 않음 → 조립 때 R3 「열 기록 불완전」)
  - 셈은 정수만(온도 1/1000 °C, 시간 1/10 s) — mksh 32 비트 정수 안
- 금지 구문(정적 시험으로 강제): `/proc/…` 를 리다이렉트로 필터에 주는 꼴(`tr … < /proc/<pid>/cmdline` — 대상 소멸 때 toybox `tr` 정지, eng 1 h 49 min·1 h 20 min 사건), 서브셸 안 `kill`(mksh 에서 부모 종료), 배시 전용 문법
- 생존 판정 = `kill -0` + `/proc/<pid>/stat` 을 `cat` 으로 읽어 셸 변수로(Z·X = 소멸), 판독 실패가 이어지면 소멸

## 6. S5 `app_process` 구동 틀(문서 템플릿 — 코드 없음)

- 용도: 앱 재설치 없이 A/B 구성을 바꿔 S5 엔진 경로를 재는 구동(eng m5 §9.7 선례). `CLASSPATH`·`java.library.path` 를 바꿔 무설치 전환

```json
{"command": ["app_process", "-Djava.library.path=/data/local/tmp/pm/lib/{side}", "/system/bin",
             "com.example.perf.PerfDriver", "--list", "{input_list}", "--out", "{out}"],
 "env": {"CLASSPATH": "/data/local/tmp/pm/driver.apk"},
 "inputs_mode": "one_process"}
```

- `{side}` 는 자리표시가 아님 — 프로젝트 래퍼가 A·B 계획 파일을 따로 만들 때 경로를 채움(`push[]` 로 `lib/a`·`lib/b` 를 올리고 sha 대조)
- 수집 위치: 구동기(PerfDriver)가 시작 때 자기 `/proc/self/cpuset`·`/proc/self/status`(`Cpus_allowed_list`)를 `{out}` 에 기록, `core_distribution` = 스레드별 `/proc/self/task/<tid>/stat` 39번째 필드(실행 코어) 표본, `proc_state` = `app_process` 는 앱 프로세스 상태가 없으므로 `shell(app_process)` 처럼 사실대로
- 한계 표기(리포트·계획서): `app_process` 는 **출하 프로세스 상태(top-app·foreground)가 아님** — cpuset·스케줄 그룹이 앱과 다를 수 있어 measurement-control §7 의 S5 성능 판정 근거로 바로 쓰지 않음. 출하 상태 S5 와 같은 단말에서 한 번 대조해 차이를 기록한 뒤 쓰임새(A/B 상대 비교 등)를 정함

## 7. 한계(호스트 시험으로 재현 못 함)

- 측정 대상의 **자식 프로세스는 정지되지 않음**(§2 단일 프로세스 규칙으로만 막음)
- `busybox sh` 미시험(시험 키트는 dash 필수 + mksh 가 있으면 실행, 없으면 skip 사유 출력)
- `dumpsys thermalservice` 출력 형식은 실기 1종(SM-S926N·Android 17)에서만 대조 — 다른 기종은 파서 = 시험 문자열 기준
- toybox·mksh 의 실제 단말 동작(`tr` 정지·서브셸 kill)은 실기 미확인 — 구문 금지로만 막음
- 위 4가지 때문에 **1.0.37 반영 전 실기 스모크 1회** 필요(§8) — 2026-12-04 SM-S926N(Android 17)에서 1·2·3·5번 통과(HAL 배터리 판독 = `dumpsys battery` ÷ 10, mksh 주 셸 STOP → /proc 상태 T·CONT → S, busy 0), 4번(USB 분리)·busybox·toybox `tr` 정지는 미확인. 장시간 캠페인 전에는 그 캠페인 명령으로 소규모 실측을 한 번 더 함

## 8. 실기 스모크 절차(약 10분)

- 단말은 **사람이 지정**(측정 중·다른 세션 배정 단말 금지). `--serial` 을 늘 명시
- 준비: 임시 git 저장소에서 `make_report.py init-thresholds --campaign smoke --stages S4 --input-kind audio` → limit 기입·`frozen_at` → 동결 파일·사본 커밋(preflight rc 0 확인)

| # | 확인 | 계획 | 통과 기준 |
|---|---|---|---|
| 1 | 계획 해석 | 아래 2번 계획으로 `--dry-run` | rc 0, adb 호출 0 |
| 2 | 발사·회수·HAL 온도 | `per_input`, 입력 2개, `command` = `["sleep", "{input}"]`(입력 값 20), `thermal.source` = dumpsys | rc 0, `exit/*.rc` 2개 = 0, `start.json` `battery_c` ≈ `dumpsys battery` 의 `temperature` ÷ 10(±1 °C) |
| 3 | STOP·CONT(mksh 실기) | `sleep 120`, `source` = file(`/data/local/tmp/pm-smoke/temp`, scale 0.001) — 시작 판정도 이 파일을 읽으므로 먼저 `30000` 기록 | 도중 `46000` 기록 → `pause`, 30 s 뒤 `37000` → `resume`. 정지 중 `cat /proc/<target.pid 값>/stat` 3번째 필드 = T, 재개 뒤 = S. `sleep` 은 벽시계 마감이라 정지해도 종료가 늦지 않음(지연으로 보려면 CPU 를 쓰는 대상) |
| 4 | 끊김 내성(선택) | 3번 도중 USB 분리 → 재연결 | rc 0, `harness-errors.jsonl` 없음 또는 폴링 판독 실패만, 대상 중단 0 |
| 5 | busy·정리 | 끝난 뒤 `pm_detach.sh busy --root <device_dir>` | `pm-busy` 줄 0. 단말 폴더 정리는 사람이 |

- 결과(rc·파일 목록·thermal.jsonl)를 git 무시 경로에 남기고, 통과 여부를 개정 기록에 1줄로 적음
