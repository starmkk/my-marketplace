#!/bin/bash
# disk-manage 스크립트 검증 — 임시 HOME 에서만 실행하므로 실제 파일을 건드리지 않음
set -u
SRC="$(cd "$(dirname "$0")" && pwd)"
TMP_ROOT="$(cd "$(mktemp -d)" && pwd -P)"
trap 'rm -rf "$TMP_ROOT"' EXIT
export HOME="$TMP_ROOT/home"
export DISK_MANAGE_DIR="$HOME/Documents/claude/disk"
export CLAUDE_CODE_TMPDIR="$HOME/Documents/claude/tmp"
DOC="$HOME/Documents"
LIST="$TMP_ROOT/list.txt"
pass=0; fail=0

check() {  # check <이름> <기대 종료 코드> <출력에 있어야 할 문구> <명령...>
  local name="$1" want="$2" text="$3" out rc
  shift 3
  out="$("$@" 2>&1)"; rc=$?
  if [ "$rc" = "$want" ] && { [ -z "$text" ] || printf '%s' "$out" | grep -qF -- "$text"; }; then
    pass=$((pass + 1))
  else
    fail=$((fail + 1)); printf 'FAIL %s (rc=%s, 기대 %s, 문구 "%s")\n%s\n' "$name" "$rc" "$want" "$text" "$out"
  fi
}
exists() { [ -e "$1" ]; }
missing() { [ ! -e "$1" ]; }
mb() { mkdir -p "$(dirname "$2")"; dd if=/dev/urandom of="$2" bs=1048576 count="$1" 2>/dev/null; }

mkdir -p "$DOC/claude/config/projects" "$DOC/claude/backup" "$HOME/.ssh" "$HOME/Downloads" "$DOC/work/repo/.git/objects"
mb 60 "$DOC/work/한글 폴더/node_modules/a.bin"
mb 110 "$DOC/work/app/build/b.zip"
cp "$DOC/work/app/build/b.zip" "$DOC/work/copy.zip"
mb 5 "$CLAUDE_CODE_TMPDIR/claude-501/proj/old/x"
mb 5 "$CLAUDE_CODE_TMPDIR/claude-501/proj/new/x"
mb 5 "$CLAUDE_CODE_TMPDIR/repo/group/source/x"
touch -t 202001010000 "$CLAUDE_CODE_TMPDIR/claude-501/proj/old/x" "$CLAUDE_CODE_TMPDIR/claude-501/proj/old" \
  "$CLAUDE_CODE_TMPDIR/repo/group/source/x" "$CLAUDE_CODE_TMPDIR/repo/group/source"

# 기록·비교
check "기록 1개로는 비교 불가" 1 "2개 필요" bash "$SRC/disk_diff.sh"
check "기록 생성" 0 "기록: " bash "$SRC/disk_snapshot.sh"
check "기록 1개로는 비교 불가(기록 후)" 1 "2개 필요" bash "$SRC/disk_diff.sh"
mb 30 "$DOC/work/grown/c.bin"; sleep 1
bash "$SRC/disk_snapshot.sh" >/dev/null
check "늘어난 경로 표시" 0 "$DOC/work/grown" bash "$SRC/disk_diff.sh"

# 후보 검색
report() { bash "$SRC/disk_candidates.sh" "$@" >"$TMP_ROOT/cand.txt" 2>&1; }
report --dup
check "한글·공백 경로 후보" 0 "한글 폴더/node_modules" cat "$TMP_ROOT/cand.txt"
check "빌드 폴더는 B" 0 "$DOC/work/app/build" sed -n '/^\[B\]/,/^\[C\]/p' "$TMP_ROOT/cand.txt"
check "같은 내용 중복 검색" 0 "$DOC/work/copy.zip" grep -A4 '^\[중복\]' "$TMP_ROOT/cand.txt"
check "오래된 임시 폴더는 C" 0 "proj/old" cat "$TMP_ROOT/cand.txt"
check "최근 임시 폴더 제외" 1 "" grep -F "proj/new" "$TMP_ROOT/cand.txt"
check "내려받은 소스(repo/) 제외" 1 "" grep -F "repo/group" "$TMP_ROOT/cand.txt"

# 거부해야 하는 경로 — 하나라도 섞이면 아무것도 지우지 않음
ln -s "$DOC/claude/config" "$HOME/.claude"
for p in /etc/hosts "$HOME/.ssh" "$DOC" "$DOC/work" "$DOC/claude" "$DOC/claude/config/projects" "$HOME/.claude" \
         "$HOME/.claude/projects" "$DOC/work/../claude/backup" "$DOC/work/repo/.git/objects" "$HOME/Downloads"; do
  printf '%s\n' "$DOC/work/copy.zip" "$p" > "$LIST"
  check "거부: $p" 2 "거부" bash "$SRC/disk_clean.sh" "$LIST" --apply --count 2 --permanent
done
check "거부 시 나머지도 보존" 0 "" exists "$DOC/work/copy.zip"

# 정리
printf '%s\n' "# 주석" "$DOC/work/한글 폴더/node_modules" "$DOC/work/app/build/" "$DOC/없는 경로" > "$LIST"
check "미리보기" 0 "아무것도 지우지 않았습니다" bash "$SRC/disk_clean.sh" "$LIST"
check "개수 불일치" 3 "중단합니다" bash "$SRC/disk_clean.sh" "$LIST" --apply --count 5
check "개수 누락" 3 "중단합니다" bash "$SRC/disk_clean.sh" "$LIST" --apply
check "모르는 옵션" 1 "알 수 없는 옵션" bash "$SRC/disk_clean.sh" "$LIST" --force
check "미승인 상태 보존" 0 "" exists "$DOC/work/app/build"
if [ ! -x /usr/bin/trash ]; then   # macOS 의 trash 는 실제 사용자 휴지통을 쓰므로 임시 HOME 시험에서 제외
  check "휴지통 이동" 0 "휴지통으로 옮겼습니다" bash "$SRC/disk_clean.sh" "$LIST" --apply --count 2
  check "이동 후 원래 위치 비움" 0 "" missing "$DOC/work/app/build"
fi
printf '%s\n' "$DOC/work/copy.zip" > "$LIST"
check "바로 삭제" 0 "삭제를 마쳤습니다" bash "$SRC/disk_clean.sh" "$LIST" --apply --count 1 --permanent
check "삭제 확인" 0 "" missing "$DOC/work/copy.zip"
check "정리 이력 기록" 0 "copy.zip" cat "$DISK_MANAGE_DIR/logs/clean.log"

printf 'PASS %d, FAIL %d\n' "$pass" "$fail"
[ "$fail" = 0 ]
