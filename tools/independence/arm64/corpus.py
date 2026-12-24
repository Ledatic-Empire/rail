# ruff: noqa: UP031
"""Build the sample of Rail programs whose instructions the model is held to.

    python3 corpus.py --rail ./rail_native OUTDIR     (run from the repository root)

Writes OUTDIR/<name> (the binary) and OUTDIR/<name>.s (`rail_native asm`) for:
  * every `run_test "name" "source" ...` program of the suite in tools/compile.rail,
  * every program under examples/, tools/test/, tools/fuzz/known/, tools/verify/, tools/attest/,
  * a two-line program importing each stdlib module (`import "stdlib/m.rail"`, `main = 0`).
A program the compiler refuses (some suite programs exist to be refused) is skipped and named.
The self-compile is not built here (about 10 GB at its peak on an M4 Pro): add it with
`rail_native --out-prefix OUTDIR/self self`, which writes OUTDIR/self and OUTDIR/self.s.
"""
import argparse
import glob
import os
import re
import subprocess
import sys


def rail_literal(s, i):
    assert s[i] == '"'
    i += 1
    b = []
    while s[i] != '"':
        if s[i] == '\\':
            c = s[i + 1]
            b.append({'n': '\n', 't': '\t', '"': '"', '\\': '\\', 'r': '\r', '0': '\0'}.get(c, '\\' + c))
            i += 2
        else:
            b.append(s[i])
            i += 1
    return ''.join(b), i + 1


def suite_sources(path):
    with open(path, encoding='latin-1') as f:
        src = f.read()
    out = []
    for m in re.finditer(r'run_test "', src):
        try:
            name, j = rail_literal(src, m.end() - 1)
            while src[j] == ' ':
                j += 1
            if src[j] != '"':
                continue
            body, _ = rail_literal(src, j)
        except (AssertionError, IndexError):
            continue
        out.append(('suite_%03d_%s' % (len(out) + 1, re.sub(r'\W', '_', name)[:40]), body))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rail', default='./rail_native')
    ap.add_argument('--quick', action='store_true',
                    help='only the suite programs that link a .s kernel (the rare forms) and examples/')
    ap.add_argument('out')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    srcdir = os.path.join(a.out, 'src')
    os.makedirs(srcdir, exist_ok=True)
    progs = []
    for name, body in suite_sources('tools/compile.rail'):
        if a.quick and 'link "' not in body:
            continue
        p = os.path.join(srcdir, name + '.rail')
        with open(p, 'w', encoding='latin-1') as f:
            f.write(body)
        progs.append((name, p))
    pats = ('examples/*.rail', 'tools/test/*.rail', 'tools/test/*/*.rail', 'tools/fuzz/known/*.rail',
            'tools/verify/*.rail', 'tools/attest/*.rail')
    for pat in pats[:1] if a.quick else pats:
        for p in sorted(glob.glob(pat)):
            progs.append(('tree_' + p.replace('/', '_')[:-5], p))
    for p in [] if a.quick else sorted(glob.glob('stdlib/*.rail')):
        name = 'std_' + os.path.basename(p)[:-5]
        w = os.path.join(srcdir, name + '.rail')
        with open(w, 'w') as f:
            f.write('import "stdlib/%s"\nmain = 0\n' % os.path.basename(p))
        progs.append((name, w))
    built = 0
    for name, p in progs:
        prefix = os.path.join(a.out, name)
        ok = True
        for cmd in ([a.rail, '--out-prefix', prefix, 'asm', p], [a.rail, '--out-prefix', prefix, p]):
            try:
                r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=120, check=False)
                ok = ok and r.returncode == 0
            except subprocess.TimeoutExpired:
                ok = False
        if ok and os.path.exists(prefix) and os.path.exists(prefix + '.s'):
            built += 1
        else:
            for x in (prefix, prefix + '.s'):
                if os.path.exists(x):
                    os.remove(x)
            print('skip %s (the compiler refused it)' % name)
    print('corpus: %d programs built of %d in %s' % (built, len(progs), a.out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
