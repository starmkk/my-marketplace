#!/bin/bash
# 폴더별 사용량을 기록함 (읽기 전용). 결과: $DISK_MANAGE_DIR/snapshots/<시각>.tsv
# 환경 변수: DISK_MANAGE_DIR(기록 위치, 기본 ~/Documents/claude/disk) · MIN_KB(생략 기준)
set -u
export LC_ALL=C
DATA_DIR="${DISK_MANAGE_DIR:-$HOME/Documents/claude/disk}"
MIN_KB="${MIN_KB:-10240}"   # 10MB 미만 폴더는 생략
mkdir -p "$DATA_DIR/snapshots"
OUT="$DATA_DIR/snapshots/$(date +%Y%m%d-%H%M%S).tsv"
ERR="$DATA_DIR/logs/snapshot-errors.log"; mkdir -p "$DATA_DIR/logs"; : > "$ERR"
VOL="/"; [ -d /System/Volumes/Data ] && VOL="/System/Volumes/Data"
scan() {  # scan <경로> <깊이>
  [ -d "$1" ] || return 0
  du -xk -d "$2" "$1" 2>>"$ERR" | awk -v m="$MIN_KB" '{k=$1; sub(/^[0-9]+[ \t]+/,""); if (k>=m) printf "%s\t%s\n",k,$0}'
}
{
  df -k "$VOL" | awk 'NR==2{printf "#DISK\t%s\t%s\t%s\n",$2,$3,$4}'
  scan "$HOME" 5
  scan /Applications 1
  scan /Library 2
  scan /opt 3
  scan /usr/local 2
  scan /private/var/vm 1
  scan /private/var/folders 3
  scan /private/tmp 2
} > "$OUT.part" && mv "$OUT.part" "$OUT"
awk -F'\t' '/^#DISK/{printf "전체 %.0fGB / 여유 %.0fGB\n",$2/1048576,$4/1048576}' "$OUT"
# 홈 폴더에서 막힌 항목만 권한 문제로 안내함. 나머지는 권한을 줘도 macOS 가 막는 시스템 항목임
TOTAL_N=$(grep -c . "$ERR")
USER_N=$(grep -cF "$HOME/" "$ERR")
SYS_N=$((TOTAL_N - USER_N))
if [ "$USER_N" -gt 0 ]; then
  echo "[확인 필요] 홈 폴더에서 읽지 못한 항목 ${USER_N}개. 터미널의 '전체 디스크 접근 권한'을 확인하고 터미널을 다시 여세요."
fi
if [ "$SYS_N" -gt 0 ]; then
  echo "시스템 보호 항목 ${SYS_N}개는 제외했습니다 (정상, 조치 불필요)."
fi
echo "기록: $OUT"
