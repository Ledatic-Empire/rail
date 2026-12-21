#!/usr/bin/env python3
"""verdict.py STAGE2 SEED BIN_LOG TRACE_LOG: ddc_gate.sh's judgement of stage 2, in Python.

Exit 0 when all of these hold, 1 otherwise, each failure named:
  - bin/xxd (ddc_tool) logged a decode whose size and sha256 are the stage 2 binary's: the bytes at
    the output path are the bytes Python decoded from the hex the translated compiler emitted, so
    nothing that ran after the decode (a mv, a chmod) replaced them;
  - no shell command stage 2 ran names a program by an absolute system path (/bin/..., /usr/...,
    /opt/..., /sbin/..., /System/..., /Library/...), which would step around the PATH that holds
    only bin/ and python3; the trace is the one `rt.c` prints under DDC_TRACE_SHELL;
  - the stage 2 binary is the seed, byte for byte.
The comparison is done here rather than by `cmp` and `shasum` from PATH, so the verdict trusts
python3 alone.
"""
import hashlib
import re
import sys

SYSTEM_PATH = re.compile(r"(?<![\w.~-])/(?:usr|opt|bin|sbin|System|Library)/")


def main(stage2, seed, bin_log, trace_log):
    ok = True
    with open(stage2, "rb") as f:
        s2 = f.read()
    with open(seed, "rb") as f:
        sd = f.read()
    h2 = hashlib.sha256(s2).hexdigest()
    hs = hashlib.sha256(sd).hexdigest()
    try:
        with open(bin_log) as f:
            log = f.read().splitlines()
    except OSError:
        log = []
    decodes = [line for line in log if line.startswith("xxd ")]
    want = "bytes=%d sha256=%s" % (len(s2), h2)
    if not any(line.endswith(want) for line in decodes):
        print("FAIL ddc: the stage 2 binary (%s) is not the bytes bin/xxd decoded (%d decodes logged in %s)"
              % (want, len(decodes), bin_log))
        for line in decodes[-3:]:
            print("  logged: %s" % line)
        ok = False
    with open(trace_log, "rb") as f:
        calls = [line[len(b"[ddc shell] "):].decode("latin-1")
                 for line in f.read().splitlines() if line.startswith(b"[ddc shell] ")]
    if not calls:
        print("FAIL ddc: stage 2 left no shell trace in %s" % trace_log)
        ok = False
    for cmd in calls:
        if SYSTEM_PATH.search(cmd):
            print("FAIL ddc: stage 2 ran a system program by its path, around bin/: %s" % cmd[:300])
            ok = False
    print("ddc: stage 2 ran %d shell commands, %d calls to bin/; its binary is bin/xxd's decode: %s"
          % (len(calls), len(log), "yes" if ok else "no"))
    print("ddc: stage 2 binary   %s" % h2)
    print("ddc: seed             %s (%s)" % (hs, seed))
    if s2 != sd:
        i = next((k for k in range(min(len(s2), len(sd))) if s2[k] != sd[k]), min(len(s2), len(sd)))
        print("FAIL ddc: the seed is not what tools/compile.rail compiles to under the independent "
              "implementation (sizes %d and %d, first difference at byte %d)" % (len(s2), len(sd), i))
        ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.stderr.write("usage: verdict.py STAGE2 SEED BIN_LOG TRACE_LOG\n")
        sys.exit(2)
    sys.exit(main(*sys.argv[1:]))
