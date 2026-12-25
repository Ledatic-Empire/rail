#!/usr/bin/env python3
"""Differential fuzz of the whole-number kernels (tools/compile.rail, kn_compile).

  python3 tools/fuzz/kernel_diff.py OLD NEW [--n 200] [--seed 1] [--keep DIR]

Writes random whole-number programs (ints, an int array, helpers, a tail loop), compiles each
with OLD (a compiler without the kernels, e.g. the v6.0.0 seed) and with NEW, runs both and
compares everything they print and their exit status. Any difference is a failure and the
program is kept. Also counts how many programs NEW compiled with a kernel loop, so a run in
which the kernels were never taken cannot pass for the wrong reason.
"""
import random, subprocess, sys, os, tempfile, argparse

BIG = [0, 1, 2, 3, 7, 63, 64, 255, 4095, 4096, 65535, 2147483647, 4294967295, 4294967296,
       1152921504606846975, 2305843009213693951, 4611686018427387903]

def lit(r):
    v = r.choice(BIG) if r.random() < 0.5 else r.randint(0, 40)
    return str(v) if r.random() < 0.8 else "(0 - %d)" % v

def expr(r, d, vs, helpers):
    if d <= 0 or r.random() < 0.15:
        return r.choice(vs) if r.random() < 0.7 else lit(r)
    k = r.random()
    e = lambda: expr(r, d - 1, vs, helpers)
    if k < 0.30:
        return "(%s %s %s)" % (e(), r.choice(["+", "-", "*", "+", "-", "/", "%"]), e())
    if k < 0.45:
        return "(%s %s %s)" % (r.choice(["bit_and", "bit_or", "bit_xor"]), e(), e())
    if k < 0.55:
        amt = str(r.randint(0, 63)) if r.random() < 0.6 else "(bit_and %s 63)" % e()
        return "(%s %s %s)" % (r.choice(["shl", "shr"]), e(), amt)
    if k < 0.67:
        return "(if %s then %s else %s)" % (cond(r, d - 1, vs, helpers), e(), e())
    if k < 0.77:
        return "(arr_get xs (bit_and %s 15))" % e()
    if k < 0.85 and helpers:
        h, n = r.choice(helpers)
        return "(%s xs %s)" % (h, " ".join(e() for _ in range(n)))
    if k < 0.90:
        return "(arr_len xs + %s)" % e()
    if k < 0.95:
        return "k0"
    return e()

def cond(r, d, vs, helpers):
    e = lambda: expr(r, d, vs, helpers)
    k = r.random()
    c = "%s %s %s" % (e(), r.choice(["<", ">", "<=", ">=", "==", "!="]), e())
    if k < 0.15:
        return "bit_and %s %s %s 0" % (e(), e(), r.choice(["==", "!="]))
    if k < 0.30 and d > 0:
        return "(%s) %s (%s)" % (c, r.choice(["&&", "||"]), cond(r, d - 1, vs, helpers))
    return c

def program(r):
    out = ["k0 = %s" % r.choice(BIG)]
    helpers = []
    for i in range(r.randint(0, 3)):
        n = r.randint(1, 3)
        ps = ["p%d" % j for j in range(n)]
        body = expr(r, r.randint(1, 3), ps, helpers)
        if r.random() < 0.3:
            body = "\n  let q = %s\n  %s" % (expr(r, 2, ps, helpers), expr(r, 2, ps + ["q"], helpers))
        if "\n" not in body: body = "bit_xor %s (arr_get xs 3)" % body
        out.append("h%d xs %s = %s" % (i, " ".join(ps), body))
        helpers.append(("h%d" % i, n))
    vs = ["a", "b", "c", "d", "n"]
    d = r.randint(1, 4)
    lets = []
    scope = list(vs)
    for i in range(r.randint(0, 3)):
        lets.append("    let t%d = %s" % (i, expr(r, d, scope, helpers)))
        scope.append("t%d" % i)
    if r.random() < 0.6:
        lets.append("    let _ = arr_set xs (bit_and %s 15) %s" % (expr(r, 2, scope, helpers), expr(r, d, scope, helpers)))
    args = [expr(r, d, scope, helpers) if r.random() < 0.8 else r.choice(["a", "b", "c", "d"]) for _ in range(4)]
    out.append("loop a b c d xs n =\n  if n == 0 then %s\n  else\n%s\n    loop %s xs (n - 1)" % (
        expr(r, d, ["a", "b", "c", "d"], helpers), "\n".join(lets) if lets else "    let t9 = 0", " ".join(args)))
    out.append("fill xs i = if i == arr_len xs then 0 else\n  let _ = arr_set xs i (i * 2654435761 % 1000003 - 500000 + i * 4611686018427387)\n  fill xs (i + 1)")
    out.append("sumall xs i acc = if i == arr_len xs then acc else sumall xs (i + 1) (bit_xor (acc * 31) (arr_get xs i))")
    runs = []
    for i in range(4):
        runs.append("  let xs%d = arr_new 16 0\n  let _ = fill xs%d 0\n  let _ = print (show (loop %s %s %s %s xs%d %d))\n  let _ = print (show (sumall xs%d 0 0))" % (
            i, i, lit(r), lit(r), lit(r), lit(r), i, r.randint(0, 9), i))
    out.append("main =\n%s\n  0" % "\n".join(runs))
    return "\n".join(out) + "\n"

def run(compiler, src_path, out_prefix):
    try:
        c = subprocess.run([compiler, "--out-prefix", out_prefix, src_path], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return ("compile-timeout", "")
    if c.returncode != 0 or not os.path.exists(out_prefix):
        return ("compile-fail", c.stdout[-300:] + c.stderr[-300:])
    try:
        p = subprocess.run([out_prefix], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return ("run-timeout", "")
    return (p.returncode, p.stdout + "|" + p.stderr)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("old"); ap.add_argument("new")
    ap.add_argument("--n", type=int, default=200); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--keep", default="")
    a = ap.parse_args()
    work = tempfile.mkdtemp(prefix="kernel_diff_")
    keep = a.keep or work
    os.makedirs(keep, exist_ok=True)
    bad = 0; kern = 0; refused = 0
    for i in range(a.n):
        r = random.Random(a.seed * 1000003 + i)
        src = program(r)
        sp = os.path.join(work, "p.rail")
        open(sp, "w").write(src)
        for f in ("old", "new"):
            try: os.remove(os.path.join(work, f))
            except FileNotFoundError: pass
        ro = run(a.old, sp, os.path.join(work, "old"))
        if ro[0] == "compile-fail":
            refused += 1
            continue
        rn = run(a.new, sp, os.path.join(work, "new"))
        s = subprocess.run([a.new, "--out-prefix", os.path.join(work, "a"), "asm", sp], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        try:
            if ".Lkn_loop_" in open(os.path.join(work, "a.s")).read().split("_loop:")[1].split("_end:")[0]: kern += 1
        except Exception: pass
        if ro != rn:
            bad += 1
            kp = os.path.join(keep, "diff_%d_%d.rail" % (a.seed, i))
            open(kp, "w").write(src)
            print("DIFF seed %d program %d kept at %s\n  old: %r\n  new: %r" % (a.seed, i, kp, ro, rn))
    print("kernel_diff: %d programs, %d refused by OLD (skipped), %d with the loop a kernel, %d differences" % (a.n, refused, kern, bad))
    ok = bad == 0 and kern * 2 >= (a.n - refused) and (a.n - refused) * 2 >= a.n
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)

main()
