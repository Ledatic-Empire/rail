# Independent verification: closing the trusting-trust gap

[THREAT_MODEL.md](THREAT_MODEL.md) names the one gap Rail's self-hosting does not
close: **a Rail compiler verifying a Rail compiler is not independent.** A
byte-identical self-compile proves a fixed point exists; it does not prove the seed
binary faithfully implements its source. A malicious seed could reproduce itself
byte-for-byte while miscompiling a target (Thompson's "trusting trust"). This page began
as the design for an *independent* check; most of it now runs. Done, and run by CI: an
independent semantic oracle for native execution (Option A), the seed's container rebuilt
by a Python writer, an ARM64 model that reads the instructions Rail emits, translation
validation of each function's code against its source, and diverse double-compiling of the
seed (sections below). Not done: a bootstrap from a small, hand-auditable core (Option C's
second half). Each check is bounded by what it covers, as its section says; none is a
proof that the compiler is correct.

## The threat, precisely

A trojaned `rail_native` that (a) miscompiles some program P and (b) re-inserts (a)
when it compiles `compile.rail`. Reproducible builds do not catch this: the trojan
reproduces itself. The source is auditable, so a *source* trojan is out of scope;
the danger is a **binary** behaviour absent from the source.

## Options, by how much independence they actually buy

### Option A: Non-Rail reference interpreter + differential testing  ★ recommended first
Implement a small interpreter for a **frozen Rail-core subset** in a *different
language* (e.g. Python), covering the constructs the test + conformance corpora use
(ints, lists, tuples, ADTs, pattern match, closures, the core builtins). Run every
corpus program through **both** `rail_native` (compile → run) and the independent
interpreter, and diff the outputs.

- **Independence: genuine** (different language, different author-path). A trojaned
  seed that miscompiles a covered program P diverges from the interpreter → detected.
- **Coverage: partial**: whatever the interpreter + corpus exercise. Grows over time.
- **Cost: low**, and it reuses the suite and the fuzz corpus (`tools/fuzz/`; the semantic oracle there is this option, shipped: `tools/fuzz/semantic.py` runs in CI).
- **Note:** this is the one component that *must not* be Rail; independence requires
  a non-Rail implementation. It is a deliberate, justified exception to the
  Rail-on-Rail convention, not a violation.

### Option B: Diverse Double-Compilation via the x86_64 backend
Cross-compile `compile.rail` with the x86_64 backend → `M_x86`; run `M_x86` to
compile `compile.rail` back to ARM64 → `O`; compare `O` to the normal ARM64
self-compile.

- **Independence: weak for this threat.** `M_x86` is produced *by the same ARM64
  seed*, so a seed-resident trojan is inherited. This checks **ARM64-vs-x86 codegen
  agreement** (genuinely useful for *correctness* / differential miscompilation), but
  does **not** defeat a trojan living in the seed.
- **Cost: low**: reuses the existing x86_64 backend. Good as a complementary
  cross-backend consistency check, not as the trusting-trust answer.

### Option C: Independently-bootstrapped second seed
A minimal bootstrap chain from a tiny, hand-auditable core (à la bootstrappable.org /
GNU Mes / Wheeler's DDC with a genuinely different compiler).

- **Independence: strongest.** Also the most work; long-term goal.

## Recommended phased plan

1. **Phase 3a (Option A)**: the non-Rail reference interpreter + differential run over
   the corpus. Genuine independence, tractable, reuses the conformance suite.
2. **Phase 3b (Option B)**: wire the x86 cross-compile diff as a complementary
   cross-backend consistency check in CI.
3. **Phase 3c (Option C)**: a minimal independently-bootstrapped core, when warranted. The DDC
   half of it is done (2026-12-18, below); a bootstrap from a hand-auditable core is not.

## What to claim (and not) once 3a exists

> Every corpus program produces identical output under `rail_native` and an
> independent non-Rail interpreter, so a seed trojan affecting any covered program
> would have to also corrupt the independent checker, which it cannot reach.

Not "the compiler is proven correct." Coverage is the corpus; the claim is bounded by
it, and [STATUS.md](STATUS.md) / [VERIFY.md](../VERIFY.md) should state that bound.

## The container, independently rebuilt (Tier 3 step 9, 2026-10-22)

The seed is not only a fixed point of the compiler; it is a file in a format. Until step 9 that
format existed only in the Rail linker's code, transcribed from one `ld` output whose notes were
lost. [SEED_FORMAT.md](SEED_FORMAT.md) now states it, and `tools/independence/seed_writer.py`,
a Python writer written from the document, rebuilds `tools/independence/exit42.s` to the same
bytes `lk_link_file` writes (`tools/independence/seed_format_gate.sh`, run by CI). This is the
same kind of independence as Option A, applied to the container rather than the semantics: a
second implementation, in another language, that the Rail toolchain cannot reach. It bounds
what a reader must trust to "the loader accepts these bytes", which Apple's `codesign` and
`otool` can be asked about without Rail.

## The instructions, independently read (2026-12-18)

The container is rebuilt without Rail; the instructions inside it were still read only by
Rail's assembler and the CPU. `tools/independence/arm64/` is a third reader: an executable
model of the ARM64 forms Rail emits, in Python, written from the Arm Architecture Reference
Manual's decode and Operation pseudocode (floating point on exact rationals, rounded once),
never from `tools/v5/`. It is held to Rail's binaries three ways (every instruction word
decodes; Rail's word equals clang's for the same `.s`, and the model's decoding equals
objdump's) and to the CPU by differential execution: every distinct word Rail emitted, mutants
of each form, and whole functions of the self-compile, run on this Mac's core and on the model
from stratified random states, compared register for register, flag for flag and byte for
byte. Its README states the claim and its bound: tested on the vectors run, on one core under
Darwin, for the forms Rail emits; not proved. It is the ground a proof about Rail's output
would stand on, the role Rattle's x86 model plays for its executables.

## Each function's code against its source (2026-12-18)

`tools/independence/tv/` stands on that model. For one compiled program it takes each function
whose meaning `railsem.py` can give (a Rail subset read from the language reference and
NUMERICS.md, never from the compiler: ints, bools, tuples of them) and checks the function's
machine code against its source two ways: sampled (the code on the model, the source on
`railsem.py`, edge values and the function's own literals first) and symbolically, for all
inputs (the code and the source over the same terms, every path, loops by induction). A
function is refuted only with a concrete input on which the two differ: a different value, a
fault, no return where the source returns, code the model cannot follow (a system call, a word
it does not decode) where the source returns, or x19 to x29 or sp not restored. Inputs the source
has no value for are skipped and counted, and a proof the concrete replay contradicts fails the
validation as the checker's own fault. On the self-compile it
reaches the instruction encoders and the format constants, about one function in twenty
(counts in its README), and it found one miscompile in Rail: a loop made from a tail call keeps
a value the source wraps to 63 bits in 64 (`tools/independence/tv/known/loop_wrap.rail`; fixed
2026-12-18, suite t680 to t690).

## Non-Rail code in the repository (decided)

The independent checkers are **non-Rail code** (Python and C), on purpose. That deviates
from the Rail-on-Rail convention, and it was decided as a deliberate exception: an
independence checker must not be Rail. The checkers above and below are the result.

## Diverse double-compiling, done (Phase 3c, 2026-12-18)

`tools/independence/ddc/` is a second implementation of Rail in Python and C: a translator from
Rail to C (`rail2c.py`, with its own parser) and a C runtime with its own collector (`rt.c`),
written from this repository's documents and black-box runs of `rail_native`, never from
`tools/compile.rail`'s parser, code generator or runtime. clang builds the C. The result is a
Rail compiler no Rail compiler built, and it compiles `tools/compile.rail` to the seed:

```bash
bash tools/independence/ddc/ddc_gate.sh --stage3
# PASS ddc: the seed (<size> bytes, sha256 <sha256>...) is byte-identical to tools/compile.rail
# compiled by a compiler built from it with Python and clang
```

That is Wheeler's diverse double-compiling: the seed's bytes are what its source means under an
implementation that shares no code with it, so a trojan in the seed would have to live in Python,
clang or libc as well, and recognise this translation of the compiler there. The gate fails on a
seed with one instruction changed, on a runtime wrong for one shift amount, on a source with
one string changed, on a runtime whose `%` floors negative operands (the corpus step's numerics
probe), on a runtime `str_replace` that replaces only the first occurrence and a translated `&&`
that evaluates its right side (the corpus step, held to `corpus.known`), on a trojaned system `xxd`
paired with the seed it would have made, and on a trojaned system `mv` that renames a same-size
trojan over the output, and on a seed that rewrites the gate's own files when it runs (the seed
runs only after the verdict; `docs/research/ddc-progress.md`, plants A to N). Every byte the compiler
writes passes through `xxd -r -p` and its file is renamed into place by `mv -f`, in the seed's own
builds as in stage 2, so stage 2 runs with `PATH` holding only the gate's own Python commands
(`bin/`: `xxd`, `mktemp`, `chmod`, `mv`, `rm`, `wc`, `tr`) and `python3`, and the gate requires
that the stage 2 binary be the bytes `bin/xxd` logged decoding (size and sha256). What it still
trusts: `python3` and `clang` as `PATH` finds them, `/usr/bin/env` (it starts each of the gate's
Python commands), libc, `/bin/sh` and its builtins, the kernel,
and that nothing the seed built ran on the machine before the gate (CI runs the gate as the test
job's first step in a fresh checkout). The table is in `tools/independence/ddc/README.md`, Trust.
`tools/independence/ddc/ddc_selftest.py` attacks each of the gate's checks and fails if one is
undone.
