# ruff: noqa: UP031
"""The instruction inventory: every instruction word of a set of Rail binaries, classified by
the model's decoder into encoding forms, with counts.

    python3 inventory.py --out inv.json BIN...      (each BIN beside its BIN.s)

A word the model cannot decode is listed under UNDECODED with the line of the .s it came
from: the model does not cover it, and nothing downstream may claim it does.
"""
import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout
import model


def build(binaries):
    count = collections.Counter()
    words = collections.defaultdict(collections.Counter)
    progs = collections.defaultdict(set)
    example = {}
    undecoded = []
    total = 0
    for b in binaries:
        for addr, w, ln, text in layout.instruction_words(b):
            total += 1
            try:
                ins = model.decode(w, addr)
            except model.Undefined:
                undecoded.append((os.path.basename(b), ln, text, '%08x' % w))
                continue
            count[ins.form] += 1
            words[ins.form][w] += 1
            progs[ins.form].add(os.path.basename(b))
            example.setdefault(ins.form, (text, os.path.basename(b), ln))
    return {
        'binaries': len(binaries),
        'instructions': total,
        'forms': {f: {'count': count[f], 'distinct_words': len(words[f]), 'programs': len(progs[f]),
                      'example': example[f], 'words': sorted('%08x' % x for x in words[f])}
                  for f in sorted(count, key=lambda f: -count[f])},
        'undecoded': undecoded,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('binaries', nargs='+')
    a = ap.parse_args()
    inv = build(a.binaries)
    with open(a.out, 'w') as f:
        json.dump(inv, f, indent=1)
    print('%d binaries, %d instruction words, %d forms, %d distinct words, %d undecoded' % (
        inv['binaries'], inv['instructions'], len(inv['forms']),
        sum(v['distinct_words'] for v in inv['forms'].values()), len(inv['undecoded'])))
    for f, v in inv['forms'].items():
        print('%9d %6d %4d  %-22s %s' % (v['count'], v['distinct_words'], v['programs'], f, v['example'][0]))
    for u in inv['undecoded'][:40]:
        print('UNDECODED', *u)
    return 0 if not inv['undecoded'] else 1


if __name__ == '__main__':
    sys.exit(main())
