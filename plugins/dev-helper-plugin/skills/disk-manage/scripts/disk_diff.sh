#!/bin/bash
# 두 기록을 비교해 어느 경로가 늘고 줄었는지 보여줌.
# 사용법: disk_diff.sh            (직전 기록과 최신 기록)
#         disk_diff.sh <이전.tsv> [<이후.tsv>]
set -u
export LC_ALL=C
DATA_DIR="${DISK_MANAGE_DIR:-$HOME/Documents/claude/disk}"
S="$DATA_DIR/snapshots"; TOP="${TOP:-25}"
# 파일명이 시각이라 glob 순서가 곧 시간순임
LATEST=""; PREV=""
for f in "$S"/*.tsv; do
  if [ -f "$f" ]; then PREV="$LATEST"; LATEST="$f"; fi
done
OLDF="${1:-$PREV}"
NEWF="${2:-$LATEST}"
if [ ! -f "$OLDF" ] || [ ! -f "$NEWF" ] || [ "$OLDF" = "$NEWF" ]; then
  echo "비교할 기록이 2개 필요합니다. disk_snapshot.sh 를 먼저 실행하세요."
  exit 1
fi
echo "이전: $(basename "$OLDF")"; echo "이후: $(basename "$NEWF")"
RES="$(awk -F'\t' '
  FNR==1{fi++}
  /^#DISK/{avail[fi]=$4; next}
  fi==1{o[$2]=$1; all[$2]=1}
  fi==2{n[$2]=$1; all[$2]=1}
  END{
    for(p in all) g[p]=n[p]-o[p]
    # 변화의 90% 이상이 한 하위 폴더에서 나온 상위 폴더는 숨김
    for(p in all){ q=p; sub(/\/[^\/]*$/,"",q)
      if((q in all) && g[q]!=0 && g[p]/g[q]>=0.9) hide[q]=1 }
    printf "D\t%d\n", avail[2]-avail[1]
    for(p in all) if(!(p in hide) && (g[p]>=10240||g[p]<=-10240))
      printf "%s\t%d\t%d\t%s\n",(g[p]>0?"G":"S"),g[p],n[p],p
  }' "$OLDF" "$NEWF")"
echo "$RES" | awk -F'\t' '$1=="D"{printf "여유 공간 변화: %+.2fGB\n",$2/1048576}'
echo; echo "[늘어난 경로]  증가 / 현재 크기 (10MB 미만이던 폴더는 0에서 시작한 것으로 표시)"
echo "$RES" | grep '^G' | sort -t"$(printf '\t')" -k2,2nr | head -"$TOP" | awk -F'\t' '{printf "  %+9.2fGB  %8.2fGB  %s\n",$2/1048576,$3/1048576,$4}'
echo; echo "[줄어든 경로]"
echo "$RES" | grep '^S' | sort -t"$(printf '\t')" -k2,2n | head -"$TOP" | awk -F'\t' '{printf "  %+9.2fGB  %8.2fGB  %s\n",$2/1048576,$3/1048576,$4}'
