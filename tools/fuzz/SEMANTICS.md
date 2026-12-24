# Independent semantic differential testing, milestones 1 to 3

`semantic.py` complements `diff_fuzz.rail`. Its reference evaluator runs in
CPython rather than in a binary built by Rail. It imports no Rail compiler code
and uses no compiler result to calculate expected values. Python 3.10+ and the
standard library are sufficient; this is deliberately an external testing tool,
not a new Rail runtime dependency.

## Run

From the repository root on a machine that can execute `rail_native`:

```sh
python3 -m unittest discover -s tools/fuzz -p 'test_semantic.py' -v
python3 tools/fuzz/semantic.py --seed 42 --cases 50 --output /tmp/rail-semantic-42
python3 tools/fuzz/semantic.py --replay /tmp/rail-semantic-42/seed-42-case-8-tail/case.json
python3 tools/fuzz/semantic.py --seed 2026 --cases 100 --keep-going --output /tmp/rail-campaign-2026
```

The replay path is an example: use the path printed on failure. Use a fresh
output directory for each campaign; existing repros are never overwritten.
`--compiler /absolute/path/to/compiler` selects another seed, and `--repo`
selects the working directory for compiler resource lookup. This first milestone
targets native macOS ARM64, using the existing `--out-prefix` compiler interface.

Each campaign runs 21 hand-written controls (`controls()` in
`semantic.py`) followed by `--cases` generated
expressions. Every expression is tested in four positions: a function's tail
body, a `show` argument, a let-bound value, and a comparison operand. The
comparison wrapper checks equality to the independently evaluated reference
integer and must print 1. This checks the whole value, not just its sign.
Thus 20 generated expressions plus
21 controls result in 164 native comparisons. Reduction and replay preserve the
failing position. Older saved cases without a position replay as arguments.
Generation is seeded, depth-limited (default 3, maximum 5), and uses
only in-scope variable names. Leaf literals are mostly in `[-10, 10]`, with one
in eight drawn from the 16-bit tagged-immediate boundary (32767, 32768, 65536,
16777216 and negatives), where ARM64 codegen has miscompiled before. Out-of-domain generated expressions are counted
and regenerated, with a bounded rejection budget. Saved ASTs are the durable
replay format; Python version and schema version are recorded.

The `examples` CI job runs the oracle tests and a fixed seed-42 campaign of 20
generated cases plus the controls. Failure repros are uploaded as a CI
artifact. Larger local campaigns can use different seeds and depths.

## Milestone 2 (2026-09-07): floats, functions, loops

- **Floats are compared bit-exactly.** Rail prints with `show_float_exact`
  (`%.17g`) and CPython formats the same double with the same spec; both are
  correctly rounded, so the strings agree iff the bits agree. Float literals
  are dyadic rationals and a few boundary values (`2^52`, `1 + 2^-52`, `0.1`),
  rendered with 17 significant digits, which `atof` parses exactly. Dotted
  operators (`+. -. *. /.`) require two floats; bare operators on two floats
  are IEEE binary64 as in Python; `%` on floats is out of domain; results must
  be finite, zero or normal, and at most 1e30 in magnitude.
- **Mixed int/float arithmetic is included by default** (`--no-mixed` excludes
  it) since 2026-09-11, when `known/mixed_int_from_fn` was fixed.
- **Hoisted user functions** (`fn2`): one to four parameters, body drawn from
  the same grammar in bare operators, applied to generated arguments. This is
  the thin-inference zone (float-ness known only from call sites).
- **Tail-recursive loops** (`loop`): `name n acc = if n == 0 then acc else
  name (n - 1) (acc OP c)` with int or float accumulators and constants from
  the boundary set; `n` in 0..12.
- **Static kinds.** Every subtree, taken or not, must be well-kinded (no
  mixed if-branches, no dotted op on ints, no mixed comparison), so a dead
  branch cannot smuggle an ill-typed program past the evaluator.
- Hoisted names come from a per-campaign counter, so a seed is deterministic.
  `--no-floats` restores the milestone 1 grammar.

## Milestone 3 (2026-11-18): the rewrites that changed answers

Three optimizer rewrites printed wrong answers on 5c2ef0f and no generated
program had their shape. The grammar now has them, and each is also a control:

- **Loops whose exit test is not `n == 0`** (`loop` steps `accstop` and
  `neglt`): `name n acc = if acc >= c then acc else name (n - 1) (acc + 1)` and
  `name n acc = if n < 0 then acc else name (n - 1) (acc + c)`. Int only; the
  reference refuses an `accstop` that would run more than 64 steps.
- **Folds whose lambda parameter shadows a name in scope** (`fold`):
  `fold (\a _ -> a + a) init (range k)` and `fold (\a b -> a + b) init (range k)`
  with `k` in -3..8 (a negative range is empty) and the parameter drawn from
  the enclosing scope half the time.
- **Callees that print** (`ticks`): `name n + name n`, where `name` calls a
  function that prints `t` and returns its argument. The reference counts the
  lines (`printed_first`), so this is the one place the expected output is more
  than one line: every call must print, and only when its branch is taken.

Proof it can fail: `--cases 0` against the 5c2ef0f compiler fails all 5 new
controls in all 4 positions (20 of 84 comparisons); the same run on the fixed
compiler passes 84 of 84.

First campaign result: 8 of 8 remaining failures on seeds 42 and 2026 reduce
to one program, `mul2c a b = a * b` returning 0.12500000000000006
(`known/float_param_bare_mul_lsb`).

## Specified subset

Programs are pure expressions wrapped in `main`, print exactly one value and
a newline (plus the lines milestone 3's printing callees write), then return 0. The JSON AST is independently evaluated and rendered
as Rail source. This is **an AST interpreter, not a parser for arbitrary Rail**.

- Integer literals and all evaluated arithmetic intermediates lie in
  `[-2^40, 2^40]`. Arithmetic is mathematical within that interval. Overflow is
  out of domain, not assigned wrapping semantics.
- Addition, subtraction, multiplication, signed division and remainder.
  Division truncates toward zero. Remainder is `a - trunc(a / b) * b`.
  Evaluated division by zero is out of domain.
- `if a < b then c else d` evaluates only the selected branch. A fixed control
  places division by zero in the unselected branch to check laziness.
- Nonrecursive `let`, lexical variable lookup, single-argument functions,
  first-class closures and application. Closures capture the environment at
  definition; shadowing at the call site cannot replace a captured binding.
  Call-by-value evaluation is left to right. Apart from milestone 3's printing
  callees the subset has no effects, so it does not test the ordering of side effects.
- Integer list literals, `length`, and `head`/`tail` on nonempty lists.
- The reference interpreter has shared evaluation fuel (10,000 AST visits).
  Exhaustion is an out-of-domain condition, never a matching native timeout.

The grammar of milestones 2 and 3 above adds floats, hoisted functions, tail
loops, folds and printing callees to this subset. Excluded for now: integer
overflow, recursion other than those tail loops, ADTs/pattern
matching, effects, arbitrary source parsing, FFI, GC stress and cross-backend
execution. A disagreement is a **candidate** compiler, renderer, or oracle bug;
it is not automatically a confirmed miscompilation.

## Failure handling and shrinking

Every compilation gets a new temporary directory and explicit output prefix.
A zero compiler exit without a fresh executable is a compile failure. Compilation
and execution statuses are checked separately. Output comparison preserves all
bytes after UTF-8 decoding; extra stdout, nonempty stderr, and nonzero exits do
not pass because the first output line happens to match. Per-process timeouts
default to ten seconds and terminate the process group, including descendants.

By default the campaign stops at the first failure and exits nonzero (CI mode).
`--keep-going` saves every failing expression/position and completes the campaign,
then exits nonzero if any failed. Failures are not deduplicated into presumed
root causes, so a second bug is not hidden by the first; reduction budgets apply
per failure and large failing campaigns can take longer. It saves original
and minimized `.rail` files plus JSON containing both ASTs, expected/actual
results, process exits, logs, compiler SHA-256, seed and case index. Compile and
runtime failures are saved too, rather than silently excluded from success.

The reducer tries subexpressions, small constants, list deletion and recursive
replacements. It independently re-evaluates candidates, rejecting unbound,
ill-typed, or out-of-domain candidates, and preserves the original failure
category. Each accepted candidate decreases AST size or literal magnitude.
`--reduce-steps` bounds compiler trials (default 50). Reduction is greedy and
budgeted, not guaranteed globally minimal. The final candidate is rerun; if the
failure is unstable it falls back to the original and records stability.

`case.json` can be replayed after a compiler repair: exit 0 means the saved case
now agrees. Review a case before promoting it into the compiler's permanent
suite; expected values come from the independent interpreter and can be checked
by hand in the minimized source.

## Trust boundary

This adds implementation diversity, not a proof of correctness or a solution to
trusting-trust. The evaluator and generator are new code that can be wrong. Unit
tests check hand-calculated arithmetic and closure controls; injected compiler
faults check that full output, missing executables, failures, timeouts, reduction,
and replay are handled honestly. The existing broader Rail-side fuzzer remains
useful and unchanged.
