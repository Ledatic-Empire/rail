# An executable model of the ARM64 that Rail emits

Rail's fixed point says the compiler reproduces itself. It says nothing about what the
instructions in the binary do: that is the CPU's business, read through the compiler's own
assembler. This directory is a second reading of those instructions, in Python, written from
the Arm Architecture Reference Manual (DDI 0487: the A64 encoding index, each instruction's
decode and Operation pseudocode, and the shared pseudocode it calls: `AddWithCarry`,
`DecodeBitMasks`, `ShiftReg`, `ExtendReg`, `ConditionHolds`, `FPRound`, `FPAdd`, `FPMulAdd`,
`FPCompare`, `FPToFixed`, `FPConvert`, ...). It is the counterpart, scaled to what Rail needs,
of the x86 model Rattle uses to carry proofs down to an executable's bytes. Nothing here reads
Rail's encoder or assembler (`tools/v5/`): the model learns what a word means from the manual,
so it can disagree with Rail, with clang and with the CPU.

| File | What it is |
|---|---|
| `model.py` | the decoder (32-bit word to form, fields and LLVM's spelling) and the executor over x0..x30, sp, pc, NZCV, v0..v31 (128-bit), FPCR, FPSR and byte-addressed memory |
| `fp.py` | IEEE 754 binary16/32/64 as the manual's pseudocode defines it, on exact rationals: every result is rounded once by `fp_round`, so no host float operation decides one |
| `harness.c` | the native side (test harness only, built with the system clang): the kernel loads a whole state from a signal frame, the words run from a `MAP_JIT` buffer of `brk`, the kernel dumps the state at the first trap. Its buffers are asked for at fixed addresses, so a run repeats |
| `layout.py` | which words of a Rail binary are instructions (Rail puts string data inside `__text`), located through the `.s` and checked against the binary's `__text` size |
| `inventory.py` | the instruction inventory: every instruction word of a set of binaries, by form, with counts |
| `decode_check.py` | three readings of every word: Rail's word against clang's, the model's decoding against objdump's |
| `difftest.py` | every distinct Rail word, and mutants of each form, run on the CPU and the model from stratified random states |
| `funcs.py` | whole functions of the self-compile that run alone, on the CPU and the model |
| `corpus.py` | builds the sample: the suite's `run_test` programs, the tree's programs, each stdlib module |
| `gate.sh` | the four checks in order; `--plant NAME` makes the model wrong on purpose and must fail (the plants are run by hand: CI runs the gate with none) |
| `INVENTORY.md` | a dated snapshot of `inventory.py`'s counts by form (master cd15efd, 2026-12-18); no script in the tree writes it, so it is not kept current |

```bash
D=$(mktemp -d)
./rail_native --out-prefix $D/self self             # about 10 GB peak, about 20 s on an M4 Pro: D/self and D/self.s
python3 tools/independence/arm64/corpus.py --rail ./rail_native $D/corpus
bash tools/independence/arm64/gate.sh $D/self $(ls $D/corpus/*.s | sed 's/\.s$//')
```

## The claim

For the binaries checked (the self-compile and the corpus, as measured on 2026-12-18 from
master cd15efd's seed on an Apple M4 Pro, macOS 26.6.2):

1. **Every instruction word decodes in the model.** 489 binaries, 3,958,004 instruction words,
   118 forms, 74,354 distinct words, 0 undecoded (`inventory.py`).
2. **Three readings of each word agree.** Rail's word equals clang's for the same `.s` (the
   fields a relocation leaves to the linker excepted: 201,924 words carry one), and the model's
   decoding, printed in LLVM's syntax, equals objdump's: 3,958,004 words, 0 disagreements
   (`decode_check.py`).
3. **The model computes what the CPU computes, on the vectors run.** Every distinct Rail word
   from 3 random states, and 300 mutants of each form from one state each: every general
   register, sp, the stopping pc, NZCV, all 32 vector registers in full, FPSR, FPCR, the signal
   that stopped the run (and a memory fault's address), and every byte of a 16 KB page
   (`difftest.py`).
   Counts: see "Measured" below.
4. **Whole functions agree.** The self-compile's functions that need nothing outside
   themselves, run whole from random arguments to their `ret` or their fault (`funcs.py`).

## Its limits: tested, not proved

* **Tested on the vectors run, not proved for all inputs.** A form is as right as the states
  that exercised it. The states lean on the edges (0, all ones, sign boundaries, carries, tagged
  Rail integers, equal and off-by-one register pairs; for FP: +-0, +-inf, quiet and signalling
  NaNs with payloads, denormals, the normal limits, ties, the conversion limits; FPCR with
  default NaN, flush to zero and every rounding mode), but a rare carry or a rounding corner
  can still hide.
* **One CPU, one OS.** The judge is the Apple silicon core the gate runs on, under Darwin. Where the manual leaves a
  choice to the implementation, the model encodes what Darwin on Apple silicon does: TBI0 (a
  data address's top byte is ignored, and a fault reports the address whole), SP alignment
  checking at EL0, FPCR.AH/FIZ/NEP read as 0. Another core may differ there.
* **Scope is Rail's forms.** 118 forms plus `brk` and `nop` for the harness. Any other word is
  `Undefined` in the model, never guessed. CONSTRAINED UNPREDICTABLE encodings (a write-back
  load whose base is its destination, `ldp` into one register twice) are marked and not
  compared; Rail emits none.
* **Not modelled:** `svc` (the kernel answers, not the ISA: decoded and checked three ways, not
  executed), exclusive and atomic memory, system registers, exceptions beyond the faults a test
  can meet (data abort, SP and PC alignment, undefined instruction, `brk`), the memory model
  between threads, timing. x18 is not compared: Darwin zeroes it on the way back to user space.
* **The harness is trusted to be a harness.** It writes the state through the kernel's signal
  frame and reads it back the same way; a kernel that rewrote a register would show up as a
  disagreement, not as agreement.
* **Function runs need no outside help:** a function that calls another, makes a system call or
  reaches a global through `adrp` is not run whole (the counts are printed); its instructions
  are still each held to the CPU in (3).

## Measured

The full gate on 2026-12-18 (master cd15efd's seed; SELF is its self-compile, which is the seed
byte for byte, and the 488 programs `corpus.py` built; Apple M4 Pro, macOS 26.6.2; 366 s, the
whole gate under 250 MB resident; re-measured with the harness at its fixed addresses):

```
$ bash tools/independence/arm64/gate.sh $S/self $(ls $S/cfull/*.s | sed 's/\.s$//'); echo rc=$?
489 binaries, 3958004 instruction words, 118 forms, 74354 distinct words, 0 undecoded
decode_check: 489 binaries, 3958004 instruction words, 201924 with relocated fields, 0 disagreements
not run: 1 SVC (a system call: the kernel decides, not the ISA)
not run: 45 mutant, no state whose memory answer is known on both sides: B
not run: 52 mutant, no state whose memory answer is known on both sides: BL
stops: SIGTRAP 256842, SIGSEGV 341, SIGBUS 72
harness: code 300800000, page 310004000
difftest: 117 forms, 257255 vectors run, 0 disagreements (seed 1)
functions: 2297 global labels in self, 350 run alone (the rest: BL 1206, ADRP 627, branch leaves the function 101, SVC 8, BLR 5)
not run: 38 ran past 20000 model steps
runs ended by: ret 5667, SIGSEGV 1030, SIGBUS 303
harness: code 300800000, page 310004000
funcs: 350 functions, 7000 runs, 391624 instructions on the model, 0 disagreements (seed 1)
PASS arm64 model
rc=0
```

`stops` counts how each vector ended on the CPU: SIGTRAP is the `brk` after the words (the
instruction completed), SIGSEGV and SIGBUS are faults the model predicted at the same pc (and,
for a memory fault, at the same address). The vectors not run are mutant branches whose target leaves the 16 MB code buffer
(the harness cannot know what is mapped there) and the one `svc`. Every one of Rail's own
words ran. The quick form CI runs (`corpus.py --quick`, `ARM64_MAX_WORDS=300 ARM64_STATES=2
ARM64_MUTANTS=100 ARM64_FUNC_STATES=5`): 26 binaries, 447,749 words, 112 forms, 18,066 vectors,
1,750 function runs (108,894 instructions on the model), 0 disagreements, 31 s on the M4 Pro.

**A run repeats.** Which random states can be compared depends on where the harness's buffers
are: a mutant branch whose target falls below 4 GB lands in `__PAGEZERO`, a known fault, while
one that falls elsewhere could meet a mapping the model does not know of, so that state is drawn
again, and from then on the random stream differs. With the buffers wherever the kernel put
them (the first version of this harness), three runs of the quick form with `--seed 1` gave
18,074, 18,075 and 18,066 vectors. `harness.c` now asks for its code buffer at 0x300000000 and
its page at 0x310004000 (as hints, never `MAP_FIXED`), and `difftest.py` and `funcs.py` print
where they landed (`harness: code 300800000, page 310004000`), adding `(not the addresses asked
for: the counts may differ from run to run)` when the kernel put them elsewhere. Measured
2026-12-18: three quick-form difftest runs with `--seed 1` printed byte-identical output (18,066
vectors) and chose the same states for every vector, two `funcs.py` runs were byte-identical,
and the four plants below each ran 18,066 vectors. The old harness, run twice more the same
way, landed at other addresses each time (and ran 18,074 vectors both times). On GitHub's runner, CI's log of this step shows where the
buffers landed in its `harness:` line.

## Findings while building it

Each disagreement is a finding. The ones met so far were the model's, each now fixed and held
by the differential test:

* `fmadd` with bit 29 set (`S` = 1) is unallocated: the CPU raised SIGILL, the model ran it.
* The load/store-multiple-structures class needs bit 21 clear: a word with it set (`4cff8c31`)
  is SIGILL on the CPU and was an `ld2` in the model.
* The FP-to-integer conversion class was shadowed by the FP data-processing class, so `fmov`,
  `scvtf` and `fcvtzs` would not have decoded (found reading the decoder before the first
  inventory ran).
* Darwin runs EL0 with TBI0 set: `ldr s25, [sp, x0]` with x0 = 0x4000000000000000 loads from
  sp. The model faulted; it now ignores the top byte of a data address, and reports a fault at
  the address the program gave, tag included (that is what `si_addr` carries).
* `fsqrt` of the least denormal: the model's integer square root had too few bits and lost the
  value; it now keeps 1,200.

No disagreement so far has been Rail's: every word Rail's assembler wrote is the word clang
writes for the same line.

## The gate fails when it should

`gate.sh --plant NAME` breaks the model in one place: `adds-carry` (the C flag wrong when the
first operand is odd), `asr-as-lsr` (SBFM run as UBFM), `fadd-rz` (every FP result rounded
toward zero), `ldp-swap` (a pair load fills its registers crossed). Each makes the gate fail:

```
$ gate.sh --plant adds-carry ...   (quick settings)
decode_check: 26 binaries, 447749 instruction words, 16960 with relocated fields, 0 disagreements
difftest: 111 forms, 18066 vectors run, 430 disagreements (seed 1, plant adds-carry)
funcs: 350 functions, 1750 runs, 108894 instructions on the model, 76 disagreements (seed 1, plant adds-carry)
FAIL arm64 model (plant adds-carry)
DISAGREE rail SUBS_imm_x f100001f (cmp x0, #0): nzcv native 1010 model 1000

$ gate.sh --plant asr-as-lsr ...   (quick settings)
decode_check: 26 binaries, 447749 instruction words, 16960 with relocated fields, 6467 disagreements
difftest: 111 forms, 18066 vectors run, 40 disagreements (seed 1, plant asr-as-lsr)
funcs: 350 functions, 1750 runs, 108900 instructions on the model, 383 disagreements (seed 1, plant asr-as-lsr)
FAIL arm64 model (plant asr-as-lsr)
DISAGREE self:22: asr x0, x0, #1: 9341fc00 model "lsr x0, x0, #1" objdump "asr x0, x0, #1"

$ gate.sh --plant fadd-rz ...   (quick settings)
decode_check: 26 binaries, 447749 instruction words, 16960 with relocated fields, 0 disagreements
difftest: 111 forms, 18066 vectors run, 389 disagreements (seed 1, plant fadd-rz)
funcs: 350 functions, 1750 runs, 108894 instructions on the model, 0 disagreements (seed 1, plant fadd-rz)
FAIL arm64 model (plant fadd-rz)
DISAGREE rail SCVTF_64_64 9e620041 (scvtf d1, x2): v1 native 0000000000000000c3be358d805c6802 model 0000000000000000c3be358d805c6801

$ gate.sh --plant ldp-swap ...   (quick settings)
decode_check: 26 binaries, 447749 instruction words, 16960 with relocated fields, 9385 disagreements
difftest: 111 forms, 18066 vectors run, 449 disagreements (seed 1, plant ldp-swap)
funcs: 350 functions, 1750 runs, 62956 instructions on the model, 1371 disagreements (seed 1, plant ldp-swap)
FAIL arm64 model (plant ldp-swap)
DISAGREE self:45: ldp x29, x30, [sp]: a9407bfd model "ldp x30, x29, [sp]" objdump "ldp x29, x30, [sp]"
```

Re-measured 2026-12-18 with the buffers at their fixed addresses: every plant runs the same
18,066 vectors as the clean run, so the disagreement counts compare like for like. The function
runs' instruction counts differ by plant because a planted model follows other paths through
the functions.

Each exits 1. `fadd-rz` leaves the function runs alone (no stand-alone function of the
self-compile rounds a float) and is caught by the per-word test. The decode check fails on its
own when the planted defect changes a decoded field (`asr-as-lsr`, `ldp-swap`), and its
Rail-against-clang leg fails on a binary with one bit flipped (`cset x0, le` made `cset x1,
le`: `DISAGREE fib:17: cset x0, le: rail 9a9fc7e1 clang 9a9fc7e0`, exit 1; the unflipped
binary: 0 disagreements).
