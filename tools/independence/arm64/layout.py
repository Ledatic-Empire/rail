# ruff: noqa: UP031
"""Which words of a Rail binary are instructions, and which line of its .s each one came from.

Rail puts string literals and jump data inside __text (a `b` jumps over them), so a
disassembler that walks the section reads data as instructions. This walks the program's
assembly text (`rail_native --out-prefix P asm f.rail` gives P.s; a self-compile gives
P.s beside P) counting bytes the way an assembler lays them out (instructions 4 bytes,
.asciz, .byte, .long, .quad, .space, .p2align), and checks that the total equals the
binary's __text size before any word is used. It only locates words: what a word means is
the model's decoder's business, and its bits come from the binary.
"""
import struct
import sys


def text_section(path):
    """(vmaddr, bytes) of __TEXT,__text in a thin arm64 Mach-O."""
    with open(path, 'rb') as f:
        data = f.read()
    magic, _cpu, _sub, _ft, ncmds, _size, _flags, _res = struct.unpack_from('<8I', data, 0)
    if magic != 0xfeedfacf:
        raise ValueError('%s: not a 64-bit Mach-O' % path)
    off = 32
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from('<2I', data, off)
        if cmd == 0x19:  # LC_SEGMENT_64
            nsects = struct.unpack_from('<I', data, off + 64)[0]
            for i in range(nsects):
                s = off + 72 + 80 * i
                sect = data[s:s + 16].rstrip(b'\0').decode()
                seg = data[s + 16:s + 32].rstrip(b'\0').decode()
                addr, size, foff = struct.unpack_from('<QQI', data, s + 32)
                if seg == '__TEXT' and sect == '__text':
                    return addr, data[foff:foff + size]
        off += cmdsize
    raise ValueError('%s: no __text' % path)


def _asciz_len(s):
    body = s[s.index('"') + 1:s.rindex('"')]
    return len(bytes(body, 'latin-1').decode('unicode_escape').encode('latin-1')) + 1


def walk(path):
    """[(offset, lineno, text)] for every instruction line of the text sections, the total
    size of the text sections, and [(offset, name)] for every label in them."""
    sec = 'text'
    off = 0
    out = []
    labels = []
    with open(path, encoding='latin-1') as f:
        lines = f.read().split('\n')
    for ln, raw in enumerate(lines, 1):
        s = raw.strip() if '"' in raw else raw.split('//')[0].split(';')[0].strip()
        if not s or s.startswith((';', '//')):
            continue
        if s.endswith(':') and ' ' not in s:
            if sec == 'text':
                labels.append((off, s[:-1]))
            continue
        if s.startswith('.section'):
            sec = 'text' if '__text' in s else 'data'
            continue
        if s == '.data':
            sec = 'data'
            continue
        if s == '.text':
            sec = 'text'
            continue
        if sec != 'text':
            continue
        if s.startswith('.'):
            d = s.split()[0]
            if d in ('.global', '.globl', '.comm', '.zerofill'):
                continue
            if d == '.p2align':
                a = 1 << int(s.split()[1])
                off = (off + a - 1) // a * a
            elif d == '.asciz':
                off += _asciz_len(s)
            elif d == '.quad':
                off += 8
            elif d == '.long':
                off += 4
            elif d == '.byte':
                off += len(s.split(None, 1)[1].split(','))
            elif d == '.space':
                off += int(s.split()[1].split(',')[0])
            else:
                raise ValueError('%s:%d: directive %s in text is not laid out here' % (path, ln, d))
            continue
        out.append((off, ln, s))
        off += 4
    return out, off, labels


def instruction_words(binary, asm=None):
    """[(address, word, lineno, text)] for every instruction of `binary`, located through its
    assembly text (default binary + '.s'). Raises if the layout does not match the binary."""
    asm = asm or binary + '.s'
    base, text = text_section(binary)
    items, size, _ = walk(asm)
    if size != len(text):
        raise ValueError('%s: the .s lays out %d bytes of text, the binary has %d' % (binary, size, len(text)))
    return [(base + o, struct.unpack_from('<I', text, o)[0], ln, s) for o, ln, s in items]


if __name__ == '__main__':
    for b in sys.argv[1:]:
        ws = instruction_words(b)
        print('%s: %d instruction words' % (b, len(ws)))
