/* rt.h: the runtime of the DDC translator's C output (tools/independence/ddc).
 *
 * Written from docs/language-reference.md, docs/builtins.md, docs/NUMERICS.md and black-box runs
 * of rail_native on small programs; it shares no code with runtime/arm64 or tools/compile.rail.
 *
 * A value V is one 64-bit word:
 *   an int n is (n << 1) | 1 (63 bits, wrapping);
 *   0 is null;
 *   any other even word is a pointer: to the payload of an object of this runtime (a header word
 *   sits just before it) when it lies in the heap reservation, or else a raw C pointer that came
 *   from a foreign function (a C string or a malloc'd buffer).
 */
#ifndef RAIL_DDC_RT_H
#define RAIL_DDC_RT_H
#include <stdint.h>
#include <stddef.h>

typedef int64_t V;
typedef uint64_t U;

#define TINT(n) ((V)(((U)(int64_t)(n) << 1) | 1))
#define UNT(v) ((int64_t)(v) >> 1)
#define ISINT(v) (((v) & 1) != 0)
#define VTRUE ((V)3)
#define VFALSE ((V)1)
#define VBOOL(c) ((c) ? VTRUE : VFALSE)
#define TRUTHY(v) ((v) != VFALSE)

enum { T_CONS = 1, T_NIL = 2, T_TUP = 3, T_CLO = 4, T_ADT = 5, T_FLT = 6, T_STR = 7, T_ARR = 8,
       T_FARR = 9, T_ERR = 10 };

#define HDR(v) (((U *)(v))[-1])
#define OTYPE(v) ((int)(HDR(v) & 0xff))
#define OCOUNT(v) ((int64_t)((HDR(v) & ~(1ULL << 63)) >> 8))
#define FLD(v, i) (((V *)(v))[i])

extern char *rt_heap_lo, *rt_heap_hi;
#define INHEAP(v) ((char *)(v) >= rt_heap_lo && (char *)(v) < rt_heap_hi)
#define ISOBJ(v) (!ISINT(v) && (v) != 0 && INHEAP(v))

extern V rt_nil;

/* allocation */
V rt_alloc(int type, int64_t count, size_t payload_bytes);
V rt_perm_str(const char *bytes, size_t n);
V rt_mkstr(size_t n); /* n bytes plus a NUL, contents unset */
V rt_cons(V h, V t);
V rt_tuple(int n, ...);
V rt_adt(int64_t ctor, int n, ...);
V rt_clo(void *code, int arity, int ncap);
V rt_static_clo(void *code, int arity);
V rt_perm_float(double d);
V rt_perm_adt(int64_t ctor);
int rt_streq(V a, const char *lit);
double rt_fval(V v);
V rt_float(double d);
V rt_err_new(V msg);

/* closures: payload [code, arity, ncap, caps...] */
#define CLO_CODE(c) ((void *)FLD(c, 0))
#define CLO_CAP(c, i) FLD(c, 3 + (i))
void rt_callcheck(V c, int n);
typedef V (*F0)(V);
typedef V (*F1)(V, V);
typedef V (*F2)(V, V, V);
typedef V (*F3)(V, V, V, V);
typedef V (*F4)(V, V, V, V, V);
typedef V (*F5)(V, V, V, V, V, V);
typedef V (*F6)(V, V, V, V, V, V, V);
typedef V (*F7)(V, V, V, V, V, V, V, V);
typedef V (*F8)(V, V, V, V, V, V, V, V, V);

static inline V call1(V c, V a) { rt_callcheck(c, 1); return ((F1)CLO_CODE(c))(c, a); }
static inline V call2(V c, V a, V b) { rt_callcheck(c, 2); return ((F2)CLO_CODE(c))(c, a, b); }
static inline V call3(V c, V a, V b, V d) { rt_callcheck(c, 3); return ((F3)CLO_CODE(c))(c, a, b, d); }
static inline V call4(V c, V a, V b, V d, V e) { rt_callcheck(c, 4); return ((F4)CLO_CODE(c))(c, a, b, d, e); }
static inline V call5(V c, V a, V b, V d, V e, V f) { rt_callcheck(c, 5); return ((F5)CLO_CODE(c))(c, a, b, d, e, f); }
static inline V call6(V c, V a, V b, V d, V e, V f, V g) { rt_callcheck(c, 6); return ((F6)CLO_CODE(c))(c, a, b, d, e, f, g); }
static inline V call7(V c, V a, V b, V d, V e, V f, V g, V h) { rt_callcheck(c, 7); return ((F7)CLO_CODE(c))(c, a, b, d, e, f, g, h); }
static inline V call8(V c, V a, V b, V d, V e, V f, V g, V h, V i) { rt_callcheck(c, 8); return ((F8)CLO_CODE(c))(c, a, b, d, e, f, g, h, i); }

typedef V (*F9)(V, V, V, V, V, V, V, V, V, V);
static inline V call9(V c, V a0, V a1, V a2, V a3, V a4, V a5, V a6, V a7, V a8) { rt_callcheck(c, 9); return ((F9)CLO_CODE(c))(c, a0, a1, a2, a3, a4, a5, a6, a7, a8); }
typedef V (*F10)(V, V, V, V, V, V, V, V, V, V, V);
static inline V call10(V c, V a0, V a1, V a2, V a3, V a4, V a5, V a6, V a7, V a8, V a9) { rt_callcheck(c, 10); return ((F10)CLO_CODE(c))(c, a0, a1, a2, a3, a4, a5, a6, a7, a8, a9); }
typedef V (*F11)(V, V, V, V, V, V, V, V, V, V, V, V);
static inline V call11(V c, V a0, V a1, V a2, V a3, V a4, V a5, V a6, V a7, V a8, V a9, V a10) { rt_callcheck(c, 11); return ((F11)CLO_CODE(c))(c, a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, a10); }
typedef V (*F12)(V, V, V, V, V, V, V, V, V, V, V, V, V);
static inline V call12(V c, V a0, V a1, V a2, V a3, V a4, V a5, V a6, V a7, V a8, V a9, V a10, V a11) { rt_callcheck(c, 12); return ((F12)CLO_CODE(c))(c, a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11); }
typedef V (*F13)(V, V, V, V, V, V, V, V, V, V, V, V, V, V);
static inline V call13(V c, V a0, V a1, V a2, V a3, V a4, V a5, V a6, V a7, V a8, V a9, V a10, V a11, V a12) { rt_callcheck(c, 13); return ((F13)CLO_CODE(c))(c, a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11, a12); }
typedef V (*F14)(V, V, V, V, V, V, V, V, V, V, V, V, V, V, V);
static inline V call14(V c, V a0, V a1, V a2, V a3, V a4, V a5, V a6, V a7, V a8, V a9, V a10, V a11, V a12, V a13) { rt_callcheck(c, 14); return ((F14)CLO_CODE(c))(c, a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11, a12, a13); }
typedef V (*F15)(V, V, V, V, V, V, V, V, V, V, V, V, V, V, V, V);
static inline V call15(V c, V a0, V a1, V a2, V a3, V a4, V a5, V a6, V a7, V a8, V a9, V a10, V a11, V a12, V a13, V a14) { rt_callcheck(c, 15); return ((F15)CLO_CODE(c))(c, a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11, a12, a13, a14); }
/* program tables (emitted by the translator) */
extern const char *rt_ctor_names[];
extern const int rt_ctor_arity[];

/* operators */
V rt_add(V a, V b);
V rt_sub(V a, V b);
V rt_mul(V a, V b);
V rt_div(V a, V b);
V rt_mod(V a, V b);
V rt_fadd(V a, V b);
V rt_fsub(V a, V b);
V rt_fmul(V a, V b);
V rt_fdiv(V a, V b);
int rt_eq(V a, V b);
int rt_cmp(V a, V b); /* -1, 0, 1 */
int rt_fcmp(V a, V b);
static inline V op_add(V a, V b) { return (a & b & 1) ? (V)((U)a + (U)b - 1) : rt_add(a, b); }
static inline V op_sub(V a, V b) { return (a & b & 1) ? (V)((U)a - (U)b + 1) : rt_sub(a, b); }
static inline V op_eq(V a, V b) { return (a & b & 1) ? VBOOL(a == b) : VBOOL(rt_eq(a, b)); }
static inline V op_ne(V a, V b) { return (a & b & 1) ? VBOOL(a != b) : VBOOL(!rt_eq(a, b)); }
static inline V op_lt(V a, V b) { return (a & b & 1) ? VBOOL(a < b) : VBOOL(rt_cmp(a, b) < 0); }
static inline V op_gt(V a, V b) { return (a & b & 1) ? VBOOL(a > b) : VBOOL(rt_cmp(a, b) > 0); }
static inline V op_le(V a, V b) { return (a & b & 1) ? VBOOL(a <= b) : VBOOL(rt_cmp(a, b) <= 0); }
static inline V op_ge(V a, V b) { return (a & b & 1) ? VBOOL(a >= b) : VBOOL(rt_cmp(a, b) >= 0); }

/* builtins */
V bi_head(V l);
V bi_tail(V l);
V bi_length(V x);
V bi_print(V x);
V bi_show(V x);
V bi_show_bool(V x);
V bi_shl(V x, V n);
V bi_shr(V x, V n);
V bi_bit_and(V a, V b);
V bi_bit_or(V a, V b);
V bi_bit_xor(V a, V b);
V bi_write_file(V path, V s);
V bi_read_file(V path);
V bi_shell(V cmd);
V bi_str_contains(V needle, V s);
V bi_str_find(V needle, V s);
V bi_str_sub(V s, V start, V count);
V bi_str_replace(V old, V nw, V s);
V bi_str_split(V d, V s);
V bi_split(V d, V s);
V bi_chars(V s);
V bi_append(V a, V b);
V bi_reverse(V l);
V bi_join(V sep, V l);
V bi_cat(V l);
V bi_char_to_int(V s);
V bi_char_from_int(V n);
V bi_arr_new(V n, V v);
V bi_arr_get(V a, V i);
V bi_arr_set(V a, V i, V v);
V bi_arr_len(V a);
V bi_byte_at(V s, V i);
V bi_byte_set(V s, V i, V v);
V bi_map(V f, V l);
V bi_filter(V f, V l);
V bi_fold(V f, V init, V l);
V bi_range(V n);
V bi_not(V b);
V bi_arena_mark(V x);
V bi_arena_reset(V m);
V bi_int_to_float(V n);
V bi_to_int(V f);
V bi_fneg(V f);
V bi_fabs(V f);
V bi_fsqrt(V f);
V bi_args(void);
V bi_error(V msg);
V bi_contract_fail(V file, V rest);
V bi_is_error(V v);
V bi_err_msg(V v);
V bi_try(V body, V handler);
V bi_parse_int(V s);
V bi_show_float(V f);
V bi_str_starts_with(V p, V s);
V bi_str_ends_with(V p, V s);
V bi_read_line(V x);
V bi_mul_shr(V a, V b, V s);
V bi_rotl(V x, V n);
V bi_rotr(V x, V n);
V bi_float_arr_new(V n, V v);
V bi_float_arr_get(V a, V i);
V bi_float_arr_set(V a, V i, V v);
V bi_float_arr_len(V a);
V bi_trap_nomatch(const char *where);
V bi_show_float_exact(V f);
V bi_parse_float(V s);
V bi_round32(V x);
V bi_fma32(V a, V b, V c);
V bi_f32_bits(V x);
V bi_float_arr_to_f32_file(V path, V a, V n);
V bi_float_arr_from_f32_file(V path, V a, V n);
V bi_spawn(V f);
V bi_fiber_await(V fb);
V bi_fiber_yield(void);
V bi_fiber_init(void);
V bi_channel(V x);
V bi_send(V ch, V v);
V bi_recv(V ch);
V bi_spawn_thread(V f, V x);
V bi_join_thread(V t);
V bi_mutex_new(V x);
V bi_mutex_lock(V m);
V bi_mutex_unlock(V m);
V bi_rc_alloc(V n);
V bi_rc_retain(V p);
V bi_rc_release(V p);
V bi_alloc_stats_snapshot(V x);
V bi_sin(V x);
V bi_cos(V x);
V bi_tan(V x);
V bi_exp(V x);
V bi_log(V x);
V bi_sqrt(V x);
V bi_tanh(V x);
V bi_floor(V x);
V bi_ceil(V x);
V bi_pow(V x, V y);
V bi_atan2(V x, V y);

/* foreign calls: an int argument goes untagged, anything else as its word */
static inline int64_t ffi_arg(V v) { return ISINT(v) ? UNT(v) : (int64_t)v; }

const char *rt_cstr(V s); /* the bytes of a string value */

void rt_init(int argc, char **argv);
int rt_finish(V main_result);
void rt_run(V (*mainfn)(void), int argc, char **argv);
#endif
