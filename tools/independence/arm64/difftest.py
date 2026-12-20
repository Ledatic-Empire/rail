# ruff: noqa: UP031
"""Differential testing of the model against the CPU it describes.

For each test: an instruction word (or a run of words), a machine state (x0..x30, sp, NZCV,
v0..v31, FPCR, FPSR) and a 16 KB memory page. The harness (harness.c, built with the system
clang) has the kernel load the state, runs the words on this Mac's cores and has the kernel
dump the state at the first trap or fault; the model runs the same words from the same state.
Every register, flag, FP status bit, the stopping pc, the signal and every byte of the page
must agree.

Words come from two places: every distinct word Rail emitted (inventory.json, from
inventory.py over the self-compile and the corpus), and words made by flipping operand bits
of those, kept when the model decodes them to the same form (so each form's fields are
explored beyond the values Rail happens to use; the hardware is the judge of the result
either way). States are random, stratified toward edges: 0, all ones, the sign boundaries,
carries, tagged Rail integers, and for the FP registers +-0, +-inf, quiet and signalling NaNs,
denormals, the normal limits, ties and the integer conversion limits.

    python3 difftest.py --inventory inv.json [--seed 1] [--states 3] [--mutants 60] [--plant NAME]

Exit 0 when every vector agrees; 1 with each disagreement printed (a finding: the model is
wrong, or the CPU or the manual says something new).
"""
import argparse
import collections
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model

HERE = os.path.dirname(os.path.abspath(__file__))
M64 = (1 << 64) - 1
STATE = struct.Struct('<31QQQQ512sII')
BRK0 = 0xd4200000
CODE_AT, MEM_AT = 0x300000000, 0x310000000  # harness.c's CODE_AT and MEM_AT
SIG = {4: 'SIGILL', 5: 'SIGTRAP', 10: 'SIGBUS', 11: 'SIGSEGV', 14: 'SIGALRM'}


def splitmix_fill(seed, size):
    s = seed
    out = bytearray()
    for _ in range(size // 8):
        s = (s + 0x9e3779b97f4a7c15) & M64
        z = s
        z = ((z ^ (z >> 30)) * 0xbf58476d1ce4e5b9) & M64
        z = ((z ^ (z >> 27)) * 0x94d049bb133111eb) & M64
        out += (z ^ (z >> 31)).to_bytes(8, 'little')
    return out


def build_harness(out_dir):
    exe = os.path.join(out_dir, 'harness')
    subprocess.run(['clang', '-O1', '-Wall', '-o', exe, os.path.join(HERE, 'harness.c')],
                   check=True, timeout=120)
    return exe


class Test:
    __slots__ = ('expected', 'fpcr', 'fpsr', 'label', 'memseed', 'nzcv', 'sp', 'v', 'words', 'x')

    def __init__(self, words, label):
        self.words, self.label = words, label
        self.x = [0] * 31
        self.sp = 0
        self.nzcv = 0
        self.v = [0] * 32
        self.fpcr = 0
        self.fpsr = 0
        self.memseed = 0
        self.expected = None


class Harness:
    """One harness process for a whole run: its code and memory addresses (the header) are
    read first, so tests can name them."""
    def __init__(self, exe):
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.hdr = struct.unpack('<4Q', self._read(32))
        # harness.c asks for its buffers at fixed addresses; where they land decides which
        # states can be compared, so only a run at these addresses repeats an earlier one
        self.fixed = self.hdr[0] == CODE_AT and self.hdr[2] == MEM_AT + 16384

    def where(self):
        return 'code %x, page %x%s' % (self.hdr[1], self.hdr[2], '' if self.fixed else
                                       ' (not the addresses asked for: the counts may differ from run to run)')

    def _read(self, n):
        b = self.p.stdout.read(n)
        if len(b) != n:
            raise RuntimeError('harness ended early (exit %s)' % self.p.poll())
        return b

    def run(self, tests):
        def writer():
            for t in tests:
                vb = b''.join(v.to_bytes(16, 'little') for v in t.v)
                self.p.stdin.write(struct.pack('<IIQ', len(t.words), 0, t.memseed)
                                   + STATE.pack(*t.x, t.sp, 0, t.nzcv << 28, vb, t.fpsr, t.fpcr)
                                   + struct.pack('<%dI' % len(t.words), *t.words))
            self.p.stdin.flush()
        th = threading.Thread(target=writer)
        th.start()
        res = []
        for _ in tests:
            st = STATE.unpack(self._read(STATE.size))
            sig, nd, fa = struct.unpack('<iIQ', self._read(16))
            raw = self._read(8 * nd)
            diffs = {}
            for k in range(nd):
                off, b = struct.unpack_from('<II', raw, 8 * k)
                diffs[off] = b
            v = [int.from_bytes(st[34][16 * i:16 * i + 16], 'little') for i in range(32)]
            res.append({'x': list(st[0:31]), 'sp': st[31], 'pc': st[32], 'nzcv': st[33] >> 28, 'v': v,
                        'fpsr': st[35], 'fpcr': st[36], 'sig': sig, 'addr': fa, 'mem': diffs})
        th.join()
        return res

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=60)


def model_machine(t, hdr):
    code_base, code_start, mem_base, mem_size = hdr
    m = model.Machine()
    m.x = list(t.x)
    m.sp, m.nzcv, m.v = t.sp, t.nzcv, list(t.v)
    m.fpcr, m.fpsr = t.fpcr, t.fpsr
    m.pc = code_start
    init = splitmix_fill(t.memseed, mem_size)
    page = model.Region(mem_base, bytearray(init), True)
    m.mem.add(page)
    m.mem.add(model.CodeRegion(code_base, code_start - code_base + (code_start - code_base), code_start, t.words, BRK0))
    return m, page, init


def run_model(t, hdr, max_steps=100000):
    m, page, init = model_machine(t, hdr)
    exc, steps = m.run(max_steps)
    if isinstance(exc, model.Fault):
        sig = {'brk': (5,), 'mem': (11, 10), 'align': (10,), 'pcalign': (10,)}[exc.kind]
        addr = exc.addr
    elif isinstance(exc, model.Undefined):
        sig, addr = (4,), m.pc
    elif exc is None:
        sig, addr = (14,), 0  # never stopped: the harness's watchdog
    else:
        sig, addr = ('svc',), 0
    diffs = {i: page.data[i] for i in range(len(init)) if page.data[i] != init[i]}
    return {'x': m.x, 'sp': m.sp, 'pc': m.pc, 'nzcv': m.nzcv, 'v': m.v, 'fpsr': m.fpsr,
            'fpcr': m.fpcr, 'sig': sig, 'addr': addr, 'mem': diffs, 'kind': getattr(exc, 'kind', None),
            'steps': steps}


def compare(t, nat, mod):
    """The list of fields that differ (empty when the model and the CPU agree)."""
    d = []
    if nat['sig'] not in mod['sig']:
        d.append('signal native %s model %s' % (SIG.get(nat['sig'], nat['sig']), '/'.join(SIG.get(s, str(s)) for s in mod['sig'])))
    if nat['sig'] == 14:
        return d  # a watchdog stop has no defined state to compare
    if nat['pc'] != mod['pc']:
        d.append('pc native %x model %x' % (nat['pc'], mod['pc']))
    if nat['sig'] in (10, 11) and mod['kind'] == 'mem' and nat['addr'] != mod['addr']:
        d.append('fault address native %x model %x' % (nat['addr'], mod['addr']))
    for i in range(31):
        if i == 18:
            continue  # Darwin zeroes x18 on the way to user space: not a test register
        if nat['x'][i] != mod['x'][i]:
            d.append('x%d native %016x model %016x' % (i, nat['x'][i], mod['x'][i]))
    if nat['sp'] != mod['sp']:
        d.append('sp native %016x model %016x' % (nat['sp'], mod['sp']))
    if nat['nzcv'] != mod['nzcv']:
        d.append('nzcv native %s model %s' % (format(nat['nzcv'], '04b'), format(mod['nzcv'], '04b')))
    for i in range(32):
        if nat['v'][i] != mod['v'][i]:
            d.append('v%d native %032x model %032x' % (i, nat['v'][i], mod['v'][i]))
    if nat['fpsr'] != mod['fpsr']:
        d.append('fpsr native %08x model %08x' % (nat['fpsr'], mod['fpsr']))
    if nat['fpcr'] != mod['fpcr']:
        d.append('fpcr native %08x model %08x' % (nat['fpcr'], mod['fpcr']))
    if nat['mem'] != mod['mem']:
        keys = sorted(set(nat['mem']) | set(mod['mem']))
        bad = [k for k in keys if nat['mem'].get(k) != mod['mem'].get(k)]
        d.append('memory differs at %d byte(s), first +%d native %s model %s' % (
            len(bad), bad[0], nat['mem'].get(bad[0]), mod['mem'].get(bad[0])))
    return d


# ------------------------------------------------------------------ stratified values

def edge_ints():
    e = [0, 1, 2, 3, M64, M64 - 1, 1 << 63, (1 << 63) - 1, (1 << 63) + 1, 1 << 31, (1 << 31) - 1,
         1 << 32, (1 << 32) - 1, 0xffffffff80000000, 0x80000000, 0x7fffffff, 0xffffffff00000000,
         0x8000000000000001, 0x00000000ffffffff, 0x5555555555555555, 0xaaaaaaaaaaaaaaaa,
         0xff, 0xffff, 0x100, 0x10000, 63, 64, 65, 31, 32, 33]
    return e


EDGE = edge_ints()


def rand_int(r):
    k = r.random()
    if k < 0.25:
        return r.choice(EDGE)
    if k < 0.45:
        return r.randint(-300, 300) & M64
    if k < 0.65:
        return r.getrandbits(64)
    if k < 0.75:
        return (r.getrandbits(32) | (r.getrandbits(32) << 32 if r.random() < 0.5 else 0)) & M64
    if k < 0.87:
        return ((r.randint(-(1 << 20), 1 << 20) << 1) | 1) & M64  # a tagged Rail integer
    b = r.randint(0, 63)
    return ((1 << b) + r.choice((-1, 0, 1))) & M64


def fp_edges(N):
    E, F = {32: (8, 23), 64: (11, 52), 16: (5, 10)}[N]
    sgn = 1 << (N - 1)
    expmax = ((1 << E) - 1) << F
    one = ((1 << (E - 1)) - 1) << F
    vals = [0, sgn, expmax, expmax | sgn, expmax | (1 << (F - 1)), expmax | (1 << (F - 1)) | 1,
            expmax | 1, expmax | (1 << (F - 2)), expmax | 1 | sgn, 1, (1 << F) - 1, 1 << F,
            ((1 << E) - 2) << F | ((1 << F) - 1), one, one | sgn, one | (1 << (F - 1)),
            (one + (1 << F)) | (1 << (F - 1)), (one + (2 << F)) | (1 << (F - 2)), sgn | 1,
            sgn | ((1 << F) - 1), (one - (1 << F)), (one + ((N - 1) << F)), (one + ((N - 1) << F)) | sgn,
            (one + ((N - 2) << F)) | ((1 << F) - 1), (one + ((N - 1) << F)) | 1, (one + (N << F))]
    return [v & ((1 << N) - 1) for v in vals]


FPE = {n: fp_edges(n) for n in (16, 32, 64)}


def rand_fp(r, N):
    k = r.random()
    if k < 0.45:
        return r.choice(FPE[N])
    if k < 0.75:
        # a value near 1 with a random mantissa: the common case
        E, F = {32: (8, 23), 64: (11, 52), 16: (5, 10)}[N]
        bias = (1 << (E - 1)) - 1
        e = bias + r.randint(-min(20, bias - 1), min(70, bias))
        return (r.getrandbits(1) << (N - 1)) | (e << F) | r.getrandbits(F)
    if k < 0.85:
        # a small integer, exactly
        import fp as _fp
        return _fp.int_to_fp(r.randint(-1000, 1000), N, _fp.FPState(0)) if r.random() < 0.9 else 0
    return r.getrandbits(N)


def rand_vreg(r):
    k = r.random()
    if k < 0.45:
        return rand_fp(r, 64) | (rand_fp(r, 64) << 64)
    if k < 0.7:
        return sum(rand_fp(r, 32) << (32 * i) for i in range(4))
    if k < 0.8:
        return rand_fp(r, 16) | (r.getrandbits(112) << 16)
    if k < 0.9:
        return rand_int(r) | (rand_int(r) << 64)
    return r.getrandbits(128)


FPCRS = [0] * 10 + [1 << 25, 1 << 24, 1 << 22, 2 << 22, 3 << 22, (1 << 25) | (1 << 24),
                    (1 << 24) | (2 << 22), (1 << 25) | (3 << 22)]


def random_state(t, r, hdr, ins):
    _, code_start, mem_base, mem_size = hdr
    for i in range(31):
        t.x[i] = rand_int(r)
    t.x[18] = 0
    # relations between registers: equal, off by one, negated (comparisons and carries)
    for _ in range(r.randint(0, 3)):
        a, b = r.randrange(31), r.randrange(31)
        t.x[b] = (t.x[a] + r.choice((0, 0, 1, -1))) & M64 if r.random() < 0.8 else (-t.x[a]) & M64
    t.x[18] = 0
    t.nzcv = r.getrandbits(4)
    t.v = [rand_vreg(r) for _ in range(32)]
    for _ in range(r.randint(0, 3)):
        a, b = r.randrange(32), r.randrange(32)
        t.v[b] = t.v[a]
    t.fpcr = r.choice(FPCRS)
    t.fpsr = 0 if r.random() < 0.7 else r.getrandbits(5) | (r.getrandbits(1) << 7)
    t.memseed = r.getrandbits(64)
    # sp: in the page, 16-aligned, now and then misaligned (Darwin checks sp alignment)
    t.sp = mem_base + 4096 + 16 * r.randrange(512)
    if r.random() < 0.05:
        t.sp += r.choice((1, 4, 8))
    meta = ins.meta if ins is not None else {}
    if 'base' in meta:
        b = meta['base']
        p = mem_base + 4096 + r.randrange(8192)
        if r.random() < 0.9:
            p -= meta.get('disp', 0)  # most accesses land in the page whatever the offset
        a = meta.get('align', 1)
        if r.random() < 0.9:
            p -= p % a
        if b == 31:
            t.sp = p - p % 16 if r.random() < 0.95 else p
        else:
            t.x[b] = p
        if 'index' in meta and meta['index'] not in (18, 31):
            t.x[meta['index']] = r.randint(-64, 64) & M64 if r.random() < 0.9 else rand_int(r)
            if meta['index'] == b and b != 31:
                pass  # the base is the index: whatever lands, both sides compute the same address
    if 'target' in meta and meta['target'] not in (18, 31):
        k = r.choice([n for n in range(-256, 257) if n != 0])
        t.x[meta['target']] = (code_start + 4 * k) & M64
        if r.random() < 0.03:
            t.x[meta['target']] += 2  # a misaligned target
    if r.random() < 0.02:
        t.x[r.randrange(31)] = mem_base + r.randrange(mem_size)
    t.x[18] = 0


def known_unmapped(addr, hdr):
    """True for an address the harness process cannot have mapped: the two guard pages beside
    the test page, the 4 GB __PAGEZERO, and above the 47-bit user address space. A model fault
    anywhere else could meet some unrelated mapping of the harness process (its stack, libc),
    which the model does not know about, so such a state is drawn again instead of compared."""
    _, _, mem_base, mem_size = hdr
    if (addr >> 55) & 1:
        return True  # the upper (kernel) range
    addr &= (1 << 56) - 1  # top byte ignored (TBI0)
    if mem_base - mem_size <= addr < mem_base or mem_base + mem_size <= addr < mem_base + 2 * mem_size:
        return True
    return addr < (1 << 32) or addr >= (1 << 47)


def comparable_state(t, r, hdr, ins, tries=12):
    """Draw states until the model's run touches only memory whose answer is known on both
    sides; False when none is found."""
    for _ in range(tries):
        random_state(t, r, hdr, ins)
        mod = run_model(t, hdr)
        if mod['kind'] != 'mem' or known_unmapped(mod['addr'], hdr):
            t.expected = mod
            return True
    return False


# ------------------------------------------------------------------ words

REGFIELDS = ((0, 5), (5, 5), (10, 5), (16, 5))


def mutants(word, form, r, n, pc):
    """Up to n words of the same form made by changing operand bits of `word`."""
    out = set()
    tries = 0
    while len(out) < n and tries < n * 40:
        tries += 1
        w = word
        for _ in range(r.randint(1, 4)):
            if r.random() < 0.6:
                lo, ln = r.choice(REGFIELDS)
                w = (w & ~(((1 << ln) - 1) << lo)) | (r.getrandbits(ln) << lo)
            else:
                w ^= 1 << r.randrange(32)
        try:
            ins = model.decode(w, pc)
        except model.Undefined:
            continue
        if ins.form != form or ins.meta.get('unpredictable') or w == word:
            continue
        if is_self_branch(ins, pc):
            continue
        out.add(w)
    return sorted(out)


def is_self_branch(ins, pc):
    t = ins.meta.get('branch_target')
    return t is not None and t == pc


# ------------------------------------------------------------------ plants

def plant(name):
    """Make the model deliberately wrong in one place; the gate must then fail."""
    if name == 'adds-carry':
        orig = model.add_with_carry

        def bad(x, y, carry, N):
            res, nzcv = orig(x, y, carry, N)
            return res, nzcv ^ 0b0010 if (x & 1) else nzcv  # C wrong whenever x is odd
        model.add_with_carry = bad
    elif name == 'asr-as-lsr':
        orig_dp = model.dp_imm

        def bad_dp(w, pc):
            if model.bits(w, 25, 23) == 6 and model.bits(w, 30, 29) == 0:
                w = (w & ~(3 << 29)) | (2 << 29)  # SBFM executed as UBFM: asr behaves as lsr
                ins = orig_dp(w, pc)
                if ins is not None:
                    ins.form = ins.form.replace('UBFM', 'SBFM')
                return ins
            return orig_dp(w, pc)
        model.dp_imm = bad_dp
    elif name == 'fadd-rz':
        import fp as _fp
        orig_round = _fp.fp_round

        def bad_round(value, N, st, rmode=None, inexact_hint=False):
            return orig_round(value, N, st, _fp.RZ if rmode is None else rmode, inexact_hint)
        _fp.fp_round = bad_round
    elif name == 'ldp-swap':
        orig_pair = model.ldst_pair

        def bad_pair(w):
            if model.bits(w, 22, 22):
                rt, rt2 = model.bits(w, 4, 0), model.bits(w, 14, 10)
                w = (w & ~0x7c1f) | (rt << 10) | rt2
            return orig_pair(w)
        model.ldst_pair = bad_pair
    elif name:
        raise SystemExit('unknown plant %s' % name)


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--inventory', required=True)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--states', type=int, default=3, help='random states per distinct Rail word')
    ap.add_argument('--mutants', type=int, default=60, help='mutant words per form')
    ap.add_argument('--max-words', type=int, default=0, help='cap distinct Rail words per form (0: all)')
    ap.add_argument('--plant', default='')
    ap.add_argument('--harness', default='')
    ap.add_argument('--show', type=int, default=30)
    a = ap.parse_args()
    plant(a.plant)
    with open(a.inventory) as f:
        inv = json.load(f)
    r = random.Random(a.seed)
    tmp = tempfile.mkdtemp(prefix='arm64model.')
    exe = a.harness or build_harness(tmp)
    h = Harness(exe)
    hdr = h.hdr
    code_start = hdr[1]
    skipped = collections.Counter()
    jobs = []  # (word, label): made first, run in chunks so memory stays small
    for form, info in inv['forms'].items():
        if form == 'SVC':
            skipped['SVC (a system call: the kernel decides, not the ISA)'] += info['distinct_words']
            continue
        ws = [int(x, 16) for x in info['words']]
        if a.max_words and len(ws) > a.max_words:
            ws = r.sample(ws, a.max_words)
        for w in ws:
            ins = model.decode(w, code_start)
            if ins.meta.get('unpredictable'):
                skipped['Rail word in a CONSTRAINED UNPREDICTABLE encoding: %s %08x' % (form, w)] += 1
                continue
            if is_self_branch(ins, code_start):
                skipped['branch to itself at the test address'] += 1
                continue
            jobs += [(w, 'rail %s %08x' % (form, w))] * a.states
        for w in mutants(r.choice(ws), form, r, a.mutants, code_start) if a.mutants else []:
            jobs.append((w, 'mutant %s %08x' % (form, w)))
    bad = run = 0
    stops = collections.Counter()
    per_form = collections.Counter()
    bad_form = collections.Counter()
    for c in range(0, len(jobs), 5000):
        tests = []
        for w, label in jobs[c:c + 5000]:
            t = Test([w], label)
            if comparable_state(t, r, hdr, model.decode(w, code_start)):
                tests.append(t)
            else:
                skipped['%s, no state whose memory answer is known on both sides: %s' % (
                    'Rail word' if label.startswith('rail') else 'mutant', label.split()[1])] += 1
        for t, nat in zip(tests, h.run(tests)):
            form = t.label.split()[1]
            per_form[form] += 1
            run += 1
            stops[SIG.get(nat['sig'], nat['sig'])] += 1
            d = compare(t, nat, t.expected)
            if d:
                bad += 1
                bad_form[form] += 1
                if bad <= a.show:
                    ins = model.decode(t.words[0], code_start)
                    print('DISAGREE %s (%s): %s' % (t.label, ins.text, '; '.join(d[:4])))
                    print('   state: nzcv=%s fpcr=%08x fpsr=%08x x=%s' % (
                        format(t.nzcv, '04b'), t.fpcr, t.fpsr,
                        ' '.join('%x' % v for v in t.x[:8])))
    h.close()
    for k, v in sorted(skipped.items()):
        print('not run: %d %s' % (v, k))
    for f, n in sorted(bad_form.items(), key=lambda kv: -kv[1]):
        print('disagreeing form: %-20s %d of %d' % (f, n, per_form[f]))
    print('stops: ' + ', '.join('%s %d' % kv for kv in stops.most_common()))
    print('harness: %s' % h.where())
    print('difftest: %d forms, %d vectors run, %d disagreements (seed %d%s)' % (
        len(per_form), run, bad, a.seed, ', plant ' + a.plant if a.plant else ''))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
