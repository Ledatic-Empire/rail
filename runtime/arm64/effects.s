// rt_effects: see runtime/arm64/README.md for how this file becomes the compiler's runtime.
// Effect handlers: try/catch with setjmp/longjmp
// Handler frame: [prev_handler(8), jmp_buf(25*8=200), error_val(8)], in _rail_try's own stack
// frame at x29+64 since 2026-12-18 (it was malloc'd, and _free is a no-op, so every `try` kept
// 216 bytes for the life of the program; a capture, err_capture in tools/compile.rail, is a try
// per inspected binding, so a loop of them leaked without end)
// _rail_try: x0=body_closure, x1=handler_closure → result
// If body calls error, longjmp unwinds to handler. A handler of 0 is a capture (err.capture,
// err_capture in tools/compile.rail): the message becomes an error value (_rail_err_value), so a
// capture allocates one closure, not two.
//
// Each thread has its own error state (2026-12-18), a block of 296 bytes: the top handler (+0),
// the count of errors it kept and has not itself looked at (+8), where the last `error` was
// raised (+16), where the kept or reported one was (+24), its message (+32, 256 bytes) and the
// count of other threads' errors it has looked at (+288). The main thread's
// is _rail_tstate_main; a spawned thread's lives in its thread record (runtime/arm64/thread.s),
// found through the pthread key _rail_tkey. Until that day the handler top was one word for the
// whole process: two threads whose captures ran at once pushed onto and popped from one chain,
// and an error longjmped into the other thread's frame (rc 1, 132 or 142, or a wrong count).
//@ let rtry
_rail_try:
    stp x29, x30, [sp, #-288]!
    mov x29, sp
    str x0, [x29, #16]
    str x1, [x29, #24]
    bl _rail_tstate
    str x0, [x29, #56]
    add x1, x29, #64
    str x1, [x29, #32]
    ldr x2, [x0]
    str x2, [x1]
    str x1, [x0]
    add x0, x1, #8
    bl _setjmp
    cbnz x0, .Ltry_caught
    ldr x15, [x29, #16]
    ldr x16, [x15, #8]
    mov x0, #1
    blr x16
    str x0, [x29, #40]
    ldr x0, [x29, #32]
    ldr x1, [x0]
    ldr x2, [x29, #56]
    str x1, [x2]
    ldr x0, [x29, #40]
    ldp x29, x30, [sp], #288
    ret
.Ltry_caught:
    ldr x0, [x29, #32]
    ldr x3, [x0, #208]
    str x3, [x29, #48]
    ldr x1, [x0]
    ldr x2, [x29, #56]
    str x1, [x2]
    ldr x15, [x29, #24]
    ldr x0, [x29, #48]
    cbz x15, .Ltry_capture
    ldr x16, [x15, #8]
    blr x16
    ldp x29, x30, [sp], #288
    ret
.Ltry_capture:
    bl _rail_err_value
    ldp x29, x30, [sp], #288
    ret

// _rail_tstate: x0 = the calling thread's error state. While no spawned thread is live the
// caller is the main thread, and this is two loads. Otherwise pthread_getspecific, which a
// spawned thread's trampoline set and the main thread never did (it reads 0: the main block).
// It may change x1 to x17, as any call can.
_rail_tstate:
    adrp x0, _rail_threads_live@PAGE
    ldr x0, [x0, _rail_threads_live@PAGEOFF]
    cbnz x0, .Ltst_threads
    adrp x0, _rail_tstate_main@PAGE
    add x0, x0, _rail_tstate_main@PAGEOFF
    ret
.Ltst_threads:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    adrp x0, _rail_tkey@PAGE
    ldr x0, [x0, _rail_tkey@PAGEOFF]
    bl _pthread_getspecific
    cbnz x0, .Ltst_done
    adrp x0, _rail_tstate_main@PAGE
    add x0, x0, _rail_tstate_main@PAGEOFF
.Ltst_done:
    ldp x29, x30, [sp], #16
    ret

// _rail_raise: x0 = the message, x1 = where the `error` call is written ("file:line:col" as a
// C string, or 0 when the compiler made the call up). Inside a `try`: longjmp to the handler,
// no return. Outside every `try` (2026-12-18): the program stops here, `rail: unhandled error:
// <message>` and `  raised at <where>` on stderr, exit 1. Until that day it returned an error
// object and the program went on (it printed, wrote files, computed with the object) and only
// main's return said so. A binding the program inspects with is_error or err_msg is compiled
// inside a handler of its own (err_capture in tools/compile.rail), which _rail_err_value ends.
//@ let rraise
_rail_raise:
    stp x29, x30, [sp, #-48]!
    mov x29, sp
    str x0, [x29, #16]
    str x1, [x29, #24]
    bl _rail_tstate
    str x0, [x29, #32]
    ldr x1, [x29, #24]
    str x1, [x0, #16]
    ldr x2, [x0]
    cbz x2, .Lraise_nohandler
    ldr x0, [x29, #16]
    str x0, [x2, #208]
    add x0, x2, #8
    mov x1, #1
    bl _longjmp
.Lraise_nohandler:
    ldr x1, [x29, #32]
    ldr x0, [x29, #16]
    bl _rail_err_note
    ldr x0, [x29, #32]
    bl _rail_err_report

// An error kept as a value (2026-11-19, reached only through a capture since 2026-12-18). The
// error object is [tag 8, message, owner]: owner is the state of the thread that kept it, and
// becomes the tagged int 1 once it has been looked at. _rail_err_value counts the object in its
// thread's state (+8). is_error (when true) and err_msg call _rail_err_seen, which marks it and
// takes it off that count when the thread that looks is the one that kept it; a thread that
// looks at another thread's error counts it at +288 of its own state, so no thread writes a
// count that is not its own. The errors kept and never looked at are the sum of +8 less the
// sum of +288 over every thread. main's epilogue calls _rail_exit_check with the exit code in
// x0: above zero, it prints the last error kept by a thread whose +8 is above zero (main first)
// and exits 1, so a captured value nobody looked at is not a silent success. Every spawned
// thread's record is on the list _rail_tlist from its spawn on (runtime/arm64/thread.s), joined
// or still running. Until 2026-12-20 a look took the error off the count of the thread that
// looked, a thread added its count to a block of its own when its closure returned, and main's
// check read that block and main's count only: main, having looked at an error a worker kept
// (-1) and kept one of its own nobody looked at (+1), ended with exit 0 while that worker ran,
// and once it was joined the report named the error main had looked at (t726).
// The message is copied (255 bytes at most) when kept, so the report does not depend on the
// collector. The report can still name an error the program looked at: a thread's last kept one
// when an earlier one of its is the one nobody looked at, or a worker's own when another
// thread looked at it and a second worker's is the one left. One error object looked at by two
// threads at the same instant can be taken off twice (the mark is not atomic).
//@ let rerr
_rail_err_value:
    stp x29, x30, [sp, #-32]!
    mov x29, sp
    str x0, [x29, #16]
    bl _rail_tstate
    str x0, [x29, #24]
    mov x1, x0
    ldr x0, [x29, #16]
    bl _rail_err_note
    ldr x1, [x29, #24]
    ldr x2, [x1, #8]
    add x2, x2, #1
    str x2, [x1, #8]
    mov x0, #24
    bl _rail_alloc
    mov x1, #8
    str x1, [x0]
    ldr x1, [x29, #16]
    str x1, [x0, #8]
    ldr x1, [x29, #24]
    str x1, [x0, #16]
    ldp x29, x30, [sp], #32
    ret
// _rail_err_note: x0 = the message, x1 = a thread's state. Where the last error was raised
// (+16) becomes where this one was (+24), and the message is copied to +32.
_rail_err_note:
    stp x29, x30, [sp, #-32]!
    mov x29, sp
    str x1, [x29, #16]
    ldr x2, [x1, #16]
    str x2, [x1, #24]
    mov w3, #0
    strb w3, [x1, #32]
    tst x0, #1
    b.ne .Lnote_done
    bl _str_unwrap
    ldr x1, [x29, #16]
    add x1, x1, #32
    mov x2, #0
.Lnote_cp:
    ldrb w3, [x0, x2]
    strb w3, [x1, x2]
    cbz w3, .Lnote_done
    add x2, x2, #1
    cmp x2, #255
    b.lo .Lnote_cp
    mov w3, #0
    strb w3, [x1, x2]
.Lnote_done:
    ldp x29, x30, [sp], #32
    ret
_rail_err_seen:
    tst x0, #1
    b.ne .Lerr_seen_ret
    ldr x1, [x0]
    and x1, x1, #0x7fffffffffffffff
    cmp x1, #8
    b.ne .Lerr_seen_ret
    ldr x1, [x0, #16]
    cmp x1, #3
    b.eq .Lerr_seen_ret
    mov x2, #3
    str x2, [x0, #16]
    stp x29, x30, [sp, #-32]!
    mov x29, sp
    str x0, [x29, #16]
    str x1, [x29, #24]
    bl _rail_tstate
    ldr x1, [x29, #24]
    cmp x0, x1
    b.ne .Lerr_seen_other
    ldr x2, [x0, #8]
    sub x2, x2, #1
    str x2, [x0, #8]
    b .Lerr_seen_done
.Lerr_seen_other:
    ldr x2, [x0, #288]
    add x2, x2, #1
    str x2, [x0, #288]
.Lerr_seen_done:
    ldr x0, [x29, #16]
    ldp x29, x30, [sp], #32
.Lerr_seen_ret:
    ret
// _rail_exit_check: x0 = main's exit code, kept. x2 = what main and every thread ever spawned
// kept (+8) less what each looked at of another's (+288); x5 = the state to report: main's when
// its +8 is above zero, else that of the first thread on the list (the latest spawned) whose +8
// is. A sum above zero has a +8 above zero, so x5 is set whenever the report is reached.
_rail_exit_check:
    adrp x1, _rail_tstate_main@PAGE
    add x1, x1, _rail_tstate_main@PAGEOFF
    ldr x2, [x1, #8]
    mov x5, #0
    cmp x2, #0
    csel x5, x1, x5, gt
    ldr x4, [x1, #288]
    sub x2, x2, x4
    adrp x3, _rail_tlist@PAGE
    ldr x3, [x3, _rail_tlist@PAGEOFF]
.Lexit_walk:
    cbz x3, .Lexit_sum
    ldr x4, [x3, #40]
    add x2, x2, x4
    cmp x4, #0
    b.le .Lexit_next
    cbnz x5, .Lexit_next
    add x5, x3, #32
.Lexit_next:
    ldr x4, [x3, #320]
    sub x2, x2, x4
    ldr x3, [x3, #328]
    b .Lexit_walk
.Lexit_sum:
    cmp x2, #0
    b.gt .Lexit_report
    ret
.Lexit_report:
    mov x0, x5
    bl _rail_err_report
// _rail_err_report: x0 = a thread's state; its last error noted, on stderr, then exit 1; never
// returns. Raw Darwin writes; tools/linux_libc.s has the Linux one (build_linux strips this one).
_rail_err_report:
    mov x19, x0
    mov x0, #2
    adrp x1, _rail_err_hdr@PAGE
    add x1, x1, _rail_err_hdr@PAGEOFF
    mov x2, #23
    movz x16, #4
    movk x16, #0x200, lsl #16
    svc #0x80
    add x0, x19, #32
    bl _strlen
    mov x2, x0
    mov x0, #2
    add x1, x19, #32
    movz x16, #4
    movk x16, #0x200, lsl #16
    svc #0x80
    mov x0, #2
    adrp x1, _rail_err_nl@PAGE
    add x1, x1, _rail_err_nl@PAGEOFF
    mov x2, #1
    movz x16, #4
    movk x16, #0x200, lsl #16
    svc #0x80
    ldr x1, [x19, #24]
    cbz x1, .Lreport_exit
    mov x0, #2
    adrp x1, _rail_err_at@PAGE
    add x1, x1, _rail_err_at@PAGEOFF
    mov x2, #12
    movz x16, #4
    movk x16, #0x200, lsl #16
    svc #0x80
    ldr x0, [x19, #24]
    bl _strlen
    mov x2, x0
    mov x0, #2
    ldr x1, [x19, #24]
    movz x16, #4
    movk x16, #0x200, lsl #16
    svc #0x80
    mov x0, #2
    adrp x1, _rail_err_nl@PAGE
    add x1, x1, _rail_err_nl@PAGEOFF
    mov x2, #1
    movz x16, #4
    movk x16, #0x200, lsl #16
    svc #0x80
.Lreport_exit:
    mov x0, #1
    bl _exit.libc
.data
_rail_err_hdr:
    .asciz "rail: unhandled error: "
_rail_err_at:
    .asciz "  raised at "
_rail_err_nl:
    .asciz "\n"
.p2align 3
_rail_tkey:
    .quad 0
_rail_tkey_made:
    .quad 0
_rail_tstate_main:
    .quad 0
    .quad 0
    .quad 0
    .quad 0
    .space 256
    .quad 0
.p2align 3
_rail_tlist:
    .quad 0
.text

// Stack overflow (2026-11-19). Unbounded recursion ran off the 256 MB main stack and died as a
// bare `Bus error`. _rail_sig_init (called from main's prologue, after _rail_stack_top is set)
// maps a 64 KB alternate stack and installs one handler for SIGSEGV and SIGBUS. A fault whose
// address lies in the main stack's range or the megabyte under it prints `rail: stack
// overflow` and exits 1. Any other fault is sent again with the default action restored
// (SA_RESETHAND), so a wild pointer still dies by its signal and a caller still sees 138/139.
// Raw Darwin syscalls: mmap 197, sigaltstack 53, sigaction 46, getpid 20, kill 37. The kernel
// enters sa_tramp with x2 = signal and x3 = siginfo (si_addr at +24); the handler never
// returns, so it is its own trampoline. A spawned thread has no alternate stack: its overflow
// faults again inside the handler and dies by the signal, as before.
//
// The stack limit (2026-12-18). The handler above sees only a fault on the main stack, so a
// recursion in a spawned thread died as `Illegal instruction: 4` (exit 132) and one in a fiber
// as `Bus error: 10` (exit 138), or wrote below its 64 KB into the heap and went on. Every
// function and every lambda the compiler emits now compares its new frame pointer with x28
// after its prologue (`cmp x29, x28`, `b.lo`) and on a frame below it calls
// _rail_stack_overflow with its own name (a lambda says `<lambda>`, t614): `rail: stack overflow in NAME (recursion too deep)` on stderr and exit 1. x28 is
// callee-saved and no other code here or in the compiler's output writes it, so it holds the
// limit of whichever stack runs: _rail_sig_init sets it for the main stack (254 MB below
// _rail_stack_top: the 256 MB stack less the argument area, up to 1 MB, and a margin for the
// runtime and libSystem calls below the last Rail frame), _rail_thread_tramp for a spawned
// thread's (its base plus 16 KB) and _rail_await for a fiber's (its base plus 16 KB, the
// 16 KB the fiber's stack gained). A runtime function that recurses past the limit (show of a
// list nested a million deep) still meets the guard page: on the main stack the handler
// above says so, elsewhere the signal ends it.
//@ let rsig
_rail_sig_init:
    stp x29, x30, [sp, #-64]!
    mov x29, sp
    mov x0, #0
    mov x1, #65536
    mov x2, #3
    mov x3, #0x1002
    mov x4, #-1
    mov x5, #0
    movz x16, #197
    movk x16, #0x200, lsl #16
    svc #0x80
    b.cs .Lsig_init_done
    str x0, [x29, #16]
    mov x1, #65536
    str x1, [x29, #24]
    str xzr, [x29, #32]
    add x0, x29, #16
    mov x1, #0
    movz x16, #53
    movk x16, #0x200, lsl #16
    svc #0x80
    b.cs .Lsig_init_done
    adrp x2, _rail_sig_handler@PAGE
    add x2, x2, _rail_sig_handler@PAGEOFF
    str x2, [x29, #40]
    str x2, [x29, #48]
    mov x2, #0x55
    lsl x2, x2, #32
    str x2, [x29, #56]
    mov x0, #11
    add x1, x29, #40
    mov x2, #0
    movz x16, #46
    movk x16, #0x200, lsl #16
    svc #0x80
    mov x0, #10
    add x1, x29, #40
    mov x2, #0
    movz x16, #46
    movk x16, #0x200, lsl #16
    svc #0x80
.Lsig_init_done:
    adrp x10, _rail_stack_top@PAGE
    ldr x10, [x10, _rail_stack_top@PAGEOFF]
    movz x11, #0xfe0, lsl #16
    sub x28, x10, x11
    ldp x29, x30, [sp], #64
    ret
_rail_sig_handler:
    mov x19, x2
    ldr x9, [x3, #24]
    adrp x10, _rail_stack_top@PAGE
    ldr x10, [x10, _rail_stack_top@PAGEOFF]
    cbz x10, .Lsig_other
    cmp x9, x10
    b.hs .Lsig_other
    movz x11, #0x1010, lsl #16
    sub x10, x10, x11
    cmp x9, x10
    b.lo .Lsig_other
    mov x0, #2
    adrp x1, _rail_sig_msg@PAGE
    add x1, x1, _rail_sig_msg@PAGEOFF
    mov x2, #42
    movz x16, #4
    movk x16, #0x200, lsl #16
    svc #0x80
    mov x0, #1
    movz x16, #1
    movk x16, #0x200, lsl #16
    svc #0x80
.Lsig_other:
    movz x16, #20
    movk x16, #0x200, lsl #16
    svc #0x80
    mov x1, x19
    mov x2, #1
    movz x16, #37
    movk x16, #0x200, lsl #16
    svc #0x80
    mov x0, #1
    movz x16, #1
    movk x16, #0x200, lsl #16
    svc #0x80
// _rail_stack_overflow: x0 = the name of the function whose frame fell below x28 (a C string
// the compiler put beside the function). Raw write and exit: the stack is nearly gone, and
// _rail_print writes unbuffered, so nothing printed before is lost.
_rail_stack_overflow:
    mov x19, x0
    mov x20, #0
.Lrail_so_len:
    ldrb w9, [x19, x20]
    cbz w9, .Lrail_so_say
    add x20, x20, #1
    b .Lrail_so_len
.Lrail_so_say:
    mov x0, #2
    adrp x1, _rail_so_msg@PAGE
    add x1, x1, _rail_so_msg@PAGEOFF
    mov x2, #24
    movz x16, #4
    movk x16, #0x200, lsl #16
    svc #0x80
    mov x0, #2
    mov x1, x19
    mov x2, x20
    movz x16, #4
    movk x16, #0x200, lsl #16
    svc #0x80
    mov x0, #2
    adrp x1, _rail_so_why@PAGE
    add x1, x1, _rail_so_why@PAGEOFF
    mov x2, #22
    movz x16, #4
    movk x16, #0x200, lsl #16
    svc #0x80
    mov x0, #1
    movz x16, #1
    movk x16, #0x200, lsl #16
    svc #0x80
.data
_rail_sig_msg:
    .asciz "rail: stack overflow (recursion too deep)\n"
_rail_so_msg:
    .asciz "rail: stack overflow in "
_rail_so_why:
    .asciz " (recursion too deep)\n"
.p2align 3
.text

//@ cat rtry, rraise, rerr, rsig
