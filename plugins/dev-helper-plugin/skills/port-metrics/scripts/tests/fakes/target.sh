#!/bin/sh
# 가짜 측정 대상(시험용): target.sh <기록 파일> <0.05 초 주기 수> <종료 코드> [<출력 파일>]
# 기록 파일: "start <pid> <uptime>" · "signal <이름>"(받은 TERM·INT·HUP) · "end <종료 코드> <uptime>".
# STOP 은 잡을 수 없으므로 주기 수 × 0.05 초보다 길어진 실행 시간으로 관측함.
set -u
log=$1
ticks=$2
rc=$3
out=${4:-}
trap 'echo "signal TERM" >>"$log"' TERM
trap 'echo "signal INT" >>"$log"' INT
trap 'echo "signal HUP" >>"$log"' HUP
up=$(cat /proc/uptime)
echo "start $$ ${up%% *}" >>"$log"
count=0
while [ "$count" -lt "$ticks" ]; do
  sleep 0.05
  count=$((count + 1))
done
if [ -n "$out" ]; then
  echo "output" >"$out"
fi
up=$(cat /proc/uptime)
echo "end $rc ${up%% *}" >>"$log"
exit "$rc"
