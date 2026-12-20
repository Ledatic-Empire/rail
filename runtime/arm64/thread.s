// rt_thread: see runtime/arm64/README.md for how this file becomes the compiler's runtime.
// While a spawned thread is not yet joined (_rail_threads_live > 0), _rail_alloc and
// _rail_chained_malloc take _rail_alloc_mutex and _rail_gc returns at once (the collector walks
// only the calling thread's stack; the arena grows instead). Until 2026-09-23 two threads bumped
// the same pointer unlocked and could be handed the same memory.
// The thread record (336 bytes, malloc'd): the closure (+0), its argument (+8), the result
// (+16), the pthread_t (+24), from +32 the thread's own error state (296 bytes, laid out as
// in runtime/arm64/effects.s), and at +328 the record spawned before it. The first spawn makes
// the pthread key _rail_tkey under the mutex, before any thread exists that could read it; the
// trampoline sets it to the record's state. Under the same mutex the record goes to the head of
// _rail_tlist, the list of every thread spawned, which main's exit check walks for the errors
// each kept (the next word is written before the head is, so a reader without the mutex never
// meets a half-made link). A record is never freed, so the list only grows.
// The state is not cleared here: _malloc hands out pages fresh from mmap, which are zero, and
// _free gives nothing back to it. A _malloc that reuses memory must clear +32 to +64 and +320 here.
// The thread's stack is 528 KB (33 pages of 16 KB, a pthread_attr at [x29, #48]): the 512 KB
// libSystem gives by default plus the 16 KB _rail_thread_tramp keeps below the limit in x28, so
// a recursion holds as deep as before the limit (count 8,350 deep; t610).
//@ piece
_rail_spawn_thread:
    stp x29, x30, [sp, #-112]!
    mov x29, sp
    str x0, [x29, #16]
    str x1, [x29, #24]
    mov x0, #336
    bl _malloc
    str x0, [x29, #32]
    ldr x1, [x29, #16]
    str x1, [x0]
    ldr x1, [x29, #24]
    str x1, [x0, #8]
    str xzr, [x0, #16]
    adrp x0, _rail_alloc_mutex@PAGE
    add x0, x0, _rail_alloc_mutex@PAGEOFF
    bl _pthread_mutex_lock
    adrp x1, _rail_tkey_made@PAGE
    add x1, x1, _rail_tkey_made@PAGEOFF
    ldr x2, [x1]
    cbnz x2, .Lsp_keyed
    mov x2, #1
    str x2, [x1]
    adrp x0, _rail_tkey@PAGE
    add x0, x0, _rail_tkey@PAGEOFF
    mov x1, #0
    bl _pthread_key_create
.Lsp_keyed:
    adrp x1, _rail_threads_live@PAGE
    add x1, x1, _rail_threads_live@PAGEOFF
    ldr x2, [x1]
    add x2, x2, #1
    str x2, [x1]
    ldr x3, [x29, #32]
    adrp x1, _rail_tlist@PAGE
    add x1, x1, _rail_tlist@PAGEOFF
    ldr x2, [x1]
    str x2, [x3, #328]
    str x3, [x1]
    adrp x0, _rail_alloc_mutex@PAGE
    add x0, x0, _rail_alloc_mutex@PAGEOFF
    bl _pthread_mutex_unlock
    add x0, x29, #48
    bl _pthread_attr_init
    add x0, x29, #48
    mov x1, #33
    lsl x1, x1, #14
    bl _pthread_attr_setstacksize
    ldr x3, [x29, #32]
    add x0, x3, #24
    add x1, x29, #48
    adr x2, _rail_thread_tramp
    bl _pthread_create
    add x0, x29, #48
    bl _pthread_attr_destroy
    ldr x0, [x29, #32]
    ldp x29, x30, [sp], #112
    ret

// The thread's stack limit (x28, runtime/arm64/effects.s): its base, from libSystem, plus
// 16 KB. x28 is the caller's and is given back. Until 2026-12-18 a recursion past the 512 KB a
// thread gets died as `Illegal instruction: 4`: the overflow handler has no alternate stack
// on this thread.
//@ piece
_rail_thread_tramp:
    stp x29, x30, [sp, #-48]!
    mov x29, sp
    str x0, [x29, #16]
    add x1, x0, #32
    adrp x0, _rail_tkey@PAGE
    ldr x0, [x0, _rail_tkey@PAGEOFF]
    bl _pthread_setspecific
    str x28, [x29, #24]
    bl _pthread_self
    str x0, [x29, #32]
    bl _pthread_get_stackaddr_np
    mov x28, x0
    ldr x0, [x29, #32]
    bl _pthread_get_stacksize_np
    sub x28, x28, x0
    add x28, x28, #4, lsl #12
    ldr x0, [x29, #16]
    ldr x1, [x0, #8]
    ldr x2, [x0]
    tst x2, #1
    b.ne .Ltt_done
    ldr x3, [x2]
    and x3, x3, #0x7fffffffffffffff
    cmp x3, #4
    b.ne .Ltt_fn
    mov x15, x2
    ldr x16, [x15, #8]
    mov x0, x1
    blr x16
    b .Ltt_store
.Ltt_fn:
    mov x0, x1
    blr x2
    b .Ltt_store
.Ltt_done:
    mov x0, #1
.Ltt_store:
    ldr x1, [x29, #16]
    str x0, [x1, #16]
    ldr x28, [x29, #24]
    mov x0, #0
    ldp x29, x30, [sp], #48
    ret

//@ piece
_rail_join_thread:
    stp x29, x30, [sp, #-32]!
    mov x29, sp
    str x0, [x29, #16]
    ldr x0, [x0, #24]
    mov x1, #0
    bl _pthread_join
    ldr x0, [x29, #16]
    ldr x0, [x0, #16]
    str x0, [x29, #24]
    adrp x0, _rail_alloc_mutex@PAGE
    add x0, x0, _rail_alloc_mutex@PAGEOFF
    bl _pthread_mutex_lock
    adrp x1, _rail_threads_live@PAGE
    add x1, x1, _rail_threads_live@PAGEOFF
    ldr x2, [x1]
    sub x2, x2, #1
    str x2, [x1]
    adrp x0, _rail_alloc_mutex@PAGE
    add x0, x0, _rail_alloc_mutex@PAGEOFF
    bl _pthread_mutex_unlock
    ldr x0, [x29, #24]
    ldp x29, x30, [sp], #32
    ret

//@ piece
// Returns the mutex. Until 2026-11-19 it returned pthread_mutex_init's status (0), so the
// first mutex_lock on the result dereferenced null (found writing the builtin reference; t330).
_rail_mutex_new:
    stp x29, x30, [sp, #-32]!
    mov x29, sp
    mov x0, #64
    bl _malloc
    str x0, [x29, #16]
    mov x1, #0
    bl _pthread_mutex_init
    ldr x0, [x29, #16]
    ldp x29, x30, [sp], #32
    ret

