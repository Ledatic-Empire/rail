# Diverse double-compiling: progress

One item of the research directions written on 2026-12-18 (direction 3, diverse
double-compiling; `docs/INDEPENDENCE.md` Phase 3c). The tool is `tools/independence/ddc/` (its README says what
each file is and what the translation does not cover). This file is the state a continuation
builder starts from: what runs, what does not, the next step.

## Where it stands (2026-12-18, on master cd15efd's tree and seed)

**All five stages hold.** A compiler built from `tools/compile.rail` by Python and clang, with no
Rail compiler involved, compiles `tools/compile.rail` to the committed seed, byte for byte, and
that binary compiles it again to the same bytes.

| Stage | What | State |
|---|---|---|
| 1 | the subset small programs need, checked on the suite's programs | done: 265 of 293 literal `run_test` programs agree (below) |
| 2 | wide enough for the stdlib modules programs import | done: `json`, `hash`, `sha256`, `float_hex`, `math_exact` and the rest the corpus imports translate and agree |
| 3 | the translated compiler compiles small inputs to the seed's bytes | done: 28 of 28 programs in `examples/` and `tools/verify/` give the same assembly and the same log; `hello` links to the same binary |
| 4 | the translated compiler compiles `tools/compile.rail` to the seed | done: sha256 `0552127b4095110cd7ae9d15ec3c8f0e917d1e6a7d4b9d85fb891cb8bfbea60e`, 1,569,176 bytes, equal to `rail_native` |
| 5 | that binary compiles `tools/compile.rail` again: the seed | done (`ddc_gate.sh --stage3`) |

## Measurements, as run

```
$ bash tools/independence/ddc/ddc_gate.sh --work W --stage3      (after the third review, 2026-12-18)
ddc: corpus: the suite's literal programs and the probes through the translator
... (the 28 listed disagreements, each with its message)
PASS     probe:numerics_probe.rail
corpus: 266/294 agree
corpus: as known (28 known disagreements, 0 new, 0 stale)
ddc: stage 1: rail2c.py + clang build .../tools/compile.rail
ddc: stage 1 built in 4 s: ea8af82e5e045a96... (not Rail-built)
ddc: stage 2: stage 1 compiles tools/compile.rail with PATH=.../tools/independence/ddc/bin:W/g0/py
ddc: stage 2 in 14 s
ddc: stage 2 ran 47 shell commands, 52 calls to bin/; its binary is bin/xxd's decode: yes
ddc: stage 2 binary   0552127b4095110cd7ae9d15ec3c8f0e917d1e6a7d4b9d85fb891cb8bfbea60e
ddc: seed             0552127b4095110cd7ae9d15ec3c8f0e917d1e6a7d4b9d85fb891cb8bfbea60e (.../rail_native)
ddc: seed: the probes through the seed
PASS     probe:numerics_probe.rail
PASS     probe:numerics_probe.rail (seed)
corpus: 2/2 agree
corpus: as known (0 known disagreements, 0 new, 0 stale)
ddc: stage 3: the stage 2 binary compiles tools/compile.rail
ddc: stage 3 equals the seed
PASS ddc: the seed (1569176 bytes, sha256 0552127b4095110c...) is byte-identical to tools/compile.rail
compiled by a compiler built from it with Python and clang
```

The whole gate with `--stage3` took 76 s (`/usr/bin/time -l`, through the RAM lock; peak 8.3 GB,
which is stage 3, the native self-compile). Run again on 2026-12-19 at 5ee0066 (the stack guard
in `rt.c`, so stage 1 is `bb5a8c80...`) with the corpus one program at a time
(`PYTHON_CPU_COUNT=1`): the same lines, 47 shell commands and 52 calls, stage 2 `0552127b...` in
13 s, rc 0, 158 s in all, peak 8,273,182,720 bytes. The seed first runs at `ddc: seed:`, after the verdict. The 52 calls to `bin/` were 21 `wc`, 21 `tr`, 3 `mktemp`, 2 `chmod`, 2
`mv`, 2 `rm` and 1 `xxd`, the decode logged as `bytes=1569176 sha256=0552127b...`.

- Stage 1 translates about 19,700 lines of Rail (17 files) to 96,000 lines of C in 0.4 s; clang
  `-O2` builds it in 4 to 5 s.
- Stage 2 runs in 14.6 s (the native self-compile takes about 17 s), peak resident 517 MB
  (`/usr/bin/time -l`), allocating 4,626 MB in all with 18 collections at the default 256 MB
  floor; at most 73 MB is live after any collection. At a 1 GB floor (`DDC_GC_MB=1024`): 4
  collections, 1.1 GB of heap.
- The collector under stress: with `DDC_GC_MB=4`, `examples/life_beacon.rail` (231
  collections) and `tools/verify/mldsa_kat.rail` (18) compile to the same assembly as the seed's.
- Corpus (`corpus.py`, the gate's first step): 266 of 294 agree, the 293 literal `run_test`
  programs plus the numerics probe, through the translator; after the verdict the probe goes
  through the translator and the seed (2 of 2). The 28
  that do not are `tools/independence/ddc/corpus.known`, each with its reason: 14 use `#grad` and 1
  `#generate`, 9 the authenticated-type generators, 2 a bare package import the suite's driver
  makes, and `char_from_int_nul` and `dyn_flow_keeps_generic` (values `dyn` or a quirk of the
  native representation decide; README). `corpus.py` exits 0 only when the disagreeing cases are
  exactly that list, and the gate runs it first, without the seed.

- The shell calls of stage 2 (`DDC_TRACE_SHELL=1`, which the gate now always sets): 47, all
  listed in the README's Trust table. The one that writes the output is `xxd -r -p
  /tmp/rail_self_*/self.hex > "$t"`, and `mv -f "$t" OUT` puts it at the output path; the native
  self-compile makes the same calls. Since the second review stage 2 and stage 3 run with `PATH`
  holding only `tools/independence/ddc/bin/` (each command a link to `bin/ddc_tool`) and a link to
  `python3`, and `verdict.py` requires the decode logged with the stage 2 binary's size and sha256.

## Plants (each must make the gate fail)

A to G were run on the gate at f842b77 and quote its messages (its first step ran the probe
alone, and its decoder check matched on size); H to M on the gate at a0c1498. Plant A used
`--reuse`, which the third review's change removed. Since the third review each attack has a
standing form in `tools/independence/ddc/ddc_selftest.py`, which CI runs (the site audit below).

| Plant | Command | Result |
|---|---|---|
| A: the seed, one instruction changed (the 1001st word of `__text`, file offset 5208, `b2400000` to `nop`) | `ddc_gate.sh --work W --reuse --seed planted` | `FAIL ddc: the seed is not what tools/compile.rail compiles to ...`, differ at char 5209, rc 1; the same command on `rail_native`: PASS, rc 0 |
| B: the independent runtime wrong once (`shl x 22` shifts by 23 in a copy of `rt.c`) | the copy's `ddc_gate.sh --tree REPO` | stage 2 sha256 `3325896a...`, FAIL, differ at char 1287, rc 1 |
| C: the source, one string changed (`Usage: rail generate` to `generatf` in a copy of the tree), judged against the committed seed | `ddc_gate.sh --tree COPY --seed rail_native` | stage 2 sha256 `3bd8aadc...`, FAIL, differ at char 1435096, rc 1 |
| D: the independent runtime's `%` floors negative operands (a copy of `rt.c`: `r += y` when the signs differ); the self-compile comparison alone passed it (the verifier's P2) | the copy's `ddc_gate.sh --tree REPO` | probe step: `FAIL probe:numerics_probe.rail: line 4: got [1] expected [-1]`, the seed's probe PASS, `FAIL ddc: a probe disagrees with its expected output`, rc 1, before stage 1 |
| E: a trojaned system `xxd` (first on `PATH`: decodes honestly, but a decode past 1 MB yields the trojaned seed) paired with that seed (`rail_native` with `generate` made `generatX` at offset 1435095, re-signed, sha256 `f711b37c...`) | the first gate (HEAD before the review) and the current one, each `--tree REPO --seed TROJAN` | first gate: stage 2 `f711b37c...` equals the trojaned seed, PASS, rc 0 (the hole); current gate: stage 2 `0552127b...` (decoded by `bin/xxd`), FAIL, differ at char 834, rc 1 |
| F: the shim bypassed (a copy of the gate with `bin` last on `PATH`, so the system `xxd` decodes) | the copy's `ddc_gate.sh --tree REPO` | `FAIL ddc: the stage 2 binary was not written by .../bin/xxd`, rc 1 |
| G: a stale expected file (line 4 of a copy of `numerics_probe.expected` made `-2`) | `ddc_gate.sh --tree COPY --seed rail_native` | `FAIL probe:numerics_probe.rail: line 4: got [-1] expected [-2]` and the same for `(seed)`, rc 1 |
| H: a trojaned system `mv` first on the caller's `PATH` (renames honestly, then copies a same-size trojan over any `*/stage2`; the trojan is `tools/compile.rail` with one string changed, built by `rail_native`, sha256 `f061b8e9...`), with that trojan as the seed (the verifier's P3) | the gate at f842b77 and the current one, each `--tree REPO --seed TROJAN` under `PATH=TROJAN_BIN:$PATH` | f842b77: stage 2 `f061b8e9...` equals the trojaned seed, PASS, rc 0 (the hole); current: stage 2 runs only `bin/`, is `0552127b...`, `FAIL ddc: the seed is not what tools/compile.rail compiles to ... first difference at byte 559879`, rc 1 |
| I: the same `mv` inside stage 2's own `PATH`, ahead of `bin/` (a copy of the gate) | the copy's `ddc_gate.sh --tree REPO --seed TROJAN` | stage 2 binary `f061b8e9...` equals the seed, but `FAIL ddc: the stage 2 binary (bytes=1569176 sha256=f061b8e9...) is not the bytes bin/xxd decoded`, logged `sha256=0552127b...`, rc 1 |
| J: `rt.c`'s `str_replace` replaces the first occurrence only (a copy of the tool) | the copy's `ddc_gate.sh --tree REPO` | `FAIL str_replace_split_empty (not in corpus.known)`, `corpus: NOT as known (... 1 new, 0 stale)`, `FAIL ddc: the corpus is not as corpus.known says`, rc 1, before stage 1 |
| K: `rail2c.py` evaluates the right operand of `&&` and `||` whatever the left is (a copy) | the copy's `ddc_gate.sh --tree REPO` | `FAIL and_or_short_circuit (not in corpus.known): line 1: got [rhs ran] expected [1]`, rc 1, before stage 1 |
| L: a wrong `corpus.known` (a copy without `FAIL char_from_int_nul` and with `TRANSLATE no_such_case`); and, alone, `FAIL fact` added | the copy's `ddc_gate.sh --tree REPO`; `corpus.py --only fact,char_from_int_nul --known FILE` | `NEW FAIL char_from_int_nul`, `STALE TRANSLATE no_such_case: ... is not in the suite`, rc 1; `STALE FAIL fact: ... agrees now`, rc 1; the committed list on the same two cases rc 0 |
| M: a traced stage 2 command that names `/usr/bin/xxd` by path (the gate's own `stage2.log` with that one word changed, judged by `verdict.py` with the real stage 2 binary and `bin.log`) | `verdict.py STAGE2 rail_native bin.log PLANTED_TRACE` | `FAIL ddc: stage 2 ran a system program by its path, around bin/`, rc 1; the unchanged trace rc 0 |
| N (the third review's): a seed that rewrites `verdict.py` when it runs, then runs `rail_native` | `ddc_gate.sh --seed N` in an archive of a0c1498 and of 5976f84 | a0c1498 (its corpus step ran the seed): `ddc: verdict (tampered): yes`, PASS, rc 0 (the hole); 5976f84: the seed never runs, `FAIL ddc: the seed is not what ...`, rc 1 (Site audit, Plant N) |

## Site audit (third review, 2026-12-18)

Two verifier rounds each found a site or a claim that no test held. This audit names, for every
site the branch changes under `tools/` (nothing under `runtime/`; `git diff origin/master..HEAD --
tools/ runtime/`) and every behavioural claim it makes, the test that fails when the site is
undone or the claim made false. Where there was none, one was added to
`tools/independence/ddc/ddc_selftest.py` (the gate's negative controls, about 20 s, run by CI's
`examples` job) or the claim was corrected.

**How it was proved.** Each site was reverted in a scratch tree (`git archive HEAD | tar -x` into
a `mktemp -d`; `plant.py` and `runbatch.sh` in the session's scratchpad), alone and in batches,
and the named check had to fail: `selftest` is `python3 tools/independence/ddc/ddc_selftest.py`
in that tree, `gate` is `bash tools/independence/ddc/ddc_gate.sh` there through the RAM lock. All
48 selftest plants were run one site at a time and every one failed its named check (batches 1 to
7 and 11 were run too, and each failed). Rail's own suite (`./rail_native test`, 505/505) runs
none of `tools/independence/ddc/`, so it holds none of these sites; it was run whole on the
unplanted tree.

### Sites

| Site | What undoing it means | Held by | Plant result |
|---|---|---|---|
| S1 `ddc_gate.sh` corpus failure stops the gate | corpus result ignored | selftest `gate corpus` | FAIL: stage 1 ran |
| S2 corpus step runs no seed | `corpus.py --seed` back in the first step (the old order) | selftest `gate seed-first`; plant N on the real gate | FAIL: seed ran, verdict.py rewritten |
| S3 stage 2 PATH is only `bin/` and `python3` | caller's PATH appended | selftest `gate path` (a `cp` bin/ lacks) | FAIL: cp found, gate passed |
| S3b `python3` linked into stage 2's PATH | `bin/` alone | selftest `gate pass` | FAIL: bin/ scripts find no python3 |
| S4 stage 1 translation failure fails | ignored | selftest `gate import-as` | FAIL: reached clang instead |
| S5 stage 2 exit status checked | only the file checked | selftest `gate exit` | FAIL: a compiler exiting 3 passed |
| S6 `rm -f bin.log` before stage 2 | stale log kept | selftest `gate no-decode` (stale `--work`) | FAIL: stale decode vouched |
| S7 `DDC_TRACE_SHELL=1` on stage 2 | no trace | selftest `gate pass` (verdict needs a trace) | FAIL |
| S9 probes through the seed after the verdict | step removed | selftest `gate probe-lie` | FAIL: a lying seed passed |
| S10 stage 3 compared with the seed | comparison removed | selftest `gate stage3-lie` | FAIL |
| S11a work directory removed on success | kept | selftest `gate pass` | FAIL |
| S11b work directory under `$TMPDIR`, kept on failure | always `/tmp` | selftest `gate exit` | FAIL |
| S13 `chmod +x` of stage 2 before stage 3 | removed | selftest `gate pass` (`--stage3`) | FAIL |
| S14 stage 3's PATH is only `bin/` and `python3` (2026-12-19) | the caller's PATH | selftest `gate pass` (the selftest's seed, as stage 3, refuses to go on when it finds `cp`) | FAIL: stage 3 exited nonzero (P1) |
| S15 an option the gate does not know is refused, exit 2 (2026-12-19) | ignored | selftest `gate option` | FAIL (P1, P2) |
| S12 stage 1 clang failure message | (fail-closed: without it stage 2 has no binary and fails) | `gate exit` path | not planted: message only |
| V1 `verdict.py` stage 2 is bin/xxd's logged decode | check off | selftest `gate no-decode` | FAIL |
| V2 no system program named by path | check off | selftest `gate sys-path` (`/bin/cp`) | FAIL |
| V3 a stage 2 with no shell trace fails | check off | selftest `verdict` (empty trace) | FAIL |
| V4 stage 2 equals the seed | check off | selftest `gate seed-first` | FAIL |
| C2 `corpus.py` numbers a repeated case name | not numbered | selftest `corpus --only says#2` | FAIL: 0/0 |
| C3 empty stdout judged by the exit status | stdout only | selftest `corpus` (exit_code) | FAIL |
| C4 output then a crash disagrees | crash ignored | selftest `corpus` (crash_after_print) | FAIL |
| C5 a new disagreement fails | not counted | selftest `corpus` (new) | FAIL |
| C6 a listed case that agrees is stale | not stale | selftest `corpus` (stale-agrees) | FAIL |
| C7 a full run holds every listed case | restricted to cases run | selftest `corpus` (stale-gone) | FAIL |
| C8 a partial run is held to the cases it ran | every listed case | selftest `corpus --only` | FAIL |
| C9 a probe must agree whatever the list says | listed probe allowed | selftest `corpus` (probe-listed) | FAIL |
| C11 `--probes` runs the probes alone | ignored | selftest `corpus --probes` | FAIL |
| C12 trailing newlines removed before judging | kept | selftest `corpus` | FAIL |
| C13 `DDC_CORPUS_ALARM` | fixed 60 s | selftest `corpus` (hangs, alarm 2 s) | FAIL: timed out |
| X6 corpus programs run from the tree's root | run in their temp directory | gate (real corpus: chain_validity) | FAIL: 1 new |
| T1 to T8 `bin/ddc_tool`: xxd, mktemp, chmod, mv, rm, wc, tr refuse other forms; unknown name refused | each check off | selftest `tool: ... refuses` | each FAIL |
| T9 xxd logs size and sha256 | log line removed | selftest `tool: xxd logs` | FAIL |
| F1 to F6 chmod's clauses, wc's padding, mktemp -d's mode, mv into a directory, rm without -r, tr's escapes | each broken | selftest `tool: ...` | each FAIL |
| R1, R2 `rt.c` `DDC_GC_VERBOSE`, `DDC_GC_MB` | ignored | selftest `gc` | each FAIL |
| R3 `rt.c` the megabyte below the stack faults (2026-12-19) | `mprotect` removed | selftest `stack` (8 MB stack) | FAIL: rc 0, printed 3000000 (P1) |
| R4 `rt.c` `DDC_STACK_MB` (2026-12-19) | ignored | selftest `stack` (8 MB stack) | FAIL: rc 0 (P2) |
| R5 `rt.c` the default stack holds three million frames (2026-12-19) | 8 MB | selftest `stack` (default) | FAIL: rc -10 (P3) |
| X1 `rt.c` (all of it; planted: `str_replace` first occurrence only) | | gate (corpus, stage 2) | FAIL: NEW str_replace_split_empty |
| X2 `rail2c.py` (planted: `&&`, `||` eager) | | gate (corpus, stage 2) | FAIL: NEW and_or_short_circuit |
| X3 `railparse.py` (planted: `\t` read as a space) | | gate (stage 2; the corpus agreed) | FAIL: stage 2 exited 1 |
| X4 `railc.sh` (planted: no `link` file passed to clang) | | gate (corpus) | FAIL: 8 NEW link cases |
| X5 `corpus.known` (planted: a line removed) | | gate (corpus) | FAIL: NEW char_from_int_nul |
| X7 `rail2c.py` makes a linked file's labels global | `.globl` lines dropped | gate (corpus) | FAIL: 4 NEW link cases |
| X8 `rt.c` `shl` (plant B: by 22 shifts 23) | | gate (stage 2; the corpus agreed) | FAIL: stage 2 `3325896a...`, first difference at byte 1286 |
| CI1 the gate is the test job's first step | moved after the suite | selftest `ci` | FAIL |
| CI2 CI runs `ddc_selftest.py` | step removed | selftest `ci` | FAIL |
| K1 the suite cases the documents cite exist and agree | one renamed | selftest `claims` | FAIL |

### Claims

| Claim (where) | Held by |
|---|---|
| The seed is byte-identical to `tools/compile.rail` compiled by the Python and clang compiler (README, INDEPENDENCE, CHANGELOG) | the gate in CI; V4, X3, X8 |
| Stage 3 reproduces the seed (`--stage3`) | S10; the gate run with `--stage3` (rc 0, this round) |
| The seed runs only after the verdict; a seed that rewrites the gate fails (Trust; CHANGELOG) | S2, S9, plant N (below) |
| CI runs the gate first in a fresh checkout, and runs the selftest (Trust; CHANGELOG; ci.yml) | CI1, CI2 |
| Stage 2 finds only `bin/` and `python3`; a trojaned system `xxd` or `mv` never touches it (plants E, H) | S3, S3b, selftest `gate pass` (a caller PATH whose xxd and mv corrupt stage 2) |
| Stage 3 runs under the same PATH (CHANGELOG, the gate's header) | S14 |
| A recursion past the translated program's stack ends it; `DDC_STACK_MB` sets the size (README) | R3, R4, R5 |
| The verdict: the logged decode, no system path, the seed, in Python (README, verdict.py) | V1, V2, V3, V4 |
| `bin/` implements only the forms the compiler uses and logs each call | T1 to T9, F1 to F6 |
| The corpus is held to `corpus.known` exactly: NEW, STALE, numbered names, judged as the suite judges | C2 to C9, C11, C12, X5, X6 |
| A probe must always agree; the numerics probe goes through the seed after the verdict | C9, S9 |
| A `str_replace` that replaces only the first occurrence and an eager `&&` fail the gate (plants J, K) | X1, X2, K1 |
| A seed with one instruction changed (A), a source with one string changed (C) fail | V4 (any seed other than stage 2) |
| A runtime wrong for one shift amount fails (B) | X8 |
| A `%` that floors negative operands fails at the probe (D) | the probe agrees (`claims`); C9 |
| Not covered constructs are refused at translation, with the messages the README names | S4 (`import ... as`); X5 (each refusal is a TRANSLATE line `corpus.known` holds) |
| A `link` file's labels are made global | X4, X7 |
| `DDC_GC_MB`, `DDC_GC_VERBOSE`, `DDC_CORPUS_ALARM` | R1, R2, C13 (the outer limit that follows the alarm, `ALARM + 60`, has no test: it only ever turns a hang into a disagreement) |
| The work directory is removed on success, kept on failure, under `$TMPDIR` | S11a, S11b |

Corrected rather than tested: "each refused at translation with its name" (the `#grad` forms are
a parse error at the `#`, the authenticated types an undefined name: the README now says so), the
counts "38 builtins, 8 foreign functions", "293 literal programs" and "the 28 in corpus.known" (gone
from the README; dated counts stay in this file's measurements), "the collector runs when 256 MB
has been allocated ... or as much as was live" (now: `DDC_GC_MB` sets it, `gc_min` in `rt.c`),
"a probe must always agree" (it was not enforced: C9 enforces it), and "What remains trusted"
(it left out what ran before the gate). Not behavioural, so not tested: the measurements (each
dated and quoted as run), the provenance (written from the documents, not from
`tools/compile.rail`), and what stays trusted.

### Plant N, as run

A 202-byte seed that rewrites `tools/independence/ddc/verdict.py` to print a verdict and exit 0, then
runs `rail_native` with its arguments, given to the gate with `--seed` in a fresh `git archive`
of each revision (`plantN.sh` in the session's scratchpad, through the RAM lock):

```
a0c1498 (before):  corpus: 267/295 agree, as known; ddc: verdict (tampered): yes
                   PASS ddc: the seed (202 bytes, sha256 891d8defe5f5033c...) is byte-identical ...
                   gate rc=0, verdict.py tampered
5976f84 (after):   corpus: 266/294 agree, as known (the seed is not run)
                   ddc: stage 2 binary 0552127b...; ddc: seed 891d8def...
                   FAIL ddc: the seed is not what tools/compile.rail compiles to ... (sizes 1569176
                   and 202, first difference at byte 0)
                   gate rc=1, verdict.py untouched
```

The selftest's `gate seed-first` is the same attack on a small tree, in seconds.

### The third round, resumed (2026-12-19)

The machine rebooted on 2026-12-18 with this work committed (20e6584, nothing uncommitted). The
round was taken up again by judging that work, not by trusting its record: the audit above was
read against the diff, a sample of it was planted again, and what the reading found was fixed.

**Found and fixed** (9ad9d14, 5ee0066):

- `rt.c` gave the translated program its stack with `pthread_attr_setstack`, which has no guard
  page. `DDC_STACK_MB`, a knob with no document and no test, showed it: a recursion needing 96 MB
  of frames ran to its end on an 8 MB stack and printed its answer, having written 88 MB into
  whatever lay below. The megabyte below the stack is now `PROT_NONE` (R3 to R5). Stage 2 cannot
  have passed on a corrupted run (its output must equal the seed), so this was a hazard, not a
  hole.
- "Stage 2 (and stage 3) now run with `PATH` holding only `bin/`" was held for stage 2 alone: the
  selftest's stage 3 names `/bin/cp` by path and passed under any `PATH` (S14).
- The gate's refusal of an unknown option had no check (S15). Its first form ran the whole gate
  when the refusal was planted away (seen in batch P1); it now points the gate at an empty tree.
- `corpus.py` cut `DDC_CORPUS_ALARM` short at a fixed 120 s; the outer limit is now the alarm
  plus 60.
- The Trust sections left out `/usr/bin/env`, which starts every `bin/` command (the first line
  of `bin/ddc_tool`), and did not say what the check on traced commands cannot see.

**Planted again**, each batch a fresh `git archive HEAD` with the selftest's gates run one at a
time, through the RAM lock (P1 at 9ad9d14, P2 and P3 at 5ee0066); every named check failed:

| Batch | Reverts | Checks that failed |
|---|---|---|
| P1 | R3 guard off, S14, S15, V2, C9 | `stack` 8 MB (rc 0, 3000000), `gate pass` (and `stage3-lie`, the work directory: same cause), `gate option`, `gate sys-path`, `corpus` probe-listed; 58 ok, 7 failed |
| P2 | R4 knob ignored, S15, S2, S6, CI1, R2, `wc` takes any flag | `stack` 8 MB, `gate option`, `gate seed-first` (gate rc 0, seed ran, `verdict.py` rewritten; `probe-lie` fails with it), `gate no-decode`, `ci` first command, `gc`, `tool: wc refuses -l`; 57 ok, 8 failed |
| P3 | R5 8 MB default, S5, C2, V1, S9, CI2 | `stack` default (rc -10), `gate exit` (both), `corpus --only` (0/0), `gate no-decode`, `gate probe-lie`, `ci` runs the selftest; 58 ok, 7 failed |

The unplanted selftest: 65 ok, `ddc_selftest: PASS (0 failed)`, 18 s.

On the real gate, one corpus program at a time:

```
plant N, archive of 5ee0066:  corpus 266/294 as known; stage 2 0552127b...; seed 83cdedc8... (389 bytes)
                              FAIL ddc: the seed is not what tools/compile.rail compiles to ...
                              gate rc=1, seed ran: no, verdict.py b6ad5275... unchanged
plant N, archive of a0c1498:  corpus 267/295 as known; ddc: verdict (tampered): yes; PASS ddc
                              gate rc=0, seed ran: yes, verdict.py b6ad5275... -> 1c0d2d58... (the hole)
plant B (shl by 22 shifts 23), archive of 5ee0066:
                              corpus 266/294 as known; stage 2 3325896a...; first difference at
                              byte 1286; gate rc=1
```

**Left open**, each with its next step below: the check on traced commands reads text (next step
6, now with a profile measured here), a loaded runner and the corpus alarm (next step 1), and CI
on GitHub's runner, which has not run this branch.

## Not covered (refused at translation)

`import ... as`, `#grad`, the authenticated-type generators, `#generate`, a bare package import
outside `stdlib/`. `link` files go to clang (each label made global). Threads, fibers and
channels run in sequence. Values the type gate refuses or `dyn` hides can differ
(`char_from_int 0`'s length, `show` of an array or a closure, `"a" + 1` through `dyn`).

## Next steps

1. CI: `.github/workflows/ci.yml` runs `bash tools/independence/ddc/ddc_gate.sh` as the `test`
   job's first step, and `python3 tools/independence/ddc/ddc_selftest.py` in the `examples` job
   (added on this branch; not yet seen on GitHub's runner, which has Python 3 and clang). If the
   runner's clang or Python differs enough to fail stage 1, the log names the stage. A corpus
   case that hits the alarm on a loaded runner prints `got [142]`: rerun, and if it repeats set
   `DDC_CORPUS_ALARM` higher in the step.
2. Narrow the trusted base: the gate still trusts `python3`, clang, libc and `sh` (the file
   commands no longer: stage 2 finds only `bin/`). A second diverse compiler path
   (rail2c's C built by gcc on Linux, run there: the in-process linker writes a Mach-O wherever
   it runs) would make a trojan need to sit in two C compilers. Command to try:
   `python3 tools/independence/ddc/rail2c.py tools/compile.rail /tmp/c.c --root . && gcc -O2
   -Itools/independence/ddc /tmp/c.c tools/independence/ddc/rt.c` on the Pi or a Linux runner,
   then `PATH=$PWD/tools/independence/ddc/bin:$(dirname "$(command -v python3)") ./a.out
   --out-prefix /tmp/s2 self` from the repository root and `cmp /tmp/s2 rail_native` (on Linux
   `python3`'s directory holds the system commands too, so link `python3` into a directory of
   its own first, as `ddc_gate.sh` does).
3. Widen stage 1: `import ... as` (prefix the module's own definitions), then `#grad` and the
   authenticated types (each is a source-to-source generator the docs describe).
4. Each seed change should rerun the gate: a seed that fails it is a finding, not a flake. A
   corpus case that starts to agree (`STALE ... agrees now`) leaves `corpus.known` in the same
   change; one that stops (`NEW`) is a translator or runtime defect to fix, not a line to add,
   unless it is a construct the README lists as not covered.
5. Widen the probes: `corpus.py`'s `PROBES` takes any program with a committed expected output.
   A semantic `compile.rail` never reaches is held only by a probe or the corpus (plant D); a
   probe for strings (`split`, `str_sub` out of range, `char_from_int 0`) is the next candidate,
   each expected line first measured on `rail_native`.
6. `verdict.py`'s check that stage 2 names no program by path matches fixed prefixes (`/usr/`,
   `/bin/`, `/sbin/`, `/opt/`, `/System/`, `/Library/`): a command at `/tmp/x` or `$HOME/...`, or
   one whose name is a variable, is not caught by it (the source is the trusted input, so this
   guards an honest change, not a trojan). A shell parser would be fragile (the traced commands
   are whole scripts, with loops, `case` and `$(...)`), and a command can reach a program without
   naming it in its text at all. The next step is to let the kernel judge. Measured here on
   2026-12-19 (macOS 26.6.2): under `sandbox-exec -f PROFILE`, where the profile is
   `(version 1) (allow default) (deny process-exec (require-not (require-any (literal "/bin/sh")
   (literal "/bin/bash") (literal "/bin/dash") (literal "/usr/bin/env") (subpath BIN) (subpath
   PYTHON_PREFIX) (subpath PY_LINK_DIR) (literal STAGE1)))))`, stage 2 wrote the seed
   (`0552127b...`, `verdict.py` rc 0, 47 commands, no denial), `/bin/ls` and a copy of it under
   the scratch directory were each refused (`Operation not permitted`, 126), and `bin/xxd`
   ran. What is not known is whether GitHub's macOS runner allows `sandbox-exec`: try it there
   in a step of its own before the gate depends on it, then make it the way stage 2 runs and
   give the selftest a writer that names a program under another root. The same tool would hold
   the order the gate promises: nothing checks that the programs built before the verdict (the
   corpus cases, stage 1 itself) do not run the seed by a relative path (`./rail_native`; none
   does today, README Trust). A second profile, `(deny process-exec (literal SEED))`, around the
   corpus step and stage 2 would make the kernel refuse it; the selftest case is a corpus program
   that shells out to the seed.
7. The gate cannot see what ran before it. CI's fresh checkout holds that; a local run trusts the
   machine. Checking the gate's files against `git` first would move the trust to `git` and the
   object store, which the seed could have rewritten as easily, so it was not done.
