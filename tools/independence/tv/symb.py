# ruff: noqa: UP031
"""The symbolic check: a function's machine code against its source, for all inputs.

Values are terms over 64-bit words: polynomials modulo 2^64 whose variables are atoms. An atom
is an input (`('v', a)`: a Rail int parameter, so a value in [-2^62, 2^62)), an unknown word
(`('r', x)`: a register's or a cell's value on entry), or an operation the polynomials cannot
hold (`S(p)`: p's low 63 bits sign-extended, which is what a Rail int is; `sdiv`; `asr`,
`lsr`, `and`, `orr`, `eor`; a fresh heap block). Two values are the same when their normal
forms are equal. The normal form is sound, not complete: equal forms mean equal functions,
different forms prove nothing (the check then says "not proved", never "wrong" on that basis).

Rules the normal form uses, each a fact about integers modulo 2^64:
  * c * S(q) * m == c * q * m when c is even (S(q) and q differ by a multiple of 2^63);
  * inside S(.) every S(r) may be read as r (S only looks at the low 63 bits);
  * S(a) == a for an input a (it is in range), S(constant) is the constant sign-extended;
  * asr(2q + 1, 1) == S(q) (a tagged word shifted right by one is the Rail int it holds);
  * a signed or unsigned comparison of two tagged words 2p+1 and 2q+1 is the same comparison of
    S(p) and S(q) (2S(p)+1 is the exact signed value of the word, and doubling keeps order).

The machine side executes the function's words, decoded by the model's decoder
(tools/independence/arm64/model.py; this file reads each form's fields from the word as the
Arm ARM lays them out), over these terms. A conditional branch, `csel` or `cset` whose condition
the path has not decided forks the path; the path records the condition (an atom and its
polarity). The source side is railsem.py's evaluator over the same terms (SymSource): a
comparison makes the same canonical atom, and the source may only take a branch the machine's
path has decided. A function with one loop (a backward branch inside it, which is what Rail
makes of a tail call to itself) is checked by induction: the state at the loop head on first
arrival is the invariant (each location as a term of the parameters); from the loop head with
fresh parameters q, every path must either return the source's f(q) or come back to the loop
head in the invariant's state for the source's next call f(q'). Locations that do not come back
the same are dropped from the invariant until it is inductive (Houdini). A location that comes
back equal except for S(.) (a value the source wraps to 63 bits that the machine kept in 64) is
kept under a side condition, reported: the function is then proved only for inputs where that
value stays in range.

Each proved path is also replayed concretely: inputs that satisfy its conditions are drawn, the
function is run on the model (machine.Runner) and the source on railsem.Concrete, and both must
give what the terms say. A difference there is a fault in this file, reported as such.
"""
import os
import random
import signal
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import machine
import railsem

model = machine.model
M = 1 << 64
MASK = M - 1
M63 = 1 << 63


class NotProved(Exception):
    pass


class Undecided(NotProved):
    pass


class Internal(Exception):
    """The check contradicted itself (a proof the concrete replay does not bear out). Not a
    NotProved: it is reported as an error and fails the validation."""


class SelfCall(Exception):
    def __init__(self, args):
        super().__init__('self call')
        self.args = args


# ------------------------------------------------------------------------------ terms

def _rk(x):
    return repr(x)


class Poly:
    """sum of coeff * monomial, coefficients mod 2^64; a monomial is a sorted tuple of atoms."""
    __slots__ = ('d', 'key')

    def __init__(self, d):
        self.d = d
        self.key = tuple(sorted(d.items(), key=_rk))

    def __eq__(self, o):
        return isinstance(o, Poly) and self.key == o.key

    def __hash__(self):
        return hash(self.key)

    def __repr__(self):
        if not self.d:
            return '0'
        parts = []
        for mono, c in self.key:
            cs = c - M if c >= M // 2 else c
            if not mono:
                parts.append(str(cs))
            else:
                parts.append(('%d*' % cs if cs != 1 else '') + '*'.join(atom_text(a) for a in mono))
        return ' + '.join(parts)

    def const(self):
        """The value as an unsigned word when constant, else None."""
        if not self.d:
            return 0
        if len(self.d) == 1 and () in self.d:
            return self.d[()]
        return None

    def atoms(self):
        s = set()
        for mono in self.d:
            s.update(mono)
        return s


def atom_text(a):
    k = a[0]
    if k in ('v', 'r'):
        return a[1]
    if k == 'heap':
        return 'heap%d' % a[1]
    return '%s(%s)' % (k, ', '.join(repr(from_key(x)) if isinstance(x, tuple) else str(x) for x in a[1:]))


def from_key(key):
    return Poly(dict(key))


def _raw(d, mod=M):
    out = {}
    for mono, c in d.items():
        c %= mod
        if c:
            out[mono] = c
    return out


def _mul_d(a, b, mod=M):
    out = {}
    for m1, c1 in a.items():
        for m2, c2 in b.items():
            m = tuple(sorted(m1 + m2, key=_rk))
            out[m] = (out.get(m, 0) + c1 * c2) % mod
    return out


def norm(d):
    """The normal form modulo 2^64 (the S rule applied until it no longer applies)."""
    d = _raw(d)
    changed = True
    while changed:
        changed = False
        for mono, c in list(d.items()):
            if c % 2 == 0:
                for i, a in enumerate(mono):
                    if a[0] == 'S':
                        rest = mono[:i] + mono[i + 1:]
                        del d[mono]
                        add = _mul_d({rest: c}, dict(a[1]))
                        for m, v in add.items():
                            d[m] = (d.get(m, 0) + v) % M
                        d = _raw(d)
                        changed = True
                        break
            if changed:
                break
    return Poly(d)


def const(v):
    return Poly(_raw({(): v}))


def atom(a):
    return Poly({(a,): 1})


def add(p, q):
    d = dict(p.d)
    for m, c in q.d.items():
        d[m] = d.get(m, 0) + c
    return norm(d)


def neg(p):
    return norm({m: -c for m, c in p.d.items()})


def sub(p, q):
    return add(p, neg(q))


def mul(p, q):
    return norm(_mul_d(p.d, q.d))


def strip_s(p, mod=M):
    """p with every S(r) read as r (valid modulo 2^63)."""
    d = {}
    for mono, c in p.d.items():
        term = {(): c}
        for a in mono:
            if a[0] == 'S':
                term = _mul_d(term, strip_s(from_key(a[1]), mod).d, mod)
            else:
                term = _mul_d(term, {(a,): 1}, mod)
        for m, v in term.items():
            d[m] = (d.get(m, 0) + v) % mod
    return Poly(_raw(d, mod))


def sx(v, n=64):
    v &= (1 << n) - 1
    return v - (1 << n) if v >> (n - 1) else v


def sext63(p):
    """S(p): the Rail int a word's low 63 bits are."""
    q = strip_s(p, M63)
    c = q.const()
    if c is not None:
        return const(sx(c, 63))
    if len(q.d) == 1:
        (mono, c1), = q.d.items()
        if c1 == 1 and len(mono) == 1 and mono[0][0] == 'v':
            return Poly({mono: 1})
    return atom(('S', q.key))


def tagged_inner(p):
    """q when p == 2q + 1 (every coefficient but the constant even, the constant odd)."""
    c0 = p.d.get((), 0)
    if c0 % 2 != 1:
        return None
    if any(c % 2 for m, c in p.d.items() if m):
        return None
    return Poly({m: (c // 2) % M63 for m, c in p.d.items() if (c // 2) % M63 or not m})


def even_inner(p):
    if any(c % 2 for c in p.d.values()):
        return None
    return Poly({m: (c // 2) % M63 for m, c in p.d.items() if (c // 2) % M63})


def asr(p, k):
    c = p.const()
    if c is not None:
        return const(sx(c) >> k)
    if k == 0:
        return p
    if k == 1:
        q = tagged_inner(p)
        if q is None:
            q = even_inner(p)
        if q is not None:
            return sext63(q)
    return atom(('asr', p.key, k))


def lsr(p, k):
    c = p.const()
    if c is not None:
        return const(c >> k)
    if k == 0:
        return p
    return atom(('lsr', p.key, k))


def lsl(p, k):
    return mul(p, const(1 << k))


def bitop(kind, p, q):
    a, b = p.const(), q.const()
    if a is not None and b is not None:
        return const({'and': a & b, 'orr': a | b, 'eor': a ^ b}[kind])
    if b is None and a is not None:
        p, q, a, b = q, p, b, a
    if b is not None:
        if kind == 'and' and b == 0:
            return const(0)
        if kind == 'and' and b == MASK:
            return p
        if kind in ('orr', 'eor') and b == 0:
            return p
        if b == 1:
            low = p.d.get((), 0) % 2
            all_even = not any(c % 2 for m, c in p.d.items() if m)
            if all_even:
                if kind == 'and':
                    return const(low)
                if kind == 'orr':
                    return p if low else add(p, const(1))
                return add(p, const(-1 if low else 1))
    if p == q:
        if kind in ('and', 'orr'):
            return p
        return const(0)
    x, y = sorted((p.key, q.key), key=_rk)
    return atom((kind, x, y))


def sdiv(p, q):
    a, b = p.const(), q.const()
    if a is not None and b is not None:
        a, b = sx(a), sx(b)
        if b == 0:
            return const(0)
        r = abs(a) // abs(b)
        return const(-r if (a < 0) != (b < 0) else r)
    if b == 1:
        return p
    return atom(('sdiv', p.key, q.key))


def subst(p, env):
    """p with each input atom ('v', n) in env replaced by env[n] (a Poly)."""
    out = const(0)
    for mono, c in p.d.items():
        term = const(c)
        for a in mono:
            term = mul(term, subst_atom(a, env))
        out = add(out, term)
    return out


def subst_atom(a, env):
    k = a[0]
    if k == 'v':
        return env.get(a[1], atom(a))
    if k in ('r', 'heap'):
        return atom(a)
    if k == 'S':
        return sext63(subst(from_key(a[1]), env))
    if k == 'sdiv':
        return sdiv(subst(from_key(a[1]), env), subst(from_key(a[2]), env))
    if k == 'asr':
        return asr(subst(from_key(a[1]), env), a[2])
    if k == 'lsr':
        return lsr(subst(from_key(a[1]), env), a[2])
    if k in ('and', 'orr', 'eor'):
        return bitop(k, subst(from_key(a[1]), env), subst(from_key(a[2]), env))
    if k in ('lslv', 'lsrv', 'asrv'):
        x, n = subst(from_key(a[1]), env), subst(from_key(a[2]), env)
        c = n.const()
        if c is not None:
            return {'lslv': lsl, 'lsrv': lsr, 'asrv': asr}[k](x, c % 64)
        return atom((k, x.key, n.key))
    raise NotProved('substitution into %s' % k)


def evaluate(p, env):
    """The unsigned 64-bit value of p when each atom takes its value from env (a dict from
    atom to int; an input atom's value is the int itself)."""
    total = 0
    for mono, c in p.d.items():
        t = c
        for a in mono:
            t = (t * eval_atom(a, env)) & MASK
        total = (total + t) & MASK
    return total


def eval_atom(a, env):
    if a in env:
        return env[a] & MASK
    k = a[0]
    if k == 'S':
        return sx(evaluate(from_key(a[1]), env), 63) & MASK
    if k == 'sdiv':
        x, y = sx(evaluate(from_key(a[1]), env)), sx(evaluate(from_key(a[2]), env))
        if y == 0:
            return 0
        r = abs(x) // abs(y)
        return (-r if (x < 0) != (y < 0) else r) & MASK
    if k == 'asr':
        return (sx(evaluate(from_key(a[1]), env)) >> a[2]) & MASK
    if k == 'lsr':
        return evaluate(from_key(a[1]), env) >> a[2]
    if k in ('and', 'orr', 'eor'):
        x, y = evaluate(from_key(a[1]), env), evaluate(from_key(a[2]), env)
        return {'and': x & y, 'orr': x | y, 'eor': x ^ y}[k]
    if k in ('lslv', 'lsrv', 'asrv'):
        x, n = evaluate(from_key(a[1]), env), evaluate(from_key(a[2]), env) % 64
        return {'lslv': (x << n) & MASK, 'lsrv': x >> n, 'asrv': (sx(x) >> n) & MASK}[k]
    raise KeyError(a)


# ----------------------------------------------------------------------- conditions

def eq_atom(x, y):
    """('eq', D) for x == y, or a Python bool when it is decided by the terms."""
    t1, t2 = tagged_inner(x), tagged_inner(y)
    if t1 is not None and t2 is not None:
        x, y = sext63(t1), sext63(t2)
    dd = sub(x, y)
    c = dd.const()
    if c is not None:
        return c == 0
    nd = neg(dd)
    return ('eq', min(dd.key, nd.key, key=_rk))


def lt_atom(kind, x, y):
    """('slt' or 'ult', x, y) for x < y, or a bool."""
    t1, t2 = tagged_inner(x), tagged_inner(y)
    if t1 is not None and t2 is not None:
        x, y = sext63(t1), sext63(t2)
    a, b = x.const(), y.const()
    if a is not None and b is not None:
        return sx(a) < sx(b) if kind == 'slt' else a < b
    if x == y:
        return False
    return (kind, x.key, y.key)


def lnot(c):
    if isinstance(c, bool):
        return not c
    if c[0] == 'not':
        return c[1]
    return ('not', c)


def cond_of(flags, cond):
    """The condition (an atom, its negation, a bool, or ('and'/'or', c1, c2)) that `cond`
    names after the flags were set by `flags` (Arm ARM, ConditionHolds)."""
    if cond == 14 or cond == 15:
        return True
    if flags is None:
        raise NotProved('flags read before any instruction set them')
    base, inv = cond >> 1, cond & 1
    kind = flags[0]
    if kind == 'sub':
        x, y = flags[1], flags[2]
        c = {0: lambda: eq_atom(x, y), 1: lambda: lnot(lt_atom('ult', x, y)),
             4: lambda: lt_atom('ult', y, x), 5: lambda: lnot(lt_atom('slt', x, y)),
             6: lambda: lt_atom('slt', y, x)}.get(base)
        if c is None:
            r = ('flag', cond & ~1, x.key, y.key)
        else:
            r = c()
    elif kind == 'add':
        x, y = flags[1], flags[2]
        r = eq_atom(x, neg(y)) if base == 0 else ('aflag', cond & ~1, x.key, y.key)
    else:  # logic: N = bit 63 of r, Z = r == 0, C = V = 0
        res = flags[1]
        z = eq_atom(res, const(0))
        n = lt_atom('slt', res, const(0))
        r = {0: z, 1: False, 2: n, 3: False, 4: False, 5: lnot(n),
             6: ('and', lnot(z), lnot(n))}.get(base)
        if r is None:
            raise NotProved('condition %d after a logical op' % cond)
    return lnot(r) if inv else r


# ------------------------------------------------------------------- path decisions

class Path:
    """The decisions a path has made, replayed from a prefix, forking on new ones."""

    def __init__(self, prefix, pending, limit):
        self.prefix = prefix
        self.made = []
        self.assume = {}
        self.pending = pending
        self.limit = limit

    def decide(self, c):
        if isinstance(c, bool):
            return c
        if c[0] == 'not':
            return not self.decide(c[1])
        if c[0] == 'and':
            return self.decide(c[1]) and self.decide(c[2])
        if c[0] == 'or':
            return self.decide(c[1]) or self.decide(c[2])
        if c in self.assume:
            return self.assume[c]
        i = len(self.made)
        if i < len(self.prefix):
            v = self.prefix[i]
        else:
            v = True
            if len(self.pending) > self.limit:
                raise NotProved('more than %d paths' % self.limit)
            self.pending.append(self.made + [False])
        self.made.append(v)
        self.assume[c] = v
        return v

    def know(self, c):
        """The value of c if the path decided it, else raise Undecided (the source side may
        not fork: it must follow the machine's path)."""
        if isinstance(c, bool):
            return c
        if c[0] == 'not':
            return not self.know(c[1])
        if c[0] == 'and':
            return self.know(c[1]) and self.know(c[2])
        if c[0] == 'or':
            return self.know(c[1]) or self.know(c[2])
        if c in self.assume:
            return self.assume[c]
        raise Undecided('the source tests %s, which the code did not' % cond_text(c))


def cond_text(c):
    if isinstance(c, bool):
        return str(c)
    if c[0] == 'not':
        return 'not ' + cond_text(c[1])
    if c[0] in ('and', 'or'):
        return '(%s %s %s)' % (cond_text(c[1]), c[0], cond_text(c[2]))
    if c[0] == 'eq':
        return '%r == 0' % from_key(c[1])
    if c[0] in ('slt', 'ult'):
        return '%r %s %r' % (from_key(c[1]), '<' if c[0] == 'slt' else '<u', from_key(c[2]))
    return repr(c)


# ------------------------------------------------------------------- the source side

class SymBool:
    __slots__ = ('c',)

    def __init__(self, c):
        self.c = c


class SymSource:
    """railsem's domain over terms: an int is a Poly p whose Rail value is S(p)."""

    def __init__(self, path, domain=None):
        self.path = path
        self.domain = domain if domain is not None else set()

    def int_lit(self, v):
        return const(railsem.wrap63(v))

    def bool_lit(self, b):
        return SymBool(b)

    def is_int(self, v):
        return isinstance(v, Poly)

    def is_bool(self, v):
        return isinstance(v, SymBool)

    def arith(self, op, a, b):
        if not isinstance(a, Poly) or not isinstance(b, Poly):
            raise railsem.Unsupported('%s on non-ints' % op)
        if op == '+':
            return add(a, b)
        if op == '-':
            return sub(a, b)
        if op == '*':
            return mul(a, b)
        sa, sb = sext63(a), sext63(b)
        q = sdiv(sa, sb)  # truncating, 0 for a zero divisor (NUMERICS.md 3)
        if op == '/':
            return q
        return sub(sa, mul(q, sb))  # a - (a / b) * b, which is a when b is 0

    def compare(self, op, a, b):
        if isinstance(a, SymBool) or isinstance(b, SymBool):
            if op not in ('==', '!='):
                raise railsem.Unsupported('order on bools')
            x, y = self.truth(a), self.truth(b)
            return SymBool((x == y) == (op == '=='))
        sa, sb = sext63(a), sext63(b)
        if op in ('==', '!='):
            c = eq_atom(sa, sb)
            return SymBool(c if op == '==' else lnot(c))
        if op == '<':
            return SymBool(lt_atom('slt', sa, sb))
        if op == '>':
            return SymBool(lt_atom('slt', sb, sa))
        if op == '<=':
            return SymBool(lnot(lt_atom('slt', sb, sa)))
        return SymBool(lnot(lt_atom('slt', sa, sb)))

    def truth(self, v):
        if not isinstance(v, SymBool):
            raise railsem.Unsupported('a condition that is not a bool')
        return self.path.know(v.c)

    def bool_not(self, v):
        return SymBool(not self.truth(v))

    def bits(self, name, a, b):
        sa, sb = sext63(a), sext63(b)
        if name in ('bit_and', 'bit_or', 'bit_xor'):
            return bitop({'bit_and': 'and', 'bit_or': 'orr', 'bit_xor': 'eor'}[name], sa, sb)
        n = sb.const()
        if n is None:
            # builtins.md gives a meaning for counts 0..63 only: the proof is for those
            self.domain.add('%r in 0..63' % sb)
            return atom(('lslv' if name == 'shl' else 'lsrv', sa.key, sb.key))
        if not 0 <= n <= 63:
            raise railsem.OutOfDomain('the source shifts by %d' % n)
        return lsl(sa, n) if name == 'shl' else lsr(sa, n)


class LoopEnv(railsem.Env):
    """An Env whose evaluation of `stop` at the outermost level stops at its tail call to
    itself (raising SelfCall with the arguments) and refuses a call to itself elsewhere."""

    def __init__(self, defs, dom, stop):
        super().__init__(defs, dom, fuel=20000, max_depth=200)
        self.stop = stop

    def on_call(self, name, vals):
        if name == self.stop:
            if self.depth == 1:
                raise SelfCall(vals)
            raise NotProved('a call to itself that is not a tail call')


# ------------------------------------------------------------------ the machine side

def bits(w, hi, lo):
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


RETS = ('ret',)


class State:
    def __init__(self):
        self.x = [atom(('r', 'x%d' % i)) for i in range(31)]
        self.v = [atom(('r', 'd%d' % i)) for i in range(32)]
        self.sp = const(machine.STACK_TOP - 4096)
        self.x[28] = const(machine.STACK_LIMIT)
        self.mem = {}
        self.flags = None
        self.heap = 0
        self.fresh = 0
        self.tabw = {}

    def copy(self):
        s = State.__new__(State)
        s.x, s.v, s.sp, s.mem, s.flags = list(self.x), list(self.v), self.sp, dict(self.mem), self.flags
        s.heap, s.fresh, s.tabw = self.heap, self.fresh, dict(self.tabw)
        return s


class SymMachine:
    """Executes one path of a function's code over terms."""

    def __init__(self, prog, state, path, alloc, cut=None, max_steps=20000):
        self.prog, self.s, self.path, self.alloc = prog, state, path, alloc
        self.cut = cut
        self.max_steps = max_steps

    def rx(self, r, sp=False):
        if r == 31:
            return self.s.sp if sp else const(0)
        return self.s.x[r]

    def wx(self, r, v, sp=False):
        if r == 31:
            if sp:
                if v.const() is None:
                    raise NotProved('sp became symbolic')
                self.s.sp = v
            return
        self.s.x[r] = v

    def where(self, addr):
        c = addr.const()
        if c is not None:
            return ('abs', c)
        base = Poly({m: v for m, v in addr.d.items() if m})
        if len(base.d) == 1:
            (mono, k), = base.d.items()
            if k == 1 and len(mono) == 1 and mono[0][0] == 'heap':
                return ('heap', mono[0][1], addr.d.get((), 0))
        raise NotProved('an access at a symbolic address %r' % addr)

    def load(self, addr):
        k = self.where(addr)
        if k[0] == 'abs' and k[1] % 8:
            raise NotProved('an unaligned access')
        if k not in self.s.mem:
            self.s.mem[k] = atom(('r', 'm%d_%s' % (self.s.fresh, '_'.join(str(x) for x in k))))
            self.s.fresh += 1
        return self.s.mem[k]

    def store(self, addr, v):
        k = self.where(addr)
        if k[0] == 'abs' and k[1] % 8:
            raise NotProved('an unaligned access')
        self.s.mem[k] = v

    def run(self, pc, first=True):
        """Execute from pc; returns ('ret', state) or ('cut', state)."""
        steps = 0
        while True:
            if self.cut is not None and pc == self.cut and not first:
                return 'cut', pc
            first = False
            if steps >= self.max_steps:
                raise NotProved('a path longer than %d instructions' % self.max_steps)
            steps += 1
            if pc == self.alloc:
                self.s.x[0] = Poly({(('heap', self.s.heap),): 1})
                self.s.heap += 1
                for i in range(1, 18):
                    self.s.x[i] = atom(('r', 'clob%d_%d' % (self.s.heap, i)))
                pc = self.ret_target(self.s.x[30])
                continue
            off = pc - self.prog.base
            if not 0 <= off < len(self.prog.text) - 3:
                raise NotProved('a jump outside the program text')
            w = int.from_bytes(self.prog.text[off:off + 4], 'little')
            try:
                ins = model.decode(w, pc)
            except model.Undefined:
                raise NotProved('an undecodable word at %x' % pc) from None
            nxt = self.step(ins, w, pc)
            if nxt == 'ret':
                return 'ret', pc
            pc = nxt

    def table_read(self, k):
        """A read of a memo table: by the table's invariant (every entry is 0 or the tagged
        result of the table's function at that index) the value is that atom."""
        owner = self.prog.table_owner(k[1])
        if owner is None:
            raise NotProved('a read of a table at %x that is not one function\'s memo' % k[1])
        for t, _idx in self.s.tabw:
            if t == k[1]:
                raise NotProved('a memo read after a memo write in one path')
        return atom(('memo', owner, k[2]))

    def table_write(self, k, v):
        owner = self.prog.table_owner(k[1])
        if owner is None:
            raise NotProved('a write to a table at %x that is not one function\'s memo' % k[1])
        self.s.tabw[(k[1], k[2])] = (owner, v)

    def ret_target(self, t):
        c = t.const()
        if c is None:
            raise NotProved('a return to a symbolic address')
        return c

    def step(self, ins, w, pc):
        f = ins.form
        s = self.s
        rd, rn, rm = bits(w, 4, 0), bits(w, 9, 5), bits(w, 20, 16)
        nxt = pc + 4
        if f.endswith('_w') or '_w_' in f:
            raise NotProved('a 32-bit form %s' % f)
        if f in ('ADD_imm_x', 'SUB_imm_x', 'ADDS_imm_x', 'SUBS_imm_x'):
            imm = bits(w, 21, 10) << (12 if bits(w, 22, 22) else 0)
            S = f.startswith(('ADDS', 'SUBS'))
            a = self.rx(rn, sp=True)
            if f.startswith('SUB'):
                r = sub(a, const(imm))
                if S:
                    s.flags = ('sub', a, const(imm))
            else:
                r = add(a, const(imm))
                if S:
                    s.flags = ('add', a, const(imm))
            self.wx(rd, r, sp=not S)
        elif f in ('ADD_sreg_x', 'SUB_sreg_x', 'ADDS_sreg_x', 'SUBS_sreg_x'):
            b = self.shifted(self.rx(rm), bits(w, 23, 22), bits(w, 15, 10))
            a = self.rx(rn)
            S = f.startswith(('ADDS', 'SUBS'))
            if f.startswith('SUB'):
                r = sub(a, b)
                if S:
                    s.flags = ('sub', a, b)
            else:
                r = add(a, b)
                if S:
                    s.flags = ('add', a, b)
            self.wx(rd, r)
        elif f in ('AND_imm_x', 'ORR_imm_x', 'EOR_imm_x', 'ANDS_imm_x'):
            imm = model.decode_bit_masks(bits(w, 22, 22), bits(w, 15, 10), bits(w, 21, 16), True, 64)[0]
            kind = {'AND': 'and', 'ORR': 'orr', 'EOR': 'eor', 'ANDS': 'and'}[f.split('_')[0]]
            r = bitop(kind, self.rx(rn), const(imm))
            if f == 'ANDS_imm_x':
                s.flags = ('logic', r)
                self.wx(rd, r)
            else:
                self.wx(rd, r, sp=True)
        elif f in ('AND_reg_x', 'ORR_reg_x', 'EOR_reg_x', 'ANDS_reg_x'):
            if bits(w, 21, 21):
                raise NotProved('an inverted logical form')
            b = self.shifted(self.rx(rm), bits(w, 23, 22), bits(w, 15, 10))
            kind = {'AND': 'and', 'ORR': 'orr', 'EOR': 'eor', 'ANDS': 'and'}[f.split('_')[0]]
            r = bitop(kind, self.rx(rn), b)
            if f == 'ANDS_reg_x':
                s.flags = ('logic', r)
            self.wx(rd, r)
        elif f in ('MOVZ_x', 'MOVN_x', 'MOVK_x'):
            pos = 16 * bits(w, 22, 21)
            imm = bits(w, 20, 5) << pos
            if f == 'MOVZ_x':
                r = const(imm)
            elif f == 'MOVN_x':
                r = const(~imm)
            else:
                old = self.rx(rd).const()
                if old is None:
                    raise NotProved('movk into a symbolic register')
                r = const((old & ~(0xffff << pos)) | imm)
            self.wx(rd, r)
        elif f in ('SBFM_x', 'UBFM_x'):
            immr, imms = bits(w, 21, 16), bits(w, 15, 10)
            a = self.rx(rn)
            if f == 'SBFM_x' and imms == 63:
                r = asr(a, immr)
            elif f == 'SBFM_x' and immr == 0 and imms == 62:
                r = sext63(a)  # sbfx xd, xn, #0, #63
            elif f == 'UBFM_x' and imms == 63:
                r = lsr(a, immr)
            elif f == 'UBFM_x' and imms + 1 == immr:
                r = lsl(a, 63 - imms)
            else:
                raise NotProved('a bitfield form %s %d %d' % (f, immr, imms))
            self.wx(rd, r)
        elif f in ('MADD_x', 'MSUB_x'):
            ra = bits(w, 14, 10)
            p = mul(self.rx(rn), self.rx(rm))
            r = add(self.rx(ra), p) if not bits(w, 15, 15) else sub(self.rx(ra), p)
            self.wx(rd, r)
        elif f in ('LSLV_x', 'LSRV_x', 'ASRV_x'):
            a, n = self.rx(rn), self.rx(rm)
            c = n.const()
            if c is not None:
                r = {'LSLV_x': lsl, 'LSRV_x': lsr, 'ASRV_x': asr}[f](a, c % 64)
            else:
                r = atom(({'LSLV_x': 'lslv', 'LSRV_x': 'lsrv', 'ASRV_x': 'asrv'}[f], a.key, n.key))
            self.wx(rd, r)
        elif f == 'SDIV_x':
            self.wx(rd, sdiv(self.rx(rn), self.rx(rm)))
        elif f in ('CSEL_x', 'CSINC_x', 'CSINV_x', 'CSNEG_x'):
            c = self.path.decide(cond_of(s.flags, bits(w, 15, 12)))
            if c:
                r = self.rx(rn)
            else:
                b = self.rx(rm)
                r = {'CSEL_x': b, 'CSINC_x': add(b, const(1)), 'CSINV_x': sub(const(-1), b),
                     'CSNEG_x': neg(b)}[f]
            self.wx(rd, r)
        elif f == 'B':
            return pc + sx(bits(w, 25, 0), 26) * 4
        elif f == 'BL':
            s.x[30] = const(pc + 4)
            return pc + sx(bits(w, 25, 0), 26) * 4
        elif f == 'B.cond':
            if self.path.decide(cond_of(s.flags, bits(w, 3, 0))):
                return pc + sx(bits(w, 23, 5), 19) * 4
        elif f in ('CBZ_x', 'CBNZ_x'):
            z = self.path.decide(eq_atom(self.rx(rd), const(0)))
            if z == (f == 'CBZ_x'):
                return pc + sx(bits(w, 23, 5), 19) * 4
        elif f in ('TBZ', 'TBNZ'):
            b = (bits(w, 31, 31) << 5) | bits(w, 23, 19)
            bit = bitop('and', self.rx(rd), const(1 << b))
            z = self.path.decide(eq_atom(bit, const(0)))
            if z == (f == 'TBZ'):
                return pc + sx(bits(w, 18, 5), 14) * 4
        elif f == 'RET':
            t = self.rx(rn)
            if t == atom(('r', 'x30')):
                return 'ret'
            return self.ret_target(t)
        elif f in ('LDR_x_uimm', 'STR_x_uimm', 'LDR_d_uimm', 'STR_d_uimm'):
            addr = add(self.rx(rn, sp=True), const(bits(w, 21, 10) * 8))
            self.ldst(f, rd, addr)
        elif f in ('LDR_x_pre', 'LDR_x_post', 'STR_x_pre', 'STR_x_post', 'LDR_d_pre', 'LDR_d_post',
                   'STR_d_pre', 'STR_d_post'):
            imm = sx(bits(w, 20, 12), 9)
            base = self.rx(rn, sp=True)
            addr = add(base, const(imm)) if f.endswith('pre') else base
            self.ldst(f, rd, addr)
            self.wx(rn, add(base, const(imm)), sp=True)
        elif f in ('LDP_x_off', 'STP_x_off', 'LDP_x_pre', 'STP_x_pre', 'LDP_x_post', 'STP_x_post'):
            imm = sx(bits(w, 21, 15), 7) * 8
            rt2 = bits(w, 14, 10)
            base = self.rx(rn, sp=True)
            addr = base if f.endswith('post') else add(base, const(imm))
            if f.startswith('LDP'):
                a, b = self.load(addr), self.load(add(addr, const(8)))
                s.x[rd] = a
                s.x[rt2] = b
            else:
                v1, v2 = self.rx(rd), self.rx(rt2)
                self.store(addr, v1)
                self.store(add(addr, const(8)), v2)
            if not f.endswith('off'):
                self.wx(rn, add(base, const(imm)), sp=True)
        elif f in ('LDR_x_reg', 'STR_x_reg'):
            opt, S = bits(w, 15, 13), bits(w, 12, 12)
            if opt not in (3, 7):
                raise NotProved('an extended register offset')
            base, idx = self.rx(rn, sp=True), self.rx(rm)
            if S and base.const() is not None and idx.const() is None and self.prog.in_data(base.const()):
                # a table in the program's data at base, indexed by a term
                k = ('tab', base.const(), idx.key)
                if f == 'LDR_x_reg':
                    self.wx(rd, self.table_read(k))
                else:
                    self.table_write(k, self.rx(rd))
                return nxt
            addr = add(base, lsl(idx, 3 if S else 0))
            if f == 'LDR_x_reg':
                self.wx(rd, self.load(addr))
            else:
                self.store(addr, self.rx(rd))
        elif f == 'FMOV_from_gp_64_64':
            s.v[rd] = self.rx(rn)
        elif f == 'FMOV_to_gp_64_64':
            self.wx(rd, s.v[rn])
        elif f == 'ADRP':
            imm = (bits(w, 23, 5) << 2) | bits(w, 30, 29)
            self.wx(rd, const((pc & ~0xfff) + (sx(imm, 21) << 12)))
        elif f == 'ADR':
            imm = (bits(w, 23, 5) << 2) | bits(w, 30, 29)
            self.wx(rd, const(pc + sx(imm, 21)))
        elif f == 'NOP':
            pass
        else:
            raise NotProved('the form %s (%s)' % (f, ins.text))
        return nxt

    def shifted(self, v, typ, amt):
        if amt == 0:
            return v
        if typ == 0:
            return lsl(v, amt)
        if typ == 1:
            return lsr(v, amt)
        if typ == 2:
            return asr(v, amt)
        raise NotProved('ror')

    def ldst(self, f, rt, addr):
        d = '_d_' in f
        if f.startswith('LDR'):
            v = self.load(addr)
            if d:
                self.s.v[rt] = v
            else:
                self.wx(rt, v)
        else:
            self.store(addr, self.s.v[rt] if d else self.rx(rt))


# ------------------------------------------------------------------------ the check

def tag(kind, v, path):
    """The word that holds source value v of `kind` (a Poly or a SymBool)."""
    if kind == 'int':
        return add(mul(sext63(v), const(2)), const(1))
    if kind == 'bool':
        return const(3 if path.know(v.c) else 1)
    raise NotProved('a result of kind %s' % (kind,))


def same_result(kind, want, word, st, sm, path, memo=None):
    """None when the machine word `word` (in state st) holds source value `want`, else why not.
    memo = (name, param): the result of name(param) at top level, which a memo entry of name's
    table at index param holds by the table's invariant."""
    if memo is not None:
        why = memo_writes(st, memo, kind, want, path)
        if why:
            return why
        if len(word.d) == 1:
            (mono, c), = word.d.items()
            if c == 1 and len(mono) == 1 and mono[0][0] == 'memo':
                a = mono[0]
                if a[1] == memo[0] and memo[1] is not None and sext63(from_key(a[2])) == sext63(memo[1]):
                    return None
                return 'a memo entry %s returned for another function or index' % atom_text(a)
    elif st.tabw:
        return 'a memo write inside a callee'
    if isinstance(kind, tuple):
        loc = sm.where(word)
        if loc[0] != 'heap':
            return 'a tuple result that is not a fresh block: %r' % word
        hdr = [sm.load(add(word, const(8 * i))) for i in range(2)]
        if hdr[0] != const(3) or hdr[1] != const(len(kind[1])):
            return 'a tuple header %r, %r' % tuple(hdr)
        for i, k in enumerate(kind[1]):
            why = same_result(k, want[i], sm.load(add(word, const(16 + 8 * i))), st, sm, path)
            if why:
                return why
        return None
    t = tag(kind, want, path)
    if t != word:
        return 'the source gives %r, the code %r' % (t, word)
    return None


def is_memo_hit(word, name, param):
    """word is name's memo entry at index param: by the table's invariant, tag(name(param))."""
    if isinstance(param, Poly) and len(word.d) == 1:
        (mono, c), = word.d.items()
        if c == 1 and len(mono) == 1 and mono[0][0] == 'memo':
            a = mono[0]
            return a[1] == name and sext63(from_key(a[2])) == sext63(param)
    return False


def memo_writes(st, memo, kind, want, path):
    """Each memo write on the path keeps the invariant: name's table, index the parameter,
    the value the tagged source result."""
    for (_t, idx), (owner, v) in st.tabw.items():
        if owner != memo[0] or memo[1] is None:
            return 'a write to the memo of %s' % owner
        if sext63(from_key(idx)) != sext63(memo[1]):
            return 'a memo write at index %r, not the parameter %r' % (from_key(idx), memo[1])
        if kind not in ('int', 'bool') or v != tag(kind, want, path):
            return 'a memo write of %r, not the result' % v
    return None


def loop_head(prog, name):
    """The one target of a backward branch inside the function, or None; NotProved for more."""
    a = prog.func(name)
    heads = set()
    for pc, w in prog.words(name):
        try:
            ins = model.decode(w, pc)
        except model.Undefined:
            continue
        t = ins.meta.get('branch_target')
        if t is None:
            if ins.form == 'B':
                t = pc + sx(bits(w, 25, 0), 26) * 4
            elif ins.form in ('B.cond', 'CBZ_x', 'CBNZ_x'):
                t = pc + sx(bits(w, 23, 5), 19) * 4
            else:
                continue
        if ins.form != 'BL' and a <= t <= pc:
            heads.add(t)
    if len(heads) > 1:
        raise NotProved('%d loop heads' % len(heads))
    return heads.pop() if heads else None


def explore(prog, alloc, make_state, start, cut, limit, on_end):
    """Every path from `start`; on_end(kind, state, path, machine) judges each path's end."""
    pending = [[]]
    n = 0
    while pending:
        prefix = pending.pop()
        n += 1
        if n > limit:
            raise NotProved('more than %d paths' % limit)
        path = Path(prefix, pending, limit)
        st = make_state()
        sm = SymMachine(prog, st, path, alloc, cut)
        kind, _pc = sm.run(start)
        on_end(kind, st, path, sm)
    return n


CALLEE_SAVED = list(range(19, 30))


class OverBudget(NotProved):
    pass


def _over_budget(_sig, _frame):
    raise OverBudget('over the CPU time budget')


def check(prog, defs, kinds, name, max_paths=256, replay=12, budget=20.0, witness_budget=10.0):
    """('proved' | 'proved if no overflow' | 'not proved' | 'refuted', detail). `budget` is CPU
    seconds (ITIMER_VIRTUAL, so an alarm the caller set on real time is left alone)."""
    old = signal.signal(signal.SIGVTALRM, _over_budget)
    signal.setitimer(signal.ITIMER_VIRTUAL, budget)
    try:
        return _check(prog, defs, kinds, name, max_paths, replay)
    except Internal as e:
        return 'internal error', str(e)[:300]
    except (NotProved, railsem.Unsupported, railsem.OutOfFuel, railsem.OutOfDomain, RecursionError) as e:
        why = str(e)[:200]
    finally:
        signal.setitimer(signal.ITIMER_VIRTUAL, 0)
    # No proof. Before saying "not proved", look for a concrete input that shows a difference
    # (a wrong value, a fault, no return, callee-saved state lost): a function whose proof
    # failed because it is wrong is then refuted, not passed over.
    signal.setitimer(signal.ITIMER_VIRTUAL, witness_budget)
    try:
        w = witness(prog, defs, kinds, name)
    except (NotProved, RecursionError):
        w = None
    finally:
        signal.setitimer(signal.ITIMER_VIRTUAL, 0)
        signal.signal(signal.SIGVTALRM, old)
    if w:
        return 'refuted', '%s (no proof: %s)' % (w, why)
    return 'not proved', why


def witness(prog, defs, kinds, name, k=64):
    """A concrete input where the code and the source differ, as text, or None."""
    pks = kinds[name][0]
    if any(p not in ('int', 'bool') for p in pks):
        return None
    r = random.Random(13)
    n = sum(1 for p in pks if p == 'int')
    nb = len(pks) - n
    for ints in candidates(r, n, k, railsem.literals(defs, name)):
        bools = [r.random() < 0.5 for _ in range(nb)]
        try:
            want, got, args = concrete(prog, defs, kinds, name, pks, ints, bools)
        except (railsem.Unsupported, railsem.OutOfFuel, railsem.OutOfDomain):  # the source has no value
            continue
        if differs(want, got):
            return '%s %s: the source gives %r, the code %s' % (name, ' '.join(str(a) for a in args), want, show_got(got))
    return None


def _check(prog, defs, kinds, name, max_paths, replay):
    pks, rk = kinds[name]
    if any(k not in ('int', 'bool') for k in pks):
        raise NotProved('a parameter that is not an int or a bool')
    nb = sum(1 for k in pks if k == 'bool')
    if nb > 4:
        raise NotProved('more than 4 bool parameters')
    entry = prog.func(name)
    alloc = prog.labels.get('_rail_alloc')
    head = loop_head(prog, name)
    sp0 = machine.STACK_TOP - 4096
    side = set()
    domain = set()
    total_paths = 0
    for combo in range(1 << nb):
        bools = [(combo >> i) & 1 == 1 for i in range(nb)]
        args, words = [], []
        bi = 0
        for i, k in enumerate(pks):
            if k == 'int':
                a = atom(('v', 'a%d' % i))
                args.append(a)
                words.append(add(mul(a, const(2)), const(1)))
            else:
                args.append(SymBool(bools[bi]))
                words.append(const(3 if bools[bi] else 1))
                bi += 1

        def entry_state(words=words):
            st = State()
            for i, wd in enumerate(words):
                st.x[i] = wd
            return st

        cut_states = []
        rets = []

        def judge_entry(kind, st, path, sm, args=args, cut_states=cut_states, rets=rets):
            if kind == 'cut':
                cut_states.append(st)
                return
            if len(args) == 1 and is_memo_hit(st.x[0], name, args[0]) and not st.tabw:
                rets.append((path, saved_why(st, sp0)))
                return
            env = LoopEnv(defs, SymSource(path, domain), name if head is not None else None)
            try:
                want = env.call(name, list(args))
            except SelfCall:
                raise NotProved('the code returned where the source calls itself again') from None
            except Undecided as u:
                rets.append((path, str(u)))
                return
            except railsem.OutOfDomain as e:
                domain.add('not on a path where %s' % e)
                return
            why = same_result(rk, want, st.x[0], st, sm, path, memo=(name, args[0] if len(args) == 1 else None))
            rets.append((path, why or saved_why(st, sp0)))

        total_paths += explore(prog, alloc, entry_state, entry, head, max_paths, judge_entry)
        bad = [(p, why) for p, why in rets if why]
        for b in bad[:8]:
            verdict = refute_or_not(prog, defs, kinds, name, pks, bools, b)
            if verdict[0] == 'refuted':
                return verdict
        if bad:
            return refute_or_not(prog, defs, kinds, name, pks, bools, bad[0])
        if cut_states:
            if head is None:
                raise NotProved('a cut with no loop head')
            side |= induction(prog, defs, name, pks, rk, alloc, head, cut_states, args, max_paths, sp0, domain)
        witness = replay_paths(prog, defs, kinds, name, pks, bools, replay, exact=not side)
        if witness:
            return 'refuted', '%s (outside the side condition: %s)' % (witness, '; '.join(sorted(side)))
    dom = ' (for the inputs the documents define: %s)' % '; '.join(sorted(domain)) if domain else ''
    if side:
        return 'proved if no overflow', '%d paths%s; side condition: %s stay in 63 bits' % (
            total_paths, dom, ' and '.join(sorted(side)))
    return 'proved', '%d paths%s' % (total_paths, dom)


def saved_why(st, sp0):
    """Why the callee-saved state at a return is not as it was on entry, or None."""
    for i in CALLEE_SAVED:
        entry = const(machine.STACK_LIMIT) if i == 28 else atom(('r', 'x%d' % i))
        if st.x[i] != entry:
            return 'x%d not restored at return: %r' % (i, st.x[i])
    if st.sp != const(sp0):
        return 'sp not restored at return'
    for i in range(8, 16):
        if st.v[i] != atom(('r', 'd%d' % i)):
            return 'd%d not restored at return' % i
    return None


def check_saved(st, sp0):
    why = saved_why(st, sp0)
    if why:
        raise NotProved(why)


def loc_text(k):
    if k[0] in ('x', 'd'):
        return '%s%d' % k
    if k[0] == 'm':
        return '[%s]' % ', '.join(str(x) for x in k[1:])
    return k[0]


def locations(st):
    out = {('x', i): st.x[i] for i in range(31)}
    out.update({('d', i): st.v[i] for i in range(32)})
    out[('sp',)] = st.sp
    for k, v in st.mem.items():
        out[('m',) + k] = v
    return out


def induction(prog, defs, name, pks, rk, alloc, head, cut_states, args, max_paths, sp0, domain):
    """Houdini over the loop head's state; returns the side conditions (empty for exact)."""
    inv = locations(cut_states[0])
    for st in cut_states[1:]:
        other = locations(st)
        inv = {k: v for k, v in inv.items() if other.get(k) == v}
    int_idx = [i for i, k in enumerate(pks) if k == 'int']
    if len(int_idx) != len(pks):
        raise NotProved('a loop with a bool parameter')
    for _round in range(200):
        q = [atom(('v', 'q%d' % i)) for i in range(len(pks))]
        envq = {'a%d' % i: q[i] for i in range(len(pks))}
        drop = set()
        side = set()

        def head_state(inv=inv, envq=envq):
            st = State()
            for i in range(31):
                st.x[i] = atom(('r', 'h_x%d' % i))
            for i in range(32):
                st.v[i] = atom(('r', 'h_d%d' % i))
            for k, v in inv.items():
                val = subst(v, envq)
                if k[0] == 'x':
                    st.x[k[1]] = val
                elif k[0] == 'd':
                    st.v[k[1]] = val
                elif k[0] == 'sp':
                    st.sp = val
                else:
                    st.mem[k[1:]] = val
            if ('sp',) not in inv:
                raise NotProved('sp is not the same at each arrival at the loop head')
            return st

        def judge(kind, st, path, sm, inv=inv, q=q, drop=drop, side=side):
            env = LoopEnv(defs, SymSource(path, domain), name)
            try:
                want = env.call(name, list(q))
            except railsem.OutOfDomain as e:
                domain.add('not on a path where %s' % e)
                return
            except SelfCall as sc:
                if kind != 'cut':
                    raise NotProved('the source calls itself again where the code returns') from None
                envn = {'a%d' % i: sext63(v) for i, v in enumerate(sc.args)}
                have = locations(st)
                for k, v in inv.items():
                    req = subst(v, envn)
                    got = have.get(k)
                    if got == req:
                        continue
                    if got is not None and strip_s(got, M63) == strip_s(req, M63):
                        side.add('%s = %r' % (loc_text(k), from_key(strip_s(got).key)))
                        continue
                    drop.add(k)
                return
            if kind == 'cut':
                raise NotProved('the code loops where the source returns')
            why = same_result(rk, want, st.x[0], st, sm, path, memo=(name, q[0] if len(q) == 1 else None))
            if why:
                raise NotProved('after the loop: %s' % why)
            check_saved(st, sp0)

        explore(prog, alloc, head_state, head, head, max_paths, judge)
        if not drop:
            return side
        inv = {k: v for k, v in inv.items() if k not in drop}
    raise NotProved('the loop invariant did not settle')


# ------------------------------------------------- replay and refutation, concretely

def satisfies(assume, env):
    for c, v in assume.items():
        if holds(c, env) != v:
            return False
    return True


def holds(c, env):
    if isinstance(c, bool):
        return c
    k = c[0]
    if k == 'not':
        return not holds(c[1], env)
    if k == 'and':
        return holds(c[1], env) and holds(c[2], env)
    if k == 'or':
        return holds(c[1], env) or holds(c[2], env)
    if k == 'eq':
        return evaluate(from_key(c[1]), env) == 0
    if k == 'slt':
        return sx(evaluate(from_key(c[1]), env)) < sx(evaluate(from_key(c[2]), env))
    if k == 'ult':
        return evaluate(from_key(c[1]), env) < evaluate(from_key(c[2]), env)
    raise KeyError(c)


def candidates(r, n, k, extra=()):
    edges = [0, 1, -1, 2, -2, 100, -100, (1 << 62) - 1, -(1 << 62), (1 << 61), -(1 << 61), 7, 50] + list(extra)
    for _ in range(k):
        yield [r.choice(edges) if r.random() < 0.4 else r.randint(-60, 60) if r.random() < 0.5
               else r.randint(-(1 << 62), (1 << 62) - 1) for _ in range(n)]


def concrete(prog, defs, kinds, name, pks, ints, bools, max_steps=200000):
    """(source value, machine value, args) for one input, run concretely. The machine value is
    a tv.Bad when the code faults, gives no value of the result's kind, does not return within
    tv.code_budget or does not restore the callee-saved state."""
    import tv
    args, bi, ii = [], 0, 0
    for k in pks:
        if k == 'int':
            args.append(ints[ii])
            ii += 1
        else:
            args.append(bools[bi])
            bi += 1
    want, src_steps = tv.source_value(defs, name, args, max_steps)
    runner = getattr(prog, 'tv_runner', None)
    if runner is None:
        runner = prog.tv_runner = machine.Runner(prog, {prog.func(n) for n in kinds if prog.func(n) is not None})
    got = tv.code_value(runner, name, kinds, args, src_steps, max_steps)
    return want, got, args


def differs(want, got):
    import tv
    return tv.differ(want, got)


def show_got(got):
    import tv
    return str(got) if isinstance(got, tv.Bad) else 'gives %r' % (got,)


def path_constants(assume):
    """The constants of a path's conditions, with their neighbours (and halves, for tagged
    words): where an input meets the path's tests."""
    out = set()
    for c in assume:
        for x in c[1:]:
            if isinstance(x, tuple):
                c0 = sx(from_key(x).d.get((), 0))
                for v in (c0, -c0):
                    out.update((v - 1, v, v + 1, v // 2, v // 2 + 1, (v - 1) // 2))
    return {railsem.wrap63(v) for v in out}


def refute_or_not(prog, defs, kinds, name, pks, bools, bad):
    """A path whose terms differ: look for an input on that path where the concrete runs
    differ too. Found: 'refuted' with the input. Not found: 'not proved' (the terms may
    differ while the functions agree, or the path may be infeasible)."""
    path, why = bad
    r = random.Random(7)
    n = sum(1 for k in pks if k == 'int')
    for ints in candidates(r, n, 3000, path_constants(path.assume) | railsem.literals(defs, name)):
        env = {('v', 'a%d' % i): ints[i] & MASK for i in range(n)}
        try:
            if not satisfies(path.assume, env):
                continue
        except KeyError:
            break
        try:
            want, got, args = concrete(prog, defs, kinds, name, pks, ints, bools)
        except (railsem.Unsupported, railsem.OutOfFuel, railsem.OutOfDomain):  # the source has no value
            continue
        if differs(want, got):
            return 'refuted', '%s %s: the source gives %r, the code %s (%s)' % (
                name, ' '.join(str(a) for a in args), want, show_got(got), why)
    return 'not proved', 'terms differ on a path, no input found that shows it: %s' % why


def replay_paths(prog, defs, kinds, name, pks, bools, k, exact):
    """Concrete runs at random inputs. After an exact proof they must agree (a guard on this
    file, not on the code); after a proof under a side condition a difference is a real one,
    returned as the witness."""
    r = random.Random(11)
    n = sum(1 for p in pks if p == 'int')
    done = 0
    if not exact:
        k *= 16  # a side condition leaves room for a real difference: look harder
    for ints in candidates(r, n, k * 4, railsem.literals(defs, name)):
        try:
            want, got, args = concrete(prog, defs, kinds, name, pks, ints, bools)
        except (railsem.Unsupported, railsem.OutOfFuel, railsem.OutOfDomain):  # the source has no value
            continue
        if differs(want, got):
            if not exact:
                return '%s %s: the source gives %r, the code %s' % (name, ' '.join(str(a) for a in args), want, show_got(got))
            # the terms said these agree on every path: this file is wrong (or the replay is).
            # A fault of the checker fails closed (tv.py counts it as a failure).
            raise Internal('proved, but %s %s gives %r from the source and the code %s' % (
                name, args, want, show_got(got)))
        done += 1
        if done >= k:
            break
    return None
