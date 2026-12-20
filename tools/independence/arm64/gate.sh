#!/bin/bash
# gate.sh: hold the ARM64 model to Rail's binaries and to this Mac's CPU.
#
#   bash tools/independence/arm64/gate.sh [--plant NAME] SELF BIN...
#
# SELF and each BIN are Rail binaries with their assembly beside them (P and P.s):
# SELF from `./rail_native --out-prefix D/self self`, the rest from corpus.py. Steps:
#   1. inventory: every instruction word decodes in the model (no word left over)
#   2. decode check: Rail's word == clang's word, and the model's reading == objdump's
#   3. difftest: every distinct Rail word (and mutants of each form) on the CPU and the model
#   4. funcs: SELF's functions that run alone, whole, on the CPU and the model
# Sizes: ARM64_STATES (3), ARM64_MUTANTS (300), ARM64_MAX_WORDS (0 = all), ARM64_FUNC_STATES
# (20), ARM64_SEED (1). --plant NAME makes the model wrong on purpose (adds-carry, asr-as-lsr,
# fadd-rz, ldp-swap): the gate must then fail.
set -u -o pipefail
here=$(cd "$(dirname "$0")" && pwd)
plant=""
if [ "${1:-}" = "--plant" ]; then plant=$2; shift 2; fi
[ $# -ge 1 ] || { echo "usage: gate.sh [--plant NAME] SELF BIN..." >&2; exit 2; }
self=$1
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
al() { perl -e 'alarm shift; exec @ARGV' -- "$@"; }
fail=0

al 3600 python3 "$here/inventory.py" --out "$tmp/inv.json" "$@" > "$tmp/inv.txt"
rc=$?
head -1 "$tmp/inv.txt"
grep '^UNDECODED' "$tmp/inv.txt" | head -20
[ $rc -eq 0 ] || { echo "FAIL inventory: rc=$rc"; fail=1; }

pl=()
[ -n "$plant" ] && pl=(--plant "$plant")
al 7200 python3 "$here/decode_check.py" ${pl[@]+"${pl[@]}"} "$@" > "$tmp/dec.txt"
rc=$?
grep '^DISAGREE' "$tmp/dec.txt" | head -20
tail -1 "$tmp/dec.txt"
[ $rc -eq 0 ] || { echo "FAIL decode_check: rc=$rc"; fail=1; }

al 7200 python3 "$here/difftest.py" --inventory "$tmp/inv.json" --seed "${ARM64_SEED:-1}" \
  --states "${ARM64_STATES:-3}" --mutants "${ARM64_MUTANTS:-300}" --max-words "${ARM64_MAX_WORDS:-0}" \
  ${pl[@]+"${pl[@]}"} > "$tmp/diff.txt"
rc=$?
grep -E '^(DISAGREE|disagreeing|not run|stops|harness)' "$tmp/diff.txt" | head -40
tail -1 "$tmp/diff.txt"
[ $rc -eq 0 ] || { echo "FAIL difftest: rc=$rc"; fail=1; }

al 3600 python3 "$here/funcs.py" --seed "${ARM64_SEED:-1}" --states "${ARM64_FUNC_STATES:-20}" ${pl[@]+"${pl[@]}"} "$self" > "$tmp/fn.txt"
rc=$?
grep '^DISAGREE' "$tmp/fn.txt" | head -10
grep -E '^(functions|not run|runs ended|harness)' "$tmp/fn.txt"; tail -1 "$tmp/fn.txt"
[ $rc -eq 0 ] || { echo "FAIL funcs: rc=$rc"; fail=1; }

if [ $fail -eq 0 ]; then echo "PASS arm64 model${plant:+ (plant $plant)}"; else echo "FAIL arm64 model${plant:+ (plant $plant)}"; fi
exit $fail
