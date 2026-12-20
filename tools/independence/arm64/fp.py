"""IEEE 754 binary32/binary64 arithmetic as the Arm ARM's pseudocode defines it for AArch64.

Written from the Arm Architecture Reference Manual (DDI 0487), shared/functions/float:
FPUnpack, FPRound, FPProcessNaN(s), FPAdd, FPSub, FPMul, FPDiv, FPSqrt, FPMulAdd, FPCompare,
FPToFixed, FixedToFP, FPConvert, FPRoundInt, FPMax/FPMin. Values are exact rationals
(fractions.Fraction) and every result is rounded once, here, by FPRound: no host float
operation decides a result, so the model does not borrow the CPU it is checked against.

FPCR fields used: DN (bit 25), FZ (bit 24), RMode (bits 23:22). AH, FIZ and NEP (FEAT_AFP)
are taken as 0, which is what the generators set. Exceptions are never trapped (Apple cores
do not implement trapping); FPSR cumulative bits: IOC 0, DZC 1, OFC 2, UFC 3, IXC 4, IDC 7.
"""
from fractions import Fraction
from math import isqrt

IOC, DZC, OFC, UFC, IXC, IDC = 1, 2, 4, 8, 16, 128
RN, RP, RM, RZ = 0, 1, 2, 3

PARAMS = {32: (8, 23), 64: (11, 52), 16: (5, 10)}  # N: (E, F)


class FPState:
    """FPCR in, FPSR cumulative flags out."""
    def __init__(self, fpcr, fpsr=0):
        self.fpcr = fpcr
        self.fpsr = fpsr

    @property
    def dn(self): return (self.fpcr >> 25) & 1

    @property
    def fz(self): return (self.fpcr >> 24) & 1

    @property
    def rmode(self): return (self.fpcr >> 22) & 3

    def exc(self, bit): self.fpsr |= bit


# FPUnpack: (type, sign, value)
ZERO, DENORM, NONZERO, INF, QNAN, SNAN = 'zero', 'denorm', 'nonzero', 'inf', 'qnan', 'snan'


def unpack(bits, N, st, fz_in=True):
    E, F = PARAMS[N]
    sign = (bits >> (N - 1)) & 1
    exp = (bits >> F) & ((1 << E) - 1)
    frac = bits & ((1 << F) - 1)
    if exp == 0:
        if frac == 0 or (fz_in and st.fz and N != 16):
            if frac != 0:
                st.exc(IDC)  # input flushed to zero
            return ZERO, sign, Fraction(0)
        return DENORM, sign, Fraction(frac, 1 << F) * Fraction(2) ** (2 - (1 << (E - 1)))
    if exp == (1 << E) - 1:
        if frac == 0:
            return INF, sign, Fraction(0)
        return (QNAN if (frac >> (F - 1)) & 1 else SNAN), sign, Fraction(0)
    return NONZERO, sign, (1 + Fraction(frac, 1 << F)) * Fraction(2) ** (exp - ((1 << (E - 1)) - 1))


def fp_zero(sign, N): return sign << (N - 1)


def fp_inf(sign, N):
    E, F = PARAMS[N]
    return (sign << (N - 1)) | (((1 << E) - 1) << F)


def fp_maxnormal(sign, N):
    E, F = PARAMS[N]
    return (sign << (N - 1)) | (((1 << E) - 2) << F) | ((1 << F) - 1)


def fp_defaultnan(N):
    E, F = PARAMS[N]
    return (((1 << E) - 1) << F) | (1 << (F - 1))


def process_nan(typ, bits, N, st):
    F = PARAMS[N][1]
    if typ == SNAN:
        st.exc(IOC)
        bits |= 1 << (F - 1)
    if st.dn:
        return fp_defaultnan(N)
    return bits


def process_nans(t1, b1, t2, b2, N, st):
    if t1 == SNAN: return True, process_nan(t1, b1, N, st)
    if t2 == SNAN: return True, process_nan(t2, b2, N, st)
    if t1 == QNAN: return True, process_nan(t1, b1, N, st)
    if t2 == QNAN: return True, process_nan(t2, b2, N, st)
    return False, 0


def process_nans3(t1, b1, t2, b2, t3, b3, N, st):
    for t, b in ((t1, b1), (t2, b2), (t3, b3)):
        if t == SNAN: return True, process_nan(t, b, N, st)
    for t, b in ((t1, b1), (t2, b2), (t3, b3)):
        if t == QNAN: return True, process_nan(t, b, N, st)
    return False, 0


def _floor_log2(v):
    # v > 0 Fraction: exponent e with 2^e <= v < 2^(e+1)
    e = v.numerator.bit_length() - v.denominator.bit_length()
    if Fraction(2) ** e > v: e -= 1
    elif Fraction(2) ** (e + 1) <= v: e += 1
    return e


def fp_round(value, N, st, rmode=None, inexact_hint=False):
    """FPRound(op, fpcr, rounding): value is a nonzero Fraction (sign included).
    inexact_hint: the true value lies strictly above |value| by less than any rounding
    boundary (used by sqrt, whose exact result is irrational)."""
    E, F = PARAMS[N]
    if rmode is None: rmode = st.rmode
    assert value != 0
    sign = 1 if value < 0 else 0
    mag = -value if sign else value
    minimum_exp = 2 - (1 << (E - 1))
    # FZ: flush a tiny result to zero (FPCR.FZ, not for half precision)
    exponent = _floor_log2(mag)
    mantissa = mag / Fraction(2) ** exponent  # in [1, 2)
    if st.fz and N != 16 and exponent < minimum_exp:
        st.exc(UFC)
        return fp_zero(sign, N)
    biased_exp = max(exponent - minimum_exp + 1, 0)
    if biased_exp == 0:
        mantissa = mantissa / Fraction(2) ** (minimum_exp - exponent)
    scaled = mantissa * (1 << F)
    int_mant = scaled.numerator // scaled.denominator
    error = scaled - int_mant
    if inexact_hint and error == 0:
        error = Fraction(1, 1 << 200)
    if biased_exp == 0 and error != 0:
        st.exc(UFC)
    if rmode == RN:
        round_up = error > Fraction(1, 2) or (error == Fraction(1, 2) and int_mant & 1)
        overflow_to_inf = True
    elif rmode == RP:
        round_up = error != 0 and sign == 0
        overflow_to_inf = sign == 0
    elif rmode == RM:
        round_up = error != 0 and sign == 1
        overflow_to_inf = sign == 1
    else:
        round_up = False
        overflow_to_inf = False
    if round_up:
        int_mant += 1
        if int_mant == 1 << F:
            biased_exp = 1
        if int_mant == 1 << (F + 1):
            biased_exp += 1
            int_mant >>= 1
    if biased_exp >= (1 << E) - 1:
        result = fp_inf(sign, N) if overflow_to_inf else fp_maxnormal(sign, N)
        st.exc(OFC)
        error = 1
    else:
        result = (sign << (N - 1)) | (biased_exp << F) | (int_mant & ((1 << F) - 1))
    if error != 0:
        st.exc(IXC)
    return result


def fp_add(b1, b2, N, st, neg2=False):
    if neg2:
        b2 ^= 1 << (N - 1)
    t1, s1, v1 = unpack(b1, N, st)
    t2, s2, v2 = unpack(b2, N, st)
    done, r = process_nans(t1, b1, t2, b2 if not neg2 else b2 ^ (1 << (N - 1)), N, st)
    if done:
        # FPSub processes the NaNs of the original operands, before the negation
        return r
    inf1, inf2 = t1 == INF, t2 == INF
    zero1, zero2 = t1 == ZERO, t2 == ZERO
    if inf1 and inf2 and s1 != s2:
        st.exc(IOC)
        return fp_defaultnan(N)
    if (inf1 and s1 == 0) or (inf2 and s2 == 0): return fp_inf(0, N)
    if (inf1 and s1 == 1) or (inf2 and s2 == 1): return fp_inf(1, N)
    if zero1 and zero2 and s1 == s2: return fp_zero(s1, N)
    r = (-v1 if s1 else v1) + (-v2 if s2 else v2)
    if r == 0:
        return fp_zero(1 if st.rmode == RM else 0, N)
    return fp_round(r, N, st)


def fp_mul(b1, b2, N, st):
    t1, s1, v1 = unpack(b1, N, st)
    t2, s2, v2 = unpack(b2, N, st)
    done, r = process_nans(t1, b1, t2, b2, N, st)
    if done: return r
    inf1, inf2 = t1 == INF, t2 == INF
    zero1, zero2 = t1 == ZERO, t2 == ZERO
    if (inf1 and zero2) or (zero1 and inf2):
        st.exc(IOC)
        return fp_defaultnan(N)
    if inf1 or inf2: return fp_inf(s1 ^ s2, N)
    if zero1 or zero2: return fp_zero(s1 ^ s2, N)
    return fp_round((v1 * v2) * (-1 if s1 ^ s2 else 1), N, st)


def fp_div(b1, b2, N, st):
    t1, s1, v1 = unpack(b1, N, st)
    t2, s2, v2 = unpack(b2, N, st)
    done, r = process_nans(t1, b1, t2, b2, N, st)
    if done: return r
    inf1, inf2 = t1 == INF, t2 == INF
    zero1, zero2 = t1 == ZERO, t2 == ZERO
    if (inf1 and inf2) or (zero1 and zero2):
        st.exc(IOC)
        return fp_defaultnan(N)
    if inf1 or zero2:
        if not inf1:
            st.exc(DZC)
        return fp_inf(s1 ^ s2, N)
    if zero1 or inf2: return fp_zero(s1 ^ s2, N)
    return fp_round((v1 / v2) * (-1 if s1 ^ s2 else 1), N, st)


def fp_sqrt(b, N, st):
    t, s, v = unpack(b, N, st)
    if t in (QNAN, SNAN): return process_nan(t, b, N, st)
    if t == ZERO: return fp_zero(s, N)
    if t == INF and s == 0: return fp_inf(0, N)
    if s == 1:
        st.exc(IOC)
        return fp_defaultnan(N)
    # floor(sqrt(v) * 2^K) with K far past the precision; exact iff the square matches
    K = 1200  # sqrt of the least denormal is 2^-537: K leaves more than 600 bits past it
    num = v.numerator << (2 * K)
    q, rem = divmod(num, v.denominator)
    r = isqrt(q)
    exact = rem == 0 and r * r == q
    return fp_round(Fraction(r, 1 << K), N, st, inexact_hint=not exact)


def fp_muladd(addend, b1, b2, N, st, neg_add=False, neg_prod=False):
    """FPMulAdd(addend, op1, op2): addend + op1*op2 with one rounding. FMSUB negates op1,
    FNMADD negates addend and op1, FNMSUB negates addend (the pseudocode's operand
    negations, applied before FPMulAdd)."""
    sb = 1 << (N - 1)
    if neg_add: addend ^= sb
    if neg_prod: b1 ^= sb
    ta, sa, va = unpack(addend, N, st)
    t1, s1, v1 = unpack(b1, N, st)
    t2, s2, v2 = unpack(b2, N, st)
    inf1, inf2, infa = t1 == INF, t2 == INF, ta == INF
    zero1, zero2, zeroa = t1 == ZERO, t2 == ZERO, ta == ZERO
    done, r = process_nans3(ta, addend, t1, b1, t2, b2, N, st)
    if ta == QNAN and ((inf1 and zero2) or (zero1 and inf2)):
        st.exc(IOC)
        return fp_defaultnan(N)
    if done: return r
    sp = s1 ^ s2
    infp = inf1 or inf2
    zerop = zero1 or zero2
    if (inf1 and zero2) or (zero1 and inf2) or (infa and infp and sa != sp):
        st.exc(IOC)
        return fp_defaultnan(N)
    if (infa and sa == 0) or (infp and sp == 0): return fp_inf(0, N)
    if (infa and sa == 1) or (infp and sp == 1): return fp_inf(1, N)
    if zeroa and zerop and sa == sp: return fp_zero(sa, N)
    r = (-va if sa else va) + (v1 * v2) * (-1 if sp else 1)
    if r == 0:
        return fp_zero(1 if st.rmode == RM else 0, N)
    return fp_round(r, N, st)


def fp_compare(b1, b2, N, st, signal_all):
    """FPCompare: returns NZCV as a 4-bit value."""
    t1, s1, v1 = unpack(b1, N, st)
    t2, s2, v2 = unpack(b2, N, st)
    if t1 in (QNAN, SNAN) or t2 in (QNAN, SNAN):
        if signal_all or t1 == SNAN or t2 == SNAN:
            st.exc(IOC)
        return 0b0011
    a = _ordered(t1, s1, v1)
    b = _ordered(t2, s2, v2)
    if a == b: return 0b0110
    if a < b: return 0b1000
    return 0b0010


def _ordered(t, s, v):
    # a key that orders -inf < finite < +inf and makes -0 == +0
    if t == INF:
        return (1 if s == 0 else -1, Fraction(0))
    return (0, -v if s else v)


def fp_neg(b, N): return b ^ (1 << (N - 1))


def fp_abs(b, N): return b & ~(1 << (N - 1))


def fp_to_int(b, N, M, st, unsigned, rmode):
    """FPToFixed(op, fbits=0, unsigned, fpcr, rounding) to an M-bit integer, saturating."""
    t, s, v = unpack(b, N, st)
    if t in (QNAN, SNAN):
        st.exc(IOC)
        return 0
    if t == INF:
        st.exc(IOC)
        if unsigned:
            return 0 if s else (1 << M) - 1
        return (1 << (M - 1)) if s else (1 << (M - 1)) - 1
    value = -v if s else v
    int_result = value.numerator // value.denominator  # RoundDown
    error = value - int_result
    if rmode == RN:
        round_up = error > Fraction(1, 2) or (error == Fraction(1, 2) and int_result & 1)
    elif rmode == RP:
        round_up = error != 0
    elif rmode == RM:
        round_up = False
    elif rmode == RZ:
        round_up = error != 0 and int_result < 0
    else:  # 4: ties away (FCVTAS)
        round_up = error > Fraction(1, 2) or (error == Fraction(1, 2) and int_result >= 0)
    if round_up:
        int_result += 1
    if unsigned:
        lo, hi = 0, (1 << M) - 1
    else:
        lo, hi = -(1 << (M - 1)), (1 << (M - 1)) - 1
    if int_result < lo or int_result > hi:
        st.exc(IOC)
        int_result = lo if int_result < lo else hi
    elif error != 0:
        st.exc(IXC)
    return int_result & ((1 << M) - 1)


def int_to_fp(i, N, st, rmode=None):
    """FixedToFP(op, fbits=0, unsigned, fpcr, rounding): i is a Python int already signed or not."""
    if i == 0:
        return fp_zero(0, N)
    return fp_round(Fraction(i), N, st, rmode)


def fp_convert(b, N_from, N_to, st):
    """FPConvert (FCVT between precisions)."""
    t, s, v = unpack(b, N_from, st)
    E2, F2 = PARAMS[N_to]
    F1 = PARAMS[N_from][1]
    if t in (QNAN, SNAN):
        if st.dn:
            if t == SNAN: st.exc(IOC)
            return fp_defaultnan(N_to)
        if t == SNAN: st.exc(IOC)
        frac = b & ((1 << F1) - 1)
        # FPConvertNaN: keep the top fraction bits, set the quiet bit
        if F2 >= F1:
            frac2 = frac << (F2 - F1)
        else:
            frac2 = frac >> (F1 - F2)
        frac2 |= 1 << (F2 - 1)
        return (s << (N_to - 1)) | (((1 << E2) - 1) << F2) | frac2
    if t == INF: return fp_inf(s, N_to)
    if t == ZERO: return fp_zero(s, N_to)
    return fp_round(-v if s else v, N_to, st)


def fp_round_int(b, N, st, rmode, exact):
    """FPRoundInt (FRINTx): exact=True for FRINTX (inexact signals IXC)."""
    t, s, v = unpack(b, N, st)
    if t in (QNAN, SNAN): return process_nan(t, b, N, st)
    if t == INF: return fp_inf(s, N)
    if t == ZERO: return fp_zero(s, N)
    value = -v if s else v
    int_result = value.numerator // value.denominator
    error = value - int_result
    if rmode == RN:
        round_up = error > Fraction(1, 2) or (error == Fraction(1, 2) and int_result & 1)
    elif rmode == RP:
        round_up = error != 0
    elif rmode == RM:
        round_up = False
    elif rmode == RZ:
        round_up = error != 0 and int_result < 0
    else:
        round_up = error > Fraction(1, 2) or (error == Fraction(1, 2) and int_result >= 0)
    if round_up: int_result += 1
    if int_result == 0:
        r = fp_zero(s, N)
    else:
        # an integer-valued double is exact at this width
        r = fp_round(Fraction(int_result), N, FPState(0))
    if error != 0 and exact:
        st.exc(IXC)
    return r


def fp_minmax(b1, b2, N, st, is_max, num):
    """FPMax/FPMin, and FPMaxNum/FPMinNum when num (a single quiet NaN loses)."""
    t1, s1, v1 = unpack(b1, N, st)
    t2, s2, v2 = unpack(b2, N, st)
    if num:
        if t1 == QNAN and t2 != QNAN and t2 != SNAN:
            b1 = fp_inf(1 if is_max else 0, N); t1, s1, v1 = unpack(b1, N, st)
        elif t2 == QNAN and t1 != QNAN and t1 != SNAN:
            b2 = fp_inf(1 if is_max else 0, N); t2, s2, v2 = unpack(b2, N, st)
    done, r = process_nans(t1, b1, t2, b2, N, st)
    if done: return r
    a, b = _ordered(t1, s1, v1), _ordered(t2, s2, v2)
    if t1 == ZERO and t2 == ZERO and s1 != s2:
        # +0 > -0 for max and min
        return fp_zero(0 if is_max else 1, N)
    pick1 = (a > b) if is_max else (a < b)
    rt, rs, rv = (t1, s1, v1) if pick1 else (t2, s2, v2)
    # the result goes through FPRound for a finite nonzero (flushes a denormal under FZ)
    if rt == INF: return fp_inf(rs, N)
    if rt == ZERO: return fp_zero(rs, N)
    return fp_round(-rv if rs else rv, N, st)
