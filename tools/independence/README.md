# Independent verification

This directory holds the independent re-implementations: code written in a different language
(Python, and C for the double-compiling runtime), from the documents and sharing no code with
Rail's compiler, linker or seed, that checks what they produce. It is apart from the small
platform boundary (kernel syscalls) tracked in [`SHIMS.md`](../../SHIMS.md): those shims exist out of platform necessity;
this exists out of *choice*, because independence requires a different language by a different
code path. Other non-Rail checkers live elsewhere: the semantic oracle in
[`tools/fuzz/`](../fuzz/SEMANTICS.md) and the C probe in `tools/verify/numerics_vs_c/`.

[`docs/INDEPENDENCE.md`](../../docs/INDEPENDENCE.md) explains why: Rail's
byte-identical self-hosting proves a fixed point exists, but it does **not**
defeat a trusting-trust attack: a malicious seed could reproduce itself
byte-for-byte while miscompiling a target. A Rail compiler verifying a Rail
compiler is not *independent*. The independent check therefore has to be written
in a different language, by a different code path. That is what lives here.

This is a deliberate, owned exception to the repo's Rail-on-Rail convention, and
the exception is the whole point.

## `seed_writer.py`: the seed format, written a second time (Tier 3 step 9, 2026-10-22)

[`docs/SEED_FORMAT.md`](../../docs/SEED_FORMAT.md) describes the Mach-O that
`tools/v5/link_lib.rail` writes around every program, the seed included. `seed_writer.py`
is that document's proof: a **Python** writer, importing nothing from the tree, that reads the
same `.s` subset and must produce the same bytes. `exit42.s` is the proof program (every region
of the format in 30 lines; it stores 42 and exits with it) and `link_file.rail` is the Rail half
(`lk_link_file` on a named `.s`).

```bash
bash tools/independence/seed_format_gate.sh
# PASS seed_format: <N> bytes identical from both writers; the file runs and exits 42
```

CI runs the gate after the suite. A planted change to either writer fails the `cmp` even when
the file still runs (a changed signing identifier does), which is why the gate compares bytes.
Agreement means the document is complete enough to rebuild the container without the Rail
linker; it says nothing about the instructions inside it, which are the compiler's.

## `arm64/`: the instructions, read a second time (2026-12-18)

An executable model of the ARM64 forms Rail emits, written from the Arm ARM's pseudocode, held
to Rail's binaries (decoding, clang's encoding, objdump's reading) and to the CPU by
differential execution. [`arm64/README.md`](arm64/README.md) has the claim, its limits and the
numbers; `bash tools/independence/arm64/gate.sh SELF BIN...` runs it.

## `tv/`: each function's code against its source (2026-12-18)

Per-compile translation validation on top of the ARM64 model: a function's machine code run on
the model and its source run on an independent semantics of a Rail subset (`tv/railsem.py`,
from the documents), over edge and random inputs, and the two compared symbolically for all
inputs where the terms allow (loops by induction). [`tv/README.md`](tv/README.md) has what is
validated, sampled, proved and trusted, the coverage of the self-compile and the suite, and one
miscompile it found; `bash tools/independence/tv/gate.sh` runs it with six planted miscompiles
and one fault planted in the checker.

## `ddc/`: diverse double-compiling of the seed (Phase 3c, 2026-12-18)

A translator from Rail to C in Python and a C runtime, written from the documents; clang builds
`tools/compile.rail` with them, and that compiler compiles `tools/compile.rail` to the seed's
exact bytes. `bash tools/independence/ddc/ddc_gate.sh` runs it; `ddc/README.md` says what is
covered and trusted, `docs/research/ddc-progress.md` what was measured.

## The semantic oracle

The independent evaluator of the Rail core, run differentially against `rail_native`, is
`tools/fuzz/semantic.py` ([`tools/fuzz/SEMANTICS.md`](../fuzz/SEMANTICS.md)).
