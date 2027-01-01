#!/bin/bash
# 사용자가 승인한 경로만 정리함. 기본은 미리보기.
# 사용법: disk_clean.sh <목록.txt>                                미리보기
#         disk_clean.sh <목록.txt> --apply --count N              휴지통으로 이동
#         disk_clean.sh <목록.txt> --apply --count N --permanent  바로 삭제 (되돌릴 수 없음)
# 목록은 한 줄에 절대경로 하나. N은 미리보기에 나온 개수와 같아야 함.
set -u
export LC_ALL=C
DATA_DIR="${DISK_MANAGE_DIR:-$HOME/Documents/claude/disk}"
mkdir -p "$DATA_DIR/logs"
DATA_DIR="$(cd "$DATA_DIR" && pwd -P)"
LOG="$DATA_DIR/logs/clean.log"
LIST="${1:-}"; [ -f "$LIST" ] || { sed -n '2,7p' "$0"; exit 1; }; shift
APPLY=0; PERM=0; COUNT=-1
while [ $# -gt 0 ]; do case "$1" in
  --apply) APPLY=1;; --permanent) PERM=1;; --count) COUNT="${2:-}"; shift;; *) echo "알 수 없는 옵션: $1"; exit 1;; esac; shift; done
H="$(cd "$HOME" && pwd -P)"; C="$(dirname "$DATA_DIR")"

refuse() {  # 지우면 안 되는 경로면 이유를 출력
  local p="$1" k
  case "$p" in "$H"/*) ;; *) echo "홈 폴더 밖"; return;; esac
  case "$p/" in */.git/*) echo "git 저장소 내부"; return;; esac
  for k in "$C/config" "$C/backup" "$DATA_DIR" "$C/setup" "$C/repos" "$H/.claude" "$H/.zshrc" "$H/.zprofile" "$H/.ssh" "$H/.gnupg" "$H/.local" "$H/Library/Keychains" "$H/Library/Mobile Documents" "$H/Library/Application Support/Claude"; do
    case "$p/" in "$k"/*) echo "보호 경로"; return;; esac
    case "$k/" in "$p"/*) echo "보호 경로를 포함"; return;; esac
  done
  for k in Desktop Documents Downloads Library Library/Caches Library/Developer "Library/Application Support" Library/Containers Movies Music Pictures Public .Trash; do
    [ "$p" = "$H/$k" ] && { echo "최상위 폴더"; return; }
  done
  # 문서 폴더 바로 아래의 폴더는 작업 묶음 전체라 통째로 지우지 않음
  if [ "$(dirname "$p")" = "$H/Documents" ] && [ -d "$p" ]; then echo "문서 폴더의 최상위 작업 폴더"; fi
}
T="$(mktemp)"; BAD=0
while IFS= read -r raw || [ -n "$raw" ]; do
  case "$raw" in ''|'#'*) continue;; esac
  raw="${raw%/}"
  if [ ! -e "$raw" ] && [ ! -L "$raw" ]; then echo "  없음     $raw"; continue; fi
  b="$(basename "$raw")"
  case "$b" in .|..) echo "  거부     $raw"; BAD=1; continue;; esac
  p="$(cd "$(dirname "$raw")" && pwd -P)/$b"
  why="$(refuse "$p")"
  if [ -n "$why" ]; then echo "  거부     $p ($why)"; BAD=1; continue; fi
  printf '%s\t%s\n' "$(du -xsk "$p" 2>/dev/null | awk '{print $1}')" "$p" >> "$T"
done < "$LIST"
N=$(grep -c . "$T"); SUM=$(awk -F'\t' '{s+=$1} END{printf "%.2f",s/1048576}' "$T")
awk -F'\t' '{printf "  %8.2fGB  %s\n",$1/1048576,$2}' "$T"
echo "대상 ${N}개, 합계 ${SUM}GB"
[ "$BAD" = 1 ] && { echo "거부된 경로가 있어 아무것도 지우지 않습니다. 목록에서 빼 주세요."; rm -f "$T"; exit 2; }
if [ "$APPLY" = 0 ]; then echo "미리보기입니다. 아무것도 지우지 않았습니다."; rm -f "$T"; exit 0; fi
[ "$N" -gt 0 ] && [ "$COUNT" = "$N" ] || { echo "--count 값이 대상 개수(${N})와 다릅니다. 중단합니다."; rm -f "$T"; exit 3; }
FAIL=0
while IFS="$(printf '\t')" read -r k p; do
  if [ "$PERM" = 1 ]; then rm -rf -- "$p"; M=삭제
  elif [ -x /usr/bin/trash ]; then /usr/bin/trash "$p"; M=휴지통
  else mkdir -p "$H/.Trash"; mv -n -- "$p" "$H/.Trash/$(basename "$p").$(date +%H%M%S)-$$-$RANDOM"; M=휴지통; fi
  if [ -e "$p" ]; then echo "  실패 $p"; FAIL=1; M=실패; fi
  printf '%s\t%s\t%s\t%s\n' "$(date '+%F %T')" "$M" "$k" "$p" >> "$LOG"
done < "$T"
rm -f "$T"
if [ "$FAIL" = 1 ]; then echo "일부 경로를 정리하지 못했습니다."
elif [ "$PERM" = 1 ]; then echo "삭제를 마쳤습니다."
else echo "휴지통으로 옮겼습니다. 휴지통을 비워야 공간이 실제로 늘어납니다."; fi
exit $FAIL
