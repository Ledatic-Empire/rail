# Contracts: `requires` and `ensures`

Since 2026-12-18 a Rail function can state what it needs from its caller and what it promises
back. The idea is Rattle's (anthropics/rattle: `pub fn at(&self, index: usize) -> &T requires {
index < length self.now } ensures { ... }`), written in Rail's own syntax. Rattle proves its
clauses down to the executable's bytes. Rail checks them at run time. This page says what is
checked, what is not, and how the run-time check is the first rung toward discharging clauses
statically.

## Syntax

A contract goes between a definition's parameters and its `=`. It is any number of clauses, each
`requires <expr>` or `ensures <expr>`, in any order (an `ensures` clause may come first; the
`requires` clauses are still checked at entry, t661):

```rail
safe_div a b requires b != 0 = a / b

clamp x lo hi
  requires lo <= hi
  ensures result >= lo && result <= hi
  = if x < lo then lo else if x > hi then hi else x

pos_sqrt n requires n >= 0 ensures result * result <= n = isq n 0
```

- A clause is an ordinary Rail expression of type bool. It may call functions, use `let`, `if`
  and brackets, and go on over indented lines. A line that starts in the first column ends the
  head (it is the next declaration).
- A `requires` clause sees the parameters. An `ensures` clause sees the parameters, as the caller
  passed them, and `result`, the value the function returns.
- `requires` and `ensures` end the parameter list, so they cannot be parameter names. Anywhere
  else (a variable, a function, a string) they are ordinary names. Before 2026-12-18 no program in
  this tree used either word as a name (measured with `grep -rnw` over every `.rail` file).
- Grammar: `func_decl = IDENT { IDENT } { contract } "=" expr ; contract = ( "requires" |
  "ensures" ) expr ;` (`grammar/rail.ebnf`).

## Semantics

- Every `requires` clause is checked when the function is entered, in the order written. Every
  `ensures` clause is checked before the function returns to its caller, in the order written.
- A clause that does not hold stops the program. One line goes to stderr and the exit code is 1:

  ```
  prog.rail:1: contract violated: requires b != 0 in safe_div
  ```

  The file is the one the function is written in (an imported file names itself). The line is
  the clause keyword's. The clause is quoted from its tokens: a string literal is re-escaped and a
  hex literal is printed in decimal. A gap between two tokens becomes one space. The first clause
  that fails is the one named.
- **Self tail calls stay loops.** Rail compiles a self call in tail position to a jump
  (language reference, Tail-Call Optimization). A contract keeps that:
  - `requires` is checked on each turn, for that turn's arguments: a self tail call is a call.
  - `ensures` is checked once, when the loop returns to its caller, against the caller's
    arguments and the value returned. The turns in between are jumps, not returns; their own
    `ensures` instances are not checked.
  - A self call that is not in tail position (`fib (n - 1) + fib (n - 2)`) is an ordinary call
    and is checked in full each time.

  Measured (t653): a function with both kinds of clause loops thirty million times in constant
  stack. The self tail call is renamed wherever it sits in tail position: in an `if`'s else
  branch or its then branch, a `match` arm, a `let` body or a tuple `let` body, with its head
  in brackets (`(f a) b`), and in the body of a lambda applied where it is written
  (`(\m -> if n == 0 then acc else f m (acc + 1)) (n - 1)`, which Rail compiles in place); t653
  holds each of the seven with its own thirty-million-turn loop, so dropping the rename from any
  one branch of `ct_tr`, or `ct_head`'s step through the brackets, overflows the stack and fails
  the suite. t652 has a loop whose `ensures` clause holds for the caller's arguments and for no
  later turn's, in the `if` form and in the applied-lambda form, so a check on every turn fails
  it.
- A reference to the function as a value (`map f xs`, a closure) goes through the checks too
  (t650 for `requires`, t652 for `ensures`).
- A self call is renamed only where the name still means the function: not under a `let`, a
  tuple `let`, a match pattern or a parameter that binds the same name (t651).

## How it is compiled

The parser writes the checks out as ordinary Rail (`ct_parse` to `ct_tr` in `tools/compile.rail`,
in the parser section). Nothing after the parser knows contracts exist, apart from three small
additions: the failure call `.contract_fail`, a strict bool rule for clauses in the type gate, and
the file name filled in once it is known.

- Requires only: `f x = if C then body else fail`, one function (t656: `rail types` lists no
  `f.contract` for it). A self tail call jumps back above the check.
- With an ensures clause there are two functions:

  ```
  f x          = let result = f.contract x in if E then result else fail
  f.contract x = if C then body' else fail
  ```

  Here `body'` is the body with its self tail calls renamed to `f.contract`, so the loop stays
  a loop. A name with a `.` is one no program can write (language reference, Names the
  compiler makes up). `rail types` lists `f.contract` beside `f` (t656).
- `fail` is a call to `.contract_fail FILE REST`. The parser leaves FILE empty because it does
  not know the file. `ct_stamp` fills it in, for an import when the import is read
  (`at_src_decl`, `tools/ast.rail`) and for the program's own functions in `compile_checked` and
  the x86 driver.
  - arm64 (macOS and Linux): the message is a string literal in the function, passed to
    `write(2, ...)`, then `exit(1)`.
  - x86-64: the same, after `fflush(NULL)` so stdout comes first, as `_rail_arr_oob` does.
- The type gate (`hm_if`, `tools/types.rail`) knows a check by its failure branch. Its condition
  must unify with bool: `prog.rail:1:14: error: in f: requires clause `x + 1` is int, not a bool`.
  An ordinary `if` condition may still be an int.

## What is and is not checked

Checked, and held by the suite (t650 to t664):

- a `requires` clause that fails, at entry and on each turn of a self tail loop (t650, t654;
  t654 has a case with an `ensures` clause as well, where the loop is `f.contract`'s); the
  message is on stderr and what the program printed is on stdout (t650);
- an `ensures` clause that fails, with `result` bound and the caller's arguments, on each
  return of a self call that is not in tail position, including after a loop of a million turns
  (t652, t653);
- clauses that hold change nothing, written on one line or several, and `requires` and
  `ensures` stay ordinary names outside a head, inside a clause's brackets included; a clause
  may hold a `let`, and may go on over an indented line (t651); the words stay names inside
  square brackets too, and a parameter may be named `result` where there is no `ensures` clause
  (t651);
- a function that returns a closure returns the same closure with a clause: alone, curried, in a
  tuple, with both kinds of clause (t651). Until 2026-12-20 `cl x requires x >= 0 = \y -> x + y`
  made a closure that added the wrong number, through a code generator defect older than
  contracts that the check's `if` brought out (t664 holds the defect itself, without a contract);
- float functions keep their representation through the check (t660);
- the first failing clause is named, and a function with no parameters may have a contract
  (t661; three of its cases make two `requires` clauses, then two `ensures` clauses, then two
  `requires` clauses beside an `ensures` clause, fail at once, so a reversed check order fails
  the suite in either form of the function; one writes its `ensures` clause first);
- the message quotes strings, lists, brackets and operators as written, a gap as one space and a
  hex literal in decimal, and names the failing clause's line (t662);
- an imported file's contract names that file and its line (t657); a library read under two
  spellings of its path, read again through a second import, or with the same text in a second
  file is one definition, as it is without a contract, and the message names the file read
  first (t657);
- the type gate refuses an int clause and a string clause (t655, t656);
- refused at compile: an `ensures` clause beside a parameter named `result` (t658), a clause
  keyword with nothing after it, a head with no `=` and a clause that does not parse (t659);
  an error inside a clause's expression is reported at its own line and column (t659), and an
  error about the function itself (too many parameters, say) at the line of its head (t658);
- the x86-64 backend emits the same check (t663). CI's numerics-x86 job runs it
  (`tools/fuzz/known/x86_contract_violated.rail`).

Not checked, or not yet:

- **Nothing is proved.** A clause that is wrong for some input is found only when that input
  runs.
- **Purity.** A clause can call a function that prints or writes a file, and the effect happens
  on every check. Write clauses that only compute.
- **Cost.** Checks are always on; there is no flag to turn them off. A clause is as expensive as
  the expression it is.
- **Arithmetic inside a clause** wraps at 63 bits, as it does everywhere in Rail.
- **The turns of a self tail loop** each check `requires`, but only the call the loop's caller
  made checks `ensures` (above).
- **Lambdas** cannot carry a contract. Only top-level definitions can.
- **Qualified imports** (`import "x.rail" as M`): a function with an `ensures` clause calls
  `f.contract`, which the prefix renames to `M_f.contract` while the call keeps the old name, so
  the program is refused at link. This is a defect of qualified imports, not of contracts: on
  master `cd15efd` any function of a qualified import that calls another of its file's functions
  is refused the same way (`'isq' is not defined; did you mean 'L_isq'?`, measured 2026-12-18).
- **Linux ARM64** builds and links a contract program (`rail_native linux`), but no Linux
  ARM64 binary with a contract had been run as of 2026-12-18.

## No contracts, same bytes

A program with no `requires` or `ensures` is parsed exactly as before. The only paths that
change are those taken at one of the two words in a definition's head. Before contracts such a
head was a parse error, with one exception: a parameter named `requires` or `ensures` (`k x
requires = x` defined `k` with two parameters on master; it is now refused, t659). Its assembly
is the same, byte for byte. Measured 2026-12-18 by compiling each program to assembly with the
master seed (`cd15efd`, sha256 `0552127b...`) and with the contracts compiler, then comparing
with `cmp`; measured again 2026-12-19 on the seed `694a5d71...`, with the same numbers:

- `tools/compile.rail` itself, master's copy: the contracts compiler's self-compile `.s` (7,176,499
  bytes, sha256 `ac7b7e96...`) equals the master seed's. The binary it links is the master seed
  itself, byte for byte.
- 101 programs: `ls examples/*.rail tools/fuzz/known/*.rail tools/verify/*.rail tools/*.rail`
  in master's tree (it has no `tools/fuzz/known/x86_contract_violated.rail`, the one program
  with a contract), which is the 18 in `examples/`, 62 in `tools/fuzz/known/`, 10 in
  `tools/verify/` and 11 in `tools/`, `tools/compile.rail` among them (the item above). 96 have
  the same assembly, byte for byte. The other 5 (`concat_in_let`, `ctor_typo_in_pattern`,
  `over_application`, `under_application`, `x86_many_params`, all in `tools/fuzz/known/`) are
  refused by both compilers with the same message.

The comparison is a few lines of shell: for each file, `rail_native --out-prefix P asm FILE`
with each compiler, run from the root of master's tree (`git archive origin/master`), then `cmp`
of the two `.s` files. No suite case holds it, since the suite has no master seed to compare
with: it is a measurement, to be repeated when the parser changes.

Since 2026-12-20 there is one intended difference, and it is not about contracts: a closure that
captures a parameter its function keeps in a register now holds that parameter tagged (t664), so
a program with that shape compiles to two more instructions and a right answer. None of the
programs above has it. Measured again that day on the seed `b95a4109...`: master's tree
self-compiled by it is master's seed, byte for byte (`cmp` exit 0), and of the 90 programs in
`examples/`, `tools/fuzz/known/` and `tools/verify/` 85 have the same assembly, the same 5 are
refused by both and none differs (the 11 in `tools/` were not repeated).

## Audit: every changed site and claim, and the case that holds it (round 3, 2026-12-19)

Two review rounds each found a site or a claim no test held. This section lists every hunk of
`git diff origin/master..HEAD -- tools/ runtime/` that changes behaviour (`runtime/` has none),
and every behavioural claim in this page, the CHANGELOG entry, the language reference and the
code comments, with the suite case that fails when the site is reverted or the claim made
false. A first pass on 2026-12-18 planted its reverts in batches; its logs went with the
machine's reboot that night, so nothing below is quoted from it. Every number here was measured
on 2026-12-19 on the seed `694a5d71...` (`docs/STATUS.md`).

**Method.** One scratch tree (`git archive HEAD | tar -x` into a `mktemp -d` directory, never
the worktree) holds all 64 reverts at once, each written as a branch on one flag file:
`| NMatch s arms -> if pl "E3" then n else NMatch s (ct_tr_arms nm nw k arms)`, with
`pl id = read_file FLAG == id`. The seed builds that tree once. The compiler it makes is the
unplanted one while the flag file names no plant, and is the single plant `E3` while the file
says `E3`. In the same tree the suite is cut to the fourteen contract tests, and each `&&`
between a test's sub-cases is a function call instead, so all 46 sub-cases run and each prints
its own `PASS` or `FAIL`. A test fails exactly when one of its sub-cases does, so a row that
reads 13/14 means the full suite passes at most 518 of 519.

- Control: with the flag `none`, 14/14 and exit 0 (the cut suite can pass).
- Each plant: the flag set, `./rail_native test` under a 60 s alarm, one at a time. All 64 ended
  with exit 1; none hung and none was killed.
- Cross-check: the plant the round-2 verifier made (`D2`) was also built alone, as a plain edit
  of `ct_desugar`, and the whole suite run with it: 518/519, exit 1, the one `FAIL` being
  `contract_requires_each_turn_with_ensures`, the case the flag build named for `D2`.

"Fails" is the count of the 46 sub-cases that fail; where it is three or fewer they are named,
otherwise the ones that hold the site most narrowly are. A case name drops its `contract_`.

| Plant | Site (file: function) | Reverted form | Tests | Fails: cases |
|---|---|---|---|---|
| A1 | ast: `at_src_decl` stamps an import's checks | `ct_stamp` not called | 13/14 | 1: t657 |
| A2 | ast: `ct_stamp`, the `result` let | returns n | 11/14 | 6: every `ensures` message case (t652, t653, t661) |
| A3 | ast: `ct_stamp`, the next check of a chain | then-branch not stamped | 12/14 | 2: t661 `first_failing_clause`, t662 `clause_line_gap_hex` |
| A4 | ast: `ct_fill` keeps a file already filled | always overwrites | 13/14 | 1: t657 |
| A5 | ast: `ct_stamp` through `NAt` | returns n | 13/14 | 1: t657 |
| A6 | ast: `ct_is_fail` | always false | 4/14 | 21: every message case, t655, t656, t663 |
| C1 | compile: `compile_checked` stamps the program | not stamped | 8/14 | 17: every message case |
| C2 | compile: `compile_x86` stamps the program | not stamped | 13/14 | 1: t663 |
| C3 | compile: `colp` stops at a clause word | does not | 0/14 | 42 |
| C4 | compile: `colp` stops at a clause word on the next line | does not | 10/14 | 4: t651 `holds`, t653 first, t658 `errors_name_the_head_line`, t662 `clause_line_gap_hex` |
| C5 | compile: `ct_parse`, a parameter named `result` | not refused | 13/14 | 1: t658 `result_parameter_refused` |
| C6 | compile: `ct_clauses`, a clause word with no clause | not refused there | 13/14 | 1: t659 `empty_clause_refused` |
| C7 | compile: `ct_clauses`, a clause that does not parse | not refused there | 13/14 | 1: t659 `clause_parse_error_refused` |
| C8 | compile: `ct_clauses`, a head with no `=` | no error | 13/14 | 1: t659 `head_without_eq_refused` |
| C9 | compile: `ct_clauses`, the clause's line | line 1 | 12/14 | 2: t657, t662 `clause_line_gap_hex` |
| C10 | compile: `ct_slice`, a first-column line ends the head | never ends it | 13/14 | 1: t659 `head_without_eq_refused` |
| C22 | compile: same line, only a first-column line ends it | any new line ends it | 13/14 | 1: t651 `clause_over_lines` |
| C11 | compile: `ct_slice` stops at the next clause word | does not | 6/14 | 14 |
| C12 | compile: `ct_slice` stops at `=` | does not | 0/14 | 44 |
| C13 | compile: `ct_slice`, bracket depth | stays 0 | 13/14 | 1: t651 `words_as_names` |
| C14 | compile: `ct_slice`, a `let` in a clause | not counted | 13/14 | 1: t651 `words_as_names` |
| C15 | compile: `ct_text`, a space only at a gap | always a space | 13/14 | 1: t662 `clause_text` |
| C16 | compile: `ct_tok_src`, a string re-escaped | raw text | 13/14 | 1: t662 `clause_text` |
| C17 | compile: `ct_of` picks one kind | no filter | 6/14 | 26 |
| C18 | compile: `ct_cons_fn` splits f | no split | 5/14 | 28 |
| C20 | compile: `ct_clauses` returns the clauses in order | reversed | 13/14 | 3: t661 `first_failing_requires_both`, `_ensures_both`, `_requires_both_with_ensures` |
| C21 | compile: `ct_clauses` parses a clause with the rest of the file behind it | nothing behind it | 13/14 | 1: t659 `error_inside_a_clause` (the error moves) |
| C23 | compile: `ct_clauses` skips new lines before a clause word or `=` | does not | 13/14 | 1: t659 `head_without_eq_refused` |
| D1 | compile: `ct_desugar`, a parameter named like f | renamed anyway | 13/14 | 1: t651 `tail_rename_respects_shadowing` |
| D2 | compile: `ct_desugar`, requires checks in `f.contract` | moved to the wrapper | 13/14 | 1: t654 `requires_each_turn_with_ensures` |
| D3 | compile: `ct_desugar`, requires order, requires only | reversed | 13/14 | 1: t661 `first_failing_requires_both` |
| D4 | compile: `ct_desugar`, requires order in `f.contract` | reversed | 13/14 | 1: t661 `first_failing_requires_both_with_ensures` |
| D5 | compile: `ct_desugar`, ensures order | reversed | 13/14 | 1: t661 `first_failing_ensures_both` |
| D6 | compile: `ct_chain` places a check at its clause | no position | 12/14 | 2: t655, t656 first (the column) |
| D7a | compile: `ct_desugar`, the head's position, requires only | none | 13/14 | 1: t658 `errors_name_the_head_line` |
| D7b | compile: same, on `f.contract` | none | 13/14 | 1: t658 `errors_name_the_head_line` |
| D7c | compile: same, on f beside `f.contract` | none | 13/14 | 1: t658 `errors_name_the_head_line` |
| D8 | compile: `ct_desugar`, requires only is one function | split in two anyway | 12/14 | 2: t655 (`in f.contract`), t656 `types_lists_f_contract` |
| E1 | compile: `ct_tr` through `NAt` | returns n | 12/14 | 7: t652 `ensures_once_for_a_tail_loop`, six of t653 |
| E2 | compile: `ct_tr` through `NIf` | returns n | 12/14 | 6: the same, less the match case |
| E2a | compile: `ct_tr`, an `if`'s then branch | not walked | 13/14 | 1: t653 `ensures_tail_loop_then_branch` |
| E2b | compile: `ct_tr`, an `if`'s else branch | not walked | 12/14 | 5: t652 `ensures_once_for_a_tail_loop`, four of t653 |
| E3 | compile: `ct_tr` through `NMatch` | returns n | 13/14 | 1: t653 `ensures_tail_loop_match` |
| E4 | compile: `ct_tr` through `NLet` | returns n | 13/14 | 1: t653 `ensures_tail_loop_let` |
| E5 | compile: `ct_tr` through `NLetTup` | returns n | 13/14 | 1: t653 `ensures_tail_loop_let_tuple` |
| E6 | compile: `ct_tr`, a `let` that binds the name | guard removed | 13/14 | 1: t651 `tail_rename_respects_shadowing` |
| E7 | compile: `ct_tr`, a tuple `let` that binds it | guard removed | 13/14 | 1: t651 `tail_rename_respects_shadowing` |
| E8 | compile: `ct_tr_arm`, a pattern that binds it | guard removed | 13/14 | 1: t651 `tail_rename_respects_shadowing` |
| E10 | compile: `ct_self_call`, all k arguments | the name alone | 13/14 | 1: t658 `short_self_call_not_renamed` |
| E11 | compile: `ct_head` through a bracketed head | step removed | 13/14 | 1: t653 `ensures_tail_loop_parenthesized_head` |
| E12 | compile: `ct_tr` renames a self tail call | never | 12/14 | 7: t652 `ensures_once_for_a_tail_loop`, six of t653 |
| P1 | compile: `pdcl` sends a head to `ct_parse` | never | 0/14 | 45 |
| P2 | compile: `pprog_pin` splits f | `cons` | 5/14 | 28 |
| G1 | compile: `cg_bi3`, arm64 `.contract_fail` | removed | 5/14 | 35 (`'.contract_fail' is not defined`) |
| G2 | compile: `cg_bi3`, the message goes to fd 2 | fd 1 | 13/14 | 1: t650 `message_on_stderr` |
| G3 | compile: `cg_bi3`, exit 1 | exit 0 | 7/14 | 23: every violated case |
| X2 | compile: `x86_cg_bi3`, x86 `.contract_fail` | removed | 13/14 | 1: t663 |
| X3 | compile: x86, stdout flushed first | no `fflush` | 13/14 | 1: t663 |
| X4 | compile: x86, the message goes to fd 2 | fd 1 | 13/14 | 1: t663 |
| X5 | compile: x86, exit 1 | exit 0 | 13/14 | 1: t663 |
| T1 | types: `hm_clause` names the clause's kind | always requires | 13/14 | 1: t656 `ensures_str_refused` |
| T2 | types: `hm_clause` refuses an int | int allowed | 13/14 | 1: t655 |
| T3 | types: `hm_if` sends a check to `hm_clause` | never | 12/14 | 2: t655, t656 first |
| T4 | types: `hm_bi2`, `.contract_fail` is any type | removed | 13/14 | 1: t656 `types_lists_f_contract` (`nonneg : int -> dyn`) |

Seven of the cases above were added on 2026-12-19 (commit `9a65660`), after the claims and the
sites were listed and before any plant was run, and seven plants are held by one of them alone:
`G2` (the message on stderr: every other case reads both streams as one), `C22` (a clause that
goes on over an indented line), `E2a` (the self tail call in a then branch), `D7a` to `D7c` (an
error about the function names its head's line) and `C21` (an error inside a clause is placed
where it is). The other two hold claims: `ensures` is checked once for a tail loop (t652) and
clauses of the two kinds may come in either order (t661). The first pass had removed two sites
no program reaches instead of testing them: `ct_tr`'s zero-parameter self reference and a
contract split in `pprog_pin`'s keyword branch.

| Claim (where) | Case |
|---|---|
| a violation prints `file:line: contract violated: ...` and exits 1 (CHANGELOG, here) | t650, t652 |
| the line goes to stderr; what the program printed stays on stdout (CHANGELOG, here, language reference) | t650 `message_on_stderr` |
| `requires` at entry and on each turn of a self tail loop, with or without `ensures` (CHANGELOG, here, language reference) | t654 (both forms) |
| `ensures` before the return, against the caller's arguments; a self tail loop stays a loop | t652, t653 |
| `ensures` once for a tail loop, not on its turns (here, language reference) | t652 `ensures_once_for_a_tail_loop` |
| a self call not in tail position is checked in full each time (here) | t652 `ensures_non_tail_self_call_each_return` |
| a function passed as a value goes through the checks (here) | t650, t652 `function_as_value_*` |
| the rename skips a name a `let`, tuple `let`, pattern or parameter binds (here, `ct_tr` comment) | t651 `tail_rename_respects_shadowing` |
| the type gate refuses a clause that is not a bool, an int included; an `if` condition may be an int | t655, t656; master's int-condition cases |
| the first failing clause is named; clauses in the order written, the two kinds in any order | t661 |
| the file is the function's own, an import's included; the line is the clause's | t657, t662 |
| a clause is quoted as written, a gap one space, a hex literal in decimal | t662 |
| a clause may use `let`, brackets and several lines; the words are names elsewhere | t651 |
| refused: `result` parameter, empty clause, no `=`, a clause that does not parse | t658, t659 |
| with requires clauses only f stays one function; `rail types` lists `f.contract` beside `f` otherwise | t656 |
| x86-64 emits the same check with the file, after a flush, to fd 2, exit 1 | t663 (the assembly text; running it is CI's) |

Claims no suite case holds, and what each rests on:

| Claim | Status |
|---|---|
| no contract, same assembly; 101 programs (CHANGELOG, here, language reference) | a measurement, repeated 2026-12-19 (No contracts, same bytes). The suite has no master seed to compare with. Next step: a CI job that builds the previous release's seed and runs the comparison. |
| no program in the tree used `requires` or `ensures` as a name | measured 2026-12-19 on master `cd15efd`: `grep -rnw` finds the words in four `.rail` files, each time in a comment |
| a lambda cannot carry a contract | scope, measured 2026-12-19: `\x requires x > 0 -> x` is refused by the lambda parser with the same message on master's seed; in `\x requires -> ...` the word is a parameter |
| the x86-64 program runs and exits 1 | open: no x86-64 machine here. The same file built for arm64 prints `4500001500000`, `2` and exits 1 with the message on stderr (measured 2026-12-19), which is what `x86_cases.json` expects. Next step: CI's numerics-x86 job prints `ok x86_contract_violated` on the pull request |
| Linux ARM64 | open, stated as not run: `rail_native linux` builds a static aarch64 ELF of a contract program (measured 2026-12-19), and nothing has run one. Next step: run it on the Pi, expect exit 1 and the message |
| qualified imports | open, a defect of qualified imports stated under Not checked, measured 2026-12-19: through `import "lib.rail" as L` a function with an `ensures` clause is refused at link (`'nonneg.contract' is not defined`), one with `requires` clauses only runs and names `lib.rail`, and master's seed refuses a contract-free `root n = isq n 0` the same way (`'isq' is not defined; did you mean 'L_isq'?`). Whether `import ... as M` is rebuilt or removed is not decided (language reference, Known defects). Next step, if it is rebuilt: the prefix pass renames the calls inside the import's own functions, then a case with `L_pos_sqrt` |

### Final verification, 2026-12-20

The final review ran the branch's own audit against its own claims and found three programs
that were wrong and two conditions no case held. Each is fixed or held now; every row below was
planted on the seed `b95a4109...` and the result is as run.

| what was wrong | fix | case | with the fix reverted |
|---|---|---|---|
| a library with a contract imported under two spellings of its path (or through a diamond) was refused: `'_pos' is defined twice` | `ast_key` keys `.contract_fail FILE REST` without FILE (`ast_key_callee`), so the two readings are one declaration again | t657 `contract_in_an_import_read_twice` | the two-spelling and the diamond programs are refused (`'_pos' is defined twice`); t657 fails |
| a self tail call in the body of a lambda applied where it is written was not renamed: the loop overflowed the stack and `ensures` was checked on later turns | `ct_tr` walks that body (`ct_tr_lam`) | t653 `contract_ensures_tail_loop_applied_lambda`, t652 `contract_ensures_once_for_an_applied_lambda_loop` | `rail: stack overflow`, and `once` reports a violation; t653 and t652 fail |
| (new site) the walk reads the lambda through the parser's positions | `ct_lam_params` | t653, the same case | built alone: `rail: stack overflow` and the violation, as the row above |
| (new site) the walk stops where the lambda's parameter binds the name | `has nm ps` in `ct_tr_lam` | t651 `contract_tail_rename_respects_a_lambda_parameter` | built alone: the program prints 7 for 107 |
| a `requires` clause that holds changed what a closure-returning function returned | `push_captured` tags a parameter held in a register before it goes into the closure (a defect on master `cd15efd`, not of contracts) | t664 `closure_captures_a_register_parameter`, t651 `contract_closure_result` | both programs print 4 for 7; t664 and t651 fail |
| unheld: `ct_parse` refuses a parameter named `result` only beside an `ensures` clause | none needed | t651 `contract_result_parameter_with_requires_only` | `h result requires result > 0 = result + 1` is refused with the ensures message |
| unheld: `ct_slice` counts square brackets in its depth | none needed | t651 `contract_word_inside_square_brackets` | `unexpected ',' in the requires clause of 'k'` |

`ct_tr_lam` has no test of the argument count: a lambda written with more or fewer arguments
than parameters is refused by the type gate (measured: `passes 1 argument to a function of 2`,
`passes 2 arguments to a function of 1`), so no program reaches the difference. `ct_slice`'s
`depth == 0 &&` on its newline branch is in the same state: the reviewer's probe found no
program it changes.

How it was run: three scratch trees, each one build by the seed. The first holds the reverts of
rows 1, 2, 5, 6 and 7 together and ran the full suite: 515/520, exit 1, with t651, t652, t653,
t657 and t664 failing. Rows 3 and 4 were each built alone (row 3 hides row 4) and run against the
same nine programs, which the seed itself answers right. A test stops at its first failing
case, so the three t651 rows were also checked one program at a time with the first build.

## The first rung toward static discharge

Rattle discharges its clauses at compile time and carries the proof to the bytes. Rail's run-time
check is the first rung on that ladder, and the later rungs build on it:

1. **Now: the clause is in the tree, typed and checked at run time.** Every clause is a bool
   expression with a position, in a known place (the top of the body or of the wrapper). It
   fails loudly, so a wrong clause is found when it is exercised.
2. **Next: discharge the easy ones, and say so.** A pass between the type gate and the code
   generator walks each call site. It collects what is known there: constant arguments, the
   conditions of the enclosing `if`s and guards, the `ensures` of the calls whose results flow
   in. It tries to prove each `requires` from those facts over 63-bit wrapping integers, with
   intervals and linear facts first. A clause it proves loses its run-time check at that site,
   and the compiler writes the proof obligation and its discharge into a record beside the
   binary. Everything else keeps its check. The gate for this rung: a planted wrong proof must
   be refused by an independent checker of the record.
3. **Then: loops.** Inferred or written invariants for self tail loops, so that `ensures` can be
   proved for every turn and not only checked for the outermost call.
4. **Then: tie the proof to the bytes.** Translation validation (`docs/research/` ranks it
   item 7) checks that the binary computes what the proved tree says. This is the property
   Rattle claims: a proof that reaches the executable.

Each rung keeps the run-time check as the fallback. A clause nothing proves is still checked, so
discharging is an optimization that must be justified and never a silent loss of a check.
