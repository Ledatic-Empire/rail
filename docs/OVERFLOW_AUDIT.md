# Overflow traps: site and claim audit (round 3, 2026-12-18 and 2026-12-19)

Every code site the `--trap-overflow` branch changed in `tools/` (`git diff origin/master..HEAD --
tools/ runtime/`; `runtime/` is unchanged) and every behavioral claim it makes, each with the test
that fails when the site is reverted or the claim made false. Sites are named by function, not by
line. Test numbers are the suite's (`./rail_native test`, `tools/compile.rail`, `run_tests`).

## How the plants were run

- **Per site, by switch.** A scratch tree (`git archive HEAD | tar -x`, commit 02f64da) had each
  site put behind `plant_on "ID"`, a test of the `RAIL_PLANT` environment variable, and was built
  once through the RAM lock. For each ID the overflow checks were run with `RAIL_PLANT=ID`: all 41
  programs of t640 to t644 under `--trap-overflow` (and t645's four without it), and shell copies of
  t643's `ovf_fold_exact`, t645's `ovf_asm_marks` and `ovf_stubs_stream`, t646's `ovf_setting`,
  t648's early-return program and `--help`. A check fails when its output differs from the unplanted
  tree's. With `RAIL_PLANT=none` every check equals the unplanted tree's.
- **Per site, by text, for X01 to X05.** These live in the functions t648's `ovf_own_literals` cuts
  out of the source, so each was planted textually in its own scratch tree and that test's
  program compiled with the unplanted seed.
- **In batches, by text, through the full suite.** Five scratch trees (commit 02f64da), each with a
  batch of sites reverted in the source, a compiler built from it through the lock, and that
  compiler's whole suite run through the lock. Each batch's sites are held by tests that differ,
  where possible.
- **After the reboot, 2026-12-19.** The machine rebooted on 2026-12-18 before B6 ran, and the scratch
  trees and logs of everything above went with `/tmp`: the switch plants and B1 to B5 are that
  day's record, on 02f64da, and were not run again. What was run on 2026-12-19, on the tree of the
  commit that added this file (`tools/compile.rail` sha256 `1256b21b...`, seed `f5fbb193...`,
  suite 514/514 rc 0), each planted compiler built by that seed through the lock:
  - R17, R18 and R19 each alone in a tree of its own, `sK`, `sL` and `sP` compiled with
    `--trap-overflow` by each planted compiler: with R17 removed `sK` prints 4611686018427387903
    rc 0 and the other two trap; with R18 `sL` prints -4611686018427387904 rc 0 and the other two
    trap; with R19 `sP` prints 0 rc 0 and the other two trap. The unplanted seed traps all three.
  - B6, the full suite: the thirteen `+` and `-` checks round 3's verifier removed (R03, R06 to
    R09, R12 to R14, R16 to R18, R21, R22), with R19 and G25.
  - B7, the full suite: a sample of the first day's sites, one or more per test, planted again
    from the table's wording as a check on the record (R01, G04, G09 to G11, G17, G22, F06, X04).
  Both results were written down before the runs and came out as written.

| Batch | Sites | Suite | Tests that fail |
|---|---|---|---|
| B1 | R01 to R23, G06 | rc 1, 511/514 | t642 (22 of its 25 programs then), t643, t645 |
| B2 | G01 to G04, G08 to G11, G15, F01 to F04 | rc 1, 506/514 | t640, t641, t642, t643, t644, t645, t646, t648 |
| B3 | X01, X02, X03, X05, F05, G05, G16, G17, G18, G20, G25 | rc 1, 507/514 | t640, t641, t642, t643, t645, t646, t648 |
| B4 | X04, G07, G19, G21, G22, G23, G27 | rc 1, 511/514 | t643, t646, t648 (both parts) |
| B5 | A01 to A04, G13, G14, G24, G26, G28, G30 | rc 1, 505/514 | t640 to t644, t645, t646, t647, t648 |
| B6 | R03, R06 to R09, R12 to R14, R16 to R19, R21, R22, G25 | rc 1, 512/514 | t642 (14 of its 25 programs: `sA` to `sH`, `sJ` to `sN`, `sP`, each printing a wrapped value rc 0), t646 (`--help` counts 0) |
| B7 | R01, G04, G09 to G11, G17, G22, F06, X04 | rc 1, 507/514 | t641 (`div`), t642 (`down`), t643 (the four folds), t644 (all four), t645 (`ovf_stubs_stream`), t646 (the late flag), t648 (both parts) |

## Sites

R are the self-loop checks on raw registers (`cg_self_arg_direct`, `self_sub`, `ovf_raw`,
`ovf_raw_mul`), G the tagged paths, the driver and the setting, F the constant folder, X the
compiler's own literal arithmetic, A the in-process assembler.

| ID | Site (what the plant does) | Test | Switch plant: checks that fail |
|---|---|---|---|
| R01 | `self_loop_emit` in-place decrement, check removed | t642 `down` | down |
| R02 | `cg_self_arg_direct` register + register | t642 `grow` | grow |
| R03 | register - register | t642 `sA` | sA |
| R04 | register * register, plain `mul` | t642 `fact`, `pm` | fact, pm |
| R05 | register / register | t642 `dl` | dl |
| R06 | register + literal in 12 bits | t642 `sB` | sB |
| R07 | register + literal past 12 bits | t642 `sC` | sC |
| R08 | register - literal in 12 bits | t642 `sD` | sD |
| R09 | register - literal past 12 bits | t642 `sE` | sE |
| R10 | register * literal, plain `mul` | t642 `pw` | pw |
| R11 | register / literal | t642 `dn` | dn |
| R12 | literal in 12 bits + register | t642 `sF` | sF |
| R13 | literal past 12 bits + register | t642 `sG` | sG |
| R14 | literal - register | t642 `sH` | sH |
| R15 | literal * register, plain `mul` | t642 `sI`, `sQ` | sI, sQ |
| R16 | the Horner combine (`+`/`-` of two `self_sub` operands) | t642 `sJ` | sJ |
| R17 | `self_sub` register + register | t642 `sK` | none with the first sK; the three-parameter sK, alone (2026-12-19) |
| R18 | `self_sub` register - register | t642 `sL` | none with the first sL; the three-parameter sL, alone (2026-12-19) |
| R19 | `self_sub` register * register, plain `mul` | t642 `sP` | none with the first sP; the three-parameter sP, alone (2026-12-19) |
| R20 | `self_sub` register / register | t642 `dh` | dh |
| R21 | `self_sub` register + literal | t642 `sM` | sM |
| R22 | `self_sub` register - literal | t642 `sN` | sN |
| R23 | `self_sub` register * literal, plain `mul` | t642 `h` | horner |
| R24 | `ovf_raw_mul` without the `smulh` high-half check | t642 `pw`, `pm`, `sQ` | pm, pw, sQ |
| R25 | `ovf_raw_mul` without the doubling check | t642 `h`, `sI` | horner, sI |
| G01 | `ovf_int_op` `+`: `add`, no `b.vs` | t640 | add, addn, fold, gen, t645b, t645c, t646 |
| G02 | `ovf_int_op` `-` | t640 `neg` | neg, folds, t645c |
| G03 | `ovf_int_op` `*` without the `smulh` compare | t641 | mul, mul64, lam, foldm |
| G04 | `ovf_int_op` `/` without the doubling check | t641 `div` | div, foldd |
| G05 | `cg` binop, both operands simple: the old selector | t640, t641 | add, addn, neg, mul, mul64, div, the four folds, t645b, t645c, t646 |
| G06 | `cg` binop, general operands: the old selector | t643 `gen`, `lam` | gen, lam, t645c |
| G07 | `ovf_inline` as `get_opc_inline` | t643 `gen`, `lam` | gen, lam |
| G08 | a lambda's environment without `.ovf` | t643 `lam` | lam |
| G09 | `to_int` tagged with `lsl` | t644 `toint`, `two` | toint, two |
| G10 | `parse_int` tagged with `lsl` | t644 `pint` | pint |
| G11 | `float_to_int` tagged with `lsl` | t644 `ftoint` | ftoint |
| G13 | `compile_func` without `.ovf` in env | t640 to t646 | every trapping program, t645b, t645c, t646 |
| G14 | `compile_func` without its stubs | t640 to t646 | every trapping program, t645c, t646 |
| G15 | `compile_func` hands on `lc1`, not `lc1 + 1` | t644 `two` | two |
| G16 | `ovf_stubs` emits every stub, checked or not | t645 `ovf_stubs_stream`, t643 `ovf_fold_exact` | t643b, t645c |
| G17 | `_rail_ovf_die` writes to fd 1 | t645 `ovf_stubs_stream` | t645c |
| G18 | `_rail_ovf_die` emitted without the flag | t645 `ovf_asm_marks` | t645b |
| G19 | `compile_checked` ignores a bad setting | t646 | t646 |
| G20 | `trap_setting`: absent from `[build]` refused | t646 | t646 |
| G21 | `trap_setting`: `false` refused | t646 | t646 |
| G22 | a late `--trap-overflow` not refused by name | t646 | t646 |
| G23 | `compile_x86` does not refuse the setting | t646 | t646 |
| G24 | `main` without `argv_untrap` | t640 to t646 | every trapping program, t643b, t645b, t645c, t646 |
| G25 | `rail_usage` without `--trap-overflow` | t646 (`--help`, added this round) | usage (a check outside the suite until this round); t646 in B6 |
| G26 | `argv_trap` false | t640 to t646 | as G24 |
| G27 | `trap_setting`: `true` refused | t646 | t646 |
| G28 | `ar_with_trap` stores 0 | t640 to t646 | every trapping program, t645b, t645c, t646 |
| G30 | `trap_on` false | t640 to t646 | as G28 |
| F01 | `opt_fold_fits` `+` always fits | t643 `fold` | fold |
| F02 | `-` always fits | t643 `folds` | folds |
| F03 | `*` always fits | t643 `foldm` | foldm |
| F04 | `/` always fits | t643 `foldd` | foldd |
| F05 | `opt_fold` never folds | t643 `ovf_fold_exact` | t643b |
| F06 | `opt_fold` ignores `opt_fold_fits` | t643 | fold, folds, foldm, foldd |
| X01 | `str_to_int` negates `str_to_int_acc` again | t648 `ovf_own_literals` | stops in str_to_int_acc (+) |
| X02 | `emit_load_int_reg` through `pos = 0 - n` | t648 `ovf_own_literals` | stops in emit_load_int_reg (-) |
| X03 | `emit_load_tagged_reg` `(0 - n) - 1` | t648 `ovf_own_literals` | stops in emit_load_tagged_reg (-) |
| X04 | `er_emit_tagged` tags in the compiler's int | t648 (both parts) | stops in er_emit_tagged (*); B4 early return wrong |
| X05 | `direct_cmp_operand` tags before the range | t648 `ovf_own_literals` | stops in direct_cmp_operand (*) |
| A01 | `adds` dispatched to the `add` encoder | t647, t640 to t646 | most trapping programs, t645c, t646 |
| A02 | `b.vs` encoded as `b.ge` | t647, t640 to t645 | most trapping programs, t645c |
| A03 | `enc_bvs_byte_off` condition 7 (`b.vc`) | t647, t640 to t646 | most trapping programs, t645c, t646 |
| A04 | `asm_enc_adds` without the S bit | t647, t640 to t646 | most trapping programs, t645c, t646 |

Not planted, with the reason: `ovf_lbl`, `ovf_opname`, `ovf_traps`, `ovf_msg` text and
`ovf_die_asm`'s exit status are on the path of every trapping case (the expected text is the
message and `rc=1`); `ovf_of` is G13 and G30 together; `tools/verify/gen_status.rail` writes
`docs/STATUS.md`, which CI regenerates and compares; `tools/verify/neon_enc.cases` is data the
`neon_enc` gate reads (CI). `self_sub`'s register / literal has no check on purpose (its divisor is
a literal in 0..65535, which cannot overflow; round 2).

## Claims

| Claim (CHANGELOG, NUMERICS sentence 1, CLAUDE.md, comments) | Test |
|---|---|
| `--trap-overflow` is the first word; anywhere else it is refused | t646 (G22, G24, G26) |
| `[build] trap-overflow` in rail.toml: true traps, false and absent wrap, another value is refused | t646 (G19 to G21, G27) |
| Every int `+ - * /` is checked, `/` only for -2^62 / -1 | t640, t641 (G01 to G06) |
| ... in a lambda (named by its function) and on a value of unknown kind | t643 (G06 to G08) |
| ... on the self-loops' raw registers | t642 (R01 to R25) |
| `to_int`, `float_to_int`, `parse_int` are checked | t644 (G09 to G11) |
| The message names the function and the operation; exit 1 | every trapping case's expected text |
| The message goes to stderr | t645 `ovf_stubs_stream` (G17) |
| One stub per operation a function checks | t645 `ovf_stubs_stream` (G16) |
| No two functions share an id | t644 `two` (G15) |
| The folder leaves an operation that does not fit to run time | t643 (F01 to F04, F06) |
| ... and still folds every one that fits, at the ends of the range | t643 `ovf_fold_exact` (F05) |
| Off, no check and no `_rail_ovf_die` is emitted | t645 `ovf_asm_marks` (G18), t645 `ovf_off_wraps` |
| Off, an overflowing constant computes the same wrapped value | t645 `ovf_off_wraps` (`fold`) |
| The x86-64 backend refuses the setting | t646 (G23) |
| The Linux ARM64 target links the stubs (unrun on Linux) | t645 `ovf_stubs_stream` (G13, G14) |
| `--help` names the flag | t646 (G25) |
| `adds` and `b.vs` encode as clang does | t647 (A01 to A04) |
| Fixed: `str_to_int`, `emit_load_int_reg`, `emit_load_tagged_reg`, `direct_cmp_operand` no longer pass through 2^62 | t648 `ovf_own_literals` (X01, X02, X03, X05) |
| Fixed: `er_emit_tagged` loads a literal at or past 2^61 right | t648 (X04) |

Records, not tests (each dated where it is stated): the 22 programs that compile to master's
assembly text off (re-measured this round against cd15efd's seed), the cost figures, the Keccak and
ML-DSA runs, the trapping compiler's 514/514 and its seed bytes (round 1), and the count under
`--trap-overflow test`.

## Open, with the next step

Each measured on 2026-12-19 with the seed of this commit unless it says otherwise.

- **Linux ARM64 is unrun.** The `linux` target links the stubs and t645 finds the message in the
  ELF, but no trapping binary has run on a Linux host. Next: `./rail_native --trap-overflow
  --out-prefix P linux` on t640's `add` program, copy P to the Pi, run it there once (expected: the
  message on stderr, exit 1), then say "measured" for that triple in NUMERICS sentence 1.
- **`shl` and `mul_shr` are not checked.** Under `--trap-overflow`, `shl 1 62` prints
  -4611686018427387904, `shl 3 61` prints -2305843009213693952 and `mul_shr 4611686018427387903
  4611686018427387903 0` prints 1152921504606846975, all rc 0. Next: decide whether a shift that
  loses bits is an overflow or a bit operation (hashes and PRNGs use `shl` to discard on
  purpose); if it is, the check is `asr` back and compare, with its own stub and a t640-style
  case per builtin.
- **The x86-64 backend tags a big literal in the compiler's own int**, the defect t648 fixed for
  ARM64 and older than this branch: `x86` of `main = print (show 3000000000000000000)` writes
  `mov rax, -3223372036854775807` where the tagged word is 6000000000000000001 (assembly text
  read; not run, no x86 host). Sites: the three `str_to_int v * 2 + 1` in the x86 code generator.
  Next: tag as text there as `emit_load_tagged_reg` does, hold it by the assembly text in the
  suite, run it once on an x86 host.
- **`--trap-overflow test` reaches only the programs the suite compiles in process.** A test that
  shells out to `./rail_native` compiles its program without the flag. Next, if a fully trapping
  suite is wanted: have `test` pass the flag on in an environment variable `trap_setting` reads.
- **On by default is the owner's decision.** The cost figures are in CHANGELOG.md; t262 and
  `int_wraps_at_63_bits` pin the wrap on purpose and would change with it.
- **A failing case of `ovf_runs` prints its output, not its program's name.** With several
  failing, the programs are told apart by their outputs and their order (B6). Next: print the
  expected text's function name in the FAIL line.
