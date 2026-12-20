// _system for Linux ARM64 (2026-12-18): libc's system(3), which the macOS build takes from
// libSystem. /bin/sh -c cmd runs with this process's stdin, stdout, stderr and environment
// (_rail_envp), and the wait status comes back as system(3) gives it (exit code << 8, or the
// signal), -1 when no child could be made. The compiler's pin route runs the stored compiler
// through it (pin_route in tools/compile.rail). build_linux links this file only into a program
// whose assembly calls _system and does not define it (linux_wants_system: a program's own
// function named system is its own _system), so no other Linux program changes by a byte.
.text
.p2align 2
.global _system
_system:
    stp x29, x30, [sp, #-80]!
    mov x29, sp
    str x0, [x29, #16]
    // clone(SIGCHLD, 0, 0, 0, 0): fork
    mov x0, #0x11
    mov x1, #0
    mov x2, #0
    mov x3, #0
    mov x4, #0
    mov x8, #220
    svc #0
    cmp x0, #0
    b.lt .Lsys_l_fail
    cbz x0, .Lsys_l_child
    str x0, [x29, #24]
    str xzr, [x29, #32]
.Lsys_l_wait:
    // wait4(pid, &status, 0, 0), again after EINTR
    ldr x0, [x29, #24]
    add x1, x29, #32
    mov x2, #0
    mov x3, #0
    mov x8, #260
    svc #0
    cmn x0, #4
    b.eq .Lsys_l_wait
    cmp x0, #0
    b.lt .Lsys_l_fail
    ldr w0, [x29, #32]
    ldp x29, x30, [sp], #80
    ret
.Lsys_l_fail:
    mov x0, #-1
    ldp x29, x30, [sp], #80
    ret
.Lsys_l_child:
    // execve("/bin/sh", ["/bin/sh", "-c", cmd, NULL], envp); exit 127 when it returns
    adr x0, .Lsys_l_sh
    str x0, [x29, #40]
    adr x1, .Lsys_l_c
    str x1, [x29, #48]
    ldr x2, [x29, #16]
    str x2, [x29, #56]
    str xzr, [x29, #64]
    adr x0, .Lsys_l_sh
    add x1, x29, #40
    adrp x2, _rail_envp
    ldr x2, [x2, :lo12:_rail_envp]
    mov x8, #221
    svc #0
    mov x0, #127
    mov x8, #93
    svc #0
.Lsys_l_sh:
    .asciz "/bin/sh"
    .p2align 2
.Lsys_l_c:
    .asciz "-c"
    .p2align 2
