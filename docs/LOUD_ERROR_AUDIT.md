# The loud error: site audit

A record of the third review of the change "an `error` nobody handles stops the program"
(branch commits d7696b5, 45b0b35, 5464a5b and the one that adds this file; base cd15efd), run
2026-12-19 and 2026-12-20 on a Mac mini (M4 Pro). The question it answers: for every place the change
touched and every claim it makes, which test fails when that place is put back or the claim is
made false?

The answer: 195 switches, and each one fails at least one test. The suite was 530/530.

A fourth review, the same day, found two defects with probes of its own (a local named like a
function that inspects; an error one thread kept and another looked at). Their fixes changed
the sites of this audit's exit-check table, so that table is replaced by the section "The
fourth review" below: 32 plants, each a literal edit built into a compiler of its own. 31 fail
a test; one changes a cost and no answer, and is said so there. The suite is 532/532.

## Method

**The switchboard.** A scratch copy of the tree in which every site of the change is rewritten
to revert when a named switch is on. A switch is read from a file at each use, so one build of
the compiler serves every switch, and with no switch on the compiler behaves as the tree's own
(checked: the 41 results below all pass). A site in the runtime is a text replacement in the
assembly the switchboard compiler emits. The switchboard also has a command that runs the
loud-error tests through the suite's own drivers (`run_test`, `driver_expect_exit`,
`driver_loud`, `driver_loud_each`): t90, t145 to t148, t306 to t308, t394 and t700 to t724
(t719 in seven parts), 41 results. For each switch: that switch on alone, the 41 run, the
failures recorded. One program built by the switchboard ran at a time; the switchboard itself
was built through the machine's one build slot. The table below is one sweep of all 195
switches on the switchboard of the tree as committed.

The generator rewrites exact source lines, so it is stale at the next edit to those lines. It
is not in the tree; this file is the record of its run.

**Checks on the method.**

- The finding that blocked the second review, as a literal edit: the line `| NMatch s arms ->
  ec_forwards_arms arms x` deleted from `ec_forwards` in a scratch copy, the compiler built and
  the whole suite run with it: `529/530 tests passed`, exit 1, the one failure t714, which
  prints through `guard` and stops where `match forward: may zero` is wanted. The reviewer's
  own program goes from `fwd: neg`, exit 0, to `rail: unhandled error: neg`, exit 1. The switch
  for that line, `F-MATCH`, fails t714 too.
- `T-POP-C` (no pop on `_rail_try`'s caught path) sends three test programs into a loop that
  allocates about 2 GB a minute, so it was run on five tests (t307, t308, t702, t704, t709)
  and fails three of them. Before the suite's drivers had alarms (below) that run did not end.
- The shared handler that t710 was written for (`TS-LIVE`: every thread takes the main
  thread's state) fails t710 and t719a in 5 runs of 5. t710 needs two workers to meet; t719a
  does not.

**What the sweeps found, in order.** On the tree the interrupted session of 2026-12-18 left
(t714 to t719 written, 525 tests, with this round's first two cuts made), 159 of 180 switches
were run before a planted program ran away, and 35 of them failed no test. 32 of the 35 are
pinned now and 3 were code no test could fail on, taken out. A second sweep of 185 found two
more of that kind (a shortcut in `ec_passes` and an early way out of `_rail_err_merge`), taken
out too. The third (184 switches), the fourth (188) and the last (195) found none; the
switches added between them belong to the three fixes below.

## What the audit changed

**Fixed: three ways the program stopped, or went on, where it should not.** None was seen by
the two earlier reviews; each turned up while a clause was being read for the table.

- *A function of no parameters named alone is a call*, and a name alone was never wrapped:
  `boom = error "b"` then `let r = boom` followed by `is_error r` stopped the program (exit 1)
  where cd15efd printed `caught`. `er_var_may`, t716.
- *`_` is a binding like any other.* `let _ = E` followed by `is_error _` was skipped by two
  tests for that name, and the program stopped where cd15efd printed the value. t714.
- *A name bound again is another name.* `let r = may 0`, then `let r = 5`, then `is_error r`:
  the inspection is of the second `r`, but the first was taken for inspected too and
  captured, so the program went on past an error nobody looked at and only main's return said
  so, which is what the change exists to end. The same through a let of a tuple, a lambda's
  parameter and a pattern variable. `ec_inspects` and `ec_forwards` stop at a rebinding now.
  t724, seven runs.

**Taken out, because no test could fail on it.**

- A lambda's body counting as a raise where the lambda is written (a closure runs only through
  a call of a local, of an expression or of a closure builtin, each counted where it is written).
- `spawn`, `spawn_thread`, `join_thread`, `fiber_init` and `fiber_yield` in
  `er_closure_builtins`: none runs a closure in the caller.
- `p > 0` in `err_loc_app`: every expression the parser enters carries a position.
- A let's own name as a local inside its value (`er_may`, `NLet` and `NLetTup`).
- Two `".expr"` tests (`ec_passes`, `ec_app`) that the code after them already answered, and
  `ec_passes`'s test for an empty list (no output, no byte of the seed and no time changed
  without it: the seed built without it is the seed).
- The clearing of a new thread record's error state (`_malloc` returns zero pages and `_free`
  gives nothing back; the dependency is written at both ends, `runtime/arm64/thread.s` and
  `runtime/arm64/syscall.s`), and the early way out of `_rail_err_merge` for a count of zero.

**The suite cannot be held by a test program.** With `T-POP-C` on, t307's program never ended
and the run sat at 100% of a core until an outer alarm killed the runner, leaving the program
behind. `run_test` now runs its program under a 60-second alarm, `driver_expect_exit` runs
`rail_native run` and the program it starts as one process group killed whole after 60
seconds, and `driver_loud` gives the compile 20 seconds (`S-DEDUP` and `I-LET-SELF` each make
a compile that does not end; they fail their test instead of holding the suite).

**Linux ARM64.** `tools/test/linux_arm64/loud_error.rail` is new (an inspected error, a kept one
with its place, 4.4 MB from one `shell` call), and `tools/test/linux_arm64_check.sh` builds each
ELF at a path of its own with `--out-prefix` (it copied the shared `/tmp/rail_linux`).

## The switches

"Tests that fail" lists every one of the 41 that failed with that switch on alone. t719 stands
for its parts where one is named.

### err_loc: where an `error` is written (tools/compile.rail)

The walk does not go into this part (the positions are stripped there instead), so an `error` written in it gets no place.

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `L-AT` | the position a part carries is not taken (every place reads 0:0) | t700, t701, t703, t704, t709, t711, t719a, t719b, t719c, t719d, t719e, t719f, t720, t724 |
| `L-SRC` | the file an imported function came from is not taken (the program's own is named) | t701 |
| `L-APP-F` | a call, the function side (every argument but the last) | t720 |
| `L-APP-A` | a call, its last argument | t704, t720 |
| `L-OP-L` | an operator, left | t720 |
| `L-OP-R` | an operator, right | t720 |
| `L-LAM` | a lambda body | t704 |
| `L-LIST` | a list | t720 |
| `L-TUP` | a tuple | t720 |
| `L-LET-V` | a let, its value | t700, t704, t709, t719c, t719e |
| `L-LET-B` | a let, its body | t700, t704, t709, t719c, t720 |
| `L-LETTUP-V` | a let of a tuple, its value | t720 |
| `L-LETTUP-B` | a let of a tuple, its body | t720 |
| `L-IF-C` | an if, the condition | t720 |
| `L-IF-T` | an if, the then branch | t701, t703, t711, t719a, t719b, t719d, t719f, t724 |
| `L-IF-E` | an if, the else branch | t720 |
| `L-MATCH-S` | a match, the scrutinee | t720 |
| `L-ARMS` | a match, its arms | t720 |
| `L-FMT` | line and column the other way round | t700, t701, t703, t704, t709, t711, t719a, t719b, t719c, t719d, t719e, t719f, t720, t724 |
| `L-ARM-B` | an arm, its body | t720 |
| `L-GUARD` | an arm, its guard | t720 |

### Code generation (tools/compile.rail, cg_bi3 and push_captured)

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `G-ERR-X1` | `error` the compiler wrote: x1 is not cleared before _rail_raise | t705 |
| `G-AT` | `error.at`: the place is dropped (x1 = 0) | t700, t701, t703, t704, t709, t711, t719a, t719b, t719c, t719d, t719e, t719f, t720, t724 |
| `G-CAP-ALLOC` | `err.capture`: one more 40-byte allocation a capture | t722 |
| `G-CAP-X1` | `err.capture`: x1 is not cleared before _rail_try | t146, t147, t148, t708, t710, t711, t713, t715, t717, t719b, t719g |
| `G-PUSH` | push_captured: a self-loop's register parameter is captured raw, as before | t708, t722 |

### The drivers (tools/compile.rail)

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `D-FILE` | compile_program_with_file strips the positions without keeping one (at_strip_decls) | t700, t701, t703, t704, t709, t711, t719a, t719b, t719c, t719d, t719f, t720, t724 |
| `D-INPUT` | compile_program (the in-process compile) the same | t719e |
| `D-CAP` | compile_checked does not run err_capture_decls | t90, t146, t147, t148, t307, t308, t702, t703, t708, t710, t711, t712, t713, t714, t715, t716, t717, t719b, t719d, t719g, t722 |

### The x86-64 driver

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `X86-LOC` | compile_x86 runs err_loc_decls too | t721 |

### ec_params: which parameters a function inspects

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `P-FIX` | one pass instead of the fixpoint | t702 |
| `P-IDX` | every parameter numbered 0 | t714 |

### ec_inspects: is this name inspected in this expression

This clause answers false.

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `I-APP-PROBE` | the probe itself (`is_error x`, `err_msg x`) | t90, t146, t147, t148, t307, t308, t702, t703, t710, t711, t712, t713, t714, t715, t716, t717, t719b, t719d, t719g |
| `I-APP-PASS` | x passed to a parameter that is inspected | t702, t714 |
| `I-APP-F` | a call, the function side (every argument but the last) | t714 |
| `I-APP-A` | a call, its last argument | t146, t147, t148, t307, t308, t702, t703, t710, t712, t713, t714, t715, t716, t717, t719b, t719g |
| `I-OP-L` | an operator, left | t714 |
| `I-OP-R` | an operator, right | t714 |
| `I-LAM` | a lambda body | t714 |
| `I-LIST` | a list | t714 |
| `I-TUP` | a tuple | t714 |
| `I-LET-V` | a let, its value | t90, t146, t147, t148, t307, t308, t702, t703, t712, t713, t714, t715, t716, t717, t719b, t719g |
| `I-LET-SELF` | a let that binds the name again does not end the walk for it (2^n steps for n of them) | t714, t724 |
| `I-LET-B` | a let, its body | t307, t714 |
| `I-LET-US` | `let _ = x` is not followed, as before 2026-12-20 | t714 |
| `I-LET-FWD` | `let y = x` followed by an inspection of y | t702, t713, t714 |
| `I-LETTUP-V` | a let of a tuple, its value | t714 |
| `I-LETTUP-B` | a let of a tuple, its body | t714 |
| `I-IF-C` | an if, the condition | t146, t147, t148, t307, t702, t703, t710, t711, t714, t715, t716, t717, t719b, t719g |
| `I-IF-T` | an if, the then branch | t703, t711, t719b |
| `I-IF-E` | an if, the else branch | t714 |
| `I-MATCH-S` | a match, the scrutinee | t714 |
| `I-ARMS` | a match, its arms | t714 |
| `I-ARM-B` | an arm, its body | t714 |
| `I-GUARD` | an arm, its guard | t714 |
| `I-PASS-IDX` | ec_passes_args: every argument numbered 0 | t714 |

### A name bound again is another name (ec_inspects, ec_forwards)

The rebinding does not end the walk for the name, as before 2026-12-20.

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `RB-LAM` | a lambda's parameter | t724 |
| `RB-LETTUP` | a let of a tuple | t724 |
| `RB-ARM` | an arm's pattern variables (its body and its guard) | t724 |
| `RB-FWD` | a pattern variable an arm yields | t724 |

### ec_forwards: a name that reaches the probe through an if or a match

This branch is not looked into.

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `F-IF-T` | the then branch | t713, t714 |
| `F-IF-E` | the else branch | t714 |
| `F-MATCH` | a match's arms (the blocking finding of the second verifier round) | t714 |

### Where a forward counts

Only the bare name counts here, not an if or a match that yields it.

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `U-LET` | in `let y = ...` | t713, t714 |
| `U-PROBE` | in the probe's argument | t714 |
| `U-PASS` | in an argument to an inspected parameter | t714 |

### The probes

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `PR-ISERR` | `is_error` is not a probe | t90, t146, t147, t148, t307, t702, t703, t708, t710, t711, t714, t715, t716, t717, t719b, t719g, t722 |
| `PR-ERRMSG` | `err_msg` is not a probe | t308, t714 |

### ec: where a capture is written

The rewrite does not go into this part, so an inspection written in it gets no capture.

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `E-LET-WRAP` | an inspected `let` is not wrapped | t90, t146, t147, t148, t307, t308, t702, t703, t710, t711, t712, t713, t714, t715, t716, t717, t719b, t719g |
| `E-LET-VW` | the value of an inspected let is wrapped without being rewritten inside | t715, t718 |
| `E-LET-BW` | the body after an inspected let is not rewritten | t308, t702, t712, t713, t714, t715, t716, t717 |
| `E-LET-V` | a let, its value | t702, t714, t715, t717, t719d |
| `E-LET-B` | a let, its body | t146, t147, t148, t308, t702, t712, t713, t714, t715, t716, t717, t719b, t719d, t719g |
| `E-LET-US` | `let _ = E` is never wrapped, as before 2026-12-20 | t714 |
| `E-OP-L` | an operator, left | t715, t717 |
| `E-OP-R` | an operator, right | t715, t717 |
| `E-LAM` | a lambda body | t702, t715, t717 |
| `E-LIST` | a list | t715, t717 |
| `E-TUP` | a tuple | t715, t717 |
| `E-LETTUP-V` | a let of a tuple, its value | t715, t717 |
| `E-LETTUP-B` | a let of a tuple, its body | t714, t715, t717 |
| `E-IF-C` | an if, the condition | t702, t708, t714, t715, t717, t718, t722 |
| `E-IF-T` | an if, the then branch | t715, t717 |
| `E-IF-E` | an if, the else branch | t708, t710, t715, t717, t722 |
| `E-MATCH-S` | a match, the scrutinee | t715, t717 |
| `E-ARMS` | a match, its arms | t715, t717 |
| `E-ARM-B` | an arm, its body | t715, t717 |
| `E-GUARD` | an arm, its guard | t715, t717 |
| `E-PROBE-LEN` | a probe is rewritten whatever its argument count (the extra ones are lost) | t723 |
| `E-PROBE` | `is_error E` written directly is not wrapped | t702, t708, t714, t715, t718, t722 |
| `E-PROBE-REC` | a probe's argument is wrapped without being rewritten inside | t715 |
| `E-PARAM` | an argument to an inspected parameter is not wrapped | t702, t714, t719d |
| `E-PLAIN-F` | an ordinary call, the function side | t702, t717 |
| `E-PLAIN-A` | an ordinary call, its last argument | t702, t708, t714, t715, t717, t719d, t722 |
| `E-REBUILD-REC` | the arguments of a call with an inspected parameter are not rewritten inside | t714 |
| `E-REBUILD-IDX` | every argument taken for parameter 0 | t714 |
| `E-WRAP-MAY` | everything inspected is wrapped, raising or not | t708, t714, t718 |

### er_known: what cannot raise

These names are not entered.

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `K-FN` | functions | t708, t716, t718 |
| `K-FOREIGN` | foreign functions | t718 |
| `K-CTOR` | constructors | t718 |

### er_raisers: the walk and the worklist

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `S-PARAMS` | a function's parameters are not its locals | t717 |
| `S-MARK` | a function with a reason of its own is not marked | t146, t147, t148, t308, t702, t703, t708, t710, t711, t713, t714, t715, t716, t717, t719b, t719d, t719g, t722 |
| `S-LINK` | callers are not linked to their callees | t713, t716 |
| `S-DEDUP` | a raiser already marked goes on the worklist again (no end on a call cycle) | t713 |
| `S-SPREAD` | the worklist is not run | t713, t716 |
| `S-FILTER` | every link in a raiser's hash bucket is taken for its own (a caller of another function there is marked) | t718 |
| `S-CHAIN` | a caller marked from the worklist is not put on it | t713 |

### er_head_may: can a call with this head raise

This clause is skipped.

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `H-ERROR` | `error` | t146, t147, t148 |
| `H-LOCAL` | a local | t713, t717 |
| `H-R` | a function known to raise | t146, t147, t148, t308, t702, t703, t708, t710, t711, t713, t714, t715, t716, t717, t719b, t719d, t719g, t722 |
| `H-G` | a function, foreign function or constructor (falls through to "can raise") | t708, t718 |
| `H-BUILTIN` | a builtin (falls through to "can raise") | t708, t718 |
| `H-EXPR` | a call through an expression cannot raise | t716 |
| `H-CB-map` | `map` taken out of er_closure_builtins | t712 |
| `H-CB-filter` | `filter` taken out | t712 |
| `H-CB-fold` | `fold` taken out | t712 |
| `H-CB-try` | `try` taken out | t716 |
| `H-CB-fiber_await` | `fiber_await` taken out | t716 |

### er_var_may: a function of no parameters named alone

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `V-KEY` | functions of no parameters are not entered as such | t716 |
| `V-R` | one known to raise is not taken for one (at a capture) | t716 |
| `V-NOTE` | the function that names one is not linked to it as a caller | t716 |

### er_may: can this expression raise

This part is not looked into.

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `M-VAR` | a name alone never raises, as before 2026-12-19 | t716 |
| `M-OP-X` | an operator, left | t716, t717 |
| `M-OP-Y` | an operator, right | t716 |
| `M-LIST` | a list | t716 |
| `M-TUP` | a tuple | t716 |
| `M-LET-V` | a let, its value | t713, t716 |
| `M-LET-BIND` | a let's name is not a local in its body | t717 |
| `M-LET-B` | a let, its body | t146, t147, t148, t716, t717, t719g |
| `M-LETTUP-V` | a let of a tuple, its value | t716 |
| `M-LETTUP-BIND` | the names of a let of a tuple are not locals in its body | t717 |
| `M-LETTUP-B` | a let of a tuple, its body | t716, t717 |
| `M-IF-C` | an if, the condition | t716 |
| `M-IF-T` | an if, the then branch | t308, t702, t703, t708, t710, t711, t713, t714, t715, t716, t719b, t719d, t719g, t722 |
| `M-IF-E` | an if, the else branch | t716 |
| `M-MATCH-S` | a match, the scrutinee | t716 |
| `M-ARMS` | a match, its arms | t716, t717 |
| `M-CAPTURE` | a capture counts as something that can raise | t718 |
| `M-ARGS` | a call, its arguments | t716 |
| `M-ARM-BIND` | an arm's pattern variables are not locals in its body | t717 |
| `M-ARM-B` | an arm, its body | t716, t717 |
| `M-ARM-BIND-G` | nor in its guard | t717 |
| `M-GUARD` | an arm, its guard | t716, t717 |

### er_binders: every name the function binds (for a local named like a function)

The walk does not go into this part.

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `B-ALL` | no binders at all | t713, t717 |
| `B-PARAMS` | the parameters are left out | t713 |
| `B-APP-F` | a call, the function side (every argument but the last) | t717 |
| `B-APP-A` | a call, its last argument | t717 |
| `B-OP-X` | an operator, left | t717 |
| `B-OP-Y` | an operator, right | t717 |
| `B-LAM-B` | a lambda body | t717 |
| `B-LAM-BIND` | a lambda's parameter is not a binder | t717 |
| `B-LIST` | a list | t717 |
| `B-TUP` | a tuple | t717 |
| `B-LET-V` | a let, its value | t717 |
| `B-LET-B` | a let, its body | t717 |
| `B-LET-BIND` | a let's name is not | t717 |
| `B-LETTUP-V` | a let of a tuple, its value | t717 |
| `B-LETTUP-B` | a let of a tuple, its body | t717 |
| `B-LETTUP-BIND` | the names of a let of a tuple are not | t717 |
| `B-IF-C` | an if, the condition | t717 |
| `B-IF-T` | an if, the then branch | t717 |
| `B-IF-E` | an if, the else branch | t717 |
| `B-MATCH-S` | a match, the scrutinee | t717 |
| `B-ARMS` | a match, its arms | t717 |
| `B-ARM-B` | an arm, its body | t717 |
| `B-GUARD` | an arm, its guard | t717 |
| `B-ARM-BIND` | an arm's pattern variables are not | t717 |

### The in-process linker (tools/v5/link_lib.rail)

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `LK-SIZE` | the size pass reads `.space N` as 0 bytes again (alone: the passes disagree and every link ends in `rail: array index out of bounds`, so the suite stops at its first test, rc 1) | the suite itself: rc 1 |
| `LK-EMIT` | the emit pass has no case for `.space` again (alone: the data after it lands 256 bytes early) | t145, t146, t147, t148, t306, t307, t308, t700, t701, t702, t703, t704, t705, t706, t707, t708, t709, t710, t711, t712, t713, t714, t715, t716, t717, t718, t719a, t719b, t719c, t719d, t719e, t719f, t719g, t720, t722, t724 |
| `LK-SIZE` + `LK-EMIT` | both, which is the linker as it was | t146, t147, t148, t308, t702, t712, t713, t716 |

### _rail_try and _rail_tstate (runtime/arm64/effects.s)

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `T-POP-C` | no pop on the caught path (run on five tests only: the planted programs loop and allocate, 2 GB in a minute) | t307, t704, t709 |
| `T-STACK` | the handler block is malloc'd again | t707, t710 |
| `T-POP` | no pop when the body returns | t709 |
| `T-CAPTURE` | a capture's missing handler is called like any other | t90, t146, t147, t148, t307, t308, t702, t703, t708, t710, t711, t712, t713, t714, t715, t716, t717, t719b, t719d, t719g |
| `TS-LIVE` | the main thread's state for every thread | t710, t719a |
| `TS-FALLBACK` | no fallback to main's state when the key reads 0 | t719g |
| `TH-KEY` | the pthread key is never made | t710, t711, t719a, t719b, t719g |
| `TH-KEY-ONCE` | the key is made again at every spawn | t719g |
| `TH-SIZE` | the thread record is 40 bytes again | t710, t719g |
| `TH-SET` | the trampoline does not set the key | t710, t719a |

### _rail_raise, _rail_err_value, _rail_err_note, _rail_err_seen

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `RA-PLACE` | the place is not stored at the raise | t700, t701, t703, t704, t709, t711, t719a, t719b, t719c, t719d, t719e, t719f, t720, t724 |
| `RA-STOP` | no handler: an error value is returned and the program goes on, as before | t700, t701, t704, t705, t709, t719a, t719d, t719f, t720, t724 |
| `EV-COUNT` | a kept error is not counted | t703, t711, t719b |
| `EV-NOTE` | a kept error's message and place are not noted | t703, t711, t719b |
| `NOTE-PLACE` | the place is not carried over to the kept error | t700, t701, t703, t704, t709, t711, t719a, t719b, t719c, t719d, t719e, t719f, t720, t724 |
| `NOTE-CUT` | the message is cut at 250 bytes | t719c |
| `SEEN-DEC` | an inspected error is not taken off the count | t90, t146, t147, t148, t308, t702, t708, t710, t712, t713, t714, t715, t716, t717, t719g |

### _rail_exit_check, _rail_err_report

The third review's switches for `_rail_err_merge` and the exit check (`MERGE`, `MERGE-COUNT`,
`MERGE-COPY`, `XC-DONE`, `XC-MAIN`) were for code the fourth review's fix removed: a thread's
count is no longer merged when its closure returns, and the check walks every thread. Their
successors are `R1` to `R15` in "The fourth review" below. `TH-SIZE` above is `R15` there (the
record is 336 bytes), and `SEEN-DEC` is `R14`.

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `REP-AT` | the place line is written even when there is no place | t705 |

### _rail_shell (runtime/arm64/io.s)

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `SH-GROW` | the buffer does not grow | t706 |

### build_linux (tools/compile.rail)

| Switch | What it reverts | Tests that fail |
|---|---|---|
| `LX-STRIP` | the Darwin `_rail_exit_check` is stripped for Linux instead of `_rail_err_report` | t394 |

## The fourth review

Run 2026-12-20 on the tree that adds t725 and t726. The reviewer's two blocking findings, as
it wrote them:

- A local named like a function that inspects its parameter is taken for that function, so an
  error handed to a closure is captured and the program goes on (`run check v = check (may
  v)`, called with a closure that ignores its argument: `ignored`, `went on`, then the exit
  report, where a parameter of any other name stops at the raise).
- A kept error nobody inspected can end in exit 0: an inspection took the count off the
  thread that looked, so main's count went below zero when it inspected an error a running
  worker had captured, and that hid one of main's own. cd15efd exits 1 there.

**Before the fix**, on the seed of 1aaf10e6 (the third review's commit), the programs of t725
and t726 through the suite's own build and run lines: t725a, all thirteen runs print
`ignored` and `went on` (each must stop at the raise); t726a exits 0 (wanted: 1, main's error
named); t726b exits 1 and names `worker zero`, the error main had looked at (wanted: `main
zero`); t726c exits 1 (wanted: 0). t725b, t726d, t726e and t726f pass there: they hold the
fix's own sites, below.

**The method** differs from the switchboard's. Each plant is one literal edit to a copy of the
tree (the tracked files as they stood, the tree's seed), `tools/gen_runtime.rail` run again
for a runtime plant, the planted compiler built by the seed through the one build slot, and
every `driver_loud` and `driver_loud_each` test whose arguments are literals (34 results: t700
to t726 less the four that use other drivers and t719c, whose expected text is computed) built
and run with it, by a script that repeats the suite's shell lines. With no plant the 34 pass.

### The capture pass (tools/compile.rail)

The pass carries a scope only in a function that binds a name some function with an inspected
parameter also has (`ec_scope`); the first cut carried every local of every function, gave the
same answers and made the self-compile seven times slower (CHANGELOG). These plants were built
on the scope as it is now.

| Plant | What it reverts | Tests that fail |
|---|---|---|
| `C1` | `ec_app` does not ask whether the head is a local | t725a, runs 1 to 6 |
| `C2` | `ec_passes` does not ask | t725a, runs 7 to 13 |
| `C3` | `ec_decl_fn`: a function's parameters are not locals of its body | t725a, runs 1 and 7 |
| `C4` | `ec_params_of`: nor when its parameters are judged | t725a, run 8 |
| `C5` | `ec`: a `let` does not put its name in scope | t725a, run 2 |
| `C6` | `ec`: nor a lambda its parameter | t725a, run 3 |
| `C7` | `ec`: nor a let of a tuple its names | t725a, run 4 |
| `C8` | `ec`: nor a match arm its pattern variables | t725a, runs 5 and 6 |
| `C9` | `ec_inspects`: a `let` does not put its name in scope | t725a, run 9 |
| `C10` | `ec_inspects`: nor a lambda its parameter | t725a, run 10 |
| `C11` | `ec_inspects`: nor a let of a tuple its names | t725a, run 11 |
| `C12` | `ec_inspects`: nor a match arm its pattern variables | t725a, runs 12 and 13 |
| `C13` | too wide: `ec_scope` puts every such name the function binds in scope from its first line | t725b |
| `N1` | `ec_scope` makes no scope | t725a, all thirteen runs |
| `N4` | `ec_marked` reads on into the names that are only candidates | t725b |
| `N2` | `ec_cands` takes every name the function binds for a candidate | t725c |
| `N5` | `ec_local` puts a local in scope without asking `ec_cand` | none: the answers are the same |

`N2` and `N5` change what the pass costs, not what it answers: the 34 results pass on both.
t725c is the cost's test (its source is computed, so the script above does not run it); its
program, compiled by hand with each planted compiler: 2.40 s on the tree as it is (2.38 s on
the seed of 1aaf10e6), 39.9 s on `N2`, past `driver_loud`'s 20-second alarm, and 10.8 s on
`N5`, inside it. `N5` is the one site of this round no test holds.

### The runtime (runtime/arm64/effects.s, thread.s)

| Plant | What it reverts | Tests that fail |
|---|---|---|
| `R1` | `_rail_exit_check` does not walk the list of threads | t711, t726a, t726b, t726c, t726d |
| `R2` | `_rail_spawn_thread` does not put the record on the list | t711, t726a, t726b, t726c, t726d |
| `R3` | the walk stops after the head (the latest spawned) | t726d |
| `R4` | a thread that kept nothing can be the one named | t726d |
| `R5` | main's own count does not choose main's error | t703, t719b, t726a, t726b, t726f |
| `R6` | a look by another thread comes off the looker's own count (as before the fix) | t726a, t726b |
| `R7` | every look is counted as another thread's | t726d |
| `R8` | what main looked at of another thread's is not subtracted | t726e |
| `R9` | what a spawned thread looked at of another's is not subtracted | t726c |
| `R10` | `_rail_err_value` does not write the owner into the object | t726d |
| `R11` | `_rail_err_seen` does not write the mark | t726f |
| `R12` | `_rail_err_seen` does not test the mark | t726f |
| `R13` | a later thread on the list replaces the one already chosen | t719b, t726a, t726b |
| `R14` | a look by the thread that kept the error does not come off its count (`SEEN-DEC`) | t702, t708, t710, t712, t713, t714, t715, t716, t717, t719g, t725b, t726d |
| `R15` | the thread record is 40 bytes again (`TH-SIZE`) | t710, t711, t719g, t726d |

`R5` leaves the reported state unset when only main kept an error, and the report then reads
address 32: t703 and t726f die by signal there, which is a failure of the same test.

Not done in this round: the full suite was not run on a planted compiler (the 34 results are
the loud-error tests only). The Linux ARM64 check was run on the tree as fixed, five of five
on a Pi Zero 2 W, and not on a plant: Linux starts no thread, so of these sites it runs only
the owner word, the mark and main's own count.

## Linux ARM64

CI executes Linux ARM64 binaries only for the bounds cases (the `bounds-linux-arm64` job on an
`ubuntu-24.04-arm` runner, `tools/verify/linux_arm64_bounds.sh`); neither CI nor the suite runs
the loud-error programs there, so these three were planted in a scratch copy's
`tools/linux_libc.s` and run with `tools/test/linux_arm64_check.sh` against a Pi Zero 2 W
(aarch64). On the tree as committed, the script passes all five programs (bounds,
float_text, loud_error, thread_refused, try_mutex). `LX-STRIP` above (which routine
`build_linux` strips) is held by t394 on a machine that has the cross binutils.

| Plant | What it reverts | What fails |
|---|---|---|
| `LL-PLACE` | `_rail_err_report` writes no `raised at` line | loud_error and try_mutex, one differing line each |
| `LL-SH` | `_rail_shell`'s buffer does not grow | loud_error: 4190208 where macOS prints 4400000 |
| `LL-STUBS` | the three `_pthread_key_create`, `_pthread_getspecific` and `_pthread_setspecific` stubs removed | the cross-build (run with try_mutex alone: `FAIL: try_mutex: cross-build`) |

## The claims

Each sentence the CHANGELOG, `docs/builtins.md`, `CLAUDE.md` and the comments make about
behavior, and what fails when it is false.

| Claim | Held by |
|---|---|
| An `error` outside every `try` stops the program there: two lines on stderr, exit 1, nothing after it runs or is written | t700, t306, t307 |
| The place is the file an imported function came from, or the program's own | t701 |
| The place is named wherever the `error` is written (12 forms) | t720 |
| The in-process compile names the place too, as `input` | t719e |
| An error the compiler wrote (a verifier's `reject:`) carries no place | t705 |
| A binding the program inspects is an error value: `let r = E` then `is_error r` or `err_msg r`, `is_error E` written directly, an argument to an inspected parameter | t90, t308, t702, t714, t146 to t148 |
| So is one passed on to a function that inspects it, through a wrapper, through `let s = r`, through an `if` or a `match` branch | t702, t713, t714 |
| A name bound again is another name: the first binding is inspected only by what comes before the second; `_` is a binding like any other | t724, t714 |
| A local named like a function is a closure where it is called, not that function, in every binding form; where its scope ends the name is the function again | t725 |
| An expression is wrapped only when it can raise; a recursion over what cannot raise takes no handler frame | t708, t718 |
| What can raise: `error`, a function that reaches one, a function of no parameters named alone, a local, a call through an expression, `map`, `filter`, `fold`, `try`, `fiber_await` | t712, t713, t716, t717 |
| A local named like a function that cannot raise is still a closure that can | t713, t717 |
| A raise ends the inspected call: what the callee would have done after it does not run | t713 |
| Not followed, so the program stops: an error passed through a closure call, or kept in a list, a tuple or a closure. The fix the manual gives works | t719d, t719f |
| Inside a `try`, an inspected binding's own check sees the error first | t702 |
| A captured value nobody inspects ends the program with exit 1 when `main` returns, with its place | t703 |
| A worker's kept error is counted, joined or still running, with its own message and place; main's is named first when both kept one | t711, t719b, t726a |
| An error one thread kept and another inspected is inspected: it does not count, and does not hide another | t726 |
| The report names the last error kept by a thread with one of its own it never inspected, main first, then the latest spawned | t719b, t726a, t726b, t726d |
| An error inspected more than once comes off the count once | t726f |
| A reported message is cut at 255 bytes; one of 250 is whole | t719c, t702 |
| Each thread has its own handlers; a worker's `error` is not caught by its spawner's `try`; a capture on the main thread while a worker is live uses main's | t710, t719a, t719g |
| A `try` whose body returns takes its handler down, and so does one that caught | t709, t307, t704 |
| A `try` keeps no memory | t707 |
| A capture allocates one closure | t722 |
| `shell` output past 64 KB | t706; on Linux `loud_error.rail` |
| A self-loop parameter a lambda captures is tagged | t708 |
| `.space` in a data section takes its bytes | t702, and every test with `LK-EMIT` alone |
| `is_error` given two arguments is still an arity error | t723 |
| The x86-64 back end is as it was: every error a value, no place, no capture | t721 |
| Linux ARM64 prints the same | `tools/test/linux_arm64_check.sh` on a Pi, by hand |
| The limits line of `docs/STATUS.md` | CI's `gen_status.rail` and `git diff` step |
| The cost figures | measured below, not gated |
| The survey of callers in the first CHANGELOG entry | a record of 2026-12-18, not a behavior; not surveyed again |
| One error object looked at by two threads at the same instant can be taken off the count twice | a stated limit; no test (it needs a race) |

## Measurements

2026-12-20, Mac Mini M4 Pro, `/usr/bin/time`, one process at a time. "cd15efd" is master before
the change, built by its own seed in its own tree.

Self-compile, user seconds, two runs each, on a machine that other sessions were using:

| Compiler | Tree | User |
|---|---|---|
| cd15efd's seed | cd15efd | 15.23, 15.30 |
| cd15efd's seed | this tree | 16.08, 16.23 |
| this seed | this tree | 16.07, 16.21 |
| cd15efd's seed | this tree without its 25 loud tests | 15.95, 16.04 |
| cd15efd's seed | cd15efd with 150 one-line functions appended | 15.80, 15.83 (against 15.25, 15.27 in the same batch) |

This seed takes 5.3% to 6.4% more user time than cd15efd's on its own tree. The passes the
change adds do not show: cd15efd's seed compiles this tree in the same time as this seed does.
What costs is the tree. `tools/compile.rail` is 62 KB longer (955178 characters against
893412): the 39 KB of loud tests cost about 0.15 s and the other 23 KB about 0.7 s. The last
row says why so little text costs so much: a top-level function costs the self-compile about
3.7 ms whatever its size, and the change adds 76 of them. Peak resident was 8.44 GB against
8.27 GB in a quiet batch earlier the same day; under memory pressure the figure moved by more
than that difference.

A loop of 10 million captures that never raise:

```rail
half i = if i < 0 then error "neg" else i / 2
loop i n acc = if i >= n then acc else
  let r = half i
  loop (i + 1) n (if is_error r then acc else acc + 1)
main =
  let _ = print (show (loop 0 10000000 0))
  0
```

0.06 to 0.08 s user over three runs; cd15efd 0.02 to 0.03 s.

The same loop on four workers, 20 million each:

```rail
half i = if i < 0 then error "neg" else i / 2
loop i n acc = if i >= n then acc else
  let r = half i
  loop (i + 1) n (if is_error r then acc else acc + 1)
main =
  let t1 = spawn_thread (\v -> loop 0 v 0) 20000000
  let t2 = spawn_thread (\v -> loop 0 v 0) 20000000
  let t3 = spawn_thread (\v -> loop 0 v 0) 20000000
  let t4 = spawn_thread (\v -> loop 0 v 0) 20000000
  let _ = print (show (join_thread t1 + join_thread t2 + join_thread t3 + join_thread t4))
  0
```

3.4 to 3.7 s real (2.4 to 2.5 s user, 7.4 to 7.5 s system); cd15efd 0.06 to 0.07 s. Every
capture allocates a closure, and while a worker is live every allocation takes the allocator's
mutex; cd15efd's loop allocates nothing.

A recursion that captures at every level:

```rail
down n = if n < 0 then error "neg" else if n == 0 then 0 else
  let r = down (n - 1)
  if is_error r then 0 - 1 else r + 1
main =
  let n = parse_int (head (tail args))
  let _ = print (show (down n))
  0
```

700000 levels ran and 800000 ended in `rail: stack overflow`; cd15efd ran 4000000.

## Open

- **Self-compile is 5.3% to 6.4% slower than cd15efd's.** Next step: find the pass that
  charges every top-level function 3.7 ms (it looks like a scan of all functions per
  function); on a compiler of well over a thousand functions that would be seconds of every
  self-compile, not only of this change's share. Moving the loud tests' programs into files
  read at run time would take back about 0.15 s.
- **A capture allocates.** Next step: build the capture's closure in the caller's frame, or
  emit the handler inline, so a capture allocates nothing and four workers do not meet at the
  allocator's mutex.
- **A capturing recursion is five times shallower.** Each level holds `_rail_try`'s 288-byte
  frame and a closure call. Next step: the same inline handler, with a jump buffer of the
  callee-saved registers only.
- **x86-64 has no `try`**, so every error there is still a value (t721 holds that it has not
  half-changed). Next step: `_rail_try` and `_rail_raise` in `tools/x86_rt.s`, then
  `err_loc_decls` and `err_capture_decls` in `compile_x86`.
- **An error passed through a closure call is not followed** (`apply check E`). Next step, if
  wanted: treat an argument passed beside a function argument to a higher-order parameter as
  inspected when every function passed there inspects its parameter.
- **The seen mark is not atomic.** Next step: an exclusive load and store on the mark, which
  the in-process assembler does not encode yet; a test for it needs a race.
- **`ec_inspects` asks again what it has asked.** A chain of lets that each forward two
  earlier names (`let c = if p then a else b`, forty deep) would take it a number of steps
  that doubles with each. Nothing in the tree is known to be written so; a memo per name
  would bound it.
- **Not planted:** `_rail_shell`'s way out when `_malloc` fails, and the message of an error
  whose value is not a string (it prints empty, as before the change).
- **The report can name an error the program inspected** (the fourth review; said in
  `docs/builtins.md`): a thread's last kept one when an earlier one of its is the one left, or
  a worker's own when another thread inspected it and a second worker's is the one left. The
  exit code is right in both. Next step, if wanted: a list of the kept objects per thread.
- **A main that returns while a worker is between keeping an error and inspecting it** counts
  that error (cd15efd's one count did the same). A program that wants its workers' errors
  judged joins them.
- **A local named like a function of no parameters** is taken for the function: one capture
  more than needed, never one fewer.
- **The Linux check of the loud-error programs is by hand.** CI's arm64 Linux runner
  (`bounds-linux-arm64`) runs the bounds cases only.
