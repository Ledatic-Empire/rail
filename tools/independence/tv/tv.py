# ruff: noqa: UP031
"""Per-compile translation validation: does the code Rail emitted for each function do what
the function's source means?

    python3 tv.py [--rail ./rail_native] [--samples 64] [--seed 1] [--no-symbolic] SRC.rail
    python3 tv.py --binary P [--asm P.s] SRC.rail [MORE.rail ...]   (a binary already built)

For each top-level function of SRC (and the files it imports) that railsem.py can give a
meaning to (ints, bools, tuples of them; see railsem.py), the function's machine code is run on
the ARM64 model (tools/independence/arm64/model.py) and its source on railsem.py, over many
inputs with the edge values first, and the two results are compared under Rail's value
encoding (an int v is the word 2v+1, true is 3 and false 1, a tuple a pointer to
[3, length, fields...]). Where symb.py can, the same function is also checked symbolically,
for all inputs. Exit 1 on any disagreement, 0 otherwise; the report says what was covered.
"""
import argparse
import collections
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import machine
import railsem

M64 = (1 << 64) - 1
INT_EDGES = [0, 1, -1, 2, -2, 3, 7, -7, 10, 31, 32, 62, 63, 64, 100, -100, 255, 256, 1000, -1000, 4095, 4096, 65535, 65536,
             (1 << 31) - 1, -(1 << 31), 1 << 31, (1 << 32) - 1, 1 << 32, -(1 << 32),
             (1 << 61) - 1, 1 << 61, -(1 << 61), -(1 << 61) - 1, (1 << 62) - 1, -(1 << 62), (1 << 62) - 2,
             -(1 << 62) + 1]


# ------------------------------------------------------------------ sources and imports

def read(path):
    with open(path, encoding='latin-1') as f:
        return f.read()


def program_defs(src_path, stdlib_dir):
    """The definitions of a program and of every file it imports (quoted or bare), each
    resolved as the language reference says: from the current directory, then beside the
    compiler. A name two files define is marked ambiguous (the module rule renames it)."""
    seen = []
    todo = [os.path.abspath(src_path)]
    while todo:
        p = todo.pop()
        if p in seen:
            continue
        seen.append(p)
        src = read(p)
        for m in re.finditer(r'(?m)^import\s+(?:"([^"]+)"|([A-Za-z_][A-Za-z0-9_/]*))', src):
            name = m.group(1) or 'stdlib/%s.rail' % m.group(2)
            for base in (os.getcwd(), os.path.dirname(p), stdlib_dir):
                q = os.path.join(base, name)
                if os.path.exists(q):
                    todo.append(os.path.abspath(q))
                    break
    defs = {}
    clash = set()
    for p in seen:
        for n, d in railsem.parse_program(read(p), p).items():
            if n in defs:
                clash.add(n)
            defs[n] = d
    for n in clash:
        defs[n].error = 'defined in two files'
    return defs, seen


# ------------------------------------------------------------------------ the encoding

def encode(kind, v):
    if kind == 'int':
        return ((v << 1) | 1) & M64
    if kind == 'bool':
        return 3 if v else 1
    raise railsem.Unsupported('an argument of kind %s' % (kind,))


def decode(kind, word, mem):
    """The Rail value a word holds, read by the representation table; raises Mismatch when
    the word is not a value of that kind."""
    if kind == 'int':
        if not word & 1:
            raise Mismatch('an int result that is not tagged: %016x' % word)
        return railsem.wrap63(word >> 1)
    if kind == 'bool':
        if word not in (1, 3):
            raise Mismatch('a bool result that is neither 3 nor 1: %016x' % word)
        return word == 3
    if isinstance(kind, tuple) and kind[0] == 'tuple':
        fields = kind[1]
        try:
            tag = mem.read(word, 8)
            n = mem.read(word + 8, 8)
            if tag != 3 or n != len(fields):
                raise Mismatch('a tuple result whose header is %d, %d' % (tag, n))
            return tuple(decode(k, mem.read(word + 16 + 8 * i, 8), mem) for i, k in enumerate(fields))
        except machine.model.Fault:
            raise Mismatch('a tuple result that is not a readable pointer: %016x' % word) from None
    raise railsem.Unsupported('a result of kind %s' % (kind,))


class Mismatch(Exception):
    pass


def show(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, tuple):
        return '(%s)' % ', '.join(show(x) for x in v)
    return str(v)


def inputs(kinds, r, n, lits=()):
    """n argument lists: every edge (and every literal of the function, with its neighbours)
    first in each position, then random ones."""
    out = []
    ints = INT_EDGES + sorted(set(lits) - set(INT_EDGES))
    pools = [ints if k == 'int' else [False, True] for k in kinds]
    if not kinds:
        return [[]]
    for i in range(max(len(p) for p in pools)):
        out.append([p[i % len(p)] for p in pools])
    while len(out) < n:
        row = []
        for k in kinds:
            if k == 'bool':
                row.append(r.random() < 0.5)
            else:
                c = r.random()
                row.append(r.choice(ints) if c < 0.3 else r.randint(-50, 50) if c < 0.65
                           else r.randint(-(1 << 62), (1 << 62) - 1))
        out.append(row)
    return out[:max(n, len(out))]


# ------------------------------------------------------------------------ the check

# A source that returned within its fuel has a meaning; code that runs on past it is wrong,
# not slow, once it has had this many model steps: max_steps, plus CODE_PER_SOURCE_STEP for
# each step the source took. Measured 2026-12-18 over every sampled input of the fixture and
# the self-compile that took the source 50 steps or more: at most 3.5 model steps per source
# step (enc_and_imm). 64 leaves room for a runtime routine inside a step.
CODE_PER_SOURCE_STEP = 64


class Bad(str):
    """What the code gave instead of a value: a fault, a word that is no value of the result's
    kind, no return within the budget, or callee-saved state not restored. It equals no Rail
    value (the subset has no strings)."""


def code_budget(src_steps, max_steps):
    return max_steps + CODE_PER_SOURCE_STEP * src_steps


def source_value(defs, name, args, fuel):
    """(value, steps) of the source; railsem's OutOfFuel, OutOfDomain, Unsupported pass up."""
    env = railsem.Env(defs, fuel=fuel)
    want = env.call(name, list(args))
    return want, fuel - env.fuel


def code_value(runner, name, kinds, args, src_steps, max_steps):
    """The value the code gives for args, decoded, or a Bad saying what it did instead. It is
    called only once the source has a value, so the code owes one too: anything the model stops
    on (machine.NotCovered: a system call, a word the model does not decode, a fetch or a fault
    outside the functions under test, the model heap spent) is a Bad, never a skipped input. A
    limit of the model then fails the check (closed) and is named in the report; it does not
    quietly move the function out of the count."""
    pks, rk = kinds[name]
    words = [encode(k, a) for k, a in zip(pks, args)]
    budget = code_budget(src_steps, max_steps)
    try:
        m, _steps, saved = runner.call(name, words, max_steps=budget)
    except machine.NotCovered as e:
        if 'ran past' in str(e):
            return Bad('did not return within %d model steps (the source returned in %d steps)' % (budget, src_steps))
        return Bad('stops where the model cannot follow it (%s), where the source returns' % e)
    if isinstance(saved, tuple):
        return Bad('faults (%s at %x)' % (saved[1], saved[2]))
    try:
        got = decode(rk, m.x[0], m.mem)
    except Mismatch as e:
        return Bad('gives %s' % e)
    bad = ['x%d' % i for i in range(19, 30) if m.x[i] != saved[i]]
    if m.sp != machine.STACK_TOP - 4096:
        bad.append('sp')
    if bad:
        return Bad('gives %s but does not restore callee-saved state (%s)' % (show(got), ', '.join(bad)))
    return got


def differ(want, got):
    return isinstance(got, Bad) or got != want or type(got) is not type(want)


def sampled(prog, defs, kinds, name, r, n, runner, max_steps):
    """('agree', runs, skipped) or ('disagree', message, skipped) or ('not covered', reason,
    skipped); skipped counts the inputs not compared, by reason. An input is skipped only when
    the source has no value for it (out of fuel, outside the documented domain) or the
    function's 30 s budget is spent: whenever the source returns, the code must return the
    same value within code_budget, or the function disagrees. 'not covered' comes from the
    source side alone (railsem cannot run it, or no input has a value), never from the code."""
    pks, _rk = kinds[name]
    runs = 0
    skipped = collections.Counter()
    t0 = time.process_time()
    for args in inputs(pks, r, n, railsem.literals(defs, name)):
        if time.process_time() - t0 > 30:
            skipped['the 30 s budget'] += 1
            continue
        try:
            want, src_steps = source_value(defs, name, args, max_steps)
        except railsem.OutOfFuel:
            skipped['the source ran out of fuel'] += 1
            continue
        except railsem.OutOfDomain:
            skipped['an input outside the documented domain'] += 1
            continue
        except railsem.Unsupported as e:
            return 'not covered', 'source: %s' % e, skipped
        got = code_value(runner, name, kinds, args, src_steps, max_steps)
        if differ(want, got):
            argtxt = ' '.join(show(a) for a in args)
            how = got if isinstance(got, Bad) else 'gives %s' % show(got)
            return 'disagree', '%s %s: the source gives %s, the code %s' % (name, argtxt, show(want), how), skipped
        runs += 1
    if not runs:
        return 'not covered', 'no input ran to the end (%s)' % ', '.join('%s %d' % kv for kv in skipped.items()), skipped
    return 'agree', runs, skipped


def build(rail, src, out):
    for cmd in ([rail, '--out-prefix', out, 'asm', src], [rail, '--out-prefix', out, src]):
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=600, check=False)
        if r.returncode != 0:
            return False
    return True


def validate(binary, asm, src, rail_dir, a, report):
    """Validate one compiled program; adds to report; returns the number of disagreements."""
    defs, _files = program_defs(src, rail_dir)
    prog = machine.Program(binary, asm)
    ks = railsem.kinds(defs)
    names = [n for n in defs if n != 'main']
    allowed = {prog.func(n) for n in ks if prog.func(n) is not None}
    runner = machine.Runner(prog, allowed)
    r = random.Random(a.seed)
    bad = 0
    symb = None
    if not a.no_symbolic:
        import symb as symb_mod
        symb = symb_mod
    for n in sorted(names):
        d = defs[n]
        report['functions'] += 1
        if d.error:
            report['why'][('not parsed', d.error.split(':')[0][:40])] += 1
            continue
        report['parsed'] += 1
        if n not in ks:
            report['why'][('outside the subset', '')] += 1
            continue
        report['subset'] += 1
        if prog.func(n) is None:
            report['why'][('no code in the binary', '')] += 1
            continue
        report['located'] += 1
        if a.no_sampled:
            verdict, info, skipped = 'skipped', 0, {}
        else:
            verdict, info, skipped = sampled(prog, defs, ks, n, r, a.samples, runner, a.max_steps)
        report['skipped'] += sum(skipped.values())
        if verdict == 'agree':
            report['sampled'] += 1
            report['runs'] += info
            if ks[n][0] and (report['fewest'] == 0 or info < report['fewest']):
                report['fewest'] = info
                report.fewest_name = n
            if a.verbose and skipped:
                print('SAMPLED %s: %d runs agree, skipped %s' % (n, info, ', '.join('%d (%s)' % (v, k) for k, v in skipped.items())))
        elif verdict == 'disagree':
            bad += 1
            report['disagree'] += 1
            print('DISAGREE %s' % info)
        elif verdict == 'not covered':
            report['why'][('sampled: not covered', re.sub(r'[0-9a-f]{6,}|\d+', 'N', info)[:60])] += 1
        failed = verdict == 'disagree'
        if symb is not None and verdict != 'not covered':
            sv, sinfo = symb.check(prog, defs, ks, n, max_paths=a.max_paths)
            report['sym ' + sv] += 1
            if sv == 'refuted':
                bad += 0 if failed else 1
                print('REFUTED %s: %s' % (n, sinfo))
            elif sv == 'internal error':
                # the symbolic check contradicted itself: a fault of the checker fails closed
                bad += 0 if failed else 1
                print('INTERNAL %s: %s' % (n, sinfo))
            elif sv == 'proved':
                if a.verbose:
                    print('PROVED %s (%s)' % (n, sinfo))
            elif sv == 'proved if no overflow':
                if a.verbose:
                    print('PROVED IF NO OVERFLOW %s: %s' % (n, sinfo))
            else:
                report['why'][('symbolic: ' + sv, re.sub(r'[0-9a-f]{6,}|\d+', 'N', sinfo)[:60])] += 1
                if a.verbose:
                    print('SYMBOLIC %s %s: %s' % (sv.upper(), n, sinfo))
    return bad


def new_report():
    return collections.Counter(), collections.Counter()


def print_report(rep, why, label):
    print('%s: %d functions, %d parsed, %d in the subset, %d with code, %d sampled and agree (%d runs), %d disagree' % (
        label, rep['functions'], rep['parsed'], rep['subset'], rep['located'], rep['sampled'], rep['runs'], rep['disagree']))
    if rep['sampled']:
        print('%s: sampled: %d inputs skipped (the source has no value for them, or the budget), fewest runs for one agreeing function with parameters %d (%s)' % (
            label, rep['skipped'], rep['fewest'], getattr(rep, 'fewest_name', '?')))
    if any(k.startswith('sym ') for k in rep):
        print('%s: symbolic: %d proved for all inputs, %d proved if no loop value overflows, %d refuted, %d not proved, %d internal errors' % (
            label, rep['sym proved'], rep['sym proved if no overflow'], rep['sym refuted'], rep['sym not proved'],
            rep['sym internal error']))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rail', default='./rail_native')
    ap.add_argument('--binary', help='a binary already built (its .s beside it, or --asm)')
    ap.add_argument('--asm')
    ap.add_argument('--samples', type=int, default=64)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--max-steps', type=int, default=200000)
    ap.add_argument('--max-paths', type=int, default=256)
    ap.add_argument('--no-symbolic', action='store_true')
    ap.add_argument('--no-sampled', action='store_true', help='the symbolic check alone')
    ap.add_argument('--verbose', '-v', action='store_true')
    ap.add_argument('--why', action='store_true', help='print why functions were not covered')
    ap.add_argument('--suite', action='store_true', help="add every run_test program of tools/compile.rail (run from the repository root)")
    ap.add_argument('src', nargs='*')
    a = ap.parse_args()
    rail_dir = os.path.dirname(os.path.abspath(a.rail))
    total = collections.Counter()
    total['why'] = collections.Counter()
    bad = 0
    srcs = list(a.src)
    work = tempfile.mkdtemp(prefix='railtv.')
    if a.suite:
        sys.path.insert(0, os.path.join(HERE, '..', 'arm64'))
        import corpus
        for name, body in corpus.suite_sources('tools/compile.rail'):
            p = os.path.join(work, name + '.rail')
            with open(p, 'w', encoding='latin-1') as f:
                f.write(body)
            srcs.append(p)
    refused = 0
    for src in srcs:
        rep = collections.Counter()
        rep['why'] = collections.Counter()
        if a.binary:
            binary, asm = a.binary, a.asm or a.binary + '.s'
            bad += validate(binary, asm, src, rail_dir, a, rep)
        else:
            out = os.path.join(work, 'p')
            if not build(a.rail, src, out):
                refused += 1
                if len(srcs) == 1:
                    raise SystemExit('%s: the compiler refused it' % src)
                continue
            t0 = time.time()
            bad += validate(out, out + '.s', src, rail_dir, a, rep)
            rep['programs'] += 1
            if len(srcs) > 1:
                print('%s: %.1f s, %d in the subset' % (os.path.basename(src), time.time() - t0, rep['subset']),
                      file=sys.stderr, flush=True)
        if len(srcs) == 1 or a.verbose:
            print_report(rep, rep['why'], os.path.basename(src))
        for k, v in rep.items():
            if k == 'why':
                total['why'].update(v)
            elif k == 'fewest':
                if v and (total['fewest'] == 0 or v < total['fewest']):
                    total['fewest'] = v
                    total.fewest_name = '%s in %s' % (rep.fewest_name, os.path.basename(src))
            else:
                total[k] += v
    shutil.rmtree(work, ignore_errors=True)
    if len(srcs) > 1:
        print_report(total, total['why'], '%d programs (%d refused by the compiler, not counted)' % (total['programs'], refused))
    if a.why:
        for (k, d), v in sorted(total['why'].items(), key=lambda kv: -kv[1])[:40]:
            print('  %6d  %s%s' % (v, k, ': ' + d if d else ''))
    print('%s translation validation: %d disagreement(s)' % ('PASS' if not bad else 'FAIL', bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
