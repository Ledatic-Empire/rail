#!/usr/bin/env python3
"""rail2c.py: translate a Rail program (and every file it imports) into one C file that, with
rt.c, clang compiles into a program that does what the Rail program does.

Written from Rail's documents (docs/language-reference.md, docs/builtins.md, docs/TYPES.md,
docs/NUMERICS.md) and black-box runs of rail_native on small programs; it shares no code with
tools/compile.rail, which is the program it exists to run (diverse double-compiling,
docs/INDEPENDENCE.md, Phase 3c). Python plus clang is the diverse compiler.

Usage: rail2c.py MAIN.rail OUT.c [--root DIR]
  --root DIR  where a quoted import is looked for after the current directory (the directory
              "beside the compiler"; default: the current directory)
"""
import os
import struct
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import railparse  # noqa: E402

# name -> (arity, C function); arity None means "the C function takes no argument" (args)
BUILTINS = {
    "head": (1, "bi_head"), "tail": (1, "bi_tail"), "length": (1, "bi_length"),
    "cons": (2, "rt_cons"), "print": (1, "bi_print"), "show": (1, "bi_show"),
    "shl": (2, "bi_shl"), "shr": (2, "bi_shr"), "bit_and": (2, "bi_bit_and"),
    "bit_or": (2, "bi_bit_or"), "bit_xor": (2, "bi_bit_xor"), "write_file": (2, "bi_write_file"),
    "read_file": (1, "bi_read_file"), "shell": (1, "bi_shell"),
    "str_contains": (2, "bi_str_contains"), "str_find": (2, "bi_str_find"),
    "str_sub": (3, "bi_str_sub"), "str_replace": (3, "bi_str_replace"),
    "str_split": (2, "bi_str_split"), "split": (2, "bi_split"), "chars": (1, "bi_chars"),
    "append": (2, "bi_append"), "reverse": (1, "bi_reverse"), "join": (2, "bi_join"),
    "cat": (1, "bi_cat"), "char_to_int": (1, "bi_char_to_int"),
    "char_from_int": (1, "bi_char_from_int"), "arr_new": (2, "bi_arr_new"),
    "arr_get": (2, "bi_arr_get"), "arr_set": (3, "bi_arr_set"), "arr_len": (1, "bi_arr_len"),
    "byte_at": (2, "bi_byte_at"), "byte_set": (3, "bi_byte_set"), "map": (2, "bi_map"),
    "filter": (2, "bi_filter"), "fold": (3, "bi_fold"), "range": (1, "bi_range"),
    "not": (1, "bi_not"), "arena_mark": (1, "bi_arena_mark"), "arena_reset": (1, "bi_arena_reset"),
    "int_to_float": (1, "bi_int_to_float"), "to_float": (1, "bi_int_to_float"),
    "to_int": (1, "bi_to_int"), "float_to_int": (1, "bi_to_int"), "fneg": (1, "bi_fneg"),
    "fabs": (1, "bi_fabs"), "fsqrt": (1, "bi_fsqrt"), "args": (None, "bi_args"),
    "error": (1, "bi_error"), "is_error": (1, "bi_is_error"), "err_msg": (1, "bi_err_msg"),
    "try": (2, "bi_try"), "parse_int": (1, "bi_parse_int"), "show_float": (1, "bi_show_float"),
    "str_starts_with": (2, "bi_str_starts_with"), "str_ends_with": (2, "bi_str_ends_with"),
    "read_line": (1, "bi_read_line"), "mul_shr": (3, "bi_mul_shr"), "rotl": (2, "bi_rotl"),
    "rotr": (2, "bi_rotr"), "float_arr_new": (2, "bi_float_arr_new"),
    "float_arr_get": (2, "bi_float_arr_get"), "float_arr_set": (3, "bi_float_arr_set"),
    "float_arr_len": (1, "bi_float_arr_len"), "dyn": (1, None),
    "show_float_exact": (1, "bi_show_float_exact"), "parse_float": (1, "bi_parse_float"),
    "round32": (1, "bi_round32"), "fma32": (3, "bi_fma32"), "f32_bits": (1, "bi_f32_bits"),
    "float_arr_to_f32_file": (3, "bi_float_arr_to_f32_file"),
    "float_arr_from_f32_file": (3, "bi_float_arr_from_f32_file"),
    "spawn": (1, "bi_spawn"), "fiber_await": (1, "bi_fiber_await"),
    "fiber_yield": (None, "bi_fiber_yield"), "fiber_init": (None, "bi_fiber_init"),
    "channel": (1, "bi_channel"), "send": (2, "bi_send"), "recv": (1, "bi_recv"),
    "spawn_thread": (2, "bi_spawn_thread"), "join_thread": (1, "bi_join_thread"),
    "mutex_new": (1, "bi_mutex_new"), "mutex_lock": (1, "bi_mutex_lock"),
    "mutex_unlock": (1, "bi_mutex_unlock"), "rc_alloc": (1, "bi_rc_alloc"),
    "rc_retain": (1, "bi_rc_retain"), "rc_release": (1, "bi_rc_release"),
    "alloc_stats_snapshot": (1, "bi_alloc_stats_snapshot"),
    "sin": (1, "bi_sin"), "cos": (1, "bi_cos"), "tan": (1, "bi_tan"), "exp": (1, "bi_exp"),
    "log": (1, "bi_log"), "sqrt": (1, "bi_sqrt"), "tanh": (1, "bi_tanh"), "floor": (1, "bi_floor"),
    "ceil": (1, "bi_ceil"), "pow": (2, "bi_pow"), "atan2": (2, "bi_atan2"),
    # a contract check that failed (railparse.py writes the call; no program can spell the name)
    ".contract_fail": (2, "bi_contract_fail"),
}

CMP_OPS = {"==": "op_eq", "!=": "op_ne", "<": "op_lt", ">": "op_gt", "<=": "op_le", ">=": "op_ge"}
FCMP_OPS = {"==.": "==", "!=.": "!=", "<.": "<", ">.": ">", "<=.": "<=", ">=.": ">="}
ARITH = {"+": "op_add", "-": "op_sub", "*": "rt_mul", "/": "rt_div", "%": "rt_mod",
         "+.": "rt_fadd", "-.": "rt_fsub", "*.": "rt_fmul", "/.": "rt_fdiv"}
BOOL_BUILTINS = {"not", "str_starts_with", "str_ends_with"}


class TransError(Exception):
    pass


def tagged(n):
    v = ((n << 1) | 1) & 0xFFFFFFFFFFFFFFFF
    if v >= 1 << 63:
        v -= 1 << 64
    if v == -(1 << 63):
        return "((V)INT64_MIN)"
    return "((V)%dLL)" % v


def cident(name):
    return "".join(c if c.isalnum() or c == "_" else "_" for c in name)


def c_string(b):
    out = []
    for x in b:
        if x == 34:
            out.append('\\"')
        elif x == 92:
            out.append("\\\\")
        elif 32 <= x < 127 and x != 63:
            out.append(chr(x))
        else:
            out.append("\\%03o" % x)
    return '"' + "".join(out) + '"'


def strip_pos(e):
    """an expression without positions, for comparing two definitions"""
    if isinstance(e, tuple):
        if e and e[0] == "var":
            return ("var", e[1])
        return tuple(strip_pos(x) for x in e)
    if isinstance(e, list):
        return [strip_pos(x) for x in e]
    return e


# ---------------------------------------------------------------- program loading
class Module:
    def __init__(self, idx, path, decls):
        self.idx, self.path, self.decls = idx, path, decls
        self.funcs = {}       # name -> decl
        self.imports = []     # module indices
        self.alias = {}


class Program:
    def __init__(self, main_path, root):
        self.root = root
        self.modules = []
        self.by_path = {}
        self.types = {}       # ctor -> (id, arity)
        self.ctor_list = []
        self.foreigns = {}    # name -> (params, ret)
        self.ctor_fields = {}  # ctor -> [field specs as written]
        self.links = []       # assembly files to link
        self.load(main_path)
        self.reach_cache = {}

    def find_import(self, path):
        for base in (".", self.root):
            p = os.path.join(base, path)
            if os.path.isfile(p):
                return os.path.realpath(p)
        if not path.endswith(".rail"):
            for base in (".", self.root):
                p = os.path.join(base, "stdlib", path + ".rail")
                if os.path.isfile(p):
                    return os.path.realpath(p)
        raise TransError("import not found: " + path)

    def load(self, path):
        rp = os.path.realpath(path)
        if rp in self.by_path:
            return self.by_path[rp]
        idx = len(self.modules)
        m = Module(idx, path, None)
        self.modules.append(m)
        self.by_path[rp] = idx
        decls = railparse.parse_file(path)
        m.decls = decls
        for d in decls:
            if d[0] == "import":
                if d[2] is not None:
                    raise TransError("import ... as is not supported: " + d[1])
                j = self.load(self.find_import(d[1]))
                m.imports.append(j)
            elif d[0] == "func":
                name = d[1]
                if name in m.funcs:
                    if strip_pos(m.funcs[name][:4]) != strip_pos(d[:4]):
                        raise TransError("%s: '%s' is defined twice" % (path, name))
                    continue
                m.funcs[name] = d
            elif d[0] == "type":
                for cname, fields in d[2]:
                    if cname in self.types:
                        if self.types[cname][1] != len(fields):
                            raise TransError("constructor %s defined twice differently" % cname)
                        continue
                    self.types[cname] = (len(self.ctor_list), len(fields))
                    self.ctor_fields[cname] = fields
                    self.ctor_list.append((cname, len(fields)))
            elif d[0] == "foreign":
                self.foreigns[d[1]] = (d[2], d[3])
            elif d[0] == "link":
                # a linked assembly file goes to clang, found like a quoted import; a path that
                # starts with `-` is parsed and not acted upon (docs/language-reference.md)
                if d[1].startswith("-"):
                    continue
                lp = self.find_import(d[1])
                if lp not in self.links:
                    self.links.append(lp)
        return idx

    def reach(self, i):
        """the modules a module imports, directly or through theirs (itself excluded)"""
        if i in self.reach_cache:
            return self.reach_cache[i]
        seen = set()
        stack = list(self.modules[i].imports)
        while stack:
            j = stack.pop()
            if j in seen or j == i:
                continue
            seen.add(j)
            stack.extend(self.modules[j].imports)
        self.reach_cache[i] = seen
        return seen

    def resolve(self, mi, name):
        """the (module index, decl) a function name used in module mi means, or None"""
        m = self.modules[mi]
        if name in m.funcs:
            return (mi, m.funcs[name])
        cands = [(j, self.modules[j].funcs[name]) for j in sorted(self.reach(mi)) if name in self.modules[j].funcs]
        cands = dedupe(cands)
        if len(cands) == 1:
            return cands[0]
        if len(cands) > 1:
            raise TransError("%s: '%s' could mean the definition in %s or in %s" % (
                m.path, name, self.modules[cands[0][0]].path, self.modules[cands[1][0]].path))
        cands = [(j, mm.funcs[name]) for j, mm in enumerate(self.modules) if name in mm.funcs]
        cands = dedupe(cands)
        if len(cands) == 1:
            return cands[0]
        if len(cands) > 1:
            raise TransError("%s: '%s' is defined in two files it does not import" % (m.path, name))
        return None


def dedupe(cands):
    out = []
    for j, d in cands:
        if any(strip_pos(d[:4]) == strip_pos(d2[:4]) for _, d2 in out):
            continue
        out.append((j, d))
    return out


# ---------------------------------------------------------------- code generation
class Gen:
    def __init__(self, prog):
        self.prog = prog
        self.out_funcs = []     # C function bodies
        self.protos = []
        self.lits = {}          # bytes -> C name
        self.flits = {}         # text -> C name
        self.lam_count = 0
        self.closures = {}      # (kind, key) -> C global holding a static closure
        self.wrappers = []
        self.nullary = {}       # ctor -> C global
        self.foreign_syms = set()
        self.cfuncs = {}        # (mi, name) -> C name
        self.boolfun = set()    # (mi, name) whose result is a bool
        self.used = []          # worklist of (mi, name)
        self.emitted = set()

    # -------------------------------------------------- names
    def fname(self, mi, name):
        return "f%d_%s" % (mi, cident(name))

    def need(self, mi, decl):
        key = (mi, decl[1])
        if key not in self.emitted:
            self.emitted.add(key)
            self.used.append((mi, decl))
        return self.fname(mi, decl[1])

    def lit(self, b):
        if b not in self.lits:
            self.lits[b] = "L%d" % len(self.lits)
        return self.lits[b]

    def flit(self, text):
        if text not in self.flits:
            self.flits[text] = "FL%d" % len(self.flits)
        return self.flits[text]

    # -------------------------------------------------- bool analysis
    def compute_bools(self):
        """the functions whose every result is a bool (a comparison, &&, ||, true, false, not,
        or a call to such a function): the ones `show` prints as true/false"""
        allf = [(mi, name, d) for mi, m in enumerate(self.prog.modules) for name, d in m.funcs.items()]
        cur = {(mi, name) for mi, name, d in allf}
        changed = True
        while changed:
            changed = False
            for mi, name, d in allf:
                if (mi, name) in cur and not self.is_boolish(d[3], mi, set(d[2]), {}, cur):
                    cur.discard((mi, name))
                    changed = True
        self.boolfun = cur

    def is_boolish(self, e, mi, locs, lbools, cur):
        k = e[0]
        if k in ("true", "false"):
            return True
        if k == "bin":
            return e[1] in CMP_OPS or e[1] in FCMP_OPS or e[1] in ("&&", "||")
        if k == "let":
            lb = dict(lbools)
            lb[e[1]] = self.is_boolish(e[2], mi, locs, lbools, cur)
            return self.is_boolish(e[3], mi, locs | {e[1]}, lb, cur)
        if k == "lettup":
            lb = dict(lbools)
            for n in e[1]:
                lb[n] = False
            return self.is_boolish(e[3], mi, locs | set(e[1]), lb, cur)
        if k == "if":
            return self.is_boolish(e[2], mi, locs, lbools, cur) and self.is_boolish(e[3], mi, locs, lbools, cur)
        if k == "match":
            for p, g, b in e[2]:
                nl = set(locs)
                lb = dict(lbools)
                for n in pat_binders(p):
                    nl.add(n)
                    lb[n] = False
                for n in self.bool_binders(p):
                    lb[n] = True
                if not self.is_boolish(b, mi, nl, lb, cur):
                    return False
            return True
        if k == "var":
            if e[1] in lbools:
                return lbools[e[1]]
            if e[1] in locs:
                return False
            r = self.prog.resolve(mi, e[1])
            if r and not r[1][2]:
                return (r[0], e[1]) in cur
            return False
        if k == "app" and e[1][0] == "var":
            n = e[1][1]
            if n in locs:
                return False
            r = self.prog.resolve(mi, n)
            if r:
                return (r[0], n) in cur and len(r[1][2]) == len(e[2])
            if n in BOOL_BUILTINS:
                return True
            if n == "dyn":
                return False
            return False
        return False

    def bool_binders(self, p):
        """the names a constructor pattern binds to a field declared bool"""
        if p[0] != "pctor":
            return []
        fs = self.prog.ctor_fields.get(p[1], [])
        return [b for b, f in zip(p[2], fs) if f == "bool" and b != "_"]

    # -------------------------------------------------- functions
    def gen_all(self, main_mi):
        mains = self.prog.modules[main_mi].funcs.get("main")
        if mains is None:
            raise TransError("no main")
        self.compute_bools()
        entry = self.need(main_mi, mains)
        while self.used:
            mi, d = self.used.pop()
            self.gen_func(mi, d)
        return entry

    def gen_func(self, mi, d):
        _, name, params, body, line = d
        fc = FuncCtx(self, mi, name, params)
        cname = self.fname(mi, name)
        sig = "static V %s(%s)" % (cname, ", ".join("V p_%d" % i for i in range(len(params))) or "void")
        self.protos.append(sig + ";")
        env = {}
        for i, p in enumerate(params):
            if p != "_":
                env[p] = "p_%d" % i
        fc.self_tail = (cname, ["p_%d" % i for i in range(len(params))])
        fc.emit("top:;")
        fc.compile(body, env, tail=True)
        self.out_funcs.append(sig + " {\n" + fc.decls() + "\n".join(fc.lines) + "\n}\n")

    def static_closure(self, kind, key, arity, make_body):
        k = (kind, key)
        if k in self.closures:
            return self.closures[k][0]
        g = "CL%d" % len(self.closures)
        w = "W%d" % len(self.closures)
        ps = ", ".join("V a%d" % i for i in range(arity))
        sig = "static V %s(V self%s)" % (w, ", " + ps if ps else "")
        self.protos.append(sig + ";")
        self.wrappers.append(sig + " {\n  (void)self;\n  return " + make_body(["a%d" % i for i in range(arity)]) + ";\n}\n")
        self.closures[k] = (g, w, arity)
        return g

    def nullary_ctor(self, c):
        if c not in self.nullary:
            self.nullary[c] = "K%d" % len(self.nullary)
        return self.nullary[c]

    # -------------------------------------------------- output
    def emit_c(self, entry):
        out = ['#include "rt.h"', "#include <stdlib.h>", "#include <string.h>", ""]
        for c in sorted(self.foreign_syms):
            out.append('extern char FS_%s[] __asm__("_%s");' % (cident(c), c))
        out.append("const char *rt_ctor_names[] = {%s};" % ", ".join(
            c_string(n.encode()) for n, a in self.prog.ctor_list) if self.prog.ctor_list else "const char *rt_ctor_names[] = {0};")
        out.append("const int rt_ctor_arity[] = {%s};" % (", ".join(str(a) for n, a in self.prog.ctor_list) or "0"))
        for b, nm in self.lits.items():
            out.append("static V %s;" % nm)
        for t, nm in self.flits.items():
            out.append("static V %s;" % nm)
        for c, nm in self.nullary.items():
            out.append("static V %s;" % nm)
        for k, (g, w, a) in self.closures.items():
            out.append("static V %s;" % g)
        out.extend(self.protos)
        out.append("")
        out.extend(self.wrappers)
        out.extend(self.out_funcs)
        init = ["static void init_lits(void) {"]
        for b, nm in self.lits.items():
            init.append("  %s = rt_perm_str(%s, %d);" % (nm, c_string(b), len(b)))
        for t, nm in self.flits.items():
            bits = struct.unpack("<q", struct.pack("<d", float(t)))[0]
            init.append("  { int64_t b = %dLL; double d; memcpy(&d, &b, 8); %s = rt_perm_float(d); }" % (bits, nm))
        for c, nm in self.nullary.items():
            init.append("  %s = rt_perm_adt(%d);" % (nm, self.prog.types[c][0]))
        for k, (g, w, a) in self.closures.items():
            init.append("  %s = rt_static_clo((void *)%s, %d);" % (g, w, a))
        init.append("}")
        out.extend(init)
        out.append("static V entry(void) { init_lits(); return %s(); }" % entry)
        out.append("int main(int argc, char **argv) { rt_run(entry, argc, argv); return 0; }")
        return "\n".join(out) + "\n"


def pat_binders(p):
    if p[0] == "pvar":
        return [p[1]]
    if p[0] == "pctor":
        return [b for b in p[2] if b != "_"]
    if p[0] == "ptup":
        return [b for b in p[1] if b != "_"]
    return []


def free_vars(e, bound, out):
    k = e[0]
    if k == "var":
        if e[1] not in bound:
            out.add(e[1])
    elif k == "ctor":
        if e[1] not in bound:
            out.add(e[1])
    elif k == "app":
        free_vars(e[1], bound, out)
        for a in e[2]:
            free_vars(a, bound, out)
    elif k == "bin":
        free_vars(e[2], bound, out)
        free_vars(e[3], bound, out)
    elif k == "let":
        free_vars(e[2], bound, out)
        free_vars(e[3], bound | {e[1]}, out)
    elif k == "lettup":
        free_vars(e[2], bound, out)
        free_vars(e[3], bound | set(e[1]), out)
    elif k == "if":
        for x in e[1:]:
            free_vars(x, bound, out)
    elif k == "match":
        free_vars(e[1], bound, out)
        for p, g, b in e[2]:
            nb = bound | set(pat_binders(p))
            if g is not None:
                free_vars(g, nb, out)
            free_vars(b, nb, out)
    elif k == "lam":
        free_vars(e[2], bound | set(e[1]), out)
    elif k in ("tuple", "list"):
        for x in e[1]:
            free_vars(x, bound, out)


class FuncCtx:
    def __init__(self, gen, mi, name, params):
        self.g = gen
        self.mi = mi
        self.name = name
        self.lines = []
        self.nvars = 0
        self.vars = []
        self.self_tail = None
        self.ind = 1
        self.boolc = set()

    def emit(self, s):
        self.lines.append("  " * self.ind + s)

    def tmp(self, hint="t"):
        self.nvars += 1
        v = "%s%d" % (hint, self.nvars)
        self.vars.append(v)
        return v

    def decls(self):
        if not self.vars:
            return ""
        out = []
        for i in range(0, len(self.vars), 16):
            out.append("  V " + ", ".join(self.vars[i:i + 16]) + ";")
        return "\n".join(out) + "\n"

    def ret(self, x, tail):
        if tail:
            self.emit("return %s;" % x)
            return None
        return x

    # -------------------------------------------------- expressions
    def compile(self, e, env, tail=False):
        """emit the statements for e; return a C expression for its value (or None when tail,
        after a return)"""
        k = e[0]
        g = self.g
        if k == "int":
            return self.ret(tagged(e[1]), tail)
        if k == "float":
            return self.ret(g.flit(e[1]), tail)
        if k == "str":
            return self.ret(g.lit(e[1]), tail)
        if k == "true":
            return self.ret("VTRUE", tail)
        if k == "false":
            return self.ret("VFALSE", tail)
        if k == "null":
            return self.ret("((V)0)", tail)
        if k == "var":
            return self.ret(self.var_value(e[1], env), tail)
        if k == "ctor":
            if e[1] in env:
                return self.ret(env[e[1]], tail)
            return self.ret(self.ctor_value(e[1]), tail)
        if k == "tuple":
            if not e[1]:
                return self.ret("rt_tuple(0)", tail)
            xs = [self.atomic(x, env) for x in e[1]]
            t = self.tmp()
            self.emit("%s = rt_tuple(%d, %s);" % (t, len(xs), ", ".join(xs)))
            return self.ret(t, tail)
        if k == "list":
            xs = [self.atomic(x, env) for x in e[1]]
            t = self.tmp()
            self.emit("%s = rt_nil;" % t)
            for x in reversed(xs):
                self.emit("%s = rt_cons(%s, %s);" % (t, x, t))
            return self.ret(t, tail)
        if k == "let":
            v = self.compile(e[2], env)
            if e[1] == "_":
                if v is not None and not is_pure_c(v):
                    self.emit("(void)%s;" % v)
                return self.compile(e[3], env, tail)
            c = self.tmp("v_%s_" % cident(e[1]))
            self.emit("%s = %s;" % (c, v))
            lb = {n: True for n, cc in env.items() if cc in self.boolc}
            if self.g.is_boolish(e[2], self.mi, set(env), lb, self.g.boolfun):
                self.boolc.add(c)
            env2 = dict(env)
            env2[e[1]] = c
            return self.compile(e[3], env2, tail)
        if k == "lettup":
            v = self.atomic(e[2], env)
            env2 = dict(env)
            for i, n in enumerate(e[1]):
                if n == "_":
                    continue
                c = self.tmp("v_%s_" % cident(n))
                self.emit("%s = FLD(%s, %d);" % (c, v, i))
                env2[n] = c
            return self.compile(e[3], env2, tail)
        if k == "if":
            c = self.compile(e[1], env)
            r = None if tail else self.tmp()
            self.emit("if (TRUTHY(%s)) {" % c)
            self.ind += 1
            a = self.compile(e[2], env, tail)
            if not tail:
                self.emit("%s = %s;" % (r, a))
            self.ind -= 1
            self.emit("} else {")
            self.ind += 1
            b = self.compile(e[3], env, tail)
            if not tail:
                self.emit("%s = %s;" % (r, b))
            self.ind -= 1
            self.emit("}")
            return r
        if k == "match":
            return self.compile_match(e, env, tail)
        if k == "bin":
            return self.compile_bin(e, env, tail)
        if k == "lam":
            return self.ret(self.compile_lambda(e, env), tail)
        if k == "app":
            return self.compile_app(e, env, tail)
        raise TransError("cannot compile " + k)

    def atomic(self, e, env):
        """compile e to a C expression that is safe to read after later statements run"""
        v = self.compile(e, env)
        if is_pure_c(v):
            return v
        t = self.tmp()
        self.emit("%s = %s;" % (t, v))
        return t

    def var_value(self, name, env):
        if name in env:
            return env[name]
        g = self.g
        if name == "args":
            return "bi_args()"
        r = g.prog.resolve(self.mi, name)
        if r is not None:
            mi, d = r
            cn = g.need(mi, d)
            if not d[2]:
                t = self.tmp()
                self.emit("%s = %s();" % (t, cn))
                return t
            n = len(d[2])
            return g.static_closure("fn", cn, n, lambda a: "%s(%s)" % (cn, ", ".join(a)))
        if name in g.prog.foreigns:
            params, ret = g.prog.foreigns[name]
            return g.static_closure("ffi", name, len(params), lambda a: self.ffi_expr(name, a))
        if name in BUILTINS:
            ar, cf = BUILTINS[name]
            if ar is None:
                return "%s()" % cf
            if cf is None:
                return g.static_closure("bi", name, ar, lambda a: a[0])
            return g.static_closure("bi", name, ar, lambda a: "%s(%s)" % (cf, ", ".join(a)))
        raise TransError("%s: '%s' is not defined (in %s)" % (g.prog.modules[self.mi].path, name, self.name))

    def ctor_value(self, c):
        g = self.g
        if c not in g.prog.types:
            raise TransError("unknown constructor " + c)
        cid, ar = g.prog.types[c]
        if ar == 0:
            return g.nullary_ctor(c)
        return g.static_closure("ctor", c, ar, lambda a: "rt_adt(%d, %d, %s)" % (cid, ar, ", ".join(a)))

    def ffi_expr(self, name, args):
        params, ret = self.g.prog.foreigns[name]
        self.g.foreign_syms.add(name)
        if ret == "float":
            ft = "double(*)(%s)" % (", ".join(["double"] * len(args)) or "void")
            call = "((%s)(void *)FS_%s)(%s)" % (ft, cident(name), ", ".join("rt_fval(%s)" % a for a in args))
            return "rt_float(%s)" % call
        ft = "int64_t(*)(%s)" % (", ".join(["int64_t"] * len(args)) or "void")
        call = "((%s)(void *)FS_%s)(%s)" % (ft, cident(name), ", ".join("ffi_arg(%s)" % a for a in args))
        if ret in ("str", "ptr"):
            return "((V)%s)" % call
        return "TINT(%s)" % call

    def compile_bin(self, e, env, tail):
        op = e[1]
        if op in ("&&", "||"):
            a = self.compile(e[2], env)
            r = self.tmp()
            self.emit("%s = %s;" % (r, a))
            self.emit(("if (TRUTHY(%s)) {" if op == "&&" else "if (!TRUTHY(%s)) {") % r)
            self.ind += 1
            b = self.compile(e[3], env)
            self.emit("%s = %s;" % (r, b))
            self.ind -= 1
            self.emit("}")
            return self.ret(r, tail)
        a = self.atomic(e[2], env)
        b = self.atomic(e[3], env)
        if op in CMP_OPS:
            x = "%s(%s, %s)" % (CMP_OPS[op], a, b)
        elif op in FCMP_OPS:
            x = "VBOOL(rt_fcmp(%s, %s) %s 0)" % (a, b, FCMP_OPS[op])
        elif op in ARITH:
            x = "%s(%s, %s)" % (ARITH[op], a, b)
        else:
            raise TransError("operator " + op)
        t = self.tmp()
        self.emit("%s = %s;" % (t, x))
        return self.ret(t, tail)

    def compile_lambda(self, e, env):
        params, body = e[1], e[2]
        # nested lambdas flatten into one closure of all their parameters
        while body[0] == "lam":
            params = params + body[1]
            body = body[2]
        fv = set()
        free_vars(body, set(params), fv)
        caps = sorted(v for v in fv if v in env)
        g = self.g
        g.lam_count += 1
        lname = "lam%d_%s" % (g.lam_count, cident(self.name))
        fc = FuncCtx(g, self.mi, self.name, params)
        env2 = {}
        for i, c in enumerate(caps):
            cv = fc.tmp("c_%s_" % cident(c))
            fc.emit("%s = CLO_CAP(self, %d);" % (cv, i))
            env2[c] = cv
        for i, p in enumerate(params):
            if p != "_":
                env2[p] = "p_%d" % i
        sig = "static V %s(V self%s)" % (lname, "".join(", V p_%d" % i for i in range(len(params))))
        g.protos.append(sig + ";")
        fc.compile(body, env2, tail=True)
        g.out_funcs.append(sig + " {\n  (void)self;\n" + fc.decls() + "\n".join(fc.lines) + "\n}\n")
        t = self.tmp()
        self.emit("%s = rt_clo((void *)%s, %d, %d);" % (t, lname, len(params), len(caps)))
        for i, c in enumerate(caps):
            self.emit("CLO_CAP(%s, %d) = %s;" % (t, i, env[c]))
        return t

    def call_closure(self, f, args):
        if len(args) > 15:
            raise TransError("a closure call with more than 15 arguments")
        t = self.tmp()
        self.emit("%s = call%d(%s, %s);" % (t, len(args), f, ", ".join(args)))
        return t

    def compile_app(self, e, env, tail):
        f, args = e[1], e[2]
        g = self.g
        if f[0] == "var" and f[1] not in env:
            name = f[1]
            lb = {n: True for n, c in env.items() if c in self.boolc}
            if name == "show" and len(args) == 1 and g.is_boolish(args[0], self.mi, set(env), lb, g.boolfun):
                a = self.atomic(args[0], env)
                t = self.tmp()
                self.emit("%s = bi_show_bool(%s);" % (t, a))
                return self.ret(t, tail)
            r = g.prog.resolve(self.mi, name) if name != "args" else None
            if r is not None:
                mi, d = r
                n = len(d[2])
                cn = g.need(mi, d)
                if n == 0:
                    t = self.tmp()
                    self.emit("%s = %s();" % (t, cn))
                    xs = [self.atomic(a, env) for a in args]
                    return self.ret(self.call_closure(t, xs), tail)
                if len(args) < n:
                    raise TransError("%s: '%s' takes %d arguments, called with %d" % (self.name, name, n, len(args)))
                xs = [self.atomic(a, env) for a in args[:n]]
                if tail and len(args) == n and self.self_tail and cn == self.self_tail[0]:
                    ps = self.self_tail[1]
                    tmps = []
                    for x in xs:
                        if x in ps or not is_pure_c(x):
                            t = self.tmp()
                            self.emit("%s = %s;" % (t, x))
                            tmps.append(t)
                        else:
                            tmps.append(x)
                    for p, x in zip(ps, tmps):
                        if p != x:
                            self.emit("%s = %s;" % (p, x))
                    self.emit("goto top;")
                    return None
                t = self.tmp()
                self.emit("%s = %s(%s);" % (t, cn, ", ".join(xs)))
                if len(args) > n:
                    ys = [self.atomic(a, env) for a in args[n:]]
                    t = self.call_closure(t, ys)
                return self.ret(t, tail)
            if name in g.prog.foreigns:
                params, ret = g.prog.foreigns[name]
                xs = [self.atomic(a, env) for a in args]
                if len(xs) != len(params):
                    raise TransError("foreign %s takes %d arguments" % (name, len(params)))
                t = self.tmp()
                self.emit("%s = %s;" % (t, self.ffi_expr(name, xs)))
                return self.ret(t, tail)
            if name in BUILTINS:
                ar, cf = BUILTINS[name]
                if ar is None:
                    t = self.tmp()
                    self.emit("%s = %s();" % (t, cf))
                    xs = [self.atomic(a, env) for a in args]
                    return self.ret(self.call_closure(t, xs), tail)
                if len(args) != ar:
                    raise TransError("%s: builtin '%s' takes %d arguments, called with %d" % (self.name, name, ar, len(args)))
                xs = [self.atomic(a, env) for a in args]
                if cf is None:
                    return self.ret(xs[0], tail)
                t = self.tmp()
                self.emit("%s = %s(%s);" % (t, cf, ", ".join(xs)))
                return self.ret(t, tail)
            raise TransError("%s: '%s' is not defined (in %s)" % (g.prog.modules[self.mi].path, name, self.name))
        if f[0] == "ctor" and f[1] not in env:
            c = f[1]
            if c not in g.prog.types:
                raise TransError("unknown constructor " + c)
            cid, ar = g.prog.types[c]
            xs = [self.atomic(a, env) for a in args]
            if len(xs) == ar:
                t = self.tmp()
                self.emit("%s = rt_adt(%d, %d, %s);" % (t, cid, ar, ", ".join(xs)))
                return self.ret(t, tail)
            if len(xs) < ar:
                # a constructor given fewer fields is a function of the rest
                rest = ar - len(xs)
                g.lam_count += 1
                lname = "ctorp%d" % g.lam_count
                sig = "static V %s(V self%s)" % (lname, "".join(", V p_%d" % i for i in range(rest)))
                g.protos.append(sig + ";")
                fields = ["CLO_CAP(self, %d)" % i for i in range(len(xs))] + ["p_%d" % i for i in range(rest)]
                g.out_funcs.append(sig + " {\n  return rt_adt(%d, %d, %s);\n}\n" % (cid, ar, ", ".join(fields)))
                t = self.tmp()
                self.emit("%s = rt_clo((void *)%s, %d, %d);" % (t, lname, rest, len(xs)))
                for i, x in enumerate(xs):
                    self.emit("CLO_CAP(%s, %d) = %s;" % (t, i, x))
                return self.ret(t, tail)
            raise TransError("constructor %s given too many fields" % c)
        if f[0] == "lam":
            params, body = f[1], f[2]
            while body[0] == "lam":
                params = params + body[1]
                body = body[2]
            if len(params) == len(args):
                # a lambda applied where it is written is its body with the arguments bound
                xs = [self.atomic(a, env) for a in args]
                env2 = dict(env)
                for p, x in zip(params, xs):
                    if p != "_":
                        c = self.tmp("v_%s_" % cident(p))
                        self.emit("%s = %s;" % (c, x))
                        env2[p] = c
                return self.compile(body, env2, tail)
        fv = self.atomic(f, env)
        xs = [self.atomic(a, env) for a in args]
        return self.ret(self.call_closure(fv, xs), tail)

    def compile_match(self, e, env, tail):
        s = self.atomic(e[1], env)
        g = self.g
        r = None if tail else self.tmp()
        self.emit("do {")
        self.ind += 1
        for pat, guard, body in e[2]:
            pk = pat[0]
            env2 = dict(env)
            binds = []
            if pk == "pint":
                cond = "%s == %s" % (s, tagged(pat[1]))
            elif pk == "pbool":
                cond = "%s == %s" % (s, tagged(pat[1]))
            elif pk == "pstr":
                cond = "rt_streq(%s, %s)" % (s, c_string(pat[1]))
            elif pk == "pwild":
                cond = None
            elif pk == "pvar":
                cond = None
                binds.append((pat[1], s))
            elif pk == "pctor":
                if pat[1] not in g.prog.types:
                    raise TransError("unknown constructor in a pattern: " + pat[1])
                cid, ar = g.prog.types[pat[1]]
                if len(pat[2]) > ar:
                    raise TransError("pattern %s binds more fields than it has" % pat[1])
                cond = "ISOBJ(%s) && OTYPE(%s) == T_ADT && FLD(%s, 0) == %d" % (s, s, s, cid)
                for i, b in enumerate(pat[2]):
                    if b != "_":
                        binds.append((b, "FLD(%s, %d)" % (s, i + 1)))
            elif pk == "ptup":
                cond = None
                for i, b in enumerate(pat[1]):
                    if b != "_":
                        binds.append((b, "FLD(%s, %d)" % (s, i)))
            else:
                raise TransError("pattern " + pk)
            self.emit("if (%s) {" % (cond or "1"))
            self.ind += 1
            bb = g.bool_binders(pat)
            for n, x in binds:
                c = self.tmp("v_%s_" % cident(n))
                self.emit("%s = %s;" % (c, x))
                env2[n] = c
                if n in bb:
                    self.boolc.add(c)
            if guard is not None:
                gv = self.compile(guard, env2)
                self.emit("if (TRUTHY(%s)) {" % gv)
                self.ind += 1
            v = self.compile(body, env2, tail)
            if not tail:
                self.emit("%s = %s;" % (r, v))
            self.emit("break;")
            if guard is not None:
                self.ind -= 1
                self.emit("}")
            self.ind -= 1
            self.emit("}")
        self.emit("bi_trap_nomatch(%s);" % c_string(self.name.encode()))
        self.ind -= 1
        self.emit("} while (0);")
        return r


def is_pure_c(v):
    """a C expression that is a variable or a constant: reading it twice is the same"""
    if v is None:
        return True
    if v.startswith("((V)") or v in ("VTRUE", "VFALSE", "rt_nil"):
        return True
    return v.replace("_", "").isalnum()


def main():
    argv = sys.argv[1:]
    root = "."
    if "--root" in argv:
        i = argv.index("--root")
        root = argv[i + 1]
        del argv[i:i + 2]
    src, out = argv
    prog = Program(src, root)
    gen = Gen(prog)
    entry = gen.gen_all(0)
    text = gen.emit_c(entry)
    with open(out, "w") as f:
        f.write(text)
    # every label of a linked file is visible to the program, as Rail's assembler has it
    names = []
    for i, lp in enumerate(prog.links):
        with open(lp) as f:
            body = f.read()
        labels = []
        for line in body.split("\n"):
            t = line.strip()
            if t.endswith(":") and t.startswith("_") and " " not in t:
                labels.append(t[:-1])
        cp = "%s.link%d.s" % (out, i)
        with open(cp, "w") as f:
            f.write("".join(".globl %s\n" % lb for lb in labels) + body)
        names.append(cp)
    with open(out + ".links", "w") as f:
        f.write("".join(p + "\n" for p in names))


if __name__ == "__main__":
    sys.setrecursionlimit(1000000)
    threading.stack_size(1 << 29)
    result = []

    def run():
        try:
            main()
            result.append(0)
        except (TransError, railparse.ParseError) as ex:
            print("rail2c: " + str(ex), file=sys.stderr)
            result.append(1)

    t = threading.Thread(target=run)
    t.start()
    t.join()
    sys.exit(result[0] if result else 2)
