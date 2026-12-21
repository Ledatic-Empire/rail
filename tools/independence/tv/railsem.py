# ruff: noqa: UP031
"""What a Rail function means, read from the documents and never from the compiler.

A lexer, a parser and an evaluator for a subset of Rail, written from
docs/language-reference.md (program structure, layout, values, functions, let, operators,
if, match, tagged representation), grammar/rail.ebnf (precedence), docs/NUMERICS.md
(sentences 1 to 3: 63-bit integers that wrap modulo 2^63, `/` truncating toward zero, `%`
with the dividend's sign, `a / 0 == 0`, `a % 0 == a`) and docs/builtins.md (`not`,
`bit_and`, `bit_or`, `bit_xor`, `shl`, `shr`). Nothing here imports or reads the compiler.

The evaluator is written once over a domain (`Concrete` here; `symb.SymSource` gives the same
evaluation over symbolic terms), so the sampled and the symbolic check read one semantics.

A construct outside the subset raises Unsupported: a function that needs one is not covered,
never guessed. The subset: int, bool and tuple values; literals, names, application of a
top-level function or a builtin above, `+ - * / %`, the comparisons, `&& || not`, `if`,
`let` (a name, `_` or a tuple of names), `match` on ints, bools, names and `_` with guards,
tuples. Strings, lists, floats, lambdas, constructors, foreign calls: Unsupported.
"""
import sys

sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))

M63 = 1 << 63
HALF = 1 << 62


class Unsupported(Exception):
    pass


class ParseError(Exception):
    pass


class OutOfFuel(Exception):
    pass


class OutOfDomain(Exception):
    """An input the documents give no meaning to (a shift count outside 0..63): the sample
    is skipped, the function stays covered."""


def wrap63(v):
    """NUMERICS.md 1: an int is a 63-bit two's complement value; + - * wrap modulo 2^63."""
    v %= M63
    return v - M63 if v >= HALF else v


# ------------------------------------------------------------------------------- lexer

OPS = ('<=.', '>=.', '|>', '||', '&&', '==', '!=', '<=', '>=', '->', '+.', '-.', '*.', '/.',
       '<.', '>.', '<', '>', '+', '-', '*', '/', '%', '\\', '(', ')', '[', ']', ',', '=', '|',
       ':', '.')
KEYWORDS = {'let', 'in', 'if', 'then', 'else', 'match', 'type', 'import', 'module', 'export',
            'effect', 'perform', 'handle', 'with', 'resume', 'foreign', 'link'}


class Tok:
    __slots__ = ('col', 'kind', 'line', 'nl', 'val')

    def __init__(self, kind, val, line, col, nl):
        self.kind, self.val, self.line, self.col, self.nl = kind, val, line, col, nl

    def __repr__(self):
        return '%s:%r@%d:%d' % (self.kind, self.val, self.line, self.col)


def lex(src):
    """Tokens with line, column (1-based) and whether a newline came before. Comments are
    `--` to the end of the line. An unknown character becomes an 'err' token, which makes
    only the declaration that holds it unparsable."""
    toks = []
    i, line, col, nl = 0, 1, 1, True
    n = len(src)
    while i < n:
        c = src[i]
        if c == '\n':
            i, line, col, nl = i + 1, line + 1, 1, True
            continue
        if c in ' \t\r':
            i, col = i + 1, col + 1
            continue
        if src.startswith('--', i):
            while i < n and src[i] != '\n':
                i += 1
            continue
        start, scol = i, col
        if c.isdigit():
            j = i
            while j < n and src[j].isdigit():
                j += 1
            if j + 1 < n and src[j] == '.' and src[j + 1].isdigit():
                j += 1
                while j < n and src[j].isdigit():
                    j += 1
                if j < n and src[j] in 'eE':
                    k = j + 1
                    if k < n and src[k] in '+-':
                        k += 1
                    if k < n and src[k].isdigit():
                        j = k
                        while j < n and src[j].isdigit():
                            j += 1
                toks.append(Tok('float', src[i:j], line, scol, nl))
            else:
                toks.append(Tok('int', int(src[i:j]), line, scol, nl))
        elif c.isalpha() or c == '_':
            j = i
            while j < n and (src[j].isalnum() or src[j] == '_'):
                j += 1
            w = src[i:j]
            toks.append(Tok('kw' if w in KEYWORDS else 'id', w, line, scol, nl))
        elif c == '"':
            j = i + 1
            while j < n and src[j] != '"':
                if src[j] == '\\':
                    j += 1
                if j < n and src[j] == '\n':
                    line += 1
                j += 1
            toks.append(Tok('str', src[i + 1:j], line, scol, nl))
            j += 1
        elif c == '#':
            j = i
            while j < n and src[j] != '\n':
                j += 1
            toks.append(Tok('err', src[i:j], line, scol, nl))
        else:
            for op in OPS:
                if src.startswith(op, i):
                    toks.append(Tok('op', op, line, scol, nl))
                    j = i + len(op)
                    break
            else:
                toks.append(Tok('err', c, line, scol, nl))
                j = i + 1
        col += j - start
        i = j
        nl = False
    return toks


# ------------------------------------------------------------------------------ parser

class Def:
    __slots__ = ('body', 'error', 'file', 'line', 'name', 'params')

    def __init__(self, name, params, body, file, line, error=None):
        self.name, self.params, self.body, self.file, self.line, self.error = name, params, body, file, line, error


def split_decls(toks):
    """A declaration starts at a token in column 1 (Program Structure: top-level definitions)."""
    out, cur = [], []
    for t in toks:
        if t.col == 1 and t.nl and cur:
            out.append(cur)
            cur = []
        cur.append(t)
    if cur:
        out.append(cur)
    return out


ATOM_START = ('int', 'float', 'str', 'id')


class Parser:
    def __init__(self, toks):
        self.t = toks
        self.i = 0
        self.line_head = {}  # line -> column of its first token
        for t in toks:
            self.line_head.setdefault(t.line, t.col)

    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else None

    def at(self, kind, val=None):
        t = self.peek()
        return t is not None and t.kind == kind and (val is None or t.val == val)

    def take(self, kind=None, val=None):
        t = self.peek()
        if t is None or (kind and t.kind != kind) or (val is not None and t.val != val):
            raise ParseError('expected %s %s at %r' % (kind, val, t))
        self.i += 1
        return t

    def expr(self):
        t = self.peek()
        if t is None:
            raise ParseError('expression expected at end')
        if t.kind == 'kw' and t.val == 'let':
            return self.let()
        if t.kind == 'kw' and t.val == 'if':
            self.take()
            c = self.expr()
            self.take('kw', 'then')
            a = self.expr()
            self.take('kw', 'else')
            b = self.expr()
            return ('if', c, a, b)
        if t.kind == 'kw' and t.val == 'match':
            return self.match()
        return self.pipe()

    def let(self):
        self.take('kw', 'let')
        if self.at('op', '('):
            self.take()
            names = [self.take('id').val]
            while self.at('op', ','):
                self.take()
                names.append(self.take('id').val)
            self.take('op', ')')
            pat = ('ptuple', names)
        else:
            pat = ('pvar', self.take('id').val)
        self.take('op', '=')
        val = self.expr()
        if self.at('kw', 'in'):
            self.take()  # `in` is reserved (grammar/rail.ebnf) and the compiler reads it here
        body = self.expr()
        return ('let', pat, val, body)

    def match(self):
        self.take('kw', 'match')
        scrut = self.expr()
        arms = []
        arm_col = None
        while self.at('op', '|'):
            t = self.peek()
            if arm_col is not None and t.col < arm_col:
                break  # layout rule 3: an arm left of these arms closes this match
            if arm_col is None:
                arm_col = t.col
            self.take()
            pat = self.pattern()
            guard = None
            if self.at('kw', 'if'):
                self.take()
                guard = self.expr()
            self.take('op', '->')
            arms.append((pat, guard, self.expr()))
        if not arms:
            raise ParseError('match with no arms')
        return ('match', scrut, arms)

    def pattern(self):
        t = self.take()
        if t.kind == 'int':
            return ('pint', t.val)
        if t.kind == 'op' and t.val == '-' and self.at('int'):
            return ('pint', -self.take().val)
        if t.kind == 'id':
            if t.val == '_':
                return ('pwild',)
            if t.val in ('true', 'false'):
                return ('pbool', t.val == 'true')
            if t.val[0].isupper():
                args = []
                while self.at('id') and not self.peek().val[0].isupper():
                    args.append(self.take().val)
                return ('pctor', t.val, args)
            return ('pvar', t.val)
        if t.kind == 'str':
            return ('pstr', t.val)
        if t.kind == 'op' and t.val in ('(', '['):
            depth = 1
            while depth:
                u = self.take()
                if u.kind == 'op' and u.val in ('(', '['):
                    depth += 1
                elif u.kind == 'op' and u.val in (')', ']'):
                    depth -= 1
            return ('pother',)
        raise ParseError('pattern at %r' % t)

    def binary(self, ops, sub):
        a = sub()
        while self.peek() is not None and self.peek().kind == 'op' and self.peek().val in ops:
            op = self.take().val
            a = ('bin', op, a, sub())
        return a

    def pipe(self):
        a = self.binary(('||',), self.and_)
        while self.at('op', '|>'):
            self.take()
            f = self.binary(('||',), self.and_)
            a = ('pipe', a, f)
        return a

    def and_(self):
        return self.binary(('&&',), self.cmp)

    def cmp(self):
        a = self.add()
        t = self.peek()
        if t is not None and t.kind == 'op' and t.val in ('==', '!=', '<', '>', '<=', '>=', '<.', '>.', '<=.', '>=.'):
            self.take()
            a = ('bin', t.val, a, self.add())
        return a

    def add(self):
        return self.binary(('+', '-', '+.', '-.'), self.mul)

    def mul(self):
        return self.binary(('*', '/', '%', '*.', '/.'), self.app)

    def starts_atom(self, t):
        if t is None:
            return False
        if t.kind in ATOM_START:
            return True
        return t.kind == 'op' and t.val in ('(', '[', '\\')

    def app(self):
        head_tok = self.peek()
        f = self.atom()
        args = []
        first_col = self.line_head.get(head_tok.line, 1)
        while self.starts_atom(self.peek()):
            t = self.peek()
            # layout rule 1: an application stops at a newline; rule 2: a line opening
            # with ( or [ right of the logical line's first token continues it
            if t.nl and not (t.kind == 'op' and t.val in ('(', '[') and t.col > first_col):
                break
            args.append(self.atom())
        return ('app', f, args) if args else f

    def atom(self):
        t = self.take()
        if t.kind == 'int':
            return ('int', t.val)
        if t.kind == 'float':
            return ('float', t.val)
        if t.kind == 'str':
            return ('str', t.val)
        if t.kind == 'id':
            if t.val in ('true', 'false'):
                return ('bool', t.val == 'true')
            if t.val == 'null':
                return ('null',)
            if self.at('op', '.') and not self.peek().nl and self.peek(1) is not None and self.peek(1).kind == 'id':
                self.take()
                return ('var', t.val + '.' + self.take().val)  # a qualified name
            return ('var', t.val)
        if t.kind == 'op' and t.val == '-':
            u = self.peek()
            if u is not None and u.kind == 'int' and not u.nl:
                self.take()
                return ('int', -u.val)
            if u is not None and u.kind == 'float' and not u.nl:
                self.take()
                return ('float', '-' + u.val)
            raise ParseError('unary minus at %r' % t)
        if t.kind == 'op' and t.val == '(':
            if self.at('op', ')'):
                self.take()
                return ('unit',)
            e = self.expr()
            if self.at('op', ','):
                items = [e]
                while self.at('op', ','):
                    self.take()
                    items.append(self.expr())
                self.take('op', ')')
                return ('tuple', items)
            self.take('op', ')')
            return e
        if t.kind == 'op' and t.val == '[':
            items = []
            if not self.at('op', ']'):
                items.append(self.expr())
                while self.at('op', ','):
                    self.take()
                    items.append(self.expr())
            self.take('op', ']')
            return ('list', items)
        if t.kind == 'op' and t.val == '\\':
            ps = []
            while self.at('id'):
                ps.append(self.take().val)
            self.take('op', '->')
            return ('lam', ps, self.expr())
        raise ParseError('atom at %r' % t)


def parse_program(src, file='<src>'):
    """{name: Def} for every function definition. A definition that does not parse is kept
    with .error set (it is counted, not covered). Names defined twice are marked ambiguous."""
    defs = {}
    dup = set()
    for decl in split_decls(lex(src)):
        h = decl[0]
        if h.kind == 'kw' or h.kind != 'id':
            continue
        name = h.val
        j = 1
        params = []
        while j < len(decl) and decl[j].kind == 'id':
            params.append(decl[j].val)
            j += 1
        if j >= len(decl) or not (decl[j].kind == 'op' and decl[j].val == '='):
            continue  # not a definition (an annotation, a stray line)
        p = Parser(decl[j + 1:])
        d = Def(name, params, None, file, h.line)
        try:
            if any(t.kind == 'err' for t in decl):
                raise ParseError('a token outside the lexer: %s' % next(t.val for t in decl if t.kind == 'err'))
            d.body = p.expr()
            if p.peek() is not None:
                raise ParseError('tokens after the body at %r' % p.peek())
        except (ParseError, IndexError, RecursionError) as e:
            d.error = str(e)
        if name in defs:
            dup.add(name)
        defs[name] = d
    for n in dup:
        defs[n].error = 'defined twice'
    return defs


# --------------------------------------------------------------------------- evaluator

BUILTINS = {'not': 1, 'bit_and': 2, 'bit_or': 2, 'bit_xor': 2, 'shl': 2, 'shr': 2}


class Concrete:
    """Ints are Python ints in the 63-bit range, bools are Python bools, tuples are tuples."""

    def int_lit(self, v):
        return wrap63(v)

    def is_int(self, v):
        return type(v) is int

    def is_bool(self, v):
        return type(v) is bool

    def arith(self, op, a, b):
        if type(a) is not int or type(b) is not int:
            raise Unsupported('%s on %s and %s' % (op, type(a).__name__, type(b).__name__))
        if op == '+':
            return wrap63(a + b)
        if op == '-':
            return wrap63(a - b)
        if op == '*':
            return wrap63(a * b)
        if op == '/':  # NUMERICS.md 3: truncates toward zero; a / 0 == 0
            if b == 0:
                return 0
            q = abs(a) // abs(b)
            return wrap63(-q if (a < 0) != (b < 0) else q)
        if op == '%':  # the dividend's sign, a == (a / b) * b + a % b; a % 0 == a
            if b == 0:
                return a
            q = abs(a) // abs(b)
            q = -q if (a < 0) != (b < 0) else q
            return wrap63(a - q * b)
        raise Unsupported(op)

    def compare(self, op, a, b):
        if type(a) is not type(b) or type(a) not in (int, bool):
            raise Unsupported('%s on %s and %s' % (op, type(a).__name__, type(b).__name__))
        if op == '==':
            return a == b
        if op == '!=':
            return a != b
        if type(a) is bool:
            raise Unsupported('order on bools')
        return {'<': a < b, '>': a > b, '<=': a <= b, '>=': a >= b}[op]

    def truth(self, v):
        if type(v) is not bool:
            raise Unsupported('a condition that is not a bool')
        return v

    def bool_not(self, v):
        return not self.truth(v)

    def bits(self, name, a, b):
        if type(a) is not int or type(b) is not int:
            raise Unsupported(name)
        ua = a % (1 << 64)  # the value on the 64-bit machine word (builtins.md, Bits and bytes)
        if name == 'bit_and':
            return wrap63(a & b)
        if name == 'bit_or':
            return wrap63(a | b)
        if name == 'bit_xor':
            return wrap63(a ^ b)
        if not 0 <= b <= 63:
            raise OutOfDomain('a shift count outside 0..63 (the documents do not say)')
        if name == 'shl':
            return wrap63(ua << b)
        return wrap63(ua >> b)


class Env:
    """The functions of a program and the evaluation of their bodies."""

    def __init__(self, defs, dom=None, fuel=200000, max_depth=1500):
        self.defs = defs
        self.dom = dom or Concrete()
        self.fuel = fuel
        self.max_depth = max_depth
        self.depth = 0

    def on_call(self, name, vals):
        """A hook: called before each call to a program function (symb.py stops at one)."""

    def call(self, name, args):
        d = self.defs.get(name)
        if d is None:
            raise Unsupported('%s is not a function of this program' % name)
        if d.error:
            raise Unsupported('%s: %s' % (name, d.error))
        if len(args) != len(d.params):
            raise Unsupported('%s takes %d arguments, given %d' % (name, len(d.params), len(args)))
        return self.eval(d.body, dict(zip(d.params, args)))

    def eval(self, e, env):
        """Tail positions (if branches, let bodies, match arms, a call in tail position) loop
        here instead of recursing, so a tail-recursive Rail loop costs no Python stack."""
        self.depth += 1
        if self.depth > self.max_depth:
            self.depth -= 1
            raise OutOfFuel('depth')
        try:
            return self.eval_loop(e, env)
        finally:
            self.depth -= 1

    def eval_loop(self, e, env):
        dom = self.dom
        while True:
            self.fuel -= 1
            if self.fuel < 0:
                raise OutOfFuel('steps')
            k = e[0]
            if k == 'int':
                return dom.int_lit(e[1])
            if k == 'bool':
                return dom.bool_lit(e[1]) if hasattr(dom, 'bool_lit') else e[1]
            if k == 'var':
                n = e[1]
                if n in env:
                    return env[n]
                d = self.defs.get(n)
                if d is not None and not d.params:
                    if d.error:
                        raise Unsupported('%s: %s' % (n, d.error))
                    e, env = d.body, {}
                    continue
                raise Unsupported('name %s' % n)
            if k == 'if':
                e = e[2] if dom.truth(self.eval(e[1], env)) else e[3]
                continue
            if k == 'let':
                _, pat, ve, body = e
                v = self.eval(ve, env)
                env = dict(env)
                if pat[0] == 'pvar':
                    if pat[1] != '_':
                        env[pat[1]] = v
                else:
                    if not isinstance(v, tuple) or len(v) != len(pat[1]):
                        raise Unsupported('a tuple pattern on something else')
                    for nm, x in zip(pat[1], v):
                        if nm != '_':
                            env[nm] = x
                e = body
                continue
            if k == 'match':
                _, se, arms = e
                s = self.eval(se, env)
                for pat, guard, body in arms:
                    env2 = self.bind(pat, s, env)
                    if env2 is None:
                        continue
                    if guard is not None and not dom.truth(self.eval(guard, env2)):
                        continue
                    e, env = body, env2
                    break
                else:
                    raise Unsupported('no arm matches (the no-match trap)')
                continue
            if k == 'tuple':
                return tuple(self.eval(x, env) for x in e[1])
            if k == 'bin':
                return self.binop(e, env)
            if k == 'pipe':
                e = ('app', e[2], [e[1]])
                continue
            if k == 'app':
                f, args = e[1], e[2]
                if f[0] != 'var' or f[1] in env:
                    raise Unsupported('a call through a value')
                n = f[1]
                if n in BUILTINS:
                    if len(args) != BUILTINS[n]:
                        raise Unsupported('%s arity' % n)
                    vals = [self.eval(a, env) for a in args]
                    if n == 'not':
                        return dom.bool_not(vals[0])
                    return dom.bits(n, vals[0], vals[1])
                d = self.defs.get(n)
                if d is None or d.error or len(d.params) != len(args):
                    raise Unsupported('call to %s' % n)
                vals = [self.eval(a, env) for a in args]
                self.on_call(n, vals)
                # a call in tail position: the callee's body replaces this one
                e, env = d.body, dict(zip(d.params, vals))
                continue
            raise Unsupported('expression %s' % k)

    def bind(self, pat, s, env):
        dom = self.dom
        k = pat[0]
        if k == 'pwild':
            return env
        if k == 'pvar':
            env2 = dict(env)
            env2[pat[1]] = s
            return env2
        if k == 'pint':
            if not dom.is_int(s):
                raise Unsupported('an int pattern on something else')
            return env if dom.truth(dom.compare('==', s, dom.int_lit(pat[1]))) else None
        if k == 'pbool':
            if not dom.is_bool(s):
                raise Unsupported('a bool pattern on something else')
            b = dom.truth(s)
            return env if b == pat[1] else None
        raise Unsupported('pattern %s' % k)

    def binop(self, e, env):
        _, op, a, b = e
        dom = self.dom
        if op == '&&':
            return self.eval(b, env) if dom.truth(self.eval(a, env)) else dom.bool_lit(False) if hasattr(dom, 'bool_lit') else False
        if op == '||':
            return (dom.bool_lit(True) if hasattr(dom, 'bool_lit') else True) if dom.truth(self.eval(a, env)) else self.eval(b, env)
        va = self.eval(a, env)
        vb = self.eval(b, env)
        if op in ('+', '-', '*', '/', '%'):
            return dom.arith(op, va, vb)
        if op in ('==', '!=', '<', '>', '<=', '>='):
            return dom.compare(op, va, vb)
        raise Unsupported('operator %s' % op)


# ------------------------------------------------------------------------- the kinds

def kinds(defs):
    """{name: ([param kinds], result kind)} for the functions whose parameters and result are
    each 'int' or 'bool' (or a result that is a tuple of those, kind ('tuple', [...])), as far
    as their bodies say; a function that uses anything else is left out. A parameter that the
    body never constrains is an int (a tagged word either way). This only chooses how inputs are
    encoded; a wrong choice shows as a disagreement, never as agreement."""
    out = {}
    for name, d in defs.items():
        if d.error or d.body is None:
            continue
        try:
            pk = {p: None for p in d.params}
            if not ok_expr(d.body, defs, set(d.params), pk, set()):
                continue
            if any(pk[p] not in (None, 'int', 'bool') for p in d.params):
                continue
            res = result_kind(d.body, defs, pk, set())
            out[name] = ([pk[p] or 'int' for p in d.params], res)
        except Unsupported:
            continue
    return callsite_filter(defs, out)


def literals(defs, name, seen=None):
    """The int literals of a function and of the functions it calls, each with its
    neighbours: the values where a test in the code is most likely to sit."""
    seen = set() if seen is None else seen
    if name in seen or name not in defs or defs[name].body is None:
        return set()
    seen.add(name)
    out = set()

    def walk(e):
        if isinstance(e, tuple) and e:
            if e[0] in ('int', 'pint') and isinstance(e[1], int):
                out.update((e[1] - 1, e[1], e[1] + 1))
            if e[0] == 'app' and e[1][0] == 'var':
                out.update(literals(defs, e[1][1], seen))
            for x in e[1:]:
                walk(x)
        elif isinstance(e, list):
            for x in e:
                walk(x)
    walk(defs[name].body)
    return {wrap63(v) for v in out}


def callsite_filter(defs, ks):
    """Keep only the functions every use of which passes int or bool arguments. Rail's types
    come from the whole program (a function called with a float is compiled for floats), so a
    function is in the subset only when each of its call sites, anywhere in the program, gives
    each parameter a value this file can show is an int or a bool, and it is never used as a
    value (passed to map, stored)."""
    cand = set(ks)
    while True:
        drop = set()
        for fname, d in defs.items():
            if d.error or d.body is None:
                continue
            env = {p: fname in cand for p in d.params}
            walk_uses(d.body, env, cand, drop, defs)
        if not drop & cand:
            return {n: ks[n] for n in cand}
        cand -= drop


def intish(e, env, cand, defs):
    k = e[0]
    if k in ('int', 'bool'):
        return True
    if k == 'var':
        if e[1] in env:
            return env[e[1]]
        return e[1] in cand and not defs[e[1]].params
    if k == 'bin':
        if e[1] in ('==', '!=', '<', '>', '<=', '>=', '&&', '||'):
            return e[1] in ('&&', '||') or (intish(e[2], env, cand, defs) and intish(e[3], env, cand, defs))
        return e[1] in ('+', '-', '*', '/', '%') and intish(e[2], env, cand, defs) and intish(e[3], env, cand, defs)
    if k == 'app':
        f = e[1]
        if f[0] != 'var' or f[1] in env:
            return False
        if f[1] in ('not',):
            return True
        if f[1] in BUILTINS:
            return all(intish(a, env, cand, defs) for a in e[2])
        return f[1] in cand
    if k == 'if':
        return intish(e[2], env, cand, defs) and intish(e[3], env, cand, defs)
    if k == 'let':
        _, pat, v, body = e
        env2 = dict(env)
        names = [pat[1]] if pat[0] == 'pvar' else pat[1]
        for nm in names:
            env2[nm] = pat[0] == 'pvar' and intish(v, env, cand, defs)
        return intish(body, env2, cand, defs)
    if k == 'match':
        return all(intish(b, dict(env, **({pat[1]: False} if pat[0] == 'pvar' else {})), cand, defs)
                   for pat, _g, b in e[2])
    return False


def walk_uses(e, env, cand, drop, defs):
    """Every use of a candidate in e: a call whose arguments are not all intish, or a use as a
    value, drops it."""
    if not isinstance(e, tuple) or not e:
        return
    k = e[0]
    if k == 'var':
        if e[1] not in env and e[1] in defs and defs[e[1]].params:
            drop.add(e[1])  # a function used as a value
        return
    if k == 'app':
        f, args = e[1], e[2]
        if f[0] == 'var' and f[1] not in env:
            if f[1] in cand and not all(intish(a, env, cand, defs) for a in args):
                drop.add(f[1])
        else:
            walk_uses(f, env, cand, drop, defs)
        for a in args:
            walk_uses(a, env, cand, drop, defs)
        return
    if k == 'pipe':
        walk_uses(('app', e[2], [e[1]]), env, cand, drop, defs)
        return
    if k == 'let':
        _, pat, v, body = e
        walk_uses(v, env, cand, drop, defs)
        env2 = dict(env)
        names = [pat[1]] if pat[0] == 'pvar' else pat[1]
        for nm in names:
            env2[nm] = pat[0] == 'pvar' and intish(v, env, cand, defs)
        walk_uses(body, env2, cand, drop, defs)
        return
    if k == 'match':
        walk_uses(e[1], env, cand, drop, defs)
        for pat, g, b in e[2]:
            env2 = dict(env)
            if pat[0] == 'pvar':
                env2[pat[1]] = False
            elif pat[0] == 'pctor':
                for nm in pat[2]:
                    env2[nm] = False
            if g is not None:
                walk_uses(g, env2, cand, drop, defs)
            walk_uses(b, env2, cand, drop, defs)
        return
    if k == 'lam':
        env2 = dict(env)
        for nm in e[1]:
            env2[nm] = False
        walk_uses(e[2], env2, cand, drop, defs)
        return
    for x in e[1:]:
        if isinstance(x, list):
            for y in x:
                walk_uses(y, env, cand, drop, defs)
        elif isinstance(x, tuple):
            walk_uses(x, env, cand, drop, defs)


def note(pk, v, kind):
    if v in pk:
        if pk[v] not in (None, kind):
            raise Unsupported('param %s used as %s and %s' % (v, pk[v], kind))
        pk[v] = kind


def ok_expr(e, defs, scope, pk, seen):
    """True when every construct in e is in the subset (callees checked too)."""
    k = e[0]
    if k in ('int', 'bool'):
        return True
    if k == 'var':
        if e[1] in scope:
            return True
        d = defs.get(e[1])
        return d is not None and not d.params and not d.error and fn_ok(e[1], defs, seen)
    if k == 'if':
        if e[1][0] == 'var':
            note(pk, e[1][1], 'bool')
        return all(ok_expr(x, defs, scope, pk, seen) for x in e[1:])
    if k == 'let':
        _, pat, v, body = e
        names = [pat[1]] if pat[0] == 'pvar' else pat[1]
        if pat[0] == 'ptuple' and v[0] == 'var':
            note(pk, v[1], 'tuple')
        return ok_expr(v, defs, scope, pk, seen) and ok_expr(body, defs, scope | set(names), pk, seen)
    if k == 'match':
        _, s, arms = e
        if not ok_expr(s, defs, scope, pk, seen):
            return False
        for pat, g, b in arms:
            if pat[0] not in ('pwild', 'pvar', 'pint', 'pbool'):
                return False
            if s[0] == 'var' and pat[0] in ('pint', 'pbool'):
                note(pk, s[1], 'int' if pat[0] == 'pint' else 'bool')
            sc = scope | ({pat[1]} if pat[0] == 'pvar' else set())
            if g is not None and not ok_expr(g, defs, sc, pk, seen):
                return False
            if not ok_expr(b, defs, sc, pk, seen):
                return False
        return True
    if k == 'tuple':
        return all(ok_expr(x, defs, scope, pk, seen) for x in e[1])
    if k == 'bin':
        _, op, a, b = e
        if op not in ('+', '-', '*', '/', '%', '==', '!=', '<', '>', '<=', '>=', '&&', '||'):
            return False
        want = 'int' if op in ('+', '-', '*', '/', '%', '<', '>', '<=', '>=') else 'bool' if op in ('&&', '||') else None
        for x in (a, b):
            if want and x[0] == 'var':
                note(pk, x[1], want)
        if op in ('==', '!='):
            for x, y in ((a, b), (b, a)):
                if x[0] == 'var' and y[0] in ('int', 'bool'):
                    note(pk, x[1], y[0])
        return ok_expr(a, defs, scope, pk, seen) and ok_expr(b, defs, scope, pk, seen)
    if k == 'app':
        f, args = e[1], e[2]
        if f[0] != 'var' or f[1] in scope:
            return False
        if f[1] in BUILTINS:
            if len(args) != BUILTINS[f[1]]:
                return False
            for x in args:
                if x[0] == 'var':
                    note(pk, x[1], 'bool' if f[1] == 'not' else 'int')
            return all(ok_expr(x, defs, scope, pk, seen) for x in args)
        d = defs.get(f[1])
        if d is None or d.error or len(d.params) != len(args) or not fn_ok(f[1], defs, seen):
            return False
        return all(ok_expr(x, defs, scope, pk, seen) for x in args)
    return False


def fn_ok(name, defs, seen):
    if name in seen:
        return True
    seen.add(name)
    d = defs[name]
    return ok_expr(d.body, defs, set(d.params), {}, seen)


def result_kind(e, defs, pk, seen):
    k = e[0]
    if k == 'int':
        return 'int'
    if k == 'bool':
        return 'bool'
    if k == 'var':
        if e[1] in pk:
            return pk[e[1]] or 'int'
        return fn_result(e[1], defs, seen)
    if k == 'if':
        return both(result_kind(e[2], defs, pk, seen), result_kind(e[3], defs, pk, seen))
    if k == 'let':
        _, pat, v, body = e
        names = [pat[1]] if pat[0] == 'pvar' else pat[1]
        pk2 = dict(pk)
        vk = result_kind(v, defs, pk, seen)
        if pat[0] == 'pvar':
            pk2[pat[1]] = vk if vk in ('int', 'bool') else 'other'
        else:
            for i, nm in enumerate(names):
                pk2[nm] = vk[1][i] if isinstance(vk, tuple) and len(vk[1]) == len(names) else 'other'
        return result_kind(body, defs, pk2, seen)
    if k == 'match':
        r = None
        for pat, _g, b in e[2]:
            pk2 = dict(pk)
            if pat[0] == 'pvar':
                pk2[pat[1]] = 'int' if e[1][0] != 'var' else pk.get(e[1][1]) or 'int'
            r = both(r, result_kind(b, defs, pk2, seen))
        return r
    if k == 'tuple':
        return ('tuple', tuple(result_kind(x, defs, pk, seen) for x in e[1]))
    if k == 'bin':
        return 'int' if e[1] in ('+', '-', '*', '/', '%') else 'bool'
    if k == 'app':
        n = e[1][1]
        if n == 'not':
            return 'bool'
        if n in BUILTINS:
            return 'int'
        return fn_result(n, defs, seen)
    raise Unsupported('result of %s' % k)


def fn_result(name, defs, seen):
    if name in seen:
        return None  # recursion: the other branch decides
    d = defs[name]
    pk = {p: None for p in d.params}
    return result_kind(d.body, defs, pk, seen | {name})


def both(a, b):
    if a is None:
        return b
    if b is None or a == b:
        return a
    raise Unsupported('branches of kinds %s and %s' % (a, b))


if __name__ == '__main__':
    with open(sys.argv[1], encoding='latin-1') as fh:
        src = fh.read()
    ds = parse_program(src, sys.argv[1])
    ks = kinds(ds)
    for n, d in ds.items():
        print('%-24s %s' % (n, d.error or ks.get(n, 'outside the subset')))
