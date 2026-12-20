#!/bin/bash
# gate.sh: per-compile translation validation, and the proof that it refuses a miscompile.
#
#   bash tools/independence/tv/gate.sh [RAIL]        (from the repository root; RAIL defaults
#                                                      to ./rail_native)
# Steps:
#   1. compile tools/independence/tv/fixture.rail with RAIL and validate every function of it:
#      each must agree on the samples, and none may be refuted symbolically; the report's counts
#      must show every function parsed, in the subset, located and sampled
#   2. plant six miscompiles, each in its own copy of that binary (add2's `add` made a `sub`,
#      classify's guard constant 50 made 51, sum_to's loop counter counting up so the loop never
#      ends, sum_to restoring x19 from x20's slot), and validate each copy with each method alone
#      (--no-symbolic: the samples; --no-sampled: the symbolic check): each must refuse it, rc 1
#      with the function named. The last two leave what the model can follow (twice's tail call sent
#      to main, which makes a system call; add2's ret made a word no decoder reads): once the
#      source has a value, code the model cannot follow is a disagreement, never "not covered"
#   3. plant a fault in the checker itself, in a copy of this directory (railsem.py's concrete
#      `%` made floored, which its symbolic `%` does not follow): the symbolic check alone must
#      fail closed on a program whose one function uses `%` (INTERNAL, rc 1), and the unplanted
#      copy must pass it
# Exit 0 when all of that holds.
set -u -o pipefail
here=$(cd "$(dirname "$0")" && pwd)
rail=${1:-./rail_native}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
al() { perl -e 'alarm shift; exec @ARGV' -- "$@"; }
fail=0

al 120 "$rail" --out-prefix "$tmp/fx" asm "$here/fixture.rail" < /dev/null > /dev/null || { echo "FAIL: the compiler refused the fixture (asm)"; exit 1; }
al 120 "$rail" --out-prefix "$tmp/fx" "$here/fixture.rail" < /dev/null > /dev/null || { echo "FAIL: the compiler refused the fixture"; exit 1; }

al 900 python3 "$here/tv.py" -v --binary "$tmp/fx" "$here/fixture.rail" > "$tmp/clean.txt" 2>&1
rc=$?
grep -E '^(DISAGREE|REFUTED|PROVED IF|SYMBOLIC)' "$tmp/clean.txt"
grep -E '^fixture|^(PASS|FAIL) translation' "$tmp/clean.txt"
[ $rc -eq 0 ] || { echo "FAIL tv on the fixture: rc=$rc"; fail=1; }
# coverage: every function of the fixture is in the subset, located, and sampled and agrees, so
# a function cannot drop out of the count unseen (each count is read, none is assumed)
cov=$(sed -nE 's/^fixture\.rail: ([0-9]+) functions, ([0-9]+) parsed, ([0-9]+) in the subset, ([0-9]+) with code, ([0-9]+) sampled and agree .*, ([0-9]+) disagree$/\1 \2 \3 \4 \5 \6/p' "$tmp/clean.txt")
set -- $cov
if [ $# -eq 6 ] && [ "$1" -gt 0 ] && [ "$2" = "$1" ] && [ "$3" = "$1" ] && [ "$4" = "$1" ] && [ "$5" = "$1" ] && [ "$6" = 0 ]; then
  echo "fixture coverage: all $1 functions sampled and agree"
else
  echo "FAIL: fixture coverage is not whole (functions, parsed, subset, with code, agree, disagree: ${cov:-no report line})"; fail=1
fi

# plant: each miscompile must be refused by each method on its own
plant() {  # plant NAME FUNC [OLD NEW]: the planted copy must be refused by both methods alone
  local name=$1 func=$2; shift 2
  al 60 python3 "$here/plant.py" "$tmp/fx" "$func" "$tmp/$name" "$@" || { echo "FAIL: nothing to plant for $name"; fail=1; return; }
  for mode in --no-symbolic --no-sampled; do
    al 900 python3 "$here/tv.py" $mode --binary "$tmp/$name" "$here/fixture.rail" > "$tmp/$name$mode.txt" 2>&1
    rc=$?
    grep -E '^(DISAGREE|REFUTED) '"$func"'[ :]' "$tmp/$name$mode.txt" | head -1
    if [ $rc -eq 1 ] && grep -qE '^(DISAGREE|REFUTED) '"$func"'[ :]' "$tmp/$name$mode.txt"; then
      echo "plant $name refused ($mode, rc=$rc)"
    else
      echo "FAIL: plant $name was not refused ($mode, rc=$rc)"
      fail=1
    fi
  done
}
plant add-sub add2               # add2's add made a sub: wrong for almost every input
plant guard-off-by-one classify 101 103   # `k > 50` compiled as `k > 51`: wrong at 51 only
plant loop-no-exit sum_to --text 'sub x19, x19, #1' 91000673      # counts up: never returns for n > 0
plant saved-slot sum_to --text 'ldr x19, [x29, #16]' f9400fb3     # x19 restored from x20's slot
plant wrong-target twice --branch-to main    # twice's tail call goes to main: a system call, not add2
plant ret-undefined add2 --text ret 00000000  # add2's ret made a word the model does not decode

# the checker's own fault must fail it: plant one in a copy of the checker
mkdir -p "$tmp/ind"
cp -R "$here" "$here/../arm64" "$tmp/ind/"
rm -rf "$tmp/ind/tv/__pycache__" "$tmp/ind/arm64/__pycache__"
printf 'rem a b = a %% b\n\nmain =\n  let _ = print (show (rem 7 3))\n  0\n' > "$tmp/rem.rail"
sed -i.orig 's/^            return wrap63(a - q \* b)$/            return wrap63(a % b)/' "$tmp/ind/tv/railsem.py"
if cmp -s "$tmp/ind/tv/railsem.py" "$tmp/ind/tv/railsem.py.orig"; then
  echo "FAIL: nothing to plant in railsem.py's %"; fail=1
else
  al 300 python3 "$tmp/ind/tv/tv.py" --no-sampled --rail "$rail" "$tmp/rem.rail" > "$tmp/internal.txt" 2>&1
  rc=$?
  grep -E '^INTERNAL rem' "$tmp/internal.txt"
  if [ $rc -eq 1 ] && grep -qE '^INTERNAL rem: ' "$tmp/internal.txt"; then
    echo "plant checker-rem failed closed (--no-sampled, rc=$rc)"
  else
    echo "FAIL: a fault of the checker was not reported (--no-sampled, rc=$rc)"; fail=1
  fi
  mv "$tmp/ind/tv/railsem.py.orig" "$tmp/ind/tv/railsem.py"
  al 300 python3 "$tmp/ind/tv/tv.py" --no-sampled --rail "$rail" "$tmp/rem.rail" > "$tmp/internal0.txt" 2>&1
  rc=$?
  [ $rc -eq 0 ] && echo "unplanted checker passes rem (rc=$rc)" || { echo "FAIL: the unplanted checker refused rem (rc=$rc)"; fail=1; }
fi

if [ $fail -eq 0 ]; then echo "PASS tv gate"; else echo "FAIL tv gate"; fi
exit $fail
