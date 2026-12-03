#!/bin/sh
# port-metrics 단말 분리 실행·열 감독 셸(POSIX sh — toybox·mksh·dash 대상).
#
#   pm_detach.sh launch --dir D --jobs F --period SEC --pause-c C --resume-c C
#                       --pause-max SEC (--temp-file P --temp-scale S | --temp-dumpsys)
#   pm_detach.sh status --dir D          → "pm-status done|running|gone"
#   pm_detach.sh busy --root R           → 아직 도는 패스 폴더마다 "pm-busy <폴더>", 끝에
#                                          "pm-busy-checked <살핀 폴더 수>"
#   pm_detach.sh check --list F          → 없는 경로마다 "pm-missing <경로>", 끝에 "pm-checked <수>"
#
# launch 는 감독 셸(supervise)을 adb 세션에서 분리해 띄우고 "pm-launch <pid>" 를 찍고 끝남.
# 감독 셸은 jobs 파일(1줄 = "<id> <셸 인용된 명령>", 환경 변수는 명령 앞 env 로)을 차례로
# 실행하고, 종료 코드를
# exit/<id>.rc 에 임시 파일 → rename 으로 남기며, 전부 끝나면 done 표지를 만듦.
#
# 불변식(시험으로 고정):
# - 측정 대상에 보내는 신호는 STOP·CONT 뿐이고 감독 주 셸에서만 보냄(서브셸 안 kill 금지 —
#   mksh 에서 부모가 죽음)
# - /proc 파일은 cat 으로 읽어 셸 변수로만 다룸(필터에 리다이렉트로 주면 대상 소멸 때 toybox 가 멈춤)
# - 온도 판독 실패는 그 주기를 건너뛰고 오류 줄만 남김(정지시키지 않음)
# - 셈은 정수만(온도 = 1/1000 degC, 시간 = 1/10 초) — mksh 32 비트 정수 안에서 넘치지 않게

set -u

PM_SH=${PM_SH:-sh}
SETTLE_TRIES=50
STAT_TRIES=3

die() {
  printf 'pm_detach: %s\n' "$1" >&2
  exit 2
}

# to_fixed <음이 아닌 십진수> <소수 자릿수 1|3> → FIXED(정수). 형식 위반 = 1
to_fixed() {
  tf_value=$1
  case "$tf_value" in
    '' | *[!0-9.]* | *.*.* | .) return 1 ;;
  esac
  case "$tf_value" in
    *.*)
      tf_int=${tf_value%%.*}
      tf_frac=${tf_value#*.}
      ;;
    *)
      tf_int=$tf_value
      tf_frac=
      ;;
  esac
  tf_frac="${tf_frac}000"
  if [ "$2" -eq 1 ]; then
    tf_rest=${tf_frac#?}
  else
    tf_rest=${tf_frac#???}
  fi
  tf_frac=${tf_frac%"$tf_rest"}
  while :; do
    case "$tf_int" in
      0?*) tf_int=${tf_int#0} ;;
      *) break ;;
    esac
  done
  while :; do
    case "$tf_frac" in
      0?*) tf_frac=${tf_frac#0} ;;
      *) break ;;
    esac
  done
  [ -n "$tf_int" ] || tf_int=0
  if [ "$2" -eq 1 ]; then
    FIXED=$((tf_int * 10 + tf_frac))
  else
    FIXED=$((tf_int * 1000 + tf_frac))
  fi
  return 0
}

# alive <pid>: 살아 있음 = kill -0 통과 ∧ /proc 상태가 Z·X 가 아님. 판독 실패가 이어지면 소멸
alive() {
  case "$1" in
    '' | *[!0-9]*) return 1 ;;
  esac
  kill -0 "$1" 2>/dev/null || return 1
  al_try=0
  while [ "$al_try" -lt "$STAT_TRIES" ]; do
    # "pid (이름) 상태 …" — 이름에 공백·괄호가 있을 수 있어 마지막 ") " 뒤 첫 낱말을 씀
    al_state=$(cat "/proc/$1/stat" 2>/dev/null)
    al_state=${al_state##*) }
    al_state=${al_state%% *}
    case "$al_state" in
      Z | X | x) return 1 ;;
      ?) return 0 ;;
    esac
    al_try=$((al_try + 1))
  done
  return 1
}

# now_clock → NOW_RAW(기록용 초), NOW_DS(1/10 초 정수). /proc/uptime 판독 실패 = 1
now_clock() {
  NOW_RAW=$(cat /proc/uptime 2>/dev/null)
  NOW_RAW=${NOW_RAW%% *}
  to_fixed "$NOW_RAW" 1 || return 1
  NOW_DS=$FIXED
  return 0
}

# read_temp → TEMP_MC(1/1000 degC 정수). 판독·형식 실패 = 1
read_temp() {
  if [ -n "$temp_file" ]; then
    rt_raw=$(cat "$temp_file" 2>/dev/null)
    case "$rt_raw" in
      '' | *[!0-9]*) return 1 ;;
    esac
    while :; do
      case "$rt_raw" in
        0?*) rt_raw=${rt_raw#0} ;;
        *) break ;;
      esac
    done
    TEMP_MC=$((rt_raw * temp_mult))
    return 0
  fi
  # HAL 실시간 절의 배터리(mType=2) 값만 — Cached temperatures 절은 쓰지 않음
  rt_raw=$(dumpsys thermalservice 2>/dev/null |
    sed -n '/^Current temperatures from HAL:/,/^[A-Z][^{]*:$/p' |
    sed -n 's/.*mValue=\([0-9.]*\),.*mType=2[^0-9].*/\1/p' |
    head -n 1)
  to_fixed "$rt_raw" 3 || return 1
  TEMP_MC=$FIXED
  return 0
}

# fmt_mc <1/1000 degC> → TEMP_TEXT(JSON 수)
fmt_mc() {
  fm_frac=$(($1 % 1000))
  case ${#fm_frac} in
    1) fm_frac=00$fm_frac ;;
    2) fm_frac=0$fm_frac ;;
  esac
  TEMP_TEXT=$(($1 / 1000)).$fm_frac
}

log_event() {
  printf '{"t_uptime": %s, "event": "%s", "temp_c": %s}\n' "$NOW_RAW" "$1" "$2" \
    >>"$dir/thermal.jsonl"
}

# 열 감독 1주기 — 감독 주 셸에서만 호출(STOP·CONT 를 여기서 보냄)
thermal_tick() {
  if ! now_clock; then
    # 시각을 못 읽으면 정지 길이를 셀 수 없음 — 그 주기는 건너뛰고 오류 줄만(정지시키지 않음)
    NOW_RAW=null
    if [ "$temp_failed" -eq 0 ]; then
      temp_failed=1
      log_event error null
    fi
    return 0
  fi
  if read_temp; then
    temp_ok=1
    temp_failed=0
    fmt_mc "$TEMP_MC"
  else
    temp_ok=0
    TEMP_TEXT=null
    if [ "$temp_failed" -eq 0 ]; then
      temp_failed=1
      log_event error null
    fi
  fi
  if [ "$paused" -eq 1 ]; then
    tt_elapsed=$((NOW_DS - pause_start))
    if [ $((pause_total + tt_elapsed)) -gt "$pause_max_ds" ]; then
      # 정지 상한 초과: 재개시키고 더는 정지시키지 않음(대상은 완주)
      kill -CONT "$target_pid" 2>/dev/null
      paused=0
      capped=1
      pause_total=$((pause_total + tt_elapsed))
      log_event cap "$TEMP_TEXT"
    elif [ "$temp_ok" -eq 1 ] && [ "$TEMP_MC" -le "$resume_mc" ]; then
      kill -CONT "$target_pid" 2>/dev/null
      paused=0
      pause_total=$((pause_total + tt_elapsed))
      log_event resume "$TEMP_TEXT"
    fi
  elif [ "$capped" -eq 0 ] && [ "$temp_ok" -eq 1 ] && [ "$TEMP_MC" -gt "$pause_mc" ]; then
    kill -STOP "$target_pid" 2>/dev/null
    paused=1
    pause_start=$NOW_DS
    log_event pause "$TEMP_TEXT"
  fi
  return 0
}

write_atomic() {
  printf '%s\n' "$2" >"$1.tmp" && mv "$1.tmp" "$1"
}

parse_args() {
  dir=
  root=
  jobs=
  list=
  period=
  pause_c=
  resume_c=
  pause_max=
  temp_file=
  temp_scale=
  temp_dumpsys=0
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --temp-dumpsys)
        temp_dumpsys=1
        shift
        continue
        ;;
    esac
    [ "$#" -ge 2 ] || die "$1: 값 없음"
    case "$1" in
      --dir) dir=$2 ;;
      --root) root=$2 ;;
      --jobs) jobs=$2 ;;
      --list) list=$2 ;;
      --period) period=$2 ;;
      --pause-c) pause_c=$2 ;;
      --resume-c) resume_c=$2 ;;
      --pause-max) pause_max=$2 ;;
      --temp-file) temp_file=$2 ;;
      --temp-scale) temp_scale=$2 ;;
      *) die "미지 인자 $1" ;;
    esac
    shift 2
  done
}

check_run_args() {
  [ -d "$dir" ] || die "--dir 폴더 없음"
  [ -f "$jobs" ] || die "--jobs 파일 없음"
  to_fixed "$period" 3 || die "--period 는 수"
  [ "$FIXED" -gt 0 ] || die "--period 는 0 보다 커야 함"
  to_fixed "$pause_c" 3 || die "--pause-c 는 수"
  pause_mc=$FIXED
  to_fixed "$resume_c" 3 || die "--resume-c 는 수"
  resume_mc=$FIXED
  [ "$resume_mc" -lt "$pause_mc" ] || die "--resume-c 는 --pause-c 보다 낮아야 함"
  to_fixed "$pause_max" 1 || die "--pause-max 는 수"
  pause_max_ds=$FIXED
  if [ -n "$temp_file" ] && [ "$temp_dumpsys" -eq 0 ]; then
    case "$temp_scale" in
      1) temp_mult=1000 ;;
      0.1) temp_mult=100 ;;
      0.01) temp_mult=10 ;;
      0.001) temp_mult=1 ;;
      *) die "--temp-scale 는 1·0.1·0.01·0.001 중 하나" ;;
    esac
  elif [ -z "$temp_file" ] && [ "$temp_dumpsys" -eq 1 ]; then
    temp_mult=0
  else
    die "온도 원천은 --temp-file(+ --temp-scale) 또는 --temp-dumpsys 중 하나"
  fi
}

cmd_launch() {
  parse_args "$@"
  check_run_args
  [ ! -e "$dir/supervisor.pid" ] || die "$dir: 이미 발사된 폴더"
  mkdir -p "$dir/exit" "$dir/stdout" "$dir/stderr" "$dir/out" || die "$dir: 폴더 생성 실패"
  if command -v setsid >/dev/null 2>&1; then
    setsid "$PM_SH" "$0" supervise "$@" </dev/null >"$dir/supervisor.log" 2>&1 &
  else
    nohup "$PM_SH" "$0" supervise "$@" </dev/null >"$dir/supervisor.log" 2>&1 &
  fi
  cl_try=0
  while [ ! -f "$dir/supervisor.pid" ] && [ "$cl_try" -lt "$SETTLE_TRIES" ]; do
    sleep 0.1
    cl_try=$((cl_try + 1))
  done
  [ -f "$dir/supervisor.pid" ] || {
    printf 'pm_detach: 감독 셸이 뜨지 않음\n' >&2
    exit 1
  }
  printf 'pm-launch %s\n' "$(cat "$dir/supervisor.pid")"
}

cmd_supervise() {
  parse_args "$@"
  check_run_args
  # adb 세션이 끊겨도 죽지 않게: HUP 무시는 측정 대상에도 상속됨
  trap '' HUP
  paused=0
  capped=0
  pause_start=0
  pause_total=0
  temp_failed=0
  : >>"$dir/thermal.jsonl"
  write_atomic "$dir/supervisor.pid" "$$"
  exec 3<"$jobs"
  while read -r job_id job_cmd <&3; do
    [ -n "$job_id" ] || continue
    "$PM_SH" -c "exec $job_cmd" </dev/null 3<&- \
      >"$dir/stdout/$job_id.txt" 2>"$dir/stderr/$job_id.txt" &
    target_pid=$!
    write_atomic "$dir/target.pid" "$target_pid"
    while alive "$target_pid"; do
      thermal_tick
      sleep "$period"
    done
    wait "$target_pid"
    job_rc=$?
    if [ "$paused" -eq 1 ]; then
      # 막 끝난 대상에 STOP 이 간 경우: 정지 상태를 다음 작업으로 넘기지 않고 구간을 닫음
      paused=0
      if now_clock; then
        pause_total=$((pause_total + NOW_DS - pause_start))
        log_event resume null
      fi
    fi
    write_atomic "$dir/exit/$job_id.rc" "$job_rc"
  done
  exec 3<&-
  write_atomic "$dir/done" "done"
}

cmd_status() {
  parse_args "$@"
  [ -n "$dir" ] || die "--dir 없음"
  if [ -f "$dir/done" ]; then
    echo "pm-status done"
    return 0
  fi
  cs_pid=$(cat "$dir/supervisor.pid" 2>/dev/null)
  if alive "$cs_pid"; then
    echo "pm-status running"
  elif [ -f "$dir/done" ]; then
    echo "pm-status done"
  else
    echo "pm-status gone"
  fi
}

# 발사 전 확인: root 아래 패스 폴더 가운데 완료 표지가 없고 감독·대상이 살아 있는 것
cmd_busy() {
  parse_args "$@"
  [ -d "$root" ] || die "--root 폴더 없음"
  cb_count=0
  for cb_dir in "$root"/*/; do
    [ -d "$cb_dir" ] || continue
    cb_dir=${cb_dir%/}
    cb_count=$((cb_count + 1))
    [ ! -f "$cb_dir/done" ] || continue
    cb_sup=$(cat "$cb_dir/supervisor.pid" 2>/dev/null)
    cb_target=$(cat "$cb_dir/target.pid" 2>/dev/null)
    if alive "$cb_sup" || alive "$cb_target"; then
      printf 'pm-busy %s\n' "$cb_dir"
    fi
  done
  printf 'pm-busy-checked %s\n' "$cb_count"
}

cmd_check() {
  parse_args "$@"
  [ -f "$list" ] || die "--list 파일 없음"
  cc_count=0
  exec 3<"$list"
  while read -r cc_path <&3; do
    [ -n "$cc_path" ] || continue
    cc_count=$((cc_count + 1))
    [ -e "$cc_path" ] || printf 'pm-missing %s\n' "$cc_path"
  done
  exec 3<&-
  printf 'pm-checked %s\n' "$cc_count"
}

[ "$#" -ge 1 ] || die "명령 없음(launch|status|busy|check)"
command=$1
shift
case "$command" in
  launch) cmd_launch "$@" ;;
  supervise) cmd_supervise "$@" ;;
  status) cmd_status "$@" ;;
  busy) cmd_busy "$@" ;;
  check) cmd_check "$@" ;;
  *) die "미지 명령 $command" ;;
esac
