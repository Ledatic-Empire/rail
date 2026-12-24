# Rail Builtins Reference

Every built-in function available without importing any module. These are compiled directly into the generated ARM64 assembly.

## I/O

### `print`

Print a value to stdout followed by a newline.

```rail
print "hello"           -- prints: hello
print 42                -- prints: 42
print (show (3 + 4))    -- prints: 7
```

Integers are printed as decimal numbers. Strings are printed as-is. For other types, use `show` first.

### `show`

Convert a tagged integer to its string representation.

```rail
show 42      -- returns "42"
show (-7)    -- returns "-7"
show 0       -- returns "0"
```

Also works on floats:

```rail
show 3.14    -- returns "3.14"
show (1.5 + 2.25)  -- returns "3.75"
```

### `read_file`

Read the entire contents of a file as a string. Returns an empty string if the file does not exist.

```rail
let content = read_file "/tmp/data.txt"
```

### `write_file`

Write a string to a file, creating it if it does not exist, overwriting if it does. Returns 0
when the file was written. When the file cannot be opened (a missing directory, no permission)
it prints `rail: write_file: cannot open <path>` on standard error and returns 1 (since
2026-10-30; it returned 0 either way before). The string is written up to its first NUL byte.

```rail
let r = write_file "/tmp/output.txt" "hello, world"   -- 0 when written, 1 when not
```

### `shell`

Execute a shell command and return its stdout as a string.

```rail
let date = shell "date +%Y-%m-%d"
let files = shell "ls -1 /tmp"
```

The entire stdout output is returned, including trailing newlines. Use `split` to clean it up:

```rail
let date = head (split "\n" (shell "date"))
```

### `cat`

Concatenate a list of strings into one string (equivalent to `join "" list`).

```rail
cat ["hello", " ", "world"]    -- returns "hello world"
cat [show 1, "+", show 2]      -- returns "1+2"
```

## Lists

### `head`

Return the first element of a list.

```rail
head [10, 20, 30]    -- returns 10
head ["a", "b"]      -- returns "a"
```

Calling `head` on an empty list returns `0`. (Rail runtime safety: both `head []` and `head` on a non-list return `0` rather than segfaulting.)

### `tail`

Return all elements except the first.

```rail
tail [10, 20, 30]    -- returns [20, 30]
tail [1]             -- returns []
tail []              -- returns [] (tail on a non-list also returns [])
```

### `cons`

Prepend an element to a list.

```rail
cons 1 [2, 3]        -- returns [1, 2, 3]
cons "a" []          -- returns ["a"]
```

### `append`

Concatenate two lists, or concatenate two strings.

```rail
append [1, 2] [3, 4]     -- returns [1, 2, 3, 4]
append "hello" " world"  -- returns "hello world"
```

The `+` operator on strings also calls `append`:

```rail
"foo" + "bar"    -- returns "foobar"
```

### `length`

Return the number of elements in a list, or the number of bytes in a string (`length "héllo"`
is 6: the text is UTF-8 and `é` is two bytes).

```rail
length [1, 2, 3]     -- returns 3
length []            -- returns 0
length "hello"       -- returns 5
```

### `map`

Apply a function to every element of a list.

```rail
double x = x * 2
map double [3, 5, 7]           -- returns [6, 10, 14]
map (\x -> x + 10) [1, 2, 3]  -- returns [11, 12, 13]
```

Lambdas work correctly with `map`.

### `filter`

Keep only elements that satisfy a predicate.

```rail
gt2 x = if x > 2 then true else false
filter gt2 [1, 2, 3, 4, 5]    -- returns [3, 4, 5]
```

Inline lambdas work in `filter`, including ones that capture outer values:

```rail
filter (\x -> x > 2) [1, 2, 3, 4, 5]    -- returns [3, 4, 5]

let lo = 2
filter (\x -> x > lo) [1, 2, 3, 4, 5]   -- captures `lo`; returns [3, 4, 5]
```

Named predicate functions read more clearly for anything non-trivial.

### `fold`

Left fold over a list with an accumulator.

```rail
add a b = a + b
fold add 0 [1, 2, 3, 4, 5]    -- returns 15
```

`fold f init [a, b, c]` computes `f (f (f init a) b) c`.

Multi-argument lambdas work directly:

```rail
fold (\a b -> a + b) 0 [1, 2, 3, 4, 5]    -- returns 15
```

Named 2-argument functions are equally fine.

### `reverse`

Reverse a list.

```rail
reverse [1, 2, 3]    -- returns [3, 2, 1]
```

### `join`

Join a list of strings with a separator.

```rail
join "-" ["a", "b", "c"]    -- returns "a-b-c"
join ", " ["one", "two"]    -- returns "one, two"
join "" ["hello", "world"]  -- returns "helloworld"
```

### `range`

Generate a list of integers from 0 to N-1.

```rail
range 5     -- returns [0, 1, 2, 3, 4]
range 0     -- returns []
range 1     -- returns [0]
```

## Strings

### `chars`

Split a string into a list of single-character strings.

```rail
chars "abc"    -- returns ["a", "b", "c"]
chars ""       -- returns []
```

### `split`

Split a string at a one-byte delimiter.

```rail
split "," "a,b,c"          -- returns ["a", "b", "c"]
split " " "hello world"    -- returns ["hello", "world"]
split "\n" "line1\nline2"  -- returns ["line1", "line2"]
```

**Important**: `split` reads only the **first** byte of its delimiter; it is not a set of delimiters, and not a substring. A string literal delimiter that is not exactly one byte is a compile error (since 2026-12-11) that names the fix: `str_split` for a longer one, `chars` for the empty one. A delimiter computed at run time is not judged:

```rail
let d = "ab"
split d "xaybz"       -- uses only "a" -> ["x", "ybz"]   ("b" is NOT a delimiter)
split "ab" "xaybz"    -- compile error: write `str_split "ab" "xaybz"`
```

For multi-character (substring) delimiters, use `str_split`.

### `append` (strings)

Concatenate two strings:

```rail
append "hello" " world"    -- returns "hello world"
```

Also available via the `+` operator on strings.

There is no `trim` builtin: a call to it is refused at link (`'trim' is not defined`). To keep
the first line of a string, define it in your program: `trim s = head (split "\n" s)`.

## Names, errors, arrays and string edges

### Builtin names are reserved

A top-level definition whose name is a builtin's (`range a b = ...`) is a compile error. Until
2026-11-18 it compiled and every call still reached the builtin. Since 2026-12-18 that
includes the `cat` helper many programs carried (`cat xs = join "" xs`): it is refused with the
fix named. Delete it, and where `cat` was passed as a value write `\xs -> cat xs`.

### `dyn`

`dyn x` is `x`, read by the type checker as dynamically typed from there on. It compiles to
nothing. The compiler refuses a program whose types clash (docs/TYPES.md); `dyn` is how a
program says that a value's type is only known when it runs: a list that mixes tags and
payloads, an array used as a record, a lookup that answers `""` for a missing key.

```rail
let rec = dyn store          -- an array whose slots hold different types
let n = arr_get rec 2        -- an int here
let certs = arr_get rec 0    -- an array there
```

Whatever is read out of a `dyn` value is `dyn` too, and a `dyn` value is accepted anywhere, so
nothing downstream of it is checked until it meets a typed slot.

### `error`, `is_error`, `err_msg`, `try`

`error "msg"` raises an error. Inside `try (\_ -> body) (\e -> handler)` it leaves the body
and the handler runs with the message. With no handler it stops the program (since
2026-12-18): stderr gets `rail: unhandled error: <msg>` and, on the next line, `  raised at
<file>:<line>:<column>` (the file an imported function came from, or the program's own), and
the exit code is 1. Nothing after it runs. Until that day the error was returned as a value
and the program went on (it printed, wrote files and computed with the value) until `main`
returned.

A value the program looks at keeps the old meaning: the compiler evaluates it inside a handler
of its own (`err_capture`, `tools/compile.rail`) that turns an error into an error value, which
`is_error v` tells from an ordinary value and `err_msg v` reads. It does so for `let r = E` when
the rest of the body inspects `r`, for `E` written directly as the argument of `is_error` or
`err_msg`, and for an argument passed to a parameter the function inspects. A name is inspected
where `is_error` or `err_msg` is applied to it, where it is passed straight to a parameter that
is inspected (so `let r = safe_div 4 0` then `check r` keeps `r` a value when `check` tests its
parameter, and so does a wrapper `report r = check r`), and where `let s = r` binds an `s` that
is. "Straight" takes in an `if` or a `match` that yields the name in a branch: `let s = if c
then r else 0` followed by `is_error s` inspects `r`. A name bound again (`let r = ...` a second
time, a lambda's parameter, a pattern variable) is another name from there on, so the first
binding is inspected only by what is written before the second (t724), and `_` is a binding
like any other. A local named like a function is a closure where it is called, not that
function: in `run check v = check (may v)` the parameter `check` says nothing about what it
inspects, even when a function `check` exists that does, so `may v` is not captured and an
error stops the program there (t725; until 2026-12-20 it was captured and the program went on).
Where the local's scope ends the name is the function again.

An expression is wrapped only when it can raise: a call of `error`, of a function whose body can
reach one (a function of no parameters is called by its name alone, so `boom = error "b"` then
`let r = boom` is one), of a local (a parameter, a `let`, a lambda parameter or a pattern variable is a
closure whose body is not known, even when it is named like a function), of an expression, or
of a builtin that runs a closure it is given where it is called (`map`, `filter`, `fold`, `try`
and `fiber_await`), so `let r = map inv [1, 0]` followed by `is_error r` keeps the error `inv 0`
raised. An expression whose calls reach no `error` is left alone, so a recursion or a loop that
inspects what cannot raise costs nothing (t718). `spawn`, `spawn_thread` and `join_thread` run
nothing in the caller: a fiber's body runs at its `fiber_await`, and a worker's error is its own
thread's (below).

A raise ends the evaluation where it happens. The wrapped expression stops at the `error` and
the binding becomes the error value, so whatever the called function would have done after that
point does not run. With `process x = let r = may_fail x` / `let _ = print "cleanup"` / `r`,
the call `let v = process (0 - 1)` followed by `is_error v` prints nothing from `process`, where
before 2026-12-18 it printed `cleanup` and returned the error value. Code that must run either
way goes before the call or into a `try` handler.

What is not followed raises past the capture and stops the program: an error kept in a list, a
tuple or a closure before anyone looks, and an error passed through a closure call, such as
`apply check (safe_div 4 0)` with `apply f x = f x` (the compiler does not know what a
parameter's call will inspect). Each needs a `try` where the value is computed (`apply check
(try (\_ -> safe_div 4 0) (\m -> 0 - 1))`), or a direct call (`check (safe_div 4 0)`).
t719 pins both the limit (a closure call; a list, a tuple and a closure) and the fix.

Each thread has its own handlers (since 2026-12-18, t710, t711, t719): a capture or a `try` on
a `spawn_thread` worker catches only what that worker raises, a worker's `error` is not caught by
a `try` its spawner is in (it stops the program), and two workers capturing at the same time do
not touch each other's handlers. A value a worker captured and nobody inspected is counted when
`main` returns, whether the worker has been joined or is still running, and is named with its
own message and place. An error one thread captured and another inspected is inspected (t726):
a worker's error that `main` looks at after `join_thread` does not count, and does not hide one
`main` kept itself. The report names the last error kept by a thread that has one of its own
it never inspected, the main thread first, then the latest spawned. That can be an error the
program did inspect: a thread's last kept one when an earlier one of its is the one nobody
looked at, or a worker's own when another thread inspected it and a second worker's is the one
left. The exit code is right in each case. A `main` that returns while a worker is between
capturing an error and inspecting it sees that error as kept. A capture on the main thread
while a worker is live uses main's own handlers. A reported message is cut at 255 bytes.

The cost of a capture that can raise is a `try` per evaluation: one closure allocated for the
expression (t722), a handler frame and a closure call. Measured 2026-12-20 on an M4 Pro Mac, with
the three programs written out in `docs/LOUD_ERROR_AUDIT.md`: 10 million iterations of `let r =
half i` / `is_error r`, where `half` can raise but never does, take 0.06 s of user time, against
0.03 s on cd15efd (master before this change, which had no capture and let the error through
as a value). With four `spawn_thread` workers running 20 million such iterations each, the run
takes 3.4 to 3.7 s (7.4 s of system time), against 0.06 to 0.07 s on cd15efd, whose loop
allocates nothing: each capture allocates its closure, and while a thread is live every allocation takes
the allocator's mutex. On the stack, a recursion that can raise and captures at every level
runs out of the 256 MB main stack several times sooner than a plain one (`rail: stack overflow`;
700000 levels ran and 800000 did not, where cd15efd ran 4000000). Inside a `try`, such a
binding's own check sees the error first. A captured error nobody looks at still ends the
program with exit 1 when `main` returns, named with its place.
Errors the compiler writes itself (an authenticated verifier's `reject:`) carry no place. The
x86-64 back end, which has no `try`, keeps every error as a value.

```rail
safe_div a b = if b == 0 then error "div by zero" else a / b
let r = safe_div 4 0
is_error r                                   -- true: r is inspected, so it is a value
err_msg r                                    -- "div by zero"
try (\_ -> error "boom") (\e -> 0 - 1)       -- -1
let x = safe_div 1 0                         -- x is never inspected: the program stops here
```

### Arrays

`arr_new n v`, `arr_get a i`, `arr_set a i v`, `arr_len a`. An index outside
`0 .. arr_len a - 1` in `arr_get` or `arr_set`, and a negative length to `arr_new`, end the
program with a message on stderr and exit code 1 (`rail: array index out of bounds`,
`rail: arr_new: negative length`). Float arrays are checked the same way since 2026-11-19.
The x86_64 backend emits the same checks; they are assembled on every CI run and executed
only by CI's `numerics-x86` job.

### Float arrays

`float_arr_new n v` makes an array of n doubles, each v. `float_arr_get a i`,
`float_arr_set a i v`, `float_arr_len a`.

```rail
let a = float_arr_new 3 1.5
let _ = float_arr_set a 1 4.0
float_arr_len a        -- 3
float_arr_get a 1      -- 4.0
```

`float_arr_to_f32_file path a n` writes the first n elements as little-endian float32 (4n
bytes) and `float_arr_from_f32_file path a n` reads n float32 values into `a`. The path comes
first. Both return 1.

### `str_sub`, `str_replace`, `str_split`

`str_sub s start count` clamps to the string: a start past the end gives `""`, a count past
the end gives what is there, a negative start counts as 0. `str_replace old new s` with an
empty `old` returns `s`. `str_split delim s` with an empty `delim` returns `[s]`.

### Literal type errors

Arithmetic on a string, list, tuple or lambda literal (`"a" - 1`), such a literal passed to a
top-level function that does arithmetic on that parameter, and a call to a name bound to a
literal (`let g = 5` then `g 3`) are compile errors. Since 2026-12-05 they are cases of the
type gate, which infers types and refuses any clash between two concrete types at
`file:line:col`, however the value got there (`docs/TYPES.md`). `./rail_native types file.rail`
prints every function's type and the same errors.

### Argument counts

A call that gives a builtin or a top-level function more or fewer arguments than it takes is
a compile error (`'range' takes 1 argument(s), called with 2`). Builtins have been checked
since 2026-11-19: before, an extra argument was dropped (`range 1 8` was `range 1`) and a
missing one read whatever was in the register. The channel, fiber, `spawn`, `send` and `recv`
names are not checked, because programs also bind them as foreign functions of other arities.

### Integer range

Integers are 63-bit: -4611686018427387904 to 4611686018427387903. A literal outside that range
is a compile error. Arithmetic past it wraps without notice (`4611686018427387903 + 1` is
-4611686018427387904). Division and remainder by zero do not stop the program: `a / 0` is 0
and `a % 0` is `a` (measured on ARM64; the x86_64 backend has emitted the same answers since
2026-11-19, executed by CI only).

### Recursion depth

A call that is not a tail call uses the machine stack. A recursion deep enough to exhaust it
ends the program with `rail: stack overflow in NAME (recursion too deep)` on stderr, NAME the
function whose frame did not fit, and exit code 1. The stacks: the main thread's 256 MB (tens of
millions of frames; the check stops 254 MB down), a `spawn_thread` thread's 528 KB (512 KB for
Rail frames), a `spawn` fiber's 64 KB (with 16 KB more below it for the runtime), and on Linux
ARM64 the main stack's `ulimit -s` less 1 MB. Every function and every lambda compares its new
frame with the stack's limit (x28) after its prologue, two instructions a call (a lambda is named
`<lambda>`, since 2026-12-18; before, only
the main stack's overflow said so, without the name, since 2026-11-19, and a thread's died as
`Illegal instruction: 4`, a fiber's as `Bus error: 10`, Linux's as `Segmentation fault`). A
runtime function that recurses past the limit (`show` of a list nested a million deep) says
`rail: stack overflow (recursion too deep)` on the main stack and dies by its signal elsewhere.
The x86-64 back end has no check (`tools/x86_rt.s` installs no handler, so a runaway recursion
meets the kernel's SIGSEGV; not executed here, CI runs x86-64). Write the loop as a tail call (an
accumulator) and it runs in constant stack.

### Bits and bytes

`bit_and a b`, `bit_or a b`, `bit_xor a b`. `shl x n` shifts left and `shr x n` shifts right
without sign extension, both on the 64-bit machine word with the result cut back to 63 bits:
`shl 1 62` is -4611686018427387904 and `shr (0 - 1) 60` is 15. `rotl x n` and `rotr x n`
rotate the 64-bit word, so a bit rotated past the top is lost to the tag (`rotr 1 1` is 0);
for 32-bit rotations mask and combine `shl` and `shr`. `mul_shr a b s` is `(a * b) >> s` with
the product kept exact in 128 bits (`mul_shr 6 7 1` is 21): the fixed-point multiply.

`byte_at s i` is the byte at offset i of a string or byte buffer, as an int;
`byte_set s i v` stores one. Neither checks i against the length: an offset past the end
reads or writes whatever is there. `char_to_int c` is the first byte of a string (0 for
`""`) and `char_from_int n` is the one-byte string for n.

```rail
bit_and 12 10          -- 8
bit_xor 12 10          -- 6
shl 1 10               -- 1024
byte_at "abc" 1        -- 98
char_from_int 98       -- "b"
```

### Searching and parsing strings

The needle comes first. `str_find needle s` is the byte offset of the first match or -1;
`str_contains needle s` is a bool: test it with `if`, or compare it with `true` (comparing it
with `1` is a type error). `show` of it prints `1` or `0`.

```rail
str_find "l" "hello"         -- 2
str_find "z" "hello"         -- -1
str_contains "ell" "hello"   -- true
```

`parse_int s` reads a leading decimal integer and stops at the first other character:
`parse_int "12abc"` is 12 and `parse_int "abc"` is 0, with no error. `parse_float s` is the
correctly rounded double (the conversion the compiler uses for literals); `parse_float "abc"`
is 0.

### More I/O

`read_line 0` returns the next line of stdin without its newline, and `""` at end of input.
`read_file_bytes path` returns the file as a raw byte buffer for `byte_at`, zero bytes
included; it carries no length, so take the size from the format or from `shell "wc -c"`.

## Math

### `not`

Logical NOT. Flips a boolean value.

```rail
not true     -- returns false
not false    -- returns true
```

### `to_float`

Convert an integer to a float.

```rail
to_float 42       -- returns 42.0
to_float (-5)     -- returns -5.0
```

Required when calling math FFI functions like `sqrt`:

```rail
foreign sqrt x -> float
let result = sqrt (to_float 144)    -- returns 12.0
```

### `round32`, `fma32`, `f32_bits`

binary32 arithmetic on Rail's doubles (2026-10-29; `docs/NUMERICS.md` 19 to 21). `round32 x` is
x rounded to the nearest float32 and back; `fma32 a b c` is the float32 fused multiply-add of
the float32 values of a, b and c; `f32_bits x` is the float32 bit pattern as an int.

```rail
round32 0.1                 -- 0.10000000149011612 (3fb99999a0000000)
fma32 1.5 2.5 (round32 0.3) -- 4.050000190734863
f32_bits 1.0                -- 1065353216
```

### `to_int`, `float_to_int`, `int_to_float`

`to_int x` and `float_to_int x` convert a float to an integer, truncating toward zero.
`to_int "42"` is a type error that names `parse_int`, which reads an int from a string.
`int_to_float n` is `to_float n`.

```rail
to_int 3.7     -- returns 3
to_int (-2.9)  -- returns -2
```

### `fabs`, `fneg`, `fsqrt`

Absolute value, negation and square root of a float, each one machine instruction.
(`fabs` did not link until 2026-11-19: the assembler had no encoding for it.)

```rail
fabs (0.0 -. 2.5)    -- 2.5
fneg 2.5             -- -2.5
fsqrt 9.0            -- 3.0
```

### `show_float`, `show_float_exact`

`show_float x` prints 15 significant digits (`show_float (1.0 /. 3.0)` is
`0.333333333333333`); `show_float_exact x` prints 17, enough to read the same double back
(`0.33333333333333331`; `show_float_exact 0.1` is `0.10000000000000001`).

## Memory

### `arena_mark`

Return the current heap pointer position as an opaque value.

```rail
let mark = arena_mark 0
```

The argument is ignored (pass 0).

### `arena_reset`

Reset the heap pointer to a previously saved position and clear the free list.

```rail
let mark = arena_mark 0
let _ = cons 1 [2, 3]     -- allocate some data
let _ = arena_reset mark   -- free everything since mark
```

**Warning**: All data allocated after the mark becomes invalid.

### `rc_alloc`

Allocate a reference-counted block of the given size in bytes.

```rail
let p = rc_alloc 128
```

### `rc_retain`

Increment the reference count of a block allocated with `rc_alloc`.

```rail
rc_retain p
```

### `rc_release`

Decrement the reference count. Frees the block when it reaches zero.

```rail
rc_release p
```

## Concurrency

### `spawn`

Spawn a fiber running a function. Returns a fiber handle.

```rail
let f = spawn (\x -> some_work x)
```

### `channel`

Create a new channel. The argument is ignored (pass 0).

```rail
let ch = channel 0
```

### `send`

Send a value to a channel.

```rail
send ch 42
```

### `recv`

Receive the next value from a channel.

```rail
let val = recv ch
```

### `fiber_init`

Initialize the fiber runtime. Call once before using spawn.

```rail
let _ = fiber_init
```

### `fiber_yield`

Yield the current fiber, allowing other fibers to run.

```rail
let _ = fiber_yield
```

### `fiber_await`

Wait for a spawned fiber to complete and return its result.

```rail
let result = fiber_await f
```

### `spawn_thread`, `join_thread`

`spawn_thread f x` runs `f x` on a new OS thread and returns a handle; `join_thread h` waits
for it and returns the result. The collector does not run while a thread is live.

```rail
let t = spawn_thread (\v -> v + 10) 5
join_thread t        -- 15
```

### `mutex_new`, `mutex_lock`, `mutex_unlock`

`mutex_new 0` makes a pthread mutex; `mutex_lock m` and `mutex_unlock m` take and release it
and return 0. (Until 2026-11-19 `mutex_new` returned 0 and the first lock crashed.)

### `alloc_stats_snapshot`

`alloc_stats_snapshot 0` returns an int array of the allocator's counters. A diagnostic for
work on the runtime; its layout is not a stable interface.

## System

### `args`

The command-line arguments as a list of strings. The first element is the program name.

```rail
main =
  let a = args
  let _ = print (show (length a))
  0
```

### `import`

Import declarations from another Rail source file:

```rail
import "stdlib/json.rail"
import "stdlib/math.rail" as M
```

See [Language Reference](language-reference.md#import-system) for details.
