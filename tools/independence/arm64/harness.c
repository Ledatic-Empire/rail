/* harness.c: run ARM64 instruction words on the real CPU from a chosen state and report the
 * state after. Test harness only: it decides nothing about what an instruction means, it only
 * lets the hardware answer. Built with the system clang (`clang -O1 -o harness harness.c`).
 *
 * No harness code touches a register of the test: the kernel loads the whole state and dumps it.
 *   1. main executes `brk #0x77`; the SIGTRAP handler saves the host context and overwrites the
 *      signal frame's thread and NEON state with the requested state (x0..x30, sp, pc, NZCV,
 *      v0..v31, FPSR, FPCR). Returning from the handler makes the kernel load it.
 *   2. The words run from a MAP_JIT buffer whose every other word is `brk #0`. The first trap
 *      (or fault) after the words lands in the handler again, which copies the signal frame
 *      out and puts the host context back.
 * A watchdog timer ends a test that never traps (a branch to itself) with SIGALRM.
 * Memory: one 16 KB page between two PROT_NONE guard pages, filled before each test from a
 * 64-bit seed with splitmix64 (the model fills its copy the same way), so only the changed
 * bytes are reported. The handler runs on an alternate stack, so any sp value is safe.
 *
 * Protocol (little endian, stdin to stdout, flushed after each record). On start the harness
 * writes the header (the caller makes its tests after reading it)
 * {u64 code_base, u64 code_start, u64 mem_base, u64 mem_size}. Both buffers are asked for at
 * fixed addresses (CODE_AT, MEM_AT, as hints: never MAP_FIXED, which would replace whatever is
 * there). Which states can be compared depends on where the buffers are (a branch target or a
 * fault address below 4 GB is known to be unmapped, one elsewhere is not), so with the hints
 * granted a run is the same on every launch for a given seed; difftest.py says when they were
 * not. Then per request:
 *   u32 nwords, u32 pad, u64 memseed, state, u32 words[nwords]
 * state = u64 x[31], u64 sp, u64 pc (ignored: pc = code_start), u64 nzcv (bits 31:28),
 *         u8 v[32][16], u32 fpsr, u32 fpcr
 * Per response: state (pc is where execution stopped), i32 signo, u32 ndiff, u64 fault_addr,
 *         then ndiff records {u32 offset, u32 byte}.
 */
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <pthread.h>
#include <libkern/OSCacheControl.h>
#include <unistd.h>
#include <sys/time.h>

#define CODE_SIZE (16u << 20)
#define CODE_START (8u << 20)
#define PAGE 16384u
#define MEM_SIZE PAGE
#define BRK0 0xd4200000u
#define CODE_AT 0x300000000ull /* 12 GB: above __PAGEZERO and the shared cache, well below the stack */
#define MEM_AT 0x310000000ull

typedef struct {
    uint64_t x[31], sp, pc, nzcv;
    uint8_t v[32][16];
    uint32_t fpsr, fpcr;
} state_t;

static uint32_t *code;
static uint8_t *mem;
static state_t want, got;
static volatile int phase; /* 0 idle, 1 entering, 2 running */
static volatile int got_sig;
static volatile uint64_t got_addr;
static _STRUCT_ARM_THREAD_STATE64 host_ss;
static _STRUCT_ARM_NEON_STATE64 host_ns;

static uint64_t splitmix(uint64_t *s) {
    uint64_t z = (*s += 0x9e3779b97f4a7c15ull);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ull;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebull;
    return z ^ (z >> 31);
}

static void fill(uint64_t seed) {
    uint64_t s = seed;
    for (unsigned i = 0; i < MEM_SIZE; i += 8) { uint64_t w = splitmix(&s); memcpy(mem + i, &w, 8); }
}

static void handler(int sig, siginfo_t *si, void *ucv) {
    ucontext_t *uc = (ucontext_t *)ucv;
    _STRUCT_ARM_THREAD_STATE64 *ss = &uc->uc_mcontext->__ss;
    _STRUCT_ARM_NEON_STATE64 *ns = &uc->uc_mcontext->__ns;
    if (phase == 1) {
        host_ss = *ss; host_ns = *ns;
        for (int i = 0; i < 29; i++) ss->__x[i] = want.x[i];
        ss->__fp = want.x[29]; ss->__lr = want.x[30]; ss->__sp = want.sp;
        ss->__pc = (uint64_t)(code + CODE_START / 4);
        ss->__cpsr = (ss->__cpsr & 0x0fffffffu) | (uint32_t)(want.nzcv & 0xf0000000u);
        memcpy(ns->__v, want.v, sizeof want.v);
        ns->__fpsr = want.fpsr; ns->__fpcr = want.fpcr;
        phase = 2;
        return;
    }
    if (phase == 2) {
        for (int i = 0; i < 29; i++) got.x[i] = ss->__x[i];
        got.x[29] = ss->__fp; got.x[30] = ss->__lr; got.sp = ss->__sp; got.pc = ss->__pc;
        got.nzcv = ss->__cpsr & 0xf0000000u;
        memcpy(got.v, ns->__v, sizeof got.v);
        got.fpsr = ns->__fpsr; got.fpcr = ns->__fpcr;
        got_sig = sig; got_addr = (uint64_t)si->si_addr;
        *ss = host_ss; *ns = host_ns;
        ss->__pc += 4; /* past the host's brk #0x77 */
        phase = 0;
        return;
    }
    if (sig == SIGALRM) return; /* a watchdog tick that came late: nothing is running */
    fprintf(stderr, "harness: signal %d outside a test\n", sig);
    _exit(3);
}

static int rd(void *p, size_t n) { return fread(p, 1, n, stdin) == n; }

int main(void) {
    code = mmap((void *)CODE_AT, CODE_SIZE, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANON | MAP_JIT, -1, 0);
    if (code == MAP_FAILED) { perror("mmap code"); return 2; }
    uint8_t *region = mmap((void *)MEM_AT, 3 * PAGE, PROT_NONE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (region == MAP_FAILED) { perror("mmap mem"); return 2; }
    mem = region + PAGE;
    if (mprotect(mem, PAGE, PROT_READ | PROT_WRITE)) { perror("mprotect"); return 2; }
    pthread_jit_write_protect_np(0);
    for (unsigned i = 0; i < CODE_SIZE / 4; i++) code[i] = BRK0;
    pthread_jit_write_protect_np(1);
    sys_icache_invalidate(code, CODE_SIZE);

    stack_t alt = { .ss_sp = malloc(1 << 20), .ss_size = 1 << 20, .ss_flags = 0 };
    sigaltstack(&alt, NULL);
    struct sigaction sa; memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = handler; sa.sa_flags = SA_SIGINFO | SA_ONSTACK | SA_NODEFER;
    sigemptyset(&sa.sa_mask);
    int sigs[] = { SIGTRAP, SIGILL, SIGSEGV, SIGBUS, SIGFPE, SIGSYS, SIGALRM };
    for (unsigned i = 0; i < sizeof sigs / sizeof *sigs; i++) sigaction(sigs[i], &sa, NULL);

    uint64_t hdr[4] = { (uint64_t)code, (uint64_t)(code + CODE_START / 4), (uint64_t)mem, MEM_SIZE };
    fwrite(hdr, 8, 4, stdout);
    fflush(stdout); /* the caller reads the addresses before it makes a test */
    static uint8_t before[MEM_SIZE];
    static uint32_t words[CODE_START / 4];
    for (;;) {
        uint32_t nw[2]; uint64_t seed;
        if (!rd(nw, 8)) break;
        if (!rd(&seed, 8) || !rd(&want, sizeof want) || nw[0] > CODE_START / 4 || !rd(words, 4 * nw[0])) {
            fprintf(stderr, "harness: short request\n"); return 2;
        }
        pthread_jit_write_protect_np(0);
        memcpy(code + CODE_START / 4, words, 4 * nw[0]);
        pthread_jit_write_protect_np(1);
        sys_icache_invalidate(code + CODE_START / 4, 4 * nw[0]);
        fill(seed);
        memcpy(before, mem, MEM_SIZE);
        got_sig = 0; got_addr = 0;
        /* a watchdog: words that never reach a brk (a branch to itself) end as SIGALRM */
        struct itimerval wd = { { 0, 0 }, { 0, 200000 } }, off = { { 0, 0 }, { 0, 0 } };
        setitimer(ITIMER_REAL, &wd, NULL);
        phase = 1;
        __asm__ volatile("brk #0x77" ::: "memory");
        setitimer(ITIMER_REAL, &off, NULL);
        pthread_jit_write_protect_np(0);
        for (unsigned i = 0; i < nw[0]; i++) code[CODE_START / 4 + i] = BRK0;
        pthread_jit_write_protect_np(1);
        sys_icache_invalidate(code + CODE_START / 4, 4 * nw[0]);
        uint32_t nd = 0;
        for (unsigned i = 0; i < MEM_SIZE; i++) nd += before[i] != mem[i];
        int32_t sg = got_sig;
        fwrite(&got, sizeof got, 1, stdout);
        fwrite(&sg, 4, 1, stdout); fwrite(&nd, 4, 1, stdout);
        uint64_t fa = got_addr; fwrite(&fa, 8, 1, stdout);
        for (unsigned i = 0; i < MEM_SIZE; i++)
            if (before[i] != mem[i]) { uint32_t r[2] = { i, mem[i] }; fwrite(r, 4, 2, stdout); }
        fflush(stdout);
    }
    fflush(stdout);
    return 0;
}
