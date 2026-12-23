# Handoff 2026-12-20: module names LOUD, steps 1 to 4b, reviewed, fixed and up as four PRs

The goal, the owner's word of 2026-12-18: every name in a file resolves to exactly one definition,
or the build stops and names every candidate ("Loud"), with every documented case recorded first.
The catalogue and the rule are `docs/research/2026-12-18-module-names-loud.md`. Master is `cd15efd`
(505/505). The pointer `~/.ledatic/HANDOFF-rail.md` belongs to another series' handoff and was
left alone; this file is the record for the `loud/*` branches.

## What exists

Four PRs against master, each showing the cumulative change until the one below it merges. CI
runs only on a PR whose base is master, so the stack is not based branch on branch; they were
opened one at a time because one run takes all five macOS runners.

| PR | branch | head | what | suite |
|---|---|---|---|---|
| #227 | `loud/step1-import-cycle` | `0a18190` | the catalogue (30 cases, `tests/modnames_loud/`); an import cycle is refused by name (t523) | 506 |
| #228 | `loud/step3-as-and-private` | `e2243f2` | `import ... as M` and `_` names are the file's own (t524) | 507 |
| #229 | `loud/step4-definition-check` | `dc4f73f` | one meaning per name in a file; the `cat` idiom and runtime C names refused (t525 to t527) | 510 |
| its own | `loud/step4b-local-call` | this branch | a local called by the name of a function its file sees is refused at the call (t528) | 511 |

Step 2 was not needed. Step 5 (a file sees only its direct imports) and step 6 (messages and
docs) are not started. The catalogue on the tip: 26 of 30 hold; c12, c13, c14 and c18 wait for
step 5.

## The review of 2026-12-20 and what it changed

The first gate (self, suite, self) passed on every step and missed three things an independent
rerun and a code review then found. All are fixed in the branches above.

- **`fmt --check`** failed on steps 4 and 4b (a double blank line where the `cat` line was
  deleted in four files). The home-made gate did not run it; CI does.
- **The collector-stress job** would have counted 27 unexpected skips: the catalogue's programs
  build from their own directories and most are refused on purpose. `tools/fuzz/gc_stress.py`
  now leaves `tests/modnames_loud/` out (step 1).
- **Seven compiler findings**, each reproduced with master's seed and the pre-review tip, each
  now a row that fails on the pre-review compiler:
  1. an import with a `main` of its own was refused (master printed 2): `main` is not judged
     (t525 row main);
  2. a library and a file it imports, each with a `_h`, was refused as `'_h.priv'` defined
     twice: `_` names are not judged (t524 row pv2);
  3. `import "lib.rail" as M` did not clear a clash when another file imported `lib.rail` plain
     (master printed `2 2 100`): an import line now carries its prefix (`DImport`'s third
     field) and a file is judged by what its own line brings in, `mod_sees` (t525 row asw, t528
     row asv);
  4. a program's definition equal to one import's text and different from another's built with
     no message: a merge's copy is judged (t525 rows copy, ypoc);
  5. the local-call check depended on how a file was imported (refused plain, built under
     `as M`), and skipped a library's `_` names: `mod_vis` lists each name as the file's own
     text spells it (t528 rows asl, prv);
  6. `rail_native types` said 0 errors for a program the build refused: `types_src` hands
     `mod_vis` the parser's list (t528's `types` check);
  7. the `cat` refusal said "delete it", which leaves `map cat xss` undefined: the message now
     says a builtin has no value form and to write `\xs -> cat xs` (t526).

## Proof (as run 2026-12-20 on an M4 Pro, each line a `run:` line of `.github/workflows/ci.yml`)

| commit | suite | seed (12) reproduced | fixed point | fmt, gen_runtime, tour, STATUS, selftest, seed format, examples (18), stdlib (65), known cases (48) |
|---|---|---|---|---|
| `0a18190` step 1 | 506/506 | `9b25ef042168` yes | yes | rc 0 each |
| `e2243f2` step 3 | 507/507 | `6f89f12ffb6f` yes | yes | rc 0 each |
| `dc4f73f` step 4 (tree, before the CHANGELOG lines) | 510/510 | `93191ac066c5` yes | yes | rc 0 each |
| `7b3556e` step 4b | 511/511 | `a82bf77ade7d` yes | yes | rc 0 each |

- **The new rows can fail.** The tip's test list run by the tip's binary, with the pre-review
  step 4b seed (`b627e7cf7266`) standing in as `./rail_native`: 507/511, rc 1. The four that
  fail are t524, t525, t526 and t528, and all ten new checks say why (rows pv2, main, asw,
  copy, ypoc, asl, prv, asv, the `types` check and the `cat` message).
- **One commit earlier on the tip (`9012f42`, seed `99e868482`), not rerun on `7b3556e`** (the
  difference is the order of two lines in t528): `test_semantic` OK, `semantic.py` 164/164,
  `neon_enc` PASS, `numerics_vs_c` arm64 GATE PASS, `gc_stress.py` rc 0 (363 ok, 8 expected
  skips, 3 slow).
- **GitHub CI:** #227, #228, #229 and this branch's PR each passed all eight checks (examples,
  gc-stress, grep twice, numerics, numerics-x86, stdlib, test), the first x86-64 runs of this
  work. This file changed after that run; the commit that changed it is docs only.
- **One void run, kept honest:** an early re-gate printed 503/510 with the self-compile killed
  (rc 137): another session's memory watchdog had killed it and seven test programs. The rerun
  alone passed. On a Mini shared with a swarm, a self-compile or a full suite goes through the
  shared slot (`heavy.sh`).

## Programs outside the repo

- 335 program files compiled (`asm` only) with master's seed and the tip's: 29 differ in exit
  code, every one refused for the line `cat parts = join "" parts`. Nothing else differs.
- **17 live files carry the line** and must lose it before the cron clone moves to this
  compiler: 8 in `ledatic-site/railgen` (`cf_deploy`, `daily_deploy`, `gen_feed`,
  `gen_flywheel_page`, `gen_llms`, `gen_security`, `gen_site`, `update_site`), 8 in
  `rail-plasma` (`d8_test`, `float_bug_test`, `gen_mhd_data`, `neural_mhd_gpu`,
  `neural_renderer`, `neural_mhd_lib`, `_dormant/neural_mhd_v1`, `_dormant/plasma_3d`) and
  `tools/attest/pi_sign_server.rail` in the cron clone (untracked there).
- **Deleting the line is enough**, measured in scratch copies with the line removed: 16 of the
  17 build with the tip's compiler; `neural_mhd_lib` already fails on master (`'predict_grid'
  takes 8 argument(s), called with 7`), and `neural_mhd_rollout` and `neural_mhd_v2` import it.
  None passes `cat` as a value. The beacon's `mhd_beacon.rail` does not carry the line.

## Open

1. **Do not merge #229 or the PR above it until the `cat` lines are gone from the site
   generators.** The daily deploy fast-forwards the cron clone to master at 06:20 and compiles
   the 8 `ledatic-site/railgen` files with whatever is there: with step 4 on master and the
   line still in them, each is refused and the deploy fails that morning. #227 and #228 refuse
   nothing these programs do and can merge now. The beacon is safe either way: its offline
   gate (`RAIL_BIN=<seed> bash gate.sh` on a scratch copy of `rail-plasma`) is 5/5 with the
   cron clone's seed (`0552127b4095`) and with this branch's (`a82bf77ade7d`), and
   `mhd_beacon.rail` does not carry the line.
2. **The order.** Who: the owner. (a) merge #227, #228; (b) delete the `cat` line from the 8
   `railgen` files (and, when convenient, the 8 `rail-plasma` files and the cron clone's
   `tools/attest/pi_sign_server.rail`); check:
   `grep -rn '^cat parts' ~/projects/ledatic-site/railgen` prints nothing; removing it first is
   safe (the 8 build without it under the cron clone's current compiler, measured); (c) merge #229, then this
   branch's PR. After each merge the next PR's diff shrinks to its own commits; rerun its CI if
   GitHub does not.
3. **Step 5**: needs 13 upward names moved in `tools/types.rail` and 29 stdlib import lines, and
   rewrites t506. Who: the owner decides when.
4. **A CI job that shows `cancelled` with zero steps** was never given a runner (five macOS
   jobs at once): `gh run rerun <id> --failed`.

## The gate, as used

Per commit, in a clean worktree: every `run:` line of `ci.yml` that works on a Mac. The core:

```bash
./rail_native run tools/gen_runtime.rail check
git ls-files -z '*.rail' | xargs -0 ./rail_native fmt --check
./rail_native --out-prefix /tmp/tour_check run tools/verify/tour_check.rail
./rail_native test | tail -1
./rail_native --out-prefix /tmp/g1 self && cmp /tmp/g1 rail_native      # seed reproduced
cp /tmp/g1 /tmp/g1c && /tmp/g1c --out-prefix /tmp/g2 self && cmp /tmp/g2 /tmp/g1   # fixed point
bash tools/verify/check_selftest.sh && bash tools/independence/seed_format_gate.sh
python3 tools/fuzz/gc_stress.py --jobs 2 --budget 30
```

## Next command

```
gh pr list --state open --json number,title,mergeStateStatus
```

## 2026-12-21: rebased on master after #231 and #232

The four branches sit on master `7621dbde`. The commit ids, seeds and counts above are the old
ones: the suite is now 592 (#227), 593 (#228), 596 (#229) and 597 (#230). What the merge of the
two lines of work changed, beyond counts and seeds, is under "Fixed" in `CHANGELOG.md`: a
contract's body goes with its function's name, a program that defines `exit` or `write` is
refused, `runtime_c_names` holds the pthread calls, and five tests of 2026-12-20 follow t528.
Two functions with contracts and the same text in two files are one definition only when their
clauses are on the same line of each (the line is part of the message); otherwise t525's rule
refuses the pair.
