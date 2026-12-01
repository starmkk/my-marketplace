#!/usr/bin/env bash
# unset_var_path_guard.py 시나리오 테스트 — 빈 변수로 시작하는 쓰기 경로 deny(R1 미대입·R2 배경 목록 대입) /
# 대입·환경·따옴표·heredoc pass / 깨진 입력. 명령은 따옴표 heredoc 으로 적어 이 셸이 펼치지 않게 함
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOOK="${DIR}/unset_var_path_guard.py"
export PYTHONDONTWRITEBYTECODE=1
# 시험이 쓰는 변수 이름은 hook 환경에서 모두 지움 — 호출한 셸에 TMPDIR 등이 있어도 결과가 같게 함
CLEAN=(env -u TMPDIR -u S -u T -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT)
pass=0
fail=0
report() {  # 설명 성공여부(0=성공) 상세
  if [[ "$2" -eq 0 ]]; then
    pass=$((pass + 1))
  else
    echo "FAIL $1: $3"
    fail=$((fail + 1))
  fi
}
run_hook() {  # 명령 [NAME=VALUE…] — hook 입력 JSON 으로 감싸 실제 hook 을 정리한 환경에서 실행
  local payload='import json, sys
print(json.dumps({"tool_name": "Bash", "tool_input": {"command": sys.argv[1]}}))'
  python3 -c "${payload}" "$1" | "${CLEAN[@]}" "${@:2}" python3 "${HOOK}"
}
check() {  # 설명 기대(deny|pass) 명령 [NAME=VALUE…]
  local desc="$1" expect="$2" cmd="$3" out rc got="pass"
  out="$(run_hook "${cmd}" "${@:4}")"
  rc=$?
  [[ "${out}" == *'"deny"'* ]] && got="deny"
  [[ "${rc}" -eq 0 && "${got}" == "${expect}" && "${out}" != *'"allow"'* ]]
  report "${desc}" "$?" "rc=${rc} got=${got} out=${out}"
}
check_lines() {  # stdin 한 줄이 한 사례 — `기대 @@ 설명 @@ 명령`
  local line rest
  while IFS= read -r line; do
    rest="${line#* @@ }"
    check "${rest%% @@ *}" "${line%% @@ *}" "${rest#* @@ }"
  done
}
check_block() {  # 설명 기대 — stdin 전체가 여러 줄 명령 하나
  check "$1" "$2" "$(cat)"
}
check_reason() {  # 설명 거부-사유에-포함될-문자열… — stdin 전체가 명령
  local desc="$1" out reason want rc=0
  local extract='import json, sys
print(json.load(sys.stdin)["hookSpecificOutput"]["permissionDecisionReason"])'
  out="$(run_hook "$(cat)")"
  reason="$(printf '%s' "${out}" | python3 -c "${extract}" 2>/dev/null)"
  for want in "${@:2}"; do
    [[ "${reason}" == *"${want}"* ]] || rc=1
  done
  report "${desc}" "${rc}" "want=${*:2} reason=${reason}"
}
check_raw() {  # 설명 hook-입력-원문 — 해석할 수 없는 입력은 출력 없이 통과
  local desc="$1" out rc
  out="$(printf '%s' "$2" | "${CLEAN[@]}" python3 "${HOOK}")"
  rc=$?
  [[ "${rc}" -eq 0 && -z "${out}" ]]
  report "${desc}" "$?" "rc=${rc} out=${out}"
}

# --- R1: 환경에 없고 앞서 대입되지 않은 변수
check_lines <<'CASES'
deny @@ TMPDIR 미설정 리다이렉트 @@ git status --short | sort > $TMPDIR/st.txt 2>/dev/null || true
pass @@ 앞 목록 대입 @@ TMPDIR=/x; git status > $TMPDIR/st.txt
pass @@ 같은 목록 대입(export) @@ export TMPDIR=/x && git status > $TMPDIR/st.txt
deny @@ 대입 전 사용(11-21) @@ git show a > $TMPDIR/o.py 2>/dev/null || true; TMPDIR=/x; git show a > $TMPDIR/o.py
deny @@ 큰따옴표로 감싼 경로 @@ echo a > "$S/x"
deny @@ 변수만 큰따옴표 @@ echo a > "$S"/x
deny @@ 중괄호 변수 @@ echo a > ${S}/x
deny @@ rm @@ rm -rf "$S/x"
deny @@ sudo rm @@ sudo -u root rm -rf $S/x
deny @@ mv @@ mv a $S/b
deny @@ 파이프 뒤 tee @@ date | tee -a $S/log
deny @@ 반복문 안 mkdir @@ for f in a b; do mkdir -p $S/$f; done
deny @@ cp 마지막 인자와 리다이렉트 @@ cp a $TMPDIR/b 2>/dev/null
deny @@ cp -t @@ cp -t $TMPDIR/d a
pass @@ cp -t 의 원본 자리 @@ cp -t /d $TMPDIR/a
deny @@ install --target-directory= @@ install --target-directory=$TMPDIR/d a
deny @@ 추가 리다이렉트 >> @@ echo a >> $S/x
deny @@ 번호 리다이렉트 2> @@ make 2> $S/err
deny @@ 강제 리다이렉트 >| @@ echo a >| $S/x
deny @@ 묶음 리다이렉트 &> @@ make &> $S/all.log
pass @@ cp 원본 인자 @@ cp $TMPDIR/a b
pass @@ rsync -t 는 시각 보존 옵션 @@ rsync -t $TMPDIR/a b
pass @@ cat 은 읽기 @@ cat $TMPDIR/x
pass @@ 변수가 경로 중간 @@ echo a > out/$S/x
pass @@ ${S:?} @@ echo a > ${S:?}/x
pass @@ 큰따옴표 ${S:?} @@ rm -rf "${S:?}/x"
pass @@ ${S:-기본값} @@ echo a > ${S:-/y}/x
pass @@ 셸이 넣는 이름 @@ echo a > $HOME/x
pass @@ source 뒤 @@ source env.sh; echo a > $S/x
pass @@ . 뒤 @@ . ./env.sh && echo a > $S/x
deny @@ 인자 자리의 . 은 source 가 아님 @@ find . -name x > $S/x
pass @@ for 변수 @@ for S in /a /b; do echo a > $S/x; done
pass @@ read -p 변수 @@ read -r -p "dir> " S; echo a > $S/x
pass @@ getopts 변수 @@ while getopts "ab:" S; do echo a > $S/x; done
pass @@ mapfile 변수 @@ mapfile -t S < list; echo a > $S/x
pass @@ printf -v 변수 @@ printf -v S '%s' /x; echo a > $S/x
pass @@ ${S:=} 기본값 대입 @@ : "${S:=/x}"; echo a > $S/y
pass @@ if 안 대입(then 뒤) @@ if true; then S=/x; fi; echo a > $S/y
pass @@ 함수 안 사용 뒤 대입 @@ f() { echo a > $S/x; }; S=/x; f
pass @@ 반복문 안 사용 뒤 대입 @@ for f in a b; do echo a > $S/x; S=/x; done
deny @@ 빈 배열 대입은 함수 정의가 아님 @@ A=(); echo a > $S/x; S=/x
pass @@ 산술 for 변수 @@ for ((S=0; S<2; S++)); do mkdir -p $S/x; done
deny @@ 인자 자리의 done 은 반복문이 아님 @@ echo a > $S/x; S=/x; echo done
pass @@ set -euo pipefail @@ set -euo pipefail; echo a > $S/x
pass @@ set -o nounset @@ set -o nounset; echo a > $S/x
deny @@ set -e 만 @@ set -eo pipefail; echo a > $S/x
deny @@ 따옴표 없는 -n 검사는 늘 참 @@ [ -n $S ] && rm -rf $S/x
pass @@ 앞에서 :? 로 확인 @@ : "${S:?}"; echo a > $S/x
pass @@ conda 가 채우는 변수 @@ conda activate e && cp a $CONDA_PREFIX/lib/
deny @@ 치환 뒤로 이어지는 rm 인자 @@ rm $(cat list) $S/x
CASES
check "빈 값 TMPDIR=" deny "echo a > \$TMPDIR/x" TMPDIR=
check "환경에 있는 TMPDIR" pass "echo a > \$TMPDIR/x" TMPDIR=/x
check "hook 환경의 CLAUDE_PROJECT_DIR" deny "echo a > \$CLAUDE_PROJECT_DIR/x" CLAUDE_PROJECT_DIR=/x

# --- R2: & 로 끝난 목록에서만 대입됨
check_lines <<'CASES'
deny @@ && 목록 & 뒤 사용(11-30 diag.pid) @@ S=/x && cd /y && ( run ) > run.log 2>&1 & echo $! > $S/diag.pid; wait $!
pass @@ ; 대입 뒤 & @@ S=/x; run > $S/a & echo $! > $S/b
pass @@ & 뒤 재대입 @@ S=/x && run > $S/a & S=/x; echo $! > $S/b
pass @@ 2>&1 은 배경이 아님 @@ S=/x && run 2>&1; echo a > $S/b
pass @@ >&2 는 배경이 아님 @@ S=/x && echo a >&2; echo a > $S/b
pass @@ &> 는 배경이 아님 @@ S=/x && run &> log; echo a > $S/b
pass @@ &>> 는 배경이 아님 @@ S=/x && run &>> log; echo a > $S/b
pass @@ |& 는 배경이 아님 @@ S=/x && run |& cat; echo a > $S/b
pass @@ 괄호 안의 & 는 최상위를 나누지 않음 @@ S=/x && ( run & wait ); echo a > $S/b
CASES
check "환경에 있으면 R2 도 통과" pass "S=/x && run & echo a > \$S/b" S=/y
check_block "&& 목록 & 뒤 사용(11-29 t2, 여러 줄)" deny <<'CMD'
S=/x/conf && mkdir -p $S && RUN="env -u PYTHONPATH .venv/bin/python" &&
( $RUN -m pytest > $S/t1.log 2>&1; echo "rc=$?" >> $S/t1.log ) &
( $RUN -m pytest > $S/t2.log 2>&1; echo "rc=$?" >> $S/t2.log ) &
wait
CMD
check_block "줄바꿈 대입 뒤 &" pass <<'CMD'
S=/x
( run > $S/t1.log ) &
( run > $S/t2.log ) &
wait
CMD

# --- 마스킹: 따옴표·주석·heredoc 안은 쓰기가 아님
check_lines <<'CASES'
pass @@ 작은따옴표 grep 패턴 @@ grep -n '> $TMPDIR/x' notes.md
pass @@ 큰따옴표 안 연산자(echo) @@ echo "use > $TMPDIR/x"
pass @@ 큰따옴표 안 연산자(commit) @@ git commit -m "fix: a > $S/x"
pass @@ $'…' 의 이스케이프된 따옴표 @@ echo $'it\'s > $S/x'
pass @@ 주석 @@ ls # > $S/x
deny @@ <<< here-string 뒤 @@ cat <<< word > $S/x
deny @@ $((1<<3)) 뒤 @@ n=$((1<<3)); echo $n > $S/x
CASES
check_block "큰따옴표 안 연산자(여러 줄 -m)" pass <<'CMD'
git commit -m "fix: 경로
- a > $S/x
- rm $S/y"
CMD
check_block "<<< 와 \$((1<<3)) 다음 줄" deny <<'CMD'
cat <<< EOF
n=$((1<<3))
echo a > $S/x
CMD
check_block "heredoc 본문(따옴표 구분자)" pass <<'CMD'
cat <<'EOF'
echo a > $S/x
EOF
CMD
check_block "heredoc 본문(\\EOF)" pass <<'CMD'
cat <<\EOF
echo a > $S/x
EOF
CMD
check_block "heredoc 본문(END-1)" pass <<'CMD'
cat <<END-1
echo a > $S/x
END
END-1
CMD
check_block "heredoc 본문(한 줄에 2개)" pass <<'CMD'
paste <(cat <<A) <(cat <<'B')
echo a > $S/x
A
echo a > $S/x
B
CMD
check "heredoc 본문(<<- 탭 구분자)" pass "$(printf "cat <<-EOF\n\techo a > \$S/x\n\tEOF\n")"
check "<<- 탭 구분자 뒤의 쓰기는 판정함" deny \
  "$(printf "cat <<-EOF\n\tx\n\tEOF\necho a > \$S/x\n")"
check_block "heredoc 뒤의 쓰기는 판정함" deny <<'CMD'
cat <<'EOF'
it's "열린 따옴표
EOF
echo a > $S/x
CMD
check_block "큰따옴표 치환 안 heredoc 커밋 메시지" pass <<'CMD'
git commit -m "$(cat <<'EOF'
fix: it's "quoted" > $S/x; rm $S/y
EOF
)"
CMD
check_block "큰따옴표 치환 안 heredoc — 따옴표 짝이 맞는 본문" pass <<'CMD'
git commit -m "$(cat <<'EOF'
fix: "a > $S/x" b
EOF
)"
CMD

# --- 거부 사유
check_reason "R1 사유" 'TMPDIR' "\`/st.txt\`" "절대 경로" "\${TMPDIR:?}" <<'CMD'
git status > $TMPDIR/st.txt
CMD
check_reason "R2 사유" '배경' "\`/diag.pid\`" 'S=…;' <<'CMD'
S=/x && run & echo $! > "$S/diag.pid"
CMD

# --- 긴 대입 입력 1초 이내(대입 정규식의 지수 백트래킹 재발 방지), 긴 입력에서 선형
check_fast() {  # 설명 기대 — stdin 은 명령을 출력하는 python 코드
  local cmd start elapsed
  cmd="$(python3 -)"
  start="$(date +%s%N)"
  check "$1" "$2" "${cmd}"
  elapsed=$(( ($(date +%s%N) - start) / 1000000 ))
  [[ "${elapsed}" -lt 1000 ]]
  report "$1 — 1초 이내" "$?" "${elapsed}ms"
}
check_fast "S=\"a0\"/\"a1\"/… 18조각" deny <<'PY'
print("S=" + "/".join(f'"a{i}"' for i in range(18)) + " ! && echo a > $T/x")
PY
check_fast "OPTS=key0=val0,… 10쌍" deny <<'PY'
print("OPTS=" + ",".join(f"key{i}=val{i}" for i in range(10)) + " ! && echo a > $T/x")
PY
check_fast "대입과 쓰기가 번갈아 나오는 긴 명령" deny <<'PY'
print("; ".join(f"A{i}=/x; echo a > $A{i}/x" for i in range(3000)) + "; echo a > $T/x")
PY
check_fast "공백뿐인 긴 heredoc 본문" deny <<'PY'
print("cat <<'EOF'\n" + (" " * 60 + "\n") * 1000 + "EOF\necho a > $T/x")
PY

# --- 깨진 입력은 출력 없이 통과
check_raw "JSON 아님" 'not json'
check_raw "tool_input 없음" '{"tool_name": "Bash"}'
check_raw "command 가 문자열 아님" '{"tool_name": "Bash", "tool_input": {"command": 1}}'

echo "passed=${pass} failed=${fail}"
[[ "${fail}" -eq 0 ]]
