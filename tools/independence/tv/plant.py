# ruff: noqa: UP031
"""Plant a miscompile: change one instruction of one function in a copy of a Rail binary.

    python3 plant.py BINARY FUNCTION OUT            the first add xd, xn, xm becomes sub
    python3 plant.py BINARY FUNCTION OUT OLD NEW    the first mov xd, #OLD becomes mov xd, #NEW
    python3 plant.py BINARY FUNCTION OUT --text TEXT WORD
                                                    the first instruction the model reads as
                                                    TEXT becomes the word WORD (hex)
    python3 plant.py BINARY FUNCTION OUT --branch-to TARGET
                                                    the first `b` or `bl` of FUNCTION goes to
                                                    the function TARGET instead

Writes OUT and OUT.s (a copy of BINARY.s). The default changes the first `add xd, xn, xm`
(ADD, shifted register, 64-bit) of FUNCTION into `sub xd, xn, xm` (bit 30 set); with OLD and
NEW, the first `movz xd, #OLD` gets NEW as its immediate (a constant off by a little, a
miscompile that only some inputs show). The binary is not re-signed: the validator reads its
bytes and never runs them.
"""
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import machine

model = machine.model


def text_of(w, pc):
    try:
        return model.decode(w, pc).text
    except model.Undefined:
        return 'a word the model does not decode'


def main():
    binary, func, out = sys.argv[1:4]
    prog = machine.Program(binary)
    with open(binary, 'rb') as f:
        data = bytearray(f.read())
    # the file offset of __text: the vmaddr of the section less the segment's base
    for vmaddr, _b, _w, name in prog.segs:
        if name == '__TEXT':
            text_seg = vmaddr
    text = word = target = None
    imm = []
    if sys.argv[4:5] == ['--text']:
        text, word = sys.argv[5], int(sys.argv[6], 16)
    elif sys.argv[4:5] == ['--branch-to']:
        target = prog.func(sys.argv[5])
        if target is None:
            print('no function %s' % sys.argv[5])
            return 2
    else:
        imm = [int(x) for x in sys.argv[4:6]]
    for pc, w in prog.words(func):
        form = model.decode(w, pc).form
        nw = None
        if text is not None:
            if model.decode(w, pc).text == text:
                nw = word
        elif target is not None:
            if form in ('B', 'BL'):
                nw = (w & 0xfc000000) | (((target - pc) >> 2) & 0x3ffffff)
        elif not imm and form == 'ADD_sreg_x':
            nw = w | (1 << 30)
        elif imm and form == 'MOVZ_x' and (w >> 21) & 3 == 0 and (w >> 5) & 0xffff == imm[0]:
            nw = (w & ~(0xffff << 5)) | ((imm[1] & 0xffff) << 5)
        if nw is not None:
            off = pc - text_seg
            assert struct.unpack_from('<I', data, off)[0] == w
            struct.pack_into('<I', data, off, nw)
            with open(out, 'wb') as f:
                f.write(data)
            shutil.copy(binary + '.s', out + '.s')
            print('planted at %x in %s: %08x (%s) -> %08x (%s)' % (pc, func, w, text_of(w, pc), nw, text_of(nw, pc)))
            return 0
    print('nothing to plant in %s' % func)
    return 2


if __name__ == '__main__':
    sys.exit(main())
