# ruff: noqa: UP031
"""An executable model of the AArch64 instructions Rail emits.

Written from the Arm Architecture Reference Manual for A-profile (DDI 0487): the encoding
index (the A64 instruction set's top-level groups and their encoding tables) and each
instruction's decode and Operation pseudocode, with the shared functions it calls
(AddWithCarry, DecodeBitMasks, ShiftReg, ExtendReg, ConditionHolds, the FP functions in
fp.py). Nothing here reads Rail's assembler or encoder: the model learns what a word means
from the manual only, so it can disagree with both Rail and the CPU.

Scope: the instruction classes Rail's compiler, runtime, stdlib and linked kernels put in a
binary (README.md lists them with counts), plus BRK and NOP which the harness uses. A word
outside them raises Undefined (counted as not covered, never guessed). SVC is decoded but not
executed: a system call is the kernel's, not the ISA's (raises SystemCall).

    m = Machine(); m.x[0] = 5; ...; m.step()      # one instruction at m.pc
    decode(word, pc) -> Insn(form, text, op)        # text is LLVM's spelling, for the decode check
"""
import struct

import fp

M64 = (1 << 64) - 1


class Undefined(Exception):
    pass


class SystemCall(Exception):
    pass


class Fault(Exception):
    """A synchronous exception the harness sees as a signal: kind is 'mem', 'align', 'brk',
    'pcalign'; addr is the faulting address (data or instruction)."""
    def __init__(self, kind, addr):
        super().__init__(kind, addr)
        self.kind = kind
        self.addr = addr


def bits(w, hi, lo):
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


def sext(v, n):
    v &= (1 << n) - 1
    return v - (1 << n) if v >> (n - 1) else v


def ones(n):
    return (1 << n) - 1


def ror(v, r, n):
    r %= n
    v &= ones(n)
    return ((v >> r) | (v << (n - r))) & ones(n)


def replicate(v, esize, n):
    out = 0
    for i in range(0, n, esize):
        out |= v << i
    return out


def highest_set_bit(v):
    return v.bit_length() - 1


def decode_bit_masks(N, imms, immr, immediate, M):
    """DecodeBitMasks(immN, imms, immr, immediate, M): returns (wmask, tmask) or None."""
    length = highest_set_bit((N << 6) | (~imms & 0x3f))
    if length < 1:
        return None
    levels = ones(length)
    if immediate and (imms & levels) == levels:
        return None
    S = imms & levels
    R = immr & levels
    diff = (S - R) & ones(length)  # 6-bit subtraction, low `length` bits
    esize = 1 << length
    d = diff & ones(length)
    welem = ones(S + 1)
    telem = ones(d + 1)
    wmask = replicate(ror(welem, R, esize), esize, M)
    tmask = replicate(telem, esize, M)
    return wmask, tmask


def add_with_carry(x, y, carry, N):
    """AddWithCarry(x, y, carry_in): (result, nzcv)."""
    ux, uy = x & ones(N), y & ones(N)
    usum = ux + uy + carry
    ssum = sext(ux, N) + sext(uy, N) + carry
    result = usum & ones(N)
    n = result >> (N - 1)
    z = 1 if result == 0 else 0
    c = 0 if result == usum else 1
    v = 0 if sext(result, N) == ssum else 1
    return result, (n << 3) | (z << 2) | (c << 1) | v


def shift_reg(val, typ, amount, N):
    """ShiftReg(reg, shiftype, amount): LSL 0, LSR 1, ASR 2, ROR 3."""
    val &= ones(N)
    if typ == 0:
        return (val << amount) & ones(N)
    if typ == 1:
        return val >> amount
    if typ == 2:
        return (sext(val, N) >> amount) & ones(N)
    return ror(val, amount, N)


def extend_reg(val, option, shift, N):
    """ExtendReg(reg, exttype, shift): UXTB..SXTX."""
    size = (8, 16, 32, 64)[option & 3]
    v = val & ones(size)
    if option & 4:
        v = sext(v, size)
    return (v << shift) & ones(N)


COND = ('eq', 'ne', 'hs', 'lo', 'mi', 'pl', 'vs', 'vc', 'hi', 'ls', 'ge', 'lt', 'gt', 'le', 'al', 'nv')


def condition_holds(cond, nzcv):
    """ConditionHolds(cond)."""
    n, z, c, v = (nzcv >> 3) & 1, (nzcv >> 2) & 1, (nzcv >> 1) & 1, nzcv & 1
    base = cond >> 1
    if base == 0: r = z == 1
    elif base == 1: r = c == 1
    elif base == 2: r = n == 1
    elif base == 3: r = v == 1
    elif base == 4: r = c == 1 and z == 0
    elif base == 5: r = n == v
    elif base == 6: r = n == v and z == 0
    else: r = True
    if cond & 1 and cond != 15:
        r = not r
    return r


class Region:
    """A run of bytes at base; writable or read-only."""
    def __init__(self, base, data, writable):
        self.base, self.data, self.writable = base, data, writable
        self.size = len(data)

    def get(self, off, n):
        return bytes(self.data[off:off + n])

    def put(self, off, b):
        self.data[off:off + len(b)] = b


class CodeRegion:
    """Read-only code: `fill` (a 32-bit word) everywhere except the words placed at `start`."""
    def __init__(self, base, size, start, words, fill):
        self.base, self.size, self.writable = base, size, False
        self.start, self.fill = start, fill
        self.words = bytes(b''.join(w.to_bytes(4, 'little') for w in words))

    def get(self, off, n):
        out = bytearray()
        for a in range(off, off + n):
            k = a - (self.start - self.base)
            if 0 <= k < len(self.words):
                out.append(self.words[k])
            else:
                out.append((self.fill >> (8 * (a & 3))) & 0xff)
        return bytes(out)

    def put(self, off, b):
        raise Fault('mem', self.base + off)


class Memory:
    """Byte-addressed memory made of regions; an access outside every region, or a write to a
    read-only one, is a fault at the first byte that is not allowed."""
    def __init__(self, tbi=True):
        self.regions = []
        self.tbi = tbi

    def add(self, region):
        self.regions.append(region)

    def _find(self, addr, n, write):
        for r in self.regions:
            if r.base <= addr and addr + n <= r.base + r.size:
                if write and not r.writable:
                    raise Fault('mem', addr)
                return r
        for i in range(n):
            a = addr + i
            if not any(r.base <= a < r.base + r.size and (r.writable or not write) for r in self.regions):
                raise Fault('mem', a & M64)
        raise Fault('mem', addr)  # an access that straddles two regions

    def _va(self, addr):
        # Darwin runs EL0 with TCR_EL1.TBI0 set: a data access ignores the address's top byte
        # (bits 63:56), and bit 55 set names the upper (kernel) range, which faults.
        if self.tbi:
            if (addr >> 55) & 1:
                raise Fault('mem', addr)
            return addr & ((1 << 56) - 1)
        return addr

    def _locate(self, addr, n, write, instr):
        va = addr if instr else self._va(addr)
        try:
            if va + n > 1 << 64:
                raise Fault('mem', va)
            return va, self._find(va, n, write)
        except Fault as f:
            # the fault address keeps the tag the program gave (Darwin reports FAR whole)
            f.addr = (addr & ~((1 << 56) - 1)) | (f.addr & ((1 << 56) - 1))
            raise

    def read(self, addr, n, instr=False):
        va, r = self._locate(addr, n, False, instr)
        return int.from_bytes(r.get(va - r.base, n), 'little')

    def write(self, addr, n, val):
        va, r = self._locate(addr, n, True, False)
        r.put(va - r.base, (val & ones(8 * n)).to_bytes(n, 'little'))


class Machine:
    def __init__(self):
        self.x = [0] * 31
        self.sp = 0
        self.pc = 0
        self.nzcv = 0  # 4 bits: N Z C V
        self.v = [0] * 32  # 128-bit each
        self.fpcr = 0
        self.fpsr = 0
        self.mem = Memory()

    # register access: r == 31 means XZR (zr=True) or SP (zr=False)
    def rx(self, r, N=64, zr=True):
        if r == 31:
            return 0 if zr else self.sp & ones(N)
        return self.x[r] & ones(N)

    def wx(self, r, val, N=64, zr=True):
        """X[r] = val for a 32-bit write zero-extends."""
        val &= ones(N)
        if r == 31:
            if not zr:
                self.sp = val
            return
        self.x[r] = val

    def rv(self, r, N):
        return self.v[r] & ones(N)

    def wv(self, r, val, N):
        """V[r] = val: a scalar write clears the rest of the 128-bit register."""
        self.v[r] = val & ones(N)

    def fetch(self, addr):
        if addr & 3:
            raise Fault('pcalign', addr)
        return self.mem.read(addr, 4, instr=True)

    def step(self):
        w = self.fetch(self.pc)
        ins = decode(w, self.pc)
        ins.op(self)
        return ins

    def run(self, max_steps=100000):
        """Run until a fault (BRK included) or SVC; returns (fault or exception, steps)."""
        for n in range(max_steps):
            try:
                self.step()
            except (Fault, SystemCall, Undefined) as e:
                return e, n
        return None, max_steps


class Insn:
    """form: the encoding class; text: LLVM's spelling; op: the Operation on a Machine;
    meta: what a test generator needs to know (the base and index registers of an access,
    the target register of a branch) and 'unpredictable' for an encoding the manual leaves
    CONSTRAINED UNPREDICTABLE (no hardware answer is wrong there, so it is not compared)."""
    __slots__ = ('form', 'meta', 'op', 'text', 'word')

    def __init__(self, form, text, op, word=0, meta=None):
        self.form, self.text, self.op, self.word = form, text, op, word
        self.meta = meta or {}


def nextpc(m):
    m.pc = (m.pc + 4) & M64


def xn(r, sf, sp=False):
    """Register name as LLVM prints it."""
    if r == 31:
        return ('sp' if sf else 'wsp') if sp else ('xzr' if sf else 'wzr')
    return ('x%d' if sf else 'w%d') % r


def imm_text(v):
    return '#%d' % v


def hexaddr(a):
    return '0x%x' % (a & M64)


SHIFT_NAMES = ('lsl', 'lsr', 'asr', 'ror')
EXT_NAMES = ('uxtb', 'uxth', 'uxtw', 'uxtx', 'sxtb', 'sxth', 'sxtw', 'sxtx')


def decode(w, pc=0):
    op0 = bits(w, 28, 25)
    if op0 in (0b1000, 0b1001):
        ins = dp_imm(w, pc)
    elif op0 in (0b1010, 0b1011):
        ins = branch_sys(w, pc)
    elif op0 & 0b0101 == 0b0100:
        ins = ldst(w, pc)
    elif op0 & 0b0111 == 0b0101:
        ins = dp_reg(w, pc)
    elif op0 & 0b0111 == 0b0111:
        ins = simd_fp(w, pc)
    else:
        ins = None
    if ins is None:
        raise Undefined('%08x' % w)
    ins.word = w
    return ins


# ---------------------------------------------------------------- data processing, immediate

def dp_imm(w, pc):
    op1 = bits(w, 25, 23)
    sf = bits(w, 31, 31)
    N = 64 if sf else 32
    rd, rn = bits(w, 4, 0), bits(w, 9, 5)
    if op1 in (0, 1):  # PC-rel addressing
        page = bits(w, 31, 31)
        imm = (bits(w, 23, 5) << 2) | bits(w, 30, 29)
        if page:
            off = sext(imm, 21) << 12
            target = ((pc & ~0xfff) + off) & M64

            def op(m):
                m.wx(rd, target)
                nextpc(m)
            return Insn('ADRP', 'adrp %s, %s' % (xn(rd, 1), hexaddr(target)), op)
        off = sext(imm, 21)
        target = (pc + off) & M64

        def op(m):
            m.wx(rd, target)
            nextpc(m)
        return Insn('ADR', 'adr %s, %s' % (xn(rd, 1), hexaddr(target)), op)
    if op1 == 2:  # add/subtract (immediate)
        sub, S, sh, imm12 = bits(w, 30, 30), bits(w, 29, 29), bits(w, 22, 22), bits(w, 21, 10)
        imm = imm12 << 12 if sh else imm12

        def op(m):
            o1 = m.rx(rn, N, zr=False)
            o2 = imm
            if sub:
                res, nzcv = add_with_carry(o1, ~o2, 1, N)
            else:
                res, nzcv = add_with_carry(o1, o2, 0, N)
            if S:
                m.nzcv = nzcv
            m.wx(rd, res, N, zr=bool(S))
            nextpc(m)
        form = '%s%s_imm_%s' % ('SUB' if sub else 'ADD', 'S' if S else '', 'x' if sf else 'w')
        name = ('sub' if sub else 'add') + ('s' if S else '')
        shtxt = ', lsl #12' if sh else ''
        if not sub and not S and not sh and imm12 == 0 and (rd == 31 or rn == 31):
            text = 'mov %s, %s' % (xn(rd, sf, True), xn(rn, sf, True))
        elif S and rd == 31:
            text = '%s %s, #%d%s' % ('cmp' if sub else 'cmn', xn(rn, sf, True), imm12, shtxt)
        else:
            text = '%s %s, %s, #%d%s' % (name, xn(rd, sf, not S), xn(rn, sf, True), imm12, shtxt)
        return Insn(form, text, op)
    if op1 == 4:  # logical (immediate)
        opc, Nb, immr, imms = bits(w, 30, 29), bits(w, 22, 22), bits(w, 21, 16), bits(w, 15, 10)
        if not sf and Nb:
            return None
        dm = decode_bit_masks(Nb, imms, immr, True, N)
        if dm is None:
            return None
        imm = dm[0]

        def op(m):
            o1 = m.rx(rn, N)
            if opc == 0 or opc == 3: r = o1 & imm
            elif opc == 1: r = o1 | imm
            else: r = o1 ^ imm
            if opc == 3:
                m.nzcv = ((r >> (N - 1)) << 3) | ((1 if r == 0 else 0) << 2)
                m.wx(rd, r, N)
            else:
                m.wx(rd, r, N, zr=False)
            nextpc(m)
        name = ('and', 'orr', 'eor', 'ands')[opc]
        form = '%s_imm_%s' % (name.upper(), 'x' if sf else 'w')
        if opc == 3 and rd == 31:
            text = 'tst %s, #0x%x' % (xn(rn, sf), imm)
        elif opc == 1 and rn == 31 and not movz_movn_able(imm, N):
            text = 'mov %s, #%d' % (xn(rd, sf, True), sext(imm, N) if sf else imm)
        else:
            text = '%s %s, %s, #0x%x' % (name, xn(rd, sf, opc != 3), xn(rn, sf), imm)
        return Insn(form, text, op)
    if op1 == 5:  # move wide (immediate)
        opc, hw, imm16 = bits(w, 30, 29), bits(w, 22, 21), bits(w, 20, 5)
        if opc == 1 or (not sf and hw >= 2):
            return None
        pos = hw * 16

        def op(m):
            if opc == 3:  # MOVK
                r = (m.rx(rd, N) & ~(0xffff << pos)) | (imm16 << pos)
            else:
                r = imm16 << pos
                if opc == 0:
                    r = ~r
            m.wx(rd, r, N)
            nextpc(m)
        name = ('movn', None, 'movz', 'movk')[opc]
        form = '%s_%s' % (name.upper(), 'x' if sf else 'w')
        if opc == 3:
            text = 'movk %s, #%d%s' % (xn(rd, sf), imm16, ', lsl #%d' % pos if pos else '')
        else:
            val = imm16 << pos
            if opc == 0:
                val = ~val & ones(N)
            alias = not (imm16 == 0 and hw != 0)
            if opc == 0 and not sf:
                alias = alias and imm16 != 0xffff
            if alias:
                text = 'mov %s, #%d' % (xn(rd, sf), sext(val, N))
            else:
                text = '%s %s, #%d%s' % (name, xn(rd, sf), imm16, ', lsl #%d' % pos if pos else '')
        return Insn(form, text, op)
    if op1 == 6:  # bitfield
        opc, Nb, immr, imms = bits(w, 30, 29), bits(w, 22, 22), bits(w, 21, 16), bits(w, 15, 10)
        if opc == 3 or (sf and not Nb) or (not sf and (Nb or immr >> 5 or imms >> 5)):
            return None
        dm = decode_bit_masks(Nb, imms, immr, False, N)
        if dm is None:
            return None
        wmask, tmask = dm
        R, S = immr, imms

        def op(m):
            dst = m.rx(rd, N) if opc == 1 else 0
            src = m.rx(rn, N)
            bot = (dst & ~wmask) | (ror(src, R, N) & wmask)
            if opc == 0:  # SBFM: top = Replicate(src<S>)
                top = ones(N) if (src >> S) & 1 else 0
            elif opc == 1:
                top = dst
            else:
                top = 0
            r = (top & ~tmask) | (bot & tmask)
            m.wx(rd, r, N)
            nextpc(m)
        name = ('sbfm', 'bfm', 'ubfm')[opc]
        form = '%s_%s' % (name.upper(), 'x' if sf else 'w')
        return Insn(form, bitfield_text(opc, sf, rd, rn, R, S, N), op)
    if op1 == 7:  # extract
        op21, Nb, o0, rm, imms = bits(w, 30, 29), bits(w, 22, 22), bits(w, 21, 21), bits(w, 20, 16), bits(w, 15, 10)
        if op21 or o0 or Nb != sf or (not sf and imms >> 5):
            return None

        def op(m):
            cat = (m.rx(rn, N) << N) | m.rx(rm, N)
            m.wx(rd, (cat >> imms) & ones(N), N)
            nextpc(m)
        if rn == rm:
            text = 'ror %s, %s, #%d' % (xn(rd, sf), xn(rn, sf), imms)
        else:
            text = 'extr %s, %s, %s, #%d' % (xn(rd, sf), xn(rn, sf), xn(rm, sf), imms)
        return Insn('EXTR_%s' % ('x' if sf else 'w'), text, op)
    return None


def movz_movn_able(imm, N):
    for v in (imm, ~imm & ones(N)):
        for hw in range(N // 16):
            if v & ~(0xffff << (16 * hw)) == 0:
                return True
    return False


def bitfield_text(opc, sf, rd, rn, R, S, N):
    d, n = xn(rd, sf), xn(rn, sf)
    if opc == 0:  # SBFM
        if S == N - 1:
            return 'asr %s, %s, #%d' % (d, n, R)
        if R == 0 and S in (7, 15, 31):
            return '%s %s, %s' % ({7: 'sxtb', 15: 'sxth', 31: 'sxtw'}[S], d, xn(rn, 0))
        if S < R:
            return 'sbfiz %s, %s, #%d, #%d' % (d, n, (N - R) % N, S + 1)
        return 'sbfx %s, %s, #%d, #%d' % (d, n, R, S - R + 1)
    if opc == 2:  # UBFM
        if S != N - 1 and S + 1 == R:
            return 'lsl %s, %s, #%d' % (d, n, N - 1 - S)
        if S == N - 1:
            return 'lsr %s, %s, #%d' % (d, n, R)
        if R == 0 and S in (7, 15) and not sf:
            return '%s %s, %s' % ({7: 'uxtb', 15: 'uxth'}[S], d, n)
        if S < R:
            return 'ubfiz %s, %s, #%d, #%d' % (d, n, (N - R) % N, S + 1)
        return 'ubfx %s, %s, #%d, #%d' % (d, n, R, S - R + 1)
    if S < R:
        if rn == 31:
            return 'bfc %s, #%d, #%d' % (d, (N - R) % N, S + 1)
        return 'bfi %s, %s, #%d, #%d' % (d, n, (N - R) % N, S + 1)
    return 'bfxil %s, %s, #%d, #%d' % (d, n, R, S - R + 1)


# ---------------------------------------------------------------- branches, exceptions, system

def branch_sys(w, pc):
    if bits(w, 31, 24) == 0x54 and not bits(w, 4, 4):  # B.cond
        cond = bits(w, 3, 0)
        target = (pc + (sext(bits(w, 23, 5), 19) << 2)) & M64

        def op(m):
            if condition_holds(cond, m.nzcv):
                m.pc = target
            else:
                nextpc(m)
        return Insn('B.cond', 'b.%s %s' % (COND[cond], hexaddr(target)), op, meta={'branch_target': target})
    if w & 0xffe0001f == 0xd4000001:
        imm = bits(w, 20, 5)

        def op(m):
            raise SystemCall(imm)
        return Insn('SVC', 'svc #0x%x' % imm, op)
    if w & 0xffe0001f == 0xd4200000:
        imm = bits(w, 20, 5)

        def op(m):
            raise Fault('brk', m.pc)
        return Insn('BRK', 'brk #0x%x' % imm, op)
    if w == 0xd503201f:
        return Insn('NOP', 'nop', nextpc)
    if bits(w, 31, 25) == 0b1101011:  # unconditional branch (register)
        opc, op2, op3, rn, op4 = bits(w, 24, 21), bits(w, 20, 16), bits(w, 15, 10), bits(w, 9, 5), bits(w, 4, 0)
        if op2 != 31 or op3 != 0 or op4 != 0 or opc not in (0, 1, 2):
            return None

        def op(m):
            target = m.rx(rn)
            if opc == 1:
                m.x[30] = (m.pc + 4) & M64
            m.pc = target
            if target & 3:
                raise Fault('pcalign', target)
        name = ('br', 'blr', 'ret')[opc]
        text = 'ret' if opc == 2 and rn == 30 else '%s %s' % (name, xn(rn, 1))
        return Insn(name.upper(), text, op, meta={'target': rn})
    if bits(w, 30, 26) == 0b00101:  # B, BL
        link = bits(w, 31, 31)
        target = (pc + (sext(bits(w, 25, 0), 26) << 2)) & M64

        def op(m):
            if link:
                m.x[30] = (m.pc + 4) & M64
            m.pc = target
        return Insn('BL' if link else 'B', '%s %s' % ('bl' if link else 'b', hexaddr(target)), op, meta={'branch_target': target})
    if bits(w, 30, 25) == 0b011010:  # CBZ, CBNZ
        sf, nz, rt = bits(w, 31, 31), bits(w, 24, 24), bits(w, 4, 0)
        N = 64 if sf else 32
        target = (pc + (sext(bits(w, 23, 5), 19) << 2)) & M64

        def op(m):
            if (m.rx(rt, N) == 0) != bool(nz):
                m.pc = target
            else:
                nextpc(m)
        name = 'cbnz' if nz else 'cbz'
        return Insn('%s_%s' % (name.upper(), 'x' if sf else 'w'), '%s %s, %s' % (name, xn(rt, sf), hexaddr(target)), op,
                    meta={'branch_target': target})
    if bits(w, 30, 25) == 0b011011:  # TBZ, TBNZ
        b5, nz, b40, rt = bits(w, 31, 31), bits(w, 24, 24), bits(w, 23, 19), bits(w, 4, 0)
        bit = (b5 << 5) | b40
        target = (pc + (sext(bits(w, 18, 5), 14) << 2)) & M64

        def op(m):
            if ((m.rx(rt) >> bit) & 1) == nz:
                m.pc = target
            else:
                nextpc(m)
        name = 'tbnz' if nz else 'tbz'
        return Insn(name.upper(), '%s %s, #%d, %s' % (name, xn(rt, b5), bit, hexaddr(target)), op,
                    meta={'branch_target': target})
    return None


# ---------------------------------------------------------------- loads and stores

def check_sp_align(m, rn):
    # CheckSPAlignment(): Darwin runs EL0 with SCTLR_EL1.SA0 set
    if rn == 31 and m.sp & 15:
        raise Fault('align', m.sp)


def ldst_int_kind(size, opc):
    """(regsize, memsize, signed, load) for a general-register load/store, or None."""
    msize = 8 << size
    if opc == 0: return (64 if size == 3 else 32), msize, False, False
    if opc == 1: return (64 if size == 3 else 32), msize, False, True
    if size == 3: return None  # PRFM / unallocated
    if opc == 2:
        if size == 2: return 64, 32, True, True  # LDRSW
        return 64, msize, True, True
    if size == 2: return None
    return 32, msize, True, True


def ldst_name(load, signed, msize, regsize):
    base = 'ldr' if load else 'str'
    if signed: base += 's'
    if msize == 8: base += 'b'
    elif msize == 16: base += 'h'
    elif msize == 32 and signed: base += 'w'
    return base


def vname(r, size_bits):
    return {8: 'b', 16: 'h', 32: 's', 64: 'd', 128: 'q'}[size_bits] + str(r)


def ldst(w, pc):
    # Advanced SIMD load/store multiple structures (post-index): LD2/ST2 and friends
    if bits(w, 31, 31) == 0 and bits(w, 29, 24) == 0b001100 and bits(w, 21, 21) == 0:
        return simd_ldst_multi(w, pc)
    b2927 = bits(w, 29, 27)
    V = bits(w, 26, 26)
    if b2927 == 0b011 and bits(w, 25, 24) == 0:  # load register (literal)
        opc, rt = bits(w, 31, 30), bits(w, 4, 0)
        addr = (pc + (sext(bits(w, 23, 5), 19) << 2)) & M64
        if V:
            if opc == 3: return None
            size = (32, 64, 128)[opc]

            def op(m):
                m.wv(rt, m.mem.read(addr, size // 8), size)
                nextpc(m)
            return Insn('LDR_lit_fp', 'ldr %s, %s' % (vname(rt, size), hexaddr(addr)), op)
        if opc == 3: return None
        size, signed = (32, 64, 32)[opc], opc == 2

        def op(m):
            v = m.mem.read(addr, size // 8)
            if signed: v = sext(v, 32)
            m.wx(rt, v, 64 if size == 64 or signed else 32)
            nextpc(m)
        return Insn('LDR_lit', '%s %s, %s' % ('ldrsw' if signed else 'ldr', xn(rt, size == 64 or signed), hexaddr(addr)), op)
    if b2927 == 0b101:  # load/store pair
        return ldst_pair(w)
    if b2927 == 0b111:
        size, opc = bits(w, 31, 30), bits(w, 23, 22)
        rn, rt = bits(w, 9, 5), bits(w, 4, 0)
        if bits(w, 25, 24) == 1:  # unsigned immediate
            mode, imm = 'uimm', bits(w, 21, 10)
        elif bits(w, 25, 24) == 0 and bits(w, 21, 21) == 0:
            mode = ('unscaled', 'post', None, 'pre')[bits(w, 11, 10)]
            if mode is None: return None
            imm = sext(bits(w, 20, 12), 9)
        elif bits(w, 25, 24) == 0 and bits(w, 21, 21) == 1 and bits(w, 11, 10) == 2:
            mode, imm = 'reg', None
        else:
            return None
        if V:
            if opc >> 1:
                if size != 0: return None
                scale, load = 4, opc & 1
            else:
                scale, load = size, opc & 1
            msize = 8 << scale
            kind = None
        else:
            kind = ldst_int_kind(size, opc)
            if kind is None: return None
            regsize, msize, signed, load = kind
            scale = size
        if mode == 'uimm':
            off = imm << scale
        rm = bits(w, 20, 16)
        option, S = bits(w, 15, 13), bits(w, 12, 12)
        if mode == 'reg' and option & 2 == 0:
            return None
        wback = mode in ('pre', 'post')

        def op(m):
            check_sp_align(m, rn)
            base = m.rx(rn, zr=False)
            if mode == 'uimm':
                addr = base + off
            elif mode in ('unscaled', 'pre'):
                addr = base + imm
            elif mode == 'post':
                addr = base
            else:
                addr = base + extend_reg(m.rx(rm), option, scale if S else 0, 64)
            addr &= M64
            nb = msize // 8
            if V:
                if load:
                    m.wv(rt, m.mem.read(addr, nb), msize)
                else:
                    m.mem.write(addr, nb, m.rv(rt, msize))
            else:
                if load:
                    v = m.mem.read(addr, nb)
                    if signed: v = sext(v, msize)
                    m.wx(rt, v, regsize)
                else:
                    m.mem.write(addr, nb, m.rx(rt, msize))
            if wback:
                m.wx(rn, (base + imm) & M64, zr=False)
            nextpc(m)
        if V:
            name = 'ldr' if load else 'str'
            if mode == 'unscaled': name = 'ldur' if load else 'stur'
            reg = vname(rt, msize)
            form = '%s_%s_%s' % ('LDR' if load else 'STR', {8: 'b', 16: 'h', 32: 's', 64: 'd', 128: 'q'}[msize], mode)
        else:
            name = ldst_name(load, signed, msize, regsize)
            if mode == 'unscaled':
                name = name.replace('ldr', 'ldur').replace('str', 'stur')
            reg = xn(rt, regsize == 64)
            form = '%s_%s_%s' % (name.upper().replace('LDUR', 'LDR').replace('STUR', 'STR'), 'x' if regsize == 64 else 'w', mode)
        b = xn(rn, 1, True)
        if mode == 'uimm':
            mtxt = '[%s, #%d]' % (b, off) if off else '[%s]' % b
        elif mode == 'unscaled':
            mtxt = '[%s, #%d]' % (b, imm) if imm else '[%s]' % b
        elif mode == 'pre':
            mtxt = '[%s, #%d]!' % (b, imm)
        elif mode == 'post':
            mtxt = '[%s], #%d' % (b, imm)
        else:
            ext = 'lsl' if option == 3 else EXT_NAMES[option]
            amt = scale if S else 0
            rmt = xn(rm, option & 1)
            if option == 3 and not S:
                mtxt = '[%s, %s]' % (b, rmt)
            elif S:
                mtxt = '[%s, %s, %s #%d]' % (b, rmt, ext, amt)
            else:
                mtxt = '[%s, %s, %s]' % (b, rmt, ext)
        meta = {'base': rn, 'align': msize // 8,
                'disp': off if mode == 'uimm' else (imm if mode in ('unscaled', 'pre') else 0)}
        if mode == 'reg':
            meta['index'] = rm
        if wback and not V and rn == rt and rn != 31:
            meta['unpredictable'] = True
        return Insn(form, '%s %s, %s' % (name, reg, mtxt), op, meta=meta)
    return None


def ldst_pair(w):
    opc, V, mode, L = bits(w, 31, 30), bits(w, 26, 26), bits(w, 24, 23), bits(w, 22, 22)
    imm7, rt2, rn, rt = bits(w, 21, 15), bits(w, 14, 10), bits(w, 9, 5), bits(w, 4, 0)
    if mode == 0:
        return None  # no-allocate pairs (LDNP/STNP) are not in Rail's output
    if V:
        if opc == 3: return None
        scale = 2 + opc
        signed = False
    else:
        if opc == 3 or (opc == 1 and not L) or opc == 1 and L == 0:
            return None
        signed = opc == 1
        scale = 3 if opc == 2 else 2
    msize = 8 << scale
    off = sext(imm7, 7) << scale
    kind = ('', 'post', 'off', 'pre')[mode]

    def op(m):
        check_sp_align(m, rn)
        base = m.rx(rn, zr=False)
        addr = base if kind == 'post' else (base + off) & M64
        nb = msize // 8
        if L:
            d1 = m.mem.read(addr, nb)
            d2 = m.mem.read((addr + nb) & M64, nb)
            if V:
                m.wv(rt, d1, msize)
                m.wv(rt2, d2, msize)
            elif signed:
                m.wx(rt, sext(d1, 32), 64)
                m.wx(rt2, sext(d2, 32), 64)
            else:
                m.wx(rt, d1, msize)
                m.wx(rt2, d2, msize)
        else:
            if V:
                d1, d2 = m.rv(rt, msize), m.rv(rt2, msize)
            else:
                d1, d2 = m.rx(rt, msize), m.rx(rt2, msize)
            m.mem.write(addr, nb, d1)
            m.mem.write((addr + nb) & M64, nb, d2)
        if kind != 'off':
            m.wx(rn, (base + off) & M64, zr=False)
        nextpc(m)
    name = ('ldp' if L else 'stp') + ('sw' if signed else '')
    if V:
        r1, r2 = vname(rt, msize), vname(rt2, msize)
    else:
        r1, r2 = xn(rt, msize == 64 or signed), xn(rt2, msize == 64 or signed)
    b = xn(rn, 1, True)
    if kind == 'off':
        mtxt = '[%s, #%d]' % (b, off) if off else '[%s]' % b
    elif kind == 'pre':
        mtxt = '[%s, #%d]!' % (b, off)
    else:
        mtxt = '[%s], #%d' % (b, off)
    form = '%s_%s_%s' % (name.upper(), ('s', 'd', 'q')[opc] if V else ('x' if msize == 64 else 'w'), kind)
    meta = {'base': rn, 'align': msize // 8, 'disp': 0 if kind == 'post' else off}
    if (L and rt == rt2) or (kind != 'off' and not V and rn in (rt, rt2) and rn != 31):
        meta['unpredictable'] = True
    return Insn(form, '%s %s, %s, %s' % (name, r1, r2, mtxt), op, meta=meta)


def simd_ldst_multi(w, pc):
    """LD1-LD4/ST1-ST4 (multiple structures), offset and post-index forms; Rail emits LD2."""
    Q, L, post = bits(w, 30, 30), bits(w, 22, 22), bits(w, 23, 23)
    rm, opcode, size, rn, rt = bits(w, 20, 16), bits(w, 15, 12), bits(w, 11, 10), bits(w, 9, 5), bits(w, 4, 0)
    if not post and rm != 0:
        return None
    table = {0b0000: (4, 1), 0b0010: (1, 4), 0b0100: (3, 1), 0b0110: (1, 3), 0b0111: (1, 1), 0b1000: (2, 1), 0b1010: (1, 2)}
    if opcode not in table:
        return None
    selem, rpt = table[opcode]
    if size == 3 and not Q and selem != 1:
        return None
    datasize = 128 if Q else 64
    esize = 8 << size
    elements = datasize // esize
    ebytes = esize // 8
    total = rpt * selem * elements * ebytes

    def op(m):
        check_sp_align(m, rn)
        address = m.rx(rn, zr=False)
        offs = 0
        if L:
            regs = {}
        for r in range(rpt):
            for e in range(elements):
                tt = (rt + r) % 32
                for s in range(selem):
                    reg = (tt + s) % 32
                    a = (address + offs) & M64
                    if L:
                        cur = regs.get(reg, 0)
                        cur |= m.mem.read(a, ebytes) << (e * esize)
                        regs[reg] = cur
                    else:
                        m.mem.write(a, ebytes, (m.v[reg] >> (e * esize)) & ones(esize))
                    offs += ebytes
        if L:
            for reg, val in regs.items():
                m.v[reg] = val & ones(datasize)
        if post:
            if rm == 31:
                m.wx(rn, (address + total) & M64, zr=False)
            else:
                m.wx(rn, (address + m.rx(rm)) & M64, zr=False)
        nextpc(m)
    arr = ('8b', '16b', '4h', '8h', '2s', '4s', '1d', '2d')[size * 2 + Q]
    nregs = selem * rpt
    regs = ', '.join('v%d.%s' % ((rt + i) % 32, arr) for i in range(nregs))
    name = '%s%d' % ('ld' if L else 'st', selem)
    b = xn(rn, 1, True)
    if post:
        mtxt = '[%s], #%d' % (b, total) if rm == 31 else '[%s], %s' % (b, xn(rm, 1))
    else:
        mtxt = '[%s]' % b
    meta = {'base': rn, 'align': ebytes}
    if post and rm != 31:
        meta['index'] = rm
    return Insn('%s_%s%s' % (name.upper(), arr, '_post' if post else ''), '%s { %s }, %s' % (name, regs, mtxt), op, meta=meta)


# ---------------------------------------------------------------- data processing, register

def dp_reg(w, pc):
    sf = bits(w, 31, 31)
    N = 64 if sf else 32
    rd, rn, rm = bits(w, 4, 0), bits(w, 9, 5), bits(w, 20, 16)
    op1, op2 = bits(w, 28, 28), bits(w, 24, 21)
    if op1 == 0 and op2 >> 3 == 0:  # logical (shifted register)
        opc, shift, Nb, imm6 = bits(w, 30, 29), bits(w, 23, 22), bits(w, 21, 21), bits(w, 15, 10)
        if not sf and imm6 >> 5:
            return None

        def op(m):
            o1 = m.rx(rn, N)
            o2 = shift_reg(m.rx(rm, N), shift, imm6, N)
            if Nb: o2 = ~o2 & ones(N)
            if opc in (0, 3): r = o1 & o2
            elif opc == 1: r = o1 | o2
            else: r = o1 ^ o2
            if opc == 3:
                m.nzcv = ((r >> (N - 1)) << 3) | ((1 if r == 0 else 0) << 2)
            m.wx(rd, r, N)
            nextpc(m)
        name = (('and', 'orr', 'eor', 'ands'), ('bic', 'orn', 'eon', 'bics'))[Nb][opc]
        form = '%s_reg_%s' % (name.upper(), 'x' if sf else 'w')
        sh = ', %s #%d' % (SHIFT_NAMES[shift], imm6) if (shift or imm6) else ''
        if opc == 1 and not Nb and rn == 31 and not shift and not imm6:
            text = 'mov %s, %s' % (xn(rd, sf), xn(rm, sf))
        elif opc == 1 and Nb and rn == 31:
            text = 'mvn %s, %s%s' % (xn(rd, sf), xn(rm, sf), sh)
        elif opc == 3 and not Nb and rd == 31:
            text = 'tst %s, %s%s' % (xn(rn, sf), xn(rm, sf), sh)
        else:
            text = '%s %s, %s, %s%s' % (name, xn(rd, sf), xn(rn, sf), xn(rm, sf), sh)
        return Insn(form, text, op)
    if op1 == 0 and op2 >> 3 == 1 and not op2 & 1:  # add/subtract (shifted register)
        sub, S, shift, imm6 = bits(w, 30, 30), bits(w, 29, 29), bits(w, 23, 22), bits(w, 15, 10)
        if shift == 3 or (not sf and imm6 >> 5):
            return None

        def op(m):
            o1 = m.rx(rn, N)
            o2 = shift_reg(m.rx(rm, N), shift, imm6, N)
            if sub:
                r, nzcv = add_with_carry(o1, ~o2, 1, N)
            else:
                r, nzcv = add_with_carry(o1, o2, 0, N)
            if S: m.nzcv = nzcv
            m.wx(rd, r, N)
            nextpc(m)
        name = ('sub' if sub else 'add') + ('s' if S else '')
        sh = ', %s #%d' % (SHIFT_NAMES[shift], imm6) if (shift or imm6) else ''
        if S and rd == 31:
            text = '%s %s, %s%s' % ('cmp' if sub else 'cmn', xn(rn, sf), xn(rm, sf), sh)
        elif sub and rn == 31:
            text = '%s %s, %s%s' % ('negs' if S else 'neg', xn(rd, sf), xn(rm, sf), sh)
        else:
            text = '%s %s, %s, %s%s' % (name, xn(rd, sf), xn(rn, sf), xn(rm, sf), sh)
        return Insn('%s_sreg_%s' % (name.upper(), 'x' if sf else 'w'), text, op)
    if op1 == 0 and op2 >> 3 == 1 and op2 & 1:  # add/subtract (extended register)
        sub, S, opt, option, imm3 = bits(w, 30, 30), bits(w, 29, 29), bits(w, 23, 22), bits(w, 15, 13), bits(w, 12, 10)
        if opt or imm3 > 4:
            return None

        def op(m):
            o1 = m.rx(rn, N, zr=False)
            o2 = extend_reg(m.rx(rm), option, imm3, N)
            if sub:
                r, nzcv = add_with_carry(o1, ~o2, 1, N)
            else:
                r, nzcv = add_with_carry(o1, o2, 0, N)
            if S: m.nzcv = nzcv
            m.wx(rd, r, N, zr=bool(S))
            nextpc(m)
        name = ('sub' if sub else 'add') + ('s' if S else '')
        is_lsl = (rd == 31 and not S or rn == 31) and option == (3 if sf else 2)
        ext = ('lsl' if imm3 else '') if is_lsl else EXT_NAMES[option]
        ext = (', %s #%d' % (ext, imm3) if imm3 else (', ' + ext if ext else ''))
        rmname = xn(rm, sf and (option & 3) == 3)
        if S and rd == 31:
            text = '%s %s, %s%s' % ('cmp' if sub else 'cmn', xn(rn, sf, True), rmname, ext)
        else:
            text = '%s %s, %s, %s%s' % (name, xn(rd, sf, not S), xn(rn, sf, True), rmname, ext)
        return Insn('%s_ereg_%s' % (name.upper(), 'x' if sf else 'w'), text, op)
    if op1 == 1 and op2 == 0 and bits(w, 15, 10) == 0:  # ADC/SBC
        sub, S = bits(w, 30, 30), bits(w, 29, 29)

        def op(m):
            o2 = m.rx(rm, N)
            if sub: o2 = ~o2
            r, nzcv = add_with_carry(m.rx(rn, N), o2, (m.nzcv >> 1) & 1, N)
            if S: m.nzcv = nzcv
            m.wx(rd, r, N)
            nextpc(m)
        name = ('sbc' if sub else 'adc') + ('s' if S else '')
        return Insn('%s_%s' % (name.upper(), 'x' if sf else 'w'), '%s %s, %s, %s' % (name, xn(rd, sf), xn(rn, sf), xn(rm, sf)), op)
    if op1 == 1 and op2 == 2 and bits(w, 29, 29) and not bits(w, 10, 10) and not bits(w, 4, 4):  # CCMP/CCMN
        sub, cond, isimm, nzcv_imm = bits(w, 30, 30), bits(w, 15, 12), bits(w, 11, 11), bits(w, 3, 0)

        def op(m):
            if condition_holds(cond, m.nzcv):
                o2 = rm if isimm else m.rx(rm, N)
                if sub:
                    _, f = add_with_carry(m.rx(rn, N), ~o2, 1, N)
                else:
                    _, f = add_with_carry(m.rx(rn, N), o2, 0, N)
                m.nzcv = f
            else:
                m.nzcv = nzcv_imm
            nextpc(m)
        name = 'ccmp' if sub else 'ccmn'
        o2t = '#%d' % rm if isimm else xn(rm, sf)
        return Insn('%s_%s_%s' % (name.upper(), 'imm' if isimm else 'reg', 'x' if sf else 'w'),
                    '%s %s, %s, #%d, %s' % (name, xn(rn, sf), o2t, nzcv_imm, COND[cond]), op)
    if op1 == 1 and op2 == 4 and not bits(w, 29, 29) and bits(w, 11, 11) == 0:  # conditional select
        o, cond, o2 = bits(w, 30, 30), bits(w, 15, 12), bits(w, 10, 10)

        def op(m):
            if condition_holds(cond, m.nzcv):
                r = m.rx(rn, N)
            else:
                r = m.rx(rm, N)
                if o: r = ~r
                if o2: r = r + 1
            m.wx(rd, r, N)
            nextpc(m)
        name = (('csel', 'csinc'), ('csinv', 'csneg'))[o][o2]
        inv = COND[cond ^ 1]
        if o == 0 and o2 == 1 and rn == 31 and rm == 31 and cond >> 1 != 7:
            text = 'cset %s, %s' % (xn(rd, sf), inv)
        elif o == 1 and o2 == 0 and rn == 31 and rm == 31 and cond >> 1 != 7:
            text = 'csetm %s, %s' % (xn(rd, sf), inv)
        elif rn == rm and cond >> 1 != 7 and (o, o2) != (0, 0) and rn != 31:
            text = '%s %s, %s, %s' % ({(0, 1): 'cinc', (1, 0): 'cinv', (1, 1): 'cneg'}[(o, o2)], xn(rd, sf), xn(rn, sf), inv)
        else:
            text = '%s %s, %s, %s, %s' % (name, xn(rd, sf), xn(rn, sf), xn(rm, sf), COND[cond])
        return Insn('%s_%s' % (name.upper(), 'x' if sf else 'w'), text, op)
    if op1 == 1 and op2 == 6:
        if bits(w, 30, 30) == 0 and not bits(w, 29, 29):  # data-processing (2 source)
            opcode = bits(w, 15, 10)
            names = {2: 'udiv', 3: 'sdiv', 8: 'lsl', 9: 'lsr', 10: 'asr', 11: 'ror'}
            if opcode not in names:
                return None

            def op(m):
                a, b = m.rx(rn, N), m.rx(rm, N)
                if opcode == 2:
                    r = 0 if b == 0 else a // b
                elif opcode == 3:
                    sa, sb = sext(a, N), sext(b, N)
                    if sb == 0:
                        r = 0
                    else:
                        q = abs(sa) // abs(sb)  # RoundTowardsZero
                        r = q if (sa < 0) == (sb < 0) else -q
                else:
                    r = shift_reg(a, opcode - 8, b % N, N)
                m.wx(rd, r, N)
                nextpc(m)
            name = names[opcode]
            form = '%s%s_%s' % (name.upper(), 'V' if opcode >= 8 else '', 'x' if sf else 'w')
            return Insn(form, '%s %s, %s, %s' % (name, xn(rd, sf), xn(rn, sf), xn(rm, sf)), op)
        if bits(w, 30, 30) == 1 and not bits(w, 29, 29) and rm == 0:  # data-processing (1 source)
            opcode = bits(w, 15, 10)
            if opcode > 5 or (opcode == 3 and not sf):
                return None

            def op(m):
                a = m.rx(rn, N)
                if opcode == 0:
                    r = int(format(a, '0%db' % N)[::-1], 2)
                elif opcode in (1, 2, 3):
                    cont = (16, 32 if sf else 64, 64)[opcode - 1]
                    if opcode == 2 and not sf:
                        cont = 32
                    r = 0
                    for c in range(0, N, cont):
                        chunk = (a >> c) & ones(cont)
                        chunk = int.from_bytes(chunk.to_bytes(cont // 8, 'little'), 'big')
                        r |= chunk << c
                elif opcode == 4:
                    r = N - a.bit_length()
                else:
                    s = a >> (N - 1)
                    t = (a ^ (a << 1)) & ones(N)  # CountLeadingSignBits = CLZ(x<N-1:1> EOR x<N-2:0>)
                    t >>= 1
                    r = (N - 1) - t.bit_length()
                    del s
                m.wx(rd, r, N)
                nextpc(m)
            name = ('rbit', 'rev16', 'rev32' if sf else 'rev', 'rev', 'clz', 'cls')[opcode]
            return Insn('%s_%s' % (name.upper(), 'x' if sf else 'w'), '%s %s, %s' % (name, xn(rd, sf), xn(rn, sf)), op)
        return None
    if op1 == 1 and op2 >> 3 == 1:  # data-processing (3 source)
        op54, op31, o0, ra = bits(w, 30, 29), bits(w, 23, 21), bits(w, 15, 15), bits(w, 14, 10)
        if op54:
            return None
        if op31 == 0:
            def op(m):
                p = m.rx(rn, N) * m.rx(rm, N)
                r = m.rx(ra, N) - p if o0 else m.rx(ra, N) + p
                m.wx(rd, r, N)
                nextpc(m)
            name = 'msub' if o0 else 'madd'
            if ra == 31:
                text = '%s %s, %s, %s' % ('mneg' if o0 else 'mul', xn(rd, sf), xn(rn, sf), xn(rm, sf))
            else:
                text = '%s %s, %s, %s, %s' % (name, xn(rd, sf), xn(rn, sf), xn(rm, sf), xn(ra, sf))
            return Insn('%s_%s' % (name.upper(), 'x' if sf else 'w'), text, op)
        if not sf:
            return None
        if op31 in (2, 6) and not o0:
            signed = op31 == 2

            def op(m):
                a, b = m.rx(rn), m.rx(rm)
                if signed: a, b = sext(a, 64), sext(b, 64)
                m.wx(rd, ((a * b) >> 64) & M64)
                nextpc(m)
            name = 'smulh' if signed else 'umulh'
            return Insn(name.upper(), '%s %s, %s, %s' % (name, xn(rd, 1), xn(rn, 1), xn(rm, 1)), op)
        if op31 in (1, 5):
            signed = op31 == 1

            def op(m):
                a, b = m.rx(rn, 32), m.rx(rm, 32)
                if signed: a, b = sext(a, 32), sext(b, 32)
                r = m.rx(ra) - a * b if o0 else m.rx(ra) + a * b
                m.wx(rd, r)
                nextpc(m)
            name = ('s' if signed else 'u') + ('msubl' if o0 else 'maddl')
            if ra == 31:
                text = '%s %s, %s, %s' % (('s' if signed else 'u') + ('mnegl' if o0 else 'mull'), xn(rd, 1), xn(rn, 0), xn(rm, 0))
            else:
                text = '%s %s, %s, %s, %s' % (name, xn(rd, 1), xn(rn, 0), xn(rm, 0), xn(ra, 1))
            return Insn(name.upper(), text, op)
        return None
    return None


# ---------------------------------------------------------------- SIMD and floating point

FTYPE = {0: 32, 1: 64, 3: 16}


def fpstate(m):
    return fp.FPState(m.fpcr, m.fpsr)


def simd_fp(w, pc):
    if bits(w, 30, 30) == 0 and bits(w, 28, 24) == 0b11110 and bits(w, 21, 21) == 1 and bits(w, 15, 10) == 0:
        return fp_int_conv(w)
    if bits(w, 31, 31) == 0 and bits(w, 28, 24) == 0b11110 and bits(w, 30, 30) == 0 and bits(w, 21, 21) == 1:
        return fp_scalar(w, pc)
    if bits(w, 31, 29) == 0 and bits(w, 28, 24) == 0b11111:  # M == 0, S == 0
        return fp_3src(w)
    if bits(w, 31, 31) == 0 and bits(w, 28, 24) == 0b01110:
        return simd_vec(w)
    if bits(w, 31, 31) == 0 and bits(w, 28, 23) == 0b011110 and bits(w, 22, 19) and bits(w, 10, 10):
        return simd_shift_imm(w)
    return None


def fp_scalar(w, pc):
    typ = bits(w, 23, 22)
    if typ == 2 or bits(w, 29, 29):
        return None
    N = FTYPE[typ]
    rd, rn, rm = bits(w, 4, 0), bits(w, 9, 5), bits(w, 20, 16)
    def r(i):
        return vname(i, N)
    if bits(w, 11, 10) == 2:  # 2-source
        opcode = bits(w, 15, 12)
        names = ('fmul', 'fdiv', 'fadd', 'fsub', 'fmax', 'fmin', 'fmaxnm', 'fminnm', 'fnmul')
        if opcode > 8:
            return None

        def op(m):
            st = fpstate(m)
            a, b = m.rv(rn, N), m.rv(rm, N)
            if opcode == 0: res = fp.fp_mul(a, b, N, st)
            elif opcode == 1: res = fp.fp_div(a, b, N, st)
            elif opcode == 2: res = fp.fp_add(a, b, N, st)
            elif opcode == 3: res = fp.fp_add(a, b, N, st, neg2=True)
            elif opcode in (4, 5, 6, 7):
                res = fp.fp_minmax(a, b, N, st, opcode in (4, 6), opcode >= 6)
            else: res = fp.fp_neg(fp.fp_mul(a, b, N, st), N)
            m.wv(rd, res, N)
            m.fpsr = st.fpsr
            nextpc(m)
        return Insn('%s_%s' % (names[opcode].upper(), N), '%s %s, %s, %s' % (names[opcode], r(rd), r(rn), r(rm)), op)
    if bits(w, 14, 10) == 0b10000:  # 1-source
        opcode = bits(w, 20, 15)
        if opcode in (0, 1, 2, 3):
            def op(m):
                st = fpstate(m)
                a = m.rv(rn, N)
                if opcode == 0: res = a
                elif opcode == 1: res = fp.fp_abs(a, N)
                elif opcode == 2: res = fp.fp_neg(a, N)
                else: res = fp.fp_sqrt(a, N, st)
                m.wv(rd, res, N)
                m.fpsr = st.fpsr
                nextpc(m)
            name = ('fmov', 'fabs', 'fneg', 'fsqrt')[opcode]
            return Insn('%s_%s' % (name.upper(), N), '%s %s, %s' % (name, r(rd), r(rn)), op)
        if opcode in (4, 5, 7):
            N2 = {4: 32, 5: 64, 7: 16}[opcode]
            if N2 == N:
                return None

            def op(m):
                st = fpstate(m)
                m.wv(rd, fp.fp_convert(m.rv(rn, N), N, N2, st), N2)
                m.fpsr = st.fpsr
                nextpc(m)
            return Insn('FCVT_%s_%s' % (N2, N), 'fcvt %s, %s' % (vname(rd, N2), r(rn)), op)
        if opcode >> 3 == 1 and opcode != 0b001101:
            rm_code = opcode & 7
            names = {0: 'frintn', 1: 'frintp', 2: 'frintm', 3: 'frintz', 4: 'frinta', 6: 'frintx', 7: 'frinti'}
            if rm_code not in names:
                return None

            def op(m):
                st = fpstate(m)
                rmode = {0: fp.RN, 1: fp.RP, 2: fp.RM, 3: fp.RZ, 4: 4}.get(rm_code, st.rmode)
                m.wv(rd, fp.fp_round_int(m.rv(rn, N), N, st, rmode, rm_code == 6), N)
                m.fpsr = st.fpsr
                nextpc(m)
            return Insn('%s_%s' % (names[rm_code].upper(), N), '%s %s, %s' % (names[rm_code], r(rd), r(rn)), op)
        return None
    if bits(w, 13, 10) == 0b1000 and bits(w, 15, 14) == 0:  # compare
        opc2 = bits(w, 4, 0)
        if opc2 & 0b00111:
            return None
        with_zero, signal_all = bool(opc2 & 8), bool(opc2 & 16)

        def op(m):
            st = fpstate(m)
            b = 0 if with_zero else m.rv(rm, N)
            m.nzcv = fp.fp_compare(m.rv(rn, N), b, N, st, signal_all)
            m.fpsr = st.fpsr
            nextpc(m)
        name = 'fcmpe' if signal_all else 'fcmp'
        return Insn('%s%s_%s' % (name.upper(), '_zero' if with_zero else '', N),
                    '%s %s, %s' % (name, r(rn), '#0.0' if with_zero else r(rm)), op)
    if bits(w, 12, 10) == 0b100 and bits(w, 9, 5) == 0:  # FMOV (scalar, immediate)
        imm8 = bits(w, 20, 13)
        val = vfp_expand_imm(imm8, N)

        def op(m):
            m.wv(rd, val, N)
            nextpc(m)
        return Insn('FMOV_imm_%s' % N, 'fmov %s, #%s' % (r(rd), fmov_imm_text(imm8)), op)
    if bits(w, 11, 10) == 3:  # FCSEL
        cond = bits(w, 15, 12)

        def op(m):
            m.wv(rd, m.rv(rn, N) if condition_holds(cond, m.nzcv) else m.rv(rm, N), N)
            nextpc(m)
        return Insn('FCSEL_%s' % N, 'fcsel %s, %s, %s, %s' % (r(rd), r(rn), r(rm), COND[cond]), op)
    if bits(w, 11, 10) == 1:  # FCCMP/FCCMPE
        cond, sig, nzcv_imm = bits(w, 15, 12), bits(w, 4, 4), bits(w, 3, 0)

        def op(m):
            if condition_holds(cond, m.nzcv):
                st = fpstate(m)
                m.nzcv = fp.fp_compare(m.rv(rn, N), m.rv(rm, N), N, st, bool(sig))
                m.fpsr = st.fpsr
            else:
                m.nzcv = nzcv_imm
            nextpc(m)
        name = 'fccmpe' if sig else 'fccmp'
        return Insn('%s_%s' % (name.upper(), N), '%s %s, %s, #%d, %s' % (name, r(rn), r(rm), nzcv_imm, COND[cond]), op)
    return None


def vfp_expand_imm(imm8, N):
    """VFPExpandImm(imm8)."""
    E = {16: 5, 32: 8, 64: 11}[N]
    F = N - E - 1
    sign = imm8 >> 7
    b6 = (imm8 >> 6) & 1
    exp = ((b6 ^ 1) << (E - 1)) | (replicate(b6, 1, E - 3) << 2) | ((imm8 >> 4) & 3)
    frac = (imm8 & 15) << (F - 4)
    return (sign << (N - 1)) | (exp << F) | frac


def fmov_imm_text(imm8):
    v = vfp_expand_imm(imm8, 64)
    f = struct.unpack('<d', v.to_bytes(8, 'little'))[0]
    return '%.8f' % f


def fp_3src(w):
    typ = bits(w, 23, 22)
    if typ == 2:
        return None
    N = FTYPE[typ]
    o1, o0 = bits(w, 21, 21), bits(w, 15, 15)
    rd, rn, rm, ra = bits(w, 4, 0), bits(w, 9, 5), bits(w, 20, 16), bits(w, 14, 10)

    def op(m):
        st = fpstate(m)
        # FMADD: a + n*m; FMSUB: a - n*m; FNMADD: -a - n*m; FNMSUB: -a + n*m
        res = fp.fp_muladd(m.rv(ra, N), m.rv(rn, N), m.rv(rm, N), N, st,
                           neg_add=bool(o1), neg_prod=bool(o0 ^ o1))
        m.wv(rd, res, N)
        m.fpsr = st.fpsr
        nextpc(m)
    name = (('fmadd', 'fmsub'), ('fnmadd', 'fnmsub'))[o1][o0]
    return Insn('%s_%s' % (name.upper(), N), '%s %s, %s, %s, %s' % (name, vname(rd, N), vname(rn, N), vname(rm, N), vname(ra, N)), op)


def fp_int_conv(w):
    sf, typ, rmode, opcode = bits(w, 31, 31), bits(w, 23, 22), bits(w, 20, 19), bits(w, 18, 16)
    rd, rn = bits(w, 4, 0), bits(w, 9, 5)
    if bits(w, 29, 29):
        return None
    M = 64 if sf else 32
    if opcode in (6, 7):  # FMOV (general)
        if typ == 2:
            if not (sf and rmode == 1):
                return None

            def op(m):
                if opcode == 6:
                    m.wx(rd, m.v[rn] >> 64)
                else:
                    m.v[rd] = (m.v[rd] & M64) | (m.rx(rn) << 64)
                nextpc(m)
            text = ('fmov %s, v%d.d[1]' % (xn(rd, 1), rn)) if opcode == 6 else ('fmov v%d.d[1], %s' % (rd, xn(rn, 1)))
            return Insn('FMOV_%s_d1' % ('to_x' if opcode == 6 else 'from_x'), text, op)
        if rmode != 0 or typ not in (0, 1, 3):
            return None
        N = FTYPE[typ]
        if (N == 32 and sf) or (N == 64 and not sf):
            return None

        def op(m):
            if opcode == 6:
                m.wx(rd, m.rv(rn, N), M)
            else:
                m.wv(rd, m.rx(rn, N), N)
            nextpc(m)
        if opcode == 6:
            return Insn('FMOV_to_gp_%s_%s' % (M, N), 'fmov %s, %s' % (xn(rd, sf), vname(rn, N)), op)
        return Insn('FMOV_from_gp_%s_%s' % (N, M), 'fmov %s, %s' % (vname(rd, N), xn(rn, sf)), op)
    if typ == 2:
        return None
    N = FTYPE[typ]
    if opcode in (2, 3) and rmode == 0:  # SCVTF / UCVTF
        unsigned = opcode == 3

        def op(m):
            st = fpstate(m)
            v = m.rx(rn, M)
            if not unsigned: v = sext(v, M)
            m.wv(rd, fp.int_to_fp(v, N, st), N)
            m.fpsr = st.fpsr
            nextpc(m)
        name = 'ucvtf' if unsigned else 'scvtf'
        return Insn('%s_%s_%s' % (name.upper(), N, M), '%s %s, %s' % (name, vname(rd, N), xn(rn, sf)), op)
    if opcode in (0, 1) or (opcode in (4, 5) and rmode == 0):  # FCVT{N,P,M,Z,A}{S,U}
        unsigned = opcode & 1
        rnd = 4 if opcode in (4, 5) else (fp.RN, fp.RP, fp.RM, fp.RZ)[rmode]

        def op(m):
            st = fpstate(m)
            m.wx(rd, fp.fp_to_int(m.rv(rn, N), N, M, st, bool(unsigned), rnd), M)
            m.fpsr = st.fpsr
            nextpc(m)
        letter = 'a' if opcode in (4, 5) else 'npmz'[rmode]
        name = 'fcvt%s%s' % (letter, 'u' if unsigned else 's')
        return Insn('%s_%s_%s' % (name.upper(), M, N), '%s %s, %s' % (name, xn(rd, sf), vname(rn, N)), op)
    return None


VARR = ('8b', '16b', '4h', '8h', '2s', '4s', '1d', '2d')


def lanes(v, esize, n):
    return [(v >> (i * esize)) & ones(esize) for i in range(n)]


def pack(vals, esize):
    out = 0
    for i, x in enumerate(vals):
        out |= (x & ones(esize)) << (i * esize)
    return out


def simd_vec(w):
    Q, U = bits(w, 30, 30), bits(w, 29, 29)
    rd, rn, rm = bits(w, 4, 0), bits(w, 9, 5), bits(w, 20, 16)
    datasize = 128 if Q else 64
    # Advanced SIMD copy: DUP (element), UMOV, INS
    if bits(w, 28, 21) == 0b01110000 and bits(w, 15, 15) == 0 and bits(w, 10, 10) == 1:
        imm5, imm4 = bits(w, 20, 16), bits(w, 14, 11)
        if imm5 & 15 == 0:
            return None
        size = (imm5 & -imm5).bit_length() - 1
        esize = 8 << size
        index = imm5 >> (size + 1)
        if U == 0 and imm4 == 0:  # DUP (element)
            if size == 3 and not Q:
                return None

            def op(m):
                e = (m.v[rn] >> (index * esize)) & ones(esize)
                m.v[rd] = replicate(e, esize, datasize)
                nextpc(m)
            arr = VARR[size * 2 + Q]
            return Insn('DUP_elem_%s' % arr, 'dup v%d.%s, v%d.%s[%d]' % (rd, arr, rn, 'bhsd'[size], index), op)
        if U == 0 and imm4 in (5, 7):  # SMOV / UMOV
            signed = imm4 == 5
            if signed or (Q and size != 3) or (not Q and size == 3):
                return None

            def op(m):
                e = (m.v[rn] >> (index * esize)) & ones(esize)
                m.wx(rd, e, 64 if Q else 32)
                nextpc(m)
            alias = (Q and size == 3) or (not Q and size == 2)
            text = '%s %s, v%d.%s[%d]' % ('mov' if alias else 'umov', xn(rd, Q), rn, 'bhsd'[size], index)
            return Insn('UMOV_%s' % 'bhsd'[size], text, op)
        if U == 1 and Q:  # INS (element)
            index2 = imm4 >> size

            def op(m):
                e = (m.v[rn] >> (index2 * esize)) & ones(esize)
                m.v[rd] = (m.v[rd] & ~(ones(esize) << (index * esize))) | (e << (index * esize))
                nextpc(m)
            return Insn('INS_elem_%s' % 'bhsd'[size], 'mov v%d.%s[%d], v%d.%s[%d]' % (rd, 'bhsd'[size], index, rn, 'bhsd'[size], index2), op)
        if U == 0 and imm4 == 3 and Q:  # INS (general)
            def op(m):
                m.v[rd] = (m.v[rd] & ~(ones(esize) << (index * esize))) | (m.rx(rn, esize) << (index * esize))
                nextpc(m)
            return Insn('INS_gen_%s' % 'bhsd'[size], 'mov v%d.%s[%d], %s' % (rd, 'bhsd'[size], index, xn(rn, size == 3)), op)
        return None
    size = bits(w, 23, 22)
    # three same
    if bits(w, 21, 21) == 1 and bits(w, 10, 10) == 1:
        opcode = bits(w, 15, 11)
        if opcode in (0b11010, 0b11011, 0b11111) and bits(w, 23, 23) == 0 or (opcode == 0b11010 and U == 0):
            a, sz = bits(w, 23, 23), bits(w, 22, 22)
            if sz and not Q:
                return None
            key = (U, a, opcode)
            names = {(0, 0, 0b11010): 'fadd', (0, 1, 0b11010): 'fsub', (1, 0, 0b11011): 'fmul',
                     (1, 0, 0b11111): 'fdiv', (1, 0, 0b11010): 'faddp'}
            if key not in names:
                return None
            name = names[key]
            esize = 64 if sz else 32
            n = datasize // esize

            def op(m):
                st = fpstate(m)
                A, B = lanes(m.v[rn], esize, n), lanes(m.v[rm], esize, n)
                if name == 'faddp':
                    cat = A + B
                    res = [fp.fp_add(cat[2 * i], cat[2 * i + 1], esize, st) for i in range(n)]
                else:
                    f = {'fadd': lambda x, y: fp.fp_add(x, y, esize, st),
                         'fsub': lambda x, y: fp.fp_add(x, y, esize, st, neg2=True),
                         'fmul': lambda x, y: fp.fp_mul(x, y, esize, st),
                         'fdiv': lambda x, y: fp.fp_div(x, y, esize, st)}[name]
                    res = [f(A[i], B[i]) for i in range(n)]
                m.v[rd] = pack(res, esize)
                m.fpsr = st.fpsr
                nextpc(m)
            arr = ('2s', '4s', None, '2d')[sz * 2 + Q]
            return Insn('%s_%s' % (name.upper(), arr), '%s v%d.%s, v%d.%s, v%d.%s' % (name, rd, arr, rn, arr, rm, arr), op)
        if opcode in (0b10111, 0b10000):  # ADDP / ADD / SUB (integer)
            if size == 3 and not Q:
                return None
            esize = 8 << size
            n = datasize // esize
            if opcode == 0b10111 and U == 0:
                def op(m):
                    cat = lanes(m.v[rn], esize, n) + lanes(m.v[rm], esize, n)
                    m.v[rd] = pack([cat[2 * i] + cat[2 * i + 1] for i in range(n)], esize)
                    nextpc(m)
                name = 'addp'
            elif opcode == 0b10000:
                def op(m):
                    A, B = lanes(m.v[rn], esize, n), lanes(m.v[rm], esize, n)
                    m.v[rd] = pack([A[i] - B[i] if U else A[i] + B[i] for i in range(n)], esize)
                    nextpc(m)
                name = 'sub' if U else 'add'
            else:
                return None
            arr = VARR[size * 2 + Q]
            return Insn('%s_%s' % (name.upper(), arr), '%s v%d.%s, v%d.%s, v%d.%s' % (name, rd, arr, rn, arr, rm, arr), op)
        return None
    # permute: TRN1/TRN2/ZIP/UZP
    if bits(w, 21, 21) == 0 and bits(w, 15, 15) == 0 and bits(w, 11, 10) == 2 and U == 0:
        opcode = bits(w, 14, 12)
        if opcode not in (2, 6):
            return None
        if size == 3 and not Q:
            return None
        esize = 8 << size
        n = datasize // esize
        part = opcode >> 2

        def op(m):
            A, B = lanes(m.v[rn], esize, n), lanes(m.v[rm], esize, n)
            res = [0] * n
            for p in range(n // 2):
                res[2 * p] = A[2 * p + part]
                res[2 * p + 1] = B[2 * p + part]
            m.v[rd] = pack(res, esize)
            nextpc(m)
        arr = VARR[size * 2 + Q]
        name = 'trn2' if part else 'trn1'
        return Insn('%s_%s' % (name.upper(), arr), '%s v%d.%s, v%d.%s, v%d.%s' % (name, rd, arr, rn, arr, rm, arr), op)
    # two-register misc: SCVTF/UCVTF (vector, integer)
    if bits(w, 21, 17) == 0b10000 and bits(w, 11, 10) == 2:
        opcode = bits(w, 16, 12)
        if opcode == 0b11101 and bits(w, 23, 23) == 0:
            sz = bits(w, 22, 22)
            if sz and not Q:
                return None
            esize = 64 if sz else 32
            n = datasize // esize

            def op(m):
                st = fpstate(m)
                res = []
                for e in lanes(m.v[rn], esize, n):
                    res.append(fp.int_to_fp(e if U else sext(e, esize), esize, st))
                m.v[rd] = pack(res, esize)
                m.fpsr = st.fpsr
                nextpc(m)
            arr = ('2s', '4s', None, '2d')[sz * 2 + Q]
            name = 'ucvtf' if U else 'scvtf'
            return Insn('%s_vec_%s' % (name.upper(), arr), '%s v%d.%s, v%d.%s' % (name, rd, arr, rn, arr), op)
        return None
    return None


def simd_shift_imm(w):
    """SSHLL/USHLL (SXTL/UXTL when the shift is 0), 2 variants."""
    Q, U = bits(w, 30, 30), bits(w, 29, 29)
    immh, immb, opcode = bits(w, 22, 19), bits(w, 18, 16), bits(w, 15, 11)
    rd, rn = bits(w, 4, 0), bits(w, 9, 5)
    if opcode != 0b10100 or immh & 8:
        return None
    size = highest_set_bit(immh)
    esize = 8 << size
    shift = ((immh << 3) | immb) - esize
    n = 64 // esize

    def op(m):
        src = (m.v[rn] >> (64 * Q)) & M64
        res = []
        for e in lanes(src, esize, n):
            if not U: e = sext(e, esize)
            res.append((e << shift) & ones(2 * esize))
        m.v[rd] = pack(res, 2 * esize)
        nextpc(m)
    ta = ('8h', '4s', '2d')[size]
    tb = VARR[size * 2 + Q]
    base = 'ushll' if U else 'sshll'
    if shift == 0:
        text = '%s%s v%d.%s, v%d.%s' % ('uxtl' if U else 'sxtl', '2' if Q else '', rd, ta, rn, tb)
    else:
        text = '%s%s v%d.%s, v%d.%s, #%d' % (base, '2' if Q else '', rd, ta, rn, tb, shift)
    return Insn('%s%s_%s' % (base.upper(), '2' if Q else '', ta), text, op)
