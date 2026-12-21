# ruff: noqa: UP031
"""A Rail binary loaded into the ARM64 model, and one function of it run to its `ret`.

The binary's segments are mapped at their addresses (so `adrp` and calls between the
program's functions work), a stack and a heap are added, and x30 points at a `brk` so the
function's `ret` ends the run. Every instruction is executed by tools/independence/arm64/
model.py, the model held to the CPU there. Two runtime entries have a stub with a spec
instead of their code:

  _rail_alloc  (x0 = n bytes) -> x0 = a fresh 8-aligned block of n writable bytes, from a heap
               no other block shares; the block's bytes are filled with a poison pattern (the
               spec promises no contents); x1..x17 are clobbered with poison; x19..x29, sp kept.

Every other runtime function the code reaches runs on the model like the program's own code (a
fault inside one stops the run as not covered). A system call or an instruction the model does
not decode stops the run as not covered.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'arm64'))
import layout
import model

M64 = (1 << 64) - 1
STACK_TOP = 0x0000_7f00_0010_0000
STACK_SIZE = 1 << 20
# x28 holds the stack limit (runtime/arm64/effects.s, 2026-12-18): every function compares its new
# frame pointer with it after the prologue. The model's stack keeps the runtime's 16 KB margin.
STACK_LIMIT = STACK_TOP - STACK_SIZE + (16 << 10)
HEAP_BASE = 0x0000_5000_0000_0000
HEAP_SIZE = 1 << 22
RET_ADDR = 0x0000_6000_0000_0000
BRK0 = 0xd4200000
POISON = 0x5a5a5a5a5a5a5a5a


class NotCovered(Exception):
    pass


def segments(path):
    """[(vmaddr, bytes, writable)] of every LC_SEGMENT_64 with a size, from the file."""
    with open(path, 'rb') as f:
        data = f.read()
    magic, _cpu, _sub, _ft, ncmds = struct.unpack_from('<5I', data, 0)
    if magic != 0xfeedfacf:
        raise ValueError('%s: not a 64-bit Mach-O' % path)
    off = 32
    out = []
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from('<2I', data, off)
        if cmd == 0x19:
            name = data[off + 8:off + 24].rstrip(b'\0').decode()
            vmaddr, vmsize, fileoff, filesize, _maxprot, initprot = struct.unpack_from('<4Q2i', data, off + 24)
            if vmsize and name != '__PAGEZERO':
                b = bytearray(vmsize)
                b[:filesize] = data[fileoff:fileoff + filesize]
                out.append((vmaddr, b, bool(initprot & 2), name))
        off += cmdsize
    return out


class Program:
    """A Rail binary and its assembly text (P and P.s): where each function starts."""

    def __init__(self, binary, asm=None):
        self.binary = binary
        self.base, self.text = layout.text_section(binary)
        items, size, labels = layout.walk(asm or binary + '.s')
        if size != len(self.text):
            raise ValueError('%s: the .s lays out %d bytes of text, the binary has %d' % (binary, size, len(self.text)))
        self.insn_offsets = {o for o, _, _ in items}
        self.labels = {}  # name -> address, global (leading _) labels only
        for o, n in labels:
            if n.startswith('_') and n not in self.labels:
                self.labels[n] = self.base + o
        # the program's own functions: Rail brackets each with .Lfn_<name>_start and _end
        self.user = {n[5:-6] for _o, n in labels if n.startswith('.Lfn_') and n.endswith('_start')}
        with open(asm or binary + '.s', encoding='latin-1') as f:
            self.memos = {ln.split()[1].split(',')[0][6:] for ln in f if ln.startswith('.comm _memo.')}
        self.at = {}
        for n, a in self.labels.items():
            self.at.setdefault(a, n)
        starts = sorted(set(self.labels.values()))
        self.end = {}
        for i, a in enumerate(starts):
            self.end[a] = starts[i + 1] if i + 1 < len(starts) else self.base + len(self.text)
        self.segs = segments(binary)

    def in_data(self, addr):
        return any(w and v <= addr < v + len(b) for v, b, w, _n in self.segs)

    def table_owner(self, addr):
        """The function f (name without the leading _) whose memo table is at addr, or None:
        the .s declares `_memo.f`, f's code forms addr with adrp and add, and no other function
        of the program forms it. Runtime code that forms the same address (the end bound of the
        collector's table sits there in some programs) is trusted not to write it."""
        if not hasattr(self, '_refs'):
            self._refs = {}
            for a, e in self.end.items():
                page = {}
                for x in range(a, e, 4):
                    if x - self.base not in self.insn_offsets:
                        continue
                    w = struct.unpack_from('<I', self.text, x - self.base)[0]
                    if w & 0x9f000000 == 0x90000000:  # ADRP
                        imm = ((w >> 3) & 0x1ffffc) | ((w >> 29) & 3)
                        imm = imm - (1 << 21) if imm >> 20 else imm
                        page[w & 31] = (x & ~0xfff) + (imm << 12)
                    elif w & 0xff800000 == 0x91000000 and (w >> 5) & 31 in page:  # ADD (immediate), 64-bit
                        t = page[(w >> 5) & 31] + (((w >> 10) & 0xfff) << (12 if w >> 22 & 1 else 0))
                        self._refs.setdefault(t, set()).add(self.at[a])
        owners = {o[1:] for o in self._refs.get(addr, set())}
        mine = [o for o in owners if o in self.memos]
        if len(mine) != 1:
            return None
        others = owners - set(mine)
        if others & self.user:
            return None  # another function of the program forms the address: not one function's
        return mine[0]  # runtime code that forms the same address (a table bound) is trusted

    def func(self, name):
        return self.labels.get('_' + name)

    def words(self, name):
        """[(address, word)] of the instructions of a function (data inside it left out)."""
        a = self.func(name)
        return [(x, struct.unpack_from('<I', self.text, x - self.base)[0])
                for x in range(a, self.end[a], 4) if x - self.base in self.insn_offsets]


class Runner:
    """Runs functions of one Program on the model. `allowed` is the set of addresses a call
    whose faults count as the program's (the functions in scope); a fault elsewhere (the
runtime) stops the run as not covered. Runtime code other than the stubs runs on the model."""

    def __init__(self, prog, allowed):
        self.prog = prog
        self.allowed = set(allowed)
        self.alloc = prog.labels.get('_rail_alloc')
        self.decoded = {}
        self.m = None  # one memory for every call: a memo table filled by one call serves the next

    def machine(self):
        m = model.Machine()
        for vmaddr, b, w, _name in self.prog.segs:
            m.mem.add(model.Region(vmaddr, bytearray(b), w))
        m.mem.add(model.Region(STACK_TOP - STACK_SIZE, bytearray(STACK_SIZE), True))
        m.mem.add(model.Region(HEAP_BASE, bytearray(HEAP_SIZE), True))
        m.mem.add(model.CodeRegion(RET_ADDR, 4096, RET_ADDR, [], BRK0))
        return m

    def call(self, name, args, max_steps=200000, rnd=None, fresh=False):
        """Run function `name` with x0.. = args (64-bit words). Returns (machine, steps, saved)
        where saved holds the callee-saved registers given, to check they come back."""
        if self.m is None or fresh:
            self.m = self.machine()
        m = self.m
        entry = self.prog.func(name)
        for i in range(31):
            m.x[i] = (POISON ^ (i * 0x0101010101010101)) & M64 if rnd is None else rnd.getrandbits(64)
        for i, a in enumerate(args):
            m.x[i] = a & M64
        m.sp = STACK_TOP - 4096
        m.x[28] = STACK_LIMIT
        m.x[29] = m.sp
        m.x[30] = RET_ADDR
        m.nzcv = 0
        m.v = [0] * 32
        saved = {i: m.x[i] for i in range(19, 30)}
        m.pc = entry
        self.heap_next = HEAP_BASE
        steps = 0
        while True:
            pc = m.pc
            if pc == RET_ADDR:
                return m, steps, saved
            if pc == self.alloc:
                self.stub_alloc(m)
                continue
            if steps >= max_steps:
                raise NotCovered('ran past %d model steps' % max_steps)
            ins = self.decoded.get(pc)
            if ins is None:
                try:
                    w = m.fetch(pc)
                    ins = model.decode(w, pc)
                except model.Undefined:
                    raise NotCovered('an instruction the model does not decode at %x' % pc) from None
                except model.Fault as f:
                    raise NotCovered('fetch fault at %x' % f.addr) from None
                if self.prog.base <= pc < self.prog.base + len(self.prog.text):
                    self.decoded[pc] = ins
            if ins.form == 'SVC':
                raise NotCovered('a system call')
            try:
                ins.op(m)
            except model.Fault as f:
                if not self.in_scope(pc):
                    raise NotCovered('a fault in %s' % self.owner(pc)) from None
                return m, steps, ('fault', f.kind, f.addr)
            steps += 1

    def owner(self, pc):
        best = None
        for a, n in self.prog.at.items():
            if a <= pc < self.prog.end[a]:
                best = n
        return best or 'code outside every function'

    def in_scope(self, pc):
        return any(a <= pc < self.prog.end[a] for a in self.allowed)

    def stub_alloc(self, m):
        n = m.x[0]
        if n > HEAP_SIZE // 2:
            raise NotCovered('an allocation of %d bytes' % n)
        p = (self.heap_next + 8 + 7) & ~7
        if p + n > HEAP_BASE + HEAP_SIZE:
            raise NotCovered('the model heap is full')
        self.heap_next = p + n
        for a in range(p, p + n + (-n % 8), 8):
            m.mem.write(a, 8, POISON)
        m.x[0] = p
        for i in range(1, 18):
            m.x[i] = POISON ^ i
        m.pc = m.x[30]
