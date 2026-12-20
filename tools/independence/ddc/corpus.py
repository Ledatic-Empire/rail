#!/usr/bin/env python3
"""corpus.py: run the suite's own programs through the DDC translator.

Every `run_test "name" "source" "expected"` in tools/compile.rail whose three arguments are string
literals is a program with its expected output. Each is translated by rail2c.py, built by clang
with rt.c, run from the repository root, and judged the way the suite judges (stdout with its
trailing newlines removed, or the exit status when stdout is empty).

The literal cases leave some of the documented semantics unexercised (no literal case divides a
negative number), so the probe programs in PROBES, each with its committed expected output, are
judged too. `--probes` runs only those; `--seed FILE` also compiles each probe with FILE (a Rail
compiler) and judges that binary against the same expected output, so an expected file that no
longer says what the seed does is a failure rather than a stale oracle.

Each program runs under an alarm of DDC_CORPUS_ALARM seconds (default 60).

A case name that occurs more than once in the suite is numbered from its second occurrence
(`fact#2`).

Usage: corpus.py [--jobs N] [--only NAME[,NAME...]] [--keep DIR] [--probes] [--seed FILE]
                 [--root DIR]   (the tree whose compile.rail and probes are read; default: this one)
                 [--known FILE] (default: corpus.known beside this file)
Exit 0 when the cases that do not agree are exactly the ones FILE lists (restricted to the cases
run): a case that newly disagrees, or a listed case that now agrees, exits 1. A probe must always
agree: a probe that disagrees is new whatever FILE says. ddc_gate.sh runs `corpus.py` before stage 1
and `corpus.py --probes --seed SEED` only after its verdict, so the seed it judges never runs first.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(REPO)
sys.path.insert(0, HERE)
import railparse  # noqa: E402

# Seconds each program may run before SIGALRM ends it (it then disagrees, exit 142); a loaded machine
# can raise it.
ALARM = int(os.environ.get("DDC_CORPUS_ALARM", "60"))

# Programs with a committed expected output (stdout, trailing newlines removed).
PROBES = [
    ("tools/verify/numerics_probe.rail", "tools/verify/numerics_probe.expected"),
]


def probe_cases():
    out = []
    for prog, exp in PROBES:
        with open(os.path.join(REPO, prog), "rb") as f:
            src = f.read()
        with open(os.path.join(REPO, exp), "rb") as f:
            expected = chomp(f.read().decode("latin-1"))
        out.append(("probe:" + os.path.basename(prog), src, expected))
    return out


def cases():
    decls = railparse.parse_file(os.path.join(REPO, "tools/compile.rail"))
    out = []

    def walk(e):
        if isinstance(e, tuple):
            if e and e[0] == "app" and e[1][0] == "var" and e[1][1] == "run_test" and len(e[2]) == 3:
                a = e[2]
                if all(x[0] == "str" for x in a):
                    out.append((a[0][1].decode(), a[1][1], a[2][1].decode("latin-1")))
            for x in e:
                walk(x)
        elif isinstance(e, list):
            for x in e:
                walk(x)

    for d in decls:
        walk(d)
    seen = {}
    numbered = []
    for name, src, expected in out:
        seen[name] = seen.get(name, 0) + 1
        numbered.append((name if seen[name] == 1 else "%s#%d" % (name, seen[name]), src, expected))
    return numbered


def read_known(path):
    known = set()
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                verdict, name = line.split(None, 1)
                known.add((verdict, name))
    return known


def chomp(s):
    lines = s.split("\n")
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def run_case(case, work, seed=None):
    name, src, expected = case
    d = tempfile.mkdtemp(prefix="c_", dir=work)
    p = os.path.join(d, "test.rail")
    with open(p, "wb") as f:
        f.write(src)
    exe = os.path.join(d, "test")
    if seed:
        name = name + " (seed)"
        r = subprocess.run([seed, "--out-prefix", exe, p], cwd=REPO, capture_output=True,
                           timeout=300, stdin=subprocess.DEVNULL)
        if r.returncode != 0 or not os.path.isfile(exe):
            return (name, "COMPILE", r.stdout.decode("latin-1")[-400:])
    else:
        r = subprocess.run(["bash", os.path.join(HERE, "railc.sh"), p, exe, REPO], cwd=REPO,
                           capture_output=True, timeout=300)
        if r.returncode != 0:
            return (name, "TRANSLATE", r.stderr.decode("latin-1")[-400:])
    try:
        r = subprocess.run("perl -e 'alarm %d; exec @ARGV' -- %s > %s.out 2>&1; echo $?" % (ALARM, exe, exe),
                           shell=True, cwd=REPO, capture_output=True, timeout=ALARM + 60, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return (name, "TIMEOUT", "")
    code = r.stdout.decode().strip()
    with open(exe + ".out", "rb") as f:
        stdout = chomp(f.read().decode("latin-1"))
    actual = code if stdout == "" else stdout
    crashed = stdout != "" and int(code) >= 128
    if not crashed and actual == expected:
        return (name, "PASS", "")
    a, e = actual.split("\n"), expected.split("\n")
    i = next((k for k in range(min(len(a), len(e))) if a[k] != e[k]), min(len(a), len(e)))
    where = "line %d: got [%s] expected [%s]; " % (i + 1, a[i] if i < len(a) else "", e[i] if i < len(e) else "")
    return (name, "FAIL", where + "got [%s] exit %s expected [%s]" % (actual[-300:], code, expected[-300:]))


def main():
    argv = sys.argv[1:]
    jobs = min(4, os.cpu_count() or 1)
    known_path = os.path.join(HERE, "corpus.known")
    only = None
    keep = None
    probes_only = False
    seed = None
    while argv:
        a = argv.pop(0)
        if a == "--jobs":
            jobs = int(argv.pop(0))
        elif a == "--only":
            only = set(argv.pop(0).split(","))
        elif a == "--keep":
            keep = argv.pop(0)
        elif a == "--probes":
            probes_only = True
        elif a == "--seed":
            seed = os.path.abspath(argv.pop(0))
        elif a == "--known":
            known_path = argv.pop(0)
        elif a == "--root":
            global REPO
            REPO = os.path.abspath(argv.pop(0))
        else:
            print("corpus: unknown option %s" % a, file=sys.stderr)
            return 2
    cs = probe_cases() if probes_only else cases() + probe_cases()
    if only:
        cs = [c for c in cs if c[0] in only]
    jobs_list = [(c, None) for c in cs]
    if seed:
        jobs_list += [(c, seed) for c in probe_cases() if not only or c[0] in only]
    work = keep or tempfile.mkdtemp(prefix="ddc_corpus_")
    os.makedirs(work, exist_ok=True)
    with ThreadPoolExecutor(jobs) as ex:
        results = list(ex.map(lambda j: run_case(j[0], work, j[1]), jobs_list))
    # A partial run (--only, --probes) is held to the listed cases it ran; a full run to all of them,
    # so a listed case that left the suite is stale.
    known = read_known(known_path)
    if only or probes_only:
        run_names = set(name for name, _, _ in results)
        known = set(k for k in known if k[1] in run_names)
    npass = 0
    disagree = set()
    for name, verdict, detail in results:
        if verdict == "PASS":
            npass += 1
            if name.startswith("probe:"):
                print("PASS     %s" % name)
        else:
            disagree.add((verdict, name))
            tag = "" if (verdict, name) in known else " (not in %s)" % os.path.basename(known_path)
            print("%-8s %s%s: %s" % (verdict, name, tag, detail.replace("\n", "\\n")))
    print("corpus: %d/%d agree" % (npass, len(results)))
    new = sorted((disagree - known) | set(k for k in disagree if k[1].startswith("probe:")),
                 key=lambda k: k[1])
    fixed = sorted(known - disagree, key=lambda k: k[1])
    for verdict, name in new:
        print("NEW      %s %s: disagrees and %s" % (
            verdict, name, "is a probe, which must always agree" if name.startswith("probe:")
            else "is not listed in " + known_path))
    passed = set(name for name, verdict, _ in results if verdict == "PASS")
    for verdict, name in fixed:
        print("STALE    %s %s: listed in %s but %s" % (
            verdict, name, known_path, "agrees now" if name in passed
            else "disagrees another way" if name in set(r[0] for r in results) else "is not in the suite"))
    ok = not new and not fixed
    print("corpus: %s (%d known disagreements, %d new, %d stale)" % (
        "as known" if ok else "NOT as known", len(known), len(new), len(fixed)))
    if not keep:
        shutil.rmtree(work, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.setrecursionlimit(1000000)
    threading.stack_size(1 << 29)
    rc = []
    t = threading.Thread(target=lambda: rc.append(main()))
    t.start()
    t.join()
    sys.exit(rc[0] if rc else 2)
