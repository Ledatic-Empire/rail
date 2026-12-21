# ruff: noqa: UP031
"""Three readings of every instruction word Rail emits must agree.

  1. Rail's word: the bits in the binary Rail's in-process assembler and linker wrote.
  2. clang's word: the same .s assembled by the system clang (`clang -c`), compared bit for
     bit, except the fields a relocation leaves to the linker (BRANCH26's imm26, PAGE21's
     immhi:immlo, PAGEOFF12's imm12), which an object file does not hold.
  3. The model's decoding of Rail's word, printed in LLVM's syntax, against the system
     objdump's disassembly of the same word at the same address.

    python3 decode_check.py [--plant NAME] BIN...      (each BIN beside its BIN.s)

Exit 0 when every word agrees three ways, 1 otherwise (each disagreement printed).
"""
import os
import re
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout
import model

RELOC_MASK = {2: 0x03ffffff, 3: 0x60ffffe0, 4: 0x003ffc00, 5: 0x60ffffe0, 6: 0x003ffc00}


def object_text(path):
    """(bytes, {offset: reloc_type}) of __text in a Mach-O object."""
    with open(path, 'rb') as f:
        data = f.read()
    ncmds = struct.unpack_from('<I', data, 16)[0]
    off = 32
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from('<2I', data, off)
        if cmd == 0x19:
            nsects = struct.unpack_from('<I', data, off + 64)[0]
            for i in range(nsects):
                s = off + 72 + 80 * i
                sect = data[s:s + 16].rstrip(b'\0').decode()
                if sect != '__text':
                    continue
                _addr, size, foff, _align, reloff, nreloc = struct.unpack_from('<QQIIII', data, s + 32)
                relocs = {}
                for r in range(nreloc):
                    raddr, info = struct.unpack_from('<iI', data, reloff + 8 * r)
                    if raddr < 0:
                        continue  # scattered: none in Rail's output
                    rtype = info >> 28
                    if rtype == 10:  # ARM64_RELOC_ADDEND: the next entry says which field
                        continue
                    relocs[raddr] = rtype
                return data[foff:foff + size], relocs
        off += cmdsize
    raise ValueError('no __text in %s' % path)


def clang_words(asm, tmp):
    obj = os.path.join(tmp, 'o.o')
    p = subprocess.run(['clang', '-c', '-arch', 'arm64', '-x', 'assembler', asm, '-o', obj],
                       capture_output=True, text=True, timeout=600, check=False)
    if p.returncode:
        raise RuntimeError('clang refused %s: %s' % (asm, p.stderr[:400]))
    return object_text(obj)


def objdump_text(binary):
    p = subprocess.run(['objdump', '-d', '--no-show-raw-insn', '--print-imm-hex=false', binary],
                       capture_output=True, text=True, timeout=600, check=False)
    out = {}
    for line in p.stdout.split('\n'):
        m = re.match(r'\s*([0-9a-f]+):\s+(.*)$', line)
        if m:
            out[int(m.group(1), 16)] = norm(m.group(2))
    return out


def norm(t):
    t = t.split(';')[0]
    t = re.sub(r'<[^>]*>', '', t)
    t = t.replace('{', '{ ').replace('}', ' }')
    return ' '.join(t.replace(',', ', ').split()).replace(' ,', ',')


def apple_neon(t):
    """The system objdump prints vector forms in Apple's syntax (`fadd.2d v2, v0, v1`, the
    arrangement on the mnemonic); respell the model's generic text the same way. Only the
    spelling moves: every register, index and arrangement is kept."""
    if not re.search(r'\bv\d+\.(\d+[bhsd]|[bhsd]\[)', t):
        return t
    mn, ops = t.split(' ', 1)
    m = re.search(r'\bv\d+\.(\d+[bhsd])', ops)
    if mn in ('sxtl', 'sxtl2', 'uxtl', 'uxtl2'):
        mn = {'sxtl': 'sshll', 'sxtl2': 'sshll2', 'uxtl': 'ushll', 'uxtl2': 'ushll2'}[mn]
        ops += ', #0'
    if m:
        suffix = m.group(1)
    else:
        suffix = re.search(r'\bv\d+\.([bhsd])\[', ops).group(1)
    ops = re.sub(r'\b(v\d+)\.(\d+[bhsd])', r'\1', ops)
    ops = re.sub(r'\b(v\d+)\.[bhsd]\[', r'\1[', ops)
    return '%s.%s %s' % (mn, suffix, ops)


def check(binary, tmp):
    words = layout.instruction_words(binary)
    base, _ = layout.text_section(binary)
    ctext, relocs = clang_words(binary + '.s', tmp)
    dis = objdump_text(binary)
    bad = []
    for addr, w, ln, src in words:
        o = addr - base
        cw = struct.unpack_from('<I', ctext, o)[0]
        mask = 0xffffffff & ~RELOC_MASK.get(relocs.get(o), 0)
        if (cw ^ w) & mask:
            bad.append('%s:%d: %s: rail %08x clang %08x' % (os.path.basename(binary), ln, src, w, cw))
            continue
        try:
            mt = norm(apple_neon(model.decode(w, addr).text))
        except model.Undefined:
            bad.append('%s:%d: %s: %08x the model cannot decode' % (os.path.basename(binary), ln, src, w))
            continue
        ot = dis.get(addr)
        if ot != mt:
            bad.append('%s:%d: %s: %08x model "%s" objdump "%s"' % (os.path.basename(binary), ln, src, w, mt, ot))
    return len(words), sum(1 for o in range(0, len(ctext), 4) if o in relocs), bad


def main():
    args = sys.argv[1:]
    if args[:1] == ['--plant']:
        import difftest
        difftest.plant(args[1])
        args = args[2:]
    total = nrel = nbad = 0
    with tempfile.TemporaryDirectory() as tmp:
        for b in args:
            n, r, bad = check(b, tmp)
            total += n
            nrel += r
            nbad += len(bad)
            for x in bad[:20]:
                print('DISAGREE', x)
            if len(bad) > 20:
                print('DISAGREE ... %d more in %s' % (len(bad) - 20, b))
    print('decode_check: %d binaries, %d instruction words, %d with relocated fields, %d disagreements'
          % (len(args), total, nrel, nbad))
    return 1 if nbad else 0


if __name__ == '__main__':
    sys.exit(main())
