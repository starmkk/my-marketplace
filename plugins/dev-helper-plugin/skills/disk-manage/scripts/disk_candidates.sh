#!/bin/bash
# 정리 후보 검색 (읽기 전용, 아무것도 지우지 않음).
# 사용법: disk_candidates.sh [--dup]   --dup: 100MB 이상 파일의 내용까지 비교해 중복 검색(오래 걸림)
# 결과: 분류<TAB>KB<TAB>경로.  A=다시 만들 수 있음  B=사용자 판단 필요  C=임시 파일
set -u
export LC_ALL=C
DATA_DIR="${DISK_MANAGE_DIR:-$HOME/Documents/claude/disk}"
STATE_DIR="$(dirname "$DATA_DIR")"   # Claude 설정·백업이 있는 상위 폴더는 검색에서 제외
DOC="$HOME/Documents"
MIN_KB="${MIN_KB:-51200}"
mkdir -p "$DATA_DIR/reports"; OUT="$DATA_DIR/reports/candidates-$(date +%Y%m%d-%H%M%S).tsv"; : > "$OUT"
size() { du -xsk "$1" 2>/dev/null | awk '{print $1}'; }
add() { local k; k="$(size "$2")"; [ -n "$k" ] && [ "$k" -ge "${3:-$MIN_KB}" ] && printf '%s\t%s\t%s\n' "$1" "$k" "$2" >> "$OUT"; return 0; }

for p in "$HOME"/Library/Caches/* "$HOME"/.cache/* "$HOME/.gradle/caches" "$HOME/.npm/_cacache" \
         "$HOME/Library/Developer/Xcode/DerivedData" "$HOME/Library/Developer/CoreSimulator/Caches"; do
  [ -e "$p" ] && add A "$p"
done
# 작업 폴더 안의 자동 생성물
find "$DOC" -path "$STATE_DIR" -prune -o -type d \( -name node_modules -o -name __pycache__ -o -name .gradle -o -name .cxx \) -prune -print 2>/dev/null |
  while IFS= read -r p; do add A "$p" 10240; done
# 빌드 결과와 가상환경은 배포본이 섞일 수 있어 판단 필요
find "$DOC" -path "$STATE_DIR" -prune -o -type d \( -name node_modules -o -name .git \) -prune -o -type d \( -name build -o -name .venv -o -name venv \) -prune -print 2>/dev/null |
  while IFS= read -r p; do add B "$p"; done
# 큰 파일, 압축 파일
find "$DOC" -path "$STATE_DIR" -prune -o -type d -name .git -prune -o -type f ! -name '._*' \( -size +1024000k -o \( -size +102400k \( -name '*.zip' -o -name '*.tar' -o -name '*.gz' -o -name '*.tgz' -o -name '*.7z' -o -name '*.dmg' -o -name '*.iso' \) \) \) -print 2>/dev/null |
  while IFS= read -r p; do add B "$p"; done
find "$HOME/Downloads" -mindepth 1 -maxdepth 1 -mtime +30 -print 2>/dev/null | while IFS= read -r p; do add B "$p"; done
# 7일 넘게 쓰지 않은 Claude 임시 폴더
# (임시 폴더의 repo/ 에는 내려받은 소스가 있어 claude-<uid>/ 아래만 봄)
find "${CLAUDE_CODE_TMPDIR:-/private/tmp}"/claude-* -mindepth 2 -maxdepth 2 -type d -print 2>/dev/null | while IFS= read -r p; do
  [ -z "$(find "$p" -mtime -7 -print 2>/dev/null | head -1)" ] && add C "$p" 1024
done
add C "$HOME/.Trash" 1024

tot() { awk -F'\t' -v c="$1" '$1==c{s+=$2;n++} END{printf "%d개 %.2fGB",n,s/1048576}' "$OUT"; }
echo "A 다시 만들 수 있음 : $(tot A)"; echo "B 사용자 판단 필요  : $(tot B)"; echo "C 임시 파일/휴지통   : $(tot C)"
echo "(B는 폴더와 그 안의 파일이 함께 잡혀 겹칠 수 있음)"; echo
for c in A B C; do echo "[$c]"; grep "^$c" "$OUT" | sort -t"$(printf '\t')" -k2,2nr | head -20 | awk -F'\t' '{printf "  %8.2fGB  %s\n",$2/1048576,$3}'; done
if [ "${1:-}" = "--dup" ]; then
  echo; echo "[중복] 내용이 완전히 같은 100MB 이상 파일"
  D="$(mktemp -d)"
  find "$DOC" -path "$STATE_DIR" -prune -o -type f ! -name '._*' -size +102400k -print 2>/dev/null |
    while IFS= read -r f; do printf '%s\t%s\n' "$(wc -c < "$f" | tr -d ' ')" "$f"; done > "$D/all"
  awk -F'\t' 'NR==FNR{c[$1]++;next} c[$1]>1' "$D/all" "$D/all" | while IFS="$(printf '\t')" read -r s f; do
    printf '%s\t%s\t%s\n' "$(shasum -a 256 < "$f" | awk '{print $1}')" "$s" "$f"; done | sort > "$D/hash"
  awk -F'\t' 'NR==FNR{c[$1]++;next} c[$1]>1{if($1!=last){printf "  -- %.2fGB x %d\n",$2/1073741824,c[$1]; last=$1} print "     " $3}' "$D/hash" "$D/hash"
  rm -rf "$D"
fi
echo; echo "목록: $OUT"
