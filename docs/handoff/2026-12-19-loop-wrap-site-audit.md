# Site audit: the self-loop's 63-bit registers (rattle/fix-loop-wrap, 2026-12-19)

The goal: no changed line and no sentence of this branch that the suite cannot catch.
Two adversarial rounds had found changed code that no test held (three register writes put back
to `mov` left the suite green while programs regressed to master's wrong answers). This note
lists every behavior-changing hunk of `git diff origin/master..HEAD -- tools/ runtime/` and every
behavioral claim the branch makes (CHANGELOG, CLAUDE.md, docs/NUMERICS.md, comments), the test
that fails when the site is reverted or the claim made false, and what planting it did.
`runtime/` has no change. Everything below was measured on 2026-12-19 at `ead0da8`; the commit
that adds this note changes documents only.

## How it was planted

One planted compiler, each site behind a switch. In a copy of the tree
(`git archive HEAD | tar -x` into a mktemp directory) every site below was rewritten as
`if plant_on N then <the reverted text> else <the branch's text>`, where `plant_on N` reads a
list of numbers from a file. The copy's own seed built that source once (`self`, through the RAM
lock) and the result replaced the copy's `rail_native`. With an empty list it is the branch's
compiler: the control run passes everything below.

- **Alone.** Each site was switched on by itself and the suite's own programs were run with the
  planted compiler, one at a time: the program text and expected output of t261, t282 and t680
  to t688 read out of `run_tests`, t689's program and its seven pieces, t690's Linux build and
  its `xxd` count, and each `sbfx` row of `tools/test/asm_ranges/forms.txt` assembled from a
  linked `.s` (the leg `against_as.py` calls ours). The "alone" column is what stopped holding.
- **Suite.** Three full runs of `./rail_native test` in the planted copy (S1 to S3 below), the
  real path: the runner names the failures itself.

Every planted run also fails t397 (`suite_private_paths`): that test reads the compiler's source
for fixed `/tmp` paths and finds the plant's own switch file. It passes in the real tree.

The real tree at `ead0da8`: 516/516, exit 0; gen1 == gen2 == gen3 == the committed seed
(`be4a6110...`).

## Sites

K is 2^62 - 1 = 4611686018427387903. "Line n" is the n-th printed line of the test.

| # | Site (tools/compile.rail unless named) | Reverted to | Alone: what fails |
|---|---|---|---|
| 1 | in-place decrement, 2 parameters: x20 (`self_loop_emit`) | `mov` | t688 line 1 (`ip2`); t689 `sumz_body` |
| 2 | in-place decrement, 3 parameters: x21 | `mov` | t688 line 3 (`ip3b`) |
| 3 | in-place decrement, 3 parameters: x20 | `mov` | t688 line 2 (`ip3a`) |
| 4 | in-place decrement: `sbfx x19` after the `sub` | nothing | t684 (-1 for 2); t689 `sumz_body` |
| 5 | general path, 1 parameter: x19 (`self_loop_emit_full`) | `mov` | t680 lines 1, 3; t681 line 1; t682 lines 1, 3; t690 (`sbfx=0`) |
| 6 | general path, 2 parameters: x20 | `mov` | t688 line 4 (`f2b`); t689 `gcd_body` |
| 7 | general path, 2 parameters: x19 | `mov` | t680 line 2; t681 lines 2, 3; t682 line 2; t685 line 1 |
| 8 | general path, 3 parameters: x19 | `mov` | t683; t685 line 2; t688 line 5 (`f3a`); t689 `up_body` |
| 9 | general path, 3 parameters: x20 | `mov` | t688 line 6 (`f3b`) |
| 10 | general path, 3 parameters: x21 | `mov` | t688 line 7 (`f3c`); t689 `up_body` |
| 11 | fallback, 2 arguments: x19 (`self_temps_to_regs`) | `mov` | t687 |
| 12 | fallback, 2 arguments: x20 | `mov` | t688 line 8 (`fb2b`) |
| 13 | fallback, 3 arguments: x19 | `mov` | t688 line 9 (`fb3a`) |
| 14 | fallback, 3 arguments: x20 | `mov` | t688 line 10 (`fb3b`) |
| 15 | fallback, 3 arguments: x21 | `mov` | t688 line 11 (`fb3c`) |
| 16 | bottom test, 1 other argument: x20 (`compile_func`) | `mov` | t688 line 12 (`bt1`, 1 for 0); t689 `sum` |
| 17 | bottom test, 2 other arguments: x21 | `mov` | t688 line 13 (`bt2b`) |
| 18 | bottom test, 2 other arguments: x20 | `mov` | t686 (2305843009213693976); t688 line 14 (`bt2a`) |
| 19 | `self_put`: a register passed back in its own slot emits nothing | `mov x20, x20` again | t689 `up_body` |
| 20 | `self_put`: a bare register moves with `mov` | `sbfx` | t689 `gcd_body` |
| 21 | bottom test: the `subs` is not wrapped | `sbfx x19` after it | t689 `sum` |
| 22 | `self_temps_to_regs 1`: the one-argument fallback moves with `mov` | `sbfx` | t689 `fb1_writes` (piece added in `ead0da8`; until then nothing held it) |
| 23 | the removed `w1 == "x21"` write orders rest on `self_bare_via_temp` giving a slot only its temp or its own register | a bare register handed over directly | t282 (0, 202, 3003, 192 for 21, 201, 3001, 89); t689 `gcd_body` |
| 30 | tools/v5/asm.rail `asm_enc_sbfx`: four operands | no count | row `sbfx x0, x1, #0, #63, #1` gets 2470508576 (row added in `ead0da8`); row `sbfx x0, x1, #0` kills the compiler (exit 139) |
| 31 | `asm_enc_sbfx`: the destination is an x register | not judged | rows `sbfx sp, x1, #0, #63` and `sbfx x31, x1, #0, #63` get 2470508607 |
| 32 | `asm_enc_sbfx`: the source is an x register | not judged | rows `sbfx x0, w1, #0, #31` (2470475808) and `sbfx x0, x31, #0, #63` (2470509536) |
| 33 | `asm_enc_sbfx`: `lsb < 0` | not judged | row `sbfx x0, x1, #-4611686018427387904, #8` gets 2470452256, the word of `#0, #8` (row added in `ead0da8`) |
| 34 | `asm_enc_sbfx`: `width < 1` | not judged | row `sbfx x0, x1, #4, #0` gets 2470710304 |
| 35 | `asm_enc_sbfx`: `lsb + width > 64` | not judged | rows `sbfx x0, x1, #0, #65` (2470510624) and `sbfx x0, x1, #60, #5` (2474442784) |
| 36 | `asm_x_gpr`: at most x30 | any number | rows `sbfx x0, x31, #0, #63` and `sbfx x31, x1, #0, #63` get words (rows added in `ead0da8`) |
| 37 | `asm_x_gpr`: `xzr` | refused | row `sbfx x0, xzr, #0, #64` is refused, the record says 2470510560 |
| 38 | tools/v5/arm64.rail `enc_sbfx`: imms is lsb + width - 1 | one more | all six word rows; t680 all lines |
| 39 | `asm_encode_insn`: the `sbfx` mnemonic | unknown | all six word rows refused; t680 does not build |
| 40 | `enc_sbfx`: immr is lsb | 0 | rows `sbfx x0, x1, #4, #8` and `sbfx x0, x1, #63, #1` |
| 41 | `enc_sbfx`: the register fields | swapped | all six word rows; t680 all lines |
| 43 | `run_tests`: the count literal 516 | 515 | the suite's last line and exit code (S2); `tools/verify/tour_check.rail` in a copy with the literal changed: FAIL, 8 findings (CLAUDE.md:49 says 516/516, run_tests compares with 515) |
| 44 | `build_linux` gets the same assembly (no hunk; a Linux-only loss of the `sbfx`) | `mov x19, x8` in the Linux text | t690 (`sbfx=0`) |

Three things this audit changed (all in `ead0da8`):

- **`lsb < 0` stays.** The work the reboot interrupted had removed it, reasoning that a negative
  lsb always makes a negative word, which is refused anyway. That holds for -1 and not for -2^62:
  the encoder's shifts drop its bits whole and `sbfx x0, x1, #-4611686018427387904, #8` came out
  as the word of `sbfx x0, x1, #0, #8`. The test is kept and has its row (site 33).
- **Tests nothing could show now have rows.** `width < 1` (after a lsb of 0 the word is negative
  anyway; `#4, #0` shows it), the operand count (a missing operand reads as a width of 0; a
  fifth shows it), the x30 bound (`x31`). `asm_x_gpr` lost a `>= 0` no input reaches (a name
  that begins with x has a number of 0 or more). Apple's assembler takes `x31` as register 31,
  so those two rows sit under "the system assembler takes these; ours refuses them".
- **t689 names the pieces it misses** and holds the one-argument fallback (site 22).

Not planted, with the reason:

| Hunk | Why no test |
|---|---|
| the `w1 == "x21"` branches (in-place, general, bottom test), removed | unreachable on master too: `self_bare_via_temp` gives slot 1 only x9 or x20. Putting them back changes no program. The property is site 23 |
| the write order in `self_loop_emit_full` (x19, x20, x21) | every source is a temp or the slot's own register (site 23), so no order is observable |
| a computed literal goes through `sbfx` like any computed argument | in range already, so nothing to observe; the comment no longer singles it out |

## Claims

| Claim (where) | Test | Evidence |
|---|---|---|
| `g 50` printed -4611686018427387855 on master and prints K now; each of t680 to t690 fails on master's seed (CHANGELOG, comments) | t680 to t690 | master's seed (`cd15efd`, sha `0552127b...`) through the same programs: all eleven fail (t680 three lines of -4611686018427387855, t682 three of 0, t684 -1, t688 all 14 lines, t689 four pieces, t690 `sbfx=0`); t261 and t282 pass there |
| Every register an argument computes enters through `sbfx` (CHANGELOG list) | t680 to t688 | sites 1 to 18, each alone; S1 |
| Not wrapped: a bare register, its own slot, the bottom test's `subs`, a one-argument fallback (CHANGELOG, comments) | t689 | sites 19 to 22; S2 |
| The `subs` need not be wrapped (comment) | arithmetic: x19 >= 1 and 1 <= d <= 4095 give x19 - d >= -4094 | the bounds are `check_bottom_test`'s; t689 holds the shape |
| Wrapping once at the write is exact for nested `+`, `-`, `*` (comment) | t685 line 1 (`hn`), t682 | site 7 |
| The one sdiv that leaves the range is wrapped too (comment, docs/NUMERICS.md sentence 3) | t683, t685 line 2 | site 8 |
| `-2^62 / -1` is -2^62 and `-2^62 % -1` is 0, folded or not (docs/NUMERICS.md sentence 3) | t261, four added lines | no site of this branch: master's seed prints the same four lines |
| The expected lines are what the tagged path prints (run_tests comment) | none standing | re-measured: each of the 29 loop functions of t680 to t688 rewritten with four parameters (no register loop in its assembly) prints its expected line |
| 6, 7 and 7 instructions a pass for `sum`, `n == 0`, count-up (CLAUDE.md, CHANGELOG) | t689 | sites 1, 4, 16, 19, 21 |
| Linux ARM64 builds the same loop; GNU `as` gives our word 0x9340f913 (CHANGELOG, t690 comment) | t690 | sites 5, 44. Built, never run on a Linux host. Where GNU `as` is missing the test passes on `linux`'s own message: that leg was not exercised here (it is installed) |
| The assembler takes the x form of `sbfx` and refuses the rest, held to the system assembler (CHANGELOG, asm.rail comment) | t335 `asm_ranges`, 21 rows | sites 30 to 41; `python3 -I tools/test/asm_ranges/against_as.py`: both-refuse=76 ours-refuses=10 same=98, exit 0. The final verifier found the range test wrapping (`#2^61, #2^61 + 1` taken as `#0, #1`); with that row added and the old test in place the script printed `OURS-TAKES-WHAT-AS-REFUSES=1`, and the test now holds the width against 64 - lsb |
| 516/516 (CLAUDE.md, README.md, docs/site/quickstart.md) | the suite, tour_check | site 43 |
| Cost (CHANGELOG, CLAUDE.md) | none: a measurement | re-measured, min user time of 5, 2e9 iterations, load about 4, master's seed then this one: `sum` 0.49 s to 0.99 s, `n == 0` 0.70 s to 1.00 s, count-up 0.53 s to 1.00 s |
| x86-64 is not claimed (CHANGELOG) | none | `x86` of the `g` above: the self call is `jmp _ga` on tagged values, and the literal K is loaded as `mov rax, -1` (tagged wrong). Open, outside this branch |

## Suite runs in the planted copy

| Run | Sites on | `./rail_native test` |
|---|---|---|
| S1 | 1 to 18 | 504/516, exit 1: t680 to t690 (t689: `sum sumz_body up_body gcd_body`) and t397 |
| S2 | 19 to 23, 31 to 35, 37, 43, 44 | 511/515, exit 1: t282, t335 (9 of 191 rows), t689 (`sum up_body gcd_body fb1_writes`), t690, t397. Site 37 could not show here: with the source register not judged (32) `xzr` passes anyway |
| S3 | 37, 40 | 514/516, exit 1: t335 (3 rows: `#4, #8`, `#63, #1`, and `xzr` refused) and t397 |

Sites 30, 36, 38, 39 and 41 were planted alone only: 30 kills the runner inside `asm_ranges`
(the missing operand), 36 is hidden by 31 and 32 and hides 37, and 38, 39 and 41 break every
loop in the suite's programs.

## Open

- **Speed.** The one-`add` loop runs at about half speed (above). Options: skip the `sbfx` for a
  register used only by `+`, `-`, `*` and the tagged return, or keep loop registers shifted left
  by one. Next step: the integrator picks one; t689's pieces are where the new shape gets pinned.
- **Linux ARM64 is built, never run.** Next step: `./rail_native linux` of t680's program, copy
  to the Pi, compare the three lines.
- **x86-64 tags a literal of 2^61 or more wrong** (above). Next step: its own branch; t262's
  programs through `x86` on a Linux x86-64 host are the test.
- **The in-process assembler reads a register spelled `x`, with no number, as x0**
  (`asm_reg_num`, every instruction, before this branch): `sbfx x0, x, #0, #63` and
  `add x0, x, #1` in a linked `.s` build here and Apple's `as` refuses both. Next step: make
  `asm_reg_num` want a digit, with a row per operand position in `forms.txt`.
