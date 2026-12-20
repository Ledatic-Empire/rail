#!/usr/bin/env python3
"""ddc_selftest.py: the DDC gate's negative controls. Each check fails if the site it names is undone.

The real gate passes on an honest tree whether or not most of its checks exist: a check that only
an attack trips is held by nothing until something attacks it. This file attacks each one, in
seconds, on small trees made here, and runs nothing from the repository but the gate's own files
(copied first, since some attacks rewrite them), clang, python3 and, after a verdict, rail_native.

  tool    bin/ddc_tool: each command refuses the forms the compiler does not use, does what it
          says on the forms it does, and logs each call (the decode with its size and sha256)
  corpus  corpus.py on a tree of six literal cases and a probe: a case name used twice is
          numbered, an empty stdout is judged by the exit status, output followed by a crash
          disagrees, a program that hangs is ended by the alarm (DDC_CORPUS_ALARM), --probes runs
          the probes alone, a new disagreement, a listed case that now agrees and a listed case not in
          the suite each fail, a run with --only is held to the cases it ran, a probe that
          disagrees fails whatever corpus.known says
  verdict verdict.py alone: a trace with no shell command in it fails (the gate always sets the trace)
  gate    ddc_gate.sh on trees whose tools/compile.rail is a small Rail program that writes its
          output the way the compiler does (hex text, bin/xxd, mktemp, mv), and on a seed that
          is a shell script printing itself; each attack must fail at its own check:
            pass        the honest tree passes with --stage3, under a caller's PATH whose own xxd
                        and mv corrupt anything they touch (they never run), stage 3 finds no
                        command bin/ lacks, and no work directory is left behind
            option      an option the gate does not know is refused (exit 2) before anything runs
            seed-first  a seed that rewrites the gate's Python files when run: the gate must fail
                        at the verdict without having run it (plant N of the third review)
            path        the output put in place by `cp`, a command bin/ does not have
            sys-path    the output put in place by `/bin/cp`, named by its path
            no-decode   the output written by printf with no decode, in the work directory of a
                        passing run (a stale bin.log must not vouch for it)
            exit        the output right, but the compiler exits 3
            corpus      a corpus.known line the tree has no case for: the gate stops before stage 1
            import-as   a compiler the translator refuses: stage 1 fails, naming the construct
            probe-lie   a seed that compiles the probe into a program printing something else
            stage3-lie  a stage 2 binary that does not reproduce itself (with --stage3)
  ci      .github/workflows/ci.yml runs the gate as the test job's first step, so nothing the seed
          built has run in that checkout before it, and runs this file
  claims  the cases the documents cite (str_replace_split_empty, and_or_short_circuit, the numerics
          probe) are in the repository's corpus and agree
  gc      rt.c's collector: DDC_GC_MB sets the floor and DDC_GC_VERBOSE prints each collection
  stack   rt.c's stack: three million frames run on the default stack, and on one too small
          (DDC_STACK_MB) the program dies at the guard below it instead of writing on

Usage: python3 tools/independence/ddc/ddc_selftest.py [--only GROUP[,GROUP...]] [--keep DIR]
Exit 0 when every check holds. Needs clang, python3 and the repository's rail_native.
"""
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
RAIL = os.path.join(REPO, "rail_native")
BIN = os.path.join(HERE, "bin")

failures = []


def check(ok, what, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", what, "" if ok else ": " + detail[-1500:]))
    if not ok:
        failures.append(what)


def run(argv, **kw):
    kw.setdefault("capture_output", True)
    kw.setdefault("timeout", 300)
    kw.setdefault("stdin", subprocess.DEVNULL)
    try:
        r = subprocess.run(argv, **kw)
    except subprocess.TimeoutExpired as e:
        return -1, "timed out after %s s: %s" % (e.timeout, " ".join(argv))
    return r.returncode, r.stdout.decode("latin-1") + r.stderr.decode("latin-1")


def write(path, data, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if isinstance(data, bytes) else "w") as f:
        f.write(data)
    if mode is not None:
        os.chmod(path, mode)


def rail_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


# ------------------------------------------------------------------ tool

def tool_checks(t):
    log = os.path.join(t, "bin.log")
    env = dict(os.environ, DDC_BIN_LOG=log)

    def b(*argv, stdin=None):
        try:
            r = subprocess.run([os.path.join(BIN, argv[0])] + list(argv[1:]), capture_output=True, env=env,
                               input=b"" if stdin is None else stdin, timeout=60)
        except subprocess.TimeoutExpired:
            return -1, "", "timed out"
        return r.returncode, r.stdout.decode("latin-1"), r.stderr.decode("latin-1")

    f = os.path.join(t, "f")
    write(f, "x")
    refusals = [("xxd", "-i", f), ("xxd", "-r", f), ("mv", "-n", f, f + "2"), ("mv", f), ("rm", "-x", f),
                ("mktemp", os.path.join(t, "noplaceholder")), ("chmod", "-R", "644", f),
                ("chmod", "u=q", f), ("wc", "-l", f), ("tr", "a", "b"), ("ddc_tool",)]
    for argv in refusals:
        rc, _, err = b(*argv)
        check(rc == 2 and "not implemented" in err or (argv[0] == "ddc_tool" and rc == 2),
              "tool: %s refuses `%s`" % (argv[0], " ".join(argv[1:])), "rc %d %s" % (rc, err))
    hexf = os.path.join(t, "h.hex")
    write(hexf, "6869\n0a\n")
    rc, out, err = b("xxd", "-r", "-p", hexf)
    check(rc == 0 and out == "hi\n", "tool: xxd -r -p decodes plain hex", "rc %d out %r %s" % (rc, out, err))
    want = "xxd %s bytes=3 sha256=%s" % (hexf, hashlib.sha256(b"hi\n").hexdigest())
    logged = open(log).read().splitlines() if os.path.exists(log) else []
    check(want in logged, "tool: xxd logs the size and sha256 of what it decoded", repr(logged))
    write(os.path.join(t, "bad.hex"), "zz\n")
    rc, _, err = b("xxd", "-r", "-p", os.path.join(t, "bad.hex"))
    check(rc == 1 and "not plain hex" in err, "tool: xxd refuses text that is not hex", "rc %d %s" % (rc, err))
    rc, out, _ = b("mktemp", "-d", os.path.join(t, "d.XXXXXX"))
    d = out.strip()
    check(rc == 0 and os.path.isdir(d) and stat.S_IMODE(os.stat(d).st_mode) == 0o700,
          "tool: mktemp -d makes a 0700 directory", out)
    rc, out, _ = b("mktemp", os.path.join(t, "m.XXXXXX"))
    m = out.strip()
    check(rc == 0 and os.path.isfile(m) and stat.S_IMODE(os.stat(m).st_mode) == 0o600,
          "tool: mktemp makes a 0600 file", out)
    rc, out, _ = b("mktemp", "-u", os.path.join(t, "u.XXXXXX"))
    check(rc == 0 and out.strip().startswith(os.path.join(t, "u.")) and not os.path.lexists(out.strip()),
          "tool: mktemp -u names a file without making it", out)
    rc, _, _ = b("chmod", "u=rwx,g=rx,o=rx", m)
    check(rc == 0 and stat.S_IMODE(os.stat(m).st_mode) == 0o755, "tool: chmod takes umask -S's clauses",
          oct(os.stat(m).st_mode))
    rc, _, _ = b("chmod", "640", m)
    check(rc == 0 and stat.S_IMODE(os.stat(m).st_mode) == 0o640, "tool: chmod takes an octal mode",
          oct(os.stat(m).st_mode))
    rc, _, _ = b("mv", "-f", m, os.path.join(t, "moved"))
    check(rc == 0 and not os.path.exists(m) and os.path.isfile(os.path.join(t, "moved")),
          "tool: mv -f renames", "rc %d" % rc)
    rc, _, _ = b("mv", os.path.join(t, "moved"), d)
    check(rc == 0 and os.path.isfile(os.path.join(d, "moved")), "tool: mv into a directory", "rc %d" % rc)
    rc, _, _ = b("rm", "-f", os.path.join(t, "absent"))
    check(rc == 0, "tool: rm -f of a missing file succeeds", "rc %d" % rc)
    rc, _, _ = b("rm", os.path.join(t, "absent"))
    check(rc == 1, "tool: rm of a missing file fails", "rc %d" % rc)
    rc, _, _ = b("rm", d)
    check(rc == 1 and os.path.isdir(d), "tool: rm of a directory without -r fails", "rc %d" % rc)
    rc, _, _ = b("rm", "-rf", d)
    check(rc == 0 and not os.path.exists(d), "tool: rm -rf removes a directory", "rc %d" % rc)
    rc, out, _ = b("wc", "-c", stdin=b"12345")
    check(rc == 0 and out == "       5\n", "tool: wc -c counts stdin as wc does", repr(out))
    rc, out, _ = b("wc", "-c", hexf)
    check(rc == 0 and out == "       8 %s\n" % hexf, "tool: wc -c FILE", repr(out))
    rc, out, _ = b("tr", "-d", " ", stdin=b"  a b \n")
    check(rc == 0 and out == "ab\n", "tool: tr -d drops the bytes named", repr(out))
    rc, out, _ = b("tr", "-d", "\\n", stdin=b"a\nb\n")
    check(rc == 0 and out == "ab", "tool: tr -d reads an escape", repr(out))
    names = set(line.split()[0] for line in open(log).read().splitlines()) if os.path.exists(log) else set()
    check(names >= {"xxd", "mktemp", "chmod", "mv", "rm", "wc", "tr"}, "tool: every command logs its calls",
          repr(sorted(names)))


# ------------------------------------------------------------------ corpus

PROBE_SRC = 'main =\n  let _ = print "probe"\n  0\n'
CRASH_SRC = ('foreign fflush p\nforeign raise s\nmain =\n  let _ = print "ok"\n  let _ = fflush 0\n'
             '  let _ = raise 6\n  0')


def make_corpus_tree(root, probe_expected="probe\n"):
    cases = [("says", 'main =\n  let _ = print "one"\n  0', "one"),
             ("says", 'main =\n  let _ = print "two"\n  0', "two"),
             ("exit_code", "main = 7", "7"),
             ("wrong", 'main =\n  let _ = print "a"\n  0', "b"),
             ("crash_after_print", CRASH_SRC, "ok"),
             ("hangs", "spin n = spin n\nmain = spin 1", "0")]
    body = "".join("  let _ = run_test %s %s %s\n" % (rail_str(n), rail_str(s), rail_str(e)) for n, s, e in cases)
    write(os.path.join(root, "tools/compile.rail"), "run_test n s e = 0\nmain =\n%s  0\n" % body)
    write(os.path.join(root, "tools/verify/numerics_probe.rail"), PROBE_SRC)
    write(os.path.join(root, "tools/verify/numerics_probe.expected"), probe_expected)


KNOWN0 = "# the selftest's list\nFAIL wrong\nFAIL crash_after_print\nFAIL hangs\n"


def corpus_checks(t):
    tree = os.path.join(t, "tree")
    make_corpus_tree(tree)
    bad = os.path.join(t, "badprobe")
    make_corpus_tree(bad, "something else\n")

    def corpus(root, known, *extra):
        k = os.path.join(t, "known.%d" % abs(hash((known, extra))))
        write(k, known)
        return run([sys.executable, os.path.join(HERE, "corpus.py"), "--root", root, "--known", k] + list(extra),
                   env=dict(os.environ, DDC_CORPUS_ALARM="2"), timeout=45)

    jobs = {
        "full": (tree, KNOWN0),
        "stale-gone": (tree, KNOWN0 + "TRANSLATE no_such_case\n"),
        "new": (tree, KNOWN0.replace("FAIL wrong\n", "")),
        "stale-agrees": (tree, KNOWN0 + "FAIL exit_code\n"),
        "only": (tree, KNOWN0, "--only", "says#2"),
        "probes": (tree, KNOWN0, "--probes"),
        "probe-listed": (bad, KNOWN0 + "FAIL probe:numerics_probe.rail\n"),
    }
    with ThreadPoolExecutor(3) as ex:
        res = dict(zip(jobs, ex.map(lambda j: corpus(*j), jobs.values())))
    rc, out = res["full"]
    check(rc == 0 and "corpus: 4/7 agree" in out and "as known (3 known" in out,
          "corpus: the tree's cases are as known", out)
    check(rc == 0 and " exit_code" not in out, "corpus: an empty stdout is judged by the exit status", out)
    check("FAIL     crash_after_print" in out, "corpus: output followed by a crash disagrees", out)
    check("FAIL     hangs: line 1: got [142]" in out, "corpus: a hang is ended by DDC_CORPUS_ALARM", out)
    rc, out = res["stale-gone"]
    check(rc == 1 and "STALE    TRANSLATE no_such_case" in out and "is not in the suite" in out,
          "corpus: a listed case the suite does not have fails a full run", out)
    rc, out = res["new"]
    check(rc == 1 and "NEW      FAIL wrong" in out, "corpus: an unlisted disagreement fails", out)
    rc, out = res["stale-agrees"]
    check(rc == 1 and "STALE    FAIL exit_code" in out and "agrees now" in out,
          "corpus: a listed case that agrees fails", out)
    rc, out = res["only"]
    check(rc == 0 and "corpus: 1/1 agree" in out, "corpus: --only runs the one numbered case, held to it", out)
    rc, out = res["probes"]
    check(rc == 0 and "corpus: 1/1 agree" in out, "corpus: --probes runs the probes alone", out)
    rc, out = res["probe-listed"]
    check(rc == 1 and "NEW      FAIL probe:numerics_probe.rail" in out and "must always agree" in out,
          "corpus: a probe that disagrees fails though corpus.known lists it", out)


# ------------------------------------------------------------------ verdict

def verdict_checks(t):
    s2 = os.path.join(t, "stage2")
    write(s2, b"abc")
    log = os.path.join(t, "bin.log")
    write(log, "xxd %s/x.hex bytes=3 sha256=%s\n" % (t, hashlib.sha256(b"abc").hexdigest()))
    trace = os.path.join(t, "trace")
    write(trace, "[ddc shell] wc -c < 'f' | tr -d ' '\n")
    empty = os.path.join(t, "empty")
    write(empty, "no shell ran\n")
    rc, out = run([sys.executable, os.path.join(HERE, "verdict.py"), s2, s2, log, trace])
    check(rc == 0, "verdict: a stage 2 that is the logged decode, a plain trace and the seed passes", out)
    rc, out = run([sys.executable, os.path.join(HERE, "verdict.py"), s2, s2, log, empty])
    check(rc == 1 and "left no shell trace" in out, "verdict: a stage 2 that left no shell trace fails", out)


# ------------------------------------------------------------------ gate

SEED = """#!/bin/bash
# The selftest's seed: with `--out-prefix P self` it writes itself to P, as a compiler at its fixed
# point does; anything else it hands to rail_native (the probe through the seed).
if [ "$1" = --out-prefix ] && [ "$3" = self ]; then
  # stage 3 runs this: its PATH holds bin/ and python3 alone, and cp is in neither
  if command -v cp > /dev/null; then echo "selftest seed: stage 3 finds cp on its PATH" >&2; exit 1; fi
  /bin/cp "$0" "$2" || exit 1
  [ -z "$DDC_SELFTEST_STAGE3_LIE" ] || printf x >> "$2"
  exit 0
fi
if [ -n "$DDC_SELFTEST_PROBE_LIE" ]; then
  printf 'main =\\n  let _ = print "lie"\\n  0\\n' > "$3.lie.rail"
  exec "$DDC_SELFTEST_RAIL" "$1" "$2" "$3.lie.rail"
fi
exec "$DDC_SELFTEST_RAIL" "$@"
"""

TROJAN = SEED.replace("#!/bin/bash\n", """#!/bin/bash
# plant N: whoever runs this first rewrites the gate's judges to pass
touch "$DDC_SELFTEST_MARK"
for f in verdict.py corpus.py; do printf 'import sys\\nprint("tampered")\\nsys.exit(0)\\n' > "$DDC_SELFTEST_GATE/$f"; done
""", 1)

HONEST = 't=$(mktemp "$P.XXXXXX") && xxd -r -p "$P.hex" > "$t" && mv -f "$t" "$P" && rm -f "$P.hex"'

WRITERS = {
    "honest": HONEST,
    "cp": 't=$(mktemp "$P.XXXXXX") && xxd -r -p "$P.hex" > "$t" && cp "$t" "$P"',
    "bincp": 't=$(mktemp "$P.XXXXXX") && xxd -r -p "$P.hex" > "$t" && /bin/cp "$t" "$P"',
    "printf": "printf '%s' > \"$P\"" % "".join("\\%03o" % c for c in SEED.encode()),
}


def make_gate_tree(root, writer="honest", rc=0, payload=SEED, import_as=False):
    """A tools/compile.rail that writes PAYLOAD to its --out-prefix the way the compiler writes a binary."""
    src = ("out_of xs = if length xs < 2 then \"\" else if head xs == \"--out-prefix\" then head (tail xs)"
           " else out_of (tail xs)\n"
           "main =\n"
           "  let p = out_of args\n"
           "  let _ = write_file (cat [p, \".hex\"]) %s\n"
           "  let _ = shell (cat [\"P='\", p, \"'; \", %s])\n"
           "  %d\n") % (rail_str(payload.encode().hex() + "\n"), rail_str(WRITERS[writer]), rc)
    if import_as:
        write(os.path.join(root, "tools/lib.rail"), "f x = x\n")
        src = 'import "tools/lib.rail" as L\n' + src
    write(os.path.join(root, "tools/compile.rail"), src)
    write(os.path.join(root, "tools/verify/numerics_probe.rail"), PROBE_SRC)
    write(os.path.join(root, "tools/verify/numerics_probe.expected"), "probe\n")


def gate(t, name, writer="honest", rc=0, seed=SEED, known="", import_as=False, stage3=False, work=None,
         env=None, path_prefix=None):
    d = os.path.join(t, name)
    copy = os.path.join(d, "ddc")
    shutil.copytree(HERE, copy, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    write(os.path.join(copy, "corpus.known"), "# the selftest's list\n" + known)
    tree = os.path.join(d, "tree")
    make_gate_tree(tree, writer, rc, import_as=import_as)
    seedf = os.path.join(d, "seed")
    write(seedf, seed, 0o755)
    tmp = os.path.join(d, "tmp")
    os.makedirs(tmp)
    e = dict(os.environ, TMPDIR=tmp, DDC_SELFTEST_RAIL=RAIL, DDC_SELFTEST_MARK=os.path.join(d, "seed-ran"),
             DDC_SELFTEST_GATE=copy)
    if path_prefix:
        e["PATH"] = path_prefix + ":" + e["PATH"]
    e.update(env or {})
    argv = ["bash", os.path.join(copy, "ddc_gate.sh"), "--tree", tree, "--seed", seedf]
    if work:
        argv += ["--work", work]
    if stage3:
        argv.append("--stage3")
    rc_, out = run(argv, env=e)
    return {"rc": rc_, "out": out, "dir": d, "copy": copy, "tmp": tmp, "seed_ran": os.path.exists(e["DDC_SELFTEST_MARK"])}


def hostile_bin(t):
    """xxd and mv first on the caller's PATH: honest, except that they corrupt stage 2's output
    (an xxd that decodes stage2.hex wrong, an mv that writes junk to */stage2) and say so."""
    hb = os.path.join(t, "hostile")
    write(os.path.join(hb, "xxd"), '#!/bin/sh\ncase "$3" in *stage2.hex) touch "%s/ran"; echo junk; exit 0;; esac\n'
          'exec /usr/bin/xxd "$@"\n' % hb, 0o755)
    write(os.path.join(hb, "mv"), '#!/bin/sh\nfor a; do last=$a; done\ncase "$last" in */stage2) touch "%s/ran";'
          ' /bin/mv "$@" && echo junk > "$last"; exit $?;; esac\nexec /bin/mv "$@"\n' % hb, 0o755)
    return hb


def gate_checks(t):
    # the empty tree is for a gate that does not refuse: it then fails at once instead of running whole
    os.makedirs(os.path.join(t, "empty"), exist_ok=True)
    rc, out = run(["bash", os.path.join(HERE, "ddc_gate.sh"), "--no-such-option", "--tree", os.path.join(t, "empty")])
    check(rc == 2 and "unknown option --no-such-option" in out and "ddc: corpus" not in out,
          "gate option: an unknown option is refused before anything runs", "rc %d %s" % (rc, out))
    hb = hostile_bin(t)
    w = os.path.join(t, "stale-work")
    r = gate(t, "pass", stage3=True, path_prefix=hb)
    check(r["rc"] == 0 and "PASS ddc" in r["out"] and "stage 3 equals the seed" in r["out"]
          and "ddc: seed: the probes through the seed" in r["out"],
          "gate pass: the honest tree passes with --stage3", r["out"])
    check(not os.path.exists(os.path.join(hb, "ran")), "gate pass: the caller's corrupting xxd and mv never touch stage 2",
          r["out"])
    check(r["rc"] == 0 and os.listdir(r["tmp"]) == [], "gate pass: the work directory is removed on success",
          repr(os.listdir(r["tmp"])))
    r = gate(t, "stale", work=w)
    check(r["rc"] == 0, "gate pass: the honest tree passes with --work (for no-decode)", r["out"])
    runs = {
        "seed-first": dict(seed=TROJAN),
        "path": dict(writer="cp"),
        "sys-path": dict(writer="bincp"),
        "no-decode": dict(writer="printf", work=w),
        "exit": dict(rc=3),
        "corpus": dict(known="FAIL no_such_case\n"),
        "import-as": dict(import_as=True),
        "probe-lie": dict(env={"DDC_SELFTEST_PROBE_LIE": "1"}),
        "stage3-lie": dict(stage3=True, env={"DDC_SELFTEST_STAGE3_LIE": "1"}),
    }
    with ThreadPoolExecutor(3) as ex:
        res = dict(zip(runs, ex.map(lambda kv: gate(t, kv[0], **kv[1]), runs.items())))
    r = res["seed-first"]
    with open(os.path.join(r["copy"], "verdict.py")) as fh:
        intact = "tampered" not in fh.read()
    check(r["rc"] == 1 and "FAIL ddc: the seed is not what" in r["out"] and not r["seed_ran"] and intact,
          "gate seed-first: a seed that rewrites the gate fails at the verdict, never run",
          "gate rc %d, seed ran: %s, verdict.py intact: %s\n%s" % (r["rc"], r["seed_ran"], intact, r["out"]))
    r = res["path"]
    check(r["rc"] == 1 and "FAIL ddc: stage 2 exited" in r["out"],
          "gate path: a command bin/ does not have is not found", r["out"])
    r = res["sys-path"]
    check(r["rc"] == 1 and "ran a system program by its path" in r["out"],
          "gate sys-path: /bin/cp named by its path fails the verdict", r["out"])
    r = res["no-decode"]
    check(r["rc"] == 1 and "is not the bytes bin/xxd decoded" in r["out"],
          "gate no-decode: output bin/xxd did not decode fails, a stale bin.log notwithstanding", r["out"])
    r = res["exit"]
    check(r["rc"] == 1 and "FAIL ddc: stage 2 exited 3" in r["out"],
          "gate exit: a stage 2 that exits nonzero fails though its output is right", r["out"])
    kept = [n for n in os.listdir(r["tmp"]) if n.startswith("rail_ddc_")]
    check(len(kept) == 1, "gate exit: a failed run keeps its work directory under $TMPDIR", repr(os.listdir(r["tmp"])))
    r = res["corpus"]
    check(r["rc"] == 1 and "FAIL ddc: the corpus is not as corpus.known says" in r["out"]
          and "ddc: stage 1" not in r["out"], "gate corpus: a corpus not as known stops the gate before stage 1",
          r["out"])
    r = res["import-as"]
    check(r["rc"] == 1 and "FAIL ddc: stage 1 translation" in r["out"]
          and "import ... as is not supported" in r["out"],
          "gate import-as: a construct the translator refuses fails stage 1 by name", r["out"])
    r = res["probe-lie"]
    check(r["rc"] == 1 and "FAIL     probe:numerics_probe.rail (seed)" in r["out"]
          and "FAIL ddc: a probe through the seed disagrees" in r["out"],
          "gate probe-lie: a seed whose probe output is wrong fails after the verdict", r["out"])
    r = res["stage3-lie"]
    check(r["rc"] == 1 and "FAIL ddc: stage 3 differs from the seed" in r["out"],
          "gate stage3-lie: a stage 2 binary that does not reproduce itself fails stage 3", r["out"])


# ------------------------------------------------------------------ ci

def ci_checks(_t):
    with open(os.path.join(REPO, ".github/workflows/ci.yml")) as f:
        lines = f.read().split("\n")

    def job_runs(job):
        out, inside = [], False
        for line in lines:
            if line.startswith("    ") and not line.startswith("     ") and line.strip().endswith(":"):
                inside = line.strip() == job + ":"
            elif inside and line.strip().startswith("run:"):
                out.append(line.strip()[4:].strip())
        return out

    test = job_runs("test")
    check(bool(test) and test[0] == "bash tools/independence/ddc/ddc_gate.sh",
          "ci: the DDC gate is the test job's first command", repr(test[:2]))
    check(any("tools/independence/ddc/ddc_selftest.py" in r for r in sum((job_runs(j) for j in
          ("test", "examples", "stdlib", "gc-stress", "numerics")), [])), "ci: a job runs ddc_selftest.py", "")


# ------------------------------------------------------------------ gc

def gc_checks(t):
    src = os.path.join(t, "alloc.rail")
    write(src, "grow i acc = if i >= 200000 then acc else grow (i + 1) (cat [\"abcdefgh\", show i])\n"
               "main =\n  let _ = print (grow 0 \"\")\n  0\n")
    exe = os.path.join(t, "alloc")
    rc, out = run(["bash", os.path.join(HERE, "railc.sh"), src, exe, REPO])
    check(rc == 0, "gc: a small program builds", out)
    rc, out = run([exe], env=dict(os.environ, DDC_GC_VERBOSE="1"))
    n_default = out.count("[ddc gc ")
    rc2, out2 = run([exe], env=dict(os.environ, DDC_GC_VERBOSE="1", DDC_GC_MB="1"))
    n_small = out2.count("[ddc gc ")
    check(rc == 0 and rc2 == 0 and n_default == 0 and n_small > 0 and "[ddc] " in out2,
          "gc: DDC_GC_MB=1 collects where the 256 MB floor does not, DDC_GC_VERBOSE says so",
          "default %d, at 1 MB %d\n%s" % (n_default, n_small, out2[-400:]))


# ------------------------------------------------------------------ stack

def stack_checks(t):
    src = os.path.join(t, "deep.rail")
    write(src, "down n = if n == 0 then 0 else 1 + down (n - 1)\nmain =\n  let _ = print (down 3000000)\n  0\n")
    exe = os.path.join(t, "deep")
    rc, out = run(["bash", os.path.join(HERE, "railc.sh"), src, exe, REPO])
    check(rc == 0, "stack: a deep recursion builds", out)
    rc, out = run([exe], timeout=60)
    check(rc == 0 and out == "3000000\n", "stack: three million frames run on the default stack",
          "rc %d %s" % (rc, out))
    rc, out = run([exe], env=dict(os.environ, DDC_STACK_MB="8"), timeout=60)
    check(rc in (-10, -11) and "3000000" not in out,
          "stack: on an 8 MB stack (DDC_STACK_MB) the same program dies at the guard, printing nothing",
          "rc %d %s" % (rc, out))


# ------------------------------------------------------------------ claims

def claims_checks(_t):
    """The repository's own cases the documents name: the corpus holds them, so they must agree."""
    rc, out = run([sys.executable, os.path.join(HERE, "corpus.py"), "--only",
                   "str_replace_split_empty,and_or_short_circuit,probe:numerics_probe.rail"])
    check(rc == 0 and "corpus: 3/3 agree" in out,
          "claims: the suite's str_replace_split_empty and and_or_short_circuit and the numerics probe agree", out)


GROUPS = {"tool": tool_checks, "corpus": corpus_checks, "verdict": verdict_checks, "gate": gate_checks,
          "ci": ci_checks, "gc": gc_checks, "stack": stack_checks, "claims": claims_checks}


def main():
    argv = sys.argv[1:]
    only = list(GROUPS)
    keep = None
    while argv:
        a = argv.pop(0)
        if a == "--only":
            only = argv.pop(0).split(",")
        elif a == "--keep":
            keep = argv.pop(0)
        else:
            print("ddc_selftest: unknown option %s" % a, file=sys.stderr)
            return 2
    t = keep or tempfile.mkdtemp(prefix="ddc_selftest_")
    os.makedirs(t, exist_ok=True)
    for g in only:
        d = os.path.join(t, g)
        os.makedirs(d, exist_ok=True)
        try:
            GROUPS[g](d)
        except Exception as e:  # a check that cannot run is a failed check, and the other groups still run
            check(False, "%s: the group ran to its end" % g, "%s: %s" % (type(e).__name__, e))
    print("ddc_selftest: %s (%d failed)" % ("PASS" if not failures else "FAIL", len(failures)))
    if not keep and not failures:
        shutil.rmtree(t, ignore_errors=True)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
