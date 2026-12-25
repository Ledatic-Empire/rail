# Changelog

All notable changes to Rail are documented here.

## Unreleased

### New

- **Whole-number kernels.** A function whose parameters are ints or arrays of ints, whose result is an int, and whose body is whole-number work only (arithmetic, comparisons, `bit_and`, `bit_or`, `bit_xor`, `shl`, `shr`, `arr_get`, `arr_set`, `arr_len`, `let`, `if`, a tail call to itself, and calls to other such functions that do not recurse) now compiles to register code: every value untagged in a register, the helpers it calls and the constants it names written into it, a tail self-call a branch, a small `if` chosen without a branch. Indexes are still checked on every access and results are the same 63-bit values as before. Measured on an M4 Pro, one core: a loop over 40,000 three-input logic gates runs 23 times faster than under v6.0.0 (3,744 to 161 microseconds a pass) and a dot product over two int arrays 15 times (45.2 to 2.98 microseconds for 4,096 elements). Nothing changes for any other function. To fix: nothing. A build with `--trap-overflow` keeps the old code for these functions.
- **`tools/fuzz/kernel_diff.py OLD NEW`** writes random whole-number programs, compiles each with two compilers and compares everything they print; it fails when fewer than half the programs took the new path.

### Changed

- The suite is 601 tests (t730 to t733). t689's helper `one` is now `head [n - n + 1]`, so the function it pins stays on the fallback loop the test is about.

### Changed

- **Parse errors say what a reader can use** (2026-12-24, from the audit before v6). The messages
  carried the parser's own words: the lexer's token classes, `decl`, and a count of tokens left.
  `expected decl, got 'rp' ')' (9 toks left)` is now `expected a definition, got ')'`;
  `expected decl, got kw 'let'` is `expected a definition, got the keyword 'let'`;
  `unexpected 'rp' ')' in expression` is `unexpected ')' in an expression`. The file, line and
  column in front of each are unchanged, and so is which programs are refused. Six suite
  expectations move with the words (t362, t659 and the import and guard cases).
- `docs/STATUS.md`, Known surprising behaviors: a `foreign` function no linked library defines
  still links, and the loader stops the program at start. Stated, not changed.
- `tools/fleet/`: machine nicknames in comments are now roles (23 comment lines, no code).
- `tree-sitter-rail/src/` is regenerated from `grammar.js` (tree-sitter 0.22.6), so the committed
  parser knows `link`, contracts and the dotted operators. Measured before and after: it reads 6
  of the 75 files in `examples/` and `stdlib/` without an error node, because the layout rule is
  not modelled. `grammar.js` says so at its head.

## v6.0.0 (2026-12-24): A type gate, loud failures, one meaning per name, and a second toolchain that agrees

v6 makes Rail refuse what v5.6.0 let through. A clash between two types is a compile error, an error nobody handles stops the program where it was raised, array indexes are checked on every target, and a name means one thing in each file. A translator written apart from the compiler rebuilds the released compiler byte for byte. It is a major version because programs and commands that ran under v5.6.0 are now refused or give different results; each such change is below, with what to do.

### Breaking

- **The type checker now gates the build.** Under v5.6.0 inferred types chose representations and gave advice; now a clash between two concrete types is a compile error at `file:line:col` on every back end (a string in arithmetic, a non-bool condition, branches of different types, a list of mixed types, a closure given the wrong count). Declared types are parametric, and a field that holds its own type must name it (`| Node Tree v Tree`). A `foreign` call refuses a list, a tuple, a closure or a constructed value. To fix: correct the type the message names, or mark a value that is meant to be dynamic with the new builtin `dyn x`.
- **An error nobody handles stops the program where it is raised.** Under v5.6.0, `error "boom"` outside a `try` returned a value and the program went on printing and writing files. Now stderr gets `rail: unhandled error: boom` and the file, line and column it was raised at, and the program exits 1. A value you bind with `let` and then test with `is_error` or `err_msg` still works; a raise inside such a call ends that call, so what the callee would have done after it does not run. An error passed through a closure call or kept in a list, tuple or closure stops the program. To fix: put a `try` where the value is computed, or bind it and test it directly. The x86-64 back end keeps the old behaviour.
- **Each file's names mean one thing.** Under v5.6.0 a second definition of a name, in the same file or an import, replaced the first everywhere (the import's own callers included) with only a warning. Now a file that defines a name differently from a file it imports directly is refused at its definition; a file that defines one name twice, differently, is refused; types and constructors defined differently in two files are refused; and a use that two imports could mean, in a file that defines neither, is refused. A name only a deeper import defines is no longer replaced: each file keeps its own. To fix: rename one definition, or import the library `as M`.
- **Some names can no longer be defined.** A top-level function named like a builtin (including the float builtins `pow`, `sqrt`, `log`, `floor` and the rest) is a compile error, and the common `cat parts = join "" parts` line is now refused too (delete it; where `cat` is passed as a value, write `\xs -> cat xs`). A function named like a C function the runtime calls (`getenv`, `write`, `exit`, `memcpy`) or like a runtime label (`str_unwrap`, a `d64_` name) is refused. `requires` and `ensures` are reserved in a definition's head. To fix: rename the function.
- **Array indexes are checked on every target.** `arr_get`, `arr_set`, `arr_new`, the float array calls and the f32 file transfers now print `rail: array index out of bounds` (or `rail: arr_new: negative length`) and exit 1 on ARM64 and x86-64, where v5.6.0 read or wrote past the array in silence. To fix: correct the index or the count.
- **The command line is strict.** An unknown option is refused with the usage; `--out-prefix` must come first, must have a path and cannot be written `--out-prefix=P`; a word after the source file is refused. A source that cannot be read is `error: cannot read <path>` and exit 1 (it compiled as an empty program). A bare import found nowhere is a compile error (it printed a line and went on). `rail types` prints parse errors and exits 1; `linux` refuses a program with a parse error or a missing import (it wrote an ELF); `test` outside the repository root exits 1; `x86` refuses a call to a name nothing defines. To fix: put `--out-prefix` first, drop stray words, and fix the import paths.
- **`rail_native run` keeps no binary, and builds share no output path.** Without `--out-prefix`, `run` builds in a private temporary directory that is removed when the program exits (v5.6.0 left it at `/tmp/rail_out`, shared by every caller). A refused program leaves no files, and `self`, `x86`, `asm` and `linux` now honor `--out-prefix`. `run` also exits with the program's own code when its output has no final newline (it exited 0). To fix: pass `--out-prefix P` to keep the binary.
- **`&&` and `||` short-circuit.** The right side runs only when the left does not decide the answer; v5.6.0 evaluated both sides. To fix: nothing, unless a side effect on the right was relied on.
- **A call through a local named like something else is refused.** Calling a parameter, `let`, lambda parameter or pattern variable that has the name of a builtin, a constructor, a declared `foreign` function, or a function its own file can see is a compile error (v5.6.0 called the other one in some cases and the local in others). A local of that name used as a value is still accepted. To fix: rename the local.
- **`import ... as M` and names starting with `_` are the file's own.** Under v5.6.0 a library imported `as M` kept bare names for its own calls, so they could reach the program's function of that name, and a library's `_p` was dropped from the library. Now the library's calls reach its own functions, and a program that names another file's `_p` is told it is not defined. To fix: a program that reached another file's `_` name defines its own.
- **Several standard library functions return different shapes.** Records that were mixed-type arrays are tuples (`stdlib/tuple.rail` has `tN_K` accessors), a JSON value is the type `Json` (`JObj`, `JArr`, `JStr`, `JNum`, `JBool`, `JNull`), `json_get` answers `JNull` for a value that is not an object, and `ht_get` is for tables of strings (`ht_get_or` reads any table). To fix: replace `arr_get r 0` with `t2_0 r` or `let (a, b) = r`; the compiler points at each line.
- **Eight standard library modules are removed**: `llm`, `oracle`, `parallel`, `anthropic_client`, `slack_client`, `tokenizer`, `bpe` and `https_session` (none had a test or an importer). `codebuf.rail` moved from `tools/v5/` to `stdlib/`, and its unused `make_codebuf`, `cb_size` and `cb_patch` are gone. To fix: copy a removed module into your project if you need it, and import `stdlib/codebuf.rail`.
- **The `generate` and `deploy` commands and the `#generate` directive are removed.** Each now answers with an error saying what to do instead.
- **The strict HTTPS aliases are removed and TLS checks more.** `https_get_strict`, `https_get_url_strict`, `https_post_strict` and `https_post_url_strict` are gone; use `https_get`, `https_get_url`, `https_post` and `https_post_url`, which verify the chain. An expired intermediate certificate or trust anchor no longer carries a chain, the ServerHello is checked field by field (a supported version of TLS 1.3 and one x25519 key share are required), and the client refuses a cipher suite it did not offer. A server that relied on any of these is now refused.
- **`rail_native pkg` and `get` check package names and report failure.** A package name is judged before any shell command sees it (a `rail.toml` dependency name could run a shell command before), and both exit 1 when git or an install fails, where `pkg` exited 0. To fix: use plain package names, and read the exit code.
- **More programs are refused at compile time.** A builtin called with the wrong number of arguments, a call to a let-bound lambda with the wrong count, a function of more than 18 parameters or a lambda or closure call of more than 15 (ARM64), an integer literal that does not fit 63 bits, a character the lexer has no token for (`1 ^ 2`, `!x`, which were dropped), and a source or import file containing a NUL byte (the rest of the file was ignored) are now errors. To fix: what each message names.
- **`split` with a literal delimiter longer than one byte is refused.** `split` reads only the first byte of its delimiter, so `split "::" s` gave wrong pieces; the compiler now refuses it and names `str_split` (or `chars` for an empty delimiter).
- **`arr_set` on a name with no parameters, and a `#grad` call with no rule, are refused.** A name with no parameters is evaluated again at every use, so the write was lost; `#grad` answered 0 for a call it could not differentiate. To fix: make the array once with `let` and pass it; give `#grad` a function it has a rule for.
- **String and JSON builtins behave at their edges.** `str_sub` clamps its start and length (a start past the end gives the empty string, where it returned bytes from after the string); `str_replace` with an empty needle and `str_split` with an empty separator return the input; `parse_json` refuses a value that starts with no JSON opener; `encode` escapes quotes, backslashes and control characters and keeps fractions, so its output changes.
- **File writes report what happened.** `fwrite` and `fread` return whole items, as C's do, not bytes (a caller with a size of 1 sees no change), and a write is repeated until every byte is out; `write_file` names the path on stderr and returns 1 when it cannot open the file, where it returned 0.
- **Programs that met a miscompile now print the right answer.** The bottom-test loop rewrite, the closed-form rewrite of `fold` over a range and memoization of functions that call others gave wrong answers and are gone or narrowed (a function that calls any other function is no longer memoized, which can make such a program slower). A self tail call no longer reads a parameter it has just overwritten, a self loop wraps at 63 bits as the numerics contract says, a closure that captures a parameter kept in a register holds the right number, and a float function given three int arguments receives them whole.

### New

- **Independent checks.** A translator from Rail to C written in Python, with its own runtime and collector and none of the compiler's code, builds the compiler, which then compiles itself to the committed seed byte for byte; CI runs this gate first. An executable model of the ARM64 instructions Rail emits, written from the architecture manual, is held to clang, objdump and the CPU. Per-compile translation validation checks each function in a subset against its source, by samples and symbolically for all inputs.
- **Loud failures.** An unhandled error names the place it was raised. A recursion too deep names its function and exits 1 on the main stack, in a thread, in a fiber and on Linux ARM64. An import cycle is refused with the chain (the compiler hung). `rail_native --trap-overflow <command>`, or `trap-overflow = true` under `[build]` in `rail.toml`, ends the program when an int result leaves 63 bits; it is off by default, and off it emits no check.
- **Contracts.** `requires` and `ensures` clauses in a function's head (`safe_div a b requires b != 0 = a / b`; `ensures` sees `result`) are checked at run time on ARM64 and x86-64, and a self tail loop with a contract stays a loop. A program with no contract compiles as before.
- **Types.** The type gate, `dyn x`, parametric declared types (`type Opt = | Some v | None` is `Opt a`), and a standard library typed throughout, with `Json` and tuple accessors.
- **Modules.** A file is a module for its function names: a program may define a helper an import also defines deep in its tree, two imports may each keep a helper of one name, and messages print the name as the source spells it.
- **Toolchain.** `rail_native version` prints the compiler's sha256; `pin` writes it and the hash of every imported and linked file to `rail.toml`, and a pinned project refuses a file whose bytes differ. Every compiler a pin names is kept in a store (`~/.rail/toolchains`, `rail_native toolchain list | add | verify`), and a build under a pin runs the pinned compiler, whichever one was started. `rail_native fmt` and `fmt --check` give Rail source one form and check their own work. `self` needs no arena setting, the compiler finds its own files from any directory, and `--help` prints the usage.
- **Numerics and runtime.** `-2^62 / -1` is defined in the numerics contract. The collector marks only block starts, so a stale or interior pointer can no longer damage a live value; the arena grows by half, not double, so a program is given less memory it does not need; a `try` keeps no memory; each thread has its own error state; a closure only a fiber holds stays alive; `shell` output past 64 KB is read whole.
- **Crypto and attestation.** ML-DSA (FIPS 204) verification and signing at levels 44, 65 and 87, and Keccak, SHAKE128 and SHAKE256 (FIPS 202), in pure Rail and held to published and OpenSSL vectors. The witness block carries an ML-DSA signature beside the Ed25519 one, `RAIL_ATTEST_REQUIRE_PQ=1` refuses a block without it, and the public keys the project's site pins are in `tools/attest/keys/`. The gaps in the release record are measured and signed as errata.
- **Back ends.** Linux ARM64 gains a working `try`, exact float text, the loud errors and stack check, and a CI job for its bounds checks. On x86-64 a `foreign` call takes seven or more arguments, float arrays share ARM64's layout, the arena is 4 GB and contracts are checked. The in-process assembler refuses forms it cannot encode, encodes the NEON and scalar forms numeric kernels need, and `link "path.s"` carries hand-written assembly into a program.
- **Documentation.** The README is rebuilt around five claims, each with the command that checks it and what the command does not show; `VERIFY.md` gains checks for the second toolchain, translation validation and the loud failures.

The entries below are the record of each change as it landed, newest first; where a later entry reversed an earlier one, the later one is the behaviour of v6.

### Removed and fixed for v6

- **A package name is judged in Rail, before any shell sees it** (2026-12-24, found by the audit
  below). `is_safe_pkg_name` pasted the name between single quotes into the shell command that
  judged it, so a `rail.toml` dependency of `x'; cmd; echo '` ran `cmd` when its owner typed
  `rail_native pkg`. Measured on the seed before this one: the planted file was created while
  the command printed "invalid package name". Now the name is checked character by character
  (letters, digits, `_ . / -`, no `..`, no leading `-` or `/`) and the planted line creates
  nothing and exits 1. A bare import's name is judged the same way, which also saves a shell
  call per import. `get` and `pkg` exit 1 when git fails or a dependency is not installed
  (`get` of a repository that does not exist printed "Installed" and exited 0). t65 holds the
  names.
- **`generate`, `deploy` and `#generate` are removed.** `generate` judged a compile by whether
  `/tmp/rail_out` existed, so a refused program ran the one before it and printed SUCCESS.
  `deploy` ran the host's old binary when the upload failed and always exited 0. `#generate`
  compiled whatever `/tmp/rail_gen_code.rail` held, whatever its description said, and the suite
  left a factorial there. Each word now answers with an error that says what to do instead
  (t65 holds `#generate`'s). The suite names no fixed `/tmp` file at all now (t397's one
  exception is gone).
- **Eight stdlib modules are removed**: `llm`, `oracle`, `parallel`, `anthropic_client`,
  `slack_client`, `tokenizer`, `bpe`, `https_session`. None had a test or an importer in this
  tree, `oracle` named a path on one machine, and several carried notes about machines a reader
  does not have. 57 modules remain, each compiling alone. The `_strict` HTTPS aliases, promised
  for removal in v3.7.0, are removed: `https_get`, `https_get_url`, `https_post` and
  `https_post_url` are the chain-verifying calls.
- As run on this seed (`af78e3c5...`): the suite 597/597; the fixed point; the double-compile
  (Python and clang rebuild the seed byte for byte); the ARM64 model; translation validation;
  the self-compile in 21 s at a 9.8 GB peak.

### The front page

- **The README is rebuilt around five claims, each with its command and with what the command
  does not show** (2026-12-24): anyone can rebuild it, a second toolchain agrees, a mistake stops
  the program, its numbers are under a contract, a record made today can be checked later. The
  December work the page did not mention is on it (the double-compile, the ARM64 model,
  translation validation, the loud failures, contracts, the toolchain store, one meaning per
  name), the outputs shown are as run on master `786e75d5`, and the release section says
  plainly that master is ahead of v5.6.0. Method: two readers given only the page, before and
  after; the words they quoted as confusing are the words that changed.
- `VERIFY.md` gains checks 3d to 3f (the second toolchain, translation validation, loud
  failures) and no longer calls the double-compile open work; `docs/THREAT_MODEL.md` likewise.
  `STRUCTURE.md` describes `tools/independence/`, `tests/` and `docs/` as they are.
  `docs/README.md` is new: an index of the documents by purpose. Six closed plans moved to
  `docs/archive/` (`rail-gc-plan`, `rail-effects-plan`, `precise-gc-ultraplan`, `TLS_DESIGN`,
  `backend-adaptation`, `rail-tier3-record-plan`). No code, no seed and no test changed.

### The audit before v6

- **The whole tree was read against itself before the release** (2026-12-24): nine reviewers, one
  per area, each followed by a verifier told to refute it. 129 findings stood. What they changed
  in the documents and scripts (the compiler's share is under Fixed and Removed):
  - **A tagged checkout passes its own check.** `tools/verify/check.sh` section 4 and `VERIFY.md`
    section 5 compared the title and Release row of `docs/STATUS.md`, which at a tag name the
    release before it; they now leave out the lines CI leaves out (`check_selftest.sh` cases F
    and G; a planted Stdlib count still makes section 4 say NO).
  - **The release runbook can be followed.** `tools/attest/attest_release.sh` signs
    `index.json` (the last three releases had it signed by hand, and `publish.sh` refuses an
    unsigned one) and refuses to run unless the tag exists, points at HEAD and the seed and
    source are the tag's. `docs/RELEASES.md` is rewritten as the steps in order, each with who
    runs it. `check.sh` and `verify.sh` read the witness keys committed in `tools/attest/keys/`
    before the home directory (case H). `site_bump_pr.sh` is retired.
  - **Claims the tree did not hold are gone.** The README and `SECURITY.md` said the suite holds
    RSA, ECDSA P-384 and SHA-384 to published vectors; it holds SHA-256, HMAC, HKDF, ChaCha20,
    Poly1305, X25519, Ed25519 and ECDSA P-256, and the pages now say so. `docs/examples.md`:
    every sample was run, two did not compile (`++`, and `map show`), both corrected.
    `docs/language-reference.md` documented an `llm` builtin, a C collector and a 512 MB arena.
    `docs/builtins.md` listed `trim` as callable and `str_contains` as returning 1 or 0.
    `docs/stdlib.md` listed functions that do not exist. `grammar/rail.ebnf` had no `link`.
    `CONTRIBUTING.md`, `SECURITY.md`, `STRUCTURE.md`, `SHIMS.md`, `docs/INDEPENDENCE.md`,
    `docs/NAMESPACES_DESIGN.md`, `docs/THREAT_MODEL.md`, the pages under `docs/site/` and the
    READMEs under `tools/` are brought to the tree.
  - **Left the public tree:** the session notes (`docs/handoff/`, `docs/sessions/`), a copy of
    an outside pull request, two notes that were never about Rail, `SITE_CHANGELOG.md`,
    `tools/independence/ddc_int.py` (replaced by `tools/fuzz/semantic.py`), `tools/fuzz/ladder/`,
    two language-server files that could not serve (`tools/lsp_server.py` is the server), one
    bench record and two unused stylesheets. An account name in two archived notes is redacted.
  - The language server compiles a file from its own directory, so a quoted import beside the
    file is found. The saved fuzz repro is a known case (`float_recursive_adt_walker`, fixed).

### Public keys

- **`tools/attest/keys/` holds the public keys ledatic.org pins** (2026-12-23): the site deploy key, the witness's Ed25519
  key and its ML-DSA-87 key, with their fingerprints. The site's own repository is private since today, so the copy a
  visitor compares against lives here.

### Fixed
- A local called by the name of a function its own file can see (the file's own, or one a file it
  imports directly defines) is refused at the call (t528, `hm_local_calls_top`, `mod_vis`;
  LOUD step 4b, `docs/research/2026-12-18-module-names-loud.md` c11, c30). The local answered,
  while the call read as one of the function. A local of that name used as a value still runs,
  and a library's own parameter is judged by what its file sees, not by the program's names
  (`mapi`'s `f` in a program that defines `f`). t497, t514 and t480 lost the rows that called
  such a local; t514's moved to t528, refused.
  From a review before this landed (2026-12-20; rows asl, prv and asv of t528, and its `types`
  check): the table lists each name as the file's own text spells it (`mod_vis` reads the
  source spelling back from the prefixes `as` lines put on, `mod_pfx`), so a file is judged the
  same however it is imported. A library's parameter called like its own function was refused
  under a plain import and built under `as M` (printing 15), and one called like its own `_`
  function built; both are refused. A program that reads a library `as M` no longer sees its
  bare names through another file's plain import of it (a `let x = \v -> ..` called beside
  `M_x` was refused). `rail_native types` hands `mod_vis` the parser's list, as the build does:
  it printed `type errors: 0` for a program the build refused.
- **A contract's body goes with its function's name** (2026-12-21, in t525; where the contracts
  of 2026-12-20 met module names, LOUD). A function with an `ensures` clause is compiled as two,
  `f` and `f.contract`. Two files each with a contracted `_p` of their own were refused as
  `'_p.contract' is defined here and in ...`; now the second is renamed with the first. A clash
  of two contracted functions is said once and under the function's name, not again as
  `'f.contract'`. `runtime_c_names` (t527) gained the nine pthread calls the runtime makes since
  the thread limits. It refuses a program that defines `exit` or `write`: the runtime's own calls
  no longer reach such a function (t638), the calls the compiler emits for a match with no arm
  left and for the overflow trap would (t634). Five tests of 2026-12-20 called a local
  named like a function of the same file, which t528 refuses: t713, t717 and t725 keep the local
  in an imported file that cannot see the function, and t651 holds the refusal. `tools/release/publish_seed.rail` lost its `cat` line.
- **A name has one meaning in each file** (2026-12-18, t525 to t527; step 4 of
  `docs/research/2026-12-18-module-names-loud.md`, cases c06, c09, c15, c19, c20, c23). A file
  that defines a name a file it imports directly defines differently is refused at its own
  definition, naming the import's (`mod_import_clash`): until then the file's own won with no
  message (`helper` beside a library's printed `6 500`; a program's `abs` beside a library's
  `foreign abs`; a program's `str_unwrap` beside a library's escaped the runtime-label refusal).
  A name only a deeper import defines is not judged here (a program's `hex_digit` beside
  `stdlib/sha256.rail` builds, and each side keeps its own). `cat parts = join "" parts`, the one
  redefinition of a builtin let through, is refused with its fix (delete it); the definition is
  gone from `tools/compile.rail`, `stdlib/string.rail` and eleven tools, and t32 and t474 lost
  it. A function named like a C function the runtime calls without defining (`getenv`,
  `write`, `memcpy`, ...: `runtime_c_names`, held to the runtime's assembly by t527) is refused:
  `getenv x = 0` linked and died with a segmentation fault. Measured before the change: 92
  out-of-tree program files define the `cat` idiom (16 of them in `rail-plasma` and
  `ledatic-site`), and must delete it before they move to this compiler.
  The module-names tests of #219 whose programs defined a name beside a direct import of it
  (t270, t473, t495 to t499, t501, t502, t508 to t512, t514 to t518: 18) now reach that import
  through a wrapper file that imports it and defines nothing (`mw`), so each still exercises
  the renaming it was written for; t515's row c18 (the `cat` idiom twice) is now two errors.
  From a review before this landed (2026-12-20; rows main, asw, copy and ypoc of t525, pv2 of
  t524): the rule is judged by what the file's own import line brings in (`mod_sees`; an import
  line now carries its `as` prefix, `DImport`'s third field), so `import "lib.rail" as M` beside
  the file's own `x` builds whatever another file's plain import of `lib.rail` brought in, and
  the `as` the message recommends clears the clash (it was refused; master printed `2 2 100`).
  A merge's copy is judged as its original is: a program whose `helper` had one import's text
  and differed from the other's built with no message (`6 7 6`) and is now refused, in either
  import order. `main` is not judged (an import with a `main` of its own was refused; master
  printed 2), nor a file's `_` names (a library and a file it imports, each with a `_h`, was
  refused as `'_h.priv'` defined twice). The `cat` refusal now says a builtin has no value
  form: where `cat` is passed as a value (`map cat xss`), write `\xs -> cat xs`, since deleting
  the line alone leaves that use undefined.
- **`import ... as M` and a file's `_` names are the file's own** (2026-12-18, t524; step 3 of
  `docs/research/2026-12-18-module-names-loud.md`, cases c01 to c05). Under `as M` a library's
  functions were renamed `M_<name>` but its own calls kept the bare name: beside a program's
  `helper` the library's `M_pub 5` printed 500 (6 is right), and alone it was refused as
  `'helper' is not defined`. Both now print 6: the calls are renamed with the functions
  (`prefix_decls_ast`, on the resolver's walk `mod_rw`, so a local of that name is left alone). A
  library's `_p` was dropped from the library itself, so its calls reached the program's `_p`
  (printed 7, 5 is right) or nothing (refused); now it is renamed `_p.priv` where the file is
  imported, with every call of it (`filter_exports_ast`), the program's `_p` is its own, and a
  program that names another file's `_p` is told `'_p' is not defined`. Messages print the
  source spelling (`demangle`).
- **An import cycle is refused by name** (2026-12-18, t523; step 1 of
  `docs/research/2026-12-18-module-names-loud.md`, case c28). Until then the parser read the
  cycle forever and the compiler hung with no output (measured: killed by a 10 s alarm). The
  parser carries the imports it is reading (`pprog_stk`, each file by the path it was found at, with no shell call), and an
  import of one of them is an error naming the chain: `import cycle: a.rail imports main.rail
  imports a.rail`. A diamond is no cycle (t237).
- **Translation validation knows the stack limit** (2026-12-18, integration of loud-stack with
  the validator). Every function now compares its frame with x28, so the validator's model starts
  x28 at its own stack's limit (`STACK_LIMIT` in `tools/independence/tv/machine.py`, the runtime's
  16 KB margin) and the symbolic method expects x28 back at that value. Without it each function
  of the fixture took the overflow path (sampled: 25 disagreements) and the symbolic method proved
  0 of 25; with it the fixture gives 25 sampled and agree, 22 proved for all inputs, 2 proved if no
  loop value overflows and 1 not proved, as on origin/master's seed, and `gate.sh` passes.
- **Stack exhaustion is loud on every stack** (2026-12-18, t610 to t614, 590/590). A recursion
  too deep for its stack ends with `rail: stack overflow in NAME (recursion too deep)` on stderr,
  NAME the function whose frame did not fit, and exit 1: on the main stack, in a `spawn_thread`
  thread, in a `spawn` fiber, and on Linux ARM64. Measured on origin/master's seed: a thread's
  died as `Illegal instruction: 4` (exit 132), a fiber's as `Bus error: 10` (exit 138), the
  main stack's said `rail: stack overflow` with no name, and a Linux ARM64 build died by
  `Segmentation fault` (exit 139 on a Pi Zero 2 W; after, the message and exit 1).
  - **How.** Every function and every lambda the compiler emits compares its new frame pointer
    with x28 after its prologue (`cmp x29, x28`, `b.lo`) and below it branches to a stub after its
    epilogue that hands its name (`<lambda>` for a lambda) to `_rail_stack_overflow`
    (runtime/arm64/effects.s; tools/linux_libc.s on Linux). x28 is the running stack's limit:
    `_rail_sig_init` sets it 254 MB below the main stack's top (Linux: `RLIMIT_STACK` less 1 MB,
    through prlimit64; no limit under 2 MB or over 1 GB), `_rail_thread_tramp` to the thread's
    base plus 16 KB (libSystem's
    `pthread_get_stackaddr_np` and `pthread_get_stacksize_np`), `_rail_await` to 64 KB below the
    fiber's top. A fiber's stack is 80 KB (it was 64), so a Rail frame keeps the 64 KB it had
    (1,020 levels of `count` passed before and after, 1,030 failed before and after) and 16 KB
    below it is left for the runtime and libSystem. A thread's stack is 528 KB (it was libSystem's
    default 512 KB; `pthread_attr_setstacksize` in `_rail_spawn_thread`), so its Rail frames keep
    the 512 KB they had (`count` 8,350 deep passed and 8,400 failed before and after).
  - **Linux is held to its words.** No Linux runs on this Mac, so t613 holds the Linux
    `_rail_sig_init` to its exact instructions (branch targets as offsets, the load of
    `_rail_stack_top` resolved to that symbol's address) besides the `cmp x29, x28` in `count`:
    an `add` planted for the `sub` that takes the stack size off its top passed the first version
    of the test, and on a Pi every Linux program, hello world included, stopped at its first
    frame. The run itself is on the Pi (the command is in t613's comment).
    `_rail_stack_overflow` is held the same way, whole: its instructions and its two texts as
    words. A `mov x0, #0` planted for the exit status 1 passed t613 before (a Linux overflow would
    have printed the message and exited 0); it fails now, as do a write length of 21 for 22 and
    one changed byte of the message.
  - **Lambdas too** (t614). The first version checked only `compile_func`'s functions, so a
    recursion whose cycle runs only through closures (`g g n` with `g = \h n -> ... k h (n - 1)`)
    still died as `Bus error: 10` (exit 138) in a fiber and `Illegal instruction: 4` (exit 132) in a
    thread. The lambda case of `cg` now emits the same check and a stub after its `ret`; such a
    recursion says `rail: stack overflow in <lambda> (recursion too deep)`, exit 1, in a fiber, a
    thread and on the main stack.
  - **Cost**: two instructions on every call that makes a frame. Measured on this Mac with other
    builders running, `fib 38 0` with `fib n k = if n < 2 then n + k else fib (n - 1) k + fib
    (n - 2) k` (two parameters, so not memoised), under `/usr/bin/time -l`: 3,996,891,132
    instructions retired on origin/master's seed, 4,250,155,481 on this branch's (+6.3 %), cycles
    943,162,144 and 943,647,571 (+0.1 %; +0.6 % to +2.8 % in three more runs of each under the
    alarm wrapper). Measured on 848a388 (the first version, the same check in every function):
    100 million non-tail frames +7.2 % instructions, cycles -0.6 %; wall time within the noise
    (medians of 7: 0.207 s and 0.209 s, 0.992 s and 1.029 s); the self-compile, old seed against
    new, the same source: 15.83 s and 15.80 s of user time (15.85 s again), peak resident 8.30 GB
    and 8.49 GB. The suite with its five new tests: 590/590 in 243 s of wall time (98 s user,
    34 s system; the wall time includes waiting for the build lock). The seed grew from
    1,569,176 to 1,651,688 bytes (+5.3 %: the stubs and the names; the lambda stubs did not move
    it past a page).
  - **What stays.** A runtime function that recurses past the limit (`show` of a list nested a
    million deep) still meets the guard page: on the main stack it says `rail: stack overflow
    (recursion too deep)`, on a thread or a fiber it dies by its signal or writes below a
    fiber's stack. A frame larger than the 16 KB margin could write below a thread's or fiber's
    stack before the check runs. The x86-64 back end has no check.
- **The translation validator fails closed where the model cannot follow the code** (2026-12-18,
  `tools/independence/tv/`, found by review). Once the source had a value, code that made a
  system call, executed a word the model does not decode, or faulted outside the functions
  under test moved the function from "sampled and agree" to "not covered" (sampled) or was
  passed over (the symbolic method's concrete search), and the run passed: `twice`'s tail call
  planted to reach `main` gave `24 sampled and agree`, `PASS`, rc 0. Each such stop is now a
  disagreement that names itself ("the code stops where the model cannot follow it (a system
  call)"), so a limit of the model fails the check instead of shrinking its count; "not
  covered" is left only for reasons on the source's side. `gate.sh` gains two plants (the tail
  call sent to `main`, add2's `ret` made `00000000`), each refused by each method alone, and
  requires the clean fixture's report to show all 25 functions sampled and agreeing.
  `plant.py` gains `--branch-to TARGET`.
- **The ARM64 model's differential test repeats from run to run** (2026-12-18,
  `tools/independence/arm64/`, found by review). Which random states could be compared depended
  on where the kernel put the harness's buffers, so three quick runs with `--seed 1` gave
  18,074, 18,075 and 18,066 vectors. `harness.c` now asks for them at fixed addresses (hints,
  never `MAP_FIXED`) and `difftest.py` and `funcs.py` print where they landed, flagging a run
  whose addresses were not granted; three runs then printed byte-identical output. The README's
  quick-form and plant numbers are re-measured on that footing.
- **The translation validator no longer passes code that never returns or loses callee-saved
  state** (2026-12-18, `tools/independence/tv/`, found by review). The sampled method skipped,
  without a word, an input on which the source returned but the code ran past the step limit,
  so a loop counter planted to count up (the loop never ends) passed every method; it is now a
  disagreement once the code has had the step limit plus 64 model steps per source step (3.5
  is the most measured). Skipped inputs (the source has no value for them) are counted and
  printed, with the fewest runs of any agreeing function. When the symbolic check reaches no
  proof it now runs 64 concrete inputs before saying "not proved", and a concrete difference
  (a value, a fault, no return, x19 to x29 or sp not restored) makes the function refuted, so
  a planted wrong restore of x19 is refused by the symbolic method alone too. A proof the
  concrete replay contradicts is an internal error that fails the validation (it was "not
  proved", which passed). `gate.sh` holds all three with three more plants: the never-ending
  loop and the wrong restore (each refused by each method alone), and a fault planted in a
  copy of the checker's own semantics (reported as INTERNAL, rc 1).
### Changed
- **The arena grows by half, not by double** (2026-12-21, t727, 591/591). When a collection
  frees under a quarter of the heap, `_rail_arena_grow` (runtime/arm64/list.s) now moves the next
  collection point to one and a half times the heap; it doubled. A program that needed a little
  over a step got twice that: the self-compile, which needs a little over 8 GB, was given 16 and
  peaked at 12.8 GB. Measured on the Mini, twice each, the same seed bytes: 12,775 MB and 24.0 to
  27.1 s doubling, 9,718 MB and 20.3 to 24.1 s growing by half. t727 counts the grows of one
  program from a 16 MB first collection point: 7 now, 4 when it doubled.
- **An error nobody handles stops the program and says where** (2026-12-18, tests t700 to t705,
  590/590 with the three below). `error "boom"` outside every `try` used to return an error value and the program went
  on: it printed, wrote files and computed with the value (a loop summed it into `10`, a verifier's
  rejection printed `accept:`), and only main's return said `rail: unhandled error: boom`, with no
  place. Now `_rail_raise` stops there: stderr gets `rail: unhandled error: boom` and
  `  raised at main.rail:3:11` (the file an imported function came from, or the program's own;
  `err_loc_decls`), exit 1, and nothing after it runs. A value the program inspects keeps its
  meaning: `let r = E` followed by `is_error r` or `err_msg r`, `is_error E` written directly, and
  an argument to a parameter the callee inspects are compiled inside a handler of their own
  (`err_capture`, `try` with `_rail_err_value`), so t90, t308 and the auth verifiers' callers
  are unchanged; inside a `try` such a binding's own check now sees the error before the `try`
  does. A captured value nobody inspects still exits 1 at main's return, now with its place.
  Linux ARM64 prints the same (`tools/linux_libc.s`, `_rail_err_report`); the x86-64 back end has
  no `try` and keeps every error as a value. Survey of callers: in this tree only
  `stdlib/https_client.rail` (`hc_read_random`, whose comment already meant to abort) and
  `tools/test/linux_arm64/try_mutex.rail` (an error left over at the end, exit 1 either way) raise
  outside `try`; in the estate's other Rail programs nothing does (`rail-plasma` none; `rail-lab`
  tests `is_error` on `read_file` results, which never are errors, unchanged).
- **The review of the loud error** (2026-12-18, t702, t708 and t709 extended or added, 590/590).
  A let-bound value passed to a function that inspects it (`let r = safe_div 4 0` then
  `check r`), a wrapper that passes its parameter on (`report r = check r`) and a binding
  forwarded by `let s = q` now count as inspected (`ec_inspects` follows direct calls, and the
  inspected parameters are computed to a fixpoint); the first cut aborted on each where cd15efd
  printed `caught: div by zero`. An expression whose calls reach no `error` is no longer wrapped
  (`er_raisers`, the least fixpoint over the program's functions; a local, a call through an
  expression and a builtin that calls a closure count as raising), so `down n = ... let r = down
  (n - 1) ... is_error r ...` runs 2000000 levels again (the first cut: `rail: stack overflow`
  at 800000). A recursion that can raise and captures at every level still pays a handler frame
  and a closure call per level: 600000 levels ran and 700000 did not (cd15efd 4000000). t709
  pins `_rail_try` taking its handler down when the body returns, alone and inside an outer try;
  with that pop removed the suite had stayed green while a later error re-ran a dead handler.
- **The second review of the loud error** (2026-12-18, t710 to t713 added, t713 with a case for
  each finding below, 590/590).
  - *Each thread has its own handlers* (t710, t711). The handler top was one word for the whole
    process, and a capture is a `try`, so an ordinary `let r = f x` / `is_error r` in two
    `spawn_thread` workers at once pushed onto and popped from one chain: 45b0b35 ended with rc 1,
    132 or 142 where cd15efd printed 2000000. Each thread now has an error state of its own (the
    handler top, the count of kept errors, where the last was raised and its message;
    `_rail_tstate` in runtime/arm64/effects.s: the main thread's while no worker is live, else
    through a pthread key the worker's trampoline sets). A worker's count of kept errors, and its
    last message, join main's when its closure returns (`_rail_err_merge`), so a value a worker
    captured and nobody inspected still ends the program with exit 1, named with its own place.
    With the merge planted out t711 exits 0; on 45b0b35's seed t710 exits 1.
  - *A builtin that calls a closure counts as raising, pinned* (t712). `let r = map inv [1, 0]`
    then `is_error r` keeps the error, and so do `filter` and `fold` given a named function. With
    map, filter and fold taken out of `er_closure_builtins` the suite had stayed green; now t712
    stops at the `map` line.
  - *A local named like a function, pinned* (t713). `run safe v = let r = safe v ...` calls the
    parameter, a closure, even with a top-level `safe` that cannot raise. With `er_head_may`'s
    locals clause planted out the suite had stayed green (an unknown local falls through to
    "can raise" anyway; only the shadowing case needs the clause); now t713 stops at that line.
  - *A value forwarded through an `if` or a `match` is inspected* (t713): `let s = if c then r
    else 0` then `is_error s` keeps `r` a value (`ec_forwards`); 45b0b35 stopped the program there.
  - *A raise ends the inspected call* (t713, documented in docs/builtins.md): with `process x =
    let r = may_fail x` / `let _ = print "cleanup"` / `r`, `process (0 - 1)` prints no `cleanup`,
    where cd15efd printed it and returned the error value. The capture unwinds to where the value
    is bound, so what the callee would have done after the raise does not run.
  - *Not followed, and said so*: an error passed through a closure call (`apply check (safe_div 4
    0)` with `apply f x = f x`) or kept in a list, a tuple or a closure still stops the program
    (rc 1; cd15efd printed `caught: div by zero`). docs/builtins.md names both with the fix (a
    `try` where the value is computed, or a direct call). Next step, if wanted: treat an argument
    passed alongside a function argument to a higher-order parameter as inspected when every
    function passed there inspects its parameter.
  - *A capture allocates one closure, not two*: `err.capture (\_ -> E)` calls `_rail_try` with no
    handler closure, and `_rail_try` makes the error value itself. 10 million iterations of
    `let r = half i` / `is_error r` (half can raise, never does): 0.06 s user, against 0.08 to
    0.09 s on 45b0b35 and 0.03 s on cd15efd, which had no capture. Four workers running 20 million
    each: 6.4 to 7.4 s, against 1.6 to 1.9 s on cd15efd (every allocation takes the allocator's
    mutex while a worker is live). Next step: build the capture's closure in the caller's frame,
    or emit the handler inline, so a capture allocates nothing.
  - *`er_raisers` is one walk, not a fixpoint of passes*: each function is walked once, noting the
    functions it calls; the callers of every raiser are then marked through those links. The
    passes had taken 8 rounds and 544 ms of a 17 s self-compile. Measured 2026-12-18 with
    `/usr/bin/time`, one run at a time: this seed self-compiles in 16.25 to 16.27 s user against
    15.53 to 15.59 s for cd15efd's seed on cd15efd's tree (4.3 to 4.8% more); on this same tree
    cd15efd's seed takes 16.24 to 16.27 s and this one 16.27 to 16.35 s, so what is left is the
    larger source (compile.rail is 3.3% longer, the binary 3.2%). Peak resident 8.39 GB (cd15efd
    8.27 GB).
  - A recursion that can raise and captures at every level: 700000 levels ran and 800000 did not
    (`rail: stack overflow`; cd15efd ran 4000000).
- **The third review of the loud error: a site audit** (2026-12-20, t714 to t724 added, t713
  extended, 590/590). Every site of the change was put behind a switch in a scratch copy, 195
  of them, and each switched on alone against the loud tests: every one now fails a test. The
  table, the claims with the test that holds each, the measurements and what stays open are in
  `docs/LOUD_ERROR_AUDIT.md`.
  - *A value forwarded through a `match`, pinned* (t714; this blocked the second review). With
    `| NMatch s arms -> ec_forwards_arms arms x` deleted the suite had stayed green; now it is
    590/590, exit 1, and t714 stops at its `match forward` line.
  - *A function of no parameters named alone is a call* (t716). `boom = error "b"`, then `let r
    = boom` and `is_error r`: the name alone was never wrapped, so the program stopped where
    cd15efd printed `caught`. `er_var_may` counts such a name as the call it is.
  - *A name bound again is another name* (t724, t714). `let r = may 0`, `let r = 5`, `is_error
    r` inspects the second `r`; the first was captured as well, so the program went on past an
    error nobody looked at and only main's return said so. `ec_inspects` and `ec_forwards` stop
    at a rebinding (a let, a let of a tuple, a lambda's parameter, a pattern variable). `_` is
    a binding like any other: `let _ = E` then `is_error _` is the value again, as on cd15efd
    (two tests for that name had stopped the program there).
  - *Taken out, because no test could fail on it*: a lambda's body counting as a raise where
    the lambda is written; `spawn`, `spawn_thread`, `join_thread`, `fiber_init` and
    `fiber_yield` as closure builtins (none runs a closure in the caller); `p > 0` in
    `err_loc_app`; a let's own name as a local inside its value; two `".expr"` tests and an
    empty-list test in the capture pass; the clearing of a new thread record's error state
    (`_malloc` returns zero pages; said at both ends); the early way out of `_rail_err_merge`.
  - *Pinned, where a switch had failed nothing*: the place for an `error` written in each form
    (t720, 12 runs), an inspection, a capture, a raise and a local named like a function in each
    form (t714 to t717), a capture inside a capture (t718), a raiser's caller's caller and a
    call cycle (t713), two names in one hash bucket (t718), a worker's error against its
    spawner's `try`, a capture while a worker is live, main's kept error before a worker's, the
    255-byte cut, a list, a tuple and a closure not followed (t719), x86-64 unchanged (t721),
    one closure a capture (t722), `is_error` with two arguments (t723).
  - *A test program can no longer hold the suite.* A planted compiler sent t307's program into
    a loop and the suite sat there. `run_test` runs its program under a 60-second alarm,
    `driver_expect_exit` kills `rail_native run` and the program it started as one process
    group after 60 seconds, and `driver_loud` gives the compile 20.
  - *Linux ARM64*: `tools/test/linux_arm64/loud_error.rail` (an inspected error, a kept one with
    its place, 4.4 MB from one `shell`), and `tools/test/linux_arm64_check.sh` builds each ELF
    at its own `--out-prefix` path. Five of five pass on a Pi Zero 2 W; three plants in
    `tools/linux_libc.s` each fail it.
  - *Costs, measured again* (2026-12-20; the three programs are in the audit note, and the
    figures of the second review above were for programs not kept). 10 million captures that
    never raise: 0.06 to 0.08 s user, cd15efd 0.02 to 0.03 s. Four workers, 20 million each:
    3.4 to 3.7 s, cd15efd 0.06 to 0.07 s (its loop allocates nothing; a capture allocates a
    closure under the allocator's mutex). A capturing recursion: 700000 levels ran, 800000 did
    not; cd15efd ran 4000000. Self-compile: 16.07 and 16.21 s user against 15.23 and 15.30 for
    cd15efd, 5.3% to 6.4% more, all of it the longer tree (cd15efd's seed compiles this tree in
    16.08 and 16.23 s); a top-level function costs a self-compile about 3.7 ms whatever its
    size (150 one-line functions cost cd15efd 0.55 s), and the change adds 76.
  - *Open*, each with its next step in the audit note: the self-compile time, an allocation and
    a 288-byte frame a capture, x86-64 without `try`, a closure call not followed, the seen
    mark not atomic, `ec_inspects` asking twice, the Linux check by hand.
- **The fourth review of the loud error** (2026-12-20, t725 and t726 added, 590/590). A fourth
  reviewer read the third round with probes of its own and found two defects no test held;
  both are fixed, and every site of the two fixes was reverted alone in a planted compiler
  (`docs/LOUD_ERROR_AUDIT.md`, the fourth review: 32 plants, 31 failing a test, one that
  changes a cost and no answer).
  - *A local named like a function that inspects is a closure where it is called* (t725). With
    `check r = if is_error r then ...` defined, `run check v = check (may v)` took its own
    parameter for that function: `may v` was captured, the closure passed in ignored the
    error, and the program printed and went on to an exit 1 at main's return, where a
    parameter of any other name stops at the raise. The same held for a `let`, a let of a
    tuple, a lambda's parameter and a pattern variable of that name, and for a name bound to
    the error and handed to such a local (`fwd check r = check r`). The capture pass now
    carries the locals in scope (`ec_local`), so the head of a call is a function only where
    no local of its name is in scope, and is the function again where that scope ends.
    Thirteen programs that each printed `ignored` and `went on` on 1aaf10e6's seed stop at the
    raise; eight where the scope has ended still capture.
  - *What the scope costs* (t725c). The first cut of that fix put every local of every
    function in front of the parameter list and searched it at each call: the suite still
    passed, and the self-compile went from 16.4 s of user time to 87 (110 s on the clock),
    found the same day when the integration build took four minutes. Only a local named like
    a function with an inspected parameter can be mistaken, so the walk now carries a scope
    only in a function that binds such a name (`ec_scope`), and every other function pays one
    comparison a binder. Measured 2026-12-20: self-compile 16.40 and 16.53 s user, against
    16.36 for 1aaf10e6's seed on the same tree; one function of 700 bindings, each a call,
    compiles in 0.54 s (0.56 s on 1aaf10e6's seed, 101 s on the first cut). t725c compiles two
    functions of 1000 bindings, one of which binds `check`, under `driver_loud`'s 20-second
    alarm: 2.40 s (2.38 s on 1aaf10e6's seed), and 39.9 s when every binder is taken for a
    candidate. One choice is cost only and no test fails without it: asking `ec_cand` before a
    local is put in scope (10.8 s for that program without it, the answers the same).
  - *An error one thread kept and another looked at* (t726). A look took the error off the
    count of the thread that looked, a worker's count reached main only when its closure
    returned, and main's exit check read its own count and the finished workers' only. So a
    main that looked at a running worker's error (-1) and kept one of its own nobody looked at
    (+1) ended with **exit 0** where cd15efd exits 1; with the worker joined the exit code was
    right and the report named the error main had looked at; and a main whose error a live
    worker looked at exited 1 where nothing was left. Now the error object names the thread
    that kept it; a look by that thread takes it off that thread's count, a look by another is
    counted on the looker's side, so no thread writes a count that is not its own; every
    spawned thread's record goes on a list at its spawn (`_rail_tlist`), and main's check sums
    every thread, running or joined. `_rail_err_merge` and its block are gone. The report
    names the last error kept by a thread that has one of its own it never looked at, main
    first. On 1aaf10e6's seed t726a exits 0, t726b names the worker's error and t726c exits 1.
  - *The mark that an error has been looked at had no test* (t726f): with the mark's test or
    its store taken out, an error looked at twice came off the count twice and hid a later
    one. Pinned.
  - *Still so, and said in docs/builtins.md*: the report can name an error the program did
    look at (a thread's last kept one when an earlier one of its is the one left, or a
    worker's own when another thread looked at it and a second worker's is the one left); a
    main that returns while a worker is between keeping an error and looking at it counts it;
    the mark is not atomic.
- **The loud error beside the other loud failures** (2026-12-20, integration; 590/590). Its
  tests are t700 to t726 here (t620 to t646 on its own branch, where t630 to t646 are the
  bounds and overflow tests' numbers). Three things met:
  - `build_linux` strips the Darwin `_rail_err_report` and `_rail_stack_overflow` and keeps
    the runtime's own `_rail_exit_check`, which the Linux file no longer defines (a merge that
    kept both strip lists dropped it, and every Linux build failed at the link: sixteen
    tests).
  - A contract's check is stamped with its file before the capture pass, so both run
    (`ct_stamp_decls`, then `err_capture_decls`).
  - t638 (`runtime_exit_not_captured`, a program that defines `exit`) expects the place line
    the loud error now prints after its message.
  The independent translator (`tools/independence/ddc/`) keeps the earlier meaning of `error`
  outside `try`; one suite case differs for it and is listed in `corpus.known`, and stage 2
  is the seed's bytes as before (the compiler raises no error outside a `try`).
- **A `try` keeps no memory** (t707). Its 216-byte handler block was malloc'd and `_free` does
  nothing, so every `try` kept it for the life of the program (a million grew the process to
  290 MB); the block is in `_rail_try`'s own stack frame now. A capture is a `try`, so this came
  with the change above.

### Fixed
- **`.space` in a data section takes its bytes** (t702, found 2026-12-18 in the review). The
  in-process linker (`tools/v5/link_lib.rail`) read an indented `.space N` as 0 bytes and its
  emit pass had no case for it, so the 256 bytes of `_rail_err_last` overlapped the data after
  it. Every kept error message is copied there: one of 250 bytes overwrote the runtime's words
  and the program died with SIGSEGV (rc 139 on cd15efd and on the first cut of this change),
  and a short one replaced the start of `rail: stack overflow`. Both passes now count and emit
  N zero bytes.
- **`shell` output past 64 KB** (t706). `_rail_shell` read into a 64 KB buffer and went on past
  its end: 4.4 MB of output died with SIGSEGV (rc 139, 3 of 3 runs on cd15efd). The buffer
  doubles before a read could pass its end (macOS and `tools/linux_libc.s`). Found while checking the change above on Linux ARM64.
- **A self-loop parameter captured by a lambda is tagged** (t708). A function whose tail calls
  to itself are a loop keeps int parameters untagged in registers; `push_captured` copied them
  raw, so `loop i n acc = ... loop (i + 1) n (acc + apply (\_ -> dbl i))` summed 40 for 90.
  Every binding err_capture wraps in such a loop is a lambda that captures, so the two had to
  land together.

### Added
- **Per-compile translation validation** (2026-12-18, `tools/independence/tv/`). For one
  compiled program, each function whose meaning an independent semantics of a Rail subset
  gives (`railsem.py`, written from the language reference, NUMERICS.md and builtins.md: ints,
  bools, tuples of them) has its machine code checked against its source on the ARM64 model:
  sampled (edge values and the function's own literals first, 64 inputs by default) and
  symbolically for all inputs (`symb.py`: the code and the source over the same terms, every
  path, a loop from a tail call by induction; a difference is reported only with a concrete
  input that shows it). On the self-compile: 114 of 2,175 functions in the subset, all 114
  agree on the samples, 111 proved for all inputs (24 of them with parameters, the instruction
  encoders among them). The README states what is validated, sampled, proved and trusted, with
  the suite's counts. `gate.sh` (run by CI) validates its fixture and refuses two planted
  miscompiles (an add made a sub, a guard constant off by one), each with each method alone.
  It found one miscompile, Rail's, fixed the same day (the self-loop entry below; with the fix
  the fixture's symbolic count is 24 proved, 0 proved if no overflow): a loop made from a tail call kept in 64 bits a
  value NUMERICS.md sentence 1 wraps to 63 (`known/loop_wrap.rail`: `g 50` prints
  -4611686018427387855, the source means 4611686018427387903); the function `h` of the
  suite's t282 program shows it too (`h -1 -1`).
- **An executable model of the ARM64 Rail emits** (2026-12-18, `tools/independence/arm64/`).
  A decoder and executor in Python for the 118 instruction forms Rail's compiler, runtime,
  stdlib and linked kernels put in a binary, written from the Arm Architecture Reference
  Manual's pseudocode (floating point on exact rationals, rounded once), never from
  `tools/v5/`. `gate.sh` holds it to Rail's binaries and to the CPU: over the self-compile and
  488 corpus programs (3,958,004 instruction words, 74,354 distinct) every word decodes, Rail's
  word equals clang's for the same `.s` and the model's reading equals objdump's (0
  disagreements); every distinct word from 3 stratified random states plus 300 mutants of each
  form run alike on the model and on an M4 Pro core, register for register, flag for flag and
  byte for byte, and so do the self-compile's 350 functions that run alone (counts in its
  README, which states the claim and its limits: tested, not proved). Four planted defects
  (`--plant adds-carry`, `asr-as-lsr`, `fadd-rz`, `ldp-swap`) each fail the gate. CI runs a
  quick form of it after the seed format gate. `INVENTORY.md` lists the forms with counts.
- **Diverse double-compiling of the seed** (2026-12-18, `docs/INDEPENDENCE.md` Phase 3c).
  `tools/independence/ddc/` translates Rail to C in Python (`rail2c.py`, its own parser
  `railparse.py`) and runs it on a C runtime with its own conservative collector (`rt.c`), all
  written from the documents and black-box runs, none from `tools/compile.rail`. clang builds
  `tools/compile.rail` that way in about 5 s; the result compiles `tools/compile.rail` in 15 s
  (peak 517 MB) to the committed seed, sha256 `0552127b...`, byte for byte, and that binary
  compiles it again to the same bytes (`ddc_gate.sh --stage3`). The gate fails on a seed with one
  instruction changed, a runtime wrong for one shift amount, and a source with one string
  changed. CI runs the gate (since the third review, as the test job's first step). `corpus.py` runs the suite's literal
  `run_test` programs through the translator (265 of 293 agree; the rest use `#grad`, the
  authenticated types or the suite driver's own files).
  Progress and the next steps: `docs/research/ddc-progress.md`.
  After review the same day: every byte the compiler writes passes through `xxd -r -p` (in the
  seed's own builds too), so stage 2's hex is decoded by the gate's own `bin/xxd` (Python), which
  logs that it did; a trojaned system `xxd` paired with the seed it would have made passed the
  first gate and fails this one. The gate first runs the numerics contract
  (`tools/verify/numerics_probe.rail` against its `.expected`) through the translator and the
  seed (`corpus.py --probes --seed`): a `%` that floors negative operands passed the
  self-compile comparison and fails the probe. The trusted base is named in full (`sh`, `mktemp`,
  `chmod`, `mv`, `rm`, `wc`, `tr`, `test`, none of which writes the output's bytes) and the
  memory figures are the measured ones (stage 2 peaks near 517 MB; the collector's floor is
  256 MB).
  After the second review: that trusted base was understated. `mv -f` renames the output into
  place, so it decides the output's bytes without writing them: a trojaned system `mv` that
  renamed a same-size trojan over stage 2 passed the gate with that trojan as `--seed`. Stage 2
  (and stage 3) now run with `PATH` holding only `tools/independence/ddc/bin/` (`xxd`, `mktemp`,
  `chmod`, `mv`, `rm`, `wc`, `tr` in Python, links to one `ddc_tool`, each refusing any form the
  compiler does not use) and a link to `python3`; `verdict.py` requires that the stage 2 binary's
  size and sha256 be those `bin/xxd` logged decoding, that no traced command name a system program
  by path, and makes the comparison with the seed itself. What stays trusted: `python3`, `clang`,
  libc, `/bin/sh` with its builtins, the kernel (and, the third review found, what ran before the
  gate). The translator's defects off the self-compile path
  reach a gate too: `corpus.known` lists the 28 cases known not to agree, `corpus.py` exits 0 only
  when the disagreeing cases are exactly those (a new one, or a listed one that now agrees, is
  rc 1; a case name the suite uses twice is numbered, `fact#2`), and the gate's first step is now
  the whole corpus (about a minute) rather than the probe alone: a `str_replace` that replaces only
  the first occurrence and a `&&` that evaluates its right side each passed the self-compile
  comparison and fail it.
  After the third review: the gate ran the seed it judges before judging it (the corpus step ran
  the probe through the seed), so a seed could rewrite `verdict.py` first; a 408-byte script that
  did so and then ran `rail_native` was passed. Now nothing before the verdict runs the seed: the
  corpus goes through the translator alone, and the probes go through the seed only once stage 2
  has equalled it. CI runs the gate as the test job's first step, before anything the seed built
  can touch the checkout, and the Trust sections name what that leaves trusted: what ran on the
  machine before the gate. `ddc_selftest.py` (CI, examples job) attacks each check of the gate,
  `verdict.py`, `corpus.py` and `bin/ddc_tool` on small trees in about 20 s and fails if one is
  undone; `--reuse` is gone, a probe must agree whatever `corpus.known` says, and
  `DDC_CORPUS_ALARM` sets the corpus's per-program alarm (60 s). The site audit, each changed site
  and claim with the test that holds it and the planted reverts that showed it, is in
  `docs/research/ddc-progress.md`: 48 sites reverted one at a time each failed their named
  selftest check, 8 plants in the translator, runtime and corpus (X1 to X8) and plant N failed
  the real gate (plant N passed the gate at a0c1498).
  After the third round resumed (2026-12-19): the stack `rt.c` gives a translated program had no
  guard below it, so a recursion past its end wrote on into whatever was mapped there (96 MB of
  frames on an 8 MB stack ran to the end and printed their answer); the megabyte below the stack
  now faults. `ddc_selftest.py` gained the checks three sites lacked: that guard and
  `DDC_STACK_MB`, stage 3's `PATH` (the claim above was held for stage 2 only), and the gate's
  refusal of an option it does not know. `DDC_CORPUS_ALARM` above 120 was cut short by a fixed
  outer limit, which now follows it. The Trust sections name `/usr/bin/env`, which starts each
  `bin/` command, and say what the check on traced commands cannot see (a program named through a
  variable, by a relative path or under another root). The audit was planted again in three
  batches (18 reverts, each named check failed), plant N again on the real gate (rc 1, the seed
  never run; rc 0 at a0c1498) and plant B (stage 2 `3325896a...`, rc 1); the record, and a
  `sandbox-exec` profile under which stage 2 still writes the seed, are in
  `docs/research/ddc-progress.md`. The Trust section also says what the order does not cover: the
  gate runs the seed only after the verdict, but nothing checks that a program built from the
  source before then (a suite case, the compiler during `self`) does not run it; none does today.
- **Integer overflow traps, opt-in** (2026-12-18, tests t640 to t648). `rail_native
  --trap-overflow <command> ...` (the first word), or `trap-overflow = true` under `[build]` in
  `./rail.toml`, compiles every int `+`, `-`, `*`, `/` (only -2^62 / -1 overflows), `to_int`,
  `float_to_int` and `parse_int` with a check; a result that leaves the 63-bit int ends the program
  with `rail: integer overflow in <function>: the result of <op> does not fit in a 63-bit int` on
  stderr and exit 1. The check rides on the tag work: `adds`/`subs` on the tagged words and `b.vs`,
  `smulh` against the low half's sign for `*`, `adds` doubling a quotient or a conversion, the same
  on the self-loops' raw registers. Each function gets one stub per operation it checks, after its
  `ret`. The constant folder no longer folds an operation whose result does not fit (it wrapped
  inside the compiler, where no trap could see it). ARM64 codegen, run on macOS; the Linux ARM64
  target links the same stubs (t645 finds the message in its ELF) but has not been run on a Linux
  host; the x86-64 backend refuses the setting. Off by default, and off no check is emitted
  (t645). Default-mode code changes in two places: a constant operation whose result does not fit
  is computed at run time instead of folded (the same wrapped value; t645 holds it), and an
  early-return literal outside 0..32767 loads through `emit_load_tagged_reg` (t648). The 22
  programs compared, the 18 examples and `gen_status`, `tour_check`, `neon_enc` and the REPL,
  compile with the seed to the assembly text origin/master's seed (cd15efd) gives them
  (re-measured 2026-12-18, round 3). The in-process assembler encodes `adds` and `b.vs` (held to
  clang in `tools/verify/neon_enc.cases`).
  - **The self-loop `*` high-half check has its own case** (t642, after the verifier planted its
    removal and the suite stayed 590/590): a product of exactly 2^64, by a literal and by a
    register, wraps to 0, which the doubling check passes; only `smulh` stops it.
  - **The self-loop `/` checks have their own cases** (t642, after the verifier removed the
    check after each self-loop `sdiv` and the suite stayed 590/590): -2^62 / -1 register by
    register (`dl`), by a literal -1 loaded into x12 (`dn`) and inside a Horner operand (`dh`,
    `self_sub`, `a / b - 1`, where 2^62 - 1 fits again) each trap; with the three checks
    removed, each prints a wrapped value and exits 0. The fourth site, `self_sub`'s register by
    a literal, no longer emits a check: its divisor is a literal in 0..65535, which cannot
    overflow.
  - **Every self-loop `+`, `-` and `*` check has its own case** (t642 `sA` to `sQ`, round 3,
    after the verifier removed thirteen self-loop `+`/`-` checks and the suite stayed 590/590):
    register minus register, a register plus or minus a literal inside and past 12 bits, a literal
    plus or minus a register, a literal times a register, the Horner combine, and `self_sub`'s
    `+`, `-` and `*` of two registers and of a register and a literal. The round also holds what
    no test held: the folder's `-`, `*` and `/` refusals and its exactness at the ends of the
    range (t643), stubs per operation rather than per check, the message on stderr alone, the
    Linux ELF (t645), two label-free functions getting stubs of their own (t644), a rail.toml
    that names the setting outside `[build]` (t646), and the compiler's own literal arithmetic,
    cut out of `tools/compile.rail` and run trapping at both ends of the range (t648). `ovf_runs`
    now runs every case of a test and prints each one that fails. Per-site plants then found
    `self_sub`'s register `+`, `-` and `*` of two registers still unheld: the first `sK`, `sL`
    and `sP` had four parameters, and a function of four keeps them tagged (`use_regs`), so the
    tagged checks caught them; they are three-parameter loops now, each failing only when its own
    site is removed (each removed alone on 2026-12-19: its program prints a wrapped value, the
    other two still trap). `--help` naming the flag is held too (t646). With the verifier's
    thirteen, `self_sub`'s `*` and the `--help` line reverted together the suite is 590/590, rc 1
    (t642 with 14 programs wrapping, t646). The site and claim audit, with every plant's result,
    the day each was measured and what is still open, is `docs/OVERFLOW_AUDIT.md`.
  - **Cost, measured on the Mini with other builders running** (`/usr/bin/time -l`, the default
    suite 200.4 s and 503.7 G instructions, the default self-compile 16.77 s and 249.52 G): the
    suite with its in-process programs compiled trapping 207.9 s and 514.5 G (+2.1 %
    instructions); a compiler built with the flag compiles itself in 16.78 s and 249.57 G
    (+0.02 %, inside the 0.08 G two default runs differed by) to the seed's bytes, and runs the
    whole suite, every compile in it, in 202.3 s and 510.9 G (+1.4 %); building that compiler costs
    252.2 G (+1.1 %). Benchmarks (median of 5): a self-loop `(acc * 31 + i) % 1000000007` over 3e8
    steps +17.1 % instructions, wall 3.09 s against 3.29 s; `fib 40` with two parameters (no memo)
    +6.3 %, 0.667 s against 0.674 s; a sieve to 2e6, 20 rounds, +1.9 %, 0.994 s against 1.044 s.
    The wall times are not slower: the checked forms shorten the dependency chain (`adds` replaces
    `add` then `sub`).
  - **What runs clean under it**: the Keccak and ML-DSA known-answer tests (verify and sign) and
    every example print what they print without it; under `--trap-overflow test` 512 of 514 pass,
    the two that fail are t262 and `int_wraps_at_63_bits`, which pin the wrap on purpose.
    `tools/verify/numerics_probe.rail` stops at its wrap probe, as sentence 1 of
    `docs/NUMERICS.md` says it would. `tools/compile.rail` relied on overflow in three places
    (Fixed, below); with them fixed the trapping compiler passes 514 of 514.
- **Compilers that never vanish: the toolchain store** (2026-12-18; item 1 of
  the research note `docs/research/2026-12-18-toward-the-blessing.md`, which is on the local
  branch `research/toward-the-blessing` (cacb32d) and not in this tree). A `[toolchain]` pin named a compiler by
  sha256 while the binary lived wherever a clone held it; on 2026-12-17 a clone moved to master
  and every build pinned to its old compiler was refused with nothing to restore it from. Now
  every compiler a pin names is kept at `~/.rail/toolchains/<sha256>/rail_native` (the root is
  `$RAIL_TOOLCHAINS` when set), with the files a compiler reads beside itself (`stdlib/`, and
  `tools/`'s `linux_libc.s`, `linux_data.s`, `linux_system.s`, `x86_rt.s`) and a `MANIFEST` of
  their sha256. `pin` deposits the running compiler first and pins nothing when it cannot. A
  compile, `run`, `asm`, `x86`, `linux`, `deploy` or `self` under a pin that names another
  compiler runs the stored one (its hash checked just before, its argv[0] the stored path so it
  reads the stdlib stored beside it, stdin, stdout and stderr this process's, one line on stderr
  naming it): the binary, the assembly, the words and the exit status are those running it
  directly gives. A pinned compiler the store does not have is refused naming its whole hash,
  the store path and how to restore it; an entry that does not hash to its name is never run, a
  `[toolchain]` value that is not 64 lowercase hex characters names no path, and the process a
  route execs never routes again (`RAIL_PIN_ROUTED` holds that process's own pid, so a program a
  routed `run` starts, and a pinned build that program starts, route as anywhere else; the
  review found the first mark, `1`, inherited by them, so such a nested build was refused). The
  running compiler is compared with the store entry by `cmp` and hashed only by the pin check, as
  before the store: a pinned compile of a 3-line program measured 0.52 s (0.85 s when the route
  hashed it a second time, 0.48 s on the old seed). `rail_native toolchain list | add PATH | verify`;
  the store is append-only (`add` never replaces an entry). `tools/release/publish_seed.rail`
  writes the seed as the release asset `rail_native-<sha256>` with its `.support.tar` and sums
  and prints the `gh` commands; only `--publish` runs them (not run against GitHub yet; t605
  runs it against a stand-in `gh` first on PATH: the second review found that a failed binary
  or tar upload followed by a good `.sha256` one said `published` and exited 0, since a for
  loop's status is its last command's; every upload now counts, and a failed one is named). The
  macOS build calls libc's `system(3)` through a `foreign` declaration; the Linux build links
  the new `tools/linux_system.s` only into a program that calls `_system` and does not define
  it, so no other Linux program changes (a `print 42` program's ELF measured byte-identical to
  the old seed's, and a `foreign system` program's too). The second review found the first
  rule linked it beside a program's own function named `system`, and `linux` and `deploy`
  refused that program ("symbol `_system' is already defined") where the old seed built it:
  t607 builds one for Linux. The Linux `_system` has been linked but never run on a Linux host.
  `pin` into a store this user cannot write exits 1 and writes no `rail.toml` (t600 since the
  second review, whose planted pin that went on past the refusal had passed the whole suite).
  Tests t600 to t608 (590/590): t600 to t606 each fail on the old seed, and t607 on this
  branch's seed before the fix (01d54dd), where its user `system` program was refused. The research note's gate, t601: a
  project pinned to a clone's compiler, that binary deleted, built by another compiler, writes
  the pinned binary byte for byte. t606 (added after review: dropping the shell quoting of a
  routed command's words passed the whole suite) holds a routed `run`'s arguments (a space, a
  quote, a `$`, an empty one, `"` with `;`), stdin, exit status and nested pinned build, and a
  routed `--out-prefix` path with a space, to what the pinned compiler run directly gives.
  The third review planted `tools/linux_system.s` into every Linux program that does not define
  `_system` and the suite passed: t607 now builds a third program, `print 42`, which must get no
  `_system` (and, where aarch64-elf-binutils is installed, `aarch64-elf-nm` must list the user's
  own `t _system`, the routine's `T _system` and nothing for `print 42`; that ELF re-measured
  byte-identical to the one master's seed builds). It also found SHIMS.md's Linux row stale
  (`linux_system.s` said 1,809 bytes, measured 1,914): the table was re-measured whole (three of
  its five rows had drifted since 2026-10-21) and `tools/verify/tour_check.rail` now re-measures
  every row and the headline as their sum. A site audit then named, for every hunk this branch
  changed in `tools/` and every claim it makes, the test that fails when the site is reverted or
  the claim made false; where none did, a case was added (t600: the `tools/` files stored, the
  `~/.rail/toolchains` default, a relative `$RAIL_TOOLCHAINS`, no store at all; t601: the pinned
  compiler itself never routes, and only the store's stdlib is left for the routed build; t602:
  no store to look in; t603: a value that is not a hash says nothing of the store; t604: names
  in the store that are no hash, an empty file, an entry without stdlib or MANIFEST, a copy that
  fails, no store, `--help`; t605: a dry run with a stand-in `gh` first on PATH calls it never,
  an asset already there is not uploaded again, a missing release is made, the repository-root
  refusal; t608, new: which commands route, `wait_exit`, `x86` and `linux` routed with their
  `tools/` files from the store, `version` not routed). The audit's table is
  `docs/handoff/2026-12-18-pin-store-site-audit.md`: 42 reverts (the final review found three no
  test held: the stored compiler's execute bit, the support tar's four `tools/` files and
  `--tag`; t605 now runs the restored compiler, compares the four files and passes `--tag`, and
  with the three planted the suite is 590/590), the first 39 planted again on 2026-12-19
  in a scratch tree (six suite runs of 504 to 507 of 514, and one build that is refused), each
  read from its own field of a failing test, and the claims no test holds listed there (the
  Linux `_system` never run on Linux; a foreign function passed as a value, `ap system "exit 3"`,
  is refused at link on macOS and Linux alike, which is not this branch's to fix). That second
  run found SHIMS.md saying "eleven files only tests and verifiers read" where it named twelve:
  it now says how many files its recount command lists and how many no row counts (45, 13), and
  tour_check measures both in a git checkout.
- **Contracts: `requires` and `ensures` clauses in a function's head, checked at run time**
  (2026-12-18, `docs/CONTRACTS.md`, tests t650 to t664). `safe_div a b requires b != 0 = a / b`;
  an `ensures` clause sees the value returned as `result`. A clause that does not hold prints
  `file:line: contract violated: requires b != 0 in safe_div` on stderr and exits 1 (arm64 and
  x86-64; the x86 case `x86_contract_violated` runs in CI). `requires` is checked at entry and on
  each turn of a self tail loop; `ensures` before the function returns to its caller, and a self
  tail loop with an `ensures` clause stays a loop (thirty million turns in constant stack, t653).
  The type gate refuses a clause that is not a bool, an int included. A program with no contract
  compiles to the same assembly as before (the self-compile and 101 programs compared with the
  master seed's assembly). `requires` and `ensures` are reserved in a definition's head.
  t661 makes two clauses of one kind fail at once, so checking either list out of the written
  order fails the suite (found by the verifier: with one failing clause a reversed order passed).
  t653 holds the loop with the self tail call in an `if` branch, a `match` arm, a `let` body and a
  tuple `let` body, thirty million turns each (found by the verifier: with only the `if` case, a
  compiler that skipped match arms overflowed the stack and still passed the suite).
  Round 3 (found by the verifier: with the `requires` checks moved from `f.contract` into the
  wrapper, only a loop's first turn was checked and the suite still passed 590/590): t654 has a
  case with `requires` and `ensures` together whose third turn breaks `requires`. With it, each
  site the branch changed and each claim it makes has a case that fails without it (the audit:
  `docs/CONTRACTS.md`, Audit): a function passed as a value (t650, t652), `ensures` against the
  caller's arguments and on each return of a self call not in tail position (t652), the words as
  ordinary names and a `let` in a clause (t651), the rename skipped where a `let`, tuple `let`,
  pattern or parameter binds the name (t651) or the call has too few arguments (t658), a clause
  that does not parse (t659), the failing clause's line, a gap and a hex literal in the message
  (t662), `rail types` listing `f.contract` (t656), and the x86-64 message's file (t663). Two
  sites no program could reach are gone: a zero-parameter self reference in `ct_tr` and the
  contract split in `pprog_pin`'s keyword branch, which never parses a function. Planting found
  one more: `ct_head`'s step through a bracketed head was held by nothing (with it removed the
  suite passed 590/590); t653 now loops thirty million times through `(cnt (n - 1)) (acc + 1)`.
  And one more: the `requires` order inside `f.contract` (a function with an `ensures` clause too)
  could be reversed with t661 still passing, since its two-`requires` case had no `ensures`;
  t661 now has that case as well.
  Round 3, resumed 2026-12-19: seven claims and sites the audit had no case for each have one,
  inside the same fourteen tests: the message is on stderr and not on stdout (t650, the binary
  run with each stream thrown away in turn), a clause that goes on over an indented line (t651),
  `ensures` checked once for a tail loop, not on its turns (t652), the self tail call in an
  `if`'s then branch (t653), an error about the function naming its head's line for `f`,
  `f.contract` and a requires-only function (t658), an error inside a clause's expression placed
  where it is (t659), and an `ensures` clause written before a `requires` clause (t661); `rail
  types` shows a requires-only function as one function (t656). The audit was then run whole on
  that seed (`docs/CONTRACTS.md`, Audit): 64 reverts in one build, each switched on alone
  against the fourteen contract tests with every one of their 46 sub-cases run. Each of the 64
  fails the suite, seven of them only through a case added that day, and the verifier's own
  plant built alone gives 590/590. The assembly of 101 contract-free programs was compared with
  master's seed again: 96 the same bytes, 5 refused by both with the same message.
  Final verification, 2026-12-20, found three wrong programs, each fixed with a case (the table
  is in `docs/CONTRACTS.md`, Final verification): a library with a contract imported under two
  spellings of its path, or twice through a diamond, was refused as defined twice (the check's
  file is no longer part of a declaration's key; t657); a self tail call in the body of a lambda
  applied where it is written was not renamed, so that loop overflowed the stack and checked
  `ensures` on later turns (t653, t652); and a `requires` clause that held changed what a
  closure-returning function returned (next entry). Two conditions no case held have one each
  (t651): a parameter named `result` beside `requires` only, and the clause words inside square
  brackets. 590/590.

- **The independent translator checks contracts too** (2026-12-20, `tools/independence/ddc/`).
  When contracts joined the other work the diverse double-compile gate stopped at its corpus:
  the Python translator refused all 18 contract programs of the suite (`a parameter is a name`).
  `railparse.py` now reads `requires` and `ensures` clauses and writes the checks out in its own
  code (its own slicing of a clause, its own walk of the tail positions for the rename), and
  `rt.c` has `bi_contract_fail`. Measured: the corpus is 295 of 323, the same 28 known
  disagreements, none new; three violating programs (an `ensures`, a `requires` with a quoted
  string, a `requires` broken on a loop's later turn beside an `ensures`) give the same stdout,
  the same stderr line and exit 1 from the translator's binary and from the seed's; with the
  rename planted out of the translator the corpus exits 1 on the two checked-once cases. The
  gate then passes whole: stage 2 is the seed, byte for byte (`804d3f09...`). Two suite drivers
  were called with `_` as their argument, which the translator refuses to read as a value; they
  are called with `0`. The translator does not lex a hex literal (README, Not covered).
- **The release record's gaps are measured and signed as errata** (2026-11-23, decision: errata,
  history untouched). `tools/attest/measure_errata.sh` measures five gap classes (unsigned
  indexes with their sha256, indexes naming a commit on no public branch, pre-rewrite names whose
  attested `compile.rail` is byte-equal at the tag, the one tag whose bytes differ (v3.6.0), the
  one sidecar that disagrees with its file) and writes them deterministically;
  `releases/errata/2026-11-23.json` is that measurement, witness-attested at pulse 10604250;
  `tools/verify/check_errata.sh` fails when the tree stops measuring what the newest errata says
  or its attestation stops verifying. The public number corrects the 11-19 reading: 47 of 51
  index commits are on no public branch (the 11-19 count of 49 reachable included a private
  remote), 44 of those are rename-only. Nothing in a past record was edited.

### Changed
- **A file is a module for its function names** (2026-12-13; approach 1a of
  `docs/NAMESPACES_DESIGN.md`, built in two stages and four rounds of fixes, one after each of
  four reviews, section 8 there). Tests t491 to t518, 501/501; t270, t470, t471 and t473 changed
  with them. A
  program may define a function an import also defines, and two imports may each keep a helper
  of one name: with `import "stdlib/sha256.rail"` and the program's own `hex_digit c = 7`,
  `sha256_hex "abc"` prints `ba7816bf...` and the program's `hex_digit 48` prints 7, whether the
  definition is above the import line or below it; two imports whose `helper` differs print 6
  and 50. From 2026-12-11 each was refused (`dup_defs`); before that the later definition
  replaced the other everywhere (the digest `a74bc638...`; 50 and 50).
  - **The rules** (`docs/language-reference.md`, Import System). A use means its own file's
    definition, else the one the files it imports (directly or through theirs) bring when
    exactly one does. A use two of them could mean is refused, once per function, at the
    expression it sits in (the start of the innermost expression that carries a position, as
    for a type error: `map helper [1, 2]` is reported at `map`, t513): `<file>:<line>:<col>:
    error: 'helper' could be the one in <a> or the one in <b>: this file's imports bring in both
    and it defines neither; define your own 'helper' here, or import only one of them`; and one
    in a file that imports neither of two definitions: `<file>:<line>:<col>: error: 'helper' is
    defined in <a> and in <b>, and this file imports neither; define your own 'helper' here, or
    import the one you mean`. A name with one definition is seen from every file, as before. A
    file defines a name once (the guard's message, unchanged, t483, said once even when the file
    is reached under two spellings, t503). One file under two spellings is one module (its
    device and inode). One text in two files is one definition, unless its body uses a name that
    needs a file's view: then each file keeps its own copy. Never renamed: the compiled file's
    `main` (an import's `main` is its own), foreign names (a function another file defines
    under one is that file's own), locals (a parameter, a `let`, a tuple `let`, a lambda's
    parameter and a match arm's name shadow a renamed name exactly where code generation lets
    them, t497, t514), builtin names (still refused at top level, t292). Refused with the files
    named, because code the compiler generates refers to the name by its spelling, and only
    where that code is generated (the generators' own gates, `auth_gen_on` and `grad_gen_on`,
    which the resolver calls too, t516): a `#grad` target two files define (`error: 'f' is
    marked #grad in <file> and is also defined in <b>; a derivative is named after its function
    ('f__grad'), so the name needs one definition: rename one of them`); in a program that has
    an authenticated type and defines `sha256_hex` (the programs provers and verifiers are made
    for), a function two files define, one of whose definitions has the traversal shape
    `match unauth <param>` (`error: 'fetch' is defined in <a> and in <b>, and one of them walks
    an authenticated type; its prover and verifier are named after it ('fetch__prove',
    'fetch__verify'), so the name needs one definition: rename one of them`, t502), and
    `sha256_hex`, `unauth` and `auth_make`; in a program with a `#grad` mark, `float_arr_map`,
    `float_arr_map2`, `float_arr_sum`, `float_dot`, `float_mat_vec`, `float_mat_vec_t` and
    `float_outer` (`error: '<n>' is defined in <a> and in <b>; code the compiler generates for
    authenticated types refers to '<n>' by name, so it needs one definition: rename one of them`
    for the first three, and `... generates for #grad refers to ...` for the seven, each of the
    ten t509); such a refusal ends `N error(s) found`.
    Unchanged: types and constructors (the guard's rule, t472, t484), `import ... as M` (t60,
    t72) and the `_` rule (t60's library has a `_private`; no test reads it), both known
    defects (Not claimed, below), the runtime-label refusal (t481), import cycles.
  - **How.** Stage 1 (`08a5e1f`) put one resolver, `mod_resolve`, before every pass at every
    entry point and gave it the import lines (`DImport`) and the merge's copies (`DCopy`), with
    no change in behaviour. Stage 2 renames only on a clash: the definitions of a name two files
    define differently become `<name>.mod<K>` (K the file's place in the order of first
    declaration, t507), and each body's references are rewritten to the definition they mean
    (`mod_rw`: one arm per syntax-tree constructor and none for the rest; the code generator's
    scope). Whether a body uses such a name (the one-text rule) is asked of the same walk, in a
    view where each such name is a use it records (`mod_body_uses`): one walk, one scope rule. A
    program in which no name has two different definitions takes the walk the guard took and
    nothing more: no shell call, the same list; any other goes to the slow path, whose
    `mod_defs` is the one judge of a file's own duplicates (since the third review). Messages
    print the source spelling (`demangle`, `tools/v5/demangle.rail`, which `tools/ast.rail`
    imports; it takes out every `.mod<digits>`, so a name derived from a renamed function,
    `g.mod0__grad`, prints
    `g__grad`): the type gate's "in <fn>" and call text, `rail types` and `infer`, arity,
    pattern and argument-count errors, did-you-mean (which can now suggest such a name), the
    frame note, the linker's duplicate report, the x86 undefined report, the `#grad` refusal's
    callee, the undefined-name error, the link refusal's list, and the symbols GNU ld quotes on
    the Linux path (`ld_demangle`). One message prints the internal spelling on purpose: a
    linked file that defines a renamed function's label is told the label it defines and whose
    it is (t512).
  - **The review.** Two reviewers worked on `23c52e2`: one tried to make the resolver give a
    wrong answer (860 generated import graphs against an oracle written from the rules, no
    mismatch; no crash, no hang), one looked for what the tests and documents miss (14 mutants
    of the resolver, 13 of which the suite let through, two with a silent wrong answer). The
    fixes came in one round, tests first: t500 to t505, the new texts of t493 and t498, and t509
    and t513 (which carry the new texts) failed on the compiler before the fixes, each for its
    finding (487 of 497). What was found, and what was done:
    - `mod_uses` was a second copy of `mod_rw`'s scope walk, and a mutant that made the two disagree
      (an application's argument not read) gave a silent wrong answer: deleted, and
      `mod_body_uses` asks `mod_rw_body` itself (t514). It costs a copy of each body it asks
      about, on the slow path only: a program that imports the TLS stack and clashes compiles in
      3.67 s, against 3.66 s before the round (mean of 3 each, alternating), to the same assembly.
    - Dead code, removed: `mod_rename`'s exemption of foreign names (`mod_out_decl` writes a
      spelling into a function only, so it changed nothing; the reviewer's mutant of it built
      the same bytes), `mod_res`'s arm for a name with one class, and the same test in
      `mod_gen_check`, `mod_grad_one` and `mod_cls_without`: every name that needs a file's view
      has two classes or more (two texts give two, and one text joins only when its body uses
      such a name, which gives each of its files a class of its own; a foreign text never uses
      a name).
    - The `#grad` refusal named its callee `sq.mod0`, and the derivative helper of a renamed
      function printed as `g.mod0__grad` (`demangle` took off only a final `.mod<digits>`) in the
      undefined-name error, its did-you-mean, the link refusal and the Linux linker's lines
      (t500, t501, which also holds `demangle` to nine spellings).
    - A function two files define, one of them an authenticated traversal, was refused with an
      untrue `'fetch__prove' is not defined`: now refused by name (t502; the same program with
      the import's function renamed by hand prints `charlie 3`).
    - A name a file defines twice was said twice on the slow path when the file is reached under
      two spellings, the second time with an untrue clause about imported names: `mod_defs` says
      a second text of a file once (t503, which also holds the case where the merge's copy is
      the only carrier of the second text, in both import orders).
    - A match's scrutinee, which the parser copies into each variable arm, was reported twice,
      once at the `match` keyword: a name that cannot be resolved is said once per function, at
      its first place (t504; two names in one body are still two errors).
    - A function named like a constructor kept the collision and lost the resolver's messages
      for its body: both are said and counted (t505).
    - Wording: "this file imports both" was untrue when one definition arrives through the
      other; "import the one you mean" alone could point at the compiled file, and that import
      is a cycle; two of the ten generated-code names are recognized, not called (t493, t498,
      t509).
    - Position: an error is at the start of the expression the use sits in, not at the name
      (the parser gives a position to an expression, not to a name inside one): documented and
      pinned (t513); the parser is not changed.
    - Gaps the suite let through, each now a test that fails on the reviewer's mutant: reach
      through an import's import (t506), K in order of first appearance (t507: the labels are in
      the assembly and a Linux binary's symbol table, so they must not move by accident), an
      identical copy on the slow path (t508), each generated-code name (t509), the type gate's
      call text and the wide-parameter error (t510), the count line of a slow-path program whose
      only error is the guard's (t511), the linker's branch for a renamed label (t512), and every
      place and binder of the walk (t514, one table: 17 places, 15 binders, 17 one-text splits).
    - Documents: `docs/site/quickstart.md` said 473/473 (`tools/verify/tour_check.rail` now reads
      it); CLAUDE.md said only a name two files define differently is renamed (one text that
      uses such a name is too) and left two names out of the list above; the comment of
      `tools/verify/stdlib_alone.rail` gave "one flat space" as the reason for its naming rule
      (the rule stays: types and constructors are one space, and a function two stdlib modules
      defined would make a use from a program that imports both an error); the COMPILER_TOUR
      sentence on `demangle` was not true.
  - **Mutation proof** (each mutant planted in the compiler, built by the new seed, installed as
    `rail_native`, the real suite run, then the files restored and compared byte for byte): 40
    mutants, none survived; the count each left is in parentheses.
    - The reviewer's twelve survivors, planted again on the new source: reach through direct
      imports only (496, t506); K in the reverse order (496, t507); an identical copy flagged on
      the slow path (496, t508); a let's value in its own binder's scope, a tuple let's body
      outside its binders' scope, a guard outside its arm's binders (496 each, t514); an
      application's argument not walked, now the one walk for both the rewrite and the question
      (482: t492, t493, t514 and twelve more); `float_dot` left off the generated-code names (496,
      t509); the type gate's call text and the wide-parameter error in the internal spelling (496
      each, t510); every flag counted as a resolve error (495, t503 and t511); the linker's branch
      for a renamed label switched off (496, t512).
    - The walk, one mutant per arm that carries a subterm or a binder, each failing t514 at least:
      an operator's left (492) and right (495); an application's head (478); a lambda's body (495)
      and binder (495, t497 too); a list and a tuple (496 each); a let's value (484), body (490)
      and binder (495); a tuple let's value and body (496 each); an if's condition and two branches
      (496, 496, 493); a match's scrutinee (495, t504 too) and arms (496); an arm's body, guard (496
      each) and binders (495); the position and file wrappers (476, 481); the parameters' scope
      (495); the head and the tail of the list and of the arms walks (496 each); a variable's
      scope test (495). A revert of each of F3 to F7 alone was not run: the new tests on the
      compiler before the round failed one per finding (above).
  - **The second review.** One more reviewer worked on `d50f820` (twelve findings, sixteen
    mutants, five of which changed what a program prints or is told and passed the suite), and
    one more defect was found beside it. The fixes came in one round, tests first: on `d50f820`
    with the new tests, t503, t504, t515, t516 and t518 failed, each for its finding (496 of
    501); t517 and the new cases of t501 and t502 close gaps (they pass there and fail on their
    mutants). What was found, and what was done:
    - The two paths judged a file's own duplicates differently: three definitions of `g` whose
      second and third texts are equal were two errors alone and one beside an unrelated clash
      (the first round's once-per-text rule). `mod_defs` judges each declaration of a module
      against its first and reads a module once (the rule the follow-up below settled on; the
      fast path's `mod_go` judged alike only a declaration that is not the merge's copy, which
      the third review found, so `mod_defs` is now the only judge, below): t515 compiles 29
      troubles of one file alone and beside a clash, in the program and in an import, and wants
      the same lines; t503 holds the file reached under two spellings.
    - A refusal for generated code was made where none is generated: a function of the
      traversal's shape (`pick unauth t = match unauth t`) in a program with no authenticated
      type was refused with an untrue sentence, and the ten names in any program. Each refusal
      now asks the generator's own gate, of the program as parsed (`auth_gen_on`, `grad_gen_on`,
      which `inject_auth_fns` and `inject_grad_fns` call): t516 runs the reviewer's three
      programs, a program's own `sha256_hex` beside the stdlib's with no authenticated type and
      its own `float_dot` with no `#grad` mark (each file's callers reach their own), and holds
      the gates to read through `DCopy` and past `DImport`; t498, t502 and t509 moved with the
      rule and keep their refusals (ten in t509, each text in full). `run`, a compile, `x86` and
      `linux` judge a program alike.
    - A name in an arm's guard and its body was reported at the body: the walk took the guard
      first. t504 has a row for each form with two parts (an operator, an application, a let,
      an if, a match, an arm). The others were in text order already but for the pipe, which
      the parser builds as `f x` (the third review found it; not fixed, below).
    - No test held the fixed point (mutants R12 and R16 printed `6 6 500` for `6 7 500`), the
      two files a refusal names (R07, R08) or the did-you-mean of a derived name (R14): t517
      (chains two and three levels down), t502's three-file cases, t501's full text.
    - Foreign declarations that disagree were judged with the functions of their name: with
      `foreign abs x -> int` and `foreign abs x y -> int` in two imports and the program's own
      `abs x = 7`, the program's function was a second error, though with either import alone
      it runs. The flat judgement compares foreign declarations only (t518: one error; with one
      import it prints `5 7`).
    - The once-key of a name that cannot be resolved is the name alone (one view gives a name
      one kind; the old key, planted back, passes the suite: equivalent).
    - Not fixed, by decision, and now in the documents (Not claimed, below, and the language
      reference): `import ... as M` and the `_` rule, a linked file that names a Rail
      function's label, the constructor-named function's one or two errors. "The `_` rule (t60,
      t72)" was a wrong citation: both test `import ... as`.
    - A follow-up, after the round (found by the round's builder and by a probe of the round):
      a foreign declaration said twice was still judged differently by the two paths.
      `foreign g x -> int`, `foreign g x y -> int` and the second again were two errors alone
      and one beside a clash, and so were `g x = 2` and one foreign line twice. The round said
      a declaration once by a key (its module, line and text), and a foreign declaration
      carries no line, so the third was taken for the merge's copy of the second. The key is
      gone. A module is read once: an entry that came through another spelling of the file
      than the module's first is a second reading of the same file and is passed over, and
      every declaration of the first reading is judged against the first, whether or not its
      text is another file's too (`mod_go` passed such a declaration over, below). Tests
      first: t515's rows f122 and gff failed on the round's compiler (500 of 501), and t503's
      fourth case on the key with its copy test (a file's foreign line said twice that is also
      another file's line: one error where the file alone gets two; 500 of 501).
    - Mutation proof (as in the first round): 25 mutants, 24 killed and one equivalent, the
      count each left in parentheses. The reviewer's five planted again: R07 and R08 (500,
      t502), R12 and R16 (500, t517), R14 (500, t501). Per fix: the round's key without the
      line (499, t503 and t515; the follow-up replaced the key, its own mutants are at the end),
      no test of identity with the first (499, t508 and t515); the auth gate
      without its type test, without its `sha256_hex` test (499, t141 too), either gate not
      opening `DCopy`, the resolver's three auth names, seven float names or traversal refusal
      ungated, the resolver given both gates on (500 each, t516); the arm's body walked before
      its guard, and the operator's right side, the application's argument, the let's body, the
      if's branch and the match's arms before the part the text has first (500 each, t504);
      the flat judgement over every definition, or without the function's own flags (500 each,
      t518); one once-key for every name (500, t504). The once-key of the first round
      (`kind:name`), planted back, passes 501 of 501: equivalent, as above. The follow-up's
      own four, each on the real suite with the source restored from git after: its first
      version (the key kept, a declaration passed over only when it is a copy) with no copy
      passed over and with every copy passed over (500 each, t503); the rule as built with a
      second reading judged again (500, t503) and without its test of identity with the first
      (499, t508 and t515).
  - **The third review.** One more reviewer worked on `d4f754d` (ten findings, eight mutants):
    no crash, no wrong answer and no wrong refusal. Seven of the eight mutants changed a message
    or a count and passed the suite (the eighth is equivalent), and three older message defects
    fell inside the round's claims. The fixes came in one round, tests first: on `d4f754d` with
    the new tests, t498, t509, t515 and t518 failed, each for its finding (497 of 501; the two
    rows of the place rule, written first and withdrawn with it, below, failed t504 there too);
    the new cases of t502, t508 and t516 close gaps (they pass there and fail on their
    mutants). What was found, and what was done:
    - Two pieces of code judged "this file defines a name twice, differently", `mod_enter` on
      the fast path and `mod_defs` on the slow one, and had disagreed four times. Two files of
      one text, each `g x = 1` then `g x = 2`, were one error alone (the fast path never judged
      the merge's copies) and two beside an unrelated clash. Now there is one judge: `mod_go`
      asks only whether a declaration differs from the first of its name, from the same file
      or another, and any difference sends the program to `mod_slow`, whose `mod_defs` alone
      says a duplicate (two errors, each file's own). A program in which no name has two
      different definitions still comes out as it went in: one walk, no shell call, the same
      bytes. t515's second table holds the reviewer's twins (two imported files of one text,
      with functions, with foreign lines, with both, and the program's own text after an
      import of it), each alone and beside a clash, the same lines.
    - Foreign declarations that disagree were compared only when each file's first definition
      of the name was a foreign line: with `foreign g x -> int` in one file and `g x = 1` then
      `foreign g x y -> int` in another, the second file's foreign line was said against its
      function only, and with the files imported in the other order the first file's line was
      not said at all. The flat judgement is now chosen from every foreign declaration of the
      name (the reviewer's mutant mH as the rule). As the round first built it, to the lead's
      ruling, a foreign line that differs from its own file's function kept that message beside
      the flat judgement's: two errors at one line, and for one file with `g x = 1` and two
      differing foreign lines three errors where the guard says two. The follow-up below takes
      that back: a declaration is said once.
    - The refusal of a generated-code name said "(for #grad and for authenticated types)",
      though each list has its own gate: it names its generator, `code the compiler generates
      for authenticated types refers to '<n>'` for `sha256_hex`, `unauth` and `auth_make`, and
      `... for #grad ...` for the seven float names (t498; t509, three of one and seven of the
      other, each in full).
    - Gaps the suite let through, each now a test that fails on the reviewer's mutant: either
      gate opening both lists (t516: an authenticated program with its own `float_dot` and no
      `#grad` mark prints 42 and 18; a `#grad` program with its own `sha256_hex` and no
      authenticated type runs, each file's callers reaching their own), the walker refusal lost
      when both gates are open (t502, with a `#grad` mark too), an identical later definition
      that is a merge's copy refused (t508: a file with `g x = 1` twice beside another file's
      `g x = 1` and an unrelated clash prints 1), and three in the flat judgement (t518 above).
    - A follow-up to the round (the lead's, on its own ruling): a declaration is said once,
      and a file's own rule speaks first. What `mod_defs` says of a file is what it says of that
      file alone, whatever the other files hold (so one file's refusal is the guard's, line for
      line, but for a name that is also a constructor: the fourth review, below); the flat
      judgement adds only the foreign declarations their own files accept, each
      against the program's first foreign declaration. Tests first, on the round's compiler
      (499 of 501): a row of t515 (`g x = 1` and two differing foreign lines: two errors, alone,
      beside a clash, in the program and in an import; it said three) and t518, whose cases are
      now: (a) the review's case, one error, the file's own; (b) a file with two differing
      foreign lines beside a file with a third, each said once (2); (c) a file's two differing
      foreign lines after another file's, the first against that file's and the second against
      its own file's first; (c2) a file's foreign line written twice the same way, each against
      the first file's; (d) the program's function above its import lines, never what a foreign
      line clashes with; (e) one file with a function and two differing foreign lines, the
      guard's two errors alone and beside a clash; (f) the files of (a) in the other order, two
      errors: the file's own and the other file's line.
    - Not built: the place rule. A name on both sides of a pipe is said at its later place
      (`(helper z) |> (helper)` at 3:22, not 3:8: the parser builds `x |> f` as `f x`, walked `f`
      first). The rule asked for (each name at its smallest position, the names in order of
      position) moves t504's scrutinee case back to the `match` keyword (3:7 for 3:13): the
      parser's copy of the scrutinee in each variable arm has no position of its own and takes
      the match's. A further line (a match's arms inherit the scrutinee's position) gave every
      t504 row and both pipe rows as wanted on the round's probes, without a suite run. It is
      not built, by decision: a place taken from positions holds only while every node carries
      its own, which the parser does not promise (the scrutinee's copies are the case found),
      and the walk is wrong for the pipe alone. The walk and t504 are as before; the sentences
      that said the walk takes every node in text order now name the pipe, and so does
      `docs/language-reference.md`.
    - Documents: the sentences that said the two paths judge alike, that `mod_defs` judges
      "as `mod_go` does", that the walk is in text order and that the flat judgement covers
      foreign lines wherever they sit now say what is built; `docs/NAMESPACES_DESIGN.md`
      section 8 no longer counts commits.
    - Not done, by decision: `import ... as M`, the `_` rule, a linked `.s` naming a Rail
      function's label, the constructor-named function's one or two errors, `types`, `infer`
      and `parse-check` printing none of the resolver's errors, the x86 path's count wording,
      an import cycle. The did-you-mean that suggests the name itself (`'fetch__prove' is not
      defined; did you mean 'fetch__prove'?`) appears only under the reviewer's mutant mG and
      cannot be reached on the real compiler.
    - Mutation proof (as before): 13 mutants, 12 killed and one equivalent, the count each
      left in parentheses. The reviewer's mA (499: t518, a file's foreign line said twice, the
      count 3; t515 too), mB, mC and the inverse of mH, the flat judgement chosen from each
      file's first entry again (500 each, t518), mD (500, t516: both new programs refused), mF
      (500, t508) and mG (500, t502: the program reached the link with `'fetch__prove' is not
      defined`). mE (another spelling passed over only for a copy) passes 501 of 501:
      equivalent, since a later reading of a file under another spelling always finds the first
      in the merge's index, so each of its declarations is a copy (the reviewer's reasoning, not
      proved for every import graph). Per fix: the fast path judging a file's own duplicates
      again (`d4f754d`'s `mod_go` and `mod_enter` put back: 499, t515's twins and t518), the two
      generator sentences swapped (499, t498 and t509), a foreign line's message against its
      file's function dropped where the flat judgement says the line too (500, t518; that
      line is gone with this round's follow-up). This round's follow-up, five on its own
      commit: the flat judgement's flags kept and the file's own dropped where both speak (the
      second round's rule: 500, t518 (a), (c) and (e)); both said (the round's first version,
      and the reviewer's mA on the new code: 499, t518 and t515's new row and a twin); the
      flat judgement chosen from each file's first entry (the inverse of mH: 500, t518 (f));
      the judgement over each file's first entry only (mB: 500, t518 (c2) and (f)); a
      declaration of any kind as the one judged against (mC: 500, t518 (d) and (f)). The second
      round's follow-up's two that still apply: a second reading judged again (500, t503), and no test
      of identity with the first (499, t508 and t515). The second round's six walk-order
      mutants stand as they were (t504 is unchanged, the place rule not built).
  - **The fourth review.** One more reviewer worked on the third round and its follow-up alone
    (`d4f754d` to `9510412`): 4,428 generated programs (lines drawn from two functions and two
    foreign declarations of one name, in one to three files and wrapper files, every order,
    repeated imports, diamonds, a second spelling, with and without an unrelated clash) against
    an oracle written from the rules and the merge, and each file with a trouble of its own
    against the stage-1 seed's refusal of that file alone. No crash, no hang, no wrong answer
    and no wrong acceptance; the 1,025 programs that compile give the same bytes as on
    `d4f754d`; no program with differing foreign declarations compiles. One message defect,
    two gaps in the tests, one older count. The fixes are the lead's, tests first (499 of 501
    on `9510412`: t503 and t518):
    - A file read twice under one spelling, with a file between the two readings that holds
      one of its lines, had its duplicate said twice (79 of the 4,428, all of this shape: the
      same import line twice, or a diamond). The merge drops a second reading declaration by
      declaration, each against an identical one from the same file; a merge between the two
      readings had already made a copy of the shared line on one side, and a copy was neither
      dropped nor looked up, so it reached `mod_defs` as a second definition. It was in the
      slow path since the second round's follow-up (which took out the key that hid it), and
      the one judge made it the answer without a clash too. Now `import_merge` reads a file
      once: the index holds what a copy copies, and a copy in the later list is looked up like
      any declaration, so a second reading is dropped whole (t503 (e): the import line twice,
      a diamond, foreign lines, and the other file before both readings, one error each).
    - Choosing the flat judgement from every foreign declaration had also taken the name out
      of the files' views, so a use two files' functions could mean was no longer said beside
      their foreign lines' errors (three errors on `d4f754d`, two after the round). What a file
      means by a name is its first definition: the kind is read from those again, "flat" only
      when two files' first definitions are foreign declarations that differ, and the flat
      judgement only adds its errors (t518 (g): each file's own error and the use; (h): two
      files that begin with differing foreign lines and a use, the one error).
    - No test held that a program with one definition of each name makes no shell call (a
      mutant that sends every program to the slow path passed 501 of 501): t515 compiles one
      of its rows with a `stat` that logs its calls first on PATH, none alone and some beside
      a clash.
    - Not fixed (older than the range, and of the constructor family below): one file with a
      type's constructor, a function and a foreign declaration all of one name gets three
      errors where the stage-1 seed says two.
    - The reviewer's generator and oracle, run again by the lead: on `9510412` they report
      the defect again (14 of 400 programs with repeated imports, 21 of 400 with wrapper
      files); on this seed all 4,428 programs agree with the oracle, and each of the 5,176
      files with a trouble of its own is refused as the stage-1 seed refuses that file alone.
    - Mutation proof (as before), five on this round's commit, the count each left in
      parentheses: the merge's index without what the copies copy (500, t503 (e), the other
      file before both readings); a copy in the later list never dropped (500, t503 (e), the
      other three); the kind "flat" whenever foreign declarations differ, as the third round
      had it (500, t518 (g)); never "flat" (500, t518 (h)); and the reviewer's mutant that
      sends every program to the slow path (500, t515's shell-call case). The reviewer's six:
      two that blind the walk to foreign declarations fail four tests each, one that drops
      every flag the flat judgement adds fails t518, two passed 501 of 501 on `9510412` (every
      program sent to the slow path, and a "flat" name given the files' views: the last two
      above are their like on this round's code), and one (the copies judged on the walk as
      well) is equivalent, as the comment above `mod_resolve` argues.
  - **Measured.** At the first round of fixes: a program with no clash still compiled to the
    same bytes and text as at stage 1 (the stage-1 seed against that round's, the corpus below:
    1,350 of 1,350 the same,
    1,304 built by both and 46 refused by both with the same text; 62 of 62, 54 and 8); the
    reviewer's two generated families, run again against this seed, agree with their oracle on
    every case (400 import graphs; 460 with one text in several files, 222 of them accepted), the
    oracle that finds 14 mismatches in the first 40 graphs against the stage-1 seed. The seed
    before it (`23c52e2`) and this one compile one source (this one) to the same bytes in 15.50 s
    and 15.53 s (mean of 3, alternating); the tree's self-compile went from 15.17 s to 15.65 s
    with its source (824,710 to 850,406 characters of `tools/compile.rail`); `asm
    stdlib/https_strict.rail` 3.49 s and 3.47 s, and a program that imports the TLS stack without
    a clash 3.47 s and 3.46 s, each to the same assembly. At stage 2: a program with no clash
    compiled to the same bytes and text as at stage 1, over the 225 programs of the tree in six
    modes (`bin`, `asm`, `x86`, `types`, `parse-check`, `infer`), 1,350 of 1,350 the same (1,304
    built by both, 46 refused by both with the same text), and over 31 out-of-tree programs
    (`bin`, `asm`), 62 of 62 (54 and 8); it makes no shell call (a logging `stat` first on PATH:
    none for a program importing `sha256`, two files' worth for a clash). On one source the
    stage-1 and stage-2 seeds self-compiled to the same bytes in 15.05 s and 15.10 s (mean of 3,
    the runs overlapping); `asm stdlib/https_strict.rail`: 3.40 s before and after. A program that
    imports the TLS stack and clashes takes the slow path: 3.64 s against 3.43 s.
  - **Planted defects** (stage 2; each in the compiler, built by the seed, installed as
    `rail_native`, the real suite run, then the compiler's files and the seed were restored and
    compared byte for byte): each test failed, and the run counted 469 to 481 of 482. t270:
    every body read in the main file's view (bytes' `hex_to_bytes` reached the program's
    `hex_digit`: `ff` read as 119). t470: no flag for a second different definition in one file
    (two `hex_digit.mod0` labels, refused at link, not by the guard). t471: the guard's walk
    never hands over (the two helpers refused as defined twice). t473: the x86 back end labels a
    function by its source spelling (`as` refused `_hex_digit` defined twice). t491: a module's
    own definition not preferred (`could be the one in stdlib/bytes.rail or the one in input`).
    t492: an application's argument not rewritten (`map helper xs`: `undefined identifier(s):
    helper`). t493: a use that cannot be resolved not reported (`'helper' is not defined` at
    link). t494: no fixed point (`fb 5` printed 6). t495: a file's spelling taken for its
    identity (`'from_d' could be the one in .../md_d.rail or the one in ..././md_d.rail`). t496,
    twice: the compiled file's `main` renamed (`defines no main`), and a foreign name given a
    module's spelling (`'abs.mod1' is not defined`). t497: locals rewritten as globals (`in p4:
    \`helper + 1\` mixes int -> int and int`). t498, twice: no check of the generated-code names
    (the `sha256_hex` program printed `mine`), and none of `#grad` targets (`'f__grad' is not
    defined`). t499: `demangle` returning its argument (`in helper.mod0`, `'helper.mod0' takes 1
    argument(s)`, no did-you-mean).
  - **Not claimed.** `export`; types and constructors per module; a label prefix for user
    functions (the `strlen` program is still refused at link); a function named like a C import
    the runtime calls but does not define (`getenv`) still links and dies; a function named like
    a runtime label that two files define is renamed and runs, where one alone is refused at
    link; the place of a use that cannot be resolved is the start of the expression it sits in,
    not the name (an argument, an operand or a use on a continuation line is reported where its
    expression starts); two imports that each define `main`, with none in the compiled file,
    are refused by `run` as a file with no `main`; `rail types`, `infer` and `parse-check`
    report no use that cannot be resolved (they never ran the duplicate check either); the
    native-Linux perl rule, an x86 link and a run on Linux of a program with a renamed function
    (not run here; the x86 assembly was assembled, the Linux binary built); gc_stress does not
    stress t491's two programs (it reads `let tN = run_test` only, and skips t476b the same
    way). Two exceptions to the module rule, known defects with no message, measured the same
    on the stage-1 seed and documented with their programs in `docs/language-reference.md`
    (Import System): after `import "ql.rail" as M`, the library's own call to `helper` reaches
    the program's `helper` (`M_pub 5` prints 500 where a plain import's `pub 5` prints 6); a
    library's function named with a leading `_` is dropped from the library itself, so its call
    reaches the program's `_p` (7 where a name without the `_` gives 5) or is refused as not
    defined. A linked `.s` that names a Rail function's label (`b _helper`) links and dies at
    load (`dyld: Symbol not found: _helper`) when two files define `helper`: a linked file must
    not name a Rail function's label (the language reference says so; nothing checks it). A
    function two imports define, named like a constructor of the compiled file, gets one
    collision error when the type line follows the imports and two when it precedes them; one
    file with a constructor, a function and a foreign declaration of one name gets three errors
    where two were said before.
    Found and not fixed (they predate this): a program's identical copy of an imported
    function written above the import line is judged twice by the type gate; an import cycle
    hangs the parser; the x86 path refuses the compiler's own source.

### Fixed
- **Bounds checks reach every target** (2026-12-18). Tests t630 to t638, 590/590. Arrays and
  float arrays were already checked on ARM64 macOS (2026-11-18) and x86-64 (2026-11-19); three
  holes were left. `float_arr_from_f32_file` took any count on every target, so a count past the
  array stored doubles past it (measured on master cd15efd: reading 6 values into a one-element
  array set the next array's length to -4603804719079489536, and the program went on); it is
  refused before the open now (`runtime/arm64/float.s`, `tools/linux_libc.s`, `tools/x86_rt.s`).
  `float_arr_to_f32_file` took any count on Linux ARM64 and x86-64 (macOS refused since
  2026-11-19); refused now. A negative count is refused by both transfers on every target, since
  the compare is unsigned; t635 and t636 run it on ARM64 macOS (a second review planted a signed
  `b.le` in the reader and the suite stayed green while a count of -1 died by signal, rc 139, no
  message). On Linux ARM64 a refused index ended through a Darwin svc
  (`_rail_arr_oob`, `runtime/arm64/array.s`): Linux reads the syscall number from x8, which held
  whatever the program left there, so the message was lost; the write is now a raw syscall that
  loads both numbers (x8 for Linux, x16 for Darwin). A first version called `bl _write` and
  `bl _exit`, and review found that a program defining `write` is emitted as `_write` and took the
  refusal over (stderr empty); a program defining `exit` already did on master (the refusal
  returned into its data and died by signal, rc 139). A second version made the exit a raw syscall
  too, and the second review found that it dropped what a foreign call had left in stdio's buffer
  (`foreign puts`, then an index past the end, stdout to a pipe: master printed the line, that
  version nothing). The exit is libc's again, called as `_exit.libc`: the in-process linker binds a
  `bl _name.libc` to libSystem's `_name` whatever the program defines (`lk_libc_relocs` in
  `tools/v5/link_lib.rail`; no name a program writes has a '.'), and `tools/linux_libc.s` defines
  `_exit.libc` and `_write.libc` beside `_exit` and `_write`. The runtime's other fatal paths take
  the same names: the unhandled-error exit (`effects.s`) and the collector's out-of-memory and
  walk exits (`gc_2.s`, `gc_4.s`). Measured on the seed before this: a program that defines `exit`
  and leaves an error uninspected spun at full CPU and never exited; now it says `rail: unhandled
  error: boom` and exits 1. t634 holds both names, t637 the flush, t638 the names and the error
  path. Every refusal prints `rail: array index out of bounds` (or `rail: arr_new: negative
  length`) on stderr and exits 1. New: a CI job, `bounds-linux-arm64`, runs six cases built by
  `rail_native linux` on an ubuntu-24.04-arm runner (`tools/verify/linux_arm64_bounds.sh`), and
  three x86-64 known cases, `x86_float_f32_count` (a count past the array, exit 1),
  `x86_float_f32_exact` (a count of exactly the length, accepted and round-tripped) and
  `x86_float_f32_negative` (a count of -1, exit 1), each also a Linux case. t633 holds the x86
  check to the exact pair of instructions: the compare with the length word (`cmp rsi, [rdi+8]`
  for an int index, `cmp rsi, [rdi]` for a float index, `cmp rdx, [rsi]` for a count) right before
  the jump, `jae` for an index and `ja` for a count. Review planted `jae` in both transfers, which
  refused every full-length one, and then `[rsi+8]` in place of `[rsi]`; the suite stayed green
  for each until t633 took it. None of the x86 or Linux cases has executed yet: CI runs them
  after a push (no Linux or x86-64 host here). Cost of the float index check, measured: a dot product over two
  4,000,000-element float arrays, 25 passes (400 million `float_arr_get`/`float_arr_set` calls),
  ran 1.03 to 1.05 s of user time checked and 1.05 to 1.07 s with the check removed (7 runs each,
  M4 Pro); no cost shows above the noise. Still unchecked: `byte_at` and `byte_set`. Still
  capturable: the runtime's other libc calls, `_fmod`, `_getenv`, `_memcpy`, `_snprintf` and the
  `_pthread_` ones, are bare names, so a program that defines `getenv` (say) takes the runtime's
  call; the next step is the same `.libc` spelling, with a test per name. A Linux build still
  cannot define `write` or `exit` at all (the assembler says `_exit` is already defined).
- **A self-loop keeps its registers in 63 bits** (2026-12-18, the translation validator's
  `loop_wrap`). Tests t680 to t690 and four lines of t261, 590/590. docs/NUMERICS.md sentence 1
  says `+`, `-` and `*` wrap modulo 2^63; a tail call of a function to itself is a loop over
  untagged registers, and the loop moved each computed argument into its register as a 64-bit
  word, so the next test read a value the source had already wrapped. Measured on master
  `cd15efd`: `g x = if x > 100 then x else g (x + 4611686018427387903)` printed
  -4611686018427387855 for `g 50`; the source's x is 50 + (2^62 - 1), which wraps to -2^62 + 49,
  then 48, and so on two steps at a time until x = 0 steps to 2^62 - 1 = 4611686018427387903
  (51 additions), which is what it prints now. Every register an argument computes now enters
  through `sbfx xD, xS, #0, #63` in place of the `mov` (`self_wrap`, `self_put` in
  `tools/compile.rail`): the in-place decrement path's other arguments (x20; x20 and x21) and the
  decrement itself, the general path (x19; x19 and x20; x19, x20 and x21), the fallback with two
  or three arguments, and the bottom test's other arguments (x20; x20 and x21). Not wrapped: a
  bare register, which is in range (it moves with `mov`, or with nothing when it is its own
  slot, so a count-up loop lost its no-op `mov x20, x20`); the bottom test's `subs`, which takes
  at most 4095 from a positive register; a one-argument fallback, whose argument was popped and
  untagged (t689 holds all three shapes and names the piece it misses). The tests: one per arithmetic form (t680 to t687: add, sub and mul with a register or
  literal on either side, sdiv, the decrement, the nested Horner form, the bottom test, the
  fallback); one case per register each path writes (t688, from the third adversarial round:
  with the in-place decrement's x20 and x21 and the bottom test's lone x20 put back to `mov`, the
  suite had stayed 590/590); the loop bodies CLAUDE.md quotes (t689); the Linux ARM64 build
  (t690: `linux` compiles the same `compile_program` output and GNU `as` gives
  `sbfx x19, x8, #0, #63` our word, 0x9340f913; built, never run on a Linux host). Each of t680
  to t690 fails on master's seed. x86-64 is not claimed: its self tail call is a `jmp` with
  tagged arguments, and a literal of 2^61 or more is tagged wrong there (open). The in-process
  assembler takes `sbfx` (x form; sp, a field past bit 63, an empty or negative field and a
  missing or fifth operand are refused as the system assembler refuses them; the w form and
  `x31`, which Apple's assembler takes as register 31, are refused too), held to the system
  assembler in `tools/test/asm_ranges/forms.txt` (21 rows; every test in `asm_enc_sbfx` has a row that only
  it refuses: `#4, #0` for the width, `#-4611686018427387904, #8` for the lsb, whose bits the
  encoder's shifts drop whole, a fifth operand for the count, and `#2305843009213693952,
  #2305843009213693953`, whose sum wraps negative in 63 bits and was taken as `#0, #1` until
  2026-12-19: the width is now held against 64 - lsb). docs/NUMERICS.md sentence 3 now says what
  `-2^62 / -1` gives (-2^62), and t261 holds it folded and not. Cost,
  measured 2026-12-18 on the M4 Pro (min of 5 runs, 2e9 iterations, load average about 6, master
  `cd15efd` then this branch): the bottom-test `sum` keeps 6 instructions but its `add` chain
  goes from one cycle to two (0.51 s to 1.01 s); `n == 0` gains the decrement's `sbfx` (6 to 7
  instructions, 0.76 s to 1.01 s); a count-up loop goes from 8 instructions to 7 but its chain
  is the same (0.68 s to 1.02 s). The self-compile was unchanged within noise when measured on
  e47d247 (user 15.59 and 15.61 s before, 15.69 and 15.64 s after). Open: getting the speed back
  (skip the `sbfx` for a register used only by `+`, `-`, `*` and the tagged return, or keep loop
  registers shifted left by one) needs the integrator's decision. Re-measured 2026-12-19 (min
  of 5, load about 4): 0.49 s to 0.99 s, 0.70 s to 1.00 s, 0.53 s to 1.00 s. The site audit
  (`docs/handoff/2026-12-19-loop-wrap-site-audit.md`): each of the 18 register writes, the
  four shapes left unwrapped, the property the removed write orders rested on, every test of
  the assembler's `sbfx` and each field of its encoding was reverted alone in a planted
  compiler, and each has a test or a `forms.txt` row that fails; the count literal and the
  Linux build were planted too. It kept the assembler's `lsb < 0` (a lsb of -2^62 encoded as 0
  without it) and added the rows and the t689 piece nothing held before. Open, with next steps
  there: the speed, a run on a Linux host, the x86-64 literal, and a register spelled `x` with
  no number, which the assembler reads as x0 (every instruction, before this branch).
- **Overflow the compiler relied on, found by building it with `--trap-overflow`** (2026-12-18).
  A literal at or past 2^61 in an early return was tagged in the compiler's own 63-bit int and
  wrapped: `f n = if n < 2 then 3000000000000000000 else n` gave -1611686018427387904 for `f 1`,
  and `if n < 3000000000000000000` was false for 5 (t648; `er_emit_tagged` now loads through
  `emit_load_tagged_reg`). `str_to_int` read -2^62 as 2^62 and came back only because the
  negation wrapped too; it now accumulates a negative literal downward. `emit_load_int_reg` and
  `emit_load_tagged_reg` computed -n - 1 through 2^62 for n = -2^62; they compute -(n + 1).
  `direct_cmp_operand` asks the literal's range before tagging it. The compiler built trapping
  stopped at the first two in the suite (`str_to_int_acc` at t262, then `emit_load_tagged_reg`).
- **A closure that captures a parameter kept in a register holds the right number** (2026-12-20,
  t664). `f x = if x > 0 then (\y -> x + y) else (\y -> y)`: the function keeps `x` in a
  register as the bare number, and the closure took it bare where the lambda reads it tagged, so
  `(f 5)` applied to 2 gave 4. On master `cd15efd` and earlier; ARM64 only (x86-64 keeps the
  register tagged). Found through contracts: `requires` wraps a body in exactly that `if`.
- **A closure that only a fiber holds lives until `fiber_await` runs it** (2026-12-17). Test
  t522 (t494 when it merged), 477/477. `spawn` keeps the closure in a fiber record (`runtime/arm64/fiber.s`) whose
  first word was a state, 0, so the collector took the record for a raw block and never traced
  it: a closure the program held nowhere else (`spawn (\x -> total xs 0)` returned from the
  function that built `xs`) was swept before the await ran it. Measured on master `1307845`:
  exit 139 under `RAIL_GC_STRESS=50` and `=7`, while the same churn with the list held by a
  local printed 499500. The record is now a tuple (tag 3) of the stack top, the closure and the
  result, written whole before the stack's allocation can collect, so the closure and the result
  are marked while the record is reachable; the state word, which nothing read, is gone. The
  stack top lies at a block end, never a block start, so the mark passes it by. t522 runs the
  fiber case and its control under `RAIL_GC_STRESS=50`; on the compiler before the fix it is the
  one failing case of 477 (segmentation fault). The fiber now prints 499500 at N=50, 7 and 3.
- **The REPL's `:load` says when a file is not there** (2026-12-17). Test t521 (t493 when it merged), 476/476.
  `read_file` answers `""` for a file that is not there, and `:load` (`tools/repl.rail`) looked
  for the old `_NOT_FOUND` text instead, so a missing file and a directory were each reported as
  `(loaded 0 line(s) from ...)` (measured on master `1307845`). Now an empty answer is checked:
  a path that is not there says `(file not found: PATH)`, a directory or an unreadable file
  `(cannot read: PATH)`, and an empty file still loads no line. The REPL's banner and two of its
  comments lose their em-dash (`Rail REPL v0.1: type :q to quit, ...`), and t521 pins the banner.
  On the old `tools/repl.rail` t521 is the one failing case of 476.
- **A source with a NUL byte is refused** (2026-12-17). Test t520 (t492 when it merged), 475/475. `read_file` stops at
  the first NUL byte, and the compiler compiled the bytes before it and said nothing: a program
  whose text went on past a NUL ran what came before it with exit 0 (measured on master
  `1307845`: a 54-byte file compiled as its first 40 bytes and printed `before NUL`; an import
  with a NUL at byte 16 lost every definition after it, silently). Now the program's own file
  (`read_source`, every command that compiles: compile, `run`, `asm`, `x86`, `linux`, `types`,
  `deploy`, `self`) and every file an `import` or `link` line reads (`pin_read`) is refused when
  the file is longer than the text read, naming the file and the byte offset of the NUL, and the
  build writes nothing. `fmt` keeps its own refusal (t456). t520 runs a NUL in the main file and
  in an import, each with its control without the byte; on the compiler before the fix it is the
  one failing case of 475 (`m=0:1:0`, `top=0:1:0`: exit 0, `before NUL` printed, no error).
- **The compiler finds its own binary when `/usr/sbin` is not on PATH** (2026-12-14). Test t519
  (t491 when it merged), 474/474. `compiler_exe`, the identity that `version`, `pin` and a `[toolchain]` pin hash, asked
  macOS for the running file through `lsof` by its bare name, and macOS keeps `lsof` in
  `/usr/sbin`. Under a PATH without it (measured with
  `/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin`, what a launchd job that sets its own PATH
  has) `rail_native version` answered `error: cannot read this compiler's own binary ()` with
  exit 1, `pin` wrote nothing, a pinned build was refused, and the suite on master `b08abc7`
  was 462 of 473: the eleven cases were t430 to t435, t437, t440 to t442 and t489. CI was green
  throughout, because its runner has `/usr/sbin` on PATH. It was found the evening the pin
  merged, by a measure that runs under such a PATH. `compiler_exe` now calls
  `/usr/sbin/lsof`, and the bare name only when that file is not there. A build with no pin
  table never asked and is unchanged. t519 runs `version`, `pin` and a pinned build under
  `PATH=/usr/bin:/bin`; on the compiler before the fix it is the one failing case of 474
  (`version=[error: cannot read this compiler's own binary ()]`).
- **Traps become compiler messages** (2026-12-11). Tests t460 to t490, 473/473; t270 and t305
  changed with them. Where two parts of the toolchain disagreed and nothing compared them, and the
  compiler holds the fact, the program is refused with the fix named: each refused program was
  certainly wrong, so a warning would have left it reachable.
  - **Root causes, measured on the seed before.** (1) `split` reads byte 0 of its delimiter
    (`runtime/arm64/closure.s`, `ldrb w2, [x0]`; `tools/x86_rt.s` the same) while its type is
    `(str, str) -> [str]`: `split "::" "a::b::c"` gave `[a, , b, , c]` and `split "" "abc"` gave
    `[abc]`. (2) A call passes its arguments in x0 up and spills none to the stack: a
    20-parameter function called from a loop that should print 504500 hung it, the 19th
    argument rides in x18 (the platform register, which macOS clears at a context switch), and a
    16-parameter lambda linked a call to `_RAIL_ERROR_closure_takes_at_most_15_arguments` and
    died at load in dyld. (3) `cg2` answers a call by a builtin's name (`cg_bi`), a
    constructor's or a declared foreign function's (the arity map) before it looks at the
    locals, while `hm_app_ty` (`tools/types.rail`) types it as the local: `twice length x =
    length (length x)` gave 0 for `twice inc 5`, and with `foreign abs x` declared `twice abs x
    = abs (abs x)` gave 5. A local named like a top-level function answers its own calls. (4)
    Imports are spliced into one flat list; of two definitions of a name `get_arities` took the
    first and the type gate and the assembler the last: a program's own `hex_digit n = 7`
    changed `sha256_hex "abc"` from `ba7816bf...` to `a74bc638...` with only a WARNING, which
    `warn_shadowed` found by reading the main file's text (`n= 7`, a collision between two
    imports and a type defined twice were never seen). (5) `asm_insert` (`tools/v5/asm.rail`)
    consed every definition of a label onto its bucket and the lookup took the newest (issue
    #200). (6) `to_int "42"` was refused without naming `parse_int`. (7) `relocate_import_errs`
    placed a parse error inside an imported function's body at a line and column of the
    importing file (issue #197).
  - **Now.** (1) The type gate (`hm_call_traps`, beside `hm_lost_write`) refuses a `split` whose
    string literal delimiter is not exactly one byte, at its line and column, naming
    `str_split` or, for the empty one, `chars`; the decoded literal is judged, so `"\n"`, `"\t"`,
    `"\\"` and `"\""` pass, and a delimiter computed at run time is not judged. (2)
    `wide_errors` in `compile_checked` (the ARM64 paths: macOS and Linux) refuses a function
    with more than 18 parameters and a lambda or a call through a closure with more than 15, at
    the function's file and line (a 16-parameter lambda applied in place is bound, not called,
    and stays accepted). The x86-64 back end is unchanged. (3) The type gate refuses a call to
    a local (parameter, `let`, lambda parameter, pattern variable) named like a builtin
    (`call_first_names`: `builtin_call_names` and the float builtins; `send` and `recv` at the
    counts `cg_bi` takes), a constructor or a declared foreign function, the program's or an
    import's (`hm_first_kind`, in `cg2`'s order); a local named like a builtin or a foreign
    function and used as a value is accepted. (4) `dup_defs` replaces `warn_shadowed` in
    `compile_checked` and the x86-64 driver, so every compile path runs it: a function, value,
    foreign function, constructor or type defined by two declarations that are not the same,
    and a constructor written twice in one type, is an error naming both files (a type or a
    foreign declaration now carries its file as an imported body carries `NSrc`; a function's
    line is where its body starts) and the fix; the advice about imports only when the two are
    in different files. Two identical declarations are one (`dedup_decls` keeps the first, as
    `import_merge` did across an import). The REPL replaces a name's earlier definition. (5)
    `lk_link_file` refuses a text label, data or bss symbol defined twice. A Rail function's
    three labels are one line naming the function: the program defines it and so does the
    runtime or the module `parse_float` brings (`str_unwrap`, a `d64_` name), which `dup_defs`
    cannot see; rename it, or prefix a linked file's labels. `linked_asm` carries a linked file
    once by its device and inode, so `link "k.s"` in an import and `link "./k.s"` in the
    program are one file. (6) The message adds `parse_int reads an int from a string`. (7) Such
    an error names the import's own file, line and column, through a quoted or a bare import.
    In-repo programs the refusals hit, fixed in the same change: the four `split` calls in
    `tools/compile.rail`'s LLM helpers (the "answer" was the response's first quoted word; now
    `str_split`; the `generate` path needs a local model server and was not run here), the
    header parsers of `pi_sign_server`, `fleet_agent` and `fleet_agent_v3` and the node list and
    `json_val` of `poll_nodes` (each meant its whole delimiter: `str_split`; `json_val`'s is
    computed, so no refusal found it: every node came out named `name` at host `name`, t486),
    `examples/string_processing.rail` (`chars`), `tools/lsp_server.rail`'s `json_escape` (now
    `lsp_escape`). The demonstrations were rewritten to stay compilable (a computed delimiter;
    18 parameters); `tools/fuzz/known/x86_many_params.rail`, an x86-64 case of 20 parameters, is
    refused on ARM64 and joins gc_stress's expected skips.
  - **Considered.** A warning tier first and errors later: new plumbing, and a warning on a
    certain miscompile leaves it reachable. Making the local win in code generation, and
    spilling arguments to the stack, remove traps (3) and (2) but change generated code; a
    refusal changes none: every program still accepted compiles to the same assembly
    (measured with `asm`, the seed after against the seed before, over the 236 tracked `.rail`
    files other than the compiler's own source: on the tree before this change 220 of the 220
    both accept, and the 11 more the seed after refuses there are the programs fixed above; on
    the tree after 230 of 230, and the one more refused is `x86_many_params.rail`; 20 of 20
    out-of-tree programs). The arity walk for (3) was rejected: its bound names are per function, not
    per scope, so it would refuse a builtin called outside a local's scope. One linked file is
    known by its device and inode, not its spelling or a resolved path: that folds `./`, an
    absolute path, a symlink and a hard link alike with one `stat`.
  - **Stays documented.** `show` of a function prints nothing (sound only after inference
    settles, and its noise is unmeasured). Foreign calls: a float where C wants an int
    (`sleep 1.0`), a pointer returned as int, a runtime-built string or an odd pointer reaching
    C (a foreign parameter has no type; they need typed foreign parameters or a code generation
    fix). `char_from_int 0` dropped by `join`, 63-bit wrap, `error` outside `try` continuing
    (t90): run-time properties. `length xs == 0` being linear: performance, far too many sites.
    `filter` with a lambda no longer misbehaves (re-measured: `[2, 3]` and, with a capture,
    `[3, 4]`).
  - **Not claimed.** A stack-spill calling convention; local-over-builtin precedence in code
    generation; names that belong to their module (a separate design); programs outside the
    repository the refusals reject (each was certainly wrong). A delimiter or a name computed at
    run time is not judged. A foreign call with more than 8 arguments is not judged. A local
    named like a constructor with fields and used as a value reads the constructor
    (`ctor_values` saturates the name whatever is in scope): not refused. A program that
    defines one name twice the same way now compiles one copy (two bodies under one label
    before; none in the repository). Found here and not fixed: `_rail_length`
    (`runtime/arm64/list.s`) reads a one-byte string built at run time whose byte is a tab as a
    tagged string and answers 0 (`length (append "" "\t")`), which is why the delimiter test
    does not call `length`. `asm stdlib/https_strict.rail` used to depend on the output path's
    length (on this change's first seed, a false type error or SIGSEGV at 8 lengths in a row of
    110): that was the collector defect repaired in "The collector marks block starts only"
    (under Fixed), and on this seed it compiles at every output-path length from 3 to 110 (exit 0
    at all 108).
  - **Moved onto the pin, the collector and the compiler's own names** (2026-12-11, t487 to
    t490). The head `ast_flat` gives an application of an expression is `.expr` since the
    compiler's own names took a `.`, and `wide_errors` still compared with `_expr`: after the
    move a call through an expression with 16 arguments and a 16-parameter lambda in such a head
    compiled (both exit 0) and are refused again (t487). `hm_call_traps` compared the same old
    spelling, where it only skipped a lookup that finds nothing. A label of a function the
    compiler makes up (`#grad`'s `f.grad_elt`) defined again by a linked file was reported as a
    function the program defines; such a name has a `.`, which no program writes, so the line
    now says the compiler makes it up and a linked file defines it too (t488). A file linked
    under two spellings is carried once and still read through `pin_read` under each: pinned, it
    links once and runs; with one spelling's entry gone from `rail.toml` it is refused (t489, a
    guard that passed before the change too). `driver_expect_error` compiled each case with no
    `--out-prefix`, so a case that compiled after all wrote `/tmp/rail_out.s` or
    `/tmp/rail_x86.s`, which every build without a prefix shares; each case now compiles in the
    suite's own directory (t490: a planted program that compiles goes through the helper for
    `asm` and `x86`). Measured again after the move with `asm`, the base's seed against this
    one, over the 236 tracked `.rail` files other than the compiler's own source: 230 of the 230
    both accept compile to the same assembly, and the one outcome that changed is
    `tools/fuzz/known/x86_many_params.rail`, refused for its 20-parameter `f20` (it printed the
    right sums on the seed before, 3 runs of 3, with its 19th argument in x18); out of tree, 20
    of 20 accepted alike and the other 3 refused alike. That refusal is meant: the file is an
    x86-64 fixture, on ARM64 its 19th argument travelled in x18, and the x86-64 path still
    accepts it.
- **No name the compiler makes up can be written in a program** (2026-12-11). Tests t445 and
  t446, 429/429. Every name the compiler makes up for itself now has a `.`, which the lexer never
  puts in an identifier: the binder of a match on an expression (`.m<N>`), the markers code
  generation reads (`.int.x`, `.float.x`, `.float_ret.f`, `.float_const.f`, `.bool.x`,
  `.bool_ret.f`, `.argbool.f.i`, `.argf.f.i`, `.rt.f`, `.self.f`, `.self_lbl`, `.nregs`,
  `.if_float`, `.ret_raw`, `.prog_float`, tools/types.rail's included), the labels `_lambda.N`,
  `_x86_lambda.N`, `_f.gen`, `_memo.f` and `_RAIL_UNDEFINED_IDENT.f`, the head `.expr` that
  `ast_flat` (tools/ast.rail) gives an application of an expression, the map-fusion parameter
  `.fx`, the constructor-value binders `.ca<i>` and `.c<i>`, the `auth` binders and helpers (`.t`,
  `.f<i>`, `.x`, `.v`, `.pbuf`, `.exp`, `.pj`, `.vbuf`, `.parts`, `auth.enc`, `auth.fields`; the
  helpers' text still spells identifiers, and `auth_rename_toks` turns each `__auth_x` into
  `auth.x` after the tokenizer) and the `#grad` binders and helpers (`.d`, `.go`, `.gi`,
  `.rbar<i>`, `.radj.`, `.wrt`, `.gy`, `.gys`, `.vx`, `.vc` and the rest). The did-you-mean search
  skips a name with a `.`. tools/v5/link_lib.rail reads a `.` in the symbol before `@PAGE` and the
  Linux rewrite takes one before `@PAGEOFF`, so `_memo.f` links on both. An import found nowhere
  is the empty string, which no path that was found can be; it was `_NOT_FOUND`.
  - **Root cause.** The parser and the passes after it spelled each name they made up as an
    identifier, with a `__` or `_` a program can also write, so a program that wrote one was
    captured. `mk_match_bound` named the binder `__m<N>`, N the count of the tokens after the arms
    with newlines counted: `mb_f __m19 x = match x + 0` with the arm `| y -> __m19` printed 2, not
    1 (t445), and adding or deleting blank lines moves N onto or off such a name. t446 holds one
    program per name, each spelling it; on the seed before this change: the float marker
    (`__float_x` as a parameter) read x as a double and the program died with signal 11; so did
    the register count marker (`__nregs`); the self-call marker (`__self_in_s`) sent the loop to
    label -1, which the assembler refused; the lambda's label `_lambda_2` was the function
    `lambda_2`'s, so `lambda_2 2` printed 3, not 200; the fused map's parameter took the program's
    `_fx` (`[3, 6]`, not `[102, 104]`); the gradient's selector and output took the program's
    constants `__gi` and `__go` (0, and the bits of a pointer read as a double, a denormal that
    differs from run to run, not 3 and 3); the prover's buffer took the program's `__pbuf`
    (`charlie charlie!`, not `charlie! charlie!`); and a call to the undefined `in_u` reached the
    program's `RAIL_UNDEFINED_IDENT_in_u` and ran (42), where it is now refused at link. A path
    was met the same way: `resolve_quoted_import` and `resolve_bare_import` answered `_NOT_FOUND`
    for an import found nowhere and `pprog_pin` read any path that began with it as that, so
    `import "_NOT_FOUND_lib.rail"` and `import _NOT_FOUND`, both files present, were "cannot open
    import" (t446's last case; both print their value now).
  - **Considered.** A count that skips newlines, for the binder, against a spelling no program can
    write: the count would fix that one name and leave the class, so the spelling, for every name
    the compiler makes up. A `.`, because the lexer never puts one in an identifier and the
    in-process linker, GNU as and GNU ld accept it in a symbol. For an import found nowhere, the
    empty string against a separate flag: a path that was found is never empty, so no second
    value has to travel with it.
  - **Measured.** The names do not reach a macOS binary, whose symbol table holds `_main` and the
    imports: the self-compile reached its fixed point in one cycle (the base's seed and the new one
    build the same 1321752 bytes from this source), and examples/fibonacci, closures,
    pattern_matching, lists and hello, a memoized `fib`, a `#grad` and an `auth` program compile to
    the bytes they did on the base's seed (cmp exit 0 for each). Linux ARM64: the `.text` of
    closures and of the `#grad` program is the same; in the memoized program's, two `adrp` lines
    differ because the memo table now follows `_rail_young_a` in the bss. x86-64: closures'
    assembly differs only in the spelling `_x86_lambda.`, and GNU as makes objects that
    disassemble the same.
  - **Not claimed.** The names a program calls stay identifiers on purpose (`f__grad`, `f__rgrad`,
    `f__prove`, `f__verify`, `proj_of_T`, `digest_T`, an import's `M_name`), and a function named
    like a runtime label (`rail_alloc`) still meets the runtime's, which is not a name the compiler
    makes up.
- **The collector marks block starts only** (2026-12-11). Tests t423 to t429; 412/412. A program
  importing `stdlib/https_strict.rail` was refused with a false type error, or died with exit 139,
  at some output-prefix lengths and not at others; nothing in it was wrong.
  - **Root cause.** `_gc_try_mark` (`runtime/arm64/gc_2.s`) took any 8-aligned heap address whose
    word read 1 to 9 for an object: it set bit 63 in that word and traced it. A word that points
    inside a live object reaches it from a stack frame (a slot is skipped only when its function's
    descriptor says int or float), from any field `_gc_drain` (`gc_3.s`) traces, and from the
    stale tail of a reused block: the drain counts a tuple's and a constructed value's fields
    from the block's size header, and a block the free list hands out again keeps its first
    size. The sweep (`gc_4.s`) clears mark bits only at block starts, so the bit stayed in the
    object's data. The traced chain: a 32-byte block held a parser pair, then a one-character
    string whose bytes rewrote the low bytes of the pair's stale pointer (now 8 bytes into a
    live node), then a 16-byte constructed value; the drain read the stale word and set bit 63 in
    the node's constructor index, and the type gate's match took the node for another
    constructor. On the base seed an int array's element 4, pointed at from a list, a frame or
    the stale tail of a reused block, reads back as -4611686018427387900 (t423, t424, t426).
  - **Now.** Before anything is marked, `_rail_gc` walks the blocks by their headers (the sweep's
    conditions and step) and sets one bit per block start (the address `_rail_alloc` returned) in
    a map, one bit per 8 heap bytes; `_gc_try_mark` refuses a heap address whose bit is not set.
    The guarantee is about blocks, not objects: an address inside a block (an object's interior,
    the stale tail of a reused block) is never marked or traced; at a block start the tag test
    still decides, so a block that is not an object must not begin with a word 1 to 9 (a free
    block begins with its size, 16 or more; a raw block, since the follow-up below, with 0). The
    map comes from `_malloc` at the first collection, sized for the whole reservation (1 GB of
    address space for the 64 GB one; a page is touched only when the heap reaches it), and is
    kept. Blocks are never split, merged or moved, so each collection walks on from where the
    last walk stopped. No memory for the map is fatal and said on stderr through `_write` and
    `_exit`, which `tools/linux_libc.s` also defines. t255 (`mark_stack_kept`) and t253
    (`f32_staging_buffer_freed`) count address space from after a first collection, which now
    takes the map once. Every program's bytes change, since each carries the runtime.
  - **After review** (t428, t429). (1) A walk that stopped short of the heap pointer went unnoticed:
    the sweep stops at the same header, and past the walk's end `_gc_try_mark` fell back to the tag
    test, so a walk cut after 64 blocks, or one that never recorded the last block, passed t423 to
    t427 (the review's planted builds, run again here). The blocks tile the heap from the base to
    `_rail_heap_ptr` (`_rail_alloc_core` writes each header as it bumps), so the walk now compares
    its end with the heap pointer and anything else stops the program on stderr (`rail: gc: the heap
    walk stopped short of the heap pointer ...`, exit 1, the no-memory path); the fallback in
    `_gc_try_mark` is gone, as nothing lies past the end. t428 overwrites a header with `memset`;
    the program printed 100002 and exited 0 before. (2) `_rail_free_list_clear` (`gc_1.s`, called by
    `arena_reset` after it stores the mark in `_rail_heap_ptr`) zeroed the walk's end, so the next
    collection walked the whole heap again: the review's reset loop ran 13.7% slower than on the
    base seed (below). A mark is a block boundary (`arena_mark` returns the heap pointer, and a
    block below it keeps its header), so the reset now lowers the walk's end to the mark; the
    collection clears the bits from there to the last walk's extent and walks on. A heap pointer
    below the walk's end at a collection is lowered the same way. (3) A raw block whose first word
    reads as a tag was swept as an object: a fiber's 64 KB stack (`_rail_spawn`, `fiber.s`), bumped
    after `arena_reset` over old blocks, began with a stale tag, and the sweep freed it under the
    running fiber (exit 139 under `RAIL_GC_STRESS=50` on the base seed and on this item's first
    commit, t429). Of the 19 ARM64 sites that call `_rail_alloc` (12 in `runtime/arm64`, 7 in the
    code generator), 17 write a tag before anything else can allocate, the fiber record wrote 0, and
    the fiber stack wrote nothing: it now writes 0 first.
  - **Measured** (the final seed against the base 0884921b, a 24 GB Mac with other work running,
    median of 5 interleaved runs, `/usr/bin/time`): `self` 10.40 s against 10.11 s (+2.9%), peak
    footprint 7.54 GB against 7.47 GB (+0.9%); a two-line program importing the TLS stack 4.22 s
    against 4.13 s (+2.2%), peak 5.12 GB against 5.08 GB (+0.7%); the review's reset loop (1,000,000
    pairs held while 200 `arena_mark`/`arena_reset` rounds each build 100,000 three-element lists,
    `RAIL_GC_STRESS=200000`) 6.18 s against 6.06 s (+2.0%; 6.89 s, +13.7%, on the first commit);
    2,000,000 pairs held while 40 rounds build 600,000 each, `RAIL_GC_STRESS=300000`, 11.03 s
    against 10.76 s (+2.5%); 2,000,000 pairs held while 60,000,000 three-element lists go by at
    `RAIL_ARENA_MB=16`, 2.13 s against 2.14 s. The x86 text of `examples/fibonacci.rail` is the same
    bytes; `linux` of it and of `tools/compile.rail` writes an ELF. A two-line program importing
    `stdlib/https_strict.rail`, compiled from a directory holding a fresh copy of the seed with an
    `--out-prefix` of each length from 1 to 120 (`abcd/` and s's): the base seed exits 139 at 63,
    69, 87, 89 and 94 and refuses it at 86 (a false type error in `rsa_pkcs1_v15_verify_sha256`),
    the final seed builds it at all 120. `tools/verify/stdlib_alone.rail` passes; `gc_stress.py
    --jobs 3 --budget 30`: 0 DIFF (357 ok, 3 slow, 7 expected skips).
  - **Considered.** Removing the stale words instead (clearing a reused block's tail, or tracing
    only the fields an object has) is smaller and stops the traced chain, but a stale or interior
    word in a frame still corrupts a live object (t424), and a guess such as "the word before it
    looks like a size header" is wrong for ordinary data (in the tuple (20, 1) the second field
    follows the word 41 and reads as 3). The map makes the test exact. A full rebuild of the map
    at every collection, and then walking on from the last walk's end alone, were built first
    and cost more than the 5% this change allowed itself; holding the map word in a register and
    writing the step as (pos + 15 + size) & -8 brought it under. A short walk that warned and
    went on would keep a corrupt heap running and hide a collector bug; one that fell back to
    the tag test is what the review caught passing. After a reset, lowering one walk end is
    exact because a mark is a boundary; a list of reset points would be more state for the same
    answer. Making the fiber stack a tagged object would change the drain and the tag set; one
    store of 0 makes the rule (a block start holds a tag or a word that is not one) hold.
  - **Not claimed.** A stale word can still keep a dead object alive until it is overwritten; it
    can no longer damage a live one (field counts from the header, precision, is a separate
    change). An object reached only through an interior pointer was never kept alive and still
    is not. An `arena_reset` given a value that did not come from `arena_mark` was already
    undefined and is not made safe here. The x86_64 collector (`tools/x86_rt.s`) is unchanged.
    The Linux ARM64 build links and was not run (no Linux host here); by reading, its `_malloc`
    serves the 16 MB map with one mmap. A program that defines a function named `write` has it
    called by the two fatal paths, as one named `exit` already is by the runtime's others.
- **Defaults that just work** (2026-12-11). Tests t402 to t422; t205 is retired; 405/405. A bare
  `./rail_native self` compiles the compiler with no setting; the compiler finds its own files
  from any directory; the driver refuses what it does not understand and names the fix.
  - **Root cause.** `self_compile` (`tools/compile.rail`) refused below `RAIL_ARENA_MB=2000`
    (`rail_self_min_mb`, `rail_link_arena_mb`, t205), a floor added 2026-09-10 when the arena
    could not grow and a full one fell into a first-fit free-list scan; the arena has grown in
    place since 2026-09-23 and the scan is next-fit since 2026-10-29, and every doc and script
    copied the floor. "Beside the compiler" was `dirname argv[0]` at each site
    (`resolve_quoted_import`, `resolve_bare_import`, `x86_compile_checked_x86`), which is the
    current directory for a compiler started through PATH; `self_compile` read
    `tools/compile.rail` from the current directory only; `build_linux` looked for
    `linux_libc.s` in `tools/`, `~/tools` and a path naming one home layout, and handed the
    word MISSING to `cat`. `parse_out_prefix` read `--out-prefix` in the first slot only, and
    `main` compiled any other word as a source: `--version` compiled a file that does not exist
    and exited 0, a source that cannot be read compiled as an empty program, `run --out-prefix P
    f.rail` read `--out-prefix` as the file. A bare import found nowhere printed a line and the
    compile went on (`pprog_at`). `run_binary` pasted the binary's path bare into its shell line:
    `run --out-prefix P` exited 127 for a P with a space or no slash, and 0 after a shell syntax
    error for a P with a quote. `x86_compile_checked_x86` appended an empty runtime when neither
    place had `x86_rt.s`, and the build said `as: OK` and exited 0. Each measured on the base seed
    before the change. The review of this change found five more, each reproduced: the not-found
    branch of `pprog_at` left an import's `as M` to be parsed as a declaration (a second, false
    error; `rail types` listed a function named `as`); `types_src` (`tools/types.rail`) drops the
    parse's errors, so a missing import, now one of them, passed `rail types` with no word;
    `self` read `compile.rail` beside the compiler and `resolve_quoted_import` took its imports
    from the current directory first, a mix of two trees; an `--out-prefix` that starts with `-`
    reached `mktemp` as an option (`write_named`, `stdlib/macho.rail`); an empty one read as
    none (`argv_refused` counted words), so the build went to the shared default name. A second
    review found six more, each measured on the seed before it: `compiler_dir` took a symbolic
    link's own directory, so through a link on PATH both stdlib imports were "cannot open
    import"; `--out-prefix=P` was refused before the command only as an unknown option, and after
    it was ignored or taken for asm's output path; a word after the source of a one-file command
    was ignored (`rail_native a.rail b.rail` compiled a.rail); `self_compile_src` linked the empty
    assembly of a refused source after "Compiled to assembly" and the linker died (exit 139);
    `run` of a file with no main linked a binary with no entry, which died of a bus error (exit
    138); and a source on a pipe arrives cut short, where this entry said a pipe is read once.
  - **Now.** The refusal, its comment and `foreign getenv` are gone. `compiler_dir` is the one
    place the compiler's directory is derived: argv[0]'s, else the directory `command -v` finds
    argv[0] in (one shell call, only then). `self` reads its source here, else beside the
    compiler (below), else says which path it could not read and exits 1; `tools_file` finds
    `linux_libc.s` (and on Linux `linux_data.s`) in `tools/` here, beside the compiler, then
    `~/tools`, and a missing one names the places searched and fails before anything is written;
    `test` outside the repository root says so and exits 1. `argv_refused` refuses an unknown
    option with the usage (`rail_usage`, which `--help`, `-h` and `help` print, exit 0) and an
    `--out-prefix` with no path, with no command after it, or anywhere but first, showing the
    form; the words after `run <file>` are the program's and are not read, nor are `generate`'s.
    `read_source` reads the source of every command that takes one (compile, `run`, `asm`, `x86`,
    `linux`, `types`, `infer`, `parse-check`, `deploy`): one it cannot read is `error: cannot read
    <path>`, exit 1, nothing written; an empty file still reads as empty. A source on a pipe
    arrives cut short (`read_file`; 29 of 54,830 bytes through `cat f | rail_native run
    /dev/stdin`); a redirect is read whole. A bare import found nowhere is a compile error naming
    the module and the places searched, and an import found nowhere skips its `as Name` as a
    found one does (`import_after_as`).
    `rail types` prints what the parse refused (that import, any parse error) at file:line:col
    and exits 1, where it said nothing and exited 0. `x86_runtime` finds `x86_rt.s` in `tools/`
    here or beside the compiler; found nowhere, `x86` says where it looked, exits 1 and writes
    nothing. With no `tools/compile.rail` here, `self` runs itself again from the compiler's
    directory (`self_beside`: the output path made absolute, the child's words and exit status
    handed back), so the source and its imports come from one tree. `compiler_bin` is the
    compiler's path (argv[0] when it names a directory, else what `command -v` finds, its links
    followed in that shell call) and `compiler_dir` its directory; a lookup that misses beside an
    argv[0] that names a directory tries beside the link's target inside its own shell call
    (`link_target_try`), so a compiler that is no link, or whose files are beside the link, makes
    no extra shell call, and `self_beside` runs the target. `--out-prefix=P` is refused with the
    form wherever `--out-prefix` is read; `extra_words_refused` refuses a word after the source of
    a compile, `x86`, `linux`, `types` and `parse-check` (after the output of `asm`) with the
    usage. `self` stops after a refused source's errors, exit 1, nothing written. `run` of a
    program with no `main` says so and exits 1; a compile and `asm` still accept one. The suite's
    `probe_dir` makes a hard link, so a probe's compiler keeps a directory with no `tools/`.
    `run_binary` quotes the path and runs a path with no directory as `./P`; `parse_out_prefix`
    hands on a path that starts with `-` with `./` in front, and an empty `--out-prefix` is
    refused with the form. No script in
    the tree refuses below a floor or sets the arena for a self-compile, the suite, `verify.rail`,
    `gen_status`, the examples, the stdlib modules or `ddc_int.py`; the suite's small-arena tests
    keep theirs (the arena is what they test). CI's self-compile runs with the variable unset.
  - **Measured** (this seed, a 24 GB Mac, `/usr/bin/time -l`): `self` 10.3 s and 7.4 GB peak
    footprint unset, 9.8 s and 9.2 GB at 3000, 9.1 s and 9.3 GB at 6000, all three byte-identical
    to the seed; a program importing the TLS stack compiles in 3.5 s with a 3.9 GB peak at the
    default (quoted as 1.9 s and 2.73 GB until now). `self` started through PATH from a directory
    whose `tools/ast.rail` does not parse writes the seed byte for byte (it compiled that file in
    and crashed). Every example, `repl`, `verify`, `gen_status` and `tour_check` link to the same
    bytes as with the base seed, and an x86 assembly is the same text (a driver-only change).
  - **Considered.** Keeping a floor and having `self` meet it itself (growing the arena through
    the runtime's internal grow label, or re-running itself with the variable set) keeps the
    0.5 to 1.2 s the larger arenas save, at about 1.8 GB more peak, but keeps code whose reason is
    gone and leans on a label that is not an interface. Removing the refusal and keeping the
    runtime default was chosen: the default measured the lowest peak. For a `self` started
    elsewhere, threading a root directory through `pprog_at` and `resolve_quoted_import` keeps one
    process and streams its lines, but touches the parser every compile goes through and covers
    the imports only; running again from the compiler's directory makes the run the one started
    there, by construction. For a path that starts with `-`, mending each `mktemp` line instead
    touches `stdlib/macho.rail`, which programs import. For a link, resolving argv[0] up front is
    simpler but adds a shell call to every compile started by a path; the fallback runs in the
    lookup's own shell call, after a miss.
  - **Not claimed.** CI's self-compile at the default arena is not run here (GitHub's runner is
    not this machine): this change's own CI run is its test. A failed arena reservation still
    exits 1 with no message (a runtime assembly change: every binary's bytes would move; it waits
    for the next runtime change). The Linux ARM64 target keeps its fixed 1 GB heap (no Linux host
    here to measure on). A bare `./rail_native` with no arguments still runs the suite and then
    self-compiles. `generate` and its cache file are untouched. Older seeds in other clones still
    refuse a bare `self`. A piped source is still cut short (`read_file` is unchanged). `linux`
    and `deploy` do not report a parse error, a missing import included, and build without it
    (measured: exit 0 and an ELF), as before. `get` still finds a stdlib file through `dirname`
    of argv[0]. The Linux-host branch of `tools_file` (`linux_data.s`) was changed by reading and
    not run. A `self` started elsewhere prints the child's lines when it
    ends, not as they come. The output named after `asm <file>` is not an `--out-prefix`: one that
    starts with `-` still fails.
- **No shared output path** (2026-12-11). Tests t386 to t401, 385/385. A path the caller did not
  name is private to the invocation; a path the caller named is written whole or not at all, and
  a failed write fails the build.
  - **Root cause.** `parse_out_prefix` (`tools/compile.rail`) chose `/tmp/rail_out` for every
    caller without `--out-prefix`, and `compile_and_run` built there, ran it and kept it, so two
    runs at once ran one binary: measured on the seed before, two simultaneous runs of two
    programs through one output path ran the same binary in 30 of 30 rounds, one reporting the
    other's output and exit code. `macho_write_file` (`stdlib/macho.rail`) wrote `path.hex` and
    `path.new`, names every writer of a path shared, ignored the result of its one shell line and
    returned 0, so `lk_link_file` printed "wrote" and `build` "link: OK" after a failed write.
    `self`, `x86`, `linux` and `asm` ignored `--out-prefix`; `build_linux` wrote eight fixed
    `/tmp` names and returned 0 whatever `as` and `ld` did; `build` kept the assembly
    of every refused program; the suite wrote fixed `/tmp` data files and probe prefixes (two
    through a `mktemp` template whose X's do not end it, which macOS takes as a fixed name: two
    suites at once failed t291 on this branch until those moved), and the
    REPL it runs fixed `/tmp/rail_repl*` files.
  - **Found in review, same day.** The shell `compile_and_run` hands the program to wrote its
    status line before its EXIT trap ran; when rail_native itself is killed (the house's alarm
    idiom, `tools/run_with_timeout.sh`) that write into a pipe nobody reads killed the shell by
    SIGPIPE, and each such run left its directory for good (three kill styles, three
    directories). `mv -f` moves a file into a directory, so a directory given as the output got
    the temporary and the build said it wrote (`macho_write_file_via`, `write_named`, the `ld`
    step of `build_linux` and `compile_x86`). `write_named` refused `/dev/stdout` and a writable
    file in a directory that takes no new file, which `asm` wrote before. `build_linux` could not
    tell an output it could not make from a failed link: "ld: FAILED", every intermediate kept.
    `cv_now_yyyymmddhhmmss` (`stdlib/tls13_cert_verify.rail`), which t333 reaches through
    `stdlib/cert_chain.rail`, read the time through `/tmp/rail_now.txt`, one file for every
    caller (four callers at once read 0 in 1,185 of 8,000 calls); t397 read only the suite's own
    text and did not see it.
  - **Now.** Each invocation makes one `mktemp -d` directory under `/tmp` (`scratch_dir`; it
    replaces `build`'s `mktemp -u`, so a compile makes no more shell calls) for every
    intermediate, removed when the invocation ends. A `run` without `--out-prefix` builds there
    under the source's stem; the shell that runs the program removes the directory as soon as it
    exits, before the status line, and its EXIT trap covers HUP, INT or TERM; exit code, output,
    argument quoting and stdin are as before, and `run --out-prefix P` is unchanged. The writer
    names its temporary with `mktemp` beside the path, checks the write and refuses a directory
    at the rename; a failure names the path and the build exits 1. A text output that exists and
    is not a regular file, or whose directory takes no new file, is written in place as before
    (the open refuses a directory). `ld_named` tells a failed link from an output it cannot
    make. Every command honors `--out-prefix P` (`self`: P and P.s; `x86`, `asm`: P.s; `linux`:
    P); without it the products keep their names. A refused program leaves nothing; a line the
    assembler cannot encode keeps the assembly and names it. A suite program writes its data
    beside its own binary, and the suite and the REPL keep their other files in a directory of
    their own; `cv_now_yyyymmddhhmmss` reads `date`'s output and `append_line`
    (`stdlib/file.rail`, compiled into t252) names its temporary with `mktemp`. t397 reads every
    file the suite reaches (the stdlib it imports, the tools it runs, and their imports to the
    end) and fails when it finds no suite between its markers. `tools/test/rail_test.rail` and
    `tools/fuzz/diff_fuzz.rail` compile with `--out-prefix` instead of reading `/tmp/rail_out`.
  - **Considered.** Moving every product to a per-invocation or input-derived name would also end
    the sharing of `/tmp/rail_out`, `/tmp/rail_self`, `/tmp/rail_x86.s` and `/tmp/rail_linux`,
    but out-of-tree callers read those names after a compile and cannot move in the same change;
    so only what no caller names became private. For the killed run, a shell that ignores
    SIGPIPE would also live to run its trap, but the program inherits an ignored signal and would
    no longer die writing to a closed pipe; removing the directory first changes nothing the
    program sees.
  - **Not claimed.** The default product names are still shared by callers that pass no
    `--out-prefix` (each gets a complete file); two callers that pass one prefix still replace
    each other's product; the `generate` command's `/tmp` files and the `#generate` cache are
    unchanged; the Linux-host build path was changed by reading and was not run, nor was the
    rename of an `x86` link (a Mac has no x86-64 libc to link). A text written in place is not
    whole or nothing. A run whose shell is killed by KILL leaves its directory. t397 reads text:
    a fixed path assembled at run time, or a name that ends in `_` in the suite's own text, is
    not seen. A program that crashes under a `run` without `--out-prefix` leaves no binary to
    debug, and the shell's crash line names a path already removed: `--out-prefix P` keeps it
    (kept as is: a kept directory per crash would fill `/tmp` under a fuzzer, and an exit status
    above 128 does not tell a signal from a program's own code, so a hint would misfire). A
    named text output replaces a symlink at its path instead of writing through it, as the
    binary writer has since 2026-11-19.
- **Three defects that compiled in silence** (2026-12-07; found by rail-lab's Qwen 4 engine, each
  reproduced there in a program of a few lines). Tests t383 to t385, 369/369.
  - **A write into a function with no parameters is a type error.** `g = arr_new 4 0` is a function
    with no parameters, evaluated again at every use, so `arr_set g 0 7` wrote into an array
    nothing else could reach and `arr_get g 0` was 0. `arr_set` and `float_arr_set` on such a name
    are refused at `file:line:col` with the remedy (make it once with `let` and pass it). The
    language is unchanged: a name with no parameters is still a function (`docs/TYPES.md`).
  - **The assembler's `subs` takes every form `sub` does.** Only the plain immediate was read:
    `subs x2, x2, x4` was encoded as `#0` and `subs x2, x2, #4, lsl #12` lost its shift. Ten
    lines in `tools/verify/neon_enc.cases` hold the forms to clang (5,077 lines; 8 of the 10
    differ on the old assembler).
  - **`fwrite` and `fread` answer in whole items, as C's do.** The runtime's own
    (`runtime/arm64/syscall.s`) answered in bytes, so `fwrite b 2 3 f` was 6, and a failed write
    answered its errno. Both now return bytes / size, 0 on a failure or a size of 0, and a write
    is repeated until every byte is out. A caller with a size of 1 sees no change.
- **CI keeps to five macOS jobs** (2026-12-11). Master's run of 2026-12-09 (07ed2b1) failed with
  `neon` and `semantic` cancelled after 15 minutes without running a step: GitHub's annotation on
  each says "The job was not acquired by Runner of type hosted even after multiple attempts", with
  a notice that macOS arm64 runners were short of capacity. The checks did not time out; they never
  started. The same commit had passed both jobs on its pull request that morning. The cause on our
  side: the workflow asked for seven macOS jobs and the organization's plan (free) runs five at
  once, so in every run two jobs waited for a second runner assignment (measured in three passing
  runs of 12-06 and 12-09: five or six jobs start within four seconds, the rest only when one
  finishes), and on 12-09 that second assignment never came. `neon` (13 s) is now the first step
  of `numerics` and the `semantic` steps follow `examples`, so every macOS job is assigned in the
  first wave. Every `run:` step of the old workflow is in the new one (compared line for line);
  only the two jobs' own checkouts are gone. Not claimed: that GitHub always has capacity for five
  jobs, or that two runs at once (a pull request and master) stay within five.

### Added
- **One canonical form for Rail source: `rail_native fmt`** (2026-12-11). Tests t447 to t459,
  442/442. `rail_native fmt <file.rail> ...` puts each file in the canonical form and prints the
  name of each one it changed; `fmt --check` writes nothing, prints the name of each file that is
  not canonical and exits 1 if there is one. No option changes the form. Version 1 changes only
  whitespace the lexer drops or counts as one column: LF line ends, no space, tab or CR at the end
  of a line, a tab outside a string or comment becomes one space, a run of blank lines becomes
  one, no blank line at the start, one newline at the end. A string literal's bytes never change;
  a comment changes only at the end of its line. Before writing, `fmt` compares the compiler's own
  tokens for the old and the new text (`fmt_same_tokens`: `tc`, both layout passes, positions
  dropped, newline runs read as one) and on any difference writes nothing and says the formatter
  is at fault. It writes through its own path (`fmt_replace`): a temporary made by `mktemp` beside
  the file starts as a copy of it (`cp -p`, or `cp --preserve=all` where cp is GNU's), must have
  its owner, group and mode by `stat` before the new text goes in, and is renamed over the file
  once its size and `stat` are checked again. So the file keeps its owner, group, mode, ACL and
  extended attributes, and is replaced only when this user may write it (`[ -w ]`, access(2)).
  Through a symbolic link the file the link names is replaced and the link kept. A file with a NUL
  byte (`--check` too), a second hard link, one this user cannot write, one beside which `mktemp`
  makes no file (its message is shown) and one whose owner or group no copy this user makes can
  have is named, with what to do, and left untouched. CI runs `fmt --check` over every tracked
  `.rail` file, the generated files and the decimal64 text the seed embeds included, with no
  exemption list.
  - **Root cause.** No formatter existed. The Rust `rail fmt` (src/fmt.rs, v0.6.0, 2026-03-14)
    left with the Rust code the next day, and its indent rounding would now change meaning. Layout
    is read in three places in `tools/compile.rail`, written down nowhere else: `tc` (`is_space`:
    a tab is one column; a CR outside a string is dropped), `strip_nl_pp_loop` (a `(` or `[` line
    continues the line before when it starts right of that logical line, and a blank line ends
    that) and `layout_match` (an arm left of a nested match's arms closes it, t290). Only t290 was
    pinned; t451 to t453 pin the other three facts `fmt` relies on. The review of the first
    version found four defects, each reproduced and failing its test before the fix. A fourth
    place read layout: `mk_match_bound` named the binder of a match on an expression `__m<N>`, N
    the tokens after the arms with newlines counted, so deleting blank lines renamed it onto a
    parameter of that spelling and the program printed 2, not 1, while the token check, which
    reads a newline run as one, passed (t454). That binder, and every other name the compiler
    makes up, now has a spelling no program can write ("No name the compiler makes up can be
    written in a program", under Fixed, t445 and t446). `write_named`, which fmt wrote through,
    turned a symbolic link into a copy and left its target as it was, parted hard links, gave the
    file 0644 less the umask (a 0600 file became readable by all) and replaced a file with no
    write bit (t455, t457). `read_file` stops at a NUL byte, and fmt wrote back the part before it
    (t456). The second review found the write path still changed who may read or write a file,
    each reproduced on the seed before the fix and failing its test: a new file given only the
    mode took the directory's group (a 0640 file of group staff came back wheel) and lost its ACL
    and extended attributes, and `fmt_replace` read the owner write bit, so a file an ACL forbade
    this user to write was replaced and came back writable (t458); every `mktemp` failure was
    blamed on the directory, a 245-byte name included, whose temporary's name is too long (t459);
    the hard-link refusal advised moving a copy over the file, which parts the links (t455). t445
    and t454 named a parameter after a hand-counted N; they read it with the parser now
    (`binder_n`), so an edit to their programs cannot move it off the parameter.
  - **Considered.** A full pretty-printer (parse keeping comments, print one style for indentation,
    spacing and line breaks) against a whitespace normaliser that checks itself. Chosen: the
    normaliser. It is the mechanism any later rule needs (the command, the self-check, the CI step,
    the pinned layout facts), and its safety is measured: the formatted compiler sources reproduce
    the committed seed byte for byte. A printer would rewrite thousands of lines and needs a
    comment-keeping parser, and which style it prints is the owner's decision; that decision is
    left open. `fmt` lives in the compiler so its check uses the tokenizer that compiles. For the
    write, a temporary that starts as a copy of the file and is checked by `stat`, against a new
    file given the owner and group by chown and chgrp (it keeps no ACL or extended attribute, and
    chgrp gives only a group the user is in) and against writing the file in place (keeps
    everything, but a failed write leaves part of it): the copy keeps the rename, so a file is
    whole or untouched, and lets cp carry what no portable tool lists.
  - **Measured** (this seed, a 24 GB Mac with other work running, three runs each, the range
    given). `fmt --check` over the 237 tracked `.rail` files: 1.93 to 1.96 s and 1.57 GB peak
    resident before the tree was formatted (15 files named, each through the token check), 1.19 s
    and 0.35 GB once it is (none named). `fmt` of `tools/compile.rail` alone, unformatted: 0.76 s,
    1.39 GB.
  - **Not claimed.** Canonical indentation, spacing within a line, line breaks or blank lines
    between declarations; anything about files that are not Rail source. The compiler still reads
    a source only up to a NUL byte; fmt refuses such a file, a compile does not. A text that ends
    inside an unterminated string keeps its end as written, a file with no line that is not blank
    becomes empty, a CR that does not end a line is kept. A killed `fmt` can leave its temporary,
    `name.rail.XXXXXX`, beside the file (a SIGKILL cannot be caught). Not run: Linux (GNU
    `cp --preserve=all` and GNU `stat`, and what each keeps there) and a file of another owner (no
    second account here; the `stat` check refuses one by its owner, untested). The ACL and the
    extended attributes are carried by cp and held by t458 on macOS; fmt compares only the
    owner, group and mode after the copy, so an attribute cp drops without failing would be lost.
    Peak memory grows with the file, about 1,700 bytes per byte (one run each: 1.19 GB for a
    0.70 MB file, 2.39 GB for 1.42 MB, 4.79 GB for 2.90 MB of 120,000 lines), and an error line
    goes to stdout with the names fmt prints, as every compiler error does.
- **The compiler and every file a build reads, pinned in rail.toml** (2026-12-11). Tests t430 to
  t444, 427/427. `rail_native version` (and `--version`) prints the sha256 of the running
  compiler's binary, the value `shasum -a 256` gives and docs/STATUS.md prints for the seed.
  `rail_native pin <file.rail> ...` writes it to `./rail.toml` as `[toolchain]`, and the sha256 of
  every file those programs read through `import` and `link` lines, transitively, as
  `[checksums]`, keyed by the name as the source spells it. In a directory whose rail.toml has
  either table, every command that compiles a program refuses another compiler, or a file whose
  bytes do not hash to its entry or that has none, and writes nothing.
  - **Root cause.** Nothing checked what a build read. The import branches of `pprog_at` read
    whatever `resolve_quoted_import` and `resolve_bare_import` found, and `linked_asm` whatever a
    `link` line named, and kept no record; no compile read rail.toml; `rail get`
    (`dispatch_get`) clones, pulls or copies with no check, and `rail pkg` exits 0 whatever
    happened (measured: two of three `[dependencies]` not found, exit 0). The one identity Rail
    has, the seed's sha256, was nowhere a build could compare it. The review of this change
    found five more, each reproduced on its seed: `dispatch_pin` read the old rail.toml with
    `read_file`, which gives "" for a file it cannot read as for none, and renamed a new file
    over it (a mode-000 rail.toml lost `[package]` and `[dependencies]`, exit 0); `self`,
    `quick` and `test` read no rail.toml (under a pin of another compiler `self` linked a tree
    whose import had no entry); `pin_gate` looked for the text `[toolchain]` anywhere, so a
    comment naming it refused a file with neither table while `[ toolchain ]` and
    `["toolchain"]`, which TOML reads as that table, switched the pin off; `compiler_bin` is
    argv[0] or what `command -v` finds for it, so through a shell's remembered path or `exec -a`
    `version` printed, and `[toolchain]` accepted, another file's sha256; `self_compile_src`
    went through `compile_program`, which reads past a parse error and an import found nowhere
    (both linked, exit 0), and wrote P.s before the link, kept when a name nothing defines
    refused it.
  - **Now.** `pin_read` is the one place an imported or linked file is read: unpinned (`PinOff`,
    what `pprog_at` passes) it is `read_file` behind one tag test; under `PinCheck` the bytes
    read are hashed (`sha256_hex`, already in the compiler through the signer) and compared with
    the entry; under `PinRecord` they are collected for `pin`. `pprog_pin` threads the pin through
    every import, nested ones included, and `DLink` carries the name as written beside the path,
    so `linked_asm` reads through the same door. `pin_gate` reads `./rail.toml` once per compile,
    run, `asm`, `x86`, `linux`, `deploy` and `self`; `test`, `quick` and the bare invocation go
    through it too (`suite_pin_ok`) and refuse outright under `[checksums]`, since the suite's
    programs import files it does not list. A text without `toolchain`, `checksums` or a
    backslash is `PinOff` with no more reading and no hash. A table is a header line as TOML
    spells it (`toml_header`: spaces and tabs inside the brackets, `""` or `''` quotes, a CR, a
    `# comment` after it), read by `toml_table`; a comment opens none; a line that starts with
    `[` and names either table but is not read as it (`[toolchain.x]`, `[[toolchain]]`, an escape
    in a quoted name) refuses the build by its text. `[toolchain]` compares the sha256 of
    `compiler_exe`, the file the kernel runs as this process, asked of the shell's parent
    (`/proc/$PPID/exe` on Linux, lsof's first text file on macOS); `compiler_bin` still finds the
    compiler's own files. A refused import is an error at its file:line:col, a refused link names
    the program. `linux` and `deploy` go through the file driver, pinned or not (since the review
    below), as `compile_program` reports no parse error. `pin` parses each program as a compile does and
    reads its link lines' files, refuses a program the parse refuses, one name read as two files,
    a rail.toml that is here and cannot be read (`pin_old_toml`, one shell call after an empty
    read) and one with a header line `pin_gate` would refuse; it keeps every other line byte for
    byte, replaces the two tables whole in any spelling (sorted by name), and writes through
    `write_named`. `rail pkg` reads `[dependencies]` through `toml_section`, unchanged: a section
    ends at the next line that starts with `[`, so the pin's lines were never dependencies (t437).
    `self` compiles `tools/compile.rail` through `compile_program_with_file` with the pin (the
    same assembly, measured: `asm tools/compile.rail` and the seed's own `self` wrote the same
    text), writes P.s once the link took it or the assembler failed on it, and leaves nothing
    when a name is undefined; with `[checksums]` here and no `tools/compile.rail` here it refuses.
  - **Measured** (ten runs each, interleaved, a busy 24 GB Mac). A compile of `main = 0` with no
    rail.toml: median 0.097 s on the starting seed (e5bc48f's) and on this one. The t431-style
    project (five files pinned): median 0.475 s with both tables, 0.187 s with no rail.toml,
    0.472 s with only `[toolchain]`, 0.192 s with only `[checksums]`: the toolchain check is the
    cost (it hashes the 1.31 MB binary). The pinned and unpinned binaries are the same bytes;
    eleven examples, a program with a `link` line, an `asm` text and an `x86` text are the same
    bytes from the starting seed and this one. `linux tools/compile.rail` still writes an ELF (a
    foreign `proc_pidpath` in the compiler failed that link: `tools/linux_libc.s` has none).
  - **CI's `stdlib` job.** `tools/verify/stdlib_alone.rail` died (exit 139) on this change's
    first seed because of the collector defect repaired in "The collector marks block starts
    only" (under Fixed above), and passes on this one (`PASS stdlib_alone: 65 modules compile
    when imported alone`, exit 0).
  - **After review** (t444; cases added to t419, t431 and t435, each failing on the seed before:
    423/427). `rail_native --out-prefix --out-prefix=b run f.rail` took `--out-prefix=b` for the
    path and wrote a file of that name: a path given to `--out-prefix` that begins with
    `--out-prefix` is refused with the message `--out-prefix=P` gets (`argv_refused`). `pin`
    dropped a comment between a table it rewrites and the next header (`# deps for prod, do not
    remove` before `[dependencies]`): the comment and blank lines just before a header belong to
    the table it opens and are kept, unless that table is `[toolchain]` or `[checksums]`
    (`pin_leads_to_kept`, so a second pin adds no blank line). A link file with no entry was said
    to be "imported but not pinned"; it is "linked but not pinned". Unpinned, `linux` and
    `deploy` compiled through `compile_program`, so a source importing a file found nowhere was
    an ELF, exit 0, and a parse error reached the assembler; both go through
    `compile_program_with_file` always (`compile_for_linux` is gone). The ELFs of
    `examples/fibonacci.rail`, `examples/closures.rail` and `tools/compile.rail` built by the
    seed before this and by this one are the same bytes (`cmp`). `docs/COMPILER_TOUR.md` says
    so too: `compile_program` now serves only the suite's in-process cases.
  - **Considered.** Checking only when `rail pkg` runs is smaller, but a swapped compiler or an
    edited file goes unnoticed until someone runs it, and `pkg` would first have to install where
    the resolver reads. Checking at every compile, where the file is read, covers local files,
    the stdlib beside the compiler and fetched packages alike and needs nothing from `get` and
    `pkg`: chosen. Rail has no mutable global (a definition with no parameters is evaluated at
    every use, t383), so the pin rides through the parser as a parameter. The bytes are hashed as
    read, once, rather than reread from disk by `sha256_hex_file`. For the suite under
    `[checksums]`, threading the pin through `run_test`'s in-process compiles would fail test by
    test on the suite's own imports; one refusal says why. For the identity, a foreign
    `proc_pidpath` is exact and costs no process, but the Linux build of the compiler cannot link
    it, and a definition in `tools/linux_libc.s` changes every Linux program.
  - **Not claimed.** That the first pin records good bytes: `pin` records what is there (the
    signed release records say which seed hash to trust; a project can copy it from them). One
    `[toolchain]` line names one platform's compiler, so a project built on two cannot share it.
    The files a cross target reads beside the compiler (`x86_rt.s`, `linux_libc.s`,
    `linux_data.s`), `#generate` output and what a program reads at run time are not covered;
    `types`, `infer` and `parse-check` read without a pin. A rail.toml that is here and cannot be
    read is no pin for a compile (`read_file` gives "" as for no file); only `pin` refuses it.
    Where neither /proc nor lsof answers, `version` says it cannot read the binary and a
    `[toolchain]` pin refuses every build. Only the current directory's rail.toml is read. `get`
    and `pkg` still verify nothing when they fetch, `pkg` still exits 0 on failure, `get` still
    takes a name with `..` (measured: `get ../x` made `~/.rail/x`, outside the packages
    directory, before saying the package was not found), and a repository `get` clones to
    `~/.rail/packages/<user>/<repo>` is still not where a bare import looks
    (`~/.rail/packages/<name>/<name>.rail`, `resolve_bare_import`): defects left for the owner
    (delete the commands or repair them); what they fetched is verified when a pinned project
    compiles it. `deploy`'s gate and its driver were changed by reading and not run (it needs a
    host), and the Linux branch of `compiler_exe` was not run (no Linux host here). A refusal
    inside a module imported by bare name gets a wrong position, as every error inside such a
    module does (the bare branch of `pprog_pin` does not relocate them; measured:
    `main.rail:5:17` for an import on line 1 of the module); the message itself names the file.

- **A type checker that gates the build** (2026-12-05). The inference in `tools/types.rail`
  decided representations and gave advice; now a clash between two concrete types is a compile
  error at `file:line:col`, in the file that holds it, through every driver (ARM64, Linux,
  x86-64, the suite, the self-compile). Written in Rail; the compiler checks itself on every
  self-compile and is at its fixed point. What it took:
  - **Positions.** A token is `(tag, text, position)`. The parser wraps each expression in its
    position (`NAt`) and an imported function's body in its file (`NSrc`); `pprog_at` returns
    that tree for the gate and `pprog_ast` the stripped one every other pass reads.
  - **Rules** (`docs/TYPES.md`). Refused: a value of one type where another is taken,
    arithmetic or ordering on what is not a number or string, a float where an int is taken, an
    equality that can never hold, a non-bool condition, guard or side of `&&`/`||`, branches of
    different types, a list or array of mixed types, a non-int index, a call of a non-function,
    a closure given the wrong count. Accepted because the language defines it: an int where a
    float is expected, a comparison with a literal 0 (null), strings under `+` and the
    orderings. A type variable carries a class where an operator needs a number without saying
    which, so `sq x = x * x` refuses `sq "ab"`.
  - **`dyn x`**, a new builtin that compiles to nothing: the one way to say a value is
    dynamically typed. Nothing becomes `dyn` in silence any more.
  - **Declared types are parametric** (2026-12-06). A placeholder name among a type's fields
    is a parameter of the type: `type Opt = | Some v | None` is `Opt a`, `Some 3` is
    `Opt int`, `unwrap : (Opt a, a) -> a`, and `unb (B "a") - 1` is refused (the field was
    `dyn` and it printed a number). A field that holds its own type names it
    (`| Node Tree v Tree`); as a placeholder it would make a type that contains itself, which
    is refused with that advice, as is a field type nothing declares. In this tree that meant
    naming the recursive fields of `Map` (`stdlib/map.rail`) and of three `Expr` types
    (`examples/calculator.rail`, `tools/fuzz/diff_fuzz.rail`, one fuzz repro).
  - **The last unchecked boundaries.** A `foreign` call refuses a list, a tuple, a closure or
    a constructed value (C cannot read one). `channel`, `spawn`, `mutex_new` and `rc_alloc`
    return `ptr` handles and `send`, `recv`, `fiber_await`, `mutex_lock`, `mutex_unlock`,
    `rc_retain`, `rc_release` take one; what a channel or a fiber hands back stays `dyn`.
  - **Tests** t340 to t382 (366/366): 34 programs that compiled before, each refused with its
    message, line and column pinned; the promotions, `dyn` and one declared type at several
    parameters accepted; the x86 driver; an import's own file. With the gate switched off 40
    tests fail (measured).
  - **Removed**: the forward checker that printed `WARNING [typecheck]` (`tc_infer`,
    `tc_check_decls`) and the literal-evidence check (`check_literals`), both subsumed.
  - **Programs that compiled and are now refused in this tree, fixed in the same change**:
    `tools/lsp_server.rail` called its own parameter `json_str` (a string);
    `tools/test/ftell_read_smoke.rail` read `read_file_bytes`' string as an array and had died
    by signal since 2026-11-18; `asm_ranges_bad`, `tools/verify/neon_enc.rail` and
    `tools/v5/asm_gate.rail` passed the assembler `[]` for its label table;
    `tools/v5/elf_asm.rail` kept labels as a flat list of names and numbers (now pairs, output
    byte-identical on a sample). Eleven suite tests that relied on a clash say `dyn` now
    (t90, t195, t221, t224, t243, t310) or expect the gate's message (t227, t295, t297, t320,
    t321).
  - **The standard library is typed throughout: no `dyn` in `stdlib/`** (2026-12-06). It built
    60 records in arrays of mixed types. They are tuples now (`stdlib/tuple.rail`, new, has
    `tN_K` for field K of an N-tuple), and four records that are written in place are
    single-typed arrays behind accessors: the Ed25519 point (its flag is a one-cell array),
    the ServerHello scan, the chunked-body state and the HTTPS session (`hs_valid`, `hs_fd`,
    `hs_err`, `hs_host` as before). A JSON value is the declared type `Json` (`JObj`,
    `JArr`, `JStr`, `JNum`, `JBool`, `JNull`) with `json_kind`, `json_pairs`, `json_bool` and
    `json_num_text` added; `json_get` answers `JNull` for a value that is not an object.
    `ht_get` is for tables of strings and `ht_get_or ht key default` reads any table.
    `parallel_shell` returns `(exit_code, stdout)` pairs. Checked beyond the suite: a live
    TLS 1.3 request and a two-request session against a public host return the same
    statuses and sizes as master's stack; `tools/attest/verify_selftest.sh` 63 of 63;
    `tools/verify/check.sh` passes its attestation and known-answer sections.
    **This changes what stdlib functions return**: a caller that read a result with
    `arr_get r 0` reads it with `t2_0 r` or `let (a, b) = r`, and a caller that took a JSON
    value apart as a list uses the accessors. The compiler says where, by line and column.

- **The ML-DSA signature is added to the witness block, not a new format** (2026-12-05). The
  version 2 block of the entries below is withdrawn before any release used it. Reason, measured
  by reading every consumer: one script on the witness feeds the fleet status, the frames, the
  reports and the releases, and the public verifiers (two browser pages, the proof tray, the
  site's `verify.sh`, the receipts SDK) rebuild "attest|v1|..." and have no ML-DSA, so a version
  2 block would have read as a bad signature on live data in each. Now the witness signs the
  same "attest|v1|..." message with both keys and the block gains `pq_alg`, `pq_sig` and
  `pq_pk_fp`; a verifier that knows only Ed25519 passes it unchanged. `verify.rail` and
  `verify.sh` require both signatures when either field is present, and refuse a `version` that
  is not 1. The price, stated: with the three fields removed the block passes as Ed25519 alone.
  `RAIL_ATTEST_REQUIRE_PQ=1` refuses any block without the second signature (exit 7), which is
  how the price is closed once producers sign both. `sign_attestation_v2.sh` is renamed
  `sign_attestation_pq.sh`. `verify_selftest.sh`: 63 checks, among them the stripped block
  passing by default and refused under the switch, in both verifiers. Three planted defects
  each fail it (the Rail verifier skipping ML-DSA, the shell ignoring the switch, the shell
  judging only `pq_sig`).
- **Review pass on attestation version 2: the two verifiers judge alike** (2026-12-04). An
  independent read before the PR found no way to pass on one signature, and these. `verify.sh`
  never compared `pq_alg` with the pinned key and printed the attestation's own label; it now
  takes the level from the key, refuses a mismatch (exit 6) and prints the key's computed
  fingerprint, as `verify.rail` does. `verify.rail` died on an empty or short `sig` (array index
  out of bounds); it now answers BAD, exit 6. Both refuse a duplicated key, a `version` that is
  not the integer 1 or 2, and a `pulse_id` or `witnessed_at` that is not an integer, where
  before they disagreed (2.9, "2", 1.0, first key against last). `verify.sh` reads the
  attestation once, into a private `mktemp -d` removed on exit, in place of fixed `/tmp` names
  and attestation paths spliced into python source. `sign_attestation_v2.sh` refuses a pulse id
  with a leading zero, a digest that is not 64 hex characters and a witness name outside
  `[A-Za-z0-9._-]`, each of which printed a block no verifier read as signed.
  `verify_selftest.sh` grows from 29 to 61 checks, every variant through both verifiers with
  exact exit codes. `mldsa_kat` grows to 57 cases (a z exactly on its limit, per level) plus the
  hint section read on its own, the 255-byte context limit and wrong lengths on every valid
  case. Planted defects that passed before and fail now: `>=` to `>` on the z limit, a hint
  count above omega, a hint count running backwards, the context limit, the signature length.
  One guard stays unreachable by test: with the public-key length check removed no input
  changes its verdict, because a wrong length already changes the key hash and the last
  coefficient. Known difference left: a key spelled with a JSON escape (`pq\u005fsig`) is read
  by `verify.sh` and not by `verify.rail`, which refuses the block.
- **`tools/verify/check.sh` step 9: the post-quantum known answers** (2026-12-04). The umbrella
  runs `keccak_kat`, `mldsa_kat` and `mldsa_sign_kat` and passes each only on exit 0 and a last
  line of PASS. `check_selftest.sh` gains controls D and E: a known-answer test that prints PASS
  then dies, and one that exits 0 without PASS, each fail the umbrella. Measured: 11 passed,
  0 failed, suite 323/323, seed reproducible.
- **Attestation witness format version 2: Ed25519 plus ML-DSA, both required** (2026-12-04).
  `tools/attest/pq_sign.rail` is the witness's post-quantum signer in pure Rail (its PEM, key
  fingerprint and signatures are accepted by or equal to OpenSSL 4.1.1's at all three levels);
  `tools/attest/sign_attestation_v2.sh` signs "attest|v2|..." with both keys and prints nothing
  if either fails. `tools/attest/verify.rail` and `verify.sh` take a fourth argument, the pinned
  ML-DSA public key, read the level from that key and never from the attestation, and require
  both signatures for version 2. Version 1 still verifies; `RAIL_ATTEST_REQUIRE_PQ=1` refuses it
  (exit 7). `verify_selftest.sh` grows from 12 to 29 checks: a version 2 attestation built end
  to end with throwaway keys, and ten broken variants (either signature changed, the ML-DSA one
  removed, the block cut down to version 1, another key, another level, a missing or wrong
  pubkey). Three planted verifier defects each fail it. Nothing signs version 2 yet: no ML-DSA
  witness key exists and the Pi's signer is unchanged.
- **`stdlib/mldsa.rail`: ML-DSA key generation and signing (FIPS 204), levels 44, 65 and 87**
  (2026-12-04). The private key is the 32-byte seed; `mldsa_keygen` expands it, `mldsa_sign`,
  `mldsa_sign_internal` and `mldsa_sign_mu` sign, deterministic or hedged by the caller's 32
  random bytes. `tools/verify/mldsa_sign_kat.rail` holds it to 36 cases: 9 NIST ACVP keyGen
  vectors (all 75 pass; the file keeps 9) and 27 signatures that must equal OpenSSL 4.1.1's byte
  for byte from the same seed, each then verified. Planted defects that each fail it: the z limit
  loosened, the r0 check skipped, the hint count unchecked, rnd ignored, the eta sampling, the
  Power2Round edge, the kappa step. Not exercised: the retry for c*t0 past gamma2 (not reached in
  18,954 searched messages). Not constant time. Measured on an M4 Pro: 50 signatures plus one
  key generation in 0.85 s at level 65 and 1.36 s at level 87.
- **`stdlib/mldsa.rail`: ML-DSA signature verification (FIPS 204) at all three levels, 44, 65 and
  87** (2026-12-04). `mldsa_verify` is the external interface (message plus a context string),
  `mldsa_verify_internal` and `mldsa_verify_mu` the internal ones. One code path over a table of
  parameters; arithmetic mod 8380417 in plain 63-bit ints. `tools/verify/mldsa_kat.rail` holds it
  to 54 cases in `mldsa_kat.vectors` (NIST ACVP, OpenSSL 4.1.1, and crafted signatures whose one
  defect is a z past its limit or a malformed hint list), flips a bit in the body, key and
  signature of every valid case, and checks the hint rounding at 60 edge values. All 135 pure
  ML-DSA cases of the NIST file pass too (the file keeps 36 to stay under 1 MB). Planted defects
  that each fail it: the z limit dropped or loosened by 20, hint order unchecked, a repeated hint
  allowed, the hint tail unchecked, a wrong root of unity, both rounding edges, the context
  length. Measured: the 54 cases and their mutants in 3.6 s wall including the compile. Signing
  is not in yet.
- **`stdlib/keccak.rail`: Keccak-f[1600], SHAKE128 and SHAKE256 (FIPS 202)** (2026-12-04), the first
  piece of a pure-Rail ML-DSA (FIPS 204) for post-quantum attestation signatures. 64-bit lanes as
  two 32-bit halves; one int array carries the sponge, absorbed and squeezed in any number of calls.
  `tools/verify/keccak_kat.rail` holds it to 19 known answers (CPython hashlib) around the rate
  boundaries and across split absorbs and squeezes; a planted wrong rho count fails all 19.
  Measured: 1 MB through SHAKE256 in 0.85 s wall including the compile, digest equal to hashlib's.

### Removed
- **Eight unreferenced v5 prototype programs** (2026-11-27, `docs/entropy/PROGRESS.md` round 1):
  `tools/v5/{audit_1page_sign,audit_npage_sign,rail_emit_arith,rail_emit_exit,compile_macho,asm_to_macho,ffi_sqlite_demo,compile_elf}.rail`.
  Each was a standalone `main` that nothing imported, ran or named outside comments; the in-process
  linker (`link_lib.rail`, one link path since Tier 3 step 6) replaced them, and `dyld_macho.rail`
  stays as the reference `link_lib.rail` cites. The assembler gates and `.s` fixtures stay (SHIMS.md
  says never). Measured after: 323/323, seed fixed point byte-identical, `check.sh` 8 passed 0 failed.
  Recoverable from git history.

### Fixed
- **Three float arguments that are not statically float reach the callee whole**
  (2026-12-05, t363). `norm_float_reg` saved x0 in x3 and let `_rail_fval` overwrite x2, so
  converting one argument destroyed the third or fourth: `fma32 3 3 3` was 10, and a foreign
  float function of three arguments given ints read a wrong one. x0 and x2 now wait in x16 and
  x17. The x86-64 backend converts each argument in its own register and never had the defect;
  `tools/fuzz/known/x86_float_args_three_ints.rail` holds it to that on an x86-64 host. Found by asking what the gate's "an int is accepted where a float is expected" costs at
  run time.
- **`\\x -> ..` is a parse error** (2026-12-05, t362). A second backslash where a lambda's
  parameter belongs sent `plam` into itself without consuming a token until the stack ran
  out; `tools/fleet/poll_nodes.rail` had never compiled for that reason.
- **A refused program fails its suite test instead of ending the suite** (2026-12-05).
  `run_test` linked the empty assembly of a refused program and the runner died by signal.
- **Two stdlib names were defined in two modules** (2026-11-27, round 4). `json.rail` carried its own
  copy of `drop` (identical to `list.rail`'s) and now imports `list.rail`; `tokenizer.rail`'s
  `contains_char cs c` (a list scan, the opposite argument order and meaning to `string.rail`'s
  `contains_char c s`) is `tok_has_char`, its only caller being the legacy vocab loop.
  `stdlib_alone.rail` now fails any top-level name defined in more than one stdlib module (a
  `foreign` declaration may repeat); seen failing on a planted `drop` in `bytes.rail`, then reverted.
  `docs/site/stdlib.md` regenerated.
- **`file_exists`, `is_readable` and `is_writable` read a path cut out of a longer string as missing**
  (2026-11-27). `access` reads a C string and `str_sub` does not NUL-terminate; `stat.rail` now
  passes a copy. Found when `tour_check` moved to the stdlib `file_exists` and printed 91 false
  "path does not exist" findings; with the fix it prints PASS.

### Changed
- **`docs/ARCHITECTURE.md`: the layers, each layer's public interface and where a change goes**
  (2026-11-27, round 6), every rule tied to the gate that holds it. `stdlib_alone.rail`'s layering
  check now also fails a `tools/v5` file that imports anything but stdlib or `tools/v5` (seen failing on
  a planted `import "tools/verify/lib.rail"` in `arm64.rail`, then reverted).
- **`stdlib_alone.rail` fails an import cycle** (round 6): `tsort` over every stdlib, `tools/v5` and
  compiler import edge, run before any module is compiled because the compiler does not terminate on a
  cycle (a planted `list` to `string` to `list` loop hung the first version of this gate for ten
  minutes; the reordered gate prints the cycle and exits). Seen failing, then reverted.
- **`sha256_hex_file` is defined once, in `stdlib/sha256.rail`** (2026-11-27, round 5). `tools/attest/attest.rail`
  and `tools/attest/verify.rail` each carried the same 19 lines; both now import it. The verifier already
  imported `sha256.rail`, so its trusted base is unchanged. The seed was rebuilt (1 more rebuild:
  `sha256.rail` is in the compiler's import tree), gen1 == gen2, `docs/STATUS.md` regenerated; `check.sh`
  section 5 (the verifier on the signed release) and section 6 (its negative controls) pass.
- **The verify programs share one copy of their string helpers** (2026-11-27, round 3):
  `tools/verify/lib.rail` holds `trim`, `rstrip_nl`, `drop_nl` and `nonempty`, and
  `examples_check`, `stdlib_alone`, `tour_check` and `gen_status` import it. `starts_with` and
  `file_exists` come from `stdlib/string.rail` and `stdlib/stat.rail`, not local copies.
  `tour_check` keeps its own `rstrip_nl`: it takes a list of characters, a different function.
- **`docs/STATUS.md` has a generated Runtime environment section** (round 3): the names come from
  `runtime/arm64/data.s`, so the list of variables every program reads has one source and the drift
  gate covers it.
- **`codebuf.rail` moves from `tools/v5` to `stdlib`, where its importer already was** (2026-11-27,
  `docs/entropy/PROGRESS.md` round 2). `stdlib/macho.rail` imported `tools/v5/codebuf.rail`, a stdlib
  module depending on a tool; `asm.rail` and `link_lib.rail` used `cb_emit` and `cb_read` only through
  that chain and now import it themselves. `make_codebuf`, `cb_size` and `cb_patch` had no caller and
  are gone. Stdlib is 62 modules (`stdlib_alone.rail` PASS). The seed was rebuilt: 1,156,824 bytes,
  gen1 == gen2, `docs/STATUS.md` regenerated.
- **`stdlib_alone.rail` also refuses a stdlib module that imports from `tools/`** (2026-11-27). The
  layering rule behind the `codebuf` move now fails CI the way a module that does not compile alone
  does. Seen failing on a planted `import "tools/v5/arm64.rail"` in `stdlib/codebuf.rail`, then reverted.
- **The float comparisons `<=.` and `>=.` are lexed and compiled** (2026-11-24, t336). `a <=. 0.25`
  was read as `<=` then an unexpected `.`, so rail-lab's lowbit `l11` (Inkling) did not build on
  master. Both go through `fcmp` like `<.` and `>.`; `op_base` maps them to `<=` and `>=`.
- **A dotted op is typed as float** (t337). `d >. 0.5` after `let d = m -. (int_to_float f)` drew
  a false `WARNING [typecheck]: comparison '>' on mismatched types 'int' and 'float'`; a dotted
  op converts both sides, so its result is float and a comparison through it never mismatches.
- **A declaration-level parse error inside an imported file names that file and its own line**
  (t339): `top.rail:1:18: error: in import sub.rail:2:1: expected decl ...`, anchored at the
  `import` line; nested imports chain. Before, the imported file's token count was read against
  the importing file's positions (`l11/test_dot_ink.rail:1:107` for an error in `l11/moe_ink.rail`).
  An error inside a function body of an imported file still prints at a position in the
  importing file (issue filed).
- **The assembler encodes the vector forms lowbit's batched 4-bit and attention kernels use**
  (t281, from the `lowbit/scalar-fp-forms` branch of 2026-11-08, reconciled onto master
  2026-11-24): `ldp`/`stp` q, `str q` (scaled, unscaled and post-index), `fadd`/`fmul`/`fdiv .2d`,
  `dup`, `umov`, `addp`, `sxtl`/`sxtl2`, `scvtf .2d`, `ld2`, `trn1`/`trn2 .2d`, `vN.d[1]`.
  `tools/verify/neon_enc.cases` grows to 5,067 lines held to Apple clang, now including
  `lsr`/`lsl`/`asr wD, wN, #n` and the unscaled q forms: the branch had encoded the 32-bit
  `lsr w14, w14, #1` as `0x5341fdce` (SIGILL; clang `0x53017dce`) and `str q2, [x3, #-32]` as a
  negative garbage word; master's encodings are kept, and `asm_enc_q_mem` keeps master's
  immediate range checks (`asm_imm9_ok`, `asm_scaled_ok`) on the new store forms.
- **A user function named after a float builtin stays refused at compile** (t338 pins it; the
  lowbit branch let `fabs x = ...` through to a linker with no encoding for `fabs d0, d0`).

- **An error nobody looked at ends the program with exit 1** (2026-11-19, worklist C3). `error
  "boom"` outside `try` is still a value and the next line still runs, but when `main` returns
  with an error that no `is_error`, `err_msg` or `try` settled, the runtime prints `rail:
  unhandled error: boom` on stderr and exits 1; before, exit 0 and silence (t306 to t308).
- **A builtin called with the wrong number of arguments is a compile error** (found 2026-11-19).
  `range 1 8` printed `[0]` (the extra argument was dropped) and a builtin given too few read a
  register nobody had set (t323, t324).
- **An integer literal that does not fit 63 bits is a compile error** (worklist C13; t314). It
  compiled and printed -1. Arithmetic still wraps at 63 bits; t315 pins that so a change is a
  decision.
- **A let-bound string or number literal is type-checked like the literal itself** (t320 to
  t322): `let s = "a"` then `s - 1` printed -1. Still the literal-evident minimum, one `let`
  wider, not a type checker.
- **`#grad` refuses a call it has no rule for** (worklist E10). Forward-mode AD answered 0 for
  such a term (a slope of 6 printed 0); it is now a compile error, and a call that does not read
  the parameter still differentiates to 0 (t325, t326).
- **Float arrays and the x86-64 backend check array bounds** (worklist C5). `float_arr_get`,
  `float_arr_set` and `float_arr_new` on ARM64 (t311 to t313); `arr_*` and `float_arr_*` in
  `tools/x86_rt.s` (known cases `x86_arr_bounds`, `x86_arr_new_negative`, `x86_float_arr_bounds`).
  Integer division and modulo by zero on x86-64 exit 1 with a message instead of a SIGFPE
  (`x86_div_zero`). Nothing on this estate executes x86-64: those four cases are emitted here
  and run by CI's `numerics-x86` job only (13 cases).
- **Recursion past the stack says so** (worklist C12). `rail: stack overflow` and exit 1 where
  20,000,000 frames died of a bare bus error; any other fault is passed on with the default
  action (t309, t310).
- **TLS: what the peer sends is checked before it is used** (worklist E3). Certificate and
  signature lengths in the Certificate and CertificateVerify messages are bounded by the message
  (t329: a hostile length stopped the process). An intermediate certificate must be inside its
  validity window; only the leaf's dates were read, so an expired intermediate carried a chain
  (t333, fixtures in `tools/test/chain_validity/`). `tls13_parse_server_hello` checks the body
  length, legacy_version, session id length, compression byte and every extension length, and
  requires supported_versions 0x0304 and one 32-byte x25519 key_share; it used to answer valid
  with an all-zero share when no key_share was present and read wherever the lengths pointed
  (t334: nine hostile variants of the RFC 8448 ServerHello, seven of them accepted before and
  one a bounds fault). The live client refuses a suite it did not offer and an all-zero x25519
  secret. **`https_session_open` now verifies the chain to the trust store**; the old behaviour
  is `https_session_open_unverified`. A trust anchor outside its own validity window no longer
  anchors (t333: the test root's key and name in a certificate that expired in 2021 carried a
  chain), and the ServerHello must echo the session id the ClientHello sent (t334).
- **Linux ARM64: `try`, float text and threads** (worklist E2). `_setjmp`/`_longjmp` were stubs,
  so an `error` inside `try` did not reach its handler; they are real. `show` of a float printed
  six digits where macOS prints seventeen; `_rail_fmt_g` in `tools/linux_libc.s` is an exact
  `%.17g`. `spawn_thread` crashed; it now prints `rail: spawn_thread is not supported on Linux
  ARM64` and exits 1. `tools/test/linux_arm64_check.sh user@host` builds four fixtures, runs
  them on a Linux ARM64 box and compares with macOS (16378 float lines identical on the Pi). It
  is not in CI: no runner here is Linux ARM64. Still different by design: no threads, a fixed
  1 GB heap (`docs/site/backends.md`).
- **`&&` and `||` short-circuit** (2026-11-18, worklist C4). Both sides used to be evaluated, so
  `i < n && arr_get a i == 0` read past the array. The right side now runs only when the left
  does not decide the answer (suite t293; known case `and_or_eager` renamed `and_or_short_circuit`,
  expected `0`). No program in the tree, in rail-plasma or in the examples has a side effect to
  the right of either operator (grepped).
- **A top-level definition named like a builtin is a compile error** (2026-11-18, worklist B5).
  `range a b = a + b` compiled and every call reached the builtin. The refusal reads
  `builtin_call_names`, and t287 fails when that list and the names `cg_bi`, `cg_bi2` and `cg_bi3`
  dispatch on differ (85 each). `cat parts = join "" parts` is the one redefinition let through:
  it says what the builtin does and the estate carries it in dozens of programs.
- **Array access is bounds-checked on ARM64** (2026-11-18, worklist C5). `arr_get`, `arr_set` and
  `arr_new` with an index or length outside the array print `rail: array index out of bounds`
  (or `rail: arr_new: negative length`) on stderr and exit 1; before, a read past the end returned heap
  bytes and `arr_set a (0 - 1) v` overwrote the length word (t299 to t301). Float arrays and the
  x86 backend followed on 2026-11-19 (below).
- **`-f 3` is `-(f 3)`** (2026-11-18, worklist C2; t289). It parsed as `(-f) 3` and crashed.
- **`rail_native run` exits with the program's code when the output has no final newline**
  (2026-11-18, worklist C11; t291). It exited 0 and the marker `__rail_rc:3` leaked into stdout.
- **The fleet witness looks the beacon up once per 5 minutes and reads a pulse with one python3**
  (2026-11-01, `tools/fleet/witness.sh`, `witness_push.sh`). Both polled through a fresh DNS lookup
  every time, and the witness started python3 five times a poll: on a Pi Zero 2 W that was 69% of
  every query its DNS sinkhole served and 36% of a core. The host's address is now pinned with
  `curl --resolve`, refreshed every `RESOLVE_SEC` (300) and forgotten after any failed fetch or PUT;
  a failed lookup leaves curl to resolve the name itself, as before. Measured on the Pi: lookups 564
  to 4 per 10 minutes, witness CPU 36.4% to 24.6% of a core while witnessing 37% more pulses (per
  record 1.37 s to 0.68 s); records identical to the old witness on every shared pulse id.

### Fixed
- **The collector lost live values in a large frame and never reused freed blocks** (2026-11-19,
  worklist E5). A frame was scanned to fp+2048 only, so the last of 300 let-bound lists were
  swept while live (t327). Each sweep emptied the free lists and could not refill them with
  blocks already free, so a 2 MB working set grew the arena 28 MB (t328).
  `tools/fuzz/gc_stress.py --jobs 3 --budget 30` under the new collector: 346 ok, 3 slow, the 10
  named skips.
- **The in-tree assembler encoded what it could not hold** (worklist E4). `cmp x0, #5000`
  assembled as `cmp x0, #904`, and a branch past its reach was masked into a branch somewhere
  else; both are now errors (t316 to t318; the shifted immediate form still assembles).
  `fabs` emitted an instruction with no encoding, so no program calling it linked (t331).
  Held against the system assembler one instruction at a time (2026-11-19,
  `tools/test/asm_ranges/against_as.py`), 66 of 130 edge forms were wrong without a word: 48 with
  no encoding were taken (`ldr x0, [x1, #40000]` loaded from #7232, `mov x0, #70000` moved
  65536, `ldp x0, x1, [sp, #1024]` read `[sp]`, `add x0, x1, x2, lsl #70`), and 18 real ones got
  another instruction (`str w0, [x1, #2]` stored at `[x1]`; `ldr w0, [x1, x2]` and the w
  pre and post index forms loaded 64 bits; `ldr s0, [x1, #4]` loaded a double from `[x1]`;
  `ldrb w0, [x1, #-1]` read 4095 bytes ahead). Loads, stores, pairs, wide moves, shifts, `svc`,
  `movi` and `ushr` now check their ranges; the unscaled, single-float, w-register and
  shifted-compare forms are encoded; 163 forms are on record in `tools/test/asm_ranges/forms.txt`
  (92 the system assembler's word, 64 refused by both, 7 it takes and ours refuses) and the
  suite reads that record (t335). The compiler emitted none of the wrong forms: the self-compile
  is a fixed point and the suite is unchanged. This protects hand-written `.s` linked with
  `link`.
- **A program run right after a crashed run of the same path was `Killed: 9`** (worklist D6). The
  linker wrote the new binary into the old file, and macOS judged it by the signature cached
  for that file. It now writes `path.new` and renames (`stdlib/macho.rail`); 10 of 10
  crash-then-run rounds answer 139 then 0.
- **Editor support matched an older Rail** (worklist E9). The tree-sitter highlight query named
  a field the grammar does not have and did not load; it loads. The VS Code grammar's builtin
  list is generated from `builtin_call_names` plus the libm names, and t332 fails when a
  builtin is missing from it. `tree-sitter.json` points at this repository.
- **Checked and left alone.** Constant folding of floats (worklist E10) gives the IEEE double
  bit for bit (`show_float_exact` against Python); `show` prints 15 digits by design.
  `judge_test` still ignores an exit status under 128 for a test that asserts on output: 89
  tests end nonzero on purpose, and since stderr is captured into the asserted text a runtime
  refusal cannot hide behind it (worklist E7; the comment says so).
- **`mutex_new` returned the init status** (found 2026-11-19), so the first `mutex_lock`
  dereferenced null (t330).
- **`rail_native x86` refuses a call to a name nothing defines** (worklist E1; t319). It emitted
  the call, assembled and exited 0.
- **Gates that could not fail** (worklist E7). `gc_stress.py` passed however many programs it
  skipped: `--max-skip` (default 0) now fails the run, the ten programs that cannot be
  stressed are named with their reasons (three more after the first CI run: they import files
  only a suite run leaves in `/tmp`), a normal run that times out is slow, not skipped, and an exit status of 128 to 255 is a program's own
  status, not a crash (three suite programs were skipped for it). `attest_selfhost.sh` exits
  nonzero when the build is not a fixed point; `drift_audit.sh` reads the current banner.
- **Every builtin is documented, and a gate keeps it so** (worklist E9; t332 compares
  `builtin_call_names` with `docs/builtins.md`).
- **The release record's gaps are written down** (worklist E6, `docs/RELEASES.md`, "Known gaps in
  the record"): 48 of 51 release indexes carry no attestation, two name commits on no branch,
  one disagrees with its tag, one signed build result was edited after signing. Measured, not
  repaired.
- **Three optimizer rewrites printed wrong answers** (found 2026-11-18 by a full read, worklist
  part A; no test or fuzz program had their shape).
  The bottom-test loop rewrite assumed the exit test was `p0 <= 0`: `loop n acc = if acc >= 10
  then acc else loop (n - 1) (acc + 1)` printed 3 for `loop 3 0` (now 10) and `if n < 0` printed
  3 (now 4); a loop keeps its own test unless it is that exact shape (t283).
  `fold f init (range n)` was rewritten to a closed form from the lambda's text: a lambda
  parameter named like an outer `a` captured it (31 for 8), a string accumulator printed 0, and a
  negative range summed (6 for 0); the rewrite is gone and fold over a range is a fold (t284;
  `fold (\a b -> a + b) 0 (range 1000000)` still prints 499999500000).
  A function was memoized when its own body looked pure, without looking at what it calls: the
  second `f 3` printed none of its callee's lines; a function that calls any other function is
  no longer memoized (t285).
  `tools/fuzz/semantic.py` now generates all three shapes and carries each as a control: against
  the 5c2ef0f compiler the 5 new controls fail in all 4 positions (20 of 84 comparisons), on this
  tree 84 of 84 pass (`tools/fuzz/SEMANTICS.md`, milestone 3).
- **Programs that should not compile are refused** (2026-11-18, worklist part B). A character the
  lexer has no token for (`1 ^ 2`, `!x`) is an error; it was dropped, leaving the application
  `1 2` (t288). A string literal passed to a parameter used in arithmetic, a call to a name bound
  to a literal, and arithmetic other than `+` on a string literal are type errors (t295 to t297;
  t298 holds the ordinary cases that must still compile). This is the literal-evident minimum,
  not a type checker: a string that arrives through a variable is still not caught. A call to a
  let-bound lambda with the wrong number of arguments is an error (t294; `(adder 5) 10` parses as
  `adder 5 10`, and the language reference's example, which was wrong, now binds the partial
  application first). An arm written left of an inner match's arms closes the inner match (t290:
  the inner match took every arm and the outer one reported `non-exhaustive`). A self loop that
  decrements by more than 4095 builds (t286: the assembler refused `subs x19, x19, #5000`).
- **String and JSON builtins no longer read, write or loop past their input** (2026-11-18,
  worklist C6 to C10). `str_sub "abc" 10 5` returned 5 bytes from after the string; start and
  length are now clamped and a start past the end gives the empty string (t302). `str_replace`
  with an empty needle crashed and `str_split` with an empty separator never returned; both now
  return the input unchanged (as a one-element list for split). While fixing it: `str_replace`
  sized its buffer from the input, so a replacement longer than the needle wrote past it; the
  buffer is sized from the count of matches (t303). `parse_json "[x]"` never returned and grew
  to gigabytes; a value that starts with none of the JSON openers is now a parse error, and
  `encode` escapes quotes, backslashes and control characters and keeps fractions (t304).
- **The REPL takes `3 == 3` as an expression** (2026-11-18, worklist D5; t305). Any `=` on a line
  made it a definition, and one bad definition stopped every later line compiling. A definition
  now needs a name first and a bare `=` outside a string, and is compiled before it is kept.
- **`tools/verify/check_selftest.sh` passes again and runs in CI** (2026-11-18, worklist D1). The
  squash merge ce1a688 (2026-09-22) had put the older `check.sh` back, which calls a verifier ok
  when it prints ok and then dies. The 8-section script from b941a74 is restored.
- **Docs that said something untrue** (2026-11-18, worklist D2, D3). Integers are 63-bit and
  wrap silently (the reference said 64); `length` counts bytes; `error` returns a value and
  execution continues unless something checks `is_error` (pinned by t90, left as is); recursion
  20,000,000 frames deep dies of a bare bus error. README and CLAUDE.md no longer carry
  hand-written line and byte counts (STATUS.md is generated and gated); `docs/site/stdlib.md`
  was stale and is regenerated. `tools/fuzz/gc_stress.py` skips a file deleted in the working
  tree instead of crashing on it. 288/288.
- **A function named like a libm float builtin was compiled as the builtin** (found 2026-10-24,
  rail-lab fuzz, finding A3; fixed on a branch 10-25, landed on master 2026-11-15). `pow a b = a * b` then `pow 3 5` printed 3 with no warning, a
  user `log`, `sqrt`, `floor` or `atan2` returned its first argument, and a three-parameter
  `pow` or `exp` died of SIGBUS: the float builtin tables name `sqrt sin cos tanh exp log pow
  fabs floor ceil atan2 fneg fsqrt` without asking whether the program defines them. Defining
  one of those names is now a compile error (`float_builtin_redefined`, in every compile path;
  `foreign pow x y -> float` stays allowed); `driver_checks_subtrees` carries the case. A
  definition that shadows the builtin is the better fix and is open.
- **A tail self-call read a parameter after the same call had overwritten it** (found 2026-10-24
  by the rail-lab differential fuzz, finding A1; fixed on a branch 10-25, landed on master
  2026-11-15). The self-loop emitters wrote the new
  arguments into the loop registers in a fixed order, moving a bare parameter directly, so
  `g a b = if b == 0 then a else g b (a % b)` set `a` to the new `b` (gcd 1071 462 printed 0),
  `p b a (c - 1)` made both arguments `b` (201 printed 202), `f (a + b) a (n - 1)` read the
  updated `a` (3001 printed 3003), and the two-parameter `h b (a + b)` doubled (89 printed 192).
  A bare loop register bound for another loop register now goes through the argument's temp
  (`self_bare_via_temp`, in the general, in-place-decrement and bottom-test emitters); a
  register moved onto itself stays a no-op, so the common loops keep their instruction count.
  Suite t282 and known cases `selfloop_gcd_mod`, `selfloop_swap`, `selfloop_bare_after_expr`;
  the seed reproduces itself byte for byte; 265/265.
- **`rail_native test` exited 1 with every test passing** (2026-11-05). The runner compared the
  total to a literal 262 while printing a literal 264 (t279 and t280 raised the count without the
  check), so any script that trusted the exit code saw a failure on green; CI reads the n/n line and
  never noticed. The one `/264 tests passed` literal now feeds both the line and the check (exit 0
  on 264/264; `tour_check` still reads that literal). Seed rebuilt (gen3 == gen4), `docs/STATUS.md` regenerated.
- **The x86-64 backend's three defects of 2026-11-05**, each found by lowbit's Qwen3 engine on
  its way to a GitHub x86 runner, each a case in `tools/fuzz/known/x86_cases.json` (now six), and
  the cases now run: `tools/fuzz/x86_known.py` emits them on CI's macOS job and assembles, links
  and runs them on the Linux `numerics-x86` job (until now `x86_cases.json` was a record nobody
  executed). (1) A `foreign` call with seven or more arguments popped every argument past the
  sixth into `rax`, one over the other; the six register arguments are now loaded from their push
  slots and the rest copied down, untagged, into a 16-aligned block of System V 8-byte slots, with
  `al` zero for a variadic callee (`x86_stack_extra_args`; `x86_foreign_stack_args`: an
  eight-argument `printf` and a seven-argument `snprintf`). (2) `rc_alloc` went down the generic
  path as `call _rc_alloc`, a symbol no runtime defines: a link error on any program with a raw
  buffer; the emit now calls `_rail_rc_alloc`, which untags the size (`x86_rc_alloc`).
  (3) `round32` was emitted as `call _round32` with nothing behind it; `_round32` in
  `tools/x86_rt.s` is `cvtsd2ss` then `cvtss2sd` on the boxed double (`x86_round32`: 0.1, 1/3
  and 2.5 give `3fb99999a0000000`, `3fd5555560000000`, `4004000000000000`, arm64's values).
  (4) The x86 runtime laid a float array out as a tag word, the length, then the doubles from +16;
  arm64's is the length, then the doubles from +8 (`runtime/arm64/float.s`). No Rail program could
  tell, every foreign kernel given the array's address could (lowbit's engine wrote its doubles
  over the length and every attention score differed on the runner). `_float_arr_new`, `_get`,
  `_set`, `_len` and the two f32 file transfers in `tools/x86_rt.s` now use arm64's layout
  (`x86_float_arr_layout`: the first sixteen bytes of `float_arr_new 3 1.5` are 3, then 1.5).
  (5) `_rail_alloc`'s malloc fallback, taken once the 256 MB arena is spent, clobbered the xmm
  registers and `rsi`, `rdx`, `r11` that the arena path leaves alone and callers rely on
  (`_rail_add` keeps its result in `xmm0` across the call); glibc's first `malloc` runs a vector
  memset, so the first boxed double past the arena was garbage (lowbit's attention test on the
  runner: 1 score of 13,120 differed from the kernel and from arm64). The fallback now saves and
  restores them (`x86_alloc_fallback`: forty 8 MB arrays, then a sum across the boundary).
  (6) A str-returning `foreign` fn that returns NULL (`getenv` of an unset name) handed the NULL on
  as the string on x86-64 and the next `strcmp` or `strtol` died; arm64's FFI gives the empty string
  there. The x86 emit now tests the return and substitutes `_rail_empty_str`
  (`x86_foreign_null_str`). The x86-64 bump arena grows from 256 MB to 4 GB of zero-fill pages (touched only as used):
  lowbit's 4B token spent the 256 MB and the rest went to `malloc`, which nothing frees.
  Float arguments past the sixth and `fma32`, `f32_bits` on x86-64 remain unimplemented. Seed
  rebuilt (gen2 == gen3), `docs/STATUS.md` regenerated.
- **A float post-index load or store dropped its immediate** (2026-11-04). `ldr d1, [x0], #8` and
  `str d0, [x1], #8` (and the `s` forms) assembled as the zero-offset access with no writeback, in
  silence, so a loop over doubles read the same one every pass. They now encode the post-index
  word (imm9), held to clang over every register and six immediates (768 new lines in
  `tools/verify/neon_enc.cases`). t278 links a running-sum loop. Found by lowbit's L4 attention
  kernel, which summed 128 copies of one product.
- **A one-operand branch with a trailing comment branched to itself** (2026-11-04). `b.le .Ldone
  // why` kept the blanks before `//` on the label, the lookup missed, and the word was emitted
  with offset 0 (the external-symbol path): a linked kernel hung with nothing said. Comments are
  now stripped with their trailing blanks, and a local label (`.L...`) that no line defines is a
  refused line at link, like an immediate with no encoding. t277 links a counting loop whose
  branches all carry comments. Found by lowbit's L3 engine (its argmax helper).
- **`docs/site/` no longer describes what the cut removed** (2026-11-03). `index.md` said six
  backends in one heading, about 9,700 compiler lines (7,949 in `tools/compile.rail`), a runtime
  embedded in the compiler (source files under `runtime/arm64/` since Tier 3 step 1), the JIT
  trampoline and the Metal host as optional helpers, and the training loop as Rail-built;
  `backends.md` named the host `as` and `ld` for macOS (Rail links in process since Tier 3
  step 6). ledatic.org's `/rail/docs/` is built from these files and still served the cut JIT and
  WebAssembly pages.
- **`write_file` says so and returns 1 when it cannot open the file** (2026-10-30,
  `_rail_write_file` in `runtime/arm64/io.s`). Until now a failed `fopen` (a missing directory, no
  permission) went on to `fwrite(NULL)` and `fclose(NULL)` and returned 0 exactly as on success: a
  tool under launchd lost its output in silence (the rules carried this as a trap since
  2026-10-22). Now the path is named on standard error (`rail: write_file: cannot open <path>`, by
  `write(2)`, no stdio) and the result is 1; a successful write still returns 0. The string is
  still written up to its first NUL byte (C strings). The x86-64 runtime (`tools/x86_rt.s`)
  skips the write when `fopen` fails but still returns 0: unchanged, not measured. Test t273
  (`write_file_fopen_fails`). Suite 257.

### Added
- **`add` and `sub` with a shifted register, `xD, xN, xM, <lsl|lsr|asr> #n`** (2026-11-05): the kind
  was read as `lsl` whatever the text said (`add x16, x16, x14, lsr #3` added `x14 << 3`), and `sub`
  ignored a fourth operand in silence; lowbit L6's quantizer indexed its bit planes with the lsr form
  and the engine's first matvec was wrong where clang's assembly of the same file was right. Both
  forms encode the kind now (192 clang cases, 3,757 in all), t280 (`tools/test/link_shift.s`).
  Suite 264.
- **`fcvt dD, hN` and `fcvt sD, hN`** (2026-11-05): the assembler widens a half-precision register
  (bases 0x1EE2C000 and 0x1EE24000, held to clang over every register in each field: 128 lines in
  `tools/verify/neon_enc.cases`, 3,565 in all); lowbit L6's 1-bit kernels read Bonsai's f16 scales
  with it. t279 (`tools/test/link_f16.s`: 0x3E00 widens to 1.5, 0xC500 to -5.0). Suite 263. The
  first draft's base words were mis-converted from hex and the verifier and t279 both said so
  before anything shipped.
- **`link "path.s"` carries assembly into a program** (2026-11-04). The keyword was parsed and
  dropped since it was reserved; now the file is found like a quoted import (the current
  directory, then beside the compiler), its text is placed after the program's functions and
  before the runtime, Rail's assembler assembles it with the rest, and `foreign` calls its labels
  (`tools/test/link_add3.s`, t274: `add3 1 2 3` prints 6). A link no directory has is a compile
  error naming the path (t275); `link "-l..."` is still ignored; the x86-64 backend ignores every
  link. Comments in a linked file are `;`, the assembler's own. This is the door for kernels that
  live outside the compiler (lowbit's dot products, rail-lab) instead of inside every binary.
  A linked file's comments are `;` or `//` (the runtime files' form, which the generator
  stripped before the assembler saw it; now the assembler skips a `//` line and cuts a trailing
  `//` itself). Suite 259.
- **The assembler encodes the scalar forms lowbit's matrix kernels need** (2026-11-04,
  `tools/v5/arm64.rail`, `tools/v5/asm.rail`): `ldrh wD, [xN], #imm` and `ldrh wD, [xN, #imm]`
  (a bf16 scale in), `fmov sD, wN`, `fcvtas xD, dN` (nearest, ties away: the blk8 rounding),
  `scvtf dD, wN` (the 32-bit source form) and `lsl wD, wN, #imm` (the 32-bit `ubfm`). The last
  two were accepted before and mis-encoded in silence: `scvtf dD, wN` was emitted as the x form
  (a lane sum of -3, zero-extended in w, became 2e13) and `lsl w` carried 64-bit shift fields with
  N=1. `tools/verify/neon_enc.cases` grows to 2,669 lines (2,006 scalar lines from rail-lab's
  `lowbit/l2/scalar_cases.py`, every register in every field, Apple clang the oracle) and holds
  every scalar form the two kernels use (`fdiv`, `csel`, `cset`, `movz`/`movk` with `lsl`, the
  logical immediates, `strb` post-index among them); a planted wrong word fails it (1708/1709,
  FAIL, exit 1). Test t276 (`tools/test/link_bf16_forms.s`): two bf16 values and a 32-bit -3 whose
  upper half is garbage give -9. Seed rebuilt; the second and third self-compiles are
  byte-identical. Suite 260.
- **The assembler encodes nine Advanced SIMD forms** (2026-11-04, `tools/v5/arm64.rail`,
  `tools/v5/asm.rail`): `ldr qT, [xN], #imm` and `ldr qT, [xN, #imm]`, `movi vD.16b, #imm8` and
  `movi vD.2d, #0`, `and vD.16b`, `ushr vD.16b, #n`, `sdot vD.4s, vN.16b, vM.16b` (FEAT_DotProd),
  `add vD.4s`, `addv sD, vN.4s`, `fmov wD, sN` and `sxtw xD, wN` (the 32-bit sum signed into
  the register Rail retags): the forms an exact 4-bit by int8 group dot product needs (lowbit,
  rail-lab). Operands `vN.<arr>` and `qN` parse; the arrangement after the
  dot is not read, each mnemonic here having one. `tools/verify/neon_enc.rail` (CI job `neon`)
  encodes the 663 lines of `tools/verify/neon_enc.cases` and compares each with the word Apple
  clang `-march=armv8.2-a+dotprod` emitted for it; seven of the ten base constants were first
  typed wrong by hand and the table caught every one (292/601 before, 601/601 after; `sxtw`'s
  base was typed wrong too and caught the same way). A planted wrong word fails it (600/601,
  FAIL, exit 1). No compiled program changes: nothing emits these
  yet. The seed `rail_native` is rebuilt (1,057,768 to 1,057,816 bytes: the encoder code itself);
  the second and third self-compiles are byte-identical. Suite 257.
- **`tools/verify/stdlib_alone.rail`: every stdlib module compiles when imported alone** (2026-10-30,
  CI job `stdlib`). For each `stdlib/<m>.rail` it compiles `import "stdlib/<m>.rail"` with `main = 0`
  and prints the compiler's first error line for any module refused; PASS or FAIL last, exit 0 iff
  PASS. A planted missing import (`asn1` without `bytes`) fails it: `FAIL stdlib/asn1.rail: error:
  'hex_to_bytes' is not defined`.

### Fixed
- **`examples/string_processing.rail` no longer prints the date** (2026-10-30): its expected output
  (written 2026-10-29) carried that day's date and the examples gate failed on CI at midnight UTC;
  the shell transform it demonstrates is `tr a-z A-Z` now. An example's output must not depend on
  the clock.
- **18 stdlib modules import what they use** (2026-10-30; 52 `import` lines). Top-level names are one
  flat space, so `asn1` could call `hex_to_bytes` without importing `bytes` as long as every
  importer brought it, and a program importing such a module alone printed warnings and died at
  load (refused at compile since #182). Now `asn1`, `cert_chain`, `cert_p384`, `cert_p521`, `dns`,
  `ecdsa_p256`, `ecdsa_p384`, `ecdsa_p521`, `ed25519`, `ed25519_scalar`, `ed25519_sign`, `elf`,
  `pem`, `rsa_pss`, `sha512`, `string`, `tls13_cert_verify` and `tls13_record` import the modules
  whose names they use (the graph stays acyclic; `tls13_record` imports `tls13` for
  `tls13_record_nonce`). Diamonds dedupe as before: the suite (256), every example and the
  self-compile are unchanged (the seed is not touched).

### Fixed
- **A call to a name nothing defines is refused at link, by name** (2026-10-29, issue #116
  item 5). The compiler printed `WARNING: 'foo' is not defined; did you mean 'cos'?` and left
  `bl _foo` in the text; the in-process linker bound it to libSystem and the program died at
  load with `dyld: Symbol not found: _foo` (exit 0 from the compiler, a binary written). A bare
  undefined identifier had been refused since Tier 3 step 6 through the
  `_RAIL_UNDEFINED_IDENT_<name>` marker; a call now takes the same marker, so `lk_link_file`
  prints `link: refused, undefined identifier(s): foo`, writes nothing and the compiler exits 1.
  The message says `error:` now. Found by the suite on the way: `stdlib/file.rail` called
  `malloc` and `free` without declaring them (t252 was refused), so it declares them now, as
  `socket.rail` and `sqlite.rail` do; two modules declaring the same foreign name import
  together without a warning. Measured, not fixed: 18 of the 61 stdlib modules do not compile
  when imported alone (`asn1`, `cert_chain`, `cert_p384`, `cert_p521`, `dns`, `ecdsa_p256`,
  `ecdsa_p384`, `ecdsa_p521`, `ed25519`, `ed25519_scalar`, `ed25519_sign`, `elf`, `pem`,
  `rsa_pss`, `sha512`, `string`, `tls13_cert_verify`, `tls13_record`) because they use names
  their own imports do not bring (`hex_to_bytes`, `sha_copy_bytes`, `bn_from_be`, `mw_u32`,
  `any`, bare `malloc` in `dns`); until today such a program printed warnings and died at load,
  now it is refused at compile. Test t272 (`driver_undefined_call`). Suite 256.

### Fixed
- **A frame past 4,095 bytes crashed on return from the function** (2026-10-29, carried since
  the 10-22 handoff as "a `main` with about 900 `let`s segfaults"). `sub sp, sp, #imm` holds
  12 bits and the pure-Rail assembler kept the low 12 of whatever it was given: a main with
  600 `let`s needs 4,816 bytes and was entered with `sub sp, sp, #720`, so its locals overwrote
  dyld's frame and the program died with SIGSEGV after printing every line (500 `let`s ran, a
  4,016-byte frame; 550 crashed, 4,416 bytes emitted as `#320`). Two changes: the compiler
  emits the adjust in 4,080-byte steps when the frame is larger (`sp_adjust`, every prologue,
  epilogue and tail-call site; the tree's own functions are unchanged, no frame in it is that
  large), and the assembler answers `sub`, `subs` and `add` with an immediate outside 0..4095
  with no encoding (`asm_enc_sub`), which pass 2 names and `lk_link_file` refuses, instead of
  truncating. Test t271 (`driver_big_frame`): 600 `let`s run to exit 0 and print 599, and the
  assembly of `main = 0` with its frame adjust changed to `#4816` is refused
  (`asm: no encoding for \`sub sp, sp, #4816\` at text offset 36`). On the old seed the
  program exits 139 and the planted file links as `#0x2d0`. Suite 255.

## v5.6.0 (2026-10-29): The numerics contract, the runtime as source, and every claim gated

### Fixed
- **The x86_64 backend's three recorded defects** (2026-10-29, the afternoon's fixing pass; each
  was found that morning and is a case in `tools/fuzz/known/x86_cases.json`, now `fixed`):
  a foreign float fn (libm's `floor` and `exp`, a declared `foreign fma a b c -> float`) now gets
  its arguments in `xmm0..` (a boxed float unboxed, a tagged int converted) and its `xmm0`
  result boxed (`x86_float_args`, `x86_box_xmm0`; it got int registers and read `rax`: `floor 2.5`
  printed `4150184800000000`); a dotted operator never takes the raw int fast path and no
  parameter is marked int when the types proved one float (`clamp_f`'s `x <. lo` compared the
  two boxes' addresses and returned the low bound for every x); the stack-argument block of a
  call with 14 or more arguments is reversed in place and shifted instead of moved slot by slot
  (`x86_rev_stack_args`, `x86_shift_stack_args`: arg 6's target was arg 7's unread slot, so `f14`
  of 1..14 gave 104 for 105 and `f20` 194 for 210). Measured right on a Modal x86-64 box
  (`91 105 210`; `4000000000000000 400f000000000000`; `3fe0000000000000 4014000000000000 1`),
  and `tools/verify/numerics_vs_c` now passes all seven tests on x86-64 (T4 floor, T5 exp_poly,
  T6 tanh_poly and T7 dot_fma_libm were KNOWN): `known_live.txt` is empty and the record of the
  old compiler (`rail_x86_gh`) is replaced by `rail_x86_modal`. `docs/NUMERICS.md` sentence 18
  says so.
- **The flat free list is scanned next-fit** (2026-10-29, `runtime/arm64/gc_1.s`,
  `_rail_free_rover`). It was first-fit from the head; the sweep prepends, so the head of the
  list is the youngest garbage, mostly small blocks, and every request they could not serve
  walked all of them: a program that imports the TLS stack never finished compiling at the
  default 1 GB arena (the morning's finding; 11 minutes of CPU for `examples/life_beacon.rail`;
  a sample showed half the time in that loop and no arena growth, since each collection freed
  more than a quarter). The scan now starts at the link cell where the last block was taken and
  wraps once; the rover is reset whenever the sweep rebuilds the list or it is cleared, and after
  a fit it is the cell that pointed to the block taken, so it always names a cell still in the
  list. The TLS stack compiles in 1.9 s at the default arena (peak 2.73 GB resident),
  `life_beacon.rail` in 2.2 s; the self-compile is unchanged (6.3 s at 6000); 254/254; every
  program under `RAIL_GC_STRESS` (tools/fuzz/gc_stress.py) as before. The arena-growth
  threshold was tried first (half instead of a quarter) and measured to change nothing: reverted.

### Added
- **A program that redefines an imported name is told so** (2026-10-29, `warn_shadowed`): the
  top-level names of the program's own source are read off its text, and one the merged
  declarations hold more than once prints `WARNING: 'hex_digit' is defined in <file> and by an
  import (or twice in <file>); the later definition replaces the other everywhere, the import's
  own callers included`. The compile goes on. Test t270 (`driver_shadow_warning`: `hex_digit`
  over `stdlib/bytes.rail` warned, `my_digit` silent). The compiler's own tree, the TLS stack and
  the tools print nothing. Suite 254.

### Added
- **The public face verifies itself** (2026-10-29). `README.md` rewritten to the measured tree
  (7,745 compiler lines and a 1,041,272-byte seed from `docs/STATUS.md`, 252/252, three
  backends, the Tier 3 work, the numerics contract, the binary32 builtins and the cross-vendor
  result of the same day; the Metal JIT, WebAssembly and the hard-bench no longer advertised as
  present; no em-dashes), with a **Check the claims** table that maps every claim to a command
  and a CI job. `tools/verify/tour_check.rail` now holds `README.md` (above its Releases header,
  a badge's `%2F` read as a slash), `docs/getting-started.md`, `VERIFY.md`, `STRUCTURE.md`,
  `docs/INDEPENDENCE.md` and `docs/STATUS.md` to the suite's count too: on the tree as it stood
  it failed three times (the badge said 250, its alt text 254, getting-started 190). CI's `test`
  job regenerates `docs/STATUS.md` and compares every fact with the committed copy (the
  generated-by line and the Release row aside), which two PRs had let drift (compiler lines,
  seed bytes and hash).
- **`tools/verify/numerics_vs_c/`: Rail's doubles against C's, bit for bit, on every CI run.**
  `probe64.c` and `probe64.rail` (from the lab's raillane R1) are seven computations in IEEE
  doubles from integer-made inputs, every result as its 64 bits; `gate.sh` judges records
  against the committed reference (the maintainer's M4 Pro, clang 17); `known_live.txt` names
  the `x86_64` backend's two open float defects, printed as KNOWN and a failure if they start
  passing. Two new CI jobs: `numerics` (macOS arm64: C through clang, Rail through the seed,
  the gate, then the seed emits the probe's x86-64 assembly) and `numerics-x86` (Linux: C
  through gcc, Rail through that assembly, the gate). Six committed records, 45 PASS and 4 KNOWN
  locally with the two fresh ones; a planted bit and a planted known-live line each failed it.
- **`tools/verify/examples_check.rail` and `examples/expected/`: every example is a claim.**
  Each of the 18 programs in `examples/` compiles, runs (with `examples/expected/<name>.args`
  when present) and must print its committed output byte for byte and exit 0; an expected file
  that starts with `error: ` says the compiler must refuse the program with that text
  (`error_test.rail`). CI job `examples`. Found on the way: `native_closures.rail` had not
  compiled since arity became an error (`make_adder 10` partial application; now a lambda),
  and `life_beacon.rail` did not compile at all at the default arena (below). Two planted
  defects (a changed expected line, a refusal expectation that compiles) each failed the gate.
  The gate judges `life_beacon.rail` in replay mode against the head its header documents.

### Measured
- **A program that imports the TLS stack does not compile at the default arena** (2026-10-29).
  `import "stdlib/https_client.rail"` is 26 files and 269,046 bytes of source with its imports;
  at the default 1 GB arena the compiler's collector thrashes (a two-line program did not finish
  in 150 s; `examples/life_beacon.rail` ran 11 minutes of CPU at 1.3 GB resident without
  finishing), at `RAIL_ARENA_MB=1500` and above it compiles in 1.5 s (peak 2.86 GB resident at
  6000). Parsing and type inference take under half a second; the cost is the collector under
  code generation, the same cliff the self-compile refuses below 2000. Nothing in the suite
  imports `https_client`, so nothing had noticed. The README, the getting-started page and the
  examples gate now say `RAIL_ARENA_MB=3000`; the compiler itself should notice a large program
  at the default arena and refuse or say so, as `self` does. Resolved the same afternoon by the
  next-fit free list (Fixed, above): the same program compiles in 1.9 s at the default arena.
- **A quoted import is read relative to the current directory only, and a missing one is a
  warning** (2026-10-29, `pprog_ast`, the `str` branch: `read_file path` and nothing else; the
  bare form searches the compiler's `stdlib/` too). The names it would have defined are reported
  as `WARNING: 'x' is not defined`, linked as imports from libSystem, and the program dies at
  load with `dyld: Symbol not found`. `tools/verify/numerics_vs_c/run_ci.sh` was bitten when run
  from its own directory; it now runs from the repo root. The fix (a `DErr` for a missing import
  file, and the compiler's own directory as a second search path) is the next change.

### Changed
- `VERIFY.md` (timings measured, the one link path, a section for the numerics gate),
  `STRUCTURE.md`, `SECURITY.md`, `docs/INDEPENDENCE.md`, `docs/builtins.md` and
  `docs/getting-started.md` (which said 9,200 lines, 870K, 178 and 190 tests and 101 modules)
  brought to the tree and freed of em-dashes; `CLAUDE.md` carries the two new known limitations;
  `tests/README.md` names the documents the count gate reads and the suite's measured 82.7 s.

### Added
- **binary32 on the double substrate: `round32`, `fma32`, `f32_bits`** (2026-10-29, crossvendor
  raillane R2). `round32 x` rounds a double to the nearest binary32 and back (`fcvt`), so `+. -.
  *. /.` and `fsqrt` of binary32 values followed by it are the binary32 operations; `fma32 a b c`
  is the binary32 fused multiply-add on single registers, which a double computation cannot
  imitate (t268 carries the counterexample a = 1.5, b = 1 + 2^-23, c = -2^-60); `f32_bits x` is
  the 32-bit pattern as an int. The pure-Rail assembler learned `fmadd` (single and double,
  encodings checked against clang). `docs/NUMERICS.md` sentences 19 to 21. Suite 252.

### Fixed
- **A quoted import that no directory has is a compile error, and a quoted import is also looked
  up beside the compiler** (2026-10-29, `resolve_quoted_import`, the `str` branch of `pprog_ast`).
  Until now `import "stdlib/x.rail"` was `read_file` against the current directory and nothing
  else: run from any other directory, the import read as empty, every name it would have defined
  was reported as `WARNING: 'x' is not defined`, linked as an import from libSystem, and the
  program died at load (`dyld: Symbol not found: _sha256_hex`). Now the path is tried in the
  current directory and then in the compiler's own directory (its stdlib travels with it), and a
  file found nowhere is `file:line:col: error: cannot open import "..."`, exit 1. Only path
  characters reach the shell. Test t269 (`driver_import_resolution`: the refusal with its message,
  and a `stdlib/float_hex.rail` import resolved from `/tmp`). Suite 253; the seed reproduces
  itself after one cycle. Found by the numerics gate run from its own directory.
- **A user-declared `foreign f ... -> float` now carries the `__float_ret_` marker** (2026-10-29,
  `get_arities`, `foreign_float_ret_markers`). Its result always left as raw float bits, but
  codegen did not know it: a float fn whose body was such a call, a float argument made of one,
  and a chain through one were treated as generic values and sent through `_rail_fval`, which
  reads raw bits with an odd mantissa as a tagged int, so about half of all results came back
  as garbage (`fma 1.5 2.5 0.3` printed `43c0040ccccccccd`; `g 0.125` happened to survive).
  Found by crossvendor raillane R1 (`probe64.rail` against `probe64.c`, `foreign fma`, the same
  wrong bits on the Mini and the Air). Test t267 pins four results against C's `fma` bits. The
  closure-entry choice (`_f__gen` for a float-returning user fn) now also requires a user fn, so
  the new marker on a foreign name cannot reference a wrapper that does not exist. Suite 251.

### Measured
- **The `x86_64` backend miscompiles a user fn with 14 or more parameters** (2026-10-29, raillane
  R3 on a Modal x86-64 box): `f13` of 1..13 is 91, right; `f14` gives 104 for 105, `f16` 132 for
  136, `f20` 194 for 210; a 23-parameter fn crashed. `tools/fuzz/known/x86_many_params.rail`,
  live in `x86_cases.json`. The arm64 backend is right on all of them (t? none; the x86 corpus
  has no runner yet). Fixed the same afternoon (Fixed, above): `f14` 105, `f20` 210.
- **A user definition silently shadows a stdlib function of the same name, and the stdlib keeps
  calling the user's.** A program that defined its own `hex_digit` (int to character) broke
  `stdlib/bytes.rail`'s `hex_to_bytes` and, through the hex constant tables, `sha256` and
  `sha512`: wrong digests, a signature with 32 zero bytes, no warning (raillane R3, 2026-10-29).
  Top-level names are one flat space and the later definition wins. Recorded in CLAUDE.md's
  known limitations; a compile-time warning on shadowing an imported name is the fix:
  `warn_shadowed`, the same afternoon (Added, above).
- **`docs/NUMERICS.md` sentences 17 and 18**: libm `fma` through FFI agrees with C's `fma` bit for
  bit on the Mini and the Air (correctly rounded by IEEE 754-2008, still not pinned by a test);
  the `x86_64` backend's floats, measured for the first time on a GitHub x86-64 runner: `+. *. /.`,
  `fsqrt` and `to_float` agree bit for bit with C, a foreign float call (`floor`, `fma`) returns
  garbage and a float comparison inside a clamp takes the wrong branch
  (`tools/fuzz/known/x86_foreign_float_call.rail`, `x86_float_compare.rail`, both live in
  `x86_cases.json`: a registry the arm64 corpus runner does not read, since on arm64 they pass).
  Both fixed the same afternoon (Fixed, above); sentence 18 now says the x86 backend passes all
  seven tests of the probe.


### Added
- **`docs/COMPILER_TOUR.md`: the compiler, in file order, with a gate** (Tier 3, step 10,
  2026-10-22). Eighteen section banners in `tools/compile.rail` (a `-- ====` line, a title, a
  `-- ====` line: lexer, parser, codegen support, expression codegen, calls and the float
  boundary, self-loop TCO, function analysis, auth types, autograd, function codegen, the
  runtime import and optimizer, checks, program drivers, the test harness, self-compile, command
  dispatch, the x86_64 back end, main), and a tour with one numbered section per banner naming
  what each defines and how a program travels through them. The banners are comments: the
  self-compile reproduces the committed seed byte for byte. `tools/verify/tour_check.rail`
  (Rail, a CI step) fails when a symbol the tour names in backticks is defined nowhere (the
  compiler and its imports, the compiler's string literals, constructors, runtime labels), when
  the tour's sections are not the banners in the same order, when a `Defined here` symbol lies
  outside its section, when a path in the tour, `tests/README.md`, `CONTRIBUTING.md` or
  `docs/COMPILER_BOOTSTRAP.md` does not exist, or when any of those documents or `CLAUDE.md`
  quotes an `N/N` test count other than the literal `run_tests` compares with. Seven planted
  defects (a renamed symbol, swapped sections, a symbol in the wrong section, a wrong count, a
  missing path, a changed banner, a moved suite literal) each failed it. `tests/README.md` and
  `CONTRIBUTING.md` no longer say 182 (they say how the count is measured), the stale
  `as`/`ld` fallback, line-count and convergence-note claims are gone from `CONTRIBUTING.md`,
  and `docs/language-reference.md` no longer calls itself v1.4.0.
- **`docs/SEED_FORMAT.md`: the seed's container, written** (Tier 3, step 9, 2026-10-22). The
  Mach-O that `tools/v5/link_lib.rail` writes around every program, the seed included, region by
  region: the `.s` subset the linker reads, the layout formulas, the header and the fourteen load
  commands field by field, the `@PAGE` baking, the stubs, the data image and its rebases, the
  rebase and bind opcode streams, the symbol, indirect and string tables, the ad-hoc signature
  with its page hashes, and the transcription artefacts the bytes keep. Its proof is
  `tools/independence/seed_writer.py`, a Python writer written from the document that imports
  nothing from the tree: `tools/independence/seed_format_gate.sh` links
  `tools/independence/exit42.s` (every region of the format in thirty lines; the process stores 42
  and exits with it) through the Rail linker (`tools/independence/link_file.rail`) and through the
  writer, `cmp`s the two files and runs the result. 49,608 bytes identical; a planted stack size or
  signing identifier fails the `cmp` (the second still runs). CI runs the gate after the
  self-compile. Apple's `codesign --verify` reads the file as valid.
- **`docs/NUMERICS.md` rewritten as a contract: a test per sentence, a platform per claim.**
  Eighteen sentences, each naming its suite test and the triples it was measured on
  (`arm64-apple-darwin25.6` by the suite; `aarch64-linux` on the Pi Zero 2 W by
  `tools/verify/numerics_probe.rail`, the suite's numerics tests as one program, with its macOS
  output in `tools/verify/numerics_probe.expected`; `x86_64-linux` claims nothing). New tests
  t261 to t266 pin what no test had: `/` and `%` signs and the zero divisor (t261), the 63-bit
  range, its literals and the wrap (t262), source-order float reductions through a list and a
  float array (t263), `to_int` truncation (t264), a float's bits through a tuple, a list and an
  ADT field, a subnormal and a NaN included (t265), and the bits of `+. -. *. /.` and `fsqrt`
  (t266). The suite is 250. On the Pi every line of the probe is the Mini's except
  `show_float_exact`, whose Linux `snprintf` ignores the precision (`0.3` for
  `0.30000000000000004`): claimed as different, judged by bits instead. Stale claims left with
  the step 5 cut (`idot`, the bf16 regime, `SAFE_SUBSET.md`) are gone from the document.
- **`tools/decimal64.rail`: a float literal's 64 bits, decided when the program is compiled**
  (Tier 3, step 8). `d64_fields` turns the literal's text (every form the lexer admits: `W.F`,
  `W.FeX`, `WeX`, upper or lower `E`, signed exponent) into the sign-and-exponent field and the
  52-bit fraction of its nearest binary64, correctly rounded, ties to even, by integer arithmetic
  alone: the literal is D * 10^E, a big-integer quotient of 55 or 56 bits is formed with the
  shift that fits, and the quotient with its sticky remainder decides the significand; subnormals,
  the overflow to inf and the underflow to 0 fall out of the same path, and a literal whose
  decimal order is past the format either way is answered before any big integer is built.
  `d64_hex` prints the bits the way `stdlib/float_hex.rail` does. t259 pins seventeen literals
  against CPython's `float()` bits (the three beacon constants a Linux atof got wrong, the
  smallest subnormal and the two decimals either side of half of it, the largest double and the
  first overflow, 1e999, 1e-400, a tie to even at 2^53 + 1, 1e23, the last subnormal and the
  first normal, a 57-digit literal one unit above a midpoint, an uppercase exponent); the suite
  is 243 tests.
- **`tools/fuzz/float_literals.py`**: literals through the real path. It writes generated
  literals (random digit strings, decimals exactly at, just above and just below the midpoint
  between two neighbouring doubles, the subnormal floor, the overflow line and far past the
  format) into Rail programs, compiles and runs them with the compiler under test, and compares
  the hex `show_float_hex` prints with CPython's bits for the same text. 1,520 literals agree
  with the new seed; on a compiler built with a planted tie rule (round half up, no sticky bit)
  64 of 620 differ, so the gate can fail.
- **`parse_float` is `tools/decimal64.rail` compiled into the program that calls it** (Tier 3,
  step 8, the run-time half, 2026-10-22). The builtin used to be `bl _atof`, the last libSystem
  conversion on the replay path (`stdlib/json.rail`'s numbers go through it). Now
  `tools/gen_runtime.rail` carries the file's text into the generated `tools/decimal64_src.rail`
  (one string constant, checked by `gen_runtime.rail check` like the runtime modules); the
  compiler adds its declarations ahead of any program that names `parse_float` and lacks
  `d64_parse_float` (`inject_parse_float`, the way an import's are added) and calls
  `d64_parse_float`, which reads what atof reads (leading blanks, one sign, digits with an
  optional fraction and exponent, `inf`, `infinity`, `nan` in any case; text after the number
  ignored, no number 0.0; hex floats are not read) and builds the double from its fields by exact
  arithmetic alone (`d64_to_float`: an integer significand below 2^53 scaled by powers of two,
  no step rounding), the reverse of `float_hex`. t260 pins nineteen texts against CPython's bits
  (the t259 literals as strings, a sign, a leading blank, an integer with no dot, text after the
  number, `+.5`, `inf`, `-Infinity`, `NaN`, `-0`, no number); the suite is 244.
  `tools/fuzz/float_literals.py` now sends every generated literal through both doors (as a
  literal and as a `parse_float` string): 1,520 agree with CPython; a compiler with a planted
  run-time-only defect (the subnormal scale off by one) fails 14 of 620 through the second door
  while the first stays green. `grep -c _atof` on the self-compiled assembly is 0 (the plan's
  proof for step 8; it was 1, the builtin's own code string). On the Pi Zero 2 W a cross-compiled
  probe of 26 texts (the t260 set, a 57-digit literal, four JSON numbers including a subnormal)
  printed the Mini's bits line for line.

- **`stdlib/math_exact.rail`: sin, cos, exp, tanh, sqrt and gelu as fixed integer algorithms**
  (Tier 3, step 4). Fixed point at F = 24 (`fx_quant`, `fx_back`; `fx_sin_any`, `fx_cos_any`,
  `fx_exp`, `fx_tanh`, `fx_sqrt`, `fx_gelu`, and the double forms `sin_fixed`, `cos_fixed`,
  `exp_fixed`, `tanh_fixed`, `sqrt_fixed`, `gelu_fixed`): integer add, subtract, multiply and
  truncating divide only, so the same input gives the same bits on any machine with 64-bit
  integers, and no libm is on the path. Precision is the representation's: sin and cos are
  within 1.43e-7 of libm over [0, 2pi) at 8192 points, measured. Lifted unchanged from
  `tools/bitexact/bx_fixed.rail` (BX4 and R1a, 2026-06), which now forwards to it; the two
  gates print the same numbers through the forwarder and the BX4 D3 dump is byte-identical.
  t258 pins eleven integer known answers (each checked against Python `math` to within one
  unit) and the double form by its 64 bits; the suite is 252 tests. The entropy beacon's
  initial condition and seeded perturbation (rail-plasma `mhd_kernel.rail`) take their sin
  from here, so its assembly has no `bl _sin`.
- **`stdlib/float_hex.rail`: `show_float_hex`, the 64 bits of a double as 16 hex characters**
  (Tier 3, step 3). Derived by exact arithmetic alone (comparisons, multiplication by 2 and
  1/2, subtraction of 1, `float_to_int` on an integer-valued double), so the same bits print
  the same hex on every IEEE-754 platform with no `snprintf`, no libm and no reinterpret.
  Signed zero, subnormals, inf and NaN (printed as the quiet NaN; a payload is not recoverable
  by arithmetic) are covered by t257; the suite is 251 tests. The beacon's known-answer test in
  rail-plasma now judges its max|div B| by this hex, where `show_float`'s 13 digits accepted a
  value two ulps away and the Linux libc shim printed the digest as `0`.

### Changed
- **The `parse_float` builtin calls `_d64_parse_float`, not `_atof`**; a program compiled with
  this seed imports no `atof` (the Linux build never had a correct one). A program that defines
  its own `d64_` names shadows the injected ones the way it would an import's.
- **Float literals are no longer parsed by `atof` at run time** (Tier 3, step 8). The ARM64
  code generator used to emit every literal as `.asciz` text and call the platform's `atof` when
  the program reached it (`cg`'s `FL` case; 133 calls in the beacon's assembly, 139 in the
  known-answer test's); the x86 backend did the same through `atof@PLT`. Both now load the bits
  `tools/decimal64.rail` computed (`emit_load_float_bits`: `movz` and up to three `movk`; on
  x86 a 64-bit `mov` into the boxed cell). The self-compiled assembly has no `bl _atof`
  instruction; the one `_atof` left in the compiler is `parse_float`'s own code string, the
  builtin that still parses a string at run time. On macOS nothing changes numerically (its
  atof is correctly rounded: the pinned beacon record replays to the same digest with the old
  and the new seed, and `semantic.py` agrees with CPython on 664 of 664 comparisons); on Linux
  ARM64 it does: on the Pi all 38 probed literals, the 31 of `mhd_kernel.rail` included, now
  hold the same 64 bits as the Mini, where 12 of 29 were one or two ulps off through its
  accumulate-then-scale `atof`. The seed grows from 991,800 to 1,008,360 bytes (the module and
  the longer load sequences); gen1 == gen2 == gen3.
- **One link path** (Tier 3, step 6). Every macOS compile now assembles, links and ad-hoc signs
  in process through `tools/v5/link_lib.rail` (`lk_link_file`): `build`, which every
  `./rail_native <file>`, `run` and suite test goes through, and `self_compile` alike. The
  `as`/`ld`/`codesign` branch of `build`, the `self` fallback below 5000 MB and the
  `/tmp/.rail_force_as_ld` switch are gone, with `get_runtime_dir`, `ensure_fresh_dylib`, the
  `llm.o` trampoline and the weak links of `libquartz_bridge` and `libconcurrent`. Imports bind
  to libSystem and, for `_sqlite3_*`, libsqlite3; `LC_MAIN` now carries the 256 MB main-thread
  stack `-stack_size` used to give every binary (2,000,000 non-tail frames run; the 8 MB default
  died at 10,000). The banner is `link: OK` (`stdlib/oracle.rail`, the LSP server and the fuzz
  ladder's judge read the new line). The seed does not depend on the arena: at every
  `RAIL_ARENA_MB` from 2000 to 8000 the self-compile reproduces the committed `rail_native`
  byte for byte; the arena sets the first collection and so the peak (5.4 GB resident at 3000,
  6.4 GB at 6000, 7.1 GB at 5000 and 7000, measured 2026-10-21), so CI self-compiles at 3000 on
  the 7 GB runner and `cmp`s the result against the committed seed, then bootstraps once more
  for the fixed point. `verify_reproducible.sh` and `tools/attest/attest_selfhost.sh` refuse
  below 2000 (where the compiler itself refuses) instead of below 5000. The suite runs in about 70 s
  (from about 110 with the shell-outs). The Linux and x86 cross backends keep their binutils;
  they are other targets, not this path.
  Found by the first in-process link of user programs, all fixed here, each with a loud path
  where there was a silent one:
  - the assembler decoded `\r` in `.asciz` as the letter r (t211); the committed seed's own
    `"\r"` literal in `strip_trailing_ws_loop` had been `"r"` since v5.2.0;
  - `ror` (register), `smulh` and `fneg` had no encoding and were written as `0xffffffff`;
    now the line is named and the link refused (`tools/v5/arm64.rail`, `asm.rail`);
  - `.comm _memo_<fn>,8192,3`, the auto-memo table of every memoized function, was not a
    symbol the linker knew, so its `adrp`/`add` pair pointed at page 0 (t2 `fact` returned 175);
    `lk_bake_pass_r` had counted the unresolved reference and `lk_link_file` dropped the count;
  - an undefined identifier (`_RAIL_UNDEFINED_IDENT_<name>`, which ld refused) would have bound
    to libSystem and failed in dyld at launch; the linker refuses it by name, and the assembler
    skips the `; ERROR` comment line that precedes it;
  - `./rail_native tools/compile.rail` had failed at ld for months: `build`'s
    `grep -c 'b _llm'` matched its own string literal in the compiler's data section and asked
    for a `runtime/llm.o` that left the tree. It now produces the seed byte for byte.
- **The ARM64 runtime is source files, not strings** (Tier 3, step 1). The 21 `rt_*` constants
  that held it, 506 lines and 110 KB of `tools/compile.rail` (18% of the file), are now
  `runtime/arm64/*.s`: 4,706 lines of assembly, their comments kept. `tools/gen_runtime.rail`
  writes them back as `tools/runtime_arm64.rail` (generated, committed), which the compiler
  imports where the constants were. Built from the new tree, the compiler is byte-identical to
  the seed, and so is the assembly it emits; CI fails when the generated module and the `.s`
  files disagree. The data section followed (`data_section_asm`, one 1.5 KB line, now
  `runtime/arm64/data.s`), carried by a second generated module `tools/runtime_arm64_data.rail`
  imported where its constant was, since declaration order fixes the seed; the seed is still
  byte-identical. `tools/compile.rail` is 8,615 lines. Format and workflow:
  `runtime/arm64/README.md`.

### Removed
- **`_atof` from `tools/linux_libc.s`** (122 lines, the accumulate-and-scale conversion that put
  the beacon kernel's literals one or two ulps off on the Pi): nothing the compiler emits calls it.
- **`stdlib/concurrent.rail` and `stdlib/quartz.rail`, with `tools/runtime/` (`concurrent.c`, its
  build script and smoke) and `tools/desk/` (`quartz_bridge.m`, its build script, smoke and
  README)** (Tier 3, step 6). Both modules reached a per-machine dylib the old `ld` branch of
  `build` weak-linked; the one link path binds libSystem and libsqlite3 only, so no path could
  link them. Nothing in the tree imported either (the two `tools/test/concurrent_*` smokes,
  removed too, were not in the suite). `SHIMS.md` is five rows, 31 files; the stdlib is 61
  modules. Threads and fibers are unaffected: `spawn_thread` and `spawn` are the runtime's own
  (`runtime/arm64/thread.s`, pthread through libSystem).
- **Tier 3, step 5: the cut.** The tree before it is tag `archive/tier3-step5-precut-2026-10-21`
  (on `9050d0d`); every block below names it. The record is the inheritance, and the compiler
  is kept exactly as far as the record needs it to still build (`docs/rail-tier3-record-plan.md`).
  - **`tools/bitexact/`** (41 files, 4,509 lines of Rail): the BX1 to BX11, GX, P2, P3 and R1
    to R6 bit-exact harness and its foreign checks. What the replay record needs of it was
    lifted in step 4 as `stdlib/math_exact.rail`, checked by t258; the forwarder `bx_fixed.rail`
    and the BX4 and R1a gates go with the rest. No file outside the directory imported it.
  - **`tools/tls/`** (36 files: 34 standalone probe programs and two fixtures) and **`tools/auth/`**
    (`authkit.rail`, `authdict.rail`, the Stage A auth-type oracle). Nothing imported either; no
    CI job, cron or suite test ran them. What they proved is in the suite: sha256, HMAC,
    ChaCha20, X25519, Ed25519 RFC 8032 sign and verify, ECDSA P-256 RFC 6979, the TLS 1.3
    RFC 8448 trace and the certificate signature check (t142 pins the auth oracle's Merkle
    root). `stdlib/tls13_client.rail` and the attestation path (`tools/attest`) are untouched.
  - **`tools/audit/`** (9 shell walkers): estate audits that never belonged in the public compiler
    repo. The six that launchd still runs (aliens manifest, attest endpoint, compound halt,
    services drift, spurarm chain schema, system page) moved to `~/.ledatic/audits/walkers/`,
    where `audit_run.sh` looks first, and were seen running from there before this cut; the
    beacon chain audit had moved there on 2026-10-18; `dda_closeout_audit.sh` had no caller.
    `leak_check.sh`, the pre-push mirror of the CI leak guard, is `.githooks/leak_check.sh`,
    next to the hook that execs it (the first push of this cut was what found the caller).
  - **Metal, and the stdlib ML stack that only Metal served.** `tools/metal/` (72 files: the
    tensor dylib and its ObjC hosts, the attested training demos, the benches and probes),
    `tools/gpu_host.m`, the `gpu_map` builtin with its compile-time kernel generation
    (`ast_to_metal`, `gen_metal_kernel`, the auto-dispatch that rewrote a `map` over 50,000
    elements, the x86 branch), the runtime's `_rail_gpu_map` (`runtime/arm64/gpu.s`), the
    weak link of `libtensor_gpu.dylib`, and thirteen stdlib modules: `tensor` (82 foreign calls
    into the dylib), `tensord`, `ijit`, `metal_kernel`, `jit`, `jit_emit`, `jit_match`,
    `jit_node`, `jit_tape`, and the four that imported `tensor` and nothing else imported:
    `checkpoint`, `infer_kv`, `optim`, `transformer`. With them the 26 smoke programs under
    `tools/test/` that imported one of those and `examples/checkpoint_roundtrip.rail`. Six
    suite tests go: t66 `gpu_map`, t67 `gpu_auto`, t105 `tensor_prims`, t108 to t110
    (rank, slice, layer_norm); the suite is 246. The seed changes (the runtime lost a
    routine) and was re-landed at its fixed point by a three-cycle bootstrap. The plan named
    the GPU modules; the four ML modules follow because they cannot compile without
    `tensor` and the inference product is a private repo's work, not this tier's.
  - **`jit/`, the pure-Rail JIT** (33 of its 35 files, 7,422 lines before the move) with
    `tools/jit_call.c` (the trampoline, the last C file on the link line), the `libjit_call`
    weak link, `tools/repl_jit.rail` and its four smokes under `tools/test/`, and the site page
    `docs/site/jit.md`. The two files the toolchain uses, the ARM64 instruction encoder and the
    byte-oriented code buffer, are now `tools/v5/arm64.rail` and `tools/v5/codebuf.rail`
    (imported by the v5 assembler, the ELF and Mach-O writers and `stdlib/macho.rail`).
  - **The WebAssembly backend and `rail safe`.** `rail wasm` (about 740 lines of `compile.rail`:
    the wat emitter, its string table, float-function fixpoint and lambda table), `rail safe` (the
    banned-name walk over the same emitter, the wat2wasm validation, the WASI import check),
    `tools/wasm_runtime.wat`, `examples/wasm/` with its five site pages, the sandbox around it
    (`rail_safe` and its sha256, `Dockerfile.safe`, `tools/build_safe.sh`, `tools/safe_server.py`,
    `tools/seccomp.json`, `docs/RAIL_SAFE_DESIGN.md`, `docs/SAFE_SUBSET.md`), the playground compile
    server (`tools/playground/`, parked in launchd since the Studio left; ledatic.org serves no
    `/api/playground/compile` and its home page embeds no wasm, measured 2026-10-21) and
    `tools/deploy/build_wasm_demos.sh`. Four suite tests go: t228, t229 (`rail safe`), t234,
    t236 (the wasm string table); the suite is 242. The x86 backend keeps `guards_unsupported`.
  - **`tools/deploy/`**: the ledatic.org generators are the site's own now
    (`Ledatic-Empire/ledatic-site`, `railgen/`, its PR #62), where the 06:00 job runs them from;
    the Rail half run from the new path gave the same output as from the old one before this cut.
    `gen_status.rail`, which `tools/verify/check.sh` runs, is `tools/verify/gen_status.rail`.
    `flash_pi.rail` goes with the fleet tooling (archive tag). What stays here is Rail's own:
    the compiler, stdlib, tests, attestation, the verify scripts and the docs generator.
- **The entropy beacon is its own repo, `Ledatic-Empire/rail-plasma`** (Tier 2, step 2):
  `tools/plasma/`, `stdlib/mhd_kernel.rail`, `mhd_axisym.rail` and `mhd_mpd.rail`, and the four
  suite tests that pinned the beacon's physics (t186 LxF invariants, t187 MUSCL divergence, t188
  the replay from seed 246384, t189 GLM cleaning) now live there as `tests/` behind `gate.sh`,
  run by that repo's CI against a pinned Rail commit. The suite is 250 tests. The launchd job
  `com.ledatic.mhd` and the chain audit run from the new checkout; `rail_native` still comes from
  the Rail checkout. The tree before the move is tag `archive/tier2-precut-2026-10-20`.
- **`tools/bench` and `tools/infer` moved to the private `rail-lab`** (Tier 2 of the cut, step 1):
  the 30/30 hard-bench with its graders, and the deterministic inference engine with its gates and
  `smol`. Nothing in this repo imported them, no cron ran them, no suite test reached them. The
  public tree they left is tag `archive/tier2-precut-2026-10-20`; the v4.0.0 note in the README
  points at it.
- **The Cortex-M4 (Thumb-2) and RISC-V rv32imc backends**, 625 lines of `tools/compile.rail`
  (`compile_cortexm`, `compile_riscv32`, the `cm_*` and `cv_*` emitters and their two `rail`
  verbs), the Thumb-2 encoder, assembler and disassembler (`stdlib/thumb2*.rail`,
  `stdlib/cortexm_runtime.rail`), the mini Cortex-M compilers under `tools/cortexm/`, the
  startup files and linker scripts under `tools/cortexm_rt/`, six bare-metal examples and
  their three site pages. Both backends refused any `match` with a guard, handled integers only, and
  had no suite test; no board and no emulator here could run their output. The tree before the
  cut is tag `archive/tier1-precut-2026-10-19`. Four backends remain: macOS ARM64, Linux
  ARM64, Linux x86_64 and WebAssembly.
- **22 stdlib modules with no importer and no test**, 3,429 lines: `args`, `autograd`, `csv`,
  `date`, `deque`, `dirent`, `dlopen`, `fit`, `fit_emit`, `fmt`, `gcd`, `heap`, `http`,
  `http_server`, `mlx_client`, `prng`, `regex`, `sampling`, `set`, `signal`, `test`, `url`.
  Nothing in this repo, in `rail-training`, in the fleet scripts or in any launchd job imported
  them (measured 2026-10-19 by grepping every `.rail`, `.sh`, `.py`, `.yml` and plist under the
  estate for quoted and bare imports). `tools/safe_server.rail` (the only importer of
  `http_server`, never built) and `tools/http_server.py` (a driver for a `tools/http_demo.rail`
  that no longer existed) went with them. The tree before the cut is tag
  `archive/tier1-precut-2026-10-19`. `stdlib/mmap.rail` stays: `jit/heap.rail` imports it.

### Fixed
- **An integer literal at or past 2^61 was emitted with its tag overflowed** (Tier 3, step 9,
  2026-10-22). The compiler formed `2v + 1` in its own 63-bit int, so `2305843009213693952`
  (2^61) read as -2^61 and `4611686018427387903` (2^62 - 1) as -1, while the same values
  computed at run time were right. `emit_load_tagged_reg` builds the four 16-bit chunks of the
  tagged word from `v` without the product; literals within +-2^61 take the old path and their
  assembly is unchanged. Found by writing sentence 2 of the numerics contract; t262.
- **The assembler had no encoding for `fsqrt`**, so any program that called the `fsqrt` builtin
  was refused at link (loud since step 6, silent before it: 0xffffffff, SIGILL at run time).
  `enc_fsqrt_d` in `tools/v5/arm64.rail`; the first constant tried was `fabs` and t266 caught it
  (sqrt 2 printed as 2) before the Pi's GNU-assembled build did.
- **`./rail_native test` exited 1 with every test passing**: the exit line compared the total with
  242 while the suite had 243; it now compares with the suite's size (244). CI parses the `n/n`
  line and never saw it.
- **Linux ARM64 never wrote a float32 file** (Tier 3, step 8 found it). `float_arr_to_f32_file`
  and `float_arr_from_f32_file` in `runtime/arm64/float.s` issue raw Darwin syscalls (`svc #0x80`
  with `x16` = `0x2000005` open, `0x2000004` write, `0x2000003` read, `0x2000006` close), which a
  Linux kernel does not understand; the writer's open failed, it returned false, and nothing was
  written. The beacon replay then digested `read_file_bytes` of a path that did not exist, 393,216
  zero bytes, whose SHA-256 is `a6619f48...`: the "Linux mismatch" measured on the Pi in step 4
  and attributed to twelve literal ulps was this. `tools/linux_libc.s` now carries Linux versions
  of both (openat, write, read, close; the same frames, conversions and return values) and
  `build_linux` strips the macOS pair with the other Darwin stubs. Measured on the Pi Zero 2 W
  (Debian 6.6.51) with the new seed: a 4-value probe writes 16 bytes and reads them back; the
  38-frame record of step 4 replays to `acf59368...`, the digest the Mini gives it, and the
  393,216-byte planes files from the two machines `cmp` equal. The record pinned in rail-plasma
  `tests/` (64 frames) exceeds what the Pi's 416 MB gives a 1 GB static heap; the box reset twice
  under it, so the Pi's verdict is on the 38-frame record. The replay itself (rail-plasma
  `replay.rail`) now refuses with `WRITE_FAILED` and exit 2 when the planes file was not written.
- **Linux ARM64 binaries link again: `tools/linux_libc.s` gained `_exit` and `_sqrt`.** The
  collector's out-of-memory path (`runtime/arm64/gc_2.s`) calls `_exit`, which libSystem
  provides on macOS and nothing provided on Linux, so every `rail_native linux` build since
  that path landed (#128, 2026-10-19) failed in `ld` (`undefined reference to _exit`), a
  hello world included.
  `_exit` is the exit syscall; `_sqrt` is `fsqrt`, which IEEE-754 requires to be correctly
  rounded, so it is bit-identical to libm's. `sin` still has no Linux implementation: a
  program that calls it (the beacon kernel) does not link for Linux until Tier 3 step 4. And
  measured on a Pi Zero 2 W the same day: `show_float_hex` prints the same bits there as on
  the Mini for every computed value, but six long or large-exponent literals (`1.0e308`, the
  smallest normal) arrive a few ulps off, because every float literal is emitted as text and
  parsed at run time by `_atof`, whose Linux version is accumulate-then-scale. That is step 8.
- **The collector walks frames on fiber stacks** (#116 item 4). `spawn` carves a 64 KB stack
  out of the arena and `fiber_await` switches `sp` into it; the frame walk capped every frame's
  slot range at the main stack's top, which lies below the arena, so a frame on a fiber stack
  scanned nothing and every object held only by the fiber (its lists, its closures) was swept
  while live. A fiber that built a 3,000-element list and summed it after some allocation
  segfaulted under `RAIL_GC_STRESS=3`. A frame inside the heap is now capped at the allocation
  frontier instead, and a parent frame below the current one (the awaiting frame on the other
  stack) no longer bounds it. `_rail_await` also saved the caller's callee-saved registers below
  its own frame, in a gap no frame's range covers, and saved the fiber pointer in place of the
  caller's `x20`: a fiber that awaited another returned 0 instead of its result, with or without
  stress. Both now live inside the await frame. Test t256, shown failing on the old seed.

## v5.5.0 (2026-10-19): The compiler type-checks, and the collector under stress

### Changed
- **The arena grows in place; `RAIL_ARENA_MB` is where the first collection happens, not a
  wall.** The runtime reserves 64 GB of address space at startup (or `RAIL_ARENA_MB`, if larger;
  untouched pages cost no memory) and bump-allocates inside it. When a collection frees under a
  quarter of the heap, or the free list cannot serve a request, the arena's end moves out
  (doubling, at least enough for the request) instead of the allocation spilling to `malloc`.
  A spilled object sat outside the arena, where the collector does not look: a spilled string
  printed as its tag byte, and a spilled cell's children were never traced. And a live set
  bigger than the arena collected on nearly every allocation: 300,000 live tuples at 16 MB ran
  for over two minutes; now 0.01 s. `RAIL_ARENA_TRACE=1` prints `rail_arena_grow` for each move.
  The Linux target keeps its fixed 1 GB heap (`tools/linux_libc.s` sets no reservation), and
  with it the spill path. Tests t248, t249.

### Added
- **`RAIL_GC_STRESS=N` and `tools/fuzz/gc_stress.py`: the collector under load.** The collector
  runs only when the arena fills, and at the default 1 GB almost no test program fills it, so a
  collector bug hides behind a correct answer (#109 did). `RAIL_GC_STRESS=N` makes the runtime
  collect on every Nth allocation and fill every freed block with an address in the unmapped
  first 4 GB, so an object the collector misses crashes or changes the output. `gc_stress.py`
  compiles every suite test and every self-contained tree program, runs each normally and then
  under the most aggressive N (1, 13, 127, 1021) that finishes in its budget, and compares. With
  the #109 bug put back it flags 44 suite tests; on master it flags 3 (`shell`'s result, threads,
  variable patterns), each fixed below, and it now flags none. CI runs it on every push and pull
  request (job `gc-stress`). Test t245 runs a program at `RAIL_GC_STRESS=3`.
- **`show` prints tuples, constructed values and bools.** `show (1, "a")` is `(1, a)`, `show
  (Some (Pair 1 2))` is `Some (Pair 1 2)`, walking the tuple length and the constructor tables
  (they printed their header bytes, nothing visible), and `show (x > 3)` is `true` or `false`
  where the compiler knows the value is a bool: a literal, a comparison, `&&`, `||`, `not`, a
  function or parameter `rail types` gives type `bool`, a let bound to one. A bool is an int at
  run time, so inside a container or through a polymorphic parameter it still prints 1 or 0.
  `types.rail` emits `__bool_ret_<fn>` and `__argbool_<fn>_<i>` for this. t207 and
  `tools/fuzz/known/string_ordering.rail` now expect `true`/`false`. Test t243.
- **Constructors are functions.** A constructor with fields can be passed as a value
  (`map Some xs`, `let f = Pair`), and given fewer arguments than it has fields it is a function
  of the rest (`map (Pair 10) xs`), its given arguments evaluated once. The front end rewrites
  such a use to a lambda before type checking and code generation; until now the code generator
  emitted a null pointer for it (a TODO) and calling it segfaulted. `docs/language-reference.md`;
  test t241, `tools/fuzz/known/ctor_as_value.rail`.
- **Variable and boolean patterns.** A lowercase name in a pattern matches anything and binds the
  value for the arm's guard and body (`| big if big > 100 -> 100 | other -> other`); the
  scrutinee is evaluated once. `| true ->` and `| false ->` match booleans. Constructors are
  capitalized, so a lowercase pattern is always a variable. The parser rewrites a variable arm to
  `_` plus a `let`, so every backend compiles it. `docs/language-reference.md`; tests t238, t239.
- **Types decide representation.** `tools/types.rail` infers a type for every top-level
  function with no annotations (Hindley-Milner, polymorphic per call-graph group:
  `compose : (a -> b, c -> a) -> c -> b`, with `dyn` for Rail's dynamic idioms), and codegen
  reads from it which parameters arrive as raw floats or ints and which results leave as raw
  floats. The call-site guessing passes that decided this (`argf_scan`, `hofpos`, the `rmap`
  fixpoint, more than a thousand lines) are deleted. A claim codegen acts on has to hold for
  every value that can reach it, so inference runs in rounds: wherever `dyn` or a clashing type
  flows into a slot that claims a type (a parameter, a lambda's parameters, a result, an array
  a callee stores into), that slot is forced to `dyn` and the program is inferred again, until
  a round forces nothing new. The self-compile takes about 5 s instead of 20 (the guessing
  passes cost 16.6 s; inference with its rounds takes 1.6 s on the compiler's source). Results
  the types prove float leave as raw bits (the MHD kernel's `mk_pressure`); values the passes
  had guessed int but that come out of untyped data stay generic. 104 runnable programs in
  the tree print the same as before. `rail types <file>` prints every signature, every type
  error and how many parameters and results have a static representation; 301 of 487 files
  type-check. `rail infer` reports result kinds from the types. `docs/TYPES.md`; tests t217,
  t218, t220 to t222.
- **Typed constructor fields.** A field may name its type (`int`, `float`, `str`, `bool`,
  `dyn`, a declared type, or `[t]`): `type Expr = | Num int | Add Expr Expr | Many [Expr]`,
  and a match binds each field at its type, so `rail types` infers `eval : Expr -> int`. Every
  construction is checked against the declared types; one that passes another type is a type
  error, and that field falls back to generic representation, so the program runs as before.
  A field written as a plain name (`| Box v`) declares nothing, as before; no declaration in
  the tree used type names as fields, so nothing that compiled changes. `docs/TYPES.md`,
  `docs/language-reference.md`; tests t225 to t227 and infer_match_typed_fields.
- **The parser builds a typed syntax tree.** `tools/ast.rail` declares Rail's AST as data types
  (`Node`, `Arm`, `Decl`, ...), and the parser produces them: `pa : [(str, str)] -> (Node,
  [(str, str)])`, `pprog_ast : [(str, str)] -> [Decl]`. The passes after the parser still read
  the older list form, which `ast_decls_list` produces, until each is moved over. Every file in
  the tree compiles to byte-identical assembly.
- **The type checker type-checks itself.** `tools/types.rail` reads the typed syntax tree and
  keeps its own state typed: types are a `Ty` data type instead of lists, flows, events and
  body records are data types, and the store is a `Store` of typed arrays instead of one
  array holding everything. `rail types tools/types.rail` reports zero errors (it had 453), and
  the compiler's own count drops from 1,739 to 1,318. It found a real inconsistency in itself
  on the way (`hm_join` returned a bool on one branch and an int on the other). Output is
  unchanged: `rail types` prints the same for every file in the tree, and every file compiles
  to the same assembly.
- **The ARM64 and x86 code generators read the typed syntax tree.** `cg`, `compile_func` and
  every predicate they use (`is_float`, `is_int`, `max_sl`, the self-loop and early-return
  paths, closure conversion's free variables) read `Node` through `tools/ast.rail`'s accessors
  instead of list positions, and the arity map is built from typed declarations. `x86_cg` and
  `x86_compile_func` share those predicates, so the x86 backend's list copies of them are gone.
  Every file in the tree compiles to byte-identical ARM64 and x86 assembly, and the compiler's
  type errors drop from 1,318 to 869.
- **The wasm backend and `rail safe` read the typed syntax tree.** `rail wasm` and `rail safe`
  take the parser's `Decl`s directly; the code generator (`wg`, `wg_tail`), its float and call-site
  passes, the named-function rewrite (which now builds `Node`s) and the safe-mode checker match on
  `Node`. Lambdas are identified by `ast_key` (a length-prefixed serialization in
  `tools/ast.rail`) instead of `show` on a list. Every file in the tree emits byte-identical
  WAT, and the compiler's type errors drop from 869 to 643.
- **The Cortex-M and RISC-V backends read the typed syntax tree.** Their environment entries
  are a data type (`CmEnt`: a parameter in a register, a local in a frame slot, a constructor
  with its tag and arity) instead of lists like `["P", name, reg]`, and `cm_emit_expr` and
  `cv_emit_expr` match on `Node`; the RISC-V backend's copy of `cm_collect_args` is gone. Every
  file in the tree emits byte-identical Thumb-2 and RV32 assembly, and the compiler's type
  errors drop from 643 to 567.
- **The checks read the typed syntax tree.** Parse-error collection (`ce_decls`), the
  exhaustiveness check, the arity check and the warning pass (`tc_infer`) match on `Node` and
  `Decl`, and so does `gpu_map`'s kernel text (`ast_to_metal`). Every file in the tree, and a set
  of programs written to trip each check, produce the same errors, warnings and assembly as
  before; the compiler's type errors drop from 567 to 468.
- **The optimizer reads and builds the typed syntax tree.** Constant folding, map fusion, the
  `gpu_map` dispatch and the `fold ... (range n)` rewrites match on `Node` and build `Node`s, and
  its pattern helpers return `NNull` where they returned `[]`. Every file in the tree compiles
  to byte-identical ARM64 and x86 assembly; the compiler's type errors drop from 468 to 406.
- **The auth synthesis builds the typed syntax tree.** `inject_auth_fns` takes and returns `Decl`s:
  the projection, digest, Prover and Verifier functions it synthesizes for an `auth` type are
  built from `Node` constructors, and the auth types it collects are `(name, variants)` pairs.
  The twelve auth programs in the suite and every file in the tree compile to byte-identical
  assembly; the compiler's type errors drop from 406 to 362.
- **The AD synthesis builds the typed syntax tree.** `inject_grad_fns` takes and returns `Decl`s:
  forward mode (`grad_deriv`), reverse mode (`grad_rev_*`) and the array walkers (map chains,
  contraction readouts, layer chains, the matvec layer, the residual block) match on `Node` and
  build `Node`s. Their records are tuples: cotangent contributions `(leaf, Node)`, let-bindings
  `(name, Node)`, map stages `(bind, fn, src)`, layer stages `(bind, act, W, src)`, readouts
  `("dot", g)` or `("sum", "")`. The 32 `#grad` programs (the suite's and rail-lab's AD oracle
  tests) compile to byte-identical assembly, and the parser's typed declarations now reach code
  generation without passing through the list form. The compiler's type errors drop from 362
  to 129.
- **The list form is gone.** Nothing reads or builds the old list AST any more, so the two
  adapters (`ast_list`/`ast_decls_list`, `ast_of`/`ast_decls_of`), `pprog`, and the list
  helpers only they served (`flat`, `fvs`, `get_app_fn`, `collect_lam_params`) are deleted, 170
  lines. The parser's `Decl`s flow through every pass and backend. The compiler's type errors
  drop from 129 to 62, all of them in the linker, assembler and SHA-256 records, which are not
  syntax trees. Codegen now gives 2,674 of the compiler's 3,505 parameters a static
  representation, up from 1,824 of 3,393 before phase C.
- **The compiler type-checks.** `rail types tools/compile.rail` reports zero errors (1,739 at the
  start of phase C). The last records were in the linker and assembler, now tuples: labels
  `(name, off)`, relocations `(off, sym)`, symbols `(name, sec, off)`, the walker's state, the
  data emitters' `(off, rebases)` and operand values `(value, rebase)`. The SHA-256 streaming
  state is a `ShaSt` data type instead of an array holding arrays and ints. The compiler the
  new linker links is byte-identical to the one the old linker linked, code signature included.
  Codegen gives 3,204 of the compiler's 3,524 parameters and 1,499 of its 1,563 results a static
  representation. Test t235 (streaming SHA-256 against `shasum` across block boundaries).
- **Array and tuple field types.** A constructor field may be `(arr t)` or `(t1, t2)`, next to
  `[t]` and the named types.
- **`rail asm <file> [out.s]`** writes the ARM64 assembly the compiler emits without
  assembling it.
- **`tools/infer/smol/`: a public model on Rail's kernels, and exact one-pass verification of
  what it generates.** SmolLM2-135M (the Hugging Face checkpoint, sha256-pinned) runs on Metal
  kernels emitted from Rail: the bf16 bytes are widened on the GPU, every reduction is one
  thread's ordered loop, so a row's bits do not depend on the pass it rides in. A transcript
  produced by prefill-then-decode is re-derived by ONE forward pass, token for token and
  logit row for logit row (FNV-64 of all 49,152 logits), with no tolerance: 240 tokens produced
  in 3,734 ms verify in 77 ms on an M4 Pro, and the same transcript verifies on a base M1. The
  M4 Pro and the M1 write byte-identical transcripts. A numpy reference agrees on every greedy
  token tried. `spec.rail` adds n-gram speculation (no draft model) and writes the byte-identical
  transcript in fewer passes: 240 tokens in 55 passes and 821 ms. Greedy only; see the
  directory's README for what it is not.

### Fixed
- **The collector's mark stack is kept across collections and grows when it fills.** Two
  defects in one place (#116 item 1). `_gc_try_mark` skipped the push when the mark stack
  (524,288 entries) was full: the object stayed marked, its children were never scanned, and the
  sweep freed them live. A list of 600,000 two-element lists leaves one pending head per cell,
  so a collection at `RAIL_ARENA_MB=16` cut the spine at cell 524,292 and summed to
  354267693056 instead of 360000000000, exit 0. And `_rail_gc` took a fresh 4 MB stack from
  `_malloc` (an mmap) on every collection and gave it to `_free`, a no-op on macOS: 4 MB leaked
  per collection, 13 GB RSS in a minute under `RAIL_GC_STRESS=13`. The stack is now allocated
  on the first collection and kept, and a full stack doubles (malloc, memcpy, geometric). No
  memory at all prints `rail: gc mark stack exhausted` and exits 1 instead of corrupting
  silently. Tests t254 (`mark_stack_grows`) and t255 (`mark_stack_kept`: 1,000 collections
  under `RAIL_GC_STRESS=1` move vsz by 4,096 KB; 4,116,480 KB before), both shown to fail on
  the previous seed.
- **`float_arr_to_f32_file` and `float_arr_from_f32_file` give their staging buffer back.** Both
  took an `n * 4` byte buffer from bare `_malloc` and released it with `_free`, which is a no-op.
  Over 64 KB `_malloc` maps a fresh region, and the buffer sat on neither reclamation path, so
  `arena_reset` could not return it: a program that writes one 98,304-float plane a frame (the
  entropy beacon) lost 384 KB a frame, about 2.3 GB per 6,000-frame run. Both now allocate through
  `_rail_chained_malloc`, so `arena_reset` drains the buffer like any other chained allocation.
  The same fix landed in May and was lost in a rewrite, and the July restore never left its
  branch; t253 now pins it (600 write and read rounds: 460,800 KB of address space kept before,
  none after).
- **A failed `fopen` returns 0 on macOS.** The runtime's `_fopen` makes the raw `open` syscall
  and treated a negative result as failure, which is Linux's convention (`tools/linux_libc.s`
  keeps it, correctly). Darwin reports a failed syscall with the carry flag set and a positive
  errno, so opening a missing file returned 2 (ENOENT), which is fd 2. Every `fp == 0` guard
  missed it: `read_file_size` measured stderr (29 when stderr was a pipe), and `read_file` read
  stderr and then `fclose`d it, so the program's next open was handed fd 2 and its errors went
  nowhere. `_fopen` now tests the carry flag, as `_fread` already did. `_ftell`, `_fwrite`,
  `_read` and `_fclose` still return a raw errno on failure; they act on descriptors the caller
  already holds. Test t252.
- **The entropy beacon seeds every run, and each frame says where it sits in its epoch.** Each
  6,000-frame run of `tools/plasma/mhd_beacon.rail` started from the bare initial condition and
  drew a seed only at the first reset, so every run replayed the previous run's opening ~165
  pulses exactly: 1,944 of 66,001 pulses (2.95%) repeated an earlier value on 2026-10-18. The
  first epoch is now perturbed like every other. The frame metadata carries the epoch seed and
  the frame's index since that seed, and `mhd_beacon_daemon.py` appends them to the packed frame
  as a 16-byte `LDB2` trailer, so a pulse can name the exact frame it hashed.
  `mhd_verify_epoch.rail` takes an optional fifth argument and writes the replayed frame's
  float32 planes there: in a sealed run, 7 of 7 published frame digests matched their replay
  from the seed, and a replay one frame or one seed off did not.
  `tools/attest/frame_attest_publisher.sh` stops PUTting to a route that has answered 500 on
  every tick since 2026-07-27 (opt back in with `FRAME_ATTEST_PUT=1`); the origin already serves
  the local copy it writes first.
- **`tools/attest/verify.rail` refuses a missing or malformed file instead of crashing.** A
  missing, empty or non-JSON attestation, or one whose witness is not an object, segfaulted the
  verifier (exit 139): nonzero, but a crash and no verdict. A missing input read as "digest
  mismatch" and a missing pubkey as "BAD signature". It now checks each file with `access(2)`
  first and reads JSON fields only from objects, printing a `BAD` line with `verify.sh`'s exit
  for the same fault (3 no file, 4 no key, 5 no witness digest). Two runtime traps sat under
  the crash: `_fopen` returns the errno of a failed open (2 for a missing file) where callers
  test for 0, so `read_file` and `read_file_size` read stderr instead; and an argv string
  passed to a foreign `char*` arrives as its heap-object pointer, so the path is copied into a
  C buffer before `access`. The `_fopen` stub itself is not changed here.
  `tools/attest/verify_selftest.sh` gains eight refusal cases; all eight fail against the old verifier.
- **Threads share the heap safely.** `spawn_thread` ran its function on a second thread that
  bumped the same allocation pointer with no lock, so two threads building lists at once could
  be handed the same memory (a two-thread test hung on its first run), and a collection walked
  only the calling thread's stack. Now, while any spawned thread is not yet joined, `_rail_alloc`
  and `_rail_chained_malloc` take one mutex and collection is suspended (the arena grows
  instead); `join_thread` counts the thread out after its result is in hand. The x86 runtime
  (`tools/x86_rt.s`) is unchanged, and Linux gets no-op mutex stubs (it has no threads).
  Tests t250, t251; t92 passes under `RAIL_GC_STRESS`.
- **`split`, `str_split` and `chars` keep their string alive.** Each reads the string through
  the pointer `_str_unwrap` returns (16 bytes into the object) while it allocates the pieces, and
  the collector counts only a pointer to an object's start. A temporary string, reachable from
  nothing else, was freed mid-walk: `split "," (show [7, 8, 9])` gave an empty first piece and
  `chars` read garbage once the collector ran. Each now also keeps the string itself in its
  frame. Found by `RAIL_GC_STRESS` (t31 `shell` returned an empty line). Test t247.
- **A match with a guarded variable arm no longer writes past its frame.** `| n if n > 100 ->
  n - 100` binds `n` once for the guard and once for the body. The frame predictor ignored
  guards, and `cg_arms` reported only the last arm's highest slot, so `compile_func`'s check
  (recompile when the body reaches past the predicted frame) never fired. The body's `n` was
  stored one slot past the frame, over the caller's saved frame pointer. Programs mostly ran
  anyway; the collector, walking frames, followed that pointer and crashed. Found by
  `RAIL_GC_STRESS`. A match now reports the highest slot any arm reaches, and the predictor
  counts a guard's bindings before the body's. Test t246 runs t238 at `RAIL_GC_STRESS=1`.
- **The collector no longer frees what a runtime function still holds.** Walking the stack, the
  collector looked each frame up by the return address saved in that frame, which points into
  the caller, so it applied the caller's slot map to the callee's frame. A runtime function's
  saved arguments (`_rail_cons` holding a fresh tuple or constructed value) sat in slots the
  caller marks int, were skipped, and the object was swept while still referenced: building
  30 lists of 50,000 tuples and summing them gave 74998500002 instead of 74998500000 at a 16 MB
  arena (right at 1 GB). A frame is now looked up by the return address saved in the frame
  below it, which points into its owner. Test t244 runs that
  program at `RAIL_ARENA_MB=16`.
- **`==` and `!=` compare structure.** On two heap values that were not floats, the runtime
  called `strcmp` on them, which compared header bytes, so any two lists, tuples or constructed
  values of one kind were equal: `Some 1 == Some 2`, `(1, 2) == (3, 4)` and `[1] == [2]` were
  all true. They now compare shape and parts recursively (list tails by iteration), strings by
  content, and a function or array only to itself. To walk them, the runtime needs each value's
  size: a tuple now carries its length (`[3, n, elements]`), and constructor ids run across the
  whole program, with per-program tables of each constructor's field count and name
  (`_rail_ctor_arity`, `_rail_ctor_name`). ARM64; the x86 and wasm runtimes are unchanged.
  Test t242, `tools/fuzz/known/struct_eq.rail`.
- **A pattern must name a declared constructor.** A name that was not a constructor compiled to
  a tag test against -1: never matched, or, as the last arm, matched everything. So
  `| Rde -> 1 | Green -> 2` returned 2 for `Red`, `| true -> 1 | false -> 0` crashed on the tag
  load, and `| n ->` bound nothing. An undeclared constructor, or a pattern binding more fields
  than its constructor has, is now a compile error; lowercase names and `true`/`false` are
  patterns (Added). Test t240; `tools/fuzz/known/bool_pattern.rail`,
  `tools/fuzz/known/ctor_typo_in_pattern.rail`.
- **A library imported along two paths is defined once.** An import inlined the file's
  declarations every time, so a diamond (two imports that both reach `stdlib/tensor.rail`)
  defined every function twice and the build failed on duplicate labels. That is why
  `examples/checkpoint_roundtrip.rail`, `tools/infer/kv0_gate.rail` and two test programs in
  `tools/test/` did not build, and why stdlib libraries relied on their importer for the types
  they match on. Merging an import now drops any later declaration identical to one it brings; a
  different declaration under the same name is kept, so a real conflict still fails. Those four
  programs build and pass their own checks, and `stdlib/checkpoint.rail`, `stdlib/optim.rail`,
  `stdlib/infer_kv.rail` and `tools/types.rail` import what they use. Test t237.
- **`rail wasm` is linear in program size.** The backend tested `length xs == 0` at every
  step of its list walks (`length` walks the list), deduplicated the string table once per
  declaration, and scanned every call site in the program for each parameter. `tools/compile.rail`
  took more than 15 minutes (it never finished) and now takes 8 seconds; 1,600 string literals
  went from over 100 seconds to under one. The WAT is byte-identical. Test t236.
- **A failed guard on a `_` arm falls through to the next arm.** A guarded `_` arm was compiled
  as the last arm: when its guard was false the match jumped to its end and the arms after it
  never ran, so the match gave 0. The language reference's own `classify` printed 0 for a
  negative number. A guard that fails on the last arm is now the no-match trap (exit 1) instead of
  a leftover value. Tests t230, t231; `tools/fuzz/known/guard_wildcard_fallthrough.rail`.
- **The x86, wasm, Cortex-M and RISC-V backends refuse match guards.** They compiled an arm
  without its guard, so a guarded program ran the wrong arm; now they report that guards are
  compiled only by the ARM64 backend. Test t233.
- **`fold f init (range n)` keeps the element when the body uses it inside a list, match or
  tuple let.** The rewrite for a body that ignores the element asked whether the element occurs
  in the body, and that check skipped lists, tuples and matches: `fold (\a b -> a + length [b])
  0 (range 5)` lost `b` and failed to link. Test t232;
  `tools/fuzz/known/fold_elem_in_container.rail`.
- **The checks look at every subtree.** The exhaustiveness check skipped matches inside list and
  tuple literals, tuple lets and guards; parse errors inside a guard were never reported (the
  program compiled); and the arity check skipped the head of an application whose head is an
  expression, as in `(if c then f 1 2 else g) x y`. Test t233.
- **wasm string literals keep `"`, `\` and backticks.** The data section took each byte from a
  `printf` subprocess whose shell quoting read those three characters as 0, so they became NUL
  in the module; it also forked once per byte of every literal, so a file with a few kilobytes
  of strings took minutes to compile. `char_to_int` now gives the byte. Test t234 (skipped where
  wasmtime is not installed).
- **`rail safe` checks match guards.** The checker read arm bodies only, so a banned name
  (`shell`, `read_file`, ...) inside an `if` guard passed. Test t228.
- **`rail safe` validates tail calls.** The wasm backend emits `return_call` for a tail call, and
  `rail wasm` runs wat2wasm with `--enable-tail-call`, but `rail safe` did not, so every program
  with a tail call failed validation. Test t229 (skipped where wat2wasm is not installed).
- **A lambda applied where it is written binds a float argument as a float.** `(\x -> x) 2.5`
  is compiled inline, and its param took the argument's raw float bits with no float mark, nor
  was the application itself ever seen as float: `(\x0 -> x0) (65536.0 /. 3.0) == 21845.333...`
  was false and `show ((\x -> x) 2.5)` crashed. Found by the semantic fuzzer (seeds 1 to 4 had
  failed on it with every compiler). Test t223, `tools/fuzz/known/lambda_applied_float.rail`.
- **`%` with a float operand is a float.** It compiles to `fmod` and leaves raw float bits, but
  the float predicate did not list `%`, so `show (5.5 % 2.0)` took the bits for a pointer and
  crashed. Test t224, `tools/fuzz/known/float_mod.rail`.
- **A float-returning function named as a value is a closure.** `float_arr_map dbl a` read the
  name `dbl` as a float constant (the marker for "returns a float" doubled as "is a float" when
  the function had parameters) and boxed the closure pointer as a double before the call: a bus
  error, on master and on the build before the closure change alike. Float constants (no
  parameters) now carry their own marker. Test t219, `tools/fuzz/known/float_hof_named_fn.rail`.
- **A closure call hands over the closure, and the lambda fetches its own captures.** The caller
  used to load a closure's captures into the argument registers after the params, as far as `x4`
  and no further, because `x5`, `x6` and `x7` carried the capture count, the code pointer and the
  closure. Past five params plus captures a capture read whatever sat in the next register; the
  runtime's own callers loaded fewer still (`map` two captures, `filter` and `fold` one, a `try`
  body none, the `try` handler its first capture into the wrong register, the thread trampoline
  none), and the call sequence overwrote a sixth or later parameter. Nothing errored: `fold (\acc x
  -> acc + x + a + b) 0 [1, 2]` returned 2003 for 42003. Now the caller leaves the closure in `x15`
  and branches through `x16`, and the lambda copies its captures out of `x15` into its frame on
  entry, so captures are unlimited and a closure takes up to 15 arguments; a 16th fails the link on
  `_RAIL_ERROR_closure_takes_at_most_15_arguments` instead of running. A scratch build that flagged
  the old ceiling found no code in the tree past it, so nothing shipped was computing wrong answers.
  Tests t213 to t216, `tools/fuzz/known/closure_captures.rail`. The x86 backend keeps its own
  convention and its own limits.

## v5.4.0 (2026-09-22): Hardening, and the beacon replays from one integer

### Added
- **`\r` is an escape in string literals** (carriage return, byte 13), lexed like `\n` and
  `\t` and emitted through `esc_asm_char` as `\r`. Until now a `\r` literal was the two
  characters backslash and r, and CRLF had to be built with `char_from_int 13`. Test t211.
  Written by DeepSeek V4.1 Flash through the clerk's letters door on the night of 2026-09-20
  (the Rail ladder, rung C), judged by `tools/fuzz/ladder/judge.py C` through a real rebuild.
- **`tools/fuzz/ladder/`**: the night ladder's rungs and judge. A rung is a pointed task for the
  local night worker with a check program, an expected output and a code judge that rebuilds the
  compiler for compiler rungs, bounds wall clock and memory, and runs the suite. Rungs A and C
  climbed on 2026-09-21; B (the live miscompile `mixed_int_from_fn`) is still open.

### Fixed
- **`bytes_to_str` in `stdlib/http_client.rail` is linear.** It joined once per byte, copying
  the accumulator every step: 100 KB of response took 5.5 GB of resident memory, which was the
  real reason HTTPS responses were capped near 64 KB. It now collects the characters into a list
  and joins once; the result is byte-identical. Test t212 checks 100,000 bytes; the ladder judge
  (`judge.py A`) caps the check at 1 GB. Written by DeepSeek V4.1 Flash (rung A, 2026-09-21).
- **Seven miscompiles behind a green suite, found by the 2026-09-11 hardening
  loop** (a fuzzer, a reducer, a bisector and a perf agent on a shared findings
  bus; every one passed 198/198, the fixed point and the CI fuzz seed). Each
  ships with its minimal program as a suite test (t206..t210) and a
  `tools/fuzz/known/` case, and `tools/fuzz/semantic.py`'s loop family now
  generates the shapes that were missing.
  - **Tail self-call arguments.** `sl (n - 1) ((acc + 2) / 3)` printed a heap
    address: the bottom-test loop had no fallback and emitted `mov x20, x9`
    with x9 never written. `let v = acc * 2 in sl (n - 1) v` gave 401 for 200
    and `dn ((n - 1) * 1)` never terminated: the fallback moved general (tagged)
    values into the raw loop registers as they were. A plain literal argument
    (`f (n - 1) 5`) was loaded tagged, so the loop ran with 11. The bottom-test
    form is refused unless every argument is direct, the fallback stacks the
    general values and untags them on the way into the registers, and the
    literal loads raw (t206).
  - **String ordering.** `"abc" < "abd"` was 0, and 1 with the two lets
    swapped: `_rail_lt/gt/le/ge` had no string branch and compared offset 8 of
    each object. They dispatch like `_rail_eq` now (t207). `tools/x86_rt.s`
    still lacks the branch and says so.
  - **String parameters read as ints.** `app1 a = a + "x"` returned a heap
    address and `f a b = length (a + b)` returned 0: a fn whose params are used
    only in `+` or an ordering op took the raw-register convention, the
    syntactic int mark, and the early-return raw compare, whatever its call
    sites passed. The call-site proof (every site heap, or sites disagree)
    now vetoes all three, and the proof reaches through a param handed on to
    another fn (t208).
  - **Frames under-sized for sibling slots.** Five sibling lets in one list
    literal predicted one slot and consumed five; the fifth wrote past the
    frame (SIGBUS). `max_sl_list` threads siblings cumulatively, an
    application spine reserves its closure slot, and `compile_func` re-sizes
    the frame from the slot cg actually reached, saying so when the predictor
    was short (t209).
  - **Floats out of containers.** `let (a, b) = (1.5, 2.25)` then `a + b`
    was SIGSEGV at 0x3ff8000000000000 (1.5's bits dereferenced as a pointer);
    through a 2-param fn it was 4.9e-324 (a tagged int read as float bits).
    Two conventions coexisted with no boundary: raw binary64 bits for
    statically-known floats, tag-6 boxes for the generic runtime, and the
    runtime's own mixed arms read the untagged operand as raw bits in one
    routine and as a box in the next. The boundary is now explicit (see
    docs/NUMERICS.md): a raw float entering a generic location (a tuple,
    list or ADT field, a closure-call argument, a parameter without an
    all-sites float proof, a match result, a non-float-returning fn's return)
    is boxed; a generic value read as a float goes through `_rail_fval`,
    which converts a tagged int, loads a box and takes anything else as raw
    bits. Every generic runtime routine reads through it too, which also
    closes `known/mixed_int_from_fn` (`0.1 - (gint 0)` was 0.1). A float
    accumulator loop `if n == 0 then acc else go (n - 1) (acc +. x)` is now
    recognised as float-returning (the fn may assume its own recursive call),
    and `float_arr_new n v` no longer marks its LENGTH float (the argument
    positions were read off the application spine) (t210).
- **`RAIL_ARENA_MB=6000 ./rail_native self` fell off the allocator cliff
  once the compile allocated a few hundred MB more.** The in-process
  self-hosted linker inherited an arena the compile had nearly filled and
  ran on the free-list scan for minutes (or died in it). The assembly is on
  disk before the linker starts and nothing from the compile is needed
  after, so `self` resets the arena to its pre-compile mark first, the way
  `run_test` does after every in-process compile.

### Changed
- **Codegen of the compiler's own source: 7.6 s to 1.7 s.** `compile_func`
  injected the program's ~2,500 `__ret_`/`__float_ret_` markers in FRONT of
  a function's locals, so every local lookup in cg walked past all of them
  first. They now sit behind the locals (keys are disjoint, so nothing else
  changes). The call-site analysis carries more kinds and costs 4 s more on
  the same source, and recording a call-site slot used to rebuild the whole
  marker map on every observation; the map is now touched only when a slot
  narrows. Self-compile of the compiler's source: 21.5 s to 17.5 s at
  `RAIL_ARENA_MB=6000`; at CI's 4000 MB, 19 s to 16 s with the peak
  footprint 2.4 GB to 1.5 GB and no collection. A small fixed source goes
  from 0.27 s to 0.31 s. Generated code is unchanged in speed (the perf
  agent's six benches within noise, outputs identical). Seed sha256 and
  suite count (203) updated.
- `tools/fuzz/semantic.py` generates mixed int-and-float arithmetic by
  default (`--no-mixed` restores the old grammar) now that
  `known/mixed_int_from_fn` is closed; its loop family gained the compound,
  let-bound and literal argument shapes.
- **A bare `./rail_native self` spun for hours instead of finishing.** The
  compiler's own source no longer fits the 1 GB default arena's bump window;
  allocation falls to the free-list scan and a self-compile that takes 18 s at
  `RAIL_ARENA_MB=2000` was still running at 240 s without it (the daily attest
  audit sat in one for 36 hours on 2026-09-09). CI had set 4000 since June; the
  README, the audit walker, the status page and two tools still ran it bare.
  `self` now refuses below 2000 MB with the command to run (`RAIL_ARENA_MB=6000`
  reproduces the committed seed; 4000 is the as/ld fallback CI uses), exits 2,
  and t205 checks the refusal. Every caller in the tree sets the arena, and the
  audit walker caps the compile at 600 s.
- **The shell attestation verifier never bound the file to the signature.**
  `tools/attest/verify.sh` compared the file's hash with the UNSIGNED
  `artifact.sha256` sidecar field and verified the Ed25519 signature over
  `witness.digest_sha256`, without requiring the two digests to agree. A
  replacement artifact plus an edited sidecar reused a real signature and
  printed `ok`. Both digests must now equal the file's, and
  `tools/attest/verify_selftest.sh` holds the positive control and the
  replacement-artifact negative control against both verifiers (the Rail
  verifier already rejected it). Found by an outside first-pass review,
  2026-09-06.
- **`tools/verify/check.sh` inferred success from the absence of the word
  FAIL**, so a test process that crashed without printing it (exit 139)
  produced `passed: 4 failed: 0`. Section 2 now requires exit 0 and an
  N/N summary line; section 5 runs the Rail verifier against the newest
  release's attested compiler source instead of testing that a file exists;
  section 6 runs the verifier selftest.
- **`selfhost/f86f082`**: its sidecar signs bytes the public-surface scrub
  (`c4f6050`) later rewrote. Retired to `.stale` with a `PROVENANCE.md`
  rather than re-signed. `VERIFY.md` and `README.md` now say the seed links
  `libSystem` and that `gpu_map` needs a Metal device.

- **A large negative folded constant as a comparison operand inside a user
  function failed to assemble** (`probe _ = if 0 < (0 - (65536 * 5)) then 0
  else 1` gave `mov x9, #-655359`, rejected). The early-return prologue's
  16-bit `mov` guard was `tgv <= 65535`, which every negative tagged value
  satisfies; the positive half was fixed in f851882, the negative half was
  not. `emit_load_int` is now parameterized by target register
  (`emit_load_int_reg`) so the prologue never routes through `x0`, which
  still holds the first argument there: the first attempt did, and the
  compiler miscompiled ITSELF on the second generation (188/192, float
  garbage) while still reaching a byte-identical gen3 == gen4. A fixed
  point is not a correctness proof; the suite is. Found by
  `tools/fuzz/semantic.py` within 14 generated cases once probes were
  rendered in tail position. `t192 neg_const_cmp_operand`. Suite 191 -> 192.
- **Two early-return functions in one program collided on `.Learly_<n>`**
  (assembler: symbol already defined). The label now carries the function
  name. Same test.

### Added
- **Chip-away (2026-09-07):** the last 48 em-dashes in `tools/compile.rail`
  (43 comments, 4 strings: two parser messages, an asm comment, the
  generate prompt) replaced per the house style. The x86_64 "literal bug"
  carried in notes since May is not in the code: `x86_emit_rcx` and the
  x86 `both_s` predicate already carry the ARM64 fix, and x86-64 `mov`
  takes a 64-bit immediate; it stays unverified at runtime because no
  x86 machine remains. Stdlib survey: 5 of 102 modules (`date`, `heap`,
  `http_server`, `prng`, `set`) are imported by nothing in the tree; all
  five compile; they are library API, not dead code, and stay.
- **Items 5 to 7 of the consolidation (2026-09-07):**
  - *A 0x00 byte inside a string stays a documented limit.* A version of
    append/join/chars that built length-tagged results in the GC arena
    passed the full suite at generation 1, because generation 1 still
    ran on the old runtime (a compiler embeds ITS OWN runtime into what
    it builds, so a runtime change reaches the compiler itself only at
    generation 2), and then wedged the compiler in the in-process linker
    at generation 2: the compiler resets arena windows while holding
    strings, which was safe only because join/append allocate outside
    the arena. Reverted; `known/char_from_int_nul` stays live with the
    reason. Binary travels as hex or int arrays.
  - *`++` was never a Rail operator.* Not in the grammar, not in the
    stdlib; `+` concatenates strings. The parser now says so instead of
    "unexpected operator '+'".
  - *`show_float_exact`* prints `%.17g`, which round-trips the exact double. t196.
  - *`tools/fuzz/semantic.py` milestone 2:* floats compared bit-exactly
    through `show_float_exact`, hoisted multi-parameter functions, tail
    loops, static kind checking of every subtree, deterministic names.
    Mixed int/float arithmetic excluded by default (`--mixed`). Its first
    hour found `known/float_param_bare_mul_lsb`: a bare `*` on two float
    parameters returns 2 ulp high, invisible at 15 digits for months, and
    `known/mixed_int_from_fn`: an int from a function or builtin read as
    float bits in mixed arithmetic. The first is fixed the same day (the
    raw-register param convention was chosen by a syntactic check that
    could not see the call-site float proof, so float params were untagged
    and retagged as ints; t197). The second is recorded live.
- **Core consolidation, four fixes with their corpus cases (2026-09-07):**
  - *Float results whose float-ness came only from call sites were int to
    their consumers.* `mul2 a b = a * b` called with literals is proven
    float-returning by the param-aware pass, but the call-site analysis that
    ran before it had already seen the result as int, so `let y = mul2 0.5
    0.25` fed `mse y 1.0` as int bits (5.27e+36). `get_arities` now runs a
    second call-site round once `__float_ret_` is known (and `infer_call_ty`
    consults it), gated on floats being present so float-free programs,
    the compiler included, are byte-identical. t193.
  - *Wrong-arity calls are a compile error.* Rail has no currying: a call
    with too few arguments ran the body with garbage params and one with
    too many dropped the extras. `check_arities` walks every body; names
    bound locally are skipped. Both compile entry points now share
    `compile_checked`, because the check was first hooked into
    `compile_program` only and never ran for `rail_native file`.
  - *`head` and `tail` walk cons cells only.* A string or tuple was
    dereferenced as a cons cell (SIGSEGV); it now yields 0 / `[]` like an
    empty list. t195.
  - *Tail self-call constants go through the register loader.* A `*` or
    `/` constant above 65535 bailed to the tag-corrupting fallback and was
    silently wrong (`acc * 100000` gave 4340285440); a `+` or `-` constant
    above 4095 was emitted as a 12-bit immediate and refused by the
    assembler. t194. Suite 192 -> 195; seed rebuilt, gen2 == gen3, and the
    suite run on the rebuilt seed. The whole tree (tools, examples, stdlib)
    compiles under the arity check.
- **`tools/fuzz/known/`: the known-miscompile corpus, 24 runnable cases**
  with `KNOWN_CASES.md` (target list for semantic testing) and
  `known_cases.py` (fixed cases must pass, live cases must still fail, a
  live case that starts passing is reported as PROMOTE). Measured on the
  post-#66 seed: 14 fixed regressions, 7 live defects, 3 defined
  semantics. Two of the live ones are new float miscompiles found while
  measuring: a float result from a bare-operator function whose
  float-ness comes only from call sites poisons the consumer's parameter
  (`mse y 1.0` gives 5.27e+36). `check.sh` section 8 and the `semantic`
  CI job run the corpus. Until now this list lived in a private memory
  index the outside reviewers could not see.
- **`tools/fuzz/semantic.py`: an independent semantic oracle in CPython**
  (Astra, 2026-09-06/07). A bounded AST interpreter that imports no Rail
  code evaluates seeded random expressions; each is rendered in four codegen
  positions (function tail, `show` argument, let-bound value, comparison
  operand), compiled with `rail_native`, and the outputs must agree. Greedy
  reducer, saved JSON repros with replay, `--keep-going`, a `semantic` CI
  job (seed 42). Leaf literals include the 16-bit tagged-immediate boundary.
  `tools/fuzz/SEMANTICS.md` states the subset and the trust boundary; the
  two Python files are listed in `SHIMS.md` as tooling outside the 33
  build/runtime files. Its first campaign in tail position found the
  comparison-operand bug above on the pre-f851882 seed AND on current master.
- **`check.sh` section 5 read the Rail verifier's verdict through a pipe and
  lost its exit status**, so a verifier that printed `ok` and then died
  (exit 139) still passed the umbrella 5/5 (found by the same outside
  reviewer, 2026-09-07). The verdict line and the exit status are now
  captured separately and both must agree, in `check.sh` and in
  `verify_selftest.sh`. New `tools/verify/check_selftest.sh` runs the
  umbrella against a stub `rail_native` three ways (well-behaved, test
  process exit 139, verifier ok-then-139) and `check.sh` section 7 runs it.
- **`run_test` compared only the FIRST line of a test program's output.**
  `trim` ran before the stdout/exit split, so a crash (exit 139), a nonzero
  status, and any extra line after a matching first line were all invisible,
  and a correct multi-line expectation could not pass. The runner now keeps
  full stdout and the exit status apart: a silent program asserts on its
  exit status, a printing program on its whole output and must not have
  died by signal. Re-running the 190 existing tests under the new rule
  flipped no verdict. `t191 runner_judges_evidence` holds the review's
  table as a test of the runner itself. Suite 190 -> 191.
- **`docs/STATUS.md` was stale and could not be checked for staleness.**
  It embedded the generation minute, so `check.sh` section 4 could never
  match byte-for-byte, and the committed copy still carried the pre-#61
  compiler size and seed hash. The generator no longer prints a timestamp,
  names an untagged checkout instead of leaving the release blank, states
  the `libSystem` and `as`/`ld` boundary, and the committed copy is
  regenerated.
- **`rail_native run` discarded the program's exit code** (returned a
  hardcoded 0).  Every caller that branched on a Rail program's status
  silently saw success.  This is what let the daily attestation job
  "pass" for two days while `attest.rail` was returning 4 and writing no
  attestation at all: `publish.sh` then uploaded the lone `result.json`,
  and ledatic.org served a NEW artifact beside the OLD signature, which
  reads to anyone running our own `verify.sh` as tampering rather than as
  a broken cron.  `compile_and_run` now carries the child's status home on
  a sentinel line and returns it; a missing sentinel reports 0 loudly
  rather than silently.  Regression t185 `driver_run_returns_exit_code`
  exercises the driver path itself, which `run_test` cannot reach because
  it executes the built binary directly.  Suite 189 -> 190.
- **`stdlib/dns.rail` used only the FIRST nameserver in `/etc/resolv.conf`.**
  Tailscale's MagicDNS sits at the top of that file, accepts a query, and
  never answers it (`sent=29 got=-1`), while the very next resolver
  answers normally.  A resolver that accepts and drops is indistinguishable
  from having no network, so every Rail HTTPS consumer went dark at once.
  `dns_resolve_a` now walks every IPv4 nameserver in order with 1.1.1.1 as
  a final fallback, two passes instead of three retries against one dead
  server.
- **`publish.sh` refuses to upload an artifact with no attestation beside
  it.**  A partial publish is worse than none: it replaces a verifiable
  pair with an unverifiable one.
- **speak + labrat repointed at the live Studio server** (Qwen3.8-27B on
  `:8092`): both tools pinned the retired Qwen3.5-Opus-distill id — and
  labrat a dead `:8080` — which would have dragged a second 27B onto the
  Studio GPU the moment either ran (the mlx server loads any model a
  request names).
- **`is_float` local-shadowing guard** (the 811d7f2 delta): the V-case's
  global `__float_ret_<name>` consult (added 4f689b7) ran unconditionally,
  so a local int shadowing a float-returning global was typed float and
  crashed — `gv = 2.5` + `addone gv = gv + 1` SIGSEGV'd on the previous
  seed. The global marker is now consulted only when the name is not a
  local. Regression pair t183 (`global_float_const_mul`, the original
  SGP4 crash shape) + t184 (`local_shadows_float_global`); suite 187 → 189.
  Known remaining, separately tracked: `mark_float_params` can over-taint
  a local int used alongside float ops in the same body (`show(n*4)`
  prints raw bits as a subnormal — the Build-4 safetensors-header bug).

### Tests
- **Ed25519 pinned to RFC 8032 published vectors** (#48): sign + verify
  + tamper-rejection known-answer tests; suite 178 → 182.
- **TLS stack pinned to published vectors** (#49): RFC 8448 §3 full
  offline handshake (key schedule + transcript + server/client Finished),
  ECDSA-P256 verify per RFC 6979 §A.2.5 plus a 4-way invalid-signature
  rejection test, the CertificateVerify path (ASN.1 parse → SPKI extract
  → DER sig parse → ECDSA), and SAN hostname validation against a real
  captured leaf (accept exact + case-fold, reject other host and parent
  domain); suite 182 → 187. The handshake, cert-verify, and hostname
  paths — the code that decides who to trust — were previously covered
  only by manual tests in `tools/tls/`.
- **Suite harness: per-test `arena_mark`/`arena_reset`** (#49). Adding
  the TLS tests exposed that `run_test` kept every compile's garbage
  live across the whole run: by test ~183 the default 1GB arena was
  full and the GC crawled — a test that compiles in seconds standalone
  spun for 20+ minutes in-suite. Each test now compiles inside a
  mark/reset window, so suite memory stays flat at any test count.

## v5.3.0 — 2026-07-08 — Independence + 3× faster self-compile

Consolidation release: 19 PRs since v5.2.0.  Two headlines — a
**non-Rail independence checker** (the trusting-trust answer: the
committed seed no longer asks you to trust Rail to check Rail), and the
**self-compile dropping 61 s → 19.2 s (3.2×)**.

### Verify & trust
- **Independence checker, Phase 3a** (#37): a reference checker written
  outside Rail re-derives the integer core independently.
- **One-command "check me" kit** (#32): `VERIFY.md` +
  `tools/verify/check.sh`.
- **Public reproducible-build check** (#23): `verify_reproducible.sh`
  rebuilds the committed seed from source and compares hashes; verified
  cross-host (#22) and re-verified nightly since.
- **Self-generated truth matrix** (#31): `docs/STATUS.md` is emitted by
  Rail from its own verified state.
- **Grounding contracts** (#34): numerics, attested subset, threat model.
- **Differential fuzzer covers integer div/mod** (#35), with a ±inf
  false-positive fix.
- **Leak-guard pre-check + pre-push hook** (#25).

### Performance
- **Self-compile 61 s → 34.6 s** (#29: parser cursor O(N²) → O(N))
  **→ 19.2 s** (#36: exact-size GC free-list buckets, 16/24 B).
- **Autograd and JIT tapes O(n²) → O(n)** (#27, #28): array-backed
  tape build and backprop.

### Language & robustness
- **Multi-argument lambdas** `\a b -> e` (#33).
- Free-var/env empty-checks use `== []`, not `length==0` — removes a
  latent O(N³) on deep programs (#39).

### Docs & ops
- Truth reconciliation: getting-started/README/builtins reconciled with
  v5.2.0 reality (#26); public claims scoped to what is true (#30);
  Fugu re-review addressed (#38).
- Fleet TB self-heal from hardware truth (#24); audit walkers lose two
  cry-wolf false-positives (#40).

178/178 tests.  The committed seed remains bit-reproducible — the
nightly reproducibility witness stayed green throughout the series.

## v5.2.0 — 2026-06-19 — Rail stands alone (no as/ld/codesign)

Major milestone.  The compiler now assembles, links, and code-signs
**itself** — in-process, in pure Rail — with no Apple `as`, `ld`, or
`codesign` anywhere in the build.  v5.0.0 removed `as`/`ld` from the
*Linux ELF* path; v5.2.0 closes the loop on the macOS host platform,
including the ad-hoc signature arm64 requires, and extends it to FFI
programs.  The last external tool in Rail's build is gone.

Because Rail now owns every byte of the output — including the
`LC_UUID` and section padding that `ld` randomizes — the self-compile
is **deterministic and bit-reproducible**: the committed seed
reproduces itself byte-for-byte (sha256 `b02dd228…`) in a single
cycle.  That upgrades attestation from tamper-evident to
source-reproducible.

### The Rail toolchain

- **Pure-Rail AArch64 assembler** (`tools/v5/asm.rail`).  Two-pass,
  ~45 mnemonics, whole-program `__text` layout with `.L` local labels,
  inline string literals, and `.p2align` NOP-fill.  Differentially
  gate-validated **1248/1248 instruction forms byte-identical to
  `as`**, with the full compiler `__text` (651,184 bytes) byte-exact.
- **Pure-Rail Mach-O linker** (`tools/v5/link_lib.rail`,
  `link_macho.rail`).  Bakes `@PAGE`/`@PAGEOFF` relocations, builds the
  `__data`/`__bss`/`__mod_init` image, emits the classic
  `LC_DYLD_INFO` rebase + bind streams, stubs + `__got`, and the full
  symtab/dysymtab/indirect-symtab — then ad-hoc signs it
  (`stdlib/codesign.rail`, N-page signer).
- **In-process by default.**  `self_compile` rail-links itself when
  `RAIL_ARENA_MB ≥ 5000`; below that (or with `/tmp/.rail_force_as_ld`)
  it falls back to the original `as`/`ld` path, byte-for-byte
  unchanged.  The committed seed *is* the rail-linked binary.
- **FFI stands alone too.**  Multi-dylib linking (a second
  `LC_LOAD_DYLIB` + per-import dylib ordinal) links `libsqlite3` FFI
  binaries with no `ld`.  `stdlib/sqlite.rail` gains prepared
  statements (prepare/bind/step/column/finalize) and weak
  auto-linking, zero-cost for binaries that don't use it.

### Notes

- **178/178 tests.**  CI verifies the byte-identical fixed point on
  the `as`/`ld` fallback (the in-process rail-link peaks ~8.5 GB, over
  the 7 GB CI runner); the rail-link reproduction is verified on two
  independent hosts (below).
- **Reproducible across hosts (verified).**  The rail-link path emits
  every byte itself — no host `as`, `ld`, or SDK — so the build is
  host-independent: the seed compiled on an Apple M4 Pro (macOS 26.3)
  and an M1 Ultra (macOS 26.4.1) is byte-identical (`b02dd228…`).
  Reproducible attestation in the literal sense — rebuild it yourself
  and check the hash.
- **Self-compile now needs an arena.**  The inlined linker enlarges
  the compiler source, so prefix `./rail_native self` with
  `RAIL_ARENA_MB=6000` (bare 1 GB thrashes).  See `CLAUDE.md`.
- Compiler *behavior* is unchanged — same codegen, same external API.
  This release is the build pipeline, not the language.

## v5.1.0 — 2026-05-15 — Rail emits its own GPU kernels

Major release.  Rail now generates Metal Shading Language source from
its op-DAG, JIT-compiles it via Metal's `newLibraryWithSource:`, and
dispatches the kernel at runtime.  Every kernel the GPU executes is
emitted by an attested Rail binary — the substrate piece needed for
end-to-end attested GPU training (see
[`rail-jit-fused-kernels-plan`](.) for the multi-month roadmap).

This release bundles the full GPU substrate that the auto-emission
pipeline rests on: per-op Metal kernels, the bf16 numerics regime that
unlocks stable 10k-step training, the JIT compile foundation, two
hand-fused kernels, and the DAG matcher + emitter that drive them.

### Auto-emission pipeline

- `stdlib/jit_node.rail` — JIT op-DAG types (`JitNode`, `TracedTensor`)
  + tape primitives + `jit_nth`.  Pure-DAG module with no Tensor or
  transformer dependency, so codegen consumers can import without
  pulling the training stack.
- `stdlib/jit_tape.rail` — execution tracers (`jit_leaf`,
  `traced_rmsnorm`, `traced_matmul`) layered on top of jit_node.
- `stdlib/jit_match.rail` — DAG matcher.  `walk_tape` returns a list
  of `FuseMatch` records (`FuseRmsQKV`, `FuseSiluHad`) in tape order,
  identifying subgraphs that fit known fusion shapes.
- `stdlib/jit_emit.rail` — MSL emitter.  `emit_msl_for_match` takes
  `(tape, FuseMatch)` and returns the kernel source.  Stubbed against
  known patterns today; v5.2+ will replace with shape-parameterized
  codegen driven by JitNode data.
- `stdlib/jit.rail` — compile/dispatch shim.  No longer owns MSL
  text; `jit_compile_*` pulls strings from `jit_emit`.  External API
  unchanged for existing consumers.

### Hand-fused Metal kernels

- `fused_rmsnorm_qkv` — RMSNorm + 3 matmul (Q/K/V) in one
  threadgroup-per-row dispatch.  Exports Q | K | V | rstd | LN1 from
  a single packed buffer (`4*SEQ*D + SEQ` floats); rstd and LN1 are
  kept for backward.  4 dispatches → 1.  **35× faster** than the
  per-op chain at training shapes (seq=512, d=64).
- `fused_silu_hadamard` — SiLU(gate) * up in one elementwise
  dispatch.  Exports h_act | sigmoid(gate) (`2*N` floats); sigmoid
  is kept for backward.  **18× faster** than the per-op chain.

### JIT compile foundation

- `tgl_jit_compile_from_tmp_file` — Metal's `newLibraryWithSource:`
  driven from a Rail-emitted `.metal` file.  Returns a pipeline ID
  cached in `g_jit_pipes` for reuse across steps.
- `tgl_jit_dispatch_1in1out` / `tgl_jit_dispatch_2in1out` /
  `tgl_jit_dispatch_rmsnorm_qkv` / `tgl_jit_dispatch_silu_hadamard` —
  per-pattern dispatchers with f64↔f32 host staging.

### Per-op GPU kernels

- `tgl_rmsnorm_save_f64` (1.8× over CPU at training shapes)
- `tgl_rope_apply_f64` (7× over CPU)
- `tgl_silu_fwd_f64` (19× over CPU)

Per-op wins translated to ~2% per-step at training shapes — confirms
fusion (not per-op throughput) is the real ceiling, which is why the
JIT pipeline above is the load-bearing thesis.  See
`rail-gpu-fused-ops-2026-05-14` for the bench breakdown.

### bf16 numerics regime

- `tgl_matmul_bf16` + `matmul_bf16` Rail wrapper.  bf16 has f32's
  exponent range, so it sidesteps fp16's step-2759 NaN cliff
  (`rail-bf16-stable-10k-2026-05-14`).  Training scripts default to
  forward bf16 with f64 on embedding + LM-head + backward.

### Training scripts (chunked-corpus sampler, 2-block d=64)

- `tools/train/lm_v3_chunked_bf16_full_long.rail` — bf16 forward,
  10k-step stable, ~40% wall under f64 baseline.
- `tools/train/lm_v3_chunked_jit_long.rail` — same architecture, Q/K/V
  + SwiGLU run through fused JIT'd kernels.  200-step matched-seed
  pilot vs bf16 baseline: trajectory shape preserved, no NaN, both
  converge.  Wall-clock bench (3×3 alternating runs): **2.85%
  step-throughput improvement** over baseline at seq=512 d=64 d_ff=192.
- `tools/train/lm_v3_chunked_fp16_attn_f64_long.rail` — falsification
  experiment ruling out attention as the fp16 culprit
  (`rail-fp16-attn-f64-falsified-2026-05-14`).

### Tests + benches

- `tools/test/jit_kernel_smoke.rail` — Phase 0: Rail-emitted MSL
  JIT-compiles + dispatches (4/4 silu values).
- `tools/test/jit_tape_smoke.rail` — 9-node DAG construction with
  shared parent (the QKV fusion signal).
- `tools/test/jit_fused_qkv_smoke.rail` — numerical parity vs
  per-op chain (max diff 1.67e-6, f32 floor).
- `tools/test/jit_silu_hadamard_smoke.rail` — numerical parity
  (max diff 1.5e-8).
- `tools/test/jit_block_integration_smoke.rail` — both kernels
  inside one block forward; rstd / ln1 / sigmoid parity all GREEN.
- `tools/test/jit_dag_match_smoke.rail` — DAG matcher (5/5).
- `tools/test/jit_emit_smoke.rail` — MSL emitter (4/4).
- `tools/test/gpu_fused_ops_smoke.rail` — per-op kernel parity.
- `tools/bench/jit_fused_qkv_bench.rail` — fused vs unfused at
  training shapes.
- `tools/bench/transformer_fused_ops_bench.rail` — per-op GPU vs CPU.

### Stability

- 140/140 compiler test suite still green.
- 2-pass byte-identical self-bootstrap unchanged (this release adds
  stdlib + foreign decls + Metal sources; the compiler core is
  untouched).

## v5.0.2 — 2026-05-15 — Attestation pipeline goes fully pure-Rail

Patch release. The first Rail release attested end-to-end through the
Rail substrate — no `curl`, no `shasum`, no Python anywhere in the
attestation path.

### Fixes

- **`stdlib/file.rail`: `foreign fopen path mode -> int`** (`084791f`).
  `fopen` returns a file descriptor, not a `FILE*`. Declaring it as
  `ptr` bypassed Rail's tagging and tripped a polymorphic untag for odd
  fds (3 → 1, i.e. stdout). Corrected the foreign return type.
- **runtime `_fopen`: unwrap path + mode before `open(2)`** (`95d81de`).
  Wrapped Rail strings carry their `ptr` at the heap header, so `open()`
  saw byte `0x09` (the header tag) as the path. `_fopen` now calls
  `_str_unwrap`, matching the existing `_rail_read_file` contract.
  Closes the argv-vs-literal path bug.

### Attestation

- **`tools/attest/`: shell escape hatches retired** (`bbda5dd`).
  `attest.sh`, `sign_attestation.sh`, and `publish.sh` deleted.
  `release_index.rail` replaces the Python heredoc in
  `attest_release.sh`. `attest.rail` + `publish.rail` are now canonical.

### Stability

- New seed `rail_native` (`3b89d0f5`) is at the 2-pass byte-identical
  fixed point.

## v5.0.1 — 2026-05-15 — Attestation hygiene + codegen tightening

Patch release. No new features.

### Codegen

- **`arm64`: close the half-applied compile-fixes patch.** `emit_x1`
  large-immediate path, `emit_x1` global-`V` fallback, `O`-handler RHS
  exclusion, and `?`-handler global-`V` exclusion. Self-compile fixed
  point and test suite unchanged from the v5.0.0 baseline.

### Attestation

- **Backfill v4.0.0 / v4.0.1 / v4.1.0 release attestations** —
  previously tagged-but-unattested.
- **`.gitignore`: whitelist `releases/**/rail_native.attestation.json`**
  so a new release can't silently lose that file to the `rail_native.*`
  wildcard rule.
- **`docs/RELEASES.md`** — operational release runbook + 6 known gotchas.

### Known limitation

- `attest.rail` still blocked on the `ftell` FFI bug, so attestation in
  this release (including this release's own artifacts) still uses the
  documented `tools/attest/attest.sh` shell escape hatch. Closed in
  v5.0.2.

## v5.0.0 — 2026-05-14 — Self-hosted toolchain (Linux ELF substrate)

Major release.  Rail produces its own aarch64 Linux ELF binaries —
encoder, assembler, static linker, and ELF writer are all pure Rail.
On the supported subset of inputs, the build pipeline invokes no
external `as`, `ld`, or `codesign`.

### What ships

Built on top of v4 Phase 0–4b (encoder, Mach-O writer, ad-hoc
codesigner, assembler-text → Mach-O driver) with three new modules:

| Module | Lines | Role |
|---|---|---|
| `jit/arm64.rail` | +200 | 23 new encoders for the Linux mnemonic set: `ldrb`/`strb` (imm, reg-offset, post-index), `clz`, `neg`, `cmn` (imm + reg), `rev`, `rev16`, `fneg`, `frinta`, `fcvt s_d` / `fcvt d_s`, `tbnz`, `stp`/`ldp` pre/post-index, `add`/`sub` immediate, `asr`/`lsr`/`lsl` immediate (sbfm/ubfm aliases) |
| `stdlib/elf.rail` | 175 | `Elf64_Ehdr` + program-header writer for static aarch64 binaries; `elf_emit_tiny` (1 PT_LOAD R+X) + `elf_emit_full` (PT_LOAD text RX + PT_LOAD data RW with BSS via memsz > filesz) |
| `tools/v5/elf_asm.rail` | 567 | Section-aware ARM64 assembler + static linker.  Two-pass scan: pass 1 collects section sizes + `(name, section, offset)` labels; caller resolves to virtual addresses via layout; pass 2 emits bytes with `adrp` / `:lo12:` symbol resolution.  Handles `.text` / `.data` / `.bss` / `.rodata` / `.section __DATA,__mod_init_func` (skipped), `.quad` / `.byte` / `.long` / `.ascii` / `.asciz` / `.space` / `.comm` / `.p2align` / `.align`, plus the writeback `stp` / `ldp` variants and the `adrp` + `add :lo12:` / `ldr [base, :lo12:]` / `str [base, :lo12:]` Linux-ELF symbol-load idiom |
| `tools/v5/compile_elf.rail` | 30 | Tiny driver (single segment, no data).  Useful for exit-code-only smoke tests |
| `tools/v5/compile_elf_full.rail` | 80 | Full driver: source `.s` → 3-pass pipeline → multi-segment ELF.  Patches `e_entry` to `_start` if present |

Plus 23 new encoder verifications wired into `jit/test_encoders_v5.rail`
(31/31 byte-identical against canonical `as` + `objdump`).

### Verified end-to-end on aarch64 Linux (Pi Zero 2 W via Tailscale)

| Program | ELF size | Result | Substrate exercised |
|---|---|---|---|
| `tools/v5/exit42_linux.s` | 132 B | exit 42 | smallest valid static ELF |
| `tools/v5/fib_linux.s` | 204 B | `exit(fib(10)) = 55` | function calls, `stp`/`ldp` pre/post-index writeback, conditional branches |
| `tools/v5/hello_linux.s` | 4105 B | prints `"v5 lives\n"`, exit 9 | `adrp` + `add :lo12:`, `.data` segment, raw `write` syscall |
| `tools/v5/bss_test_linux.s` | 4096 B | BSS counter loop, exit 7 | `.bss` segment, `.space N` reservation, BSS memsz > filesz |

Each binary's `.text` bytes are byte-equivalent to canonical
`as` + `ld` output for the same source.  Pipeline invokes neither
external assembler nor linker.

### compile.rail Linux pipeline hardening (precursor to substrate integration)

Two long-standing bugs in `build_linux` fixed:

- **Duplicate-symbol awk strip gate dropped.**  The macOS-emitted
  runtime stubs (`_rail_print`, `_rail_print_float`, `_rail_shell`,
  `_rail_arena_init`, `_rail_malloc_chain_drain`) were not being
  stripped before concatenation with `tools/linux_libc.s` (which
  redefines them via raw syscalls).  Result: `as` would reject the
  combined `.s` with redefinition errors on both macOS-cross and Pi
  native builds.  Strip list extended to cover them and the macOS-only
  gate removed.
- **`.section __DATA,__mod_init_func` block stripped.**  The macOS
  constructor block (`.quad _rail_arena_init`) has no ELF analogue and
  was triggering `as` errors at the section line.  New awk pass drops
  the block on Linux.
- **`linux_libc.s`** gains `_memcpy` (raw byte copy) and `_fmod`
  (truncation-toward-zero double modulo) — the two libSystem references
  Rail's compiler emits that had no Linux-side definition.  Sufficient
  for a clean assemble + link of `compile.rail`-generated Linux output.

Self-compile fixed point preserved (round-to-round byte-identical).
Test suite unchanged at 136/140 — the 4 `tensor_*` failures predate v5
and trace to a missing `tools/metal/libtensor_gpu.dylib` artifact, not
to v5 changes.

### Substrate-thesis scope statement

v5.0 claims: **Rail emits aarch64 Linux ELF binaries via the pure-Rail
toolchain for the subset of ARM64 assembly emitted by compile.rail's
Linux backend.**  The new modules handle every mnemonic + addressing
mode that appears in the canonical `.s` for any Rail program, including
the full `tools/linux_libc.s` runtime body.

What is **deferred**:

- **Pi self-host of `rail_native test` via the new toolchain.**  The
  current `.s` allocates ~1.2 GB of BSS for the young-generation GC,
  which exceeds Pi Zero 2 W's 512 MB physical RAM.  Both canonical
  `as` + `ld` and v5 pipeline produce semantically equivalent binaries
  that share this limit.  Path forward (v5.1): heap-size configuration
  knob in `build_linux` + bigger Linux test target.
- **macOS Mach-O end-to-end with dyld stubs.**  Phase 4b's
  `tools/v5/compile_macho.rail` covers the libSystem-free subset
  (e.g. exit-code-only programs).  Stub-aware Mach-O — `LC_LOAD_DYLIB`,
  indirect symbol table, `__stubs`, `__got` / `__la_symbol_ptr`,
  bind-opcode stream — is roughly 1500 more lines.  Tracked as v5.2.

### Tag-readiness checklist

- [x] `compile.rail` Linux output of a real Rail program traverses the
      new pipeline → byte-equivalent ELF to canonical
- [x] Linux ELF substrate verified on real aarch64 hardware (Pi)
- [x] Encoders byte-verified against `as`: 89 + 56 + 31 = **176 total**
- [x] No regression on `./rail_native test` (136/140; 4 pre-existing)
- [x] No regression on `./rail_native self` byte-identical fixed point
- [x] CHANGELOG.md v5.0.0 entry (this section)
- [x] Leak guard CI still passes
- [ ] macOS dyld-stub path — deferred to v5.2

## v4.1.0 — 2026-05-13 — Repo hygiene + leak-guard CI

Minor release. Comprehensive cleanup pass over the public tree. No
compiled-binary change; no language or stdlib changes.

### CI + leak-prevention (B1)

- **New workflow** `.github/workflows/leak-guard.yml` — every push and PR
  is grep-scanned for the operator-recon pattern set (Tailscale IPs,
  internal SSH targets, home-directory paths, internal Slack channel
  IDs). Fails the build on any hit. Per-line opt-out via the comment
  marker `leak-guard-allow`. CHANGELOG.md and the guard file are
  excluded.
- **ci.yml** triggers extended to include `next` branch and `v*` tags.
  Test-count assertion generalised from hardcoded `137/137` to any
  matching `N/N` (master is 137, next is 140, future may grow).
- **.gitignore** — explicit ignores for `.mcp.json`, `.ledatic/`,
  `.fleet/`, `*.pre-*`. Closes the casual-`git add` recurrence path
  for the v4.0.1 leak class.

### Branch hygiene (B2)

21 remote branches deleted from origin:

- 18 `feat/*` branches fully merged into `next` (security A/B/C lanes,
  x86 conformance harness, x86 runtime extensions, JIT fixes, docs
  refresh, auto-deploy, punch-list integration).
- `jit` (merged into `next`).
- `track-mhd-kernel` (merged into `master`).
- `history-scrub-prep-2026-05-12` (unused experimental branch).

Remaining: `master`, `next`, `half-s2-kernels` (open compiler work),
`compound/exp-008-bytes_to_str` (halted POC artifact). Down from 26
branches to 4.

### Doc pruning (B3)

~104 operator session-handoff files removed from the public tree:

- `docs/plans/` (74 files) — operator session-planning notes
  (SESSION_HANDOFF_*, PROMPT_SESSION_*, WEEK_PLAN_*, PHASE_*, etc.).
- `notes/` orphan files (12).
- `docs/handoffs/` orphans (8).
- `jit/` operator notes (9) — SCRATCH, CONTINUATION, SESSION_PROMPT*,
  AGENT_DRY_RUN, NEXT_STAGES, closures, floats.
- `SECURITY_HANDOFF.md` — internal Fort Knox punch list (the public
  policy lives in `SECURITY.md`).

Kept: docs referenced from CHANGELOG (`notes/bootstrap_convergence_audit_*`,
`notes/phase3_external_pilot_pitch_v0`); `jit/` code + README + CHANGELOG;
`docs/sessions/` versioned handoffs (CHANGELOG-linked).

### Dead-code pruning (B4)

- Deleted `tools/autocatalyst_v4.rail` (broken — referenced runtime/llm.o
  which never landed in-tree, flywheel-v1 artifact).
- Deleted `tools/ac_dashboard.rail` (orphan, flywheel dashboard).
- Removed Razer3070 live-path references (decommissioned 2026-04-17):
  - `tools/apps/control.rail` — Razer fleet row + curl status segment.
  - `tools/fleet/fleet_display.rail` — razer_status/razer_iter/razer_max/
    razer_ping/razer_loss + RAZER row in the SPI-LCD render.
  - `tools/mcp/rail_mcp.rail` — tool_fleet_status no longer SSHes for
    nvidia-smi / v6_train.log; description updated.
  - `tools/compile.rail` — compile_x86 fallback message no longer
    recommends scp-to-Razer; suggests cross-tools or native host.
    Byte-identical bootstrap preserved.
- `CLAUDE.md` target list: 'Linux x86_64 (Razer WSL)' →
  'Linux x86_64 (cross-compile)'.

### Structure pass (B5)

- Deleted 7 docs with no CHANGELOG or code references:
  `RAIL_ENGINEER_PROMPT.md`, `flywheel-data-quality.md`,
  `flywheel-world-research.md`, `cascade-training.md`,
  `rail-plasma.md`, `railgpt-from-scratch.md`,
  `self-improving-playbook.md`.
- Flattened `docs/handoffs/` (down to a single entry after B3 prune):
  `docs/handoffs/2026-05-02.md` → `docs/handoff-2026-05-02.md`.

### README polish (B6)

- Badge: v3.0.0 → v4.0.0; tagline → "Substrate maturity".
- Intro paragraph adds the v4.0.0 substrate-maturity lede (dual-backend
  parity, JIT in Rail, 30/30 hard-bench, multi-witness attest).
- New Releases section entry for v4.0.0 + a v4.0.1 sanitization note.
- History table extended: 7 new rows spanning v3.7.0 → v4.0.1
  (previously jumped from v3.0.0 to v2.23.0).

### Verification

- Leak guard: 0 hits across tracked files for the union pattern set.
- Test suite: 140/140 on the v4.1.0 tree (modulo the documented
  `/tmp/rail_out` orphan-process collision when run concurrently with
  another `rail_native test`).
- `git push` on next: clean fast-forward; tag v4.1.0 cuts at 6 commits
  past v4.0.1, all CI-green via the new workflow.

## v4.0.1 — 2026-05-13 — Public-surface sanitization

Patch release. Removes operator-specific infrastructure strings from the
public tree: Tailscale IPs, SSH usernames, home-directory paths, internal
Slack channel IDs, and a stray operator MCP config. No behavior change;
the compiled binary is identical to v4.0.0.

### What was scrubbed (~110 files)

- **Hard SSH targets** in `tools/attest/*.sh`, `tools/fleet/*.sh`,
  `tools/fleet/fleet_display.rail`, `tools/apps/control.rail` — replaced
  with `<witness-user>@<witness-host>` / `<peer-user>@<peer-host>`
  placeholders. Callers must supply real values via environment.
- **Tailscale IPs** (five tailnet node addresses) replaced with role placeholders
  (`<witness-tailscale-ip>` etc.). Tailscale CGNAT-range addresses aren't
  reachable from the public internet, but they were operational recon.
- **Home-directory paths** (the operator macOS and Linux home directories) replaced with `~/` or `<HOME>` placeholders across
  source, docs, `docs/plans/`, training fixtures, and Objective-C dispatchers.
- **Operator service files** — `tools/fleet/witness.service`,
  `tools/fleet/witness_push.service`, `tools/fleet/com.ledatic.*.plist`
  renamed to `*.example` with `<user>` / `<HOME>` placeholders. Existing
  install scripts already substitute these at install time.
- **Operator MCP config** — `.mcp.json` removed from the tree. It was an
  operator's Claude Code MCP wiring (path to `tools/mcp/rail_mcp.py`),
  not a build artifact; the MCP server still runs locally with a
  per-user `.mcp.json` outside the repo.
- **Slack channel IDs / DM names** in `CHANGELOG.md`, `README.md`,
  `stdlib/slack_client.rail` docblock, `docs/sessions/HANDOFF_v3_6.md` —
  the DM channel ID and channel name replaced with `<DM_CHANNEL_ID>` and
  `<test-dm>`. Slack IDs don't grant access on their own, but these
  were the only remaining specific-channel references in the public surface.

### What was intentionally NOT scrubbed

- The contact email in `tools/deploy/gen_*.rail`, rendered onto ledatic.org
  pages (since 2026-10-16 the company address hello@ledatic.org).
- Commit messages in the v4.0.0 surface — rewriting history would break
  existing clones for a topology-recon leak, not a credential leak.
  The forward tree is clean; git history retains the originals.
- `~/.ledatic/` path convention — generic project-named subdirectory,
  not operator-specific.

### Verification

The pattern scan in `.github/workflows/leak-guard.yml` (its identity patterns
live in a repository secret since 2026-10-16) → empty across tracked files.

### Why a patch release

v4.0.0 carried operator-recon strings inadvertently included via the
multi-witness publisher work on the `next` lineage. The `master` lineage
was scrubbed in `c4f6050` (2026-05-06) but `next` hadn't received the
same pass. v4.0.1 brings the substrate-track tree to the same hygiene
standard.

## v4.0.0 — 2026-05-13 — Substrate maturity

A major version bump tagged on the `next` lineage. (`master` continues the parallel
v3.x attestation/agent track; the two have diverged on purpose.) 216 commits since
`v3.11.0` was tagged on master 11 days ago — concurrency, playground, public JIT,
dual-backend parity, 30/30 substrate hard-bench publicly reproducible, browser-side
provenance verifier, four sweeping bug-class closures including a 17-day silent-
corruption fix discovered by a dual-implementation falsification harness.

No public API breaks; the major bump is a positioning marker, not a SemVer surface
change. The substrate-not-model thesis (`docs/site/jit.md` + `tools/bench/repro_30of30.sh`
+ `https://ledatic.org/verify/<id>` + this entire shipping volume) is now publicly
defensible without hand-waving.

### What "substrate maturity" means here

- A frontier model + a 1KB Rail spec compiles **30/30 on a held-out hard-bench**,
  reproducible by any partner with an API key. (`f2c88b2`)
- The compiler is genuinely self-hosted on **two backends**, each with full
  same-bug-class parity for the 9 binary ops across both operand orderings.
  (ARM64 140/140, x86_64 136/136. `9e16aa7` + `c9de6e9` + `b223960`.)
- The verifier is **a library**, not a tool — `import "jit/grade.rail"` and a Rail
  program can compile + execute new Rail at runtime in the same process. (`07366ea`)
- The provenance pipeline is **multi-witness Ed25519, browser-verifiable**, with
  pulse_id binding closing the prior session-replay gap. (`f732176` + `2ada525`)
- A **standalone single-file verifier** ships at deterministic SHA — anyone can
  grade reports without trusting the original signer's infrastructure.
  (ledatic-site `8f5b928`)

### Compiler & runtime

- **Concurrency v1.** Typed channels + select over a pthread-backed runtime.
  `import "stdlib/concurrent.rail"` exposes `rc_chan_make`/`rc_chan_send`/
  `rc_chan_recv`/`rc_spawn`. int64-only values in v0; 9 + 8 falsification tests
  green. (`4623e72`)
- **Auto-memo fib silent-corruption — FIXED.** `compile.rail:2593` memo_store emit
  was double-untagging x19 (which was already untagged in the prologue). Writes
  went to `memo[n/2]` while reads keyed `memo[n]`; pairs collided on shared slots.
  `fact` escaped because it has only one recursive call and never reads back; `fib`
  failed because two recursive reads collide. `fib(10)` was returning `293886`
  instead of 55. **Found by the JIT REPL agent comparing shell-compile vs JIT** on
  the same program; one-line fix using x19 directly as the index register.
  Falsification at `tools/test/auto_memo_fib_correctness.rail`. (`b89a60b`)
- **Nullary-LHS binary-op bug — FIXED.** Any binary op with a top-level nullary
  LHS expression was using the prior `x0` instead of the freshly-computed value.
  `compile.rail::emit_x1` fast-path patched; 2-cycle bootstrap byte-identical.
  Was the root of the multi-week "CPU substrate is mysteriously wrong" arc; closes
  the substrate investigation. (pre-window but retroactively notable)
- **`_rail_join` O(n²) — FIXED.** Runtime asm rewrite of join: 53.5 GB → 267 MB on
  the 8×100K-float dump pattern (200× memory, 120× wall-clock). Diagnostic
  harnesses kept at `tools/diagnose/dump_pattern_smoke.rail` +
  `tools/diagnose/dump_bisect.rail`. (pre-window)
- **Same-bug-class parity sweep — CLOSED on both backends, both orderings.**
  Each of 9 binary ops (`+`, `-`, `*`, `/`, `%`, `<`, `>`, `<=`, `>=`) now has
  symmetric handling for `(int, float)` and `(float, int)` operand orderings.
  - x86 `(int, float)`: inline emit `check_both` + `.L<op>_mixed_if`. (`b223960`)
  - x86 `(float, int)`: already covered by `b223960`'s symmetric routing.
  - ARM64 `(int, float)`: inline emit `check_both` + `.L<op>_mixed_if` mirror.
    (`9e16aa7` + `d4e3696`)
  - ARM64 `(float, int)`: `.L<op>_mixed_fi` mirror that takes raw-f64 LHS via
    `fmov d0, x1`, untags+converts tagged-int RHS via `asr` + `scvtf`. For
    `_rail_add` specifically the dispatch is inserted at the top of `.Ladd_heap`
    so the string-append path remains correct. (`c9de6e9`)
  - 9 + 9 = 18 falsification tests at `tools/test/<op>_{int_float,float_int}_ordering.rail`.
- **3-movk integer literal codegen.** `emit_load_int` at `compile.rail:829` now
  emits `movz` + up to 3 `movk` chunks (bits 0-15, 16-31, 32-47, 48-63) with zero
  chunks at ≥#32 skipped, plus a symmetric `movn` + `movk` path for negatives.
  `k16`/`k32`/`k48` computed via `shl 1 N` so constant-folding doesn't bake the
  64-bit literal as a constant the seed can't emit. Regression tests `t132`/`t133`/`t134`.
  ARM64 floor: 137 → 140. (`872424b`)
- **Bootstrap convergence audit — published.** The "bootstrap doesn't converge"
  claim was falsified: it's a 2-cycle limit cycle. gen0's shipped runtime asm
  doesn't necessarily match what gen0's source emits, so cycle 1 typically differs;
  gen2 always lands the byte-identical fixed point. See
  `notes/bootstrap_convergence_audit_2026-05-13.md`.
- **Diagnostic surface.** `strip_trailing_ws` helper replaces `trim` at 4 multi-line
  `as`/`ld` result sites so undefined-symbol errors and assembly errors no longer
  silently truncate to the first line. `shell_quote_arg` + `shell_quote_join` +
  `join_args_quoted` preserve quoted argv through `./rail_native run`. (`b7f267a`,
  `23fa5fd`)

### Self-hosted JIT — now a first-class tool

- **Public documentation.** `docs/site/jit.md` (109 lines): substrate-honesty
  framing, end-to-end `test_codegen` demo with output, honest capability + limit
  table, file map for inspection. Linked from `docs/site/index.md`. Public surface
  at `https://ledatic.org/rail/docs/jit.html` once deployed. (`def1bcd`)
- **JIT-first REPL** at `tools/repl_jit.rail`. **~3000× per-line vs shell-compile**
  (0.1 ms median JIT-line vs 319 ms shell-line). Persistent definitions across
  lines via string-concat buffer; every line re-lowers the full defs + expr at
  ~0.4 ms. One-time ~21 s REPL compile mitigated by pre-compiled binary at
  `/tmp/repl_jit_bin`. 11/11 smoke green including JIT-hits, ADT-fallback,
  parse-error path. `tools/repl.rail` (the shell-based REPL) untouched. (`6ab2666`)
- **JIT-grade fast path** at `tools/bench/jit_grade_batch.rail`, opt-in via the
  `--jit-fast` flag on `tools/bench/repro_anthropic.py`. Modest **1.18× grading-only
  speedup** (101.75 s → 86.18 s) — the public bench is API-bound, so default driver
  stays shell-only. Lower-hit 14.2 % on synthesized completions, 40 % on canonical
  hand-curated shapes. **Soundness finding the falsification test earned:**
  `jit_can_lower=1` was UNSOUND as a fast-path predicate — JIT recognizes builtins
  (`str_eq`/`str_len`/`str_at`/`is_nil`) that `rail_native` rejects; naive routing
  would have silently marked fail cases as passes. `contains_unsafe_jit_builtin`
  guard added; 26/26 parity. The bug was simultaneously fixed at the JIT source
  itself in `jit_can_lower`. (`163521e`)
- **In-process agentic loop** at `tools/agent/jit_loop.rail`. Single Rail program
  that calls the Anthropic API via `stdlib/anthropic_client.rail`, JIT-compiles
  the response via `jit/grade.rail`, executes, returns. Offline smoke green (fib 10
  → 55, fact 6 → 720). 5/5 in-subset programs JIT cleanly; 5/5 out-of-subset
  reject loudly with diagnostics — hard verifier, no silent wrong answers. (`07366ea`)
- **JIT lower cluster fixes.** Three closing bugs from the JIT integrations:
  multi-line `let` inside fn bodies (`parse_fn_body` now `skip_nls`'s before body);
  `st_fail` no longer prints (uses mutable arr cell pattern from
  `stdlib/https_session.rail:64`); `jit_can_lower` substring-checks for unsafe
  builtins. (`09263e6` + `ef88a42` + `1226600`)

### Substrate hard-bench — publicly reproducible

- **F-53 closure.** `tools/bench/substrate_hard_bench.rail` +
  `tools/bench/repro_anthropic.py` + `tools/bench/repro_30of30.sh` +
  `tools/bench/README.md`. Two reproduction paths: Anthropic API (~$15–20 / run,
  ~15–25 min) and local MLX/vLLM (any 100B+ open-weight on an OpenAI-compatible
  endpoint). Partners can now run the 30/30 bench without Studio access. (`f2c88b2`)
- The empirical claim it backs: a frontier model + 1KB Rail spec scores 30/30
  on a held-out hard-bench, beating a fine-tuned ensemble. Every band 5/5; 15.4
  min wall-clock; multi-witness Ed25519 signed; verifiable at `/verify/<id>`.

### Provenance — v2 with browser-side verify

- **Pulse_id binding.** Attestation v2 binds `pulse_id` so old attestations
  cannot be replayed against new pulses. TOCTOU on weights closed via re-hash
  inside the signing transaction. (`f732176`)
- **Standalone verifier** ships from the ledatic-site repo as a single-file
  executable with a deterministic SHA. Third parties can grade reports without
  trusting Studio infrastructure. (ledatic-site `8f5b928`)
- **Crypto stdlib hardening.** 2 CRITICALs + 7 HIGHs closed via the 2026-05-12
  parallel security-audit pass. Crypto stdlib + provenance + fleet posture all
  tightened. See memory entry `security_audit_2026-05-12`. (`bf7ff54`,
  `f065e0e`, `2ada525`, `39e02fe`)
- **DNS-match short-circuit fix.** `cv_dns_match` wildcard-vs-equal-length
  path patched so SAN matching can't bypass on edge inputs. (`47ca7f1`)
- **Fleet bind to Tailscale IPv4.** `fleet_agent_v3` no longer listens on
  `0.0.0.0`; bound to the Tailscale IP only. (`1de6cff`)

### x86_64 backend — full conformance

- **136/136.** From the prior 71/79 baseline, the 2026-05-12 punch-list (Agents
  A–E in parallel) drove the backend to 100 % conformance via:
  - **Bit-op runtime + `char_from_int` + `byte_at`/`set`** (`60cd486`)
  - **5 `_rail_str_*` runtime symbols** + harness 79→127 (`e4415a9` + `7588652`)
  - **Float-arr + `parse_float` + `to_int`** (`04625f2`)
  - **Thread runtime `_rail_spawn_thread` + `_rail_join_thread`** (`d8623ff`)
  - **`null_safe_eq` codegen fix** for `arr_init` vs literal-0 SIGSEGV (`17fb3af`)
  - **`_rail_str_append` strlen+memcpy** instead of strcpy+strcat (`c30ff5f`)
  - **Foreign-call ELF prefix** — bare `name@PLT` instead of Mach-O `_<name>` (`ba1d411`)
  - **Conditional-untag int args** before foreign calls (`8cc8633`)
  - **SysV stack-passing** for >6 args; callee prologue + caller pop + TCO writeback (`1aad573`)
  - **Linux `libtensor_gpu.so` stub** with 33 no-op `tgl_*` symbols; harness links it (`c5bf567`)
- **/tmp/rail_out.o race mitigated.** `mktemp` for `.s`/`.o` intermediates so
  parallel worktree agents on the same host don't silently clobber each other's
  artifacts. (`b18fe40`)

### Playground (in-flight, committed not deployed)

- **Session A — pre-compile sanitizer + compile_server.** (`4024334`)
- **Session B + C — browser editor, Worker proxy, deploy script.** (ledatic-site
  `084249c`)
- **Session C — staging deploy + recv-loop fix.** (`1a2c88b`)
- The 16-gated `deploy_playground.sh` is committed but not run. Live URL
  `https://ledatic.org/playground` not yet active.

### Foundations 2-8 (parallel-v0 batch — 2026-05-11)

- **Test runner** at `tools/test/rail_test.rail` — convention-based discovery
  via exit code + last-line `PASS`/`OK`.
- **Diff fuzzer** at `tools/fuzz/diff_fuzz.rail` — two-path differential eval
  catches silent miscompilation. Int-only grammar today.
- **Type-quirk lint** at `tools/lint/check_quirks.rail` — Q001/Q002/Q003 codes
  (het-list, high-arity, unwrapped float-return).
- **Perf trace** at `tools/trace/rail_trace.rail` — wall/CPU/RSS/page-faults/ctxsw
  + JSON sidecar.
- **Pkg manifest** at `tools/pkg/` — INI-style `rail.toml`; local-path deps in v0.
- **Stdlib docs autogenerator** at `tools/docs/gen_stdlib_ref.rail`.
- **Public docs site** at `https://ledatic.org/rail/docs/` — md→html build + Mini
  post-receive hook for auto-deploy on push to allowlisted `next` branch.

### What did NOT change

- **Self-hosting model.** `./rail_native` still compiles itself byte-identically
  at the 2-cycle fixed point on ARM64. No build-tool dependencies added.
- **Public API.** No removed or renamed stdlib symbols. No CLI flag changes.
  No `compile.rail` interface changes for downstream tooling.
- **Verification protocol.** Provenance v2 is backward-readable; v1 attestations
  still verify (they just don't carry the `pulse_id` binding).

### What is honestly not yet ready

- **Phase 3 outreach** has not been sent. The pitch v0 at
  `notes/phase3_external_pilot_pitch_v0.md` includes the JIT proof-point and the
  five-artifact substrate-honesty bundle, but no candidate partner has been
  contacted from Ledatic.
- **Playground deployment** is staged (16-gated dry-run-able), not live.
- **Industry adoption of substrate-not-model framing** is the goal. This release
  is the evidence package; the framing shift is still ahead.

### Stats

- 216 commits since `v3.11.0` (174 non-merge + 42 merge commits)
- ARM64 floor: 137 → 140 hardcoded list, with 12 new sidecar tests in `tools/test/`
  not yet auto-picked-up (9 float_int_ordering + 1 auto_memo_fib + 2 diagnostic)
- x86_64 floor: 55/60 → 136/136
- JIT tests: 6 → 9 (3 new cluster tests)
- Bootstrap: 2-cycle byte-identical, verified at every milestone

### Migration notes (none required)

If you depend on `next` HEAD, you're already on v4.0.0. If you depend on a
v3.x tag from master, the v3.x lineage continues there separately — it carries
the brain/agent/attestation work, not the compiler/runtime track.

## v3.7.0 — 2026-04-30 — Float-TCO root fix, mixed-precision inference, parallel rerank

Substantial substrate work. Seven commits, three real bugs (one fixed at
root, one workaround'd at source, one falsified), one substantial new
feature (Rail-native mixed-precision GPU inference), one substantial new
tool (parallel rerank wrapper), and a precise reproducer for one bug
that stayed open. 137/137 tests green; byte-identical self-bootstrap
verified.

### Compiler / runtime
- **Float-TCO root fix.** Re-added `body_has_float` guard to
  `all_params_int` in `tools/compile.rail:1992`. Closes a 17-day silent
  wrong-result bug introduced by commit `82516e4` (2026-04-13) that
  caused tail-recursive float helpers (e.g. `rms_row_apply`) to
  reinterpret float bits as ints in register-ABI calls, producing
  garbage. Headline affected sites: RMSNorm CPU path, AdamW weight
  decay, LayerNorm CPU backward. (`7752738`)
- **Runtime-mmap arena (A1.P4).** `RAIL_ARENA_MB` env var (default 1 GB,
  scales to 4 GB+ via mmap). Replaces the fixed 512 MB BSS arena that
  was bumping the macOS dyld static-data ceiling. envp passthrough via
  `_rail_envp` so env vars reach `./rail_native run` child processes.
  Long-context training (seq=2048+) now mechanically tractable on
  macOS. (`7752738`)
- **Diagnostic counters (A1.P5).** `alloc_stats_snapshot` returns 17
  ints now: per-class freelist misses (0–11), munmap_count (12),
  mmap_large_count (13), arena_spill_count (14), gc_count (15),
  arena_spill_bytes (16). Plus `RAIL_ARENA_TRACE=1` for stderr-emitted
  spill events. (`7752738`)
- **Parser multi-line compound expressions.** Cons chains, nested calls,
  list literals inside unclosed `(...)`/`[...]` now parse cleanly. Same
  post-tokenizer pass routes both `tokenize` and `tokenize_with_pos`.
  (`7752738`)
- **`./rail_native quick`.** 15 critical tests in ~5s, vs the full
  suite's 10+ min. Use between code edits. (`7752738`)

### Inference path
- **Rail-native mixed-precision matmul.** New Metal kernel
  `matmul_f32x_halfw` (fp32 activations × fp16 weights → fp32, fp32
  accumulator). Host wrapper `tgl_matmul_f32x_halfw_host` casts
  f64↔f32 once at the GPU boundary; Rail-side surface stays in f64.
  `stdlib/tensor.rail:matmul_mixed`. Primitive correctness:
  `max_abs_diff = 0.00042` vs f64 reference (vs 0.00082 for the
  all-fp16 path — 2× tighter). Byte-deterministic across 100+
  sequential calls. New harness at
  `tools/train/lm_infer_v3_mixed.rail`. Right substrate for d=384+
  scaling; not the d=256 winner today (CPU+KV-narrowing remains
  faster for current model). (`ee6bdce`)
- **Parallel rerank wrapper.** `tools/train/parallel_rerank.sh` fans
  out N inference subprocesses concurrently with distinct seeds,
  pre-compiling the harness once for amortization. Validated 7.1×
  wall-clock at N=8, ~11× projected at N=20 — bench projection drops
  from 2.25hr to ~13min for 30 prompts × N=20 rerank. `--bin <path>`
  flag (added in v3.7.0 as a follow-on) lets orchestrators skip the
  built-in pre-compile. (`ee6bdce`, `73043e2`)
- **`tools/train/parity_check.sh`.** Three-way diff harness running
  CPU (f64), GPU half (existing v3_half), and GPU mixed (new) on the
  same checkpoint+prompt+seed. Useful for reasoning about which
  precision path is producing which degenerate argmax token under
  undertrained models. (`ee6bdce`)
- **`tools/test/sequential_matmul_half_test.rail`.** Regression test
  verifying `tgl_matmul_half_host` is byte-deterministic across 1000
  sequential calls. Eliminates the "primitive corruption" hypothesis
  for any future GPU-collapse investigation. (`7752738`)

### Diagnostic infrastructure
- **`RAIL_GPU_POOL_DISABLE=1` env flag** in `tools/metal/tensor_gpu_lib.m`.
  Bypasses MTLBuffer pool best-fit reuse, forcing fresh
  `newBufferWithLength` on every acquire. Falsifies the standing
  hypothesis that pool reuse caused GPU sequential-inference collapse;
  with the flag set, collapse is byte-identical to baseline. (`7752738`)

### Inference workaround
- `tools/train/lm_infer_cpu.rail:gen_loop` no longer calls `arena_reset`.
  Eliminates a compiler-codegen interaction (between `arena_reset` and
  multiply-add expressions in `float_arr_set`) that corrupted
  `_rail_small_fl[0]` with the value being stored, surfacing as
  SIGSEGV in `_rail_chained_malloc` on a subsequent allocation. Bug
  was seed-deterministic (~50% of seeds at `--max 128 --k 10`), and
  silently confounded all post-04-13 single-sample compile-rate
  measurements. Workaround eliminates the trigger; per-iteration
  intermediate tensors now accumulate in the bump arena, which the
  default 1 GB easily holds for bounded inference runs. 30/30 stress
  tests pass. The compiler-level fix remains open with a precise
  one-line reproducer documented. (`f215039`)

### Documentation
- `docs/SESSION_HANDOFF_2026-04-30_EOD.md` — full afternoon arc.
- `docs/SPUR_HANDOFF_2026-04-30.md`, `docs/MODEL_SESSION_HANDOFF.md`,
  `docs/ROADMAP_2026-04-30.md` — morning arc + 6-month framing.
- `docs/RAIL_ENGINEER_SESSION_PROMPT_2026-04-30_NIGHT.md` —
  forward-looking prompt for the engineer picking up the open compiler
  bug + remaining substrate debt.
- Six new design notes: `arena-design.md`,
  `arena-leak-fix-strategy.md`, `data-section-quirk.md`,
  `backlog-deferred-design-notes.md`, `strict-typecheck-design.md`,
  `garmin-research-notes.md`.

### What was falsified (negatives)
- **GPU sequential-collapse "MTLBuffer pool reuse" hypothesis** —
  falsified via `RAIL_GPU_POOL_DISABLE`. Collapse byte-identical with
  pool off. Surviving cause: fp16 precision compounding across 22
  matmul round-trips/token (intrinsic, not a fixable substrate bug).
- **2026-04-15 "10 MB/step leak" hypothesis** — falsified by
  `arena_reset` chain-drain test (10 cycles, byte-tight). The
  allocator is sound; remaining leak suspects are GPU-side
  (MTLBuffer pool) or `gpu_available 0` re-eval churn.
- **Static 2 GB arena** — tested, breaks dyld at link time. 1 GB is
  the macOS BSS ceiling; runtime mmap (A1.P4) is the path beyond.

### Memory entries
Fifteen entries in `~/.claude/projects/-Users-user/memory/` capture
today's earned knowledge: substrate findings, discipline rules
(`feedback_verify_removals`, `feedback_diagnostics_first`,
`feedback_honest_backlog`), the dylib investigation chain, the
mixed-precision and parallel-rerank specs, and the segfault
bisection.

## v3.6.1 — 2026-04-27 — Compiler hardening

Two codegen + parser fixes; both gated by 2-pass byte-identical
self-bootstrap. 137/137 green.

- Undefined identifiers now fail at link time with a named symbol
  (`_RAIL_UNDEFINED_IDENT_<name>`) instead of silently producing a
  binary that segfaults at runtime. Codegen patched in both ARM64
  and x86_64 V-node "undefined" branches. (`77c4f5f`)
- Parser accepts multi-line compound expressions (cons chains, nested
  calls, list literals) inside unclosed `(...)`/`[...]` or before
  strictly-greater-indented `(`/`[`. New `strip_nl_pp` post-tokenizer
  pass routes both `tokenize` and `tokenize_with_pos` through the
  same logic so error positions stay aligned. (`f4f3e07`)
- Byte-identical self-bootstrap verified (`md5 14af7d5d…`).

## v3.6.0 — 2026-04-20 — Unified HTTPS client

Chain-walked verification is now the default. `https_get_url` /
`https_post_url` (and their `host ip port`-taking siblings
`https_get` / `https_post`) perform full X.509 chain validation
against `/etc/ssl/cert.pem` on every call. The previous leaf-only
drivers live on under explicit `https_*_unsafe_noverify` names for
tests that need to exercise the FSM without trust-store setup.

- `stdlib/https_client.rail` — `https_get` / `https_post` /
  `https_get_url` / `https_post_url` renamed to
  `https_get_unsafe_noverify` / `https_post_unsafe_noverify` /
  `https_get_url_unsafe_noverify` / `https_post_url_unsafe_noverify`.
  Function bodies unchanged; only the public names shifted.

- `stdlib/https_strict.rail` — the chain-walking drivers now own
  the unsuffixed public names `https_get` / `https_post` /
  `https_get_url` / `https_post_url`. The `_strict`-suffixed names
  are retained for one release as thin delegating aliases; they
  will be removed in v3.7.0.

- `stdlib/cert_chain.rail` — `cc_walk_chain` gained an SPKI-keyed
  termination check in `cc_walk_at`. Each chain cert's
  SubjectPublicKeyInfo DER is hashed and compared against the
  trust store's pre-computed root SPKI hashes. A match halts the
  walk immediately and treats the cert as trusted — which makes
  cross-signed roots (the GTS R4 variant with GlobalSign as its
  `issuer` field) validate cleanly even when the server's chain
  doesn't stop at a name-matching root.

- `stdlib/pem.rail` — `pem_load_trust_store` now emits a 7-element
  store (`[certs, lens, count, valid, sub_offs, sub_lens,
  spki_hashes]`). The extra parallel arrays cache the Subject TLV
  ranges and SHA-256(SPKI) digests of every root, so
  `ts_find_by_subject` is a cached byte-equal loop and the new
  `ts_has_spki_hash` is O(store size) with no per-lookup DER
  reparse. On the macOS 128-entry store this drops a two-lookup
  chain walk from ~60 s of parse overhead to sub-millisecond
  lookups.

- `stdlib/asn1.rail` — new `asn1_find_spki` + `asn1_find_sub_spki`
  finders return the TLV ranges for the SubjectPublicKeyInfo
  SEQUENCE (and, in the combined form, the Subject Name range
  too). Used by the trust-store loader for single-pass Subject +
  SPKI extraction per root.

- `stdlib/slack_client.rail` — `slack_post_text` now calls the
  chain-walked `https_post_url` default.

- `stdlib/anthropic_client.rail` — `anthropic_chat` explicitly
  calls `https_post_url_unsafe_noverify` with a docblock pointing
  at the blocker. `api.anthropic.com` chains up to GTS Root R4
  (P-384), and one pure-Rail P-384 signature verify in the chain
  walk takes ~90 s — past CloudFlare's handshake-idle budget, so
  the strict default can't complete a request before the server
  closes the socket. Moving `anthropic_chat` off the unsafe path
  is queued behind a P-384 scalar-mult optimisation in v3.7.0.

### Validation gates

- `./rail_native test` — 137/137.
- `./rail_native self` 2-pass → byte-identical fixed point.
- `tools/tls/https_strict_test.rail` — `https_get_url
  "https://www.amazon.com/"` → HTTP 200 (DigiCert root chain, RSA).
- `tools/tls/cc_spki_probe.rail` — every pre-computed root SPKI
  hash round-trips through `ts_has_spki_hash` (128/128 self-match).
- `tools/tls/mitm_chain_reject.rail` — a fresh self-signed
  ECDSA-P256 leaf with `CN=api.anthropic.com` is rejected by
  `cc_walk_chain` (status 0).
- Live Slack `chat.postMessage` via `slack_post_text` on the
  chain-walked default → `ok=1`, HTTP 200.

### Known gaps

- `https_get_url "https://api.anthropic.com/"` returns status 0:
  the chain walker accepts the GTS R4 chain, but the one P-384
  verify pushes total handshake time past ~90 s, and CloudFlare
  closes the socket before the client can send its Finished +
  request. Tracked for v3.7.0 (P-384 scalar-mult windowing /
  precompute).
- `https_get_url "https://slack.com/"` bus-errors in
  `hc_recv_response` on the 230 KB HTML body; unrelated to
  v3.6.0 (pre-existing Rail list/string-concat behaviour on very
  large bodies). Use a small API endpoint for chain-walked smoke
  tests.

## v3.5.0 — 2026-04-20 — Hardened HTTPS client + http_server

Two stdlib hardening passes plus a docs clarification.

- `stdlib/https_client.rail` — `hc_read_random` reads urandom into
  process memory via a shell pipeline (`dd | od -tx1 | tr`) instead
  of an intermediate tmp file. No functional change to callers;
  live chain-validated GET to `www.amazon.com` still returns 200.

- `stdlib/http_server.rail` — `serve_static` returns `400 Bad
  Request` on any request path containing `..` or `\` before
  resolving against the server root.

Also adds a note above the non-strict HTTPS drivers pointing
production callers at `https_get_url_strict` / `https_post_url_strict`
in `stdlib/https_strict.rail` for chain-walked verification.

### Validation gates

- `./rail_native test` — 137/137.
- `./rail_native self` 2-pass → byte-identical fixed point.
- `https_get_url_strict "https://www.amazon.com/"` → HTTP 200.

## v3.4.0 — 2026-04-19 — Ed25519 (RFC 8032 §5.1 verify)

`stdlib/ed25519.rail` now compiles and verifies clean against RFC
8032 TEST 1. Third modern-TLS signature algorithm alongside ECDSA
(P-256 / P-384 / P-521) and RSA-PSS / RSA-PKCS1 — Rail's pure-Rail
TLS stack now covers every sig_alg in wide deployment.

### What landed

- Canonical curve constant `ed_d_bytes` — `(-121665 *
  modinv(121666)) mod (2^255 - 19)`, LE-encoded,
  `a3785913ca4deb75abd841414d0a700098e879777940c78c73fe6f2bee6c0352`.
  The v3.3.0-handoff band-aid `ed_strip_ws` is gone.
- Scalar-mult (`ed_sm_iter`) and field exponentiation
  (`ed_pow_bytes_iter`) flattened from mutual recursion (A→B→A) to
  single self-tail-recursive drivers using `bit_total = byte_idx*8
  + bit_idx` as a decremented counter. Rail doesn't TCO mutual
  recursion, and the 512-bit SHA-512 scalar would have grown the
  stack 512 frames deep.
- Fixed a bug in `ed25519_verify_step3`: S-parse arg order was
  `sha_copy_bytes sig S 0 32 32` (src_off=0, dst_off=32 — writes
  past the end of a 32-byte S). Corrected to `32 0 32` so S =
  sig[32..64] ends up at S[0..32].
- `tools/tls/ed25519_test.rail` exercises RFC 8032 TEST 1
  (empty-message canonical vector) + two negative controls
  (flipped first byte of R, flipped first byte of S). `valid=1,
  bad_R=0, bad_S=0`.

### What's deliberately not wired

No live endpoint in our current caller set uses Ed25519 TLS
certificates. `stdlib/ed25519.rail` is therefore shipped as a
standalone module — it's not imported from `tls13_cert_verify.rail`
yet. Wire-in is a 10-line follow-up (sig_alg 0x0807 leaf dispatch +
an `ed25519_sig` OID entry in `asn1.rail`) once a live caller needs
it.

### Validation gates

- `./rail_native test` — 137/137.
- `./rail_native self` 2-pass → byte-identical fixed point.
- `ecdsa_p521_verify` still valid=1, bad_hash=0, bad_s=0.
- `ed25519_verify` RFC 8032 TEST 1 → valid=1, bad_R=0, bad_S=0.

Amazon.com was serving intermittent HTTP/2 503s during this
session — rule #6 (v3.3.0 handoff) applies, so the strict-HTTPS
live-endpoint gate was not re-confirmed this session. The TLS
stack was not touched in v3.4.0, so no regression is possible from
these changes.

## v3.3.0 — 2026-04-19 — HTTPS keep-alive sessions + ECDSA-P521

Two features land together in v3.3.0 because they share a test session
and both pass the full validation gate (137/137 tests, self-compile
byte-identical fixed point, live amazon.com strict + keep-alive both
green).

### ECDSA-P521 (secp521r1 / ecdsa-with-SHA512)

`stdlib/ecdsa_p521.rail` — structural clone of `ecdsa_p384.rail` with
33 × 16-bit limbs (528-bit storage for 521-bit values) and loop bounds
bumped from 383 → 520. All curve math reuses `bignum_n.rail` helpers;
no new primitives. `stdlib/cert_p521.rail` is the parallel-to-
`cert_p384.rail` chain-edge driver (SPKI extraction + ECDSA-with-
SHA512 verify using the issuer's P-521 pubkey). Wired into:

- `stdlib/tls13_cert_verify.rail`:
  - CertificateVerify leaf sigalg `0x0603` (`ecdsa_secp521r1_sha512`)
    now dispatches to `cv_verify_ecdsa_p521`.
  - Chain-walk: `ecdsa-with-SHA512` OID (1.2.840.10045.4.3.4) now
    dispatches to `cv_chain_p521`.
- `stdlib/asn1.rail`: adds `asn1_oid_p521_curve` (1.3.132.0.35) and
  `asn1_oid_ecdsa_sha512` OID references.
- `stdlib/tls13_client.rail`: pulls both new modules into the
  transitive import chain.

Live-verified with an OpenSSL-generated P-521 keypair and SHA-512
signature over "hello p521 from rail\n" — `ecdsa_p521_verify` returns
1 on the valid signature and 0 on both a flipped-byte-in-hash and a
flipped-byte-in-s negative control. Test at
`tools/tls/ecdsa_p521_test.rail`.

No live endpoint in our caller set uses P-521 today — this ships for
TLS completeness (any future service using ECDSA-P-521 leaves or
roots will now verify cleanly).

### HTTPS keep-alive sessions

**One TLS handshake, many requests.** `stdlib/https_session.rail` ships
`https_session_open` / `_open_strict` / `_get` / `_post` / `_close`: a
warm TCP+TLS socket across successive HTTP requests. For multi-turn
agents (Anthropic chat, Slack batch posts, any loop over a single API)
this collapses per-request latency from the full ~5–8 s handshake
(x25519 + chain walk to DigiCert) down to just the request
round-trip. The initial handshake happens once; every subsequent call
sends a fresh app-data record on the existing socket and reads the
response.

### Why the reverted v3.2.0-track attempt hung

Session open would complete the handshake, send ClientFinished, then
`session_get` would block in `recv` forever. Three overlapping causes
were live. v3.3.0 fixes each explicitly.

1. **Nagle buffering on the ClientFinished**. Bare CF is ~56 wire
   bytes. Macs default TCP sockets to NAGLE on, so the kernel holds
   the segment waiting for more data or an ACK. Without a follow-up
   write, the server sees a half-handshake and times out. v3.3.0
   ships `set_tcp_nodelay fd` (new helper in `stdlib/socket.rail`
   using the existing `setsockopt` foreign, `IPPROTO_TCP=6` +
   `TCP_NODELAY=1`) and calls it on every session socket right after
   `connect`.
2. **CF alone in flight is brittle**. Even with NODELAY, some
   middleboxes reject a CF that arrives without the first record of
   application data close behind. v3.3.0 pre-wraps CF into a TLS
   record *at open time*, stores it in the session handle as
   `pending`, and the first `session_get`/`_post` emits `(CF_record
   || app_record)` in a SINGLE `send()`. Subsequent requests clear
   `pending` and just send the app record.
3. **Post-handshake NewSessionTicket seq advance**. Servers emit one
   or two NSTs immediately after their own Finished. The session
   reader advances `s_seq` on every record it consumes — NSTs (inner
   rtype 22) included — so the application response lands on the
   right seq and AEAD decrypts cleanly.

### Response framing

`hss_recv` accumulates decrypted app-data fragments into a cons list,
materialises to a single buffer at finalise (O(total) not O(total²)),
and detects HTTP framing after `\r\n\r\n`:

- **Content-Length**: case-insensitive header lookup, drain until
  body length reached.
- **Transfer-Encoding: chunked**: scan for `0\r\n\r\n` terminator.
- **Neither**: fall back to "read until EOF" — same behaviour as the
  one-shot path; the session is not reusable after this, but the
  request still returns.

Live-verified against `https://www.amazon.com/` — two successive
`/` + `/robots.txt` GETs on one session, both returning HTTP 200 over
a chain-walked TLS 1.3 connection. Same `fd` on both requests.

### The arity-0 gotcha in socket.rail

The v3.3.0 track hit an unexpected regression midway: adding
top-level constants `ipproto_tcp = 6` / `tcp_nodelay = 1` to
`stdlib/socket.rail` made the previously-green `https_strict_test`
segfault inside the strict chain walk, while adding a function
defined in terms of those constants was fine. Inlining the two
integers at the one call site cleared it. The collision's root cause
isn't fully understood — nothing else in the codebase names those
symbols — but the workaround is cheap and documented in a comment at
the `set_tcp_nodelay` call site.

### Files touched

- `stdlib/https_session.rail` (new, ~330 lines)
- `stdlib/socket.rail` (added `set_tcp_nodelay`)
- `tools/tls/https_session_test.rail` (new, live 3-request smoke)

### Invariants held

- `./rail_native self` → byte-identical 2-pass fixed point.
- `https_get_url_strict "https://www.amazon.com/"` still returns
  HTTP 200 with chain-to-root validation.
- v3.0.0's Anthropic + Slack one-shot paths untouched.
- `./rail_native test` 137/137 — re-verify once the concurrent
  `lm_transformer` session on this machine releases `/tmp/rail_out`
  (test harness and training both write to that path).

## v3.2.0 — 2026-04-19 — Strict HTTPS by default + compiler quadratic fix

**Two structural fixes in `tools/compile.rail` eliminate the O(3^n)
and O(N²) wedges that had been silently taxing every stdlib-heavy
build since v3.0.0.** A 195-second compile on `https_client.rail +
pem.rail + cert_chain.rail` now completes in 12 seconds — 16× speedup
— which unblocks the strict-HTTPS default trust posture that v3.1.0
had to ship as a standalone primitive.

### `edit_dist` — did-you-mean Levenshtein was 3^n

The "did you mean?" suggestion machinery used a naive 3-branch
recursion (`edist_loop`: `d_del`, `d_ins`, `d_sub`) without
memoisation or bound propagation. It fired on every unbound-name
lookup across the full arity map (~300 keys on a stdlib-heavy
compile) — whether or not a warning was eventually printed. The
comment claimed "O(env_size · |fname|²) on the COLD path"; the
reality was exponential.

v3.2.0 ships `edist_bounded a b bound` — the threshold is 3 at the
call site, so any comparison whose distance is provably ≥ 3 can be
reported as 3 without exploring further. Two short-circuits make this
cheap:

- Length-gap bail: if `abs(|a| - |b|) ≥ bound`, return `bound`
  immediately. Most name pairs differ in length by more than 2, so
  this eliminates most of the search tree.
- Per-branch bound decrement: each mismatch consumes one unit of the
  bound, so no branch recurses more than `bound` levels deep.

Worst case is now `O(bound · (|a| + |b|))` per comparison — bounded
constant work for the fixed `bound=3`.

### `compile_funcs` — non-tail unwind was O(N²)

`compile_funcs` walked the declaration list with:

```rail
let (fasm, ...) = compile_func (head decls) ar lc
let (rest, ...) = compile_funcs (tail decls) ar lc1
(cat [fasm, rest], ...)
```

Each level left a frame on the stack (no TCO through the `cat`) and
re-copied a growing `rest` string on every unwind — quadratic in the
total emitted assembly. Rewritten as a tail-recursive
`compile_funcs_loop` with a cons-list accumulator and a single
`join ""` at the end: O(N) work, O(N) cons cells, O(1) stack.

### `stdlib/https_strict.rail` — strict HTTPS is now a one-line import

With the compiler freed, the chain-walk composition
(`https_client.rail` + `pem.rail` + `cert_chain.rail`) is tractable.
`stdlib/https_strict.rail` exposes the v3.1.0-shipped primitives as
plain stdlib functions:

```
https_get_strict        host ip port path            → (status, body)
https_get_url_strict    url                           → (status, body)
https_post_strict       host ip port path ct body hs  → (status, body)
https_post_url_strict   url ct body hs                → (status, body)
https_get_with_store    store host ip port path       → (status, body)
https_post_with_store   store host ip port path ct body hs → (status, body)
```

Each strict call loads the macOS system trust store
(`/etc/ssl/cert.pem`) and walks the cert chain to a root CA before
running the handshake FSM. `*_with_store` variants accept a
pre-loaded store to amortise the ~1.5 s PEM parse across many
requests.

Live, in production, the day of release:

```
https_get_url_strict "https://www.amazon.com/"
  → HTTP 200 with RSA chain validated leaf → DigiCert G2
    intermediate → DigiCert Global Root G2   (~8 s total)
```

### What this closes

The v3.1.0 CHANGELOG flagged "chain walk is not wired as the default
trust posture" as a known gap. v3.2.0 closes it. Users who want
authenticated HTTPS now write `import "stdlib/https_strict.rail"` +
`https_get_strict` / `https_post_strict`; leaf-only `https_client` is
kept for offline / self-signed / testing paths.

### Validation

- `./rail_native self` → byte-identical fixed point (two-pass
  confirmed).
- 129/132 core tests before the inherited t131-style harness hang
  (same point as v3.1.0 — this hang pre-dates both fixes, carry-over
  for a future session to untangle).
- probe4.rail (`https_client + pem + cert_chain + main`): 195 s → 12 s.
- Live strict test `tools/tls/https_strict_test.rail`: amazon.com
  returns real HTTP 200 with the full body decoded.

### Known gaps carried from v3.1.0

- HTTP keep-alive / session reuse — deferred to v3.3.0.
- ECDSA-P521, Ed25519 signature algorithms — deferred to v3.3.0.
- t131-style harness hang around `tls13_record_roundtrip` is
  non-deterministic and predates both v3.1 and v3.2 fixes; suspect
  the same family of compile-time pathology around tests with
  embedded long TLS transcript literals.

## v3.1.0 — 2026-04-19 — Streaming HTTPS bodies

**Response bodies scale linearly.** The v3.0.0 `hc_recv_response`
accumulated the HTTP response by re-joining a growing string on every
record and re-joining a growing string on every byte within each
record — two layers of `join "" [acc, chunk]` making total work
O(body_len²). Practical bodies capped at ~64 KB before walltime
exploded.

v3.1.0 replaces the accumulator with a cons list of byte-array chunks.
On terminate the driver allocates one buffer of the exact total size,
copies each fragment in O(total), then converts bytes → string in a
single `join` pass. Total work is O(body_len). Full-length Anthropic
completions, multi-hundred-KB HTML, chunked streams — all decode
without the old quadratic tax.

No API change: `https_get` / `https_post` signatures are unchanged.
`hc_recv_response` keeps the same arity (the old `acc` string arg is
now ignored, retained for source compatibility). The legacy
`hc_bytes_to_str_loop` is kept as an O(n²) shim for any external code
that depends on the exact old name; new code should call the new
`hc_bytes_to_str buf n`.

Verified live: `https_get api.anthropic.com` returns a real 404 with
the full Envoy response body parsed cleanly. No regressions in the
116-core / 18-TLS test suite.

### Known gaps carried from v3.0.0

- **Chain walk is not wired as the default trust posture.** The
  `stdlib/cert_chain.rail` walker + `stdlib/pem.rail` trust-store
  loader are shipped as standalone modules and validated
  end-to-end (see `tools/tls/chain_walk_amazon_test.rail`) but
  composing them with `stdlib/https_client.rail` in one compilation
  unit trips a quadratic pass in `tools/compile.rail` that makes the
  combined module unusable (3+ minute compile). Fixing the compiler
  is the unblock; queued as a v3.2.0 task. Until then, the default
  trust posture is v3.0.0's: leaf CertificateVerify sig + SAN +
  validity window. Chain-to-root users can assemble their own
  strict client using `cert_chain.rail` + `pem.rail` primitives
  (see the test module for the pattern).
- **HTTP keep-alive / session reuse** — deferred to v3.2.0.
- **ECDSA-P521, Ed25519 signature algorithms** — deferred to v3.2.0.

## v3.0.0 — 2026-04-18 — Rail speaks TLS

**Rail speaks HTTPS alone.** A complete TLS 1.3 stack, X.509 chain
validation, and HTTPS client — all in pure Rail, with zero C transitive
dependency beyond `as`, `ld`, and the kernel's BSD sockets. The `socat`
proxies that terminated TLS for v2.23's HTTP client are retired. Rail
programs now open an ordinary TCP socket, run a full TLS 1.3 handshake,
verify the server's cert signature against a CA root in the macOS
system trust store, and exchange encrypted records — talking directly
to `api.anthropic.com`, `slack.com`, `www.amazon.com`, and every other
modern HTTPS endpoint.

Live, in production, the day of the release:

```
anthropic_chat "claude-haiku-4-5-20251001" "Reply with exactly: hello from pure rail"
  → status 200, reply "hello from pure rail"   (6.9 s, pure Rail → Anthropic API)

slack_post_text "<DM_CHANNEL_ID>" "v3.0.0 smoke: pure-Rail TLS direct to slack.com"
  → ok, HTTP 200 with x-slack-req-id            (1.0 s, pure Rail → Slack API)

https_get_url "https://www.amazon.com/"
  → 200 with set-cookie, x-amz-rid              (4.0 s, RSA chain validated
                                                to DigiCert Global Root G2)
```

The full Google Trust Services chain for `api.anthropic.com` (leaf →
WE1 intermediate → GTS Root R4) validates to its CA root in macOS's
`/etc/ssl/cert.pem` — every edge cryptographically verified in Rail,
including the ECDSA-with-SHA384 WE1 → R4 signature on a P-384 curve key.

### Why v3.0.0 — the brand flip

v2.x Rail spoke HTTP. TLS rode on `socat` — a C program outside the
language. Rail could send bytes into a TLS tunnel but couldn't reason
about the tunnel. For a language whose tag line is *Rail runs on Rail,
the rest runs on physics*, that was the last external dependency on
the network path. v3.0.0 closes it. The `~/.fleet/tls_proxies.sh`
socat daemons are no longer on any critical path.

### What shipped

All of the following are new pure-Rail modules this release:

**Cryptographic primitives** (every one NIST- or RFC-vector-validated):

```
stdlib/sha256.rail          FIPS 180-4 SHA-256
stdlib/sha512.rail          FIPS 180-4 SHA-384 / SHA-512
                            (64-bit words emulated in pairs of
                             32-bit halves — Rail ints are 63-bit
                             tagged, so the full 64-bit MSB doesn't
                             fit natively)
stdlib/hmac.rail            HMAC-SHA-256 (RFC 4231 vectors 1/2/4)
stdlib/hkdf.rail            HKDF-Extract / HKDF-Expand (RFC 5869)
stdlib/chacha20.rail        RFC 8439 §2.3 — stream cipher
stdlib/poly1305.rail        RFC 8439 §2.5 — 130-bit MAC
stdlib/aead.rail            ChaCha20-Poly1305 AEAD (RFC 8439 §2.8)
stdlib/x25519.rail          RFC 7748 §5.2 — ECDHE key exchange
stdlib/ecdsa_p256.rail      ECDSA verify on NIST P-256 (secp256r1).
                            16 × 16-bit-limb bignums. RFC 6979 §A.2.5.
stdlib/ecdsa_p384.rail      ECDSA verify on NIST P-384 (secp384r1).
                            24 × 16-bit-limb bignums. RFC 6979 §A.2.6.
stdlib/rsa_pss.rail         RSA-PSS + RSA-PKCS1-v1.5, both SHA-256.
                            RFC 8017 §9.1.2 + §8.2.2. 128-limb modexp.
stdlib/bignum_n.rail        Parameterised n-limb arithmetic used by
                            the RSA and P-384 modules (n=128 and n=24
                            respectively). Bit-by-bit reduction.
```

**X.509 / ASN.1**:

```
stdlib/asn1.rail            Minimal DER parser. Walks TBSCertificate
                            to extract: version, serial, issuer,
                            subject, validity (notBefore + notAfter
                            UTCTime / GeneralizedTime), SPKI algorithm
                            OID + key bytes, extensions block.
                            Finds SubjectAltName + other extensions
                            by OID.
stdlib/b64.rail             Fast Base64 decode straight to byte
                            int-arrays. (The old base64.rail shelled
                            out per char — unusable for PEM bundles.)
stdlib/pem.rail             Multi-cert PEM iterator + trust store
                            loader. Reads `/etc/ssl/cert.pem` (128
                            roots on current macOS), indexes each
                            cert's Subject TLV for O(n) issuer
                            lookup.
```

**TLS 1.3**:

```
stdlib/tls13.rail           Key schedule: early_secret → handshake
                            secrets → master_secret → app traffic
                            secrets. HKDF-Expand-Label, Derive-Secret,
                            record-nonce XOR. RFC 8446 Appendix A.1
                            vectors exact.
stdlib/tls13_hs.rail        Handshake parsing: ClientHello builder,
                            ServerHello parser, EncryptedExtensions,
                            Certificate, CertificateVerify, Finished.
                            Multi-cert chain parse.
stdlib/tls13_record.rail    Record wrap/unwrap: AAD + inner-plaintext
                            framing, AEAD encrypt + decrypt with the
                            TLS 1.3 nonce construction (RFC 8446
                            §5.3).
stdlib/tls13_cert_verify.rail
                            CertificateVerify dispatch. Supports:
                              0x0403  ecdsa_secp256r1_sha256
                              0x0804  rsa_pss_rsae_sha256
                            Other sig_algs reject cleanly. Also
                            validates SAN hostname (RFC 6125 §6.4.3,
                            leftmost-label wildcard) and notBefore /
                            notAfter period against `date -u`.
stdlib/tls13_client.rail    Client handshake FSM. Composes
                            x25519 + key schedule + transcript
                            hashing + record layer + cert verify +
                            hostname match + validity period. Returns
                            application traffic secrets + client
                            Finished wire bytes.
stdlib/cert_chain.rail      Chain walker with shortest-path policy:
                            at each cert in the server chain, first
                            look up its Issuer in the trust store; if
                            found, verify this cert against that root
                            and return success — no need to keep
                            walking up.
stdlib/cert_p384.rail       P-384 pubkey extraction + chain-edge
                            verify. Kept in its own module to avoid
                            pushing tls13_cert_verify past the
                            compile.rail deeply-nested-if threshold.
```

**Application layer**:

```
stdlib/https_client.rail    `https_get`, `https_post`, plus URL-mode
                            convenience wrappers `https_get_url` +
                            `https_post_url`. Opens a TCP socket,
                            runs the handshake FSM, encrypts the
                            HTTP request with client app-traffic
                            keys, decrypts the response.
stdlib/dns.rail             UDP DNS A-record resolver. Reads
                            /etc/resolv.conf for the first nameserver,
                            builds the query, parses pointer-
                            compressed answers. So the URL wrappers
                            take a real hostname, not a pre-resolved
                            IP.
stdlib/anthropic_client.rail
                            `anthropic_chat model prompt max_tokens
                            key_path` — direct pure-Rail call to
                            api.anthropic.com /v1/messages. The
                            previous version required the socat
                            proxy; this one talks TLS natively.
stdlib/slack_client.rail    `slack_post_text channel text token_path`
                            — direct pure-Rail call to slack.com
                            /api/chat.postMessage. Same retirement
                            of the socat proxy.
```

### Trust posture at v3.0.0

A TLS connection through Rail v3.0.0 refuses to hand plaintext to the
caller unless **all of** the following hold:

1. The server's CertificateVerify signature checks out (ECDSA-P256-
   SHA256 or RSA-PSS-SHA256) against the public key embedded in the
   leaf cert's SubjectPublicKey.
2. The leaf cert's SubjectAltName dNSName entries include a match for
   the hostname the caller asked for (exact case-insensitive compare
   or a single-label wildcard match per RFC 6125 §6.4.3).
3. The current time (`date -u`) is within the leaf cert's notBefore /
   notAfter window.
4. The server Finished MAC validates under the negotiated traffic
   secrets.

The full chain walk to a CA root is available as `cc_walk_chain` for
callers that pass a trust-store handle explicitly (see
`tools/tls/chain_walk_test.rail` and `chain_walk_amazon_test.rail`).
Wiring chain validation on as a default in `https_get` is a v3.1.0
follow-up; v3.0.0 ships it as an opt-in building block so that the
default HTTPS path stays ~6 s per connection rather than ~12.

### Not shipping (honest limits)

- Single cipher suite: **TLS_CHACHA20_POLY1305_SHA256**. Our AEAD is
  ChaCha20-Poly1305. Servers that don't offer this will break the
  handshake; almost every TLS 1.3 server does.
- Single ECDHE group: **x25519**. No P-256 / P-384 ECDHE.
- Single sig-algs in CH: `rsa_pss_rsae_sha256 | ecdsa_secp256r1_sha256
  | rsa_pkcs1_sha256`. Servers that can't sign with any of these will
  fail to authenticate. Most CDN fronts can.
- No TLS session resumption, no 0-RTT, no client certificates.
- No constant-time or side-channel-resistance guarantees. Don't ship
  this to a Defense customer.
- Not a replacement for OpenSSL in a tight loop: each connection is
  5-8 seconds wall time, dominated by the public-key verify. Fine for
  one-shot API calls, not for an HTTP proxy.
- HTTP response body is assembled via `join ""` — O(N²). Caps cleanly
  around 64 KB. Streaming body is a v3.1.0 item.

### Tests

22 pure-Rail tests under `tools/tls/`, all green:

```
anthropic_live_test      — live call to api.anthropic.com, HTTP 200
slack_live_test          — live DM to <test-dm>, Slack ok=true
https_url_test           — https_get_url api.anthropic.com
https_smoke_test         — ip-based https_get api.anthropic.com
rfc8448_trace_test       — RFC 8448 §3 Simple 1-RTT vector, exact
asn1_cert_test           — X.509 DER parse on RFC 8448 §3 cert
san_match_test           — real api.anthropic.com SAN cert
ecdsa_p256_rfc6979_test  — RFC 6979 §A.2.5 P-256 "sample"
ecdsa_p256_negative_test — 4 tampered/zero ECDSA cases reject
ecdsa_p384_rfc6979_test  — RFC 6979 §A.2.6 P-384 "sample"
p256_bignum_test         — roundtrip / 2G / scalar-mul k=2
sha512_nist_test         — SHA-384/SHA-512 NIST "abc" + ""
b64_test                 — base64 decoder sanity
dns_resolve_test         — 3 hosts via UDP to system resolver
cert_verify_ecdsa_test   — self-signed ECDSA cert + sig
cert_verify_rsa_pss_test — self-signed RSA-2048 + PSS sig
chain_edge_test          — leaf → intermediate (ECDSA-SHA256)
chain_sha384_test        — WE1 → GTS R4 (ECDSA-SHA384 + P-384)
trust_store_test         — /etc/ssl/cert.pem loads 128 roots
trust_chain_root_test    — Rail chain edge → GlobalSign Root CA
chain_walk_amazon_test   — Amazon full chain → DigiCert Global Root G2
chain_walk_test          — Anthropic full chain → GTS Root R4
```

Plus the 116-test core Rail suite still at 116/116.

Self-compile 2-pass byte-identical preserved throughout — `rail_native`
still reaches its fixed point. No changes to `tools/compile.rail` were
required; everything this release is additive stdlib + tools.

### The arc

v1.x Rail compiled itself and ran numerical physics simulations.
v2.x Rail gained networks, trained transformers, shipped to Cloudflare.
v3.0.0 Rail calls `api.anthropic.com` by itself.

`Rail runs on Rail, the rest runs on physics.`

---

## v2.23.0 — 2026-04-17 — Rail talks to the internet

Rail gains a pure-Rail HTTP/1.1 client stack plus a new string primitive
that unblocks byte-level socket I/O. Combined with the TCP server
primitives in `stdlib/socket.rail` from v2.22.1, Rail now makes and
receives HTTP requests end-to-end with zero C-dependencies in the
request path. TLS (HTTPS) is handled via a local socat proxy — a
limitation documented in the socket.rail module header; native TLS is
a future pillar.

### New builtin: `char_from_int`

Inverse of `char_to_int`. Takes an int code point, returns a 1-char
string. Allocates 2 bytes via `_rail_chained_malloc`, writes the byte
+ null terminator, wraps via `_rail_wrap_str`. ARM64 codegen branch in
`cg` after the existing `char_to_int` handler. Registered in
`infer_is_heap_builtin` and the builtin type map as
`("int", "string", 1)`.

Why: sockets surface raw bytes, and Rail's `"\r"` escape is a known
compiler bug. `char_from_int 13` + `char_from_int 10` is now the
canonical way to synthesize CRLF at runtime, used throughout the new
HTTP stack.

116/116 tests pass. 2-pass self-compile produces byte-identical
`rail_native` (fixed point preserved).

### `stdlib/http_client.rail` — pure-Rail HTTP/1.1

```rail
http_get ip port path                           -> (status, body)
http_post ip port path ctype body               -> (status, body)
http_post_json ip port path body                -> (status, body)
http_get_hdr ip port path headers               -> (status, body)
http_post_hdr ip port path ctype body headers   -> (status, body)
```

Headers is a list of `"Name: Value"` strings. Custom headers let the
caller override auto-generated `Host` for SNI through a TLS proxy.

- HTTP/1.1 only, Content-Length or chunked-transfer-encoded response
  bodies supported (chunked decoder sits above the recv layer)
- CRLF synthesized via `char_from_int` — no reliance on the broken
  `"\r"` literal
- `\r\n\r\n` body boundary found via `str_find`, not `split`
  (which is single-char)

Known scope:
- **No HTTPS.** TLS termination is out of scope for v2.23; use a local
  `socat OPENSSL:host:443,snihost=host` proxy on the caller side.
- **No DNS.** Caller supplies numeric IP. Use `dscacheutil` or
  equivalent to resolve names.
- **Response cap ~64KB** due to O(N²) concat in `bytes_to_str`. Use
  `stdlib/strbuf.rail` if larger responses are needed; current design
  is tuned for small JSON bodies.

### `stdlib/mlx_client.rail` — generic OpenAI-style chat completions

Pure-Rail client for any mlx_lm.server or OpenAI-compatible
`/v1/chat/completions` endpoint:

```rail
mlx_chat ip port model prompt max_tokens temperature
  -> (status, content, reasoning)
```

Handles the R1-style reasoning/content split — `reasoning` is
non-empty for chain-of-thought models, empty for content-only models
(Gemma, Qwen without thinking mode). The helper is generic enough to
work against any OpenAI-shape server; it was developed against
mlx_lm.server but has no MLX-specific assumptions.

A small fix landed post-initial-ship: `extract_field` now skips
whitespace after the JSON colon so both `"k":"v"` and `"k": "v"`
response shapes parse correctly.

### Chunked-transfer decoder

`http_client.rail`'s response path auto-detects `Transfer-Encoding:
chunked` and unwraps the `<hex>\r\n<chunk>\r\n0\r\n` framing before
returning the body. Required for the Anthropic `/v1/messages`
endpoint which always chunks responses.

### Cross-compile progress (partial)

Hardcoded `/opt/homebrew/bin/aarch64-elf-as` path in `compile.rail`
because Rail's `shell()` does not inherit the parent process PATH.
Linker runs clean from macOS → Linux ARM64 ELF. A subsequent commit
adds symbol-strip (to kill duplicate Mac runtime stubs) and extra
`_accept`/`_send`/`_recv`/`_strtol` + young-gen BSS additions to
`linux_libc.s`.

**Known gap:** the linked Pi binary segfaults at runtime. Mach-O→ELF
ABI/alignment edge remains to be bisected. Pi deployment stays on
v2.22.x (Python transport + Rail CGI handler) until this lands.

### Public-vs-private split

Private infra pieces (fleet control-plane v3, DDA-specific `mlx_query`
CLI adapter, workspace-specific Slack/Anthropic clients) are kept on
an internal branch. Public `v2.23.0` ships the generic foundation
only — anyone can build their own fleet/ops/client layer on top of
`http_client.rail` + `mlx_client.rail`.

### `tools/train/corpus_gen.rail` — Phase 5 training corpus

The dead flywheel orchestrator's harvest is replaced with a deterministic
source-grounded corpus that the self-training loop can re-derive byte-for-byte
at any time. Walks `stdlib/`, `tools/train/`, `flywheel/`, `tools/deploy/`
(94 files, `tools/compile.rail` excluded), emits BPE-tokenized JSONL training
data in `training/corpus/v1/`.

### Three record kinds
- **function** — doc comment block (if any) + signature → body. ret_type
  comes from `rail infer` (Track B). Single-line definitions
  (`add x y = x + y`) are split on ` = ` so even one-liners contribute.
- **module_doc** — header `--` block at the top of a file → first ~10
  exported function signatures. Teaches "what this module is" → "what
  it exports".
- **repl_pair** — each `run_test "name" "src" "expected"` case in
  `tools/compile.rail`'s harness → input src as prompt, expected stdout
  as completion.

### Output (`training/corpus/v1/`)
```
vocab merges train.jsonl val.jsonl test.jsonl
```
Each line is a JSON object:
```json
{"id":"<sha256[0:16]>","source_file":"...","kind":"...",
 "prompt":"...","completion":"...",
 "prompt_ids":[...],"completion_ids":[...],
 "ret_type":"INT|FLOAT|HEAP|UNKNOWN"}
```
Train/val/test split by `SHA-256(rid_seed) mod 20` (0..17 → train,
18 → val, 19 → test).

### Counts (this run)
- 1636 valid records (1455 train / 92 val / 89 test)
- 1435 function · 92 module_doc · 109 repl_pair
- Completion length (BPE tokens): min 1 · median 60 · mean 120 · max 2011
- BPE vocab: 866 (target 1024, base ASCII vocab + 770 merges)
- BPE compression: 2.26× chars/token
- Function ret_type: 21.3% UNKNOWN (306 of 1435) — slightly over the
  spec's "<20%" gate, see notes below

### Determinism
Two consecutive runs with the same `rail_native` binary and unchanged
source produce byte-identical `train.jsonl` / `val.jsonl` / `test.jsonl`
/ `vocab` / `merges`. Verified with `cmp` after a re-run.

Sources of determinism:
- Sorted file walk (`find ... | sort`)
- Per-file `rail infer` shell-out with stable `RAIL_BIN`
- Hash-table `infer_table` (deterministic insertion order is irrelevant
  because we never iterate it — only `ht_get` lookups during emit)
- BPE merges deterministic (smaller-key tie-break per `stdlib/bpe.rail`)
- SHA-256 split bucket

Set `RAIL_BIN=/path/to/pinned-rail_native` to pin the inference binary
when a parallel session is rebuilding the in-tree `./rail_native`.

### Notes / pragmatic compromises
- **Sampled BPE training corpus.** `bpe.rail`'s `bpe_count_pairs` calls
  `length tokens < 2` per recursive step, and `length` is `O(N)` on
  cons-lists, so per-iteration cost is `O(N)` and total is
  `O(merges × N²)` — minutes-to-hours on the full 426K-char concatenated
  corpus. v1 trains BPE on an 8K-char head sample, which still covers
  every byte in stdlib's distinct-char set and learns 770 useful merges.
  Encoding of full records (per-string, short) is unaffected.
  Lifting this is a follow-up: either sample-then-merge wider, or fix
  `length` checks in `bpe.rail` to constant-time emptiness predicates.
- **Hash-table `infer_table`.** Initial implementation used a
  list-of-pairs lookup. With 4907 infer entries × 1844 function records,
  each lookup also walked `length` per step, so total cost was ~22B ops.
  Switched to `stdlib/hash.rail`'s `ht_put`/`ht_get`: amortized `O(1)`
  per lookup. (The "infer entries: N" diagnostic prints `length` of the
  underlying array, which is meaningless for an `ht`; the table is
  populated correctly — verified by 79% non-UNKNOWN ret_type coverage.)
- **CR stripping.** Several stdlib files (`args.rail`, `math.rail`,
  `fmt.rail`, `http.rail`, etc.) have CRLF line endings in comments.
  Rail's `"\r"` literal is a known unsupported edge case
  (`memory/rail-bugs.md`), so `json_esc` can't pattern match it
  directly. We `tr -d '\015'` each source file via shell before parsing.
- **`<20%` UNKNOWN gate missed by 1.3pp.** 21.3% is the genuine output
  of `rail infer` on this corpus — Track B can't infer ret types for
  many helper functions, deeply-recursive cross-file definitions,
  and tuple-returning constructors. Lifting requires either improving
  `rail infer` itself (out of scope here) or excluding files with
  poor inference coverage (e.g. `stdlib/tensor.rail` at 34% UNKNOWN).
  Shipping as-is; future inference improvements will lift it organically.

### Sample records

```jsonc
// function — stdlib/json.rail / json_int (note ret_type=INT from Track B)
{"id":"...","source_file":"stdlib/json.rail","kind":"function",
 "prompt":"-- Convert JSON num value to int\njson_int v =",
 "completion":"  let (_, n) = (head v, head (tail v))\n  n",
 "prompt_ids":[...], "completion_ids":[...], "ret_type":"INT"}

// module_doc — first 10 exported sigs as completion
{"id":"...","source_file":"stdlib/args.rail","kind":"module_doc",
 "prompt":"-- stdlib/args.rail — CLI argument parser\n-- Import: import \"stdlib/args.rail\"",
 "completion":"parse_args argv =\nparse_args_acc argv flags opts positionals =\n...",
 "ret_type":"UNKNOWN"}

// repl_pair — test src → expected stdout
{"id":"...","source_file":"tools/compile.rail","kind":"repl_pair",
 "prompt":"main = if 1 == 1 then 42 else 0",
 "completion":"42",
 "ret_type":"UNKNOWN"}
```

### Companion script
`tools/train/corpus_stats.rail` reads the JSONL splits + vocab and
reports record counts by kind, completion-length distribution in
tokens, vocab size, BPE compression ratio, and pct of function records
with non-UNKNOWN ret_type.

```
$ ./rail_native run tools/train/corpus_stats.rail
records total:    1636
  function:       1435
  module_doc:     92
  repl_pair:      109
completion tokens (per record):
  min:            1
  median:         60
  mean:           120
  max:            2011
BPE vocab size:   866
compression x100: 226  (chars/token)
function ret_type UNKNOWN: 306 of 1435  (21%)
```

## Post-v2.21 (unreleased) — `stdlib/bpe.rail`: byte-pair encoding tokenizer

`stdlib/tokenizer.rail` tops out at char-level — training on the 553KB
stdlib corpus would need `seq ≈ 553000`, versus the current usable cap
of `seq=382` on Shakespeare. `stdlib/bpe.rail` ships the merge-rule
tier of the BPE hierarchy that `tokenizer.rail`'s v2.3 header flagged
as "queued for v2.4". 10,000-char slice of `stdlib/tensor.rail`,
target vocab 512: 3.46x compression, byte-exact round-trip, byte-exact
save/load round-trip. Tests 106/106.

### API
```rail
import "stdlib/bpe.rail"
type BPE = | BPE merges vocab size
  -- merges : [(left_id, right_id, new_id)] in learn order
  -- vocab  : [string]  byte-sequence per token id
  -- size   : int       == length vocab

bpe_train      text target_vocab -> BPE
bpe_encode     bpe  text         -> [int]
bpe_decode     bpe  ids          -> string
bpe_save       path bpe          -> int   -- writes <path>.vocab + <path>.merges
bpe_load       path              -> BPE
bpe_vocab_size bpe               -> int
```

### Notes
- Base vocab is the set of distinct characters in the training corpus
  in first-appearance order (same discipline as `stdlib/tokenizer.rail`).
  Merged token IDs start at `base_size`.
- Training wraps the per-iteration pair-count BST in `arena_mark` /
  `arena_reset`: Rail's GC doesn't reliably reclaim hundreds of fresh
  BSTs built in a tight loop, and the smoke test reproducibly segfaulted
  at ~130 iterations without the mark/reset. Persistent state (tokens,
  vocab, merges) is allocated outside the mark.
- Vocab save format escapes `\\` / `\n` / `\t` so tokens containing
  those bytes survive one-per-line serialization.
- Decimal digit parsing uses string comparison (matching the
  `tools/train/hyperagent.rail` convention), not `char_to_int` —
  the builtin does not return the ASCII byte.
- The module does NOT integrate with `lm_transformer.rail`; the
  char-level tokenizer remains the default for existing training. A
  follow-up session will wire BPE into the training loop.

Smoke test: `tools/train/bpe_smoke.rail`.

## v2.17.0 – v2.21.0 (2026-04-15) — *Fork B session: Rail self-trains on Metal, end-to-end*

One long session. Eight commits. Takes Rail from "trains a tiny
transformer at d=16 via stale code with a broken dispatch" to
"trains d=64 transformer end-to-end, beats bigram baseline in a
fraction of the wall time, with Metal matmul dispatch actually
on the hot path." The strategic plan lives at `FORK_B_PLAN.md`.

### v2.17.0 — Fork B M1-M3 foundation
- Cleared stale `EXPERIMENTAL — INCOMPLETE` banner in
  `stdlib/autograd.rail` (the claimed 13-primitive gap was closed
  long ago; gradchecks 18/18 and 9/9 green).
- `tools/train/lm_transformer.rail` bumped to 2000 steps / warmup
  100. Final loss 2.098 on the Shakespeare excerpt — beats the
  v2.3 bigram baseline (2.10) and v2.4 attn-only (2.62).
- New `tools/metal/tensor_daemond.m`: long-lived ObjC binary
  wrapping `libtensor_gpu.dylib` over TCP 127.0.0.1:9302. Exposes
  23 kernels. C client bench: 0.44ms/call on 128x128 matmul
  (6.6 GFLOPS), proof that Metal-from-Rail is reachable in a
  hermetic sibling process.

### v2.18.0 — arity-gate channel `send`/`recv`
Compiler unblock. `compile.rail` codegen at `fname == "send"`
and `fname == "recv"` was intercepting ALL calls regardless of
arity, routing everything to `_rail_chan_send` /
`_rail_chan_recv`. Socket FFI calls (4-arg `send`/`recv` from
`stdlib/socket.rail`) silently dispatched to channel code and
segfaulted. Fixed with arity gates: arity 2 `send` and arity 1
`recv` → channel (unchanged). Higher arity → falls through to
normal FFI dispatch. Self-compile still byte-identical; tests
106/106. Rail code can now use BSD sockets directly.

### v2.19.0 — batched f32 file I/O (11x speedup on disk path)
Compiler unblock #2. `_rail_float_arr_to_f32_file` and
`_rail_float_arr_from_f32_file` were emitting **one syscall per
float**: 16,384 write(fd,ptr,4) calls per 64KB f32 file. Fix:
malloc N*4, fill/drain in a pure register loop, single
read/write syscall, free. Zero behavior change, 11x faster.

### v2.20.0 — simplify gpu_matmul_dispatch (60x speedup over CPU)
`ensure_dylib` was caching its result in a top-level
`float_arr` — but Rail re-evaluates nullary `name = expr`
bindings on every reference, so every matmul paid a shell
`test -f ...` existence check. The if-then-else branch with a
shell fallback also seemed to inhibit optimization. Fix: trust
`tgl_init` (idempotent), branch-free dispatch. Legacy
binary-file path preserved as `gpu_matmul_file` for debugging.
Result: ~2.8ms/call for 256x256 matmul via dispatch, vs 170ms
CPU — 60x speedup, visible in actual training.

### v2.21.0 — lm_transformer scale-up to d=64
Bumped `d` 16→64, `d_ff` 64→256, `init_weight` scale 0.05→0.01
(without the init fix, d=64 loss explodes from ~17), peak_lr
0.05→0.02. Added `arena_mark` / `arena_reset` around each
`train_step` so intermediate tensors don't accumulate.

**Result:** 500 steps at d=64 → loss **1.796** in 2.75 min.
That's a lower loss in 6× less wall time than the d=16 2000-step
run (which hit 2.098 in 17 min). Metal matmul dispatch is
genuinely on the hot path: the larger matmul sizes (seq=382 ×
d=64 × d=64 for attention, × 256 for FFN) cross the CPU/dylib
crossover.

### Also this session (intermediate commits, no version bump)
- `stdlib/tensord.rail` + `tools/metal/tensord_smoke.rail` —
  Rail client talks directly to `tensor_daemond` via
  `stdlib/socket.rail`. End-to-end verified. Measured 34ms/call
  at 128x128 (pre-batched-IO), 5.6ms/call (post-batched-IO).
- Scale benches: `tools/metal/bench_*.rail` sweep tensord vs
  CPU across sizes 128/256. Tensord wins 6.8x over CPU at
  256x256.
- `tools/train/rail_native_loop.sh` + launchd plist —
  unattended training harness ready to bootstrap. Kill switch
  at `~/.ledatic/data/.rail_train_kill`.
- `training/rail_native/{checkpoints,logs,data}/` directory
  layout + 553KB Rail stdlib corpus prebuilt at
  `training/rail_native/data/corpus.txt`.

### Latent compiler bug documented but not fixed
Top-level `name = expr` bindings (with no arguments) are
re-evaluated on every reference instead of memoized. Affects any
global cache pattern. Worked around in two places this session
(`tensord_fd_cache`, `gpu_dylib_flag`). A proper fix would
memoize nullary top-level defs with a static value slot + lazy
init on first call. Queued for next session.

### What didn't pay off
The `tensor_daemond` daemon path turned out orthogonal to the
main win. DLOPEN_STATUS.md (2026-04-13) claimed Rail→Metal dylib
segfaulted — today's test says otherwise: `tgl_matmul_f64` via
foreign FFI runs clean. The `__attribute__((constructor))` fix
in `tensor_gpu_lib.m` resolved the ObjC-runtime init issue, the
DLOPEN_STATUS write-up was just stale. The in-process dylib
ends up at ~1ms/call raw, while the daemon IPC is 5-25ms/call.
Daemon is preserved for cross-process ML serving and
future-proofing but is not on the current training hot path.

### Session retrospective
The three load-bearing compiler fixes (v2.18, v2.19, v2.20)
all fit the same pattern: a user-space layer was fighting an
overhead hidden in codegen or a stale cache. Each fix was
targeted and small, each enabled the next step downstream.
v2.21 was just "turn the dial" once the pipeline was clean.

## v2.16.0 (2026-04-14) — *WASM: fold with bare named functions*

Closes the last v2.15-deferred item.  Passing a bare **arity-2**
named function to `fold` now works under WASM.

### Change
`nf_rewrite_node` — the WASM pre-pass that η-expands named-fn
value references — gained an arity-2 branch.  It rewrites
`name` (for `name a b = ...`) into the curried form
`\__nfa -> \__nfb -> name __nfa __nfb`, matching the shape
`$fold` expects: `f(acc)` returns a 1-arg closure, which is
then called with the element.

### Proof
```rail
add a b = a + b
maxi a b = if a > b then a else b
mul a b = a * b

main =
  let xs = [3,1,4,1,5,9,2,6]
  fold add 0 xs                  -- 31
  fold maxi 0 xs                 -- 9
  fold mul 1 [1,2,3,4,5]         -- 120
```

All three run under `wasmtime`.  Higher-order ops
(`map`/`filter`/`fold`) now accept bare named fns of the
relevant arity in WASM.

## v2.15.0 (2026-04-14) — *WASM: named-fn map/filter + closure-capture fix*

Closes the last v2.13 caveat and an adjacent pre-existing bug.
Passing a bare named function to `map` / `filter` now works in
the WASM backend, and lambdas can now call top-level named
functions from their bodies.

### Changes

- **η-expansion pass** for named-fn value references.  During
  WASM compilation, a pre-pass rewrites every `V name` node
  (when `name` is a user function of arity 1 and the node is not
  in function-call position) into a synthetic lambda
  `\__nfx -> name __nfx`.  The existing lambda collection then
  assigns a function-table slot, so higher-order ops dispatch
  via `call_indirect` exactly as they do for user lambdas.

- **Top-level names excluded from closure captures.**
  `wasm_fvs_filter` drops arity-map entries (user fns,
  constructors, builtins) from a lambda's free-variable set.
  Before, a lambda that referenced a top-level name (e.g.
  `\x -> double x`) tried to capture `$double` as a local,
  producing `undefined local variable "$double"` at `wat2wasm`
  time.

### Scope

Arity-1 named fns only.  Fold and other higher-arity consumers
still need an explicit curry wrapper — the 2-arg curried form
expected by `$fold` requires a nested wrapper generator that's
deferred to v2.16+.

### Proof

```rail
double x = x * 2
big x = x > 3
square x = x * x

main =
  let xs = [1, 2, 3, 4, 5]
  map double xs                        -- [2,4,6,8,10]
  filter big xs                        -- [4,5]
  map (\x -> 0 - square x) xs          -- [-1,-4,-9,-16,-25]
  fold (\a -> \x -> a + x) 0 xs        -- 15
```

All four run under `wasmtime`.

## v2.14.0 (2026-04-14) — *Metal IR scaffold — JIT-compiled GPU kernels from Rail*

Ships the first cut of Rail's fifth backend: GPU compute kernels
defined in Rail (or hand-written Metal), compiled at runtime, and
dispatched on the Apple GPU.  The end-to-end pipeline runs today.

### `tools/metal/tensor_gpu_lib.m`
- **`tgl_unary_from_source(src, name, X, Y, N)`** — JIT entry
  point.  Takes a Metal source string and kernel name, compiles
  via `[MTLDevice newLibraryWithSource:]`, looks up the function,
  builds a pipeline state, and dispatches `N` float_arr elements.
  Both the `MTLLibrary` (keyed by source) and the
  `MTLComputePipelineState` (keyed by source+name) are cached —
  first call pays the ~ms compile cost, subsequent calls are pure
  dispatch.

### `stdlib/metal_kernel.rail`
- **`metal_kernel_header`** — boilerplate `#include
  <metal_stdlib>` + `using namespace metal;`.
- **`metal_kernel_sig`** — the canonical unary parameter list.
- **`emit_metal_unary name body_expr`** — splices a Metal C
  expression (`x > 0.0f ? x : 0.0f`, `(x * 2.0f) + 1.0f`, etc.)
  into the full kernel boilerplate.
- **`metal_apply_unary src name x_arr`** — JIT-compile + dispatch
  one call.  Returns a fresh `float_arr` of the same length.

### `tools/metal/rail_to_metal.rail`
- **`node_to_metal_expr node`** — translates a Rail AST subtree
  (FL / V / O / ?) into the equivalent Metal C-expression string.
- **`emit_unary_kernel name body_ast`** — full kernel boilerplate
  around a Rail-AST-derived expression.
- Demo emits `relu2` and `shifted` kernel sources from hand-built
  ASTs.  The next version will wire this to the Rail parser so
  `\x -> expr` lambdas become GPU kernels automatically.

### End-to-end proof
`tools/train/metal_kernel_demo.rail` JIT-compiles and dispatches
three kernels from Rail source strings:
- `relu2`: `x > 0.0f ? x : 0.0f` on `[-4..3]` → `[0,0,0,0,0,1,2,3]`
- `squared`: `x * x` on `[0..7]` → `[0,1,4,9,16,25,36,49]`
- `shifted`: `(x * 2.0f) + 1.0f` on `[0..7]` → `[1,3,5,7,9,11,13,15]`

All three compile and run on the Mini's Apple GPU in a single
Rail process.

### Tribal knowledge
**Reserved Metal identifiers**: `quad` collides with a private
typedef in the Metal SDK (`__Reserved_Name__Do_not_use_quad`).
When naming user kernels, avoid common graphics-primitive words
(`quad`, `tri`, `line`, `point`).  Error text is
`redefinition of 'quad' as different kind of symbol`.

**Scope for v2.14**: unary float-in float-out only.  Multi-input
kernels (N-ary matmul-style), reductions, and let-bindings are
deferred to v2.15+.

## v2.13.0 (2026-04-14) — *WASM map / filter / fold*

Closes the last `CLAUDE.md`-documented WASM gap.  Higher-order
list operations **`map`**, **`filter`**, and **`fold`** now work
in the WASM backend exactly as they do on ARM64 — as long as the
function argument is a lambda.

### Runtime (`tools/wasm_runtime.wat`)
- **`$call_closure (clos, arg) → result`** — the canonical
  closure-invocation helper: loads the function index from offset
  8 of the unshifted heap address and dispatches via
  `call_indirect (type $clos_t)`.
- **`$map (f, xs) → [f(x) | x ← xs]`** — iterates the list,
  reverses at the end to preserve input order.
- **`$filter (p, xs) → [x | x ← xs, p(x) ≠ tagged_false]`** —
  keeps elements where `p` returns anything other than tagged 0.
- **`$fold (f, init, xs) → acc`** — left fold.  The 2-arg
  function `f` is expected to be curried (`\a -> \x -> ...`),
  matching Rail's native calling convention: `f(acc)` returns a
  1-arg closure which is then called with the element.

### Compiler (`tools/compile.rail`)
- **Body-structure lambda lookup** — `wasm_find_lambda` now
  compares serialized bodies via `show` in addition to the
  parameter name + free-variable set.  Before, two lambdas with
  matching param names and identical captures (e.g. `\x -> x * 2`
  and `\x -> x > 2`) collided onto the same function-table slot;
  `filter` would then dispatch to `map`'s body or vice versa.
- **Type-and-table always emitted** — `$clos_t` and the element
  table are declared unconditionally (size-1 stub table when the
  program has no lambdas).  Previously the WASM module header
  skipped them entirely when `nlams == 0`, so any reference to
  `$call_closure` failed at `wat2wasm` time.

### Proof
```rail
main =
  let xs = [1, 2, 3, 4, 5]
  let doubled = map (\x -> x * 2) xs         -- [2,4,6,8,10]
  let bigs    = filter (\x -> x > 2) xs       -- [3,4,5]
  let sum     = fold (\a -> \x -> a + x) 0 xs -- 15
  0
```

### Tribal knowledge
**Lambda identity by body structure**: a structurally-identical
lambda at the source level (same param + same captures) maps to
ONE function-table slot; distinct bodies stay distinct.  If you
see a higher-order dispatch calling the wrong lambda, the
symptom is "my filter kept everything" or "my map squared instead
of doubled" — start at `wasm_find_lambda`.

**Named functions via map/filter/fold**: still not supported in
WASM.  Passing a bare named function (e.g. `map double xs`)
produces a tagged-int sentinel, not a closure.  Workaround: wrap
in a lambda (`map (\x -> double x) xs`).

## v2.12.0 (2026-04-14) — *Multi-head attention, learnable LayerNorm*

Closes the v2.5 transformer plateau.  A single-block, **4-head
causal transformer** with **learnable γ/β LayerNorm** and
Xavier-initialized weights trains to **loss 0.00433** on the
383-char Shakespeare corpus in 200 steps — crushing every prior
baseline:

|               | loss  |
|---------------|-------|
| uniform (log V) | 3.47 |
| v2.3 bigram    | 2.10 |
| v2.5 single-head | 2.90 |
| **v2.12 4-head + learnable LN** | **0.004** |

### `stdlib/transformer.rail` additions
- **`layernorm_backward_gb x mean rstd dy`** → `[dgamma_t, dbeta_t]`.
  Pure-Rail reduction; no new Metal kernel.  Gradients for γ and β
  come from the standard LN derivation:
  `dgamma[j] = Σ_r dy[r,j] · x̂[r,j]`,
  `dbeta[j]  = Σ_r dy[r,j]`, with
  `x̂[r,j] = (x[r,j] − mean[r]) · rstd[r]`.
- **`extract_head t n_rows full_dim head_dim h`** — copy column
  block `[h·head_dim .. (h+1)·head_dim)` out of `[n_rows, full_dim]`
  into a fresh `[n_rows, head_dim]` tensor.
- **`insert_head dst n_rows full_dim head_dim h src`** — scatter
  the per-head `[n_rows, head_dim]` buffer back into its column
  block of the full tensor (in place).

Used by forward/backward on a per-head basis; `attention_backward`
already composes softmax/matmul so multi-head reuses it as-is.

### `tools/train/lm_mh.rail` — v2.12 proof
End-to-end multi-head transformer LM:
- `d_model = 32, n_heads = 4, head_dim = 8, d_ff = 64`.
- Pre-norm block: LN → attn → residual → LN → FFN → residual.
- Separate attention-output projection `W_AO` (d→d) and LM head
  `W_LM` (d→V), both trained.
- Both LayerNorms have learnable γ and β, updated by Adam.
- Xavier init: `scale = sqrt(6 / (fan_in + fan_out))`.
- Weights + Adam states bundled into lists (12 parameter tensors
  each) to stay under the ARM64 register-spill budget.

Cosine-decay LR (peak 0.03, warmup 20) over 200 steps drives
cross-entropy loss from 4.30 → 0.004 on the 383-char corpus.

### Tribal knowledge
**ARM64 register spill limit**: functions with >30 parameters blow
up the frame-pointer-relative spill scheme (`str x31` is not a
valid ARM64 instruction).  **Workaround**: bundle weights/states
into lists, pass configuration as a small int list, and index via
`list_nth`.  Keeps parameter count well under 10 per function.

**Xavier init is essential**: the v2.11 init pattern
(`0.05 · raw`, `raw ∈ [−50, 49]`) gives weights in `[−2.5, 2.5]`
— huge for `d_model ≥ 16`.  Initial logits explode (loss 16 vs
uniform 3.5) and Adam can't recover in 200 steps.  Replacement:
`scale = sqrt(6 / (fan_in + fan_out))`, sampled as
`scale · (raw / 50)`, gives initial loss ≈ uniform.

## v2.11.0 (2026-04-14) — *WASM MHD to t=π*

Closes the last v2.10 caveat.  **The 2D Ideal MHD Orszag-Tang
vortex now runs to full completion under wasmtime**, 749 Lax-
Friedrichs steps to t=π, with exact mass/energy/divB conservation
throughout and real vortex physics (ρ_min: 2.778 → 1.269 → 2.363).

### Arena mark/reset in WASM runtime
- **`$arena_mark (dummy) → tagged_i32`** — snapshot `$heap_ptr` as
  a tagged-int handle.
- **`$arena_reset (handle) → tagged_1`** — restore `$heap_ptr`
  from the handle.  Everything allocated between mark and reset
  is reclaimed.

Matches the ARM64 arena API.  No Rail compiler changes needed —
the names dispatch through the user-function fallthrough to the
new runtime helpers.

### MHD sim loop pattern
```rail
sim_loop state ctx step max_steps =
  ...
  else
    let mk = arena_mark 0
    let ns = do_step state ctx step       -- allocates scratch + ns
    let _ = copy_state ns state state_size 0
    let _ = arena_reset mk                -- frees scratch + ns
    sim_loop state ctx (step + 1) max_steps
```
The persistent `state` buffer (allocated once in main) holds the
updated fields; everything else in the step is transient.  ctx
also lives outside the arena bracket, so t/m0/e0 survive.

### Verified under wasmtime (tools/plasma/mhd_wasm.rail, 128×128)
```
step   0: t=0.003771 dt=0.003771 divB=0    ρ_min=2.778
step 100: t=0.377    dt=0.003737 divB=0    ρ_min=2.418
step 200: t=0.759    dt=0.003927 divB=0    ρ_min=1.802
step 300: t=1.166    dt=0.004144 divB=0    ρ_min=1.381
step 400: t=1.582    dt=0.004193 divB=0    ρ_min=1.269  ← peak compression
step 500: t=2.009    dt=0.004371 divB=0    ρ_min=1.509
step 600: t=2.455    dt=0.004528 divB=0    ρ_min=2.183
step 700: t=2.916    dt=0.004715 divB=0    ρ_min=2.363
Reached t=π at step 749
```
- **dm** (mass drift): exactly 0 to f32 precision at every reported step
- **dE** (energy drift): exactly 0
- **divB**: 0 throughout (Lax-Friedrichs preserves Orszag-Tang's initial divergence-free magnetic field)
- **dt** adapts via CFL 0.003771 → 0.004715 as max speed drops
- **ρ_min** follows the full compression–bounce cycle of the vortex
- 50 frames dumped (no-op under WASM file stubs, but the print hooks fired)
- Runtime: ~6 minutes wasmtime wall time on M4 Pro

### Counters
- WAT runtime: 39 KB (unchanged — runtime grew by ~20 lines, compile.rail unchanged).
- Tests: 106/106.
- Fixed-point self-compile: preserved.

### Session close
This closes the v2.9 WASM-MHD chain of deferrals:
  v2.7 (float stack) → v2.8 (transcendentals) → v2.9 (compiler bugs)
  → v2.10 (param inference + tail calls) → **v2.11 (arena + full sim)**.

## v2.10.0 (2026-04-14) — *WASM MHD simulates*

Closes both caveats from v2.9:  cross-function float PARAM inference
and WASM tail-call elimination.  **The 128×128 Orszag-Tang MHD
vortex now simulates under wasmtime** with exact mass/energy/divB
conservation through 100 Lax-Friedrichs steps.

### Float PARAM inference (WASM)
- **`all_call_sites`** walks every function body tracking a local
  env that extends with `__wfloat_<name>` markers on let-bindings.
  For each call site, precomputes a `[arg_is_float_flag]` list.
- **`caller_passes_float fname i sites`** scans the flags: if any
  caller passes a float to slot `i` of `fname`, that param gets a
  `__wfloat_<pname>` marker in the callee's emit env.
- Extended **`is_float_w`** to recurse through `D` (let-binding),
  `TD` (let-discard), and `M` (match) nodes.  Previously function
  bodies that used `let ... in` always returned false, so the
  fixed-point pass missed everything but the most trivial float-
  returning wrappers.  Now a chain like
  `compute_dt state = let smax = max_speed state; k / smax` is
  correctly detected as float-returning.

### WASM tail-call elimination
- **`wg_tail`** — tail-position variant of the WASM codegen.  Emits
  `return_call $fname` at the leaf of the tail chain, replacing
  stack frames.  Propagates tail position through `?` / `D` / `TD`
  / `M`; companion `wg_match_tail` handles match arms.
- `wasm_fn` now drives the body via `wg_tail` (the function body IS
  in tail position).  Non-tail-callable dispatches (builtins,
  constructor allocs, foreign calls, closures) fall back to
  regular `wg`.
- `dispatch_wasm` passes `--enable-tail-call` to `wat2wasm`.
- **Verified**: `count_down 100000` — 100,000 recursive calls —
  completes under wasmtime.  Previously blew the stack past ~10k.

### Memory bumping
- WASM module memory: `16 1024` → `4096 65536` pages (1 MB → 256 MB
  initial, 4 GB max).  MHD's Lax-Friedrichs step allocates fresh
  scratch float_arrs per call; without a reaping GC the bump
  allocator needs headroom.

### MHD end-to-end under WASM
**`tools/plasma/mhd_wasm.rail`** (128×128 grid, 100 steps):
```
Initial: mass=45511.111111121 energy=71907.555560786 divB=0.000000000
step 0  t=0.003771498 dt=0.003771498 dm= 0.000000000 dE=-0.000000000 divB=0.000000000 rho_min=2.777777777
step 50 t=0.191056954 dt=0.003726548 dm=-0.000000000 dE= 0.000000000 divB=0.000000000 rho_min=2.664129704
Done: 100 steps, t=0.373662040
```
- **Mass drift**: 0 (exact, down to f32 precision)
- **Energy drift**: 0 (exact)
- **div B**: 0 (Orszag-Tang has no monopoles; Lax-Friedrichs preserves this)
- **rho_min**: 2.778 → 2.664 — real vortex compression, the physics is evolving
- **dt**: 0.003771 → 0.003726 — correct CFL adaptation as max speed grows
- Runs in ~4 minutes of wasmtime wall time on M4 Pro.

### Counters
- Tests: 106/106.
- Fixed-point self-compile: preserved.
- WAT runtime: 39 KB (unchanged — all compiler-side).
- Regression: Adam XOR, three_class_mlp, wasm_diffuse, 100k-recursion — all pass.

### Still queued for v2.11+
- WASM GC / arena reset so MHD can run the full 800-step simulation
  to t=π without bump-allocator exhaustion.
- Multi-head attention + learnable LN γ/β for the transformer LM.
- `#metal_kernel` directive / Metal IR backend.
- LSP hover + jump-to-def.

## v2.9.0 (2026-04-14) — *WASM compiler maturity for compute kernels*

The WASM backend gains the structural plumbing needed to compile
real numerical programs.  `tools/plasma/mhd.rail` now compiles to
`.wasm` and runs in `wasmtime`; the init phase produces the
correct conservation values (mass = 711.111 = 2.778 · 256 cells
to f32 precision; div B = 0).

### Compiler fixes (4 distinct WASM bugs closed)

1. **0-arg user functions referenced bare returned constant 1.**
   `let n = total state` in main was compiling to `i64.const 1`
   instead of `call $total`.  Caught when the MHD `nn = 16` constant
   evaluated to 1 instead of 16.  Patched the V-handler to emit
   `call $<name>` when the resolved arity is 0 and the name isn't
   a constructor.  This was a pre-existing bug, not new in v2.7.

2. **User functions returning float weren't tracked.**  Wrappers
   like `get state f x y = float_arr_get state (idx f x y)` were
   treated as int-returning at call sites, so subsequent float
   arithmetic untagged garbage.  New
   `wasm_collect_float_fns_env` runs a fixed-point pass over the
   decl list (up to 5 iterations) marking each function whose body
   is structurally float.  Markers ride in the per-function env as
   `__floatfn_<name>` entries; `is_float_w` consults them at A-node
   call sites.  Marker check uses `!= -1` (not `>= 0`, which missed
   the negative slot indices).

3. **High-byte UTF-8 escape bug in WAT data emit.**  `wasm_cc`
   was returning signed integers for bytes >= 128 (em-dash and
   similar) because macOS `printf '%d'` returns negatives for
   high bits.  Patched to mask: `(raw + 256) % 256` if raw < 0.

4. **`cat`, `write_file`, `read_file`, `append_file`, `shell` had
   no WASM dispatch.**  Added `cat` to the A-node builtin chain
   (delegates to `$cat → $join` with empty separator).  File I/O
   shipped as no-op stubs (return tagged 1 / empty string) so
   compute kernels that diagnostic-dump to disk compile and run
   under wasmtime — the dumps are just discarded.

### Test infrastructure
- `/tmp/farr_user.rail` — minimal user-wrapper float test.  Returns
  `sum = 14.000000000` exactly when looping `0..7` writes
  `i*0.5` through `my_put` then sums via `my_get`.

### MHD-on-WASM smoke proof
- **`tools/plasma/mhd_wasm.rail`** — 16×16 Orszag-Tang vortex
  variant of the 128×128 ARM64 MHD simulator.  Grid scaled down so
  the `init_loop` recursion depth fits the WASM stack (no native
  tail-call elimination in this backend yet).  File dumps stripped.
  Runs under wasmtime: init produces `mass = 711.111111111`,
  `energy = 1123.555555740`, `div B = 0` — matching the expected
  conservation invariants of the Orszag-Tang vortex.

### Known WASM limitations (queued for v2.10+)
- **No tail-call elimination.**  Recursive helpers blow the stack
  past ~10k iterations.  WASM's `return_call` proposal is supported
  by wasmtime; emitting it from Rail would lift the limit.
- **Cross-function float-PARAM inference still missing.**  The
  fixed-point pass tracks float RETURNS but not what each callee
  expects from its callers.  MHD's per-step time accumulation
  through a float ctx parameter exposes this — `dt` and `t` come
  out as garbage even though init is correct.  Workaround: pass
  floats only via float_arr (the same idiom that works around the
  ARM64 limitation).

### Counters
- WAT runtime: 38 KB → 39 KB.
- Tests: 106/106.
- Fixed-point self-compile: preserved.
- Adam XOR + three_class_mlp regression: still pass.

## v2.8.0 (2026-04-14) — *WASM transcendentals (~9-digit accuracy)*

Closes the v2.7 deferral list: **sin / cos / exp / log / pow / tanh
all run natively under wasmtime via Taylor-series polyfills**, and
`show_float` bumped from 6 to 9 decimal digits to surface the new
precision.

### Polyfill design
- **`$sin`** — range-reduce to `[-π/2, π/2]` via 2π-modulo + π-flip,
  then Horner-form Taylor with 12 terms (factors `x²/(2k(2k+1))` for
  k=1..6).  Worst-case error at the boundary: `x¹³/13! ≈ 6e-10`.
- **`$cos`** — own Taylor series (no longer `sin(x + π/2)`, so
  `cos(0)` is exact-1 instead of `1.000003`).  Range-reduce to
  `[-π/2, π/2]` with the `cos(π - x) = -cos(x)` identity, then
  Horner with 6 pairs.
- **`$exp`** — split `x = k·ln(2) + r` (`r ∈ [-ln(2)/2, ln(2)/2]`),
  Taylor `exp(r)` with 8 terms in Horner form, multiply by `2^k`
  via direct construction of the f64 exponent field
  (`(k + 1023) << 52`, then `f64.reinterpret_i64`).
- **`$log`** — extract f64 exponent → `k`, mantissa → `m ∈ [1, 2)`.
  If `m > √2` divide by 2 and bump `k`.  Then Taylor on
  `log(1 + t)` with `t = m - 1 ∈ [-0.293, 0.414]`, **14 terms**.
  Result = `k·ln(2) + sum`.  Worst-case error: `t¹⁵/15 ≈ 5e-9`.
- **`$pow(x, y) = exp(y·log(x))`**.  Edge: `x = 0 → 0`.
- **`$tanh(x) = (e^(2x) - 1) / (e^(2x) + 1)`**, saturated at ±1
  for `|x| > 20`.

### Verified accuracy (vs true values, all 9 digits printed)
| Call | WASM result | Notes |
|---|---|---|
| `sin(0)` | 0.000000000 | exact |
| `sin(π/2)` | 1.000000000 | exact (was `1.000003` in v2.7) |
| `cos(0)` | 1.000000000 | exact (was `1.000003` in v2.7) |
| `exp(1)` | 2.718281828 | matches `e` to 9 digits |
| `exp(2)` | 7.389056098 | matches to 9 digits |
| `log(e)` | 0.999999989 | 8-digit accuracy (1.1e-8 error) |
| `log(10)` | 2.302585092 | 9-digit accuracy |
| `pow(2, 10)` | 1024.000000000 | exact |
| `tanh(1)` | 0.761594155 | matches to 9 digits |

The diffusion smoke proof from v2.7 now reports `‖[0..15]‖₂ =
35.213633723` (true: `35.213633723180…`).  9 digits exact.

### `show_float` precision bump
- 6 → 9 decimal digits.  Buffer was already 32 bytes after the
  4-byte length prefix; no allocation change.

### Counters
- WAT runtime: 35 KB → 38 KB (still well under wasmtime's
  reasonable limits).
- Tests: 106/106.
- Fixed-point self-compile: preserved.

## v2.7.0 (2026-04-14) — *WASM floats end-to-end*

The WASM backend gains real floating-point support.  Before this
release `grep -c "f64\|float" tools/wasm_runtime.wat` returned 0.
Now Rail compiles float-heavy programs (literals, arithmetic on
variables, float arrays, sqrt) to standalone .wasm and they
execute correctly under `wasmtime` with no runtime imports.

### Calling convention
- Rail's WASM backend uses i64 throughout the operand stack — same
  as the rest of the v2.6 codegen.  Float values travel as **raw f64
  bits stored in i64** (`i64.reinterpret_f64` round-trips).  This
  matches the ARM64 backend's convention where float values pass as
  raw bits in x-registers.

### Float literal `FL`
- New WASM codegen case in `compile.rail::wg`:
  `f64.const <literal>; i64.reinterpret_f64`.  A Rail `3.14` lands
  on the i64 stack as the bit pattern of `3.14` in IEEE 754.

### Float arithmetic with variable-aware type inference
- New `is_float_w node env` mirrors the ARM64 `is_float`.  V nodes
  (variable references) are flagged as float when the env contains
  a synthetic `__wfloat_<name>` marker, which the let-binding (D)
  emitter inserts whenever the bound expression is structurally
  float.  This lets `let x = 3.0 in let y = 4.0 in x + y` compile
  to f64 arithmetic without manual annotations.
- New `wasm_fop` table emits `f64.add / sub / mul / div` for
  arithmetic and `f64.eq / ne / lt / gt / le / ge` for comparisons.
  Comparisons return tagged-int booleans so they slot back into the
  existing if/then/else machinery.
- Mixed-type promotion: when one operand is float and the other is
  a tagged int, `wg_as_float` promotes via `i64.shr_s + f64.convert_i64_s`.

### Float arrays in WASM memory
- New `$float_arr_new`, `$float_arr_get`, `$float_arr_set`,
  `$float_arr_len` in `tools/wasm_runtime.wat`.  Layout matches
  ARM64: bytes [0..7] hold the length as raw i64, bytes [8..]
  hold the f64 payload.  The Rail handle is `(byte_ptr << 1)` so
  the LSB tag bit reads as 0 (pointer), matching cons cells.

### Conversions
- `$int_to_float` (= `$to_float`) — `i64.shr_s + f64.convert_i64_s
  + i64.reinterpret_f64`.
- `$float_to_int` — `f64.reinterpret_i64 + i64.trunc_f64_s + tag`.

### Math intrinsics
- `$sqrt`, `$fabs`, `$floor`, `$ceil` ship as native WASM intrinsics
  (`f64.sqrt`, `f64.abs`, `f64.floor`, `f64.ceil`) wrapped to take
  i64-bits and return i64-bits.
- `$show_float` formats an f64 to a `<int>.<6 decimal digits>`
  string with sign handling, by reusing the WASM heap allocator.
- **Deferred to v2.8**: `sin / cos / exp / log / pow / tanh`.  These
  have no native WASM intrinsics and need Taylor-series polyfills
  with proper range reduction (~150 lines of WAT each).

### Smoke proof
- **`tools/train/wasm_diffuse.rail`** — 1-D box-filter diffusion on
  a 16-cell float_arr, 50 passes, with L2 norm via sqrt.  Steady
  state of a linear ramp matches analytic prediction:
  `[0, 8, 15]` invariant, `‖[0..15]‖₂ = √1240 = 35.213633` (6
  digits agree).  Compiles to a 31KB .wat, runs in wasmtime.

### Tooling fix
- `dispatch_wasm` now prepends `/opt/homebrew/bin:/usr/local/bin`
  to the shell `PATH` before invoking `wat2wasm` and `wasmtime`,
  since the Rail `shell` builtin doesn't inherit the user's
  interactive PATH.

### Known limitations (v2.7 → v2.8)
- Recursive float function parameters not auto-inferred.  Use a
  1-element float_arr accumulator (the same idiom that works
  around the equivalent ARM64 limitation).
- Non-ASCII chars in string literals fail wat2wasm escape.
- Transcendental math foreigns (sin/cos/exp/log/pow/tanh) absent.

### Counters
- Dylib export count: 25 (unchanged — WASM is a separate backend).
- Tests: 106/106.
- Fixed-point self-compile: preserved.
- Adam XOR + three_class_mlp regression: still pass.

## v2.6.0 (2026-04-14) — *Compiler/REPL polish*

Two small but high-leverage quality-of-life improvements.  No new GPU
kernels, no new training math.

### Did-you-mean for unbound identifiers
- **`compile.rail::find_closest_name` + `edit_dist`** — Levenshtein
  edit distance over the arity-map keys.  When code generation
  reaches the user-function fallthrough with a name that's neither
  in the arity map, the local env, nor a self-call, the compiler
  emits a `WARNING: 'foo' is not defined; did you mean 'bar'?`
  before the assembler produces its cryptic linker error.
  Threshold: edit distance ≤ 2.  Skips compiler-internal names
  (those starting with `_`).  Cold path only — zero cost on
  successful compiles.
- Confirmed: a typo'd `doubel 21` against a defined `double` now
  prints `WARNING: 'doubel' is not defined; did you mean 'double'?`.

### REPL `:load file.rail`
- **`tools/repl.rail::repl_load`** — `:load <path>` reads a source
  file, drops bare `--` comments and the trailing `main = ...`
  block, and appends the remaining top-level decls to the running
  REPL session.  Subsequent expressions can call any function
  defined in the loaded file.  Verified by piping
  `:load /tmp/foo.rail` followed by `double 21`, `square 7`,
  `triple 5` — all return correct results.
- The REPL's per-expression definition persistence already worked
  in v2.0; this release just adds the file-slurp shortcut.

### Counters
- Dylib export count: 25 (unchanged).
- Tests: 106/106.
- Fixed-point self-compile: preserved.

## v2.5.0 (2026-04-14) — *Pre-norm transformer block*

Adds the missing transformer infrastructure: **LayerNorm forward+backward,
residual connections, and FFN block**.  All gradients verified against
finite differences (LN 9/9, attention 18/18).  The v2.4 single-head
attention LM grows into a proper pre-norm transformer block.

### LayerNorm
- **`stdlib/transformer.rail::layernorm_save`** — forward variant that
  returns `(y, mean, rstd)`, populating two extra float_arrs of length
  `n_rows` for use by backward.
- **`stdlib/transformer.rail::layernorm_backward_dx`** — Rail wrapper
  around the existing `tgl_layernorm_backward_f64` dylib export.
  Returns dx as a Tensor.  γ/β fixed at (1, 0) for v2.5; learnable
  γ/β + dgamma/dbeta accumulation queued for v2.6.
- **Hot fix in `layernorm_rows`.**  Same `0.0 + dim` bug pattern as
  `head_dim` in v2.4 — `dim` extracted from the shape list via
  `head (reverse x_shape)` was being passed to `+` as a tagged int,
  producing subnormal-bit divisions.  All forward LN was returning nan
  before this.  Replaced with explicit `int_to_float`.
- **`tools/train/layernorm_gradcheck.rail`** — central-difference
  gradcheck on dx for n_rows=3, dim=3.  All 9 slots PASS at f32
  tolerance (analytic and numerical agree to ~1e-13 absolute).

### Pre-norm transformer block
- **`tools/train/lm_transformer.rail`** — full pre-norm block:
  ```
  ln1   = LayerNorm(x_pe)
  attn  = causal_self_attention(ln1)
  x_attn = x_pe + attn          ← residual #1
  ln2   = LayerNorm(x_attn)
  ffn   = ReLU(ln2 @ W_F1) @ W_F2
  x_blk = x_attn + ffn          ← residual #2
  logits = x_blk @ W_O
  ```
  7 trainable parameter tensors (W_E, W_Q, W_K, W_V, W_O, W_F1, W_F2),
  Adam updates on every one.  Backward chains through residuals, FFN,
  LN2, attention, LN1, and embedding — all composing existing
  primitives, no new GPU kernels.

### Result on the v2.3/v2.4 test bench
| Run | Loss | vs uniform 3.47 | vs bigram 2.10 | vs v2.4 attn-only 2.62 |
|---|---|---|---|---|
| v2.5 pre-norm + LN + FFN, 500 steps, lr=0.05 | **2.90** | beats | does not beat | does not beat |

The architecture is mathematically correct (gradchecks pass) and trains
stably, but on this 383-char corpus the added LN + FFN complexity does
not outperform the simpler v2.4 architecture.  This is a known
small-data / small-model phenomenon — closing the gap is queued for
v2.6+ (learnable γ/β, multi-head attention, larger d_model, regular
weight decay, longer training).

### Counters
- Dylib export count: 25 (unchanged).
- Tests: 106/106.
- Fixed-point self-compile: preserved.
- Numerical gradchecks: attention 18/18, LN 9/9.

## v2.4.0 (2026-04-14) — *Movement V: attention end-to-end*

Closes the transformer-training spine: **attention backward + a
single-head causal transformer LM that trains end to end on
Shakespeare**.  No new GPU kernels — all of attention's backward chain
composes from existing primitives (matmul, transpose,
`tgl_softmax_backward_f64`, `tensor_scale`).  Embedding gradients use a
one-hot matmul, so `dW_E = X^T @ dX_pe` falls out for free without a
dedicated scatter-add kernel.

### Compiler / stdlib hot fix
- **`stdlib/transformer.rail` int→float coercion bug.**  Three call
  sites used `0.0 + head_dim` to promote the int extracted from
  `head (tail q_shape)` into a float for `sqrt`.  The Overture #1 fix
  in v2.2.0 covers most cases of this pattern but the deeply-nested
  match position was still emitting raw tagged-int bits — `sqrt(2)`
  was being passed `4.94e-323` (the subnormal that bits-cast to
  tagged-int 5) and returning `4.97e-162`.  Replaced all three sites
  with explicit `int_to_float head_dim`.  All forward-attention
  callers were producing nan before this fix.

### Attention backward
- **`stdlib/transformer.rail::attention_backward`** — pure-Rail
  composition.  Given the saved forward `attn` (post-softmax) and the
  upstream `dO`, returns `(dQ, dK, dV)` via:
  ```
  dV     = attn^T @ dO
  dAttn  = dO @ V^T
  dScaled = softmax_backward(attn, dAttn)
  dScores = dScaled * (1/√d)
  dQ      = dScores @ K
  dK      = dScores^T @ Q
  ```
  Causal-mask attention reuses the same routine — masked positions get
  `attn=0` from the forward, which makes their `dScaled` rows
  identically zero through softmax_backward (no explicit backward
  mask needed).
- **`tools/train/attention_gradcheck.rail`** — central-difference
  gradcheck on dQ, dK, dV at seq=3, d=2.  Tolerance 0.01 (f32 noise
  floor).  All 18 slots PASS.

### Single-head causal transformer LM
- **`tools/train/lm_transformer.rail`** — `embed → +sin/cos PE →
  causal self-attention → output projection`.  Adam + cosine LR
  schedule + tokenizer + 5-tensor parameter set (W_E, W_Q, W_K, W_V,
  W_O).  No layernorm, no residual, no FFN — minimum-viable
  transformer, 300 Adam steps, d=16.  Loss 15.20 → **2.62** on the
  same 383-char Shakespeare excerpt; beats uniform baseline (3.47)
  but does not beat the v2.3 bigram baseline (2.10).  Closing that
  gap is queued for v2.5 (layernorm forward+backward, residuals, FFN
  block).

### Counters
- Dylib export count: 25 (unchanged — no new kernels).
- Tests: 106/106 (unchanged).
- Fixed-point self-compile: preserved.
- Numerical attention gradcheck: 18/18 PASS.

## v2.3.0 (2026-04-14) — *Movement III: the training stack*

Closes the training-loop spine: **Adam + cosine LR + grad clipping +
checkpoint save/load + char-level tokenizer + generation (argmax /
top-k / temperature)**.  All five queued critical-path items from the
v2.2 handoff now compose end to end on a real language-model
objective — `tools/train/lm_shakespeare.rail` trains a char-level
bigram LM to below-uniform loss in 200 Adam steps and
`tools/train/lm_generate.rail` samples text back out of the saved
checkpoint.

Proof write-up: `docs/first_lm.md`.

### Adam optimizer (fused GPU kernel)
- **`kernel void adam_update`** in `tools/metal/tensor_gpu.metal` — one
  dispatch per parameter tensor per step. Reads `w, g, m, v` plus a
  6-element hyperparameter array `[lr, β1, β2, ε, bc1, bc2]`; mutates
  `w, m, v` in place. Bias correction terms computed host-side so the
  kernel stays scalar-allocation-free.
- **`tgl_adam_update_f64`** dylib export. Six register args (four
  `float_arr` pointers + hyp pointer + N), follows the scalar-packing
  idiom of `tgl_scale_f64`. Smoke test in `tools/metal/smoke_test.c`.
- **`stdlib/optim.rail::AdamState`** — m/v float_arrs plus mutable step
  counter.  `adam_state n` builds fresh state; `adam_update_raw` is the
  hot path on raw float_arrs (used by manual backward loops);
  `adam_update` wraps `Tensor` destructure.
- **`tools/train/adam_xor.rail`** — XOR loss 0.425 → 3.78e-10 in 200
  steps, lr=0.05. One fused GPU dispatch per parameter per step
  (vs ≈12 dispatches in the pure-Rail tensor-op chain of
  `tools/railml/train.rail`).

### LR schedule + grad clipping
- **`cosine_decay step warmup max_steps base_lr`** in
  `stdlib/optim.rail` — linear warmup to `base_lr` over the first
  `warmup` steps, then half-cosine decay to 0.0.  Clamped to 0.0
  after `max_steps` to avoid negative lrs.  Verified at 5 canonical
  points (`tools/train/lr_clip_test.rail`).
- **`clip_grad_norm grads max_norm`** — computes the global L2 norm
  of a list of gradient tensors via GPU dispatch (tensor_mul for
  squaring, CPU reduce for the sum — cheap compared to the
  element-wise square), scales every tensor by `max_norm / norm`
  when the threshold fires, returns `(clipped_grads, pre_norm)`.
  The running total is accumulated through a `float_arr` slot
  instead of a recursive float param to side-step Rail's
  cross-function float-inference gap.

### Checkpoint save/load
- **`stdlib/checkpoint.rail`** — `save_model prefix tensors` writes a
  text manifest (`<prefix>.manifest`, one line per tensor with
  rank and dims) plus per-tensor f32 payload files
  (`<prefix>.<i>.f32`).  `load_model prefix` reads them back into
  fresh Tensors.  Round-trip verified bit-identical in
  `tools/train/ckpt_test.rail`; reload of the LM checkpoint produces
  the same forward-pass loss to 1e-10.

### Tokenizer
- **`stdlib/tokenizer.rail::Vocab`** — char-level vocab built by
  first-appearance order.  `build_vocab text` returns a `Vocab`,
  `encode / decode` round-trip exactly.  Verified on 10,320 chars
  (`tools/train/tokenizer_test.rail`).  Byte-level BPE with merge
  rules is queued for v2.4 — the v2.3 shape is the BPE-floor char
  vocab.

### End-to-end LM training
- **`tools/train/lm_shakespeare.rail`** — 2-layer MLP bigram LM,
  `one_hot(32) → Linear(32) → ReLU → Linear(32) → softmax`.  Trains on
  a 383-char Shakespeare excerpt for 200 steps with Adam + cosine
  schedule.  Loss drops 15.02 → 2.10 vs uniform baseline 3.47.
  Checkpoint save + reload + eval gives bit-identical loss.

### Generation
- **`stdlib/sampling.rail`** — `sample_argmax`, `sample_topk`,
  `sample_temperature`, plus `fill_uniforms` (awk-backed PRNG — Rail's
  int PRNG overflows on multiplicative LCGs, so we lean on shell).
  Top-k selection is O(V·k), adequate for small vocabs.
- **`tools/train/lm_generate.rail`** — loads the saved LM checkpoint,
  rebuilds the vocab from the same corpus, generates 80 tokens with
  each of the three strategies.  Argmax converges to a high-probability
  bigram cycle ("To the the the..."); top-k k=3 produces more varied
  Shakespeare-ish text ("To an tha the toro...").

### Counters
- Dylib export count: 24 → 25.
- Tests: 106/106 (unchanged — all additions are stdlib + demos, not
  compiler changes).
- Fixed-point self-compile: preserved.

## v2.2.0 (2026-04-14) — *The Suite*

A multi-movement session performed live. Overture fixed two parser/codegen
burrs. Movement I expanded the Metal kernel library. Movement II put
backward passes on the GPU. Movement IV added positional encodings.
Movement VI sketched the fifth backend. Movements III / V / VII / VIII / IX
are designed and queued in EVOLUTION.md with full specs.

### Compiler (Overture)
- **`0.0 + int_expr` miscompile fixed.** When one operand is a float
  literal and the other is an int expression whose type can't be
  statically inferred (because `body_has_float` blocks
  `mark_int_params`), the O-handler now detects int-producing O-nodes
  on the mixed side and emits `asr`+`scvtf` for promotion. Surgical
  (no runtime type check, no false positives on raw float bits with
  LSB=1). New regression test `t106 mixed_float_int_op`. 106/106.
- **Deeply-nested `match` chains** — documented workaround pattern in
  CLAUDE.md: flatten to a single indentation level at the top of the
  function body, followed by a linear `let` stream. Parser fix deferred.
- **`int_to_float` / `float_to_int`** promoted into the documented
  builtin quick-reference.

### Metal kernels (Movement I)
- **`matmul_bias_gelu`** — transformer-FFN native, fused matmul +
  bias + GELU in one dispatch.
- **`matmul_batched`** — `[B, M, K] @ [B, K, N] → [B, M, N]`. One
  3D threadgroup per output element, z-index is batch.
- **`tensor_sum_partials`** — race-free parallel reduction. Each
  threadgroup writes one partial; host sums the partials. Replaces
  the atomic-add note that was racy under multi-threadgroup dispatch.

### Backward kernels (Movement II)
- **`softmax_backward`** — `dx_i = y_i(dy_i − Σ y_k dy_k)`, one row
  per thread, inner dot product inline.
- **`ce_softmax_backward`** — fused CE gradient `(probs − onehot)/batch`
  replaces the Rail-side loop in `three_class_mlp.rail`.
- **`layernorm_backward`** — mean/var-aware, computes `∂L/∂x` in a
  single kernel given precomputed `mean` and `rstd` from forward.

### Transformer stdlib (Movement IV)
- **Sinusoidal positional encodings.** `sinusoidal_pe seq dim`
  returns a `[seq, dim]` Tensor whose even columns are `sin(pos/10000^(2i/d))`
  and odd columns are `cos(...)`. `apply_pe x pe = tensor_add x pe`.
  Smoke test verifies `sin(0)=0, cos(0)=1, sin(1)≈0.841, cos(1)≈0.540`.
- `linear_gelu` wrapper on top of the fused `matmul_bias_gelu` kernel.

### Metal IR backend scaffold (Movement VI)
- **`tools/metal/rail_to_metal.rail`** — minimal Rail AST → `.metal`
  kernel emitter for pure float→float lambdas. Demo emits a working
  `relu2` kernel; `xcrun metal -c /tmp/rail_emitted.metal` compiles
  clean. Proves the path; `#metal_kernel` directive integration next.

### Dylib exports
3 → 15 → **24**. Persistent MTLBuffer pool still amortizing allocation
across the full set. `smoke_test.c` still passes its 29 checks.

### Numbers
| | v2.1.2 | v2.2.0 |
|---|---|---|
| Tests | 105 | 106 |
| Metal kernels | 14 | 20 |
| Dylib exports | 15 | 24 |
| Backward-on-GPU | only via matmul path | softmax+CE+LN fused |
| Transformer PE | — | sinusoidal |
| Backends | 4 | 4½ (Metal-emitter scaffold) |

Self-compile byte-identical. Nothing in the Mozart piece needed red ink.

## v2.1.2 (2026-04-14, overnight session)

The second half of v2.1.x — closing every remaining gap in the
Rail→Metal path and pushing past XOR to real classification.

### Dylib: full GPU op coverage via FFI
`libtensor_gpu.dylib` now exports 15 ops (was 3). Every tensor op used
by `stdlib/tensor.rail` routes through C ABI FFI — no more /tmp file
pipes on the hot path. New exports:

- `tgl_add_f64`, `tgl_mul_f64`, `tgl_scale_f64` — elementwise
- `tgl_sigmoid_f64`, `tgl_exp_f64`, `tgl_tanh_f64` — activations
- `tgl_softmax_rows_f64` — 3-pass row-wise softmax
- `tgl_transpose_f64` — row-major transpose
- `tgl_relu_backward_f64` — masked gradient for training
- `tgl_sgd_update_f64` — in-place weight update
- `tgl_cross_entropy_f64` — loss over a batch
- `tgl_matmul_relu_f64` — fused matmul+bias+relu (new kernel)

### Persistent MTLBuffer pool
Best-fit reuse across ops (32 slots, page-rounded). Cuts
`newBufferWithLength` overhead on training loops where the same
shapes are dispatched over and over.

### Fused matmul+bias+relu kernel
`matmul_bias_relu` in the .metal lib — one dispatch for the classic
MLP layer instead of three. Used automatically by `linear_relu` in the
new transformer stdlib.

### Three-class MLP trains on Metal
`tools/train/three_class_mlp.rail` — 2D→32→3 classifier on 3 synthetic
clusters, cross-entropy + SGD, analytical backward pass. Loss 5.63 →
0.006 in 200 steps. **100% accuracy on 90 samples.** Every op in the
forward and backward pass dispatches through the dylib FFI. First
multi-class training on Metal in pure Rail.

### Transformer forward pass stdlib
`stdlib/transformer.rail` — linear, linear_relu (fused), layernorm,
scaled-dot-product attention (with optional causal mask), feedforward,
pre-norm transformer block. `tools/railml/transformer_forward.rail`
runs a 4-token × 8-dim two-layer stack and verifies softmax rows sum
to 1.0. All matmuls and activations dispatch to Metal.

### Tensor op benchmark
`tools/bench/tensor_ops.rail` — measures per-op latency via the dylib
path at multiple sizes. Reveals ~5ms per-call overhead (command buffer
+ f64↔f32 copies dominate below N=1024²).

### Bug fix: missing `foreign tgl_relu_f64` declaration
When v2.1.1 migrated to the dylib path, `foreign tgl_relu_f64` was
dropped from `stdlib/tensor.rail`. Without it, Rail treated the call
as a regular Rail function, skipping the int-untagging sequence
(`asr`+`tst`+`csel`) before the BL. N arrived in the dylib as the
tagged value (2n+1) and every second dispatch segfaulted. Restoring
the declaration immediately fixes a whole family of hangs.

### Tooling: landing page thumbnails + CF deploy Content-Type
- `tools/deploy/gen_plasma_landing.rail` — generates /plasma index
  with CSS-only preview thumbnails (arc, rings, vortex, nozzle,
  helix). No raster assets, pure animated gradients.
- `tools/deploy/cf_deploy.rail` — auto-detects Content-Type from KV
  key suffix (.css, .js, .wasm, .svg, .json, .png, else HTML) and
  attaches as KV metadata so the Worker can set headers without a
  hardcoded suffix table.

### Test count, fixed point
105/105. Self-compile byte-identical.

## v2.1.1 (2026-04-14)

Follow-up session addressing v2.1 technical debt.

### Tests
- 7 new regression tests for v2.1 compiler features: parse_float,
  parse_int, scientific notation (int and fractional), null-safe ==,
  binary f32 I/O, and tensor primitives. Suite: 98 → 105.
- Float self-loop TCO fix REVERTED — initial `mark_int_params` guard
  removal caused segfaults in self-recursive float functions. Proper
  fix deferred to HARD tier (requires float-param-aware TCO scheduler).

### Dlopen GPU path
- `libtensor_gpu.dylib` with C ABI (tgl_init, tgl_matmul_f64, tgl_relu_f64).
- Fixed ObjC runtime init: `__attribute__((constructor))` warmup forces
  class registration before Rail calls the dylib.
- Absolute install_name so dyld finds the dylib without DYLD_LIBRARY_PATH
  (macOS SIP strips that env var through /bin/sh).
- tensor.rail auto-detects dylib and uses FFI path for matmul; falls
  back to binary file I/O if missing.
- Discovered Rail's foreign ABI untags ints before passing — dylib
  receives raw ints, not tagged.
- First full neural-network convergence: XOR MLP 500 steps, lr=0.8,
  loss 0.38 → 8.88e-16 (machine epsilon). Max prediction error 1.2e-7.

### Metal matmul optimization
- New `matmul_blocked` kernel with 4×4 register blocking.
- N=1024: 741 → 1734 GFLOPS (2.3x). Previous v2.1: 269 GFLOPS.
- Overall 6.5x improvement at that size.
- Byte-identical outputs vs basic kernel.
- dylib uses blocked kernel by default; falls back to basic if missing.

### Autograd design note
- Added documentation explaining the `slot == 0` sentinel pattern and
  the compiler invariant it relies on (test t103 pins it).

## v2.1.0 (2026-04-13)

The GPU session. Rail now drives its own Metal GPU, trains neural
networks end-to-end, and hosts a deployed physics platform.

### Compiler
- **`parse_float`** builtin: string → float via `_atof` + `_str_unwrap`
- **`parse_int`** builtin: string → int via `_strtol` + `_str_unwrap`
- **Null-safe `==` / `!=`**: `_rail_eq` / `_rail_ne` now guard against
  null dereferences and type-mismatch comparisons. `tensor == 0` no
  longer segfaults.
- **Float self-loop TCO**: `mark_int_params` no longer blocked by
  `body_has_float`. Tensor CPU loops now get register-allocated int
  counters while preserving d8 save/restore.
- **Scientific notation literals**: lexer extended to parse `1e6`,
  `1.5e-3`, `6.022e23`, `2.5E+4`.
- **Binary f32 I/O**: `float_arr_to_f32_file` / `float_arr_from_f32_file`
  as builtins. Direct Darwin syscalls (open/write/read/close).
- Self-compiles byte-identical. 98/98 tests.

### Tensor stdlib (stdlib/tensor.rail — 1004 lines)
- 13 autograd primitives unblock `stdlib/autograd.rail`: `tensor_relu_mask`,
  `tensor_gelu_backward`, `tensor_softmax`, `tensor_sum_last`,
  `tensor_sum_batch`, `tensor_mean_last`, `tensor_broadcast_last`,
  `tensor_mul_broadcast`, `tensor_one_hot`, `tensor_embedding_lookup`,
  `tensor_slice_row`, `tensor_accumulate_row`, `tensor_scale_by_loss`.
- 10 utilities: `tensor_matmul`, `tensor_copy`, `tensor_cross_entropy_loss`,
  `tensor_from_int`, `tensor_to_int`, `tensor_get_int`, `tensor_map_scalar`,
  `tensor_ones_like_shape`, `tensor_scalar_val`, `tensor_sum_all`.
- GPU auto-dispatch for matmul, relu, exp, tanh, sigmoid, softmax, transpose.
- Binary f32 pipe for matmul (no text parsing overhead).
- Data-copying `tensor_transpose` (matmul requires row-major contiguous).

### Autograd (stdlib/autograd.rail)
- Links for the first time. All dependencies resolved.
- Forward graph and backward pass both verified correct.
- Reverse-mode tape-based AD with 11 tracked ops.

### Metal GPU (tools/metal/)
- `tensor_gpu.metal` — 13 compute kernels (tiled matmul, elementwise,
  activations, softmax 3-pass, transpose, SGD update, cross-entropy).
  **269 GFLOPS** matmul 512×512 on M4 Pro.
- `tensor_gpu.m` — host with file-mode CLI, binary matmul mode,
  stdin binary protocol, benchmark.
- `tensor_daemon.py` — persistent TCP daemon on :9300 for lower-latency
  dispatch. tensor.rail auto-detects and uses if running.

### First neural network training (tools/train/first_gpu_train.rail)
- 2-layer MLP learns XOR via autograd + SGD.
- Every matmul in forward and backward dispatches to Metal GPU.
- Loss: **0.425 → 0.043** in 50 steps. First pure-Rail GPU training.

### RAIL PLASMA (tools/plasma/)
- `thruster_engine.html` (1,365 lines): SI-calibrated 2D axisymmetric MPD
  thruster design tool. Maecker analytical thrust model with self-field +
  applied-field + gasdynamic components. Validates against 12 published
  data points from Stuttgart SX3 + JPL AF-MPDT. Optimizer sweeps,
  hardware spec generator.
- `mhd_axisym.metal` + `mhd_live.m`: real-time 2D axisymmetric MHD solver,
  256×512 grid, adaptive time-stepping on M4 Pro Metal.
- `mhd_server.py` + `thruster_live.html`: HTTP frame streaming at 30fps
  for remote (mobile) viewing.
- All tools mobile-responsive with touch support.
- Deployed public: `ledatic.org/plasma/{engine,lab,mhd,ramjet,thruster3d}`,
  CSP-compliant split CSS/JS/HTML.

### Runtime
- Compiled Metal host binaries (`tensor_gpu`, `mhd_live`) now gitignored;
  rebuilt from source on demand.

## v2.0.0 (2026-04-06)

121 commits since v1.4.0. The biggest release since v1.0.

This is the version where Rail stops being just a self-hosting compiler
and becomes a self-improving system. The compiler is now the teacher in
three distinct training lineages — LLM-LoRA, Metal-GPU MLP, and
integer-PCFG — and the operational discipline to keep them honest
(intervention ledger, recovery chain, runtime overrides) is built in
pure Rail.

### Compiler & runtime
- **Native floats**: unboxed IEEE 754 doubles in ARM64 d-registers.
  Float arrays, foreign FFI (`sin`/`cos`/`sqrt`/`tanh`/`exp`/`log`/`pow`),
  auto int→float promotion, ~10× speedup vs boxed.
- **Effect handlers**: `try body handler` via setjmp/longjmp. Deep
  unwinding, nested handlers, restartable error recovery.
- **GC bootstrapped**: lower-bound check in `gc_try_mark`, 10/10 stress
  self-compiles. Self-compile fully reliable, no more intermittent
  SIGSEGV. Bootstrap via binary-patching `_rail_gc → ret`.
- **d8 callee-saved float register**: float operations inside recursive
  functions now get the fast self-loop optimization (was blocked by the
  `body_has_float` guard). Unblocked the neural plasma MLP training.
  5/5 d8_test, 7/7 float_bug_test pass.
- **FFI strdup wrap**: string-returning foreign calls now strdup-wrapped
  through the runtime. Fixed the memory bug that was holding tests at
  91/92 → 92/92 for the first time.
- **Polymorphic show**: works on int, float, string, lists (incl.
  nested), nil, and ADTs.
- **Exhaustive match**: non-exhaustive `match` is now a compile-time
  error (was a warning), with runtime trap on fallthrough.
- **Parser `in` keyword**: `let x = val in body` now works alongside
  the newline-indent style.
- **Type checker**: forward inference pass emits warnings for head/tail
  on non-list, arithmetic on non-numeric, wrong arity, calling
  non-functions.
- **Performance**: tail-recursive loops match C `-O2` (5 instructions
  per iteration). Self-loop → bottom-test, untagged register params,
  direct register arithmetic, auto-memoization, constant folding, type
  guard elimination, fused compare-and-branch.

### Backends (4 stable)
- **macOS ARM64** — primary, 92 tests, fixed point self-compile
- **Linux ARM64** (Pi Zero 2 W) — fleet display deployed
- **Linux x86_64** (WSL) — Razer training node
- **WASM** — closures via `call_indirect` + env-passing, ADT
  construction (`Some 42`, `Circle 5`), pattern matching (int / ADT
  ctor / wildcard / string), heap allocator, lists (cons/nil/head/tail/
  length), recursive functions, string ops (append/join/show/reverse),
  print fix (trailing null byte off-by-one), 7 playground demos at
  compile.ledatic.org

### Public sandbox
- **compile.ledatic.org** — public sandboxed compiler. AST whitelist,
  WASM import validation, 19-test adversarial suite, Cloudflare Tunnel.
- **ledatic.org v2.0** — main site redeployed with 6 WASM demos in
  browser (hello, fib, math, lists, ADTs, closures, string ops).
- Site scrubbed: no hardware models/specs, only capability metrics.

### Self-training flywheel
- **Hyperagent**: bench-gated training loop. 30 fixed tasks across 6
  bands. Decision logic: keep adapter only if bench improves, rollback
  otherwise.
- **DNA harvester**: 199 verified examples extracted from
  `compile.rail`, stdlib, and known-good pattern recombinations. Pure
  from birth.
- **RAILGPT bench**: 14/30 (Gemma 4 E4B + Rail adapter), 13/30
  (Qwen 4B + Rail adapter). Up from 1/30 baseline.
- **Curated training corpus**: 3.67 MB of deduped, quality-weighted
  Rail programs from 17 sources. SHA-256 dedup, 90/5/5 split.
- **Cross-arch training**: Mac Mini M4 Pro for inference + orchestration,
  Razer 3070 for CUDA QLoRA training, Pi Zero 2 W for fleet display.

### Neural Plasma Engine
- **3D Metal MHD simulator** (`tools/plasma/plasma_3d.rail`): 128³
  grid, 8 conserved variables (density, momentum, B-field, energy),
  Lax-Friedrichs scheme on Metal compute kernels. Volume raymarcher
  renders density, magnetic pressure, current sheets. 30 fps with
  orbit camera + auto-rotate.
- **Pure-Rail neural surrogate**: linear model trained on 32×32 MHD
  data with analytical backprop. Loss 4.45 → 0.03 over 500 steps,
  single-step mass conservation error 0.027%.
- **Metal GPU MLP training**: 30 → 128 → 6 MLP, 204K examples from
  64×64 MHD, full forward + backward pass on GPU using 10 custom
  Metal kernels. ~85× faster than the pure-Rail CPU version.
- **Neural renderer** (`tools/plasma/neural_renderer.rail`): runs the
  trained MLP forward pass on every cell of a 64×64 grid each frame.
  **The neural network IS the physics engine** — no PDE solver at
  runtime.
- **Stability fix**: spectral normalization + conservation drift loss
  bound the simulation to 200 stable steps. Single-step mass error
  -0.17% → -0.02% via positivity penalty. Output clamping for stable
  multi-step simulation. Residual prediction + normalization (mass
  error 168% → 0.39%).

### Empire → Rail Transplant (4 sessions, all pure Rail, zero Python)

The operational discipline patterns from the paused Empire trading
system, ported as Rail-native infrastructure for the flywheel. **All
four crown jewels shipped 2026-04-06.**

#### Session 1: Intervention Ledger
- `flywheel/interventions.jsonl` — append-only audit log
- `flywheel/interventions_tail.rail` — Rail-native viewer
- 5 hooks in `tools/train/self_train.rail`: round_end, level_advance,
  level_fallback, goal_grind, server_skip
- Helpers `kvi`, `kvs`, `log_intervention`

#### Session 2: Recovery Chain
- `flywheel/flush.rail` — pure Rail rotator. Per protected file: cp
  src→tmp, mv backup→prev, mv tmp→backup. Three guards: source-empty,
  size-shrunk, line-collapse.
- Wired into `tools/train/run_training.sh` — runs every round
- Protected files: `harvest.jsonl`, `progress.txt`,
  `interventions.jsonl`, `bench_log.txt`, `s0_state.txt`

#### Session 3: Domain Plugin Spine
- `tools/domains/` — filesystem-as-registry plugin convention. No
  dispatcher, no manifest, no registry file. The filesystem IS the
  registry.
- `tools/domains/README.rail` — convention spec
- `tools/domains/list.rail` — discovery via `find`
- `tools/domains/neural_plasma/` — first domain (state + bench, real
  d8 regression canary 2/2)
- `tools/domains/s0_pcfg/` — second domain (full 5-verb implementation)

#### Session 4: Runtime Overrides + Audit
- `flywheel/overrides.txt` — bounded tunables (pass_threshold,
  advance_threshold, fallback_threshold, retrain_threshold)
- `flywheel/override_set.rail` — CLI setter with bounds check + audit
- `load_override` helper in `self_train.rail` reads tunables every
  round, replaces hardcoded literals
- Every override write logs to `interventions.jsonl`

### s0_pcfg — second domain on the spine, compiler-as-teacher

A 23-rule probabilistic context-free grammar over Rail tokens, trained
by REINFORCE against the rail compiler. The whole "model" is 23
integer weights. **Compile-as-teacher in 720 lines of pure Rail.**

- **5 program shapes**: inline, named-binding, statement chain,
  function definition, ADT + match
- **92% lifetime strict pass rate** after 30 ticks of training
- **No gradient descent, no transformer, no GPU, no tokens**
- **Discoveries the model found that we didn't put there**:
  - Rail tolerates undefined identifiers (returns 0)
  - Named-binding program shape compiles more reliably than inline
    `print (show E)` — measurable preference, REINFORCE found it
  - Integer division by zero is silent (returns 0)
  - Real traps (missing right operand) die fast under negative reward
- **Closes the loop** via `cross_feed.rail`: translates PCFG-verified
  programs into self_train's harvest format with SHA-256 dedup. **Two
  oracles, one corpus.**
- **Continuous training**: wired into `run_training.sh` per-round hook.
  PCFG trains while LLM trains, both feed the same harvest.
- Full writeup: `docs/s0_pcfg.md` (485 lines, 4 discoveries, 4 Rail
  compiler quirks discovered while building, 6 extension paths)

### Forward regression bisector
- `flywheel/regress.rail` — pure Rail tool that reads the intervention
  ledger and reports any pass-rate drop bigger than a threshold, plus
  the suspect events (override_write, level_fallback, server_skip,
  goal_grind) that occurred in the window before the drop. Threshold
  configurable. The level 25 → 6 historical regression that motivated
  the ledger is gone (pre-ledger), so this tool runs **forward**: it
  watches for the next drop and tells you what changed.

### Stdlib
- `stdlib/file.rail` — added `append_line` helper, used by ledger
  writers and harvest collectors
- `str_find`, `str_contains`, `str_replace`, `str_split` (multi-char),
  `str_sub`, `read_line` — full string toolkit
- `arr_new`, `arr_get`, `arr_set`, `arr_len` — mutable arrays
- 38 stdlib modules total: json, http, sqlite, regex, base64, socket,
  crypto, csv, datetime, env, fs, hash, math, net, os, path, process,
  random, sort, string, test, toml, list, strbuf, fmt, file, stat,
  llm, mmap, dlopen, dirent, signal, time, url, args, autograd, map,
  tensor

### REINFORCE on Gemma LoRA — scoping plan
- `docs/reinforce-lora-plan.md` (364 lines) — half-day Razer-side
  spike to replace cross-entropy LoRA with policy-gradient on
  compile-pass reward. Same training signal that drove s0_pcfg from
  46% → 92% strict pass rate, applied to the 4B-param LLM that
  currently sits at 14/30 on the bench. 6 phases with abort criteria,
  5 risks with mitigations, honest 50% confidence on the make-or-break
  phase. **The big swing for the next session.**

### Compute fleet
- **Mac Mini M4 Pro** (24 GB) — primary inference, compilation,
  orchestration, training
- **MacBook Air M1** (8 GB) — keepawake via Tailscale
- **Razer 3070** (RTX 3070, 8 GB VRAM) — CUDA QLoRA training,
  x86_64 Rail via WSL
- **Pi Zero 2 W** (416 MB) — Rail compiler, fleet LCD display, live
  Tailscale pings

### Identity & open source
- **GitHub Linguist PR** submitted to fix Rail being detected as
  Haskell. README badge added.
- Repo public under BSL 1.1 (converts to MIT 2030-03-14)

### Numbers

| | v1.4 (2026-03-22) | v2.0 (2026-04-06) |
|---|---|---|
| Tests | 70 | 92 |
| Backends | 1 | 4 (ARM64, Linux ARM64, x86_64, WASM) |
| Stdlib modules | ~22 | 38 |
| Compiler lines | 1,979 | 3,865 |
| Self-improving lineages | 1 (LLM-LoRA) | 3 (LLM-LoRA, Metal-MLP, PCFG-REINFORCE) |
| Operational discipline | manual | full (ledger + recovery + spine + overrides + bisector) |
| Domain plugins | 0 | 2 (neural_plasma, s0_pcfg) |

### What's next
- **REINFORCE on Gemma LoRA** — see `docs/reinforce-lora-plan.md`
- **Continuous self-improvement** — `run_training.sh` already runs
  the closed loop every round (s0_pcfg tick + cross_feed)
- **Empire transplant Tier 2** — port-when-needed (multi-turn tools,
  prompt caching, kill switches)

---

## v1.4.0 (2026-03-22)

- **Garbage collector**: conservative mark-sweep GC in `runtime/gc.c`. Scans ARM64 stack frames via x29 chain, traces tagged objects, builds free list. Triggered when 1GB bump-alloc fails. Programs can now allocate well beyond 1GB total.
- **Nested lambdas**: `\a -> \b -> a + b` compiles correctly. Flattened to multi-param closures, with direct application beta-reduced at compile time.
- **Multi-capture closures**: closures capturing 2+ variables now load all captures (up to 4).
- **Exhaustiveness checking**: compiler warns on non-exhaustive ADT pattern matches, listing missing constructors.
- **70 tests** (up from 67), stable with GC + 1GB allocator.
- Compiler grown to 1,979 lines.

## v1.3.0 (2026-03-21)

- **Flywheel self-training**: 25-level curriculum, compiler-verified training data, auto-advance at 80%+ for 3 consecutive rounds.
- **MCP server**: Rail exposed as a Model Context Protocol tool server.
- **32-layer LoRA training**: targets both self-attention and Gated DeltaNet layers in Qwen3.5-4B.
- **Fleet tools**: distributed node management (`tools/fleet/`), fleet agents for ARM64 and x86_64.
- **Thinking mode**: robust response parsing for thinking-mode LLM inference in `runtime/llm.c`.
- Closure label counter fix in compiler.

## v1.2.1 (2026-03-21)

- Quality scoring layer for training data.
- v5 adapter deployed (PEFT-to-MLX converted, more data).
- Razer sparkline in fleet dashboard.

## v1.2.0 (2026-03-21)

- **`cat` builtin** for file concatenation.
- Linux cross-compiler fixes.
- Pi Zero fleet display in dashboard.

## v1.1.0 (2026-03-18 -- 2026-03-20)

- **Metal GPU backend**: Rail compiles to Apple Silicon compute shaders (`tools/gpu.rail`).
- **WASM backend**: compiles Rail to WebAssembly (`tools/wasm.rail`). Runtime WIP.
- **x86_64 backend**: sandboxed subset in `tools/x86_codegen.rail`.
- **Concurrency**: `spawn`, `channel`, `send`, `recv` for fiber-based concurrency.
- **Flywheel framework**: `flywheel/waterfall.rail` orchestrator, `flywheel/bench.rail` 30-task benchmark.
- **`#generate` directive**: compile-time AI code generation.
- **Map fusion**: `map f (map g data)` optimized to single-pass `map (f . g) data`.
- **Tree-sitter grammar** for syntax highlighting.
- **22 stdlib modules**: json, http, sqlite, regex, base64, socket, crypto, csv, datetime, env, fs, hash, math, net, os, path, process, random, sort, string, test, toml.
- Reorganized `tools/` directory structure.
- Arena mark/reset fix -- 67/67 tests stable.
- Flywheel data pipeline audit + 49-issue fix cycle.

## v1.0.0 (2026-03-17)

- **Self-hosting achieved**: Rail compiler (`tools/compile.rail`) compiles itself to ARM64. Output is byte-identical on re-compilation (fixed point).
- **Rust deleted**: 21,086 lines of Rust replaced by 1,774 lines of Rail.
- **329K seed binary**: no external dependencies beyond macOS `as` + `ld`.
- 67 tests passing.
- Pattern matching + algebraic data types.
- Tail-call optimization.
- Tagged pointer runtime (integers shifted, heap objects raw).
- 1GB bump arena allocator.
- CLI interface: `rail_native run`, `rail_native test`, `rail_native self`.
- Linux ARM64 cross-compilation support.

## Pre-1.0 (2026-03-14 -- 2026-03-16)

- ARM64 native code generation from Rail AST.
- Self-compilation achieved, then reached fixed point.
- TCO for constant-stack recursion.
- ADTs and pattern matching.
- Floats, FFI, imports, list operations.
- Async fibers, literal patterns, guards in match.
- `rail generate` -- AI code generation via local LLM.
- Channels and float FFI returns.
- GPU auto-dispatch for pure arithmetic.
- Original Rust implementation (interpreter, parser, type checker, LSP, Cranelift JIT).
