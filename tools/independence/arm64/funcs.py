# ruff: noqa: UP031
"""Whole Rail functions on the model and on the CPU.

Takes a Rail binary and its .s (the self-compile: P and P.s), cuts its __text at every global
label into functions, and keeps the ones that run on their own: no call out (BL, BLR, BR), no
system call (SVC), no ADRP (a page of the original binary, which is not mapped here), and no
B or B.cond leaving the function. Each kept function's bytes (instructions and the string
data Rail puts between them) are copied to the harness's code buffer and run from random
states: x0..x7 as Rail arguments (tagged integers, pointers into the test page, edge values),
sp in the page, x30 pointing at a `brk` so the function's `ret` ends the run. The model runs
the same bytes; every register, flag, byte of the page and the stopping pc must agree.

    python3 funcs.py --seed 1 --states 20 BIN

Exit 0 when every run agrees.
"""
import argparse
import collections
import os
import random
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import difftest
import layout
import model

OUT_OF_FUNCTION = ('BL', 'BLR', 'BR', 'SVC', 'ADRP')


def functions(binary):
    """[(name, start_offset, bytes, instruction_offsets)] of every function that runs alone."""
    base, text = layout.text_section(binary)
    items, size, labels = layout.walk(binary + '.s')
    if size != len(text):
        raise SystemExit('%s: layout does not match the binary' % binary)
    starts = sorted({o for o, n in labels if n.startswith('_')})
    names = {}
    for o, n in labels:
        if n.startswith('_'):
            names.setdefault(o, n)
    insn_at = {o: True for o, _, _ in items}
    out = []
    reasons = collections.Counter()
    for i, st in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else size
        offs = [o for o in range(st, end, 4) if o in insn_at]
        if not offs:
            continue
        ok = True
        for o in offs:
            w = int.from_bytes(text[o:o + 4], 'little')
            try:
                ins = model.decode(w, base + o)
            except model.Undefined:
                reasons['undecoded'] += 1
                ok = False
                break
            if ins.form in OUT_OF_FUNCTION:
                reasons[ins.form] += 1
                ok = False
                break
            t = ins.meta.get('branch_target')
            if t is not None and not base + st <= t < base + end:
                reasons['branch leaves the function'] += 1
                ok = False
                break
        if ok:
            out.append((names[st], st, bytes(text[st:end]), [o - st for o in offs]))
    return out, len(starts), reasons


def arg_value(r, hdr):
    _, _, mem_base, _ = hdr
    k = r.random()
    if k < 0.35:
        return ((r.randint(-1000, 1000) << 1) | 1) & difftest.M64  # a tagged Rail integer
    if k < 0.65:
        return mem_base + 8 * r.randrange(2048)  # a pointer into the page
    return difftest.rand_int(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--states', type=int, default=20)
    ap.add_argument('--max-steps', type=int, default=20000)
    ap.add_argument('--plant', default='')
    ap.add_argument('--show', type=int, default=20)
    ap.add_argument('binary')
    a = ap.parse_args()
    difftest.plant(a.plant)
    fns, nall, reasons = functions(a.binary)
    r = random.Random(a.seed)
    tmp = tempfile.mkdtemp(prefix='arm64funcs.')
    h = difftest.Harness(difftest.build_harness(tmp))
    hdr = h.hdr
    code_start = hdr[1]
    tests = []
    expected = []
    skipped = collections.Counter()
    for name, _st, blob, _offs in fns:
        blob += b'\0' * (-len(blob) % 4)
        words = [int.from_bytes(blob[i:i + 4], 'little') for i in range(0, len(blob), 4)]
        for _ in range(a.states):
            for _try in range(12):
                t = difftest.Test(words, 'fn %s' % name)
                difftest.random_state(t, r, hdr, None)
                for i in range(8):
                    t.x[i] = arg_value(r, hdr)
                t.x[29] = t.sp
                # the return lands on a brk past the function
                t.x[30] = code_start + len(blob) + 4 * r.randrange(1, 64)
                mod = difftest.run_model(t, hdr, a.max_steps)
                if mod['sig'] == (14,):
                    skipped['ran past %d model steps' % a.max_steps] += 1
                    continue
                if mod['kind'] == 'mem' and not difftest.known_unmapped(mod['addr'], hdr):
                    continue
                tests.append(t)
                expected.append(mod)
                break
            else:
                skipped['no state whose memory answer is known on both sides'] += 1
    native = h.run(tests)
    h.close()
    bad = 0
    ends = collections.Counter()
    for t, nat, mod in zip(tests, native, expected):
        d = difftest.compare(t, nat, mod)
        ends['ret' if nat['sig'] == 5 and nat['pc'] == t.x[30] else difftest.SIG.get(nat['sig'], nat['sig'])] += 1
        if d:
            bad += 1
            if bad <= a.show:
                print('DISAGREE %s: %s' % (t.label, '; '.join(d[:4])))
    print('functions: %d global labels in %s, %d run alone (the rest: %s)' % (
        nall, os.path.basename(a.binary), len(fns),
        ', '.join('%s %d' % kv for kv in sorted(reasons.items(), key=lambda kv: -kv[1]))))
    for k, v in sorted(skipped.items()):
        print('not run: %d %s' % (v, k))
    print('runs ended by: %s' % ', '.join('%s %d' % kv for kv in sorted(ends.items(), key=lambda kv: -kv[1])))
    print('harness: %s' % h.where())
    print('funcs: %d functions, %d runs, %d instructions on the model, %d disagreements (seed %d%s)' % (
        len(fns), len(tests), sum(m['steps'] for m in expected), bad, a.seed, ', plant ' + a.plant if a.plant else ''))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
