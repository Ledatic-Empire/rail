# The toolchain store: site audit (2026-12-18, third review round; re-proved 2026-12-19)

Two adversarial reviews of branch `rattle/pin-store` each found a code site or a claim that no
test held: the suite passed with the site reverted or the claim made false. This audit closes
that class for the branch. For every hunk the branch changes in `tools/` (there is none in
`runtime/`) and every behavioral claim it makes in CHANGELOG, CLAUDE.md, SHIMS.md and comments,
it names the test that fails when the site is reverted or the claim made false. Where none did,
a case was added in a5604fd (t600 to t605, t607, t608 and `tools/verify/tour_check.rail`).

The audit was written on 2026-12-18 and the machine rebooted before it was committed, with one
batch's result not yet written down. On 2026-12-19 every plant below was planted and run again
from nothing (the first run's scripts were lost with `/tmp`), and the Batch column is that
second run. The one batch both runs share plant for plant (A) gave 506/514 both times.

## How it was proved

Each plant is one exact text replacement in a scratch tree made by `git archive HEAD` (HEAD
a5604fd), applied by a script that refuses a replacement matching anything other than exactly
once. The planted tree's compiler was built by the committed seed
(`./rail_native --out-prefix P self`), checked to differ from the seed, copied to `rail_native`,
and the full suite run, one build and one suite at a time through the RAM lock. Plants share a
batch only when each changes a different field of the tests' output, so every plant is read from
its own field in the FAIL text. The committed tree passes 514/514 with the same seed (rc 0), and
the seed is its own fixed point (`cmp` with what it builds from HEAD's source: equal).

P10 and P11 are never planted together: with both gone a compiler routes to its own bytes in the
store and that copy routes again, a chain of processes with no end (read from `pin_route`, not
run). They ran in separate batches (D1, D2).

| Batch | Plants | Suite | Tests that fail |
|---|---|---|---|
| A | P01 P04 P12 P15 P22 P31 P35 | 506/514 | t600 t602 t603 t604 t605 t606 t607 t608 |
| D1 | P10 P17 P24 P26 P27 P34 | 507/514 | t600 t601 t604 t605 and three pin tests (`left=.rail`) |
| D2 | P06 P09 P11 P13 P18 P23 P32 | 506/514 | t600 t601 t602 t603 t604 t606 t607 t608 |
| X1 | P03 P05 P07 P08 P16 P19 P20 P21 P25 P33 P36 P37 P39 P40 | 504/514 | t600 to t608 and `pin_identity_without_usr_sbin_on_path` |
| X2 | P14 P29 P30 | 507/514 | t600 t601 t602 t604 t605 t606 t608 |
| X3 | P28 P40 | 507/514 | t600 t601 t602 t604 t605 t606 t608 |
| H | P02 | no suite | the build: `'system' is not defined`, `self: the source was refused; nothing written` |
| V | P41 P42 P43 | 513/514 | t605 alone (`runs=126:0:tools=2222`, `tag=0:02`) |

Batch V is the final verifier's (2026-12-19): it planted these three beside four audited sites and the
suite's only failures were the audited ones, so the sentence above was false for them. t605 now runs
the restored compiler from the store, compares the four `tools/` files with the tree's and gives the
dry run `--tag mytag`; with the three planted again the suite is 513/514 and t605's fields are as
shown. Before the cases were added t605 printed PASS with all three in place (the verifier's run).

## Sites

| ID | Site (tools/compile.rail unless named) | Reverted to | Test (field) that fails | Batch |
|---|---|---|---|---|
| P01 | `pin_toolchain_ok`: `pin_store_said` on refusal | call removed | t602 (`absent=1:001`, `routed=1:0`, `nostore=1:0`), t603 (`corrupt=1:0`) | A |
| P02 | `foreign system cmd -> int` | removed | the build: `'system' is not defined`, self refused | H |
| P03 | `toolchain_root`: `~/.rail/toolchains` when `RAIL_TOOLCHAINS` is unset | fallback removed | t600 (`home=1:2:0`) | X1 |
| P04 | `toolchain_root`: a relative root made absolute | removed | t600 (`rel=0:0`) | A |
| P05 | `is_hex64` | any non-empty value | t603 (`pin=1:1:0`, the store spoken of for a path) | X1 |
| P06 | `store_state`: the hash check | file present is "ok" | t603 (`corrupt=0:0:1`, the stand-in ran) | D2 |
| P07 | `pin_routed`: the mark is this process's parent | any mark stops a route | t602 (`stale=1:0:0`), t606 (`nested=1`) | X1 |
| P08 | `pin_store_said`: no store to look in | message removed | t602 (`nostore=1:0:0`) | X1 |
| P09 | `pin_routes`: `version` not routed | `version` routed | t608 (unit: `[version]`; `version=0:0:1`) | D2 |
| P10 | `pin_route`: route only to bytes other than this compiler's | `pin_other_stored` dropped | t601 (`self=1`) | D1 |
| P11 | `pin_route`: a routed process never routes again | dropped | t602 (`routed=0:0:1`) | D2 |
| P12 | `pin_route`: each word shell-quoted | unquoted | t606 (`got=2`) | A |
| P13 | `wait_exit`: status to exit code | raw status | t606 (`got=0`), t608 (unit: `[768, ...]`) | D2 |
| P14 | `store_put`: stdlib copied | not copied | t600 (`lib=2`) | X2 |
| P15 | `store_put`: the four `tools/` files copied | none | t600 (`tools=2`), t608 (`x86=0:1:2`) | A |
| P16 | `store_put`: an entry there is never replaced | guard dropped (the rename then fails, with another message) | t604 (`kept=1:0:1`) | X1 |
| P17 | `store_put`: MANIFEST written | not written | t600 (`man=2`), t604 (`verify=1:0`) | D1 |
| P18 | `dispatch_pin`: nothing written when the store refuses | went on | t600 (`ro=0:101`, `toml=1`, `kept=1`) | D2 |
| P19 | `dispatch_pin`: the `kept in the toolchain store` line | removed | t600 (`said=0`) | X1 |
| P20 | `dispatch_pin`: no store at all | store_put with an empty root | t600 (`none=1:0:01`) | X1 |
| P21 | `dispatch_toolchain`: no store | branch removed | t604 (`nohome=0:0`) | X1 |
| P22 | `toolchain_hashes`: names that are a hash only | any name | t604 (`junk=0:01`) | A |
| P23 | `toolchain_entry_ok`: an entry without MANIFEST is bad | passes | t604 (`noman=1:0`) | D2 |
| P24 | `toolchain_add`: an empty file refused | accepted | t604 (`empty=0:0`) | D1 |
| P25 | `toolchain_add`: the no-stdlib note | removed | t604 (`lone=0:10`) | X1 |
| P26 | `pin_in`: the pin tests keep their store beside d | store under HOME=d | three pin tests that list d (`left=.rail`) | D1 |
| P27 | `rail_usage`: the `toolchain` line | removed | t604 (`help=0`) | D1 |
| P28 | `extra_words_refused`: `toolchain` takes its words | refused | t604 (`add=1`) | X3 |
| P29 | `main`: the route | never routes | t601 (`note=0`), t606 (`routed=00`), t608 (`x86=...:0`) | X2 |
| P30 | `main`: `toolchain` dispatched | removed | t600 (`list=1:00`), t604 | X2 |
| P40 | `pin_route`: argv[0] is the stored path | `exec -a rail_native` | t601 (`got=1`, `run=1 error(s) found`: the routed build finds no stdlib) | X1, X3 |
| P31 | `linux_wants_system`: only where `_system` is called | any program not defining it (the third review's plant) | t607 (`no:yes:yes`, `lus_p` has `T _system`) | A |
| P32 | `build_linux`: links `linux_system.s` when wanted | never | t607 (`lus_f`: undefined `_system`) | D2 |
| P33 | `tools/linux_system.s` | deleted | t607 (`lus_f`), t600 (`tools=2`) | X1 |
| P34 | `publish_seed.rail`: every upload's status counts | flag removed | t605 (`binfails=1:11120`: it says published) | D1 |
| P35 | `publish_seed.rail`: an asset there is not uploaded again | check removed | t605 (`have=0:10030`) | A |
| P36 | `publish_seed.rail`: a missing release is made | never made | t605 (`create=0`) | X1 |
| P37 | `publish_seed.rail`: refuses outside the repository root | check removed | t605 (`root=1:0`) | X1 |
| P39 | `publish_seed.rail`: unknown words refused | accepted | t605 (`usage=0`) | X1 |
| P41 | `store_put`: the stored compiler is made executable (a downloaded asset is 644) | `chmod 755` removed | t605 (`runs=126:0`: the routed compiler cannot be run) | V |
| P42 | `publish_seed.rail`: the support tar holds the four `tools/` files | the list emptied | t605 (`tools=2222`) | V |
| P43 | `publish_seed.rail`: `--tag TAG` reaches the printed commands | the tag made a constant | t605 (`tag=0:02`) | V |
| S1 | SHIMS.md, the Linux row back to 40,746 bytes | | tour_check: the row named, exit 1 | scratch tree |
| S2 | `tools/linux_system.s` one byte longer, SHIMS.md unchanged | | tour_check: the row and the headline named, exit 1 | scratch tree |
| S3 | SHIMS.md says its recount command lists 44 files, 12 uncounted (it lists 45, 13) | | tour_check: `should say "That listing shows 45 files, 13 more than are counted here"`, exit 1 | scratch git tree |
| S4 | one more `.s` fixture tracked, SHIMS.md unchanged | | tour_check: `should say "That listing shows 46 files, 14 more ..."`, exit 1 | scratch git tree |
| (count) | the `/514 tests passed` literal against the documents | | tour_check (check 5, existing) | not planted again |

## Claims and what holds them

| Claim (where) | Held by |
|---|---|
| The store is `~/.rail/toolchains/<sha256>/rail_native`, `$RAIL_TOOLCHAINS` when set (CHANGELOG, CLAUDE.md, usage) | t600 (`home`, `pin`, `rel`) |
| Beside it `stdlib/`, `tools/`'s four files and MANIFEST (CHANGELOG, comment) | t600 (`lib`, `tools`, `man`), t608 (x86 and linux from the store) |
| `pin` deposits first and pins nothing when it cannot (CHANGELOG, CLAUDE.md) | t600 (`ro`, `kept`, `none`) |
| A compile, `run`, `asm`, `x86`, `linux`, `deploy`, `self` under another compiler's pin route (CHANGELOG, comment) | t601, t606 (compile, `run`, `asm`), t608 (`x86`, `linux`, and `pin_routes` in process for all seven and the seventeen that do not) |
| Hash checked just before it runs; an entry that does not hash to its name is never run | t603 (`corrupt`) |
| argv[0] is the stored path, so it reads the stdlib stored beside it | t601 (only the store's stdlib is left), P40 |
| stdin, stdout, stderr and the exit status pass through | t606 (`in`, `args`, exit 7), t601 (the note on stderr), t608 (`wait_exit`) |
| Absent refused with the whole hash, the store path and the restore | t602 (`absent`) |
| A value that is not 64 lowercase hex names no path | t603 (`pin` lines) |
| The route mark names one process | t602 (`routed`, `stale`), t606 (`nested`) |
| `toolchain list`, `add` and `verify`; append-only | t600, t604 |
| `publish_seed.rail`: dry run prints and runs nothing; `--publish` fails on any failed upload, skips an asset already there, makes a missing release | t605 (`rel`, `dry`, `binfails`, `allgood`, `have`, `create`, `root`, `usage`) |
| The Linux build links `linux_system.s` only into a program that calls `_system` and does not define it, so no other Linux program changes (CHANGELOG, SHIMS.md, the file's header) | t607 (three programs; `aarch64-elf-nm` lists `t _system`, `T _system`, nothing) |
| SHIMS.md's rows and headline, and how many files its recount command lists | tour_check check 6 (S1 to S4; the listing's count only in a git checkout, which CI's is) |

## Found by this audit's second run

- **SHIMS.md said "eleven files only tests and verifiers read" and named twelve** (ten
  `tools/test/link_*.s`, `tools/independence/exit42.s`, `probe64.c`), a number a5604fd added and
  nothing measured. It now says how many files the recount command lists and how many no row
  counts (45 and 13), and tour_check measures both (S3, S4).
- **The first run's batch D had no recorded result** (its column said "D: see below" and nothing
  followed). It listed P10 and P11 together, the one pair that cannot share a batch (see above).
  Both are held, each in its own batch.

## Not held by a test, said so

- **The Linux `_system` has never run on Linux.** Its wait status, `-1` and exit 127 are read
  from the code, not observed. Next: the owner runs one `foreign system` program on fleet0
  (`./rail_native linux p.rail`, copy `/tmp/rail_linux` over, run it, compare with macOS).
- **A foreign function is not a value, on any target.** `ap system "exit 3"` (with
  `ap f x = f x`) emits `adrp x1, _system@PAGE` and no `bl _system`. On Linux `ld` then says
  `undefined reference to `_system'` (the second review's finding); on macOS the in-process
  linker refuses the same program (`link: unresolved symbol _system at text offset 144`,
  measured 2026-12-19 on a5604fd). So it is not a gap in `linux_wants_system`: linking the
  routine for that reference would build a program that calls a C function as a Rail closure.
  A direct call and a tail call (`go c = system c`) both emit `bl _system` and link. Next: a
  compile error that names it (wrap it: `\c -> system c`), its own change on master.
- **t607's `linux_wants_system` half runs in process**, so on master's seed that half is the
  new compiler's own answer, as the CHANGELOG says; its ELF half needs aarch64-elf-binutils and
  says so where they are missing (CI's macOS runner: checked on the assembly alone).
- **The dry run's refusal to call `gh` was not planted.** A plant that makes the dry run publish
  would reach the real `gh` in t605's first run, which has no stand-in on PATH. t605's `dry`
  field holds it with the stand-in first on PATH.
- **Performance** (CHANGELOG): the running compiler compared by `cmp` and hashed once; 0.52 s
  against 0.48 s and 0.85 s, about 8% on the pinned path. Measurements of 2026-12-18, not gates,
  and not measured again on 2026-12-19.
- **`store_put`'s two race branches**: a source that changes while copied, and a rename that
  fails with no entry there. Neither can be forced from the suite without a hook into the copy.
- **`print 42`'s Linux ELF is byte-identical to master's**: measured again 2026-12-19 (`cmp`
  equal with what origin/master cd15efd's seed builds, 95,480 bytes, no `_system` in
  `aarch64-elf-nm`); the suite holds the cause (no `_system`), not the bytes.
- **"t600 to t606 each fail on the old seed"** is the first round's measurement and was not
  re-run here.
- **Which uncounted files SHIMS.md names** is prose; tour_check holds their count, not the names.
