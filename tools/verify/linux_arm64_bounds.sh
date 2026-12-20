#!/bin/bash
# linux_arm64_bounds.sh: the bounds checks, executed on Linux ARM64 (2026-12-18).
#
# A Linux build carries the macOS runtime's text with the Darwin stubs stripped and
# tools/linux_libc.s linked in their place. Until 2026-12-18 the refusal of an index
# (_rail_arr_oob, runtime/arm64/array.s) was a Darwin svc, which on Linux made whatever syscall x8
# held, so the message was lost; and linux_libc.s's float32 transfers took any count. No Mac here
# runs a Linux binary, so two halves, as tools/fuzz/x86_known.py:
#
#   emit DIR   on a Mac with aarch64-elf-binutils: `rail_native --out-prefix DIR/<case> linux
#              tools/fuzz/known/<case>.rail` for every case below
#   run DIR    on Linux ARM64: every DIR/<case> runs; its stdout, stderr and exit status must be
#              the table's. Exit 0 iff every case does.
#
# CI: the numerics job emits (macos), the bounds-linux-arm64 job runs (ubuntu-24.04-arm).
# Run from the repository root.
set -u

# case | stdout (\n between lines) | stderr | exit status
CASES='x86_arr_bounds|9\n3|rail: array index out of bounds|1
x86_float_arr_bounds|3|rail: array index out of bounds|1
x86_arr_new_negative|before|rail: arr_new: negative length|1
x86_float_f32_count|before|rail: array index out of bounds|1
x86_float_f32_exact|-13||0
x86_float_f32_negative|before|rail: array index out of bounds|1'

mode=${1:-}
dir=${2:-}
if [ -z "$mode" ] || [ -z "$dir" ]; then echo "usage: $0 emit|run DIR"; exit 2; fi

bad=0
case "$mode" in
  emit)
    mkdir -p "$dir" || exit 2
    while IFS='|' read -r name _ _ _; do
      rm -f "$dir/$name"
      ./rail_native --out-prefix "$dir/$name" linux "tools/fuzz/known/$name.rail" > "$dir/$name.log" 2>&1 < /dev/null
      if [ -s "$dir/$name" ]; then
        echo "  emitted  $name: $(wc -c < "$dir/$name" | tr -d ' ') bytes"
      else
        bad=$((bad + 1))
        echo "  NO       $name: nothing built"; cat "$dir/$name.log"
      fi
    done <<< "$CASES"
    echo "$([ $bad = 0 ] && echo ok || echo NO): $(printf '%s\n' "$CASES" | wc -l | tr -d ' ') cases, $bad not built"
    ;;
  run)
    echo "  on $(uname -s) $(uname -m)"
    while IFS='|' read -r name want_out want_err want_rc; do
      bin="$dir/$name"
      if [ ! -f "$bin" ]; then bad=$((bad + 1)); echo "  NO       $name: no binary"; continue; fi
      chmod +x "$bin"
      got_out=$("$bin" < /dev/null 2> "$dir/$name.err"); got_rc=$?
      got_err=$(cat "$dir/$name.err")
      want_out=$(printf '%b' "$want_out")
      if [ "$got_out" = "$want_out" ] && [ "$got_err" = "$want_err" ] && [ "$got_rc" = "$want_rc" ]; then
        echo "  ok       $name"
      else
        bad=$((bad + 1))
        echo "  NO       $name: stdout [$got_out] stderr [$got_err] exit $got_rc; want [$want_out] [$want_err] exit $want_rc"
      fi
    done <<< "$CASES"
    echo "$([ $bad = 0 ] && echo ok || echo NO): $bad of $(printf '%s\n' "$CASES" | wc -l | tr -d ' ') cases wrong"
    ;;
  *) echo "usage: $0 emit|run DIR"; exit 2 ;;
esac
[ $bad = 0 ]
