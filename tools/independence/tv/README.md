# Per-compile translation validation

The fixed point says the compiler reproduces itself; the ARM64 model (`../arm64/`) says what
each instruction word does. Neither says that the words Rail emitted for a function do what the
function's source means. This directory checks that, function by function, for one compiled
program at a time, with code that shares nothing with the compiler:

| File | What it is |
|---|---|
| `railsem.py` | what a Rail function means: a lexer, parser and evaluator for a subset of Rail, written from `docs/language-reference.md`, `grammar/rail.ebnf`, `docs/NUMERICS.md` (sentences 1 to 3) and `docs/builtins.md` (`not`, `bit_and`, `bit_or`, `bit_xor`, `shl`, `shr`). Written once over a domain, so the sampled and the symbolic check read one semantics |
| `machine.py` | a Rail binary loaded into the ARM64 model (`../arm64/model.py`, held to the CPU there): its segments at their addresses, a stack, a heap, and the one stub with a spec (`_rail_alloc`) |
| `symb.py` | the symbolic check: the function's words executed over terms (polynomials modulo 2^64 over atoms), the source evaluated over the same terms, compared for all inputs; loops by induction |
| `tv.py` | the driver: compile (or take) a binary, find each function, run both checks, report coverage |
| `plant.py` | a planted miscompile: one instruction of one function changed (or one branch sent elsewhere) in a copy of a binary |
| `gate.sh` | the fixture validated clean with every function sampled, then six planted miscompiles each refused by each check alone, and a fault planted in the checker reported as one |
| `fixture.rail` | one function per shape the checks know |
| `known/loop_wrap.rail` | the finding below, Rail's, fixed 2026-12-18 (suite t680 to t690) |

```bash
python3 tools/independence/tv/tv.py -v PROGRAM.rail          # compile with ./rail_native, validate
python3 tools/independence/tv/tv.py --binary P PROGRAM.rail  # a binary already built (P and P.s)
python3 tools/independence/tv/tv.py --suite --why            # every run_test program of the suite
bash tools/independence/tv/gate.sh                           # the gate, with its plants
```

`--no-symbolic` and `--no-sampled` run one method alone; `--samples N` (64), `--max-paths N`
(256). Each function has a budget: 30 s of CPU for its samples, 20 s for its symbolic check
(over it, the function is not proved; nothing is claimed).

## What is validated, and how

For a compiled program (its binary, and the `.s` the same compiler writes, which only says
where each function starts: Rail's Mach-O symbol table names `_main` alone), each top-level
function of the program and of every file it imports is taken in turn.

1. **Its meaning.** `railsem.py` parses it. It is *in the subset* when its parameters and result
   are ints or bools (or a result that is a tuple of them), its body uses only the constructs
   listed in `railsem.py`, every function it calls is in the subset, and **every use of it in
   the whole program** passes arguments `railsem.py` can show are ints or bools and never uses it
   as a value (Rail's types come from the whole program: a function called with a float is
   compiled for floats, so its words take raw doubles).
2. **Sampled.** The function's machine code runs on the ARM64 model from its entry with Rail's
   encoding of the arguments (an int v is the word 2v + 1, true is 3, false is 1), until its
   `ret`; the source runs on `railsem.py`. The result word is decoded by the representation table
   (an int must be odd; a bool must be 3 or 1; a tuple must point at `[3, n, fields...]`) and
   must equal the source's value, and x19 to x29 and sp must come back as they were given. The
   inputs: every edge value (0, +-1, the 32-bit and 63-bit limits, ...), every int literal of the
   function and of what it calls with its two neighbours, then random ones; 64 per function by
   default. The model's memory lives across the calls, so a memo table one call fills serves the
   next. Calls to the program's other functions and to the runtime run on the model too; only
   `_rail_alloc` is replaced by its spec.

   **Which inputs are compared, and which are skipped.** The source runs first, with a fuel of
   `--max-steps` (200,000) evaluation steps. An input is skipped, and counted, only when the
   source has no value for it: it ran out of fuel (`sum_to` of a large n), or it is outside
   what the documents define (a shift count outside 0..63), or when the function's 30 s budget
   is spent. **Whenever the source returns, the code must return the same value**: code that
   has not returned after `--max-steps` model steps plus 64 for each step the source took is a
   disagreement ("the code did not return within N model steps"), not a skip. The same holds
   for anything else the model stops on once the source has a value: a system call, a word the
   model does not decode, a fetch outside the program, a fault in code outside the functions
   under test (the runtime, `main`), the model heap spent. Each is a disagreement ("the code
   stops where the model cannot follow it (a system call)"), never a skipped input and never a
   function quietly left uncovered: a limit of the model fails the check closed and names
   itself. A function is *not covered* only for reasons on the source's side (`railsem.py`
   cannot run its body, or no input has a value). (Measured
   2026-12-18 over every sampled input of the fixture and of the self-compile on which the
   source took 50 steps or more: at most 3.5 model steps per source step, in `enc_and_imm`; 64
   leaves room for a runtime routine inside one step.) So a function is counted *sampled, agree*
   when every input the source gave a value for agreed, and at least one did. The report prints
   how many inputs were skipped and the fewest runs any agreeing function with parameters had
   (`-v` prints each function that skipped some); a function with no parameters has one input.
3. **Symbolic, for all inputs.** `symb.py` executes the same words over terms. A branch on a
   condition the path has not decided forks the path; every path is followed. The source is
   evaluated over the same terms and may only take branches the path decided. Each path's result
   term must equal the tagged source term, and the callee-saved registers must be restored. A
   function whose code has one backward branch (Rail's loop for a tail call to itself) is proved
   by induction: the loop head's state on first arrival is the invariant, every path from the
   loop head with fresh parameters must return the source's value or come back to the loop head
   in the invariant's state for the source's next call, and locations that do not come back the
   same are dropped until the invariant is inductive. A path whose terms differ, or whose
   callee-saved state differs, is searched for a concrete input on it; one found and confirmed by
   a concrete run of both sides is a *refutation*, none found leaves the function *not proved*.
   When no proof is reached at all (a loop the induction cannot carry, the path limit, the
   budget), 64 edge and random inputs are run concretely before the function is called *not
   proved*; one that shows a difference makes it *refuted*. A concrete run counts as different
   when the values differ, when the code faults, gives a word that is no value of the result's
   kind, does not return within the sampled method's budget while the source returns, stops
   where the model cannot follow it (as in 2), or does not restore x19 to x29 and sp. A proved function is then also run concretely at random
   inputs; a difference there means `symb.py` contradicted itself, and it is reported as an
   *internal error*, which fails the validation like a refutation.

A function **fails** validation when the sampled run disagrees, the symbolic check finds a
confirmed counterexample, or the symbolic check reports an internal error. `tv.py` exits 1 then.
Every *refuted* verdict, symbolic or not, rests on a concrete input run on both sides.

### What the symbolic verdicts mean

* **proved**: for every input the documents give a meaning to, the code returns the word that
  holds the source's value, with x19 to x29, d8 to d15 and sp restored. Shifts by a count that
  is not a constant are proved for counts 0 to 63 only (builtins.md defines no others) and the
  report says so.
* **proved if no overflow**: as above, provided each loop-carried value named in the report
  stays inside the 63-bit range; the code keeps it in 64 bits where the source has wrapped it.
  The finding below is this gap made visible.
* **not proved**: the terms could not show it either way (a form `symb.py` does not execute, a
  path count over the limit, a loop that needs arithmetic facts across its back edge, a memo
  table read in a callee), and 64 concrete inputs showed no difference. Nothing is claimed.
* **internal error**: `symb.py` proved the function, but a concrete run disagrees. Either the
  checker or the replay is wrong; it is not trusted, and the validation fails (`INTERNAL`).

## What is trusted

* **The documents.** The meaning is what `docs/language-reference.md`, `NUMERICS.md` and
  `builtins.md` say. Where they are silent `railsem.py` refuses rather than guesses (a shift count
  outside 0..63, a no-match fall-through, strings, floats).
* **The ARM64 model** (`../arm64/README.md`: tested against the CPU, not proved). `symb.py`
  decodes each word with the model's decoder and reads the fields as the Arm ARM lays them out;
  its own per-form semantics are a second reading, held to the model by the concrete replay of
  every proved function.
* **The location of each function**, from the `.s` the compiler wrote beside the binary
  (`../arm64/layout.py` checks that it lays out the binary's `__text` byte for byte). A wrong
  location makes a function disagree; it cannot make a wrong one agree.
* **The heap spec**: `_rail_alloc` returns a fresh, 8-aligned, writable block of the size asked
  for, and keeps x19 to x29 and sp. Its contents are not promised (the model's block is poison).
* **Memo tables.** Rail memoizes some one-parameter functions in a table `_memo.f`. The
  symbolic check reads an entry as "0 or the tagged f(index)" and proves each write keeps that
  invariant; that no other function of the program forms the table's address is checked; that
  runtime code which forms the same address (the collector's table end bound sits there in some
  programs) never writes it is trusted.
* **Python's integers** and the evaluator's host.

## What is sampled and what is proved, measured

Measured on 2026-12-18 on master cd15efd's seed (which is also the self-compile byte for
byte), Apple M4 Pro, before the `self_wrap` fix described below (after it, the fixture's row
reads 24 proved and 0 proved if no overflow):

| | functions | parsed | in the subset | sampled, agree | proved | proved if no overflow | not proved | disagree |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| the self-compile (`tools/compile.rail` and the 16 files it imports) | 2,175 | 2,175 | 114 | 114 | 111 | 0 | 3 | 0 |
| the suite's programs (292 `run_test` programs the compiler accepts) | 6,244 | 6,240 | 345 | 344 | 319 | 19 | 6 | 1 |
| `fixture.rail` | 25 | 25 | 25 | 25 | 22 | 2 | 1 | 0 |

So of the compiler's own functions the method reaches 5.2 % and proves 5.1 % for all inputs. Most
of those are the format's named constants (`lc_main`, `cs_magic_codedirectory`, ...); 24 take
parameters, and they are the ones that decide output bytes: the instruction encoders
(`enc_add_sh`, `enc_ldp_imm`, `enc_stp_preidx`, `enc_subs_imm`, `enc_tbnz_byte_off`, ...),
`rotl32`, `and32`, `pack_version`. That is 24 of the 2,029 functions with parameters (1.2 %).
The three not proved are `enc_and_imm`, `enc_orr_imm` and `enc_eor_imm`, whose callees loop
over the bits of a symbolic value: over the 20 s budget here (and over 4,096 paths when given
five minutes). Almost everything else in `compile.rail` works on strings, lists, tuples and
constructed values, which `railsem.py` does not give a meaning to yet; that is where the coverage
grows next (see Open).

Re-measured 2026-12-18 after the review's fixes (no return and lost callee-saved state are
differences, the concrete search before "not proved", internal errors fail): the same counts,
with 8,948 sampled runs on the suite where there were 8,945 (three inputs on which correct code
took more than 200,000 model steps had been skipped; the code budget now lets them finish).
Skipped inputs: on the self-compile 147, every one outside the documented domain (a shift
count, in `rotl32` and the three `enc_*_imm`), the fewest runs of an agreeing function with
parameters 13 (`rotl32`); on the suite 2,944 (2,310 outside the domain, 633 the source out of
fuel, 1 in `h`, which disagrees; none for the 30 s budget), the fewest 10 (`rotl32` of the
ChaCha20 programs: 54 of its 64 inputs shift by a count outside 0..63).

Re-measured once more after the fix for code the model cannot follow (2026-12-18, on an Apple M4 Pro
under load): the self-compile's counts are the same to the run (114 agree, 1,668
runs, 147 skipped, 111 proved, 3 not proved), and so are the suite's sampled counts (344 of 345,
8,948 runs, 2,944 skipped, the one disagreement `h`). The suite's symbolic counts were 319
proved, 15 proved if no overflow, 1 refuted and 10 not proved: the four self-loops of
`suite_209_selfloop_big_constants` (`f`, `g`, `h`, `k`) went over the 20 s budget. Run alone
afterwards, that program gives `f`, `h` and `k` proved if no overflow and `g` over the budget,
with this tree and with the tree before the fix alike (81 s each). The budget is CPU time, so a
verdict at its edge moves with the machine's load; over the budget is *not proved*, which claims
nothing and does not change whether the run passes.

The suite's counts are per program (a stdlib function a program imports counts in that
program); the first run took 267 s of validation (plus the compiles). Its one disagreement is the
finding below, in t282's `h a b = if b > 100 then a else h b (a + b)` at `h -1 -1`. The six not
proved: three over the path limit, one over the 20 s budget, and the two loop shapes the
induction cannot yet carry (a bottom-tested loop, and one whose code returns where the source
makes one more call).

```
$ python3 tools/independence/tv/tv.py --suite --why
DISAGREE h -1 -1: the source gives -2880067194370816120, the code gives 1683258232108429379
REFUTED h: h -3839130220738412702 -3: the source gives -3839130220738412708, the code gives 1545111595377950395 (outside the side condition: x20 = q0 + q1)
292 programs (2 refused by the compiler, not counted): 6244 functions, 6240 parsed, 345 in the subset, 345 with code, 344 sampled and agree (8948 runs), 1 disagree
292 programs (2 refused by the compiler, not counted): sampled: 2944 inputs skipped (the source has no value for them, or the budget), fewest runs for one agreeing function with parameters 10 (rotl32 in suite_138_chacha20_block.rail)
292 programs (2 refused by the compiler, not counted): symbolic: 319 proved for all inputs, 19 proved if no loop value overflows, 1 refuted, 6 not proved, 0 internal errors
FAIL translation validation: 1 disagreement(s)
$ python3 tools/independence/tv/tv.py --why -v --binary $S/gen1 tools/compile.rail   # gen1: the self-compile, cmp-equal to rail_native
compile.rail: 2175 functions, 2175 parsed, 114 in the subset, 114 with code, 114 sampled and agree (1668 runs), 0 disagree
compile.rail: sampled: 147 inputs skipped (the source has no value for them, or the budget), fewest runs for one agreeing function with parameters 13 (rotl32)
compile.rail: symbolic: 111 proved for all inputs, 0 proved if no loop value overflows, 0 refuted, 3 not proved, 0 internal errors
PASS translation validation: 0 disagreement(s)
```

## A finding: a loop kept a wrapped value in 64 bits (Rail's, fixed 2026-12-18)

`known/loop_wrap.rail`:

```rail
g x = if x > 100 then x else g (x + 4611686018427387903)
```

`NUMERICS.md` sentence 1 says `+` wraps modulo 2^63. A tail call to the function itself is
compiled as a loop over untagged registers, and the new value of x stays in 64 bits:
`g 50` adds 2^62 - 1 to 50, which the source wraps to -2^62 + 49 (so the loop goes on, 51 steps,
to 4611686018427387903) while the code's register holds 2^62 + 49, which is > 100, so it returns,
and the tag cuts it to -4611686018427387855. The program prints that. The validator:

```
DISAGREE g 1: the source gives 4611686018427387902, the code gives -4611686018427387904
REFUTED g: g 12: the source gives 4611686018427387903, the code -4611686018427387893
  (outside the side condition: x19 = q0 + 4611686018427387903; x8 = q0 + 4611686018427387903)
```

Every self-loop has the gap (before the fix the symbolic check proved `sum_to` and `gcd` of the
fixture only "if no overflow"), but a loop whose counter never nears 2^62 cannot show it. The fix is one
`sbfx xN, xN, #0, #63` (sign-extend the low 63 bits) after each loop-carried integer update in
the self-loop code (the self-loop section of `tools/compile.rail`); the symbolic check reads
that instruction as S(.), so after the fix these loops would be *proved*.

The fix landed on 2026-12-18 (`self_wrap` in `tools/compile.rail`, suite t680 to t690). Measured
2026-12-19 on the seed that carries it: `g 50` prints 4611686018427387903 (master `cd15efd`'s seed
still prints -4611686018427387855); the fixture's symbolic line went from 22 proved and 2 proved
if no overflow to 24 proved and 0 (`sum_to` and `gcd` are the two); `tv.py` on this file samples
64 inputs and all agree. Its symbolic result for `g` itself is still *proved if no overflow*,
with the side condition on the temp the add is computed in before the `sbfx` (`x8 = q0 +
4611686018427387903`): the code is right there and the checker does not yet carry it. That is
the checker's next step, not the compiler's.

## The gate fails when it should

Recorded on 2026-12-18 on master cd15efd's seed, before the `self_wrap` fix: on a later seed
the two PROVED IF NO OVERFLOW lines are gone, the fixture's symbolic line reads 24 proved and
0 proved if no overflow, and the planted addresses move with the code.

```
$ bash tools/independence/tv/gate.sh
SYMBOLIC NOT PROVED count_down: the source calls itself again where the code returns
PROVED IF NO OVERFLOW gcd: 1 paths; side condition: x20 = -1*sdiv(q0, q1)*q1 + q0 stay in 63 bits
PROVED IF NO OVERFLOW sum_to: 1 paths; side condition: x19 = q0 + -1 and x20 = q0 + q1 stay in 63 bits
fixture.rail: 25 functions, 25 parsed, 25 in the subset, 25 with code, 25 sampled and agree (1501 runs), 0 disagree
fixture.rail: sampled: 99 inputs skipped (the source has no value for them, or the budget), fewest runs for one agreeing function with parameters 18 (shifts)
fixture.rail: symbolic: 22 proved for all inputs, 2 proved if no loop value overflows, 0 refuted, 1 not proved, 0 internal errors
PASS translation validation: 0 disagreement(s)
fixture coverage: all 25 functions sampled and agree
planted at 1000004e4 in add2: 8b000020 (add x0, x1, x0) -> cb000020 (sub x0, x1, x0)
DISAGREE add2 0 0: the source gives 0, the code gives -1
plant add-sub refused (--no-symbolic, rc=1)
REFUTED add2: add2 -1 0: the source gives -1, the code gives -2 (the source gives 2*a0 + 2*a1 + 1, the code 2*a0 + -2*a1 + -1)
plant add-sub refused (--no-sampled, rc=1)
planted at 100000a08 in classify: d2800ca0 (mov x0, #101) -> d2800ce0 (mov x0, #103)
DISAGREE classify 51: the source gives 51, the code gives -51
plant guard-off-by-one refused (--no-symbolic, rc=1)
REFUTED classify: classify 51: the source gives 51, the code gives -51 (the source tests 50 < a0, which the code did not)
plant guard-off-by-one refused (--no-sampled, rc=1)
planted at 100000d30 in sum_to: d1000673 (sub x19, x19, #1) -> 91000673 (add x19, x19, #1)
DISAGREE sum_to 1 1: the source gives 2, the code did not return within 201024 model steps (the source returned in 16 steps)
plant loop-no-exit refused (--no-symbolic, rc=1)
REFUTED sum_to: sum_to 100 -458163051292136560: the source gives -458163051292131510, the code did not return within 270720 model steps (the source returned in 1105 steps) (no proof: the source tests q0 == 0, which the code did not)
plant loop-no-exit refused (--no-sampled, rc=1)
planted at 100000d3c in sum_to: f9400bb3 (ldr x19, [x29, #16]) -> f9400fb3 (ldr x19, [x29, #24])
DISAGREE sum_to 0 0: the source gives 0, the code gives 0 but does not restore callee-saved state (x19)
plant saved-slot refused (--no-symbolic, rc=1)
REFUTED sum_to: sum_to 100 -458163051292136560: the source gives -458163051292131510, the code gives -458163051292131510 but does not restore callee-saved state (x19) (no proof: x19 not restored at return: x20)
plant saved-slot refused (--no-sampled, rc=1)
planted at 100000a8c in twice: 17fffe8b (b 0x1000004b8) -> 140000e5 (b 0x100000e20)
DISAGREE twice 0: the source gives 0, the code stops where the model cannot follow it (a system call), where the source returns
plant wrong-target refused (--no-symbolic, rc=1)
REFUTED twice: twice -2305843009213693952: the source gives -4611686018427387904, the code stops where the model cannot follow it (a system call), where the source returns (no proof: the form SVC (svc #0x80))
plant wrong-target refused (--no-sampled, rc=1)
planted at 1000004fc in add2: d65f03c0 (ret) -> 00000000 (a word the model does not decode)
DISAGREE add2 0 0: the source gives 0, the code stops where the model cannot follow it (an instruction the model does not decode at 1000004fc), where the source returns
plant ret-undefined refused (--no-symbolic, rc=1)
REFUTED add2: add2 -2305843009213693952 -1185679675912428359: the source gives -3491522685126122311, the code stops where the model cannot follow it (an instruction the model does not decode at 1000004fc), where the source returns (no proof: an undecodable word at 1000004fc)
plant ret-undefined refused (--no-sampled, rc=1)
INTERNAL rem: proved, but rem [1, -673275091883936126] gives -673275091883936125 from the source and the code gives 1
plant checker-rem failed closed (--no-sampled, rc=1)
unplanted checker passes rem (rc=0)
PASS tv gate
$ echo $?
0
```

Each plant is refused by each check alone: the sampled run finds the input (`add2 0 0`,
`classify 51`, the latter from the literal 50 and its neighbours, `sum_to 1 1` where the
source returns and the code never does, `sum_to 0 0` where x19 comes back wrong, `twice 0`
whose tail call now reaches `main` and its system call, `add2 0 0` whose `ret` is a word no
decoder reads), and the
symbolic check finds the path whose terms differ and confirms an input on it, or, where it
reaches no proof (the planted loop, the planted restore inside a loop), confirms one of its
64 concrete inputs. The checker plant changes railsem.py's concrete `%` in a copy of this
directory: the symbolic proof of `rem` still holds (it reads `%` over terms), the concrete
replay does not bear it out, and the check fails closed with `INTERNAL`. The unplanted fixture
and the unplanted copy pass.

The gate fails when each of the validator's fixes of 2026-12-18 is taken back, in a copy of this directory
(2026-12-18):

* the code that never returns skipped again (`code_value` re-raising "ran past"): `FAIL: plant
  loop-no-exit was not refused (--no-symbolic, rc=0)` and the same for `--no-sampled`;
* the internal error made "not proved" again: `FAIL: a fault of the checker was not reported
  (--no-sampled, rc=1)` (the concrete search then still refutes `rem`, but the checker's own
  fault is no longer named);
* no concrete search when no proof is reached (`w = None`): `FAIL: plant loop-no-exit was not
  refused (--no-sampled, rc=0)` and `FAIL: plant saved-slot was not refused (--no-sampled,
  rc=0)`.

A later review found the validator still open on the other ways the model can stop: code that
made a system call, executed a word the model does not decode, or faulted outside the
functions under test moved the function from *sampled, agree* to *not covered* (sampled), or
was passed over in the concrete search (symbolic), and the run passed. Twice's tail call sent
to `main` gave `24 sampled and agree`, `PASS`, rc 0. Each such stop is now a disagreement, the
gate plants both (`wrong-target`, `ret-undefined`), and it requires the clean fixture's report
to show every function parsed, in the subset, located and sampled. Taken back in a copy
(2026-12-18):

* `tv.py` and `symb.py` as they were (the stop raised as not covered, the concrete search
  skipping it): `FAIL: plant wrong-target was not refused (--no-symbolic, rc=0)`, the same for
  `--no-sampled`, and the same two for `ret-undefined`;
* one fixture function not counted as agreeing (`twice` dropped from the count in a copy of
  `tv.py`): `FAIL: fixture coverage is not whole (functions, parsed, subset, with code, agree,
  disagree: 25 25 25 25 24 0)`.

## Open

* Strings, lists, constructed values and floats in `railsem.py` (with `_rail_cons`,
  `_rail_nil` and the float box given specs like `_rail_alloc`'s): most of `compile.rail` needs
  them.
* Arithmetic facts across a loop's back edge (a bottom-tested loop, `count_down` in the fixture,
  needs `1 < q` to give `0 < q - 1`), and range facts (`a % b` of in-range values is in range,
  which would prove `gcd` outright).
* Symbols in the binary: Rail's Mach-O names `_main` only, so the `.s` locates the functions.
* A function whose source runs out of fuel on an input is not compared there (counted as
  skipped). A source evaluator with more fuel, or a proof of termination, would close that.
* Inputs skipped for the 30 s budget are counted but not compared (none in the counts above):
  a miscompile that slows a function down enough could push its wrong inputs past the budget,
  where only the symbolic check sees them.
