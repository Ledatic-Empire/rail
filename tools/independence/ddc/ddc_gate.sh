#!/bin/bash
# ddc_gate.sh: diverse double-compiling of the seed (docs/INDEPENDENCE.md, Phase 3c).
#
#   corpus   corpus.py: the suite's literal programs and the probes (the numerics contract)
#            through the translator; the cases that disagree must be exactly the ones
#            corpus.known lists
#   stage 1  rail2c.py (Python) translates tools/compile.rail and every file it imports into C,
#            and clang builds it with rt.c: a Rail compiler that no Rail compiler built
#   stage 2  that compiler compiles tools/compile.rail (`self`, in process: assembler, Mach-O
#            linker and ad-hoc signer are Rail code it runs), with PATH holding only bin/ (xxd,
#            mktemp, chmod, mv, rm, wc, tr in Python) and a link to python3, so no system command
#            touches the output
#   verdict  verdict.py: the stage 2 binary is the bytes bin/xxd decoded (size and sha256 from its
#            log), stage 2 named no system program by path, and it is the seed, byte for byte
#   seed     only now, with the seed shown to be what its source compiles to, does the seed run:
#            the probes through it (corpus.py --probes --seed), so an expected file that no longer
#            says what the seed does fails
#   stage 3  (--stage3) the stage 2 binary compiles tools/compile.rail once more: the same bytes
#
# Nothing before the verdict runs the seed or anything it built: a seed that ran first could
# rewrite the gate's own files (verdict.py, rt.c, this script) before they judge it. The gate
# cannot see what ran before it started, so it is the first thing to run in a fresh checkout
# (in CI the first step of the test job); ddc_selftest.py holds this and every other check.
#
# Usage: bash tools/independence/ddc/ddc_gate.sh [--seed FILE] [--tree DIR] [--work DIR] [--stage3]
#   --seed FILE  the binary to judge (default: rail_native in the tree)
#   --tree DIR   the source tree whose tools/compile.rail is compiled (default: this repository)
#   --work DIR   where the stages are written (default: a new directory under $TMPDIR or /tmp,
#                removed on success and kept on failure)
# Exit 0 when the seed is what the source compiles to under the independent implementation.
# The corpus step takes about a minute, up to four programs at a time. Stage 2 peaks near 520 MB
# resident (measured 2026-12-18; clang building stage 1 is the other large step) and stage 3, the
# native self-compile, near 10 GB (an M4 Pro, 2026-12-24): where a RAM lock is kept, run the gate through it.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../../.." && pwd)"
tree="$repo"
seed=""
work=""
stage3=0
while [ $# -gt 0 ]; do
  case "$1" in
    --seed) seed="$2"; shift 2 ;;
    --tree) tree="$(cd "$2" && pwd)"; shift 2 ;;
    --work) work="$2"; shift 2 ;;
    --stage3) stage3=1; shift ;;
    *) echo "ddc_gate: unknown option $1" >&2; exit 2 ;;
  esac
done
[ -n "$seed" ] || seed="$tree/rail_native"
made_work=0
if [ -z "$work" ]; then work="$(mktemp -d "${TMPDIR:-/tmp}/rail_ddc_XXXXXX")"; made_work=1; fi
mkdir -p "$work"

# The self-compile exercises only the semantics compile.rail uses. The corpus holds the translator
# to the suite's own programs and the probes pin documented semantics it does not reach (a negative
# divisor or dividend, for one). The seed is not run here: see the header.
echo "ddc: corpus: the suite's literal programs and the probes through the translator"
python3 "$here/corpus.py" --root "$tree" || { echo "FAIL ddc: the corpus is not as corpus.known says"; exit 1; }

# Stage 2 and stage 3 find commands only in bin/ and python3 (for bin/'s own scripts).
mkdir -p "$work/py"
ln -sf "$(python3 -c 'import sys; print(sys.executable)')" "$work/py/python3"
stage_path="$here/bin:$work/py"

echo "ddc: stage 1: rail2c.py + clang build $tree/tools/compile.rail"
t0=$(date +%s)
( cd "$tree" && python3 "$here/rail2c.py" tools/compile.rail "$work/stage1.c" --root "$tree" ) || { echo "FAIL ddc: stage 1 translation"; exit 1; }
clang -O2 -w -fno-strict-aliasing -I"$here" -o "$work/stage1" "$work/stage1.c" "$here/rt.c" || { echo "FAIL ddc: stage 1 clang"; exit 1; }
t1=$(date +%s)
echo "ddc: stage 1 built in $((t1 - t0)) s: $(shasum -a 256 "$work/stage1" | cut -c1-16)... (not Rail-built)"

echo "ddc: stage 2: stage 1 compiles tools/compile.rail with PATH=$stage_path"
rm -f "$work/bin.log"
( cd "$tree" && PATH="$stage_path" DDC_BIN_LOG="$work/bin.log" DDC_TRACE_SHELL=1 "$work/stage1" --out-prefix "$work/stage2" self < /dev/null > "$work/stage2.log" 2>&1 )
rc=$?
t2=$(date +%s)
if [ $rc -ne 0 ] || [ ! -f "$work/stage2" ]; then
  echo "FAIL ddc: stage 2 exited $rc (log: $work/stage2.log)"; tail -5 "$work/stage2.log"; exit 1
fi
echo "ddc: stage 2 in $((t2 - t1)) s"
python3 "$here/verdict.py" "$work/stage2" "$seed" "$work/bin.log" "$work/stage2.log" || exit 1

# The seed is what its source compiles to; from here on it may run.
echo "ddc: seed: the probes through the seed"
python3 "$here/corpus.py" --probes --seed "$seed" --root "$tree" || { echo "FAIL ddc: a probe through the seed disagrees with its expected output"; exit 1; }
if [ $stage3 -eq 1 ]; then
  echo "ddc: stage 3: the stage 2 binary compiles tools/compile.rail"
  chmod +x "$work/stage2"
  ( cd "$tree" && PATH="$stage_path" "$work/stage2" --out-prefix "$work/stage3" self < /dev/null > "$work/stage3.log" 2>&1 ) || { echo "FAIL ddc: stage 3 exited nonzero"; exit 1; }
  python3 -c 'import sys; sys.exit(open(sys.argv[1], "rb").read() != open(sys.argv[2], "rb").read())' "$work/stage3" "$seed" || { echo "FAIL ddc: stage 3 differs from the seed"; exit 1; }
  echo "ddc: stage 3 equals the seed"
fi
echo "PASS ddc: the seed ($(wc -c < "$seed" | tr -d ' ') bytes, sha256 $(shasum -a 256 "$seed" | cut -c1-16)...) is byte-identical to tools/compile.rail compiled by a compiler built from it with Python and clang"
[ $made_work -eq 1 ] && rm -rf "$work"
exit 0
