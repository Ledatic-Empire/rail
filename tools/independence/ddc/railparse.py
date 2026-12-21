"""railparse.py: a lexer and parser for Rail, written from docs/language-reference.md,
grammar/rail.ebnf and black-box runs of rail_native on small programs. It shares no code with
tools/compile.rail (which is the program this tool exists to run, not a source to copy).

Layout, as docs/language-reference.md "Layout and formatting" states it:
  1. inside (...) and [...] a newline is ignored; outside, a function application stops at one;
  2. a line that opens with ( or [ continues the line before it when it starts to the right of
     that logical line's first token;
  3. a line that opens with | belongs to the innermost open match whose arms are not to its right.
"""

KEYWORDS = {"let", "in", "if", "then", "else", "match", "type", "import", "foreign", "link",
            "true", "false", "null", "as"}

# longest first
OPS = ["<=.", ">=.", "==.", "!=.", "|>", "->", "==", "!=", "<=", ">=", "&&", "||",
       "+.", "-.", "*.", "/.", "<.", ">.",
       "+", "-", "*", "/", "%", "<", ">", "=", "|", "\\", ",", "(", ")", "[", "]", ":", "."]


class Tok:
    __slots__ = ("kind", "val", "line", "col", "nl", "file")

    def __init__(self, kind, val, line, col, file):
        self.kind, self.val, self.line, self.col, self.file = kind, val, line, col, file
        self.nl = False

    def __repr__(self):
        return "%s:%r@%d:%d%s" % (self.kind, self.val, self.line, self.col, "^" if self.nl else "")


class ParseError(Exception):
    pass


ESC = {"n": 10, "t": 9, "\\": 92, '"': 34, "{": 123, "}": 125, "r": 13, "0": 0}


def lex(src, file="?"):
    """src: bytes. Returns a token list. Each token's .nl is True when it is the first token of
    a physical line and sits outside every bracket."""
    toks = []
    i, n = 0, len(src)
    line, lstart = 1, 0
    depth = 0
    line_has_tok = False
    while i < n:
        c = src[i]
        if c == 10:
            line += 1
            i += 1
            lstart = i
            line_has_tok = False
            continue
        if c in (32, 9, 13):
            i += 1
            continue
        col = i - lstart
        if c == 45 and i + 1 < n and src[i + 1] == 45:  # -- comment
            while i < n and src[i] != 10:
                i += 1
            continue
        start_line = line
        if c == 34:  # string
            j = i + 1
            out = bytearray()
            while True:
                if j >= n:
                    raise ParseError("%s:%d:%d: unterminated string" % (file, line, col + 1))
                d = src[j]
                if d == 34:
                    j += 1
                    break
                if d == 92:
                    e = chr(src[j + 1])
                    if e in ESC:
                        out.append(ESC[e])
                    else:
                        # an unknown escape keeps the backslash and the byte
                        out.append(92)
                        out.append(src[j + 1])
                    j += 2
                    continue
                if d == 10:
                    line += 1
                    lstart = j + 1
                out.append(d)
                j += 1
            t = Tok("str", bytes(out), start_line, col, file)
            i = j
        elif 48 <= c <= 57:
            j = i
            while j < n and 48 <= src[j] <= 57:
                j += 1
            isf = False
            if j + 1 < n and src[j] == 46 and 48 <= src[j + 1] <= 57:
                isf = True
                j += 1
                while j < n and 48 <= src[j] <= 57:
                    j += 1
            if j < n and src[j] in (101, 69):  # an exponent, with or without a fraction
                k = j + 1
                if k < n and src[k] in (43, 45):
                    k += 1
                if k < n and 48 <= src[k] <= 57:
                    isf = True
                    j = k
                    while j < n and 48 <= src[j] <= 57:
                        j += 1
            text = src[i:j].decode()
            t = Tok("float" if isf else "int", text, line, col, file)
            i = j
        elif c == 95 or 65 <= c <= 90 or 97 <= c <= 122:
            j = i
            while j < n and (src[j] == 95 or 65 <= src[j] <= 90 or 97 <= src[j] <= 122 or 48 <= src[j] <= 57):
                j += 1
            w = src[i:j].decode()
            if w in KEYWORDS:
                kind = "kw"
            elif 65 <= c <= 90:
                kind = "cid"
            else:
                kind = "id"
            t = Tok(kind, w, line, col, file)
            i = j
        else:
            for op in OPS:
                ob = op.encode()
                if src.startswith(ob, i):
                    t = Tok("op", op, line, col, file)
                    i += len(ob)
                    break
            else:
                raise ParseError("%s:%d:%d: unexpected byte %r" % (file, line, col + 1, chr(c)))
        if not line_has_tok and depth == 0:
            t.nl = True
        line_has_tok = True
        if t.kind == "op":
            if t.val in ("(", "["):
                depth += 1
            elif t.val in (")", "]"):
                depth = max(0, depth - 1)
        toks.append(t)
    toks.append(Tok("eof", None, line + 1, 0, file))
    toks[-1].nl = True
    return toks


# ---------------------------------------------------------------- AST (tuples)
# expressions:
#   ("int", value) ("float", text) ("str", bytes) ("var", name) ("ctor", name)
#   ("true",) ("false",) ("null",)
#   ("app", fexpr, [args])            fexpr is any expression
#   ("bin", op, a, b)
#   ("let", name, val, body)           name may be "_"
#   ("lettup", [names], val, body)
#   ("if", c, t, e)
#   ("match", scrut, [(pat, guard_or_None, body)])
#   ("lam", [params], body)
#   ("tuple", [es]) ("list", [es])
# patterns:
#   ("pint", v) ("pstr", b) ("pbool", 0|1) ("pwild",) ("pvar", name) ("pctor", name, [binders])
#   ("ptup", [binders])
# declarations:
#   ("func", name, [params], body, line)
#   ("type", name, [(ctor, [fieldspecs])])
#   ("foreign", name, [params], ret)
#   ("import", path, alias)
#   ("link", path)


class Parser:
    def __init__(self, toks, file):
        self.t = toks
        self.i = 0
        self.file = file
        # the column of the first token of the current logical line (for rule 2)
        self.line_first_col = 0

    def peek(self, k=0):
        return self.t[self.i + k]

    def adv(self):
        tok = self.t[self.i]
        self.i += 1
        if tok.nl:
            self.line_first_col = tok.col
        return tok

    def err(self, msg, tok=None):
        tok = tok or self.peek()
        raise ParseError("%s:%d:%d: %s (at %r)" % (self.file, tok.line, tok.col + 1, msg, tok.val))

    def is_op(self, v, k=0):
        t = self.peek(k)
        return t.kind == "op" and t.val == v

    def is_kw(self, v, k=0):
        t = self.peek(k)
        return t.kind == "kw" and t.val == v

    def expect_op(self, v):
        if not self.is_op(v):
            self.err("expected %r" % v)
        return self.adv()

    def expect_kw(self, v):
        if not self.is_kw(v):
            self.err("expected %r" % v)
        return self.adv()

    # ------------------------------------------------------------ declarations
    def program(self):
        decls = []
        while self.peek().kind != "eof":
            tok = self.peek()
            if tok.col != 0 or not tok.nl:
                self.err("a declaration starts at column 1")
            end = self.decl_end()
            sub = Parser(self.t[self.i:end] + [Tok("eof", None, self.t[end].line, 0, self.file)], self.file)
            sub.t[-1].nl = True
            d = sub.decl()
            if sub.peek().kind != "eof":
                sub.err("unexpected token after declaration")
            if isinstance(d, list):
                decls.extend(d)  # a function with an ensures clause is two functions
            elif d is not None:
                decls.append(d)
            self.i = end
        return decls

    def decl_end(self):
        j = self.i + 1
        while True:
            t = self.t[j]
            if t.kind == "eof" or (t.nl and t.col == 0):
                return j
            j += 1

    def decl(self):
        tok = self.peek()
        if tok.kind == "kw" and tok.val == "import":
            self.adv()
            p = self.adv()
            if p.kind == "str":
                path = p.val.decode()
            else:
                path = p.val
            alias = None
            if self.is_kw("as"):
                self.adv()
                alias = self.adv().val
            return ("import", path, alias, tok.line)
        if tok.kind == "kw" and tok.val == "link":
            self.adv()
            p = self.adv()
            return ("link", p.val.decode())
        if tok.kind == "kw" and tok.val == "type":
            return self.type_decl()
        if tok.kind == "kw" and tok.val == "foreign":
            self.adv()
            name = self.adv().val
            params = []
            ret = "int"
            while self.peek().kind != "eof":
                if self.is_op("->"):
                    self.adv()
                    ret = self.adv().val
                    break
                params.append(self.adv().val)
            return ("foreign", name, params, ret)
        if tok.kind == "id":
            name = self.adv().val
            params = []
            # a type annotation line `name : ...` is parsed and ignored
            if self.is_op(":"):
                while self.peek().kind != "eof":
                    self.adv()
                return None
            clauses = []
            while not self.is_op("="):
                t = self.peek()
                if t.kind == "id" and t.val in CLAUSE_WORDS:
                    clauses = self.clauses(name)
                    break
                if t.kind in ("id", "cid"):
                    params.append(self.adv().val)
                elif t.kind == "eof":
                    self.err("expected '=' in a definition")
                else:
                    self.err("a parameter is a name")
            self.adv()
            body = self.expr()
            if clauses:
                return self.contract(name, params, clauses, body, tok.line)
            return ("func", name, params, body, tok.line)
        if tok.kind == "op" and tok.val == "#":
            return None
        self.err("unexpected token at the start of a declaration")

    # ------------------------------------------------------------ contracts
    # docs/CONTRACTS.md, in an implementation of this translator's own: a clause is the
    # tokens up to the next clause word or the head's `=` outside brackets (an `=` that closes a
    # `let` inside the clause is the clause's own). `f ps requires C = b` is
    # `f ps = if C then b else fail`; with an ensures clause E there are two functions,
    # `f.contract ps = if C then b' else fail` and `f ps = let result = f.contract ps in
    # if E then result else fail`, where b' is b with the self calls in tail position sent to
    # f.contract, so requires is checked on each turn of a loop and ensures once.
    def clauses(self, fname):
        out = []
        while not self.is_op("="):
            kw = self.adv()
            if not (kw.kind == "id" and kw.val in CLAUSE_WORDS):
                self.err("expected '=' after the contract of '%s'" % fname, kw)
            j, depth, lets = self.i, 0, 0
            while True:
                t = self.t[j]
                if t.kind == "eof":
                    break
                if depth == 0 and t.kind == "id" and t.val in CLAUSE_WORDS:
                    break
                if t.kind == "op" and t.val == "=":
                    if depth == 0 and lets == 0:
                        break
                    lets -= 1
                elif t.kind == "op" and t.val in ("(", "["):
                    depth += 1
                elif t.kind == "op" and t.val in (")", "]"):
                    depth -= 1
                elif t.kind == "kw" and t.val == "let":
                    lets += 1
                j += 1
            if j == self.i:
                self.err("'%s' in the head of '%s' has no clause after it" % (kw.val, fname), kw)
            ctoks = []
            for t in self.t[self.i:j]:  # one logical line: a clause may go on over indented lines
                c = Tok(t.kind, t.val, t.line, t.col, t.file)
                ctoks.append(c)
            end = Tok("eof", None, self.t[j].line, 0, self.file)
            end.nl = True
            sub = Parser(ctoks + [end], self.file)
            e = sub.expr()
            if sub.peek().kind != "eof":
                sub.err("unexpected token in the %s clause of '%s'" % (kw.val, fname))
            out.append((kw.val, kw.line, clause_text(ctoks), e))
            self.i = j
        return out

    def contract(self, name, params, clauses, body, line):
        reqs = [c for c in clauses if c[0] == "requires"]
        enss = [c for c in clauses if c[0] == "ensures"]
        if enss and "result" in params:
            raise ParseError("%s:%d: '%s' has an ensures clause and a parameter named result" % (self.file, line, name))

        def chain(cls, inner):
            for kind, cline, text, e in reversed(cls):
                msg = ":%d: contract violated: %s %s in %s" % (cline, kind, text, name)
                fail = ("app", ("var", ".contract_fail", cline, 0), [("str", self.file.encode()), ("str", msg.encode())])
                inner = ("if", e, inner, fail)
            return inner

        if not enss:
            return ("func", name, params, chain(reqs, body), line)
        inner = name + ".contract"
        ib = body if name in params else tail_rename(body, name, inner, len(params))
        call = ("var", inner, line, 0)
        if params:
            call = ("app", call, [("var", p, line, 0) for p in params])
        wb = ("let", "result", call, chain(enss, ("var", "result", line, 0)))
        return [("func", name, params, wb, line), ("func", inner, params, chain(reqs, ib), line)]

    def type_decl(self):
        self.adv()
        name = self.adv().val
        # type parameters (lowercase) before '='
        while not self.is_op("="):
            self.adv()
        self.adv()
        ctors = []
        while self.is_op("|"):
            self.adv()
            cname = self.adv().val
            fields = []
            while self.peek().kind != "eof" and not self.is_op("|"):
                fields.append(self.field_spec())
            ctors.append((cname, fields))
        return ("type", name, ctors)

    def field_spec(self):
        t = self.peek()
        if t.kind == "op" and t.val in ("(", "["):
            depth = 0
            parts = []
            while True:
                x = self.adv()
                parts.append(x.val)
                if x.kind == "op" and x.val in ("(", "["):
                    depth += 1
                elif x.kind == "op" and x.val in (")", "]"):
                    depth -= 1
                    if depth == 0:
                        break
            return " ".join(str(p) for p in parts)
        return self.adv().val

    # ------------------------------------------------------------ expressions
    def expr(self):
        t = self.peek()
        if t.kind == "kw":
            if t.val == "let":
                return self.let_expr()
            if t.val == "if":
                return self.if_expr()
            if t.val == "match":
                return self.match_expr()
        return self.pipe_expr()

    def let_expr(self):
        self.adv()
        if self.is_op("("):
            self.adv()
            names = []
            while True:
                nt = self.adv()
                if nt.kind not in ("id", "cid"):
                    self.err("a tuple let binds names", nt)
                names.append(nt.val)
                if self.is_op(","):
                    self.adv()
                    continue
                self.expect_op(")")
                break
            self.expect_op("=")
            val = self.expr()
            self.let_sep()
            body = self.expr()
            return ("lettup", names, val, body)
        nt = self.adv()
        if nt.kind not in ("id", "cid"):
            self.err("let binds a name", nt)
        self.expect_op("=")
        val = self.expr()
        self.let_sep()
        body = self.expr()
        return ("let", nt.val, val, body)

    def let_sep(self):
        if self.is_kw("in"):
            self.adv()
            return
        # the body follows; outside brackets it starts a new line, inside them the value
        # simply ends where it cannot go on
        return

    def if_expr(self):
        self.adv()
        c = self.expr()
        self.expect_kw("then")
        a = self.expr()
        self.expect_kw("else")
        b = self.expr()
        return ("if", c, a, b)

    def match_expr(self):
        self.adv()
        scrut = self.expr()
        arms = []
        arms_col = None
        while self.is_op("|"):
            bar = self.peek()
            if bar.nl:
                if arms_col is None:
                    arms_col = bar.col
                elif bar.col < arms_col:
                    break
            self.adv()
            pat = self.pattern()
            guard = None
            if self.is_kw("if"):
                self.adv()
                guard = self.expr()
            self.expect_op("->")
            body = self.expr()
            arms.append((pat, guard, body))
        if not arms:
            self.err("a match needs an arm")
        return ("match", scrut, arms)

    def pattern(self):
        t = self.adv()
        if t.kind == "int":
            return ("pint", int(t.val))
        if t.kind == "op" and t.val == "-" and self.peek().kind == "int":
            return ("pint", -int(self.adv().val))
        if t.kind == "str":
            return ("pstr", t.val)
        if t.kind == "kw" and t.val in ("true", "false"):
            return ("pbool", 1 if t.val == "true" else 0)
        if t.kind == "id" and t.val == "_":
            return ("pwild",)
        if t.kind == "id":
            return ("pvar", t.val)
        if t.kind == "cid":
            binds = []
            while self.peek().kind == "id":
                binds.append(self.adv().val)
            return ("pctor", t.val, binds)
        if t.kind == "op" and t.val == "(":
            binds = []
            while True:
                b = self.adv()
                binds.append(b.val)
                if self.is_op(","):
                    self.adv()
                    continue
                self.expect_op(")")
                break
            return ("ptup", binds)
        self.err("bad pattern", t)

    BINLEVELS = [
        ["|>"],
        ["||"],
        ["&&"],
        ["==", "!=", "<", ">", "<=", ">=", "<.", ">.", "<=.", ">=.", "==.", "!=."],
        ["+", "-", "+.", "-."],
        ["*", "/", "%", "*.", "/."],
    ]

    def binop_here(self, level):
        t = self.peek()
        if t.kind == "op" and t.val in self.BINLEVELS[level]:
            return t.val
        return None

    def pipe_expr(self):
        return self.bin_level(0)

    def bin_level(self, level):
        if level == len(self.BINLEVELS):
            return self.app_expr()
        a = self.bin_level(level + 1)
        while True:
            op = self.binop_here(level)
            if op is None:
                return a
            self.adv()
            # the right operand may be a let/if/match/lambda
            if self.peek().kind == "kw" and self.peek().val in ("let", "if", "match"):
                b = self.expr()
            else:
                b = self.bin_level(level + 1)
            if op == "|>":
                if b[0] == "app":
                    a = ("app", b[1], b[2] + [a])
                else:
                    a = ("app", b, [a])
            else:
                a = ("bin", op, a, b)
            if level == 3:
                # comparison does not chain
                return a

    def app_expr(self):
        if self.is_op("-"):
            # unary minus
            self.adv()
            x = self.app_expr()
            if x[0] == "int":
                return ("int", -x[1])
            if x[0] == "float":
                return ("float", "-" + x[1])
            return ("bin", "-", ("int", 0), x)
        f = self.atom()
        args = []
        while self.starts_atom():
            args.append(self.atom())
        if args:
            return ("app", f, args)
        return f

    def starts_atom(self):
        t = self.peek()
        if t.nl:
            # rule 2: a line opening with ( or [ to the right of the logical line's first token
            if t.kind == "op" and t.val in ("(", "[") and t.col > self.line_first_col:
                pass
            else:
                return False
        if t.kind in ("int", "float", "str", "id", "cid"):
            return True
        if t.kind == "kw" and t.val in ("true", "false", "null"):
            return True
        if t.kind == "op" and t.val in ("(", "[", "\\"):
            return True
        return False

    def atom(self):
        t = self.peek()
        if t.nl and self.i > 0:
            # an atom that opens a continuation line keeps the logical line's first column
            first = self.line_first_col
            self.adv()
            self.line_first_col = first
        else:
            self.adv()
        k = t.kind
        if k == "int":
            return ("int", int(t.val))
        if k == "float":
            return ("float", t.val)
        if k == "str":
            return ("str", t.val)
        if k == "id":
            return ("var", t.val, t.line, t.col)
        if k == "cid":
            return ("ctor", t.val)
        if k == "kw":
            if t.val == "true":
                return ("true",)
            if t.val == "false":
                return ("false",)
            if t.val == "null":
                return ("null",)
            if t.val in ("let", "if", "match"):
                self.i -= 1
                return self.expr()
        if k == "op":
            if t.val == "(":
                if self.is_op(")"):
                    self.adv()
                    return ("tuple", [])
                e = self.expr()
                if self.is_op(","):
                    es = [e]
                    while self.is_op(","):
                        self.adv()
                        es.append(self.expr())
                    self.expect_op(")")
                    return ("tuple", es)
                self.expect_op(")")
                return e
            if t.val == "[":
                es = []
                if self.is_op("]"):
                    self.adv()
                    return ("list", [])
                es.append(self.expr())
                while self.is_op(","):
                    self.adv()
                    es.append(self.expr())
                self.expect_op("]")
                return ("list", es)
            if t.val == "\\":
                params = []
                while not self.is_op("->"):
                    p = self.adv()
                    if p.kind not in ("id", "cid"):
                        self.err("a lambda parameter is a name", p)
                    params.append(p.val)
                self.adv()
                body = self.expr()
                return ("lam", params, body)
        self.i -= 1
        self.err("unexpected token in an expression")


CLAUSE_WORDS = ("requires", "ensures")


def clause_text(toks):
    """a clause as written: its tokens, one space where two were not adjacent"""
    out = []
    prev_end = None
    for t in toks:
        if t.kind == "str":
            s = '"' + t.val.decode("utf-8", "replace").replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'
        elif t.kind == "int":
            try:
                s = str(int(t.val, 0))
            except ValueError:
                s = str(t.val)
        else:
            s = str(t.val)
        if prev_end is not None and (t.line, t.col) != prev_end:
            out.append(" ")
        out.append(s)
        prev_end = (t.line, t.col + len(s))
    return "".join(out)


def app_flat(e):
    """`(f a) b` is `f a b`: the head and every argument of nested applications"""
    args = []
    while e[0] == "app":
        args = list(e[2]) + args
        e = e[1]
    return e, args


def app_rehead(e, head):
    if e[0] == "app":
        return ("app", app_rehead(e[1], head), e[2])
    return head


def tail_rename(e, nm, nw, k):
    """e with each call of nm in tail position, with all k arguments, sent to nw: through the
    branches of an if, the body of a let, the arms of a match and the body of a lambda applied
    where it is written, never where one of those binds the name nm itself"""
    kind = e[0]
    if kind == "if":
        return ("if", e[1], tail_rename(e[2], nm, nw, k), tail_rename(e[3], nm, nw, k))
    if kind == "let":
        return e if e[1] == nm else ("let", e[1], e[2], tail_rename(e[3], nm, nw, k))
    if kind == "lettup":
        return e if nm in e[1] else ("lettup", e[1], e[2], tail_rename(e[3], nm, nw, k))
    if kind == "match":
        arms = []
        for pat, guard, body in e[2]:
            binds = [pat[1]] if pat[0] == "pvar" else list(pat[2]) if pat[0] == "pctor" else list(pat[1]) if pat[0] == "ptup" else []
            arms.append((pat, guard, body if nm in binds else tail_rename(body, nm, nw, k)))
        return ("match", e[1], arms)
    if kind == "app":
        head, args = app_flat(e)
        if head[0] == "var" and head[1] == nm and len(args) == k:
            return ("app", ("var", nw) + tuple(head[2:]), args)  # `(f a) b` is `f a b`
        if head[0] == "lam" and len(head[1]) == len(args) and nm not in head[1]:
            return app_rehead(e, ("lam", head[1], tail_rename(head[2], nm, nw, k)))
    return e


def parse_file(path, src=None):
    import sys
    sys.setrecursionlimit(1000000)
    if src is None:
        with open(path, "rb") as f:
            src = f.read()
    toks = lex(src, path)
    return Parser(toks, path).program()
