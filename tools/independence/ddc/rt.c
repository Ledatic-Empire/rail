/* rt.c: the runtime of the DDC translator's C output (tools/independence/ddc).
 *
 * Written from docs/language-reference.md, docs/builtins.md, docs/NUMERICS.md and black-box runs
 * of rail_native; it shares no code with runtime/arm64 or tools/compile.rail. See rt.h for the
 * representation of values.
 *
 * Memory: a conservative, non-moving mark-sweep collector over one large address reservation cut
 * into 16 KB chunks. A chunk holds objects of one size class, or is part of one large object.
 * Every object starts with a header word (type in the low byte, a count above it, the mark in bit
 * 63); a free slot's header is 0. The roots are the Rail thread's stack (and its registers, spilled
 * by setjmp) and the runtime's own globals. Any word that points anywhere inside a live object
 * keeps it.
 */
#include "rt.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <setjmp.h>
#include <math.h>
#include <pthread.h>
#include <sys/mman.h>
#include <unistd.h>

/* ------------------------------------------------------------------ heap */
#define CHUNK_SHIFT 14
#define CHUNK ((size_t)1 << CHUNK_SHIFT)
#define HEAP_RESERVE ((size_t)64 << 30)
#define MARKBIT (1ULL << 63)

char *rt_heap_lo, *rt_heap_hi;
static size_t nchunks_max, chunk_bump; /* chunks handed out from the top */
static uint8_t *chunk_class;           /* 0 free, 1..NCLASS small, CL_LARGE head, CL_CONT, CL_PERM */
static uint32_t *chunk_aux;            /* large head: chunk count; cont: head index */
enum { CL_LARGE = 250, CL_CONT = 251, CL_PERM = 252 };

static const uint32_t class_size[] = {0, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256,
                                      320, 384, 448, 512, 640, 768, 1024, 1280, 1536, 2048, 2720, 4096};
#define NCLASS ((int)(sizeof(class_size) / sizeof(class_size[0])) - 1)
#define SMALL_MAX 4096
static uint8_t size_to_class[SMALL_MAX / 8 + 1];

static char *free_list[NCLASS + 1];
static char *bump_cur[NCLASS + 1], *bump_end[NCLASS + 1];

/* free chunk runs (start, count), rebuilt at each sweep */
typedef struct { size_t start, n; } Run;
static Run *runs;
static size_t nruns, runs_cap;

static size_t bytes_since_gc, gc_threshold, live_bytes, gc_count, total_alloc;
static size_t gc_min = (size_t)256 << 20;
static char *stack_hi;
static int gc_verbose;

static char *perm_cur, *perm_end;

#define MAXROOTS 64
static V *global_roots[MAXROOTS];
static int nglobal_roots;
static void add_root(V *p) { global_roots[nglobal_roots++] = p; }

static void die(const char *m) {
    fflush(stdout);
    fprintf(stderr, "rail-ddc: %s\n", m);
    exit(70);
}

static void heap_init(void) {
    size_t res = HEAP_RESERVE + CHUNK;
    char *p = mmap(NULL, res, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON | MAP_NORESERVE, -1, 0);
    if (p == MAP_FAILED) die("cannot reserve the heap");
    char *lo = (char *)(((uintptr_t)p + CHUNK - 1) & ~(uintptr_t)(CHUNK - 1));
    rt_heap_lo = lo;
    rt_heap_hi = lo + HEAP_RESERVE;
    nchunks_max = HEAP_RESERVE >> CHUNK_SHIFT;
    chunk_class = mmap(NULL, nchunks_max, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON | MAP_NORESERVE, -1, 0);
    chunk_aux = mmap(NULL, nchunks_max * 4, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON | MAP_NORESERVE, -1, 0);
    if (chunk_class == MAP_FAILED || chunk_aux == MAP_FAILED) die("cannot reserve the chunk table");
    int c = 1;
    for (size_t s = 0; s <= SMALL_MAX; s += 8) {
        while (class_size[c] < s) c++;
        size_to_class[s / 8] = (uint8_t)c;
    }
    const char *e = getenv("DDC_GC_MB");
    if (e) gc_min = (size_t)atol(e) << 20;
    gc_threshold = gc_min;
    gc_verbose = getenv("DDC_GC_VERBOSE") != NULL;
}

/* n contiguous chunks: from a free run (first fit), else from the top */
static size_t take_chunks(size_t n) {
    for (size_t i = 0; i < nruns; i++) {
        if (runs[i].n >= n) {
            size_t s = runs[i].start;
            runs[i].start += n;
            runs[i].n -= n;
            if (runs[i].n == 0) {
                runs[i] = runs[nruns - 1];
                nruns--;
            }
            return s;
        }
    }
    if (chunk_bump + n > nchunks_max) die("heap reservation exhausted");
    size_t s = chunk_bump;
    chunk_bump += n;
    return s;
}

static void collect(void);

static inline void maybe_collect(size_t sz) {
    bytes_since_gc += sz;
    total_alloc += sz;
    if (bytes_since_gc > gc_threshold) collect();
}

static char *alloc_small(int c) {
    char *p = free_list[c];
    if (p) {
        free_list[c] = *(char **)(p + 8);
        return p;
    }
    size_t sz = class_size[c];
    if (bump_cur[c] + sz > bump_end[c] || bump_cur[c] == NULL) {
        size_t ci = take_chunks(1);
        char *base = rt_heap_lo + (ci << CHUNK_SHIFT);
        memset(base, 0, CHUNK);
        chunk_class[ci] = (uint8_t)c;
        bump_cur[c] = base;
        bump_end[c] = base + (CHUNK / sz) * sz;
    }
    p = bump_cur[c];
    bump_cur[c] += sz;
    return p;
}

static char *alloc_block(size_t total) {
    maybe_collect(total);
    if (total <= SMALL_MAX) {
        int c = size_to_class[(total + 7) / 8];
        return alloc_small(c);
    }
    size_t n = (total + CHUNK - 1) >> CHUNK_SHIFT;
    size_t ci = take_chunks(n);
    chunk_class[ci] = CL_LARGE;
    chunk_aux[ci] = (uint32_t)n;
    for (size_t k = 1; k < n; k++) {
        chunk_class[ci + k] = CL_CONT;
        chunk_aux[ci + k] = (uint32_t)ci;
    }
    return rt_heap_lo + (ci << CHUNK_SHIFT);
}

V rt_alloc(int type, int64_t count, size_t payload_bytes) {
    char *b = alloc_block(8 + payload_bytes);
    *(U *)b = ((U)count << 8) | (U)type;
    return (V)(b + 8);
}

static char *perm_alloc(size_t total) {
    total = (total + 15) & ~(size_t)15;
    if (perm_cur == NULL || perm_cur + total > perm_end) {
        size_t n = (total + CHUNK - 1) >> CHUNK_SHIFT;
        if (n < 64) n = 64;
        size_t ci = take_chunks(n);
        for (size_t k = 0; k < n; k++) chunk_class[ci + k] = CL_PERM;
        perm_cur = rt_heap_lo + (ci << CHUNK_SHIFT);
        perm_end = perm_cur + (n << CHUNK_SHIFT);
    }
    char *p = perm_cur;
    perm_cur += total;
    return p;
}

V rt_perm_str(const char *bytes, size_t n) {
    char *b = perm_alloc(8 + n + 1);
    *(U *)b = ((U)n << 8) | T_STR;
    memcpy(b + 8, bytes, n);
    b[8 + n] = 0;
    return (V)(b + 8);
}

V rt_perm_float(double d) {
    char *b = perm_alloc(16);
    *(U *)b = ((U)1 << 8) | T_FLT;
    memcpy(b + 8, &d, 8);
    return (V)(b + 8);
}

V rt_perm_adt(int64_t ctor) {
    char *b = perm_alloc(16);
    *(U *)b = T_ADT;
    *(V *)(b + 8) = ctor;
    return (V)(b + 8);
}

int rt_streq(V a, const char *lit) {
    if (ISINT(a) || a == 0) return 0;
    if (INHEAP(a) && OTYPE(a) != T_STR) return 0;
    return strcmp((const char *)a, lit) == 0;
}

V rt_static_clo(void *code, int arity) {
    char *b = perm_alloc(8 + 24);
    *(U *)b = ((U)3 << 8) | T_CLO;
    V c = (V)(b + 8);
    FLD(c, 0) = (V)code;
    FLD(c, 1) = arity;
    FLD(c, 2) = 0;
    return c;
}

/* ------------------------------------------------------------------ collector */
static V *mstack;
static size_t msp, mcap;

static inline void mpush(V v) {
    if (msp == mcap) {
        mcap = mcap ? mcap * 2 : (1 << 16);
        mstack = realloc(mstack, mcap * sizeof(V));
        if (!mstack) die("mark stack");
    }
    mstack[msp++] = v;
}

/* the block a word points into, or NULL */
static inline char *block_of(U w) {
    if ((char *)w < rt_heap_lo || (char *)w >= rt_heap_lo + (chunk_bump << CHUNK_SHIFT)) return NULL;
    size_t ci = (w - (U)rt_heap_lo) >> CHUNK_SHIFT;
    uint8_t c = chunk_class[ci];
    if (c == 0 || c == CL_PERM) return NULL;
    if (c == CL_CONT) {
        ci = chunk_aux[ci];
        c = CL_LARGE;
    }
    char *base = rt_heap_lo + (ci << CHUNK_SHIFT);
    if (c == CL_LARGE) return base;
    size_t sz = class_size[c];
    size_t off = ((char *)w - base) / sz * sz;
    if (off + sz > CHUNK) return NULL;
    return base + off;
}

static inline void mark_word(U w) {
    char *b = block_of(w);
    if (!b) return;
    U h = *(U *)b;
    if (h == 0 || (h & MARKBIT)) return;
    *(U *)b = h | MARKBIT;
    mpush((V)(b + 8));
}

static void mark_range(char *lo, char *hi) {
    lo = (char *)(((uintptr_t)lo + 7) & ~(uintptr_t)7);
    for (U *p = (U *)lo; (char *)(p + 1) <= hi; p++) mark_word(*p);
}

static void trace(void) {
    while (msp) {
        V v = mstack[--msp];
        U h = HDR(v) & ~MARKBIT;
        int t = (int)(h & 0xff);
        int64_t n = (int64_t)(h >> 8);
        switch (t) {
        case T_CONS:
            mark_word((U)FLD(v, 0));
            mark_word((U)FLD(v, 1));
            break;
        case T_TUP:
        case T_ARR:
            for (int64_t i = 0; i < n; i++) mark_word((U)FLD(v, i));
            break;
        case T_ADT:
            for (int64_t i = 1; i <= n; i++) mark_word((U)FLD(v, i));
            break;
        case T_CLO:
            for (int64_t i = 0; i < FLD(v, 2); i++) mark_word((U)FLD(v, 3 + i));
            break;
        case T_ERR:
            mark_word((U)FLD(v, 0));
            break;
        default:
            break;
        }
    }
}

static void sweep(void) {
    for (int c = 1; c <= NCLASS; c++) {
        free_list[c] = NULL;
        bump_cur[c] = bump_end[c] = NULL;
    }
    nruns = 0;
    live_bytes = 0;
    size_t run_start = 0, run_n = 0;
#define FLUSH_RUN()                                                                   \
    do {                                                                              \
        if (run_n) {                                                                  \
            if (nruns == runs_cap) {                                                  \
                runs_cap = runs_cap ? runs_cap * 2 : 1024;                            \
                runs = realloc(runs, runs_cap * sizeof(Run));                         \
            }                                                                         \
            runs[nruns].start = run_start;                                            \
            runs[nruns].n = run_n;                                                    \
            nruns++;                                                                  \
            run_n = 0;                                                                \
        }                                                                             \
    } while (0)
    for (size_t ci = 0; ci < chunk_bump;) {
        uint8_t c = chunk_class[ci];
        char *base = rt_heap_lo + (ci << CHUNK_SHIFT);
        if (c == CL_LARGE) {
            size_t n = chunk_aux[ci];
            U h = *(U *)base;
            if (h & MARKBIT) {
                *(U *)base = h & ~MARKBIT;
                live_bytes += n << CHUNK_SHIFT;
                FLUSH_RUN();
            } else {
                for (size_t k = 0; k < n; k++) chunk_class[ci + k] = 0;
                if (n >= 16) madvise(base, n << CHUNK_SHIFT, MADV_FREE);
                if (!run_n) run_start = ci;
                run_n += n;
            }
            ci += n;
            continue;
        }
        if (c == 0) {
            if (!run_n) run_start = ci;
            run_n++;
            ci++;
            continue;
        }
        if (c == CL_PERM) {
            FLUSH_RUN();
            ci++;
            continue;
        }
        /* small */
        size_t sz = class_size[c];
        char *end = base + (CHUNK / sz) * sz;
        size_t live = 0;
        for (char *p = base; p < end; p += sz) {
            U h = *(U *)p;
            if (h & MARKBIT) live++;
        }
        if (live == 0) {
            chunk_class[ci] = 0;
            if (!run_n) run_start = ci;
            run_n++;
        } else {
            FLUSH_RUN();
            live_bytes += live * sz;
            for (char *p = base; p < end; p += sz) {
                U h = *(U *)p;
                if (h & MARKBIT) {
                    *(U *)p = h & ~MARKBIT;
                } else {
                    *(U *)p = 0;
                    *(char **)(p + 8) = free_list[c];
                    free_list[c] = p;
                }
            }
        }
        ci++;
    }
    /* free chunks at the top go back to the bump */
    if (run_n && run_start + run_n == chunk_bump) {
        chunk_bump = run_start;
        run_n = 0;
    }
    FLUSH_RUN();
#undef FLUSH_RUN
}

static void __attribute__((noinline)) collect_inner(char *sp) {
    for (int i = 0; i < nglobal_roots; i++) mark_word((U)*global_roots[i]);
    mark_range(sp, stack_hi);
    trace();
    sweep();
}

static void __attribute__((noinline)) collect(void) {
    jmp_buf jb;
    setjmp(jb);
    volatile char here = 0;
    char *sp = (char *)&jb < (char *)&here ? (char *)&jb : (char *)&here;
    collect_inner(sp);
    gc_count++;
    bytes_since_gc = 0;
    gc_threshold = live_bytes > gc_min ? live_bytes : gc_min;
    if (gc_verbose)
        fprintf(stderr, "[ddc gc %zu] live %zu MB, chunks %zu (%zu MB), total alloc %zu MB\n", gc_count,
                live_bytes >> 20, chunk_bump, (chunk_bump << CHUNK_SHIFT) >> 20, total_alloc >> 20);
}

/* ------------------------------------------------------------------ constructors */
V rt_nil;

V rt_cons(V h, V t) {
    V c = rt_alloc(T_CONS, 2, 16);
    FLD(c, 0) = h;
    FLD(c, 1) = t;
    return c;
}

V rt_tuple(int n, ...) {
    V t = rt_alloc(T_TUP, n, (size_t)n * 8);
    va_list ap;
    va_start(ap, n);
    for (int i = 0; i < n; i++) FLD(t, i) = va_arg(ap, V);
    va_end(ap);
    return t;
}

V rt_adt(int64_t ctor, int n, ...) {
    V t = rt_alloc(T_ADT, n, (size_t)(n + 1) * 8);
    FLD(t, 0) = ctor;
    va_list ap;
    va_start(ap, n);
    for (int i = 0; i < n; i++) FLD(t, 1 + i) = va_arg(ap, V);
    va_end(ap);
    return t;
}

V rt_clo(void *code, int arity, int ncap) {
    V c = rt_alloc(T_CLO, 3 + ncap, (size_t)(3 + ncap) * 8);
    FLD(c, 0) = (V)code;
    FLD(c, 1) = arity;
    FLD(c, 2) = ncap;
    for (int i = 0; i < ncap; i++) FLD(c, 3 + i) = 0;
    return c;
}

V rt_float(double d) {
    V f = rt_alloc(T_FLT, 1, 8);
    memcpy((void *)f, &d, 8);
    return f;
}

static inline double fval(V v) {
    if (ISINT(v)) return (double)UNT(v);
    if (ISOBJ(v) && OTYPE(v) == T_FLT) {
        double d;
        memcpy(&d, (void *)v, 8);
        return d;
    }
    return 0.0;
}

double rt_fval(V v) { return fval(v); }

static inline int isflt(V v) { return ISOBJ(v) && OTYPE(v) == T_FLT; }
static inline int isstr(V v) { return !ISINT(v) && v != 0 && (!INHEAP(v) || OTYPE(v) == T_STR); }

V rt_mkstr(size_t n) {
    V s = rt_alloc(T_STR, (int64_t)n, n + 1);
    ((char *)s)[n] = 0;
    return s;
}

static V mkstr_n(const char *p, size_t n) {
    V s = rt_mkstr(n);
    memcpy((char *)s, p, n);
    return s;
}

static V mkstr_c(const char *p) { return mkstr_n(p, strlen(p)); }

const char *rt_cstr(V s) {
    if (ISINT(s) || s == 0) return "";
    return (const char *)s;
}

void rt_callcheck(V c, int n) {
    if (!ISOBJ(c) || OTYPE(c) != T_CLO) {
        fflush(stdout);
        fprintf(stderr, "rail-ddc: a call through a value that is not a function\n");
        exit(70);
    }
    if (FLD(c, 1) != n) {
        fflush(stdout);
        fprintf(stderr, "rail-ddc: a function of %lld parameters called with %d\n", (long long)FLD(c, 1), n);
        exit(70);
    }
}

V rt_err_new(V msg) {
    V e = rt_alloc(T_ERR, 2, 16);
    FLD(e, 0) = msg;
    FLD(e, 1) = 0;
    return e;
}

/* ------------------------------------------------------------------ arithmetic */
V rt_add(V a, V b) {
    if (ISINT(a) && ISINT(b)) return (V)((U)a + (U)b - 1);
    if (isflt(a) || isflt(b)) return rt_float(fval(a) + fval(b));
    if (isstr(a) && isstr(b)) return bi_append(a, b);
    return bi_append(a, b);
}
V rt_sub(V a, V b) {
    if (ISINT(a) && ISINT(b)) return (V)((U)a - (U)b + 1);
    return rt_float(fval(a) - fval(b));
}
V rt_mul(V a, V b) {
    if (ISINT(a) && ISINT(b)) return TINT((U)UNT(a) * (U)UNT(b));
    return rt_float(fval(a) * fval(b));
}
V rt_div(V a, V b) {
    if (ISINT(a) && ISINT(b)) {
        int64_t x = UNT(a), y = UNT(b);
        if (y == 0) return TINT(0);
        return TINT(x / y);
    }
    return rt_float(fval(a) / fval(b));
}
V rt_mod(V a, V b) {
    if (ISINT(a) && ISINT(b)) {
        int64_t x = UNT(a), y = UNT(b);
        if (y == 0) return a;
        return TINT(x % y);
    }
    return rt_float(fmod(fval(a), fval(b)));
}
V rt_fadd(V a, V b) { return rt_float(fval(a) + fval(b)); }
V rt_fsub(V a, V b) { return rt_float(fval(a) - fval(b)); }
V rt_fmul(V a, V b) { return rt_float(fval(a) * fval(b)); }
V rt_fdiv(V a, V b) { return rt_float(fval(a) / fval(b)); }

int rt_fcmp(V a, V b) {
    double x = fval(a), y = fval(b);
    return x < y ? -1 : (x > y ? 1 : 0);
}

static int list_like(V v) { return ISOBJ(v) && (OTYPE(v) == T_CONS || OTYPE(v) == T_NIL); }

int rt_eq(V a, V b) {
    for (;;) {
        if (isflt(a) || isflt(b)) {
            if ((isflt(a) || ISINT(a)) && (isflt(b) || ISINT(b))) return fval(a) == fval(b);
            return 0;
        }
        if (a == b) return 1;
        if (ISINT(a) || ISINT(b) || a == 0 || b == 0) return 0;
        if (isstr(a) && isstr(b)) return strcmp((const char *)a, (const char *)b) == 0;
        if (!ISOBJ(a) || !ISOBJ(b)) return 0;
        int ta = OTYPE(a), tb = OTYPE(b);
        if (ta != tb) return 0;
        switch (ta) {
        case T_NIL:
            return 1;
        case T_CONS:
            if (!rt_eq(FLD(a, 0), FLD(b, 0))) return 0;
            a = FLD(a, 1);
            b = FLD(b, 1);
            continue;
        case T_TUP:
            if (OCOUNT(a) != OCOUNT(b)) return 0;
            for (int64_t i = 0; i < OCOUNT(a); i++)
                if (!rt_eq(FLD(a, i), FLD(b, i))) return 0;
            return 1;
        case T_ADT:
            if (FLD(a, 0) != FLD(b, 0) || OCOUNT(a) != OCOUNT(b)) return 0;
            for (int64_t i = 1; i <= OCOUNT(a); i++)
                if (!rt_eq(FLD(a, i), FLD(b, i))) return 0;
            return 1;
        default:
            return 0;
        }
    }
}

int rt_cmp(V a, V b) {
    if (ISINT(a) && ISINT(b)) return a < b ? -1 : (a > b ? 1 : 0);
    if (isflt(a) || isflt(b)) return rt_fcmp(a, b);
    if (isstr(a) && isstr(b)) {
        int c = strcmp((const char *)a, (const char *)b);
        return c < 0 ? -1 : (c > 0 ? 1 : 0);
    }
    return a < b ? -1 : (a > b ? 1 : 0);
}

/* ------------------------------------------------------------------ lists */
V bi_head(V l) {
    if (ISOBJ(l) && OTYPE(l) == T_CONS) return FLD(l, 0);
    return TINT(0);
}
V bi_tail(V l) {
    if (ISOBJ(l) && OTYPE(l) == T_CONS) return FLD(l, 1);
    return rt_nil;
}
V bi_length(V x) {
    if (ISOBJ(x)) {
        int t = OTYPE(x);
        if (t == T_CONS || t == T_NIL) {
            int64_t n = 0;
            while (ISOBJ(x) && OTYPE(x) == T_CONS) {
                n++;
                x = FLD(x, 1);
            }
            return TINT(n);
        }
        if (t == T_STR) return TINT((int64_t)strlen((const char *)x));
        if (t == T_ARR) return TINT(OCOUNT(x));
        return TINT(0);
    }
    if (isstr(x)) return TINT((int64_t)strlen((const char *)x));
    return TINT(0);
}

V bi_reverse(V l) {
    V r = rt_nil;
    while (ISOBJ(l) && OTYPE(l) == T_CONS) {
        r = rt_cons(FLD(l, 0), r);
        l = FLD(l, 1);
    }
    return r;
}

/* a list built front to back: the first cell is kept in a local the stack scan sees */
typedef struct { V first, last; } LB;
static inline void lb_init(LB *b) { b->first = rt_nil; b->last = 0; }
static inline void lb_push(LB *b, V x) {
    V c = rt_cons(x, rt_nil);
    if (b->last) FLD(b->last, 1) = c;
    else b->first = c;
    b->last = c;
}

V bi_append(V a, V b) {
    if (isstr(a) || isstr(b)) {
        const char *x = rt_cstr(a), *y = rt_cstr(b);
        size_t n1 = strlen(x), n2 = strlen(y);
        V s = rt_mkstr(n1 + n2);
        /* a and b are still on this frame for the collector */
        x = rt_cstr(a);
        y = rt_cstr(b);
        memcpy((char *)s, x, n1);
        memcpy((char *)s + n1, y, n2);
        return s;
    }
    if (!list_like(a)) return b;
    volatile LB lb;
    lb_init((LB *)&lb);
    for (V p = a; ISOBJ(p) && OTYPE(p) == T_CONS; p = FLD(p, 1)) lb_push((LB *)&lb, FLD(p, 0));
    if (lb.last) {
        FLD(lb.last, 1) = b;
        return lb.first;
    }
    return b;
}

V bi_map(V f, V l) {
    volatile LB lb;
    lb_init((LB *)&lb);
    for (V p = l; ISOBJ(p) && OTYPE(p) == T_CONS; p = FLD(p, 1)) lb_push((LB *)&lb, call1(f, FLD(p, 0)));
    return lb.first;
}

V bi_filter(V f, V l) {
    volatile LB lb;
    lb_init((LB *)&lb);
    for (V p = l; ISOBJ(p) && OTYPE(p) == T_CONS; p = FLD(p, 1))
        if (TRUTHY(call1(f, FLD(p, 0)))) lb_push((LB *)&lb, FLD(p, 0));
    return lb.first;
}

V bi_fold(V f, V acc, V l) {
    for (V p = l; ISOBJ(p) && OTYPE(p) == T_CONS; p = FLD(p, 1)) acc = call2(f, acc, FLD(p, 0));
    return acc;
}

V bi_range(V n) {
    V r = rt_nil;
    for (int64_t i = UNT(n) - 1; i >= 0; i--) r = rt_cons(TINT(i), r);
    return r;
}

/* ------------------------------------------------------------------ strings */
typedef struct { char *p; size_t n, cap; } SB;
static void sb_put(SB *b, const char *s, size_t n) {
    if (b->n + n + 1 > b->cap) {
        b->cap = (b->n + n + 1) * 2;
        b->p = realloc(b->p, b->cap);
        if (!b->p) die("out of memory (string builder)");
    }
    memcpy(b->p + b->n, s, n);
    b->n += n;
    b->p[b->n] = 0;
}
static void sb_puts(SB *b, const char *s) { sb_put(b, s, strlen(s)); }

static void show_into(SB *b, V x, int nested);

static void show_float_into(SB *b, double d, const char *fmt) {
    char buf[64];
    snprintf(buf, sizeof buf, fmt, d);
    sb_puts(b, buf);
}

static void show_into(SB *b, V x, int nested) {
    char buf[32];
    if (ISINT(x)) {
        snprintf(buf, sizeof buf, "%lld", (long long)UNT(x));
        sb_puts(b, buf);
        return;
    }
    if (x == 0) {
        sb_puts(b, "0");
        return;
    }
    if (!INHEAP(x)) {
        sb_puts(b, (const char *)x);
        return;
    }
    switch (OTYPE(x)) {
    case T_STR:
        sb_puts(b, (const char *)x);
        return;
    case T_FLT:
        show_float_into(b, fval(x), "%.15g");
        return;
    case T_NIL:
        sb_puts(b, "[]");
        return;
    case T_CONS:
        sb_puts(b, "[");
        for (V p = x; ISOBJ(p) && OTYPE(p) == T_CONS; p = FLD(p, 1)) {
            if (p != x) sb_puts(b, ", ");
            show_into(b, FLD(p, 0), 0);
        }
        sb_puts(b, "]");
        return;
    case T_TUP:
        sb_puts(b, "(");
        for (int64_t i = 0; i < OCOUNT(x); i++) {
            if (i) sb_puts(b, ", ");
            show_into(b, FLD(x, i), 0);
        }
        sb_puts(b, ")");
        return;
    case T_ADT: {
        int64_t n = OCOUNT(x);
        if (n && nested) sb_puts(b, "(");
        sb_puts(b, rt_ctor_names[FLD(x, 0)]);
        for (int64_t i = 1; i <= n; i++) {
            sb_puts(b, " ");
            show_into(b, FLD(x, i), 1);
        }
        if (n && nested) sb_puts(b, ")");
        return;
    }
    default:
        return;
    }
}

V bi_show(V x) {
    if (ISINT(x)) {
        char buf[32];
        int n = snprintf(buf, sizeof buf, "%lld", (long long)UNT(x));
        return mkstr_n(buf, (size_t)n);
    }
    if (isstr(x) && (!INHEAP(x) || OTYPE(x) == T_STR)) return x;
    SB b = {0};
    sb_puts(&b, "");
    show_into(&b, x, 0);
    V s = mkstr_n(b.p, b.n);
    free(b.p);
    return s;
}

V bi_show_bool(V x) { return mkstr_c(TRUTHY(x) ? "true" : "false"); }

V bi_show_float(V f) {
    char buf[64];
    int n = snprintf(buf, sizeof buf, "%.15g", fval(f));
    return mkstr_n(buf, (size_t)n);
}

V bi_print(V x) {
    if (ISINT(x)) {
        printf("%lld\n", (long long)UNT(x));
    } else {
        V s = bi_show(x);
        fputs((const char *)s, stdout);
        fputc('\n', stdout);
    }
    return TINT(0);
}

V bi_str_contains(V needle, V s) {
    return TINT(strstr(rt_cstr(s), rt_cstr(needle)) != NULL);
}

V bi_str_find(V needle, V s) {
    const char *h = rt_cstr(s);
    const char *p = strstr(h, rt_cstr(needle));
    return TINT(p ? (int64_t)(p - h) : -1);
}

V bi_str_sub(V s, V start, V count) {
    const char *p = rt_cstr(s);
    int64_t n = (int64_t)strlen(p), st = UNT(start), c = UNT(count);
    if (st < 0) st = 0;
    if (st > n) st = n;
    if (c < 0) c = 0;
    if (st + c > n) c = n - st;
    V r = rt_mkstr((size_t)c);
    memcpy((char *)r, rt_cstr(s) + st, (size_t)c);
    return r;
}

V bi_str_replace(V old, V nw, V s) {
    const char *o = rt_cstr(old), *w = rt_cstr(nw), *h = rt_cstr(s);
    size_t on = strlen(o), wn = strlen(w);
    if (on == 0) return s;
    SB b = {0};
    sb_puts(&b, "");
    const char *p = h;
    for (;;) {
        const char *q = strstr(p, o);
        if (!q) {
            sb_puts(&b, p);
            break;
        }
        sb_put(&b, p, (size_t)(q - p));
        sb_put(&b, w, wn);
        p = q + on;
    }
    V r = mkstr_n(b.p, b.n);
    free(b.p);
    return r;
}

V bi_str_split(V d, V s) {
    const char *dl = rt_cstr(d);
    size_t dn = strlen(dl);
    if (dn == 0) return rt_cons(s, rt_nil);
    volatile LB lb;
    lb_init((LB *)&lb);
    size_t pos = 0;
    for (;;) {
        const char *h = rt_cstr(s);
        const char *q = strstr(h + pos, rt_cstr(d));
        if (!q) {
            size_t n = strlen(h + pos);
            V piece = rt_mkstr(n);
            memcpy((char *)piece, rt_cstr(s) + pos, n);
            lb_push((LB *)&lb, piece);
            break;
        }
        size_t n = (size_t)(q - (h + pos));
        V piece = rt_mkstr(n);
        memcpy((char *)piece, rt_cstr(s) + pos, n);
        lb_push((LB *)&lb, piece);
        pos += n + dn;
    }
    return lb.first;
}

V bi_split(V d, V s) {
    char c = rt_cstr(d)[0];
    volatile LB lb;
    lb_init((LB *)&lb);
    size_t pos = 0;
    for (;;) {
        const char *h = rt_cstr(s);
        const char *q = c ? strchr(h + pos, c) : NULL;
        size_t n = q ? (size_t)(q - (h + pos)) : strlen(h + pos);
        V piece = rt_mkstr(n);
        memcpy((char *)piece, rt_cstr(s) + pos, n);
        lb_push((LB *)&lb, piece);
        if (!q) break;
        pos += n + 1;
    }
    return lb.first;
}

static V char_strs[256];

V bi_char_from_int(V n) {
    int c = (int)(UNT(n) & 0xff);
    return char_strs[c];
}

V bi_chars(V s) {
    V r = rt_nil;
    const char *p = rt_cstr(s);
    for (int64_t i = (int64_t)strlen(p) - 1; i >= 0; i--) {
        r = rt_cons(char_strs[(unsigned char)rt_cstr(s)[i]], r);
    }
    return r;
}

V bi_char_to_int(V s) { return TINT((unsigned char)rt_cstr(s)[0]); }

V bi_join(V sep, V l) {
    SB b = {0};
    sb_puts(&b, "");
    const char *sp = rt_cstr(sep);
    size_t sn = strlen(sp);
    for (V p = l; ISOBJ(p) && OTYPE(p) == T_CONS; p = FLD(p, 1)) {
        if (p != l) sb_put(&b, sp, sn);
        V x = FLD(p, 0);
        if (ISINT(x)) {
            char buf[32];
            snprintf(buf, sizeof buf, "%lld", (long long)UNT(x));
            sb_puts(&b, buf);
        } else {
            sb_puts(&b, rt_cstr(x));
        }
    }
    V r = mkstr_n(b.p, b.n);
    free(b.p);
    return r;
}

V bi_cat(V l) { return bi_join(rt_perm_str("", 0), l); }

V bi_str_starts_with(V p, V s) {
    const char *a = rt_cstr(p);
    return VBOOL(strncmp(rt_cstr(s), a, strlen(a)) == 0);
}

V bi_str_ends_with(V p, V s) {
    const char *a = rt_cstr(p), *b = rt_cstr(s);
    size_t an = strlen(a), bn = strlen(b);
    return VBOOL(an <= bn && memcmp(b + bn - an, a, an) == 0);
}

V bi_parse_int(V s) {
    const char *p = rt_cstr(s);
    int neg = 0;
    if (*p == '-') {
        neg = 1;
        p++;
    }
    int64_t v = 0;
    while (*p >= '0' && *p <= '9') v = v * 10 + (*p++ - '0');
    return TINT(neg ? -v : v);
}

/* ------------------------------------------------------------------ bits */
V bi_shl(V x, V n) { return TINT((U)UNT(x) << (UNT(n) & 63)); }
V bi_shr(V x, V n) { return TINT((U)UNT(x) >> (UNT(n) & 63)); }
V bi_bit_and(V a, V b) { return a & b; }
V bi_bit_or(V a, V b) { return a | b; }
V bi_bit_xor(V a, V b) { return TINT(UNT(a) ^ UNT(b)); }
V bi_rotl(V x, V n) {
    U v = (U)UNT(x);
    int k = (int)(UNT(n) & 63);
    return TINT(k ? (v << k) | (v >> (64 - k)) : v);
}
V bi_rotr(V x, V n) {
    U v = (U)UNT(x);
    int k = (int)(UNT(n) & 63);
    return TINT(k ? (v >> k) | (v << (64 - k)) : v);
}
V bi_mul_shr(V a, V b, V s) {
    __int128 p = (__int128)UNT(a) * (__int128)UNT(b);
    return TINT((int64_t)(p >> (UNT(s) & 127)));
}
V bi_not(V b) { return VBOOL(!TRUTHY(b)); }

/* ------------------------------------------------------------------ arrays and bytes */
static void oob(void) {
    fflush(stdout);
    fprintf(stderr, "rail: array index out of bounds\n");
    exit(1);
}
V bi_arr_new(V n, V v) {
    int64_t k = UNT(n);
    if (k < 0) {
        fflush(stdout);
        fprintf(stderr, "rail: arr_new: negative length\n");
        exit(1);
    }
    V a = rt_alloc(T_ARR, k, (size_t)k * 8);
    for (int64_t i = 0; i < k; i++) FLD(a, i) = v;
    return a;
}
V bi_arr_get(V a, V i) {
    int64_t k = UNT(i);
    if (!ISOBJ(a) || OTYPE(a) != T_ARR || k < 0 || k >= OCOUNT(a)) oob();
    return FLD(a, k);
}
V bi_arr_set(V a, V i, V v) {
    int64_t k = UNT(i);
    if (!ISOBJ(a) || OTYPE(a) != T_ARR || k < 0 || k >= OCOUNT(a)) oob();
    FLD(a, k) = v;
    return TINT(0);
}
V bi_arr_len(V a) {
    if (ISOBJ(a) && (OTYPE(a) == T_ARR || OTYPE(a) == T_FARR)) return TINT(OCOUNT(a));
    return TINT(0);
}
/* a float array is its length, then its doubles: the layout a linked kernel reads (offset 8) */
V bi_float_arr_new(V n, V v) {
    int64_t k = UNT(n);
    if (k < 0) {
        fflush(stdout);
        fprintf(stderr, "rail: arr_new: negative length\n");
        exit(1);
    }
    V a = rt_alloc(T_FARR, k, (size_t)(k + 1) * 8);
    FLD(a, 0) = k;
    double d = fval(v);
    for (int64_t i = 0; i < k; i++) memcpy((char *)a + 8 + 8 * i, &d, 8);
    return a;
}
V bi_float_arr_get(V a, V i) {
    int64_t k = UNT(i);
    if (k < 0 || k >= OCOUNT(a)) oob();
    double d;
    memcpy(&d, (char *)a + 8 + 8 * k, 8);
    return rt_float(d);
}
V bi_float_arr_set(V a, V i, V v) {
    int64_t k = UNT(i);
    if (k < 0 || k >= OCOUNT(a)) oob();
    double d = fval(v);
    memcpy((char *)a + 8 + 8 * k, &d, 8);
    return TINT(0);
}
V bi_float_arr_len(V a) { return TINT(OCOUNT(a)); }

V bi_byte_at(V s, V i) {
    const unsigned char *p = (const unsigned char *)rt_cstr(s);
    return TINT(p[UNT(i)]);
}
V bi_byte_set(V s, V i, V v) {
    unsigned char *p = (unsigned char *)rt_cstr(s);
    p[UNT(i)] = (unsigned char)UNT(v);
    return TINT(0);
}

/* ------------------------------------------------------------------ floats */
V bi_int_to_float(V n) { return rt_float(fval(n)); }
V bi_to_int(V f) {
    if (ISINT(f)) return f;
    return TINT((int64_t)fval(f));
}
V bi_fneg(V f) { return rt_float(-fval(f)); }
V bi_fabs(V f) { return rt_float(fabs(fval(f))); }
V bi_fsqrt(V f) { return rt_float(sqrt(fval(f))); }

/* ------------------------------------------------------------------ I/O */
V bi_read_file(V path) {
    FILE *f = fopen(rt_cstr(path), "rb");
    if (!f) return rt_perm_str("", 0);
    SB b = {0};
    sb_puts(&b, "");
    char buf[1 << 16];
    size_t n;
    while ((n = fread(buf, 1, sizeof buf, f)) > 0) sb_put(&b, buf, n);
    fclose(f);
    V s = mkstr_n(b.p, b.n);
    free(b.p);
    return s;
}

V bi_write_file(V path, V s) {
    FILE *f = fopen(rt_cstr(path), "wb");
    if (!f) {
        fflush(stdout);
        fprintf(stderr, "rail: write_file: cannot open %s\n", rt_cstr(path));
        return TINT(1);
    }
    const char *p = rt_cstr(s);
    fwrite(p, 1, strlen(p), f);
    fclose(f);
    return TINT(0);
}

V bi_shell(V cmd) {
    fflush(stdout);
    fflush(stderr);
    if (getenv("DDC_TRACE_SHELL")) fprintf(stderr, "[ddc shell] %s\n", rt_cstr(cmd));
    FILE *f = popen(rt_cstr(cmd), "r");
    if (!f) return rt_perm_str("", 0);
    SB b = {0};
    sb_puts(&b, "");
    char buf[1 << 16];
    size_t n;
    while ((n = fread(buf, 1, sizeof buf, f)) > 0) sb_put(&b, buf, n);
    pclose(f);
    V s = mkstr_n(b.p, b.n);
    free(b.p);
    return s;
}

V bi_read_line(V x) {
    (void)x;
    SB b = {0};
    sb_puts(&b, "");
    int c;
    while ((c = getchar()) != EOF && c != '\n') {
        char ch = (char)c;
        sb_put(&b, &ch, 1);
    }
    V s = mkstr_n(b.p, b.n);
    free(b.p);
    return s;
}

static V args_list;
static V pending_fibers;
V bi_args(void) { return args_list; }

V bi_arena_mark(V x) {
    (void)x;
    return TINT((int64_t)total_alloc);
}
V bi_arena_reset(V m) {
    (void)m;
    return TINT(0);
}

/* ------------------------------------------------------------------ errors */
typedef struct Handler { jmp_buf jb; struct Handler *up; V err; } Handler;
static Handler *handlers;
static V err_log; /* the errors raised outside try, newest first */

V bi_error(V msg) {
    V e = rt_err_new(msg);
    if (handlers) {
        handlers->err = e;
        longjmp(handlers->jb, 1);
    }
    err_log = rt_cons(e, err_log);
    return e;
}
/* a requires or ensures clause did not hold: what was printed stays printed, the message goes to
   stderr as FILE:LINE: contract violated: ... and the program ends with 1 (docs/CONTRACTS.md) */
V bi_contract_fail(V file, V rest) {
    fflush(stdout);
    fputs(rt_cstr(file), stderr);
    fputs(rt_cstr(rest), stderr);
    fputc('\n', stderr);
    exit(1);
    return TINT(0);
}
V bi_is_error(V v) {
    if (ISOBJ(v) && OTYPE(v) == T_ERR) {
        FLD(v, 1) = 1;
        return VTRUE;
    }
    return VFALSE;
}
V bi_err_msg(V v) {
    if (ISOBJ(v) && OTYPE(v) == T_ERR) {
        FLD(v, 1) = 1;
        return FLD(v, 0);
    }
    return rt_perm_str("", 0);
}
V bi_try(V body, V handler) {
    Handler h;
    h.up = handlers;
    h.err = 0;
    handlers = &h;
    if (setjmp(h.jb) == 0) {
        V r = call1(body, TINT(0));
        handlers = h.up;
        return r;
    }
    handlers = h.up;
    V e = h.err;
    FLD(e, 1) = 1;
    /* the handler is given the error's message */
    return call1(handler, FLD(e, 0));
}

V bi_trap_nomatch(const char *where) {
    (void)where;
    fflush(stdout);
    exit(1);
}

/* ------------------------------------------------------------------ start and end */
void rt_init(int argc, char **argv) {
    heap_init();
    char *b = perm_alloc(16);
    *(U *)b = T_NIL;
    rt_nil = (V)(b + 8);
    for (int c = 0; c < 256; c++) {
        char ch = (char)c;
        char_strs[c] = rt_perm_str(&ch, 1);
    }
    add_root(&args_list);
    add_root(&pending_fibers);
    add_root(&err_log);
    err_log = rt_nil;
    pending_fibers = rt_nil;
    args_list = rt_nil;
    for (int i = argc - 1; i >= 0; i--) {
        V s = rt_perm_str(argv[i], strlen(argv[i]));
        args_list = rt_cons(s, args_list);
    }
}

int rt_finish(V r) {
    fflush(stdout);
    for (V p = err_log; ISOBJ(p) && OTYPE(p) == T_CONS; p = FLD(p, 1)) {
        V e = FLD(p, 0);
        if (FLD(e, 1) == 0) {
            fprintf(stderr, "rail: unhandled error: %s\n", rt_cstr(FLD(e, 0)));
            return 1;
        }
    }
    if (gc_verbose)
        fprintf(stderr, "[ddc] %zu collections, total alloc %zu MB, chunks %zu\n", gc_count, total_alloc >> 20,
                chunk_bump);
    return ISINT(r) ? (int)UNT(r) : 0;
}

typedef struct { V (*fn)(void); int rc; } Start;

static void *rail_thread(void *arg) {
    Start *s = arg;
    V r = s->fn();
    s->rc = rt_finish(r);
    return NULL;
}

void rt_run(V (*mainfn)(void), int argc, char **argv) {
    rt_init(argc, argv);
    size_t ss = (size_t)8 << 30;
    const char *e = getenv("DDC_STACK_MB");
    if (e) ss = (size_t)atol(e) << 20;
    /* pthread_attr_setstack gives the stack no guard page: a recursion past its end would write on
       into whatever is mapped below it (measured 2026-12-19: 96 MB of frames on an 8 MB stack ran
       to the end and printed their answer). The megabyte below the stack faults instead. */
    size_t guard = (size_t)1 << 20;
    char *stk = mmap(NULL, ss + guard, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON | MAP_NORESERVE, -1, 0);
    if (stk == MAP_FAILED) die("cannot map the stack");
    if (mprotect(stk, guard, PROT_NONE) != 0) die("cannot guard the stack");
    stk += guard;
    pthread_attr_t at;
    pthread_attr_init(&at);
    pthread_attr_setstack(&at, stk, ss);
    stack_hi = stk + ss;
    Start s = {mainfn, 0};
    pthread_t th;
    if (pthread_create(&th, &at, rail_thread, &s) != 0) die("cannot start the Rail thread");
    pthread_join(th, NULL);
    fflush(stdout);
    exit(s.rc);
}

/* ------------------------------------------------------------------ floats, more */
V bi_show_float_exact(V f) {
    char buf[64];
    int n = snprintf(buf, sizeof buf, "%.17g", fval(f));
    return mkstr_n(buf, (size_t)n);
}

/* what C's atof reads, without hex floats (docs/NUMERICS.md sentence 10); strtod rounds correctly */
V bi_parse_float(V s) {
    const char *p = rt_cstr(s);
    const char *q = p;
    while (*q == ' ' || *q == '\t' || *q == '\n' || *q == '\r' || *q == '\f' || *q == '\v') q++;
    if (*q == '+' || *q == '-') q++;
    if (q[0] == '0' && (q[1] == 'x' || q[1] == 'X')) {
        /* a hex float is not read: the 0 before the x is the number */
        double d = 0.0;
        if (*(q - 1) == '-' && q != p) d = -0.0;
        return rt_float(d);
    }
    return rt_float(strtod(p, NULL));
}

V bi_round32(V x) { return rt_float((double)(float)fval(x)); }
V bi_fma32(V a, V b, V c) { return rt_float((double)fmaf((float)fval(a), (float)fval(b), (float)fval(c))); }
V bi_f32_bits(V x) {
    float f = (float)fval(x);
    uint32_t u;
    memcpy(&u, &f, 4);
    return TINT((int64_t)u);
}

V bi_float_arr_to_f32_file(V path, V a, V n) {
    FILE *f = fopen(rt_cstr(path), "wb");
    if (!f) return TINT(0);
    for (int64_t i = 0; i < UNT(n); i++) {
        double d;
        memcpy(&d, (char *)a + 8 + 8 * i, 8);
        float x = (float)d;
        fwrite(&x, 4, 1, f);
    }
    fclose(f);
    return TINT(1);
}

V bi_float_arr_from_f32_file(V path, V a, V n) {
    FILE *f = fopen(rt_cstr(path), "rb");
    if (!f) return TINT(0);
    for (int64_t i = 0; i < UNT(n); i++) {
        float x = 0;
        if (fread(&x, 4, 1, f) != 1) break;
        double d = x;
        memcpy((char *)a + 8 + 8 * i, &d, 8);
    }
    fclose(f);
    return TINT(1);
}

/* ------------------------------------------------------------------ concurrency, run in sequence
 * These are stand-ins: a fiber runs when it is awaited (or when a recv finds its channel empty),
 * a thread runs to the end when it is spawned. A program whose answer depends on interleaving is
 * outside what this runtime reproduces. */
V bi_spawn(V f) {
    V fb = rt_tuple(3, f, TINT(0), VFALSE);
    pending_fibers = rt_cons(fb, pending_fibers);
    return fb;
}

static void run_fiber(V fb) {
    if (FLD(fb, 2) == VFALSE) {
        FLD(fb, 2) = VTRUE;
        FLD(fb, 1) = call1(FLD(fb, 0), TINT(0));
    }
}

V bi_fiber_await(V fb) {
    run_fiber(fb);
    return FLD(fb, 1);
}

V bi_fiber_yield(void) { return TINT(0); }
V bi_fiber_init(void) { return TINT(0); }

V bi_channel(V x) {
    (void)x;
    return rt_tuple(2, rt_nil, rt_nil);
}

V bi_send(V ch, V v) {
    FLD(ch, 1) = rt_cons(v, FLD(ch, 1));
    return TINT(0);
}

V bi_recv(V ch) {
    for (;;) {
        if (ISOBJ(FLD(ch, 0)) && OTYPE(FLD(ch, 0)) == T_CONS) {
            V v = FLD(FLD(ch, 0), 0);
            FLD(ch, 0) = FLD(FLD(ch, 0), 1);
            return v;
        }
        if (ISOBJ(FLD(ch, 1)) && OTYPE(FLD(ch, 1)) == T_CONS) {
            FLD(ch, 0) = bi_reverse(FLD(ch, 1));
            FLD(ch, 1) = rt_nil;
            continue;
        }
        /* run the oldest fiber that has not run */
        V todo = 0;
        for (V p = pending_fibers; ISOBJ(p) && OTYPE(p) == T_CONS; p = FLD(p, 1))
            if (FLD(FLD(p, 0), 2) == VFALSE) todo = FLD(p, 0);
        if (!todo) return TINT(0);
        run_fiber(todo);
    }
}

V bi_spawn_thread(V f, V x) { return rt_tuple(1, call1(f, x)); }
V bi_join_thread(V t) { return FLD(t, 0); }
V bi_mutex_new(V x) {
    (void)x;
    return TINT(1);
}
V bi_mutex_lock(V m) {
    (void)m;
    return TINT(0);
}
V bi_mutex_unlock(V m) {
    (void)m;
    return TINT(0);
}
V bi_rc_alloc(V n) { return (V)calloc(1, (size_t)UNT(n) + 16); }
V bi_rc_retain(V p) {
    (void)p;
    return TINT(0);
}
V bi_rc_release(V p) {
    (void)p;
    return TINT(0);
}
V bi_alloc_stats_snapshot(V x) {
    (void)x;
    return bi_arr_new(TINT(32), TINT(0));
}

/* libm by name: a float in, a float out (docs/NUMERICS.md sentence 17: whatever libm returns) */
V bi_sin(V x) { return rt_float(sin(fval(x))); }
V bi_cos(V x) { return rt_float(cos(fval(x))); }
V bi_tan(V x) { return rt_float(tan(fval(x))); }
V bi_exp(V x) { return rt_float(exp(fval(x))); }
V bi_log(V x) { return rt_float(log(fval(x))); }
V bi_sqrt(V x) { return rt_float(sqrt(fval(x))); }
V bi_tanh(V x) { return rt_float(tanh(fval(x))); }
V bi_floor(V x) { return rt_float(floor(fval(x))); }
V bi_ceil(V x) { return rt_float(ceil(fval(x))); }
V bi_pow(V x, V y) { return rt_float(pow(fval(x), fval(y))); }
V bi_atan2(V x, V y) { return rt_float(atan2(fval(x), fval(y))); }
