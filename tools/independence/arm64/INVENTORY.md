# The instruction inventory

Every instruction word of the self-compile of master cd15efd (`rail_native --out-prefix P self`)
and of the 488 corpus programs `corpus.py` builds (the suite's `run_test` programs, the tree's
programs, one program importing each stdlib module), classified by the model's decoder
(`inventory.py`, measured 2026-12-18). 489 binaries, 3958004 instruction words, 118 forms, 74354 distinct
words, 0 undecoded. A form is one encoding class at one width; `programs` counts the binaries
that hold it (every binary carries the runtime, so a runtime form is in all of them).

| form | words | distinct | programs | one of them, as Rail wrote it |
|---|---:|---:|---:|---|
| `LDR_x_uimm` | 565987 | 769 | 489 | `ldr x0, [x29, #24]` |
| `STR_x_uimm` | 353311 | 712 | 489 | `str x0, [x29, #16]` |
| `STR_x_pre` | 305707 | 4 | 489 | `str x0, [sp, #-16]!` |
| `LDR_x_post` | 305707 | 18 | 489 | `ldr x1, [sp], #16` |
| `BL` | 291430 | 66982 | 489 | `bl _rail_div` |
| `MOVZ_x` | 290137 | 557 | 489 | `movz x0, #1985` |
| `ADD_imm_x` | 254133 | 676 | 489 | `mov x29, sp` |
| `B.cond` | 178472 | 462 | 489 | `b.eq .Lop_heap_0` |
| `RET` | 112298 | 1 | 489 | `ret` |
| `B` | 109434 | 2275 | 489 | `b .Lop_done_0` |
| `ADRP` | 92807 | 430 | 489 | `adrp x0, _rail_nil@PAGE` |
| `SBFM_x` | 79390 | 18 | 489 | `asr x0, x0, #1` |
| `SUBS_sreg_x` | 78024 | 37 | 489 | `cmp x1, x0` |
| `SUBS_imm_x` | 73336 | 127 | 489 | `cmp x0, #1` |
| `UBFM_x` | 66970 | 39 | 489 | `lsl x0, x0, #1` |
| `LDP_x_post` | 63802 | 7 | 489 | `ldp x29, x30, [sp], #32` |
| `SUB_imm_x` | 51684 | 56 | 489 | `sub sp, sp, #80` |
| `LDP_x_off` | 47638 | 16 | 489 | `ldp x29, x30, [sp]` |
| `ORR_imm_x` | 45942 | 4 | 489 | `orr x0, x0, #1` |
| `STP_x_pre` | 45220 | 7 | 489 | `stp x29, x30, [sp, #-32]!` |
| `ORR_reg_x` | 42659 | 56 | 489 | `orr x0, x0, x1` |
| `ANDS_imm_x` | 39612 | 10 | 489 | `tst x8, #1` |
| `ADD_sreg_x` | 37573 | 39 | 489 | `add x0, x1, x0` |
| `MOVK_x` | 32420 | 331 | 489 | `movk x0, #21504, lsl #16` |
| `CBZ_x` | 31297 | 48 | 489 | `cbz x1, .Lreq_raw_cmp` |
| `STP_x_off` | 30230 | 16 | 489 | `stp x29, x30, [sp]` |
| `SVC` | 28362 | 1 | 489 | `svc #0x80` |
| `LDR_x_reg` | 27339 | 15 | 489 | `ldr x0, [x0, x1, lsl #3]` |
| `MOVZ_w` | 24356 | 26 | 489 | `mov w1, #0` |
| `STRB_w_uimm` | 20350 | 18 | 489 | `strb w1, [x0, #16]` |
| `AND_reg_x` | 19527 | 3 | 489 | `and x0, x0, x1` |
| `ADR` | 18867 | 251 | 489 | `adr x0, .Lstr_216` |
| `SUB_sreg_x` | 18341 | 28 | 489 | `sub x0, x1, x0` |
| `CSINC_x` | 15868 | 8 | 489 | `cset x0, ge` |
| `STR_x_reg` | 15213 | 8 | 489 | `str x2, [x0, x1, lsl #3]` |
| `AND_imm_x` | 13699 | 10 | 489 | `and x2, x2, #0x7fffffffffffffff` |
| `CBNZ_x` | 13236 | 25 | 489 | `cbnz x10, .Lmh_d64_int_bits` |
| `STRB_w_reg` | 9867 | 11 | 489 | `strb w1, [x4, x7]` |
| `CSEL_x` | 8130 | 16 | 489 | `csel x0, x8, x0, ne` |
| `MADD_x` | 6448 | 8 | 489 | `mul x0, x1, x0` |
| `STR_d_uimm` | 6139 | 13 | 489 | `str d8, [x29, #32]` |
| `LDR_d_uimm` | 5310 | 14 | 489 | `ldr d8, [x29, #32]` |
| `LDRB_w_reg` | 5183 | 9 | 489 | `ldrb w0, [x0, x1]` |
| `FMOV_from_gp_64_64` | 4979 | 7 | 489 | `fmov d1, x1` |
| `CBZ_w` | 4401 | 9 | 489 | `cbz w3, .Lraise_count` |
| `BLR` | 4013 | 2 | 489 | `blr x16` |
| `MOVN_x` | 3898 | 20 | 489 | `movn x0, #0` |
| `LDRB_w_uimm` | 3835 | 6 | 489 | `ldrb w0, [x0]` |
| `LDR_w_uimm` | 3423 | 3 | 489 | `ldr w0, [x29, #28]` |
| `LDRB_w_post` | 3423 | 5 | 489 | `ldrb w4, [x1], #1` |
| `SUBS_imm_w` | 3423 | 7 | 489 | `cmp w0, #10` |
| `LSLV_x` | 3355 | 5 | 489 | `lsl x0, x0, x1` |
| `LSRV_x` | 3295 | 3 | 489 | `lsr x0, x0, x1` |
| `STRB_w_post` | 2934 | 4 | 489 | `strb w4, [x0], #1` |
| `FCMP_64` | 2696 | 1 | 489 | `fcmp d1, d0` |
| `STR_d_pre` | 2445 | 1 | 489 | `str d0, [sp, #-16]!` |
| `SDIV_x` | 2246 | 7 | 489 | `sdiv x0, x1, x0` |
| `FMOV_to_gp_64_64` | 2156 | 5 | 489 | `fmov x0, d0` |
| `MSUB_x` | 2032 | 6 | 489 | `msub x0, x8, x0, x1` |
| `UDIV_x` | 1956 | 3 | 489 | `udiv x5, x0, x3` |
| `STP_d_off` | 1956 | 4 | 489 | `stp d8, d9, [x0, #104]` |
| `LDP_d_off` | 1956 | 4 | 489 | `ldp d8, d9, [x0, #104]` |
| `LDR_x_unscaled` | 1468 | 2 | 489 | `ldr x1, [x0, #-8]` |
| `SUBS_sreg_w` | 1467 | 3 | 489 | `cmp w4, w5` |
| `STR_d_reg` | 1467 | 3 | 489 | `str d0, [x4, x5, lsl #3]` |
| `SCVTF_64_64` | 1036 | 4 | 489 | `scvtf d0, x0` |
| `STR_w_uimm` | 982 | 6 | 489 | `str w0, [x29, #24]` |
| `LDR_d_reg` | 978 | 2 | 489 | `ldr d0, [x0, x1, lsl #3]` |
| `CLZ_x` | 978 | 2 | 489 | `clz x3, x3` |
| `TBNZ` | 978 | 2 | 489 | `tbnz x1, #63, .Ltm_ret` |
| `FMUL_64` | 741 | 2 | 489 | `fmul d0, d1, d0` |
| `EOR_reg_x` | 711 | 1 | 79 | `eor x0, x0, x1` |
| `FADD_64` | 609 | 2 | 489 | `fadd d0, d1, d0` |
| `FSUB_64` | 570 | 1 | 489 | `fsub d0, d1, d0` |
| `FDIV_64` | 541 | 1 | 489 | `fdiv d0, d1, d0` |
| `FCVT_32_64` | 511 | 3 | 489 | `fcvt s0, d0` |
| `FCVT_64_32` | 502 | 2 | 489 | `fcvt d0, s0` |
| `STR_x_unscaled` | 490 | 1 | 489 | `str x1, [x0, #-8]` |
| `CBNZ_w` | 489 | 1 | 489 | `cbnz w7, .Lsr_cp3` |
| `STR_s_reg` | 489 | 1 | 489 | `str s0, [x7, x8]` |
| `LDR_s_reg` | 489 | 1 | 489 | `ldr s0, [x7, x8]` |
| `TBZ` | 489 | 1 | 489 | `tbz x3, #0, .Ltm_ret` |
| `MOVN_w` | 489 | 1 | 489 | `mov w23, #-1` |
| `LSRV_w` | 489 | 1 | 489 | `lsr w5, w23, w4` |
| `AND_imm_w` | 489 | 1 | 489 | `and w5, w5, #3` |
| `SUB_imm_w` | 489 | 1 | 489 | `sub w3, w3, #48` |
| `FCVTZS_64_64` | 71 | 4 | 33 | `fcvtzs x0, d0` |
| `BR` | 24 | 1 | 8 | `br x16` |
| `EOR_imm_x` | 17 | 1 | 15 | `eor x0, x0, #2` |
| `FNEG_64` | 15 | 1 | 13 | `fneg d0, d0` |
| `FMOV_64` | 15 | 3 | 3 | `fmov d2, d0` |
| `FMADD_32` | 4 | 1 | 2 | `fmadd s0, s0, s1, s2` |
| `UMOV_d` | 4 | 4 | 1 | `umov x3, v2.d[0]` |
| `FMOV_from_gp_32_32` | 3 | 3 | 2 | `fmov s0, w2` |
| `FADD_2d` | 3 | 3 | 1 | `fadd v2.2d, v0.2d, v1.2d` |
| `SMULH` | 2 | 1 | 2 | `smulh x4, x0, x1` |
| `FSQRT_64` | 2 | 1 | 2 | `fsqrt d0, d0` |
| `LDRH_w_post` | 2 | 1 | 1 | `ldrh w2, [x0], #2` |
| `UBFM_w` | 2 | 1 | 1 | `lsl w2, w2, #16` |
| `DUP_elem_2d` | 2 | 2 | 1 | `dup v3.2d, v0.d[0]` |
| `SCVTF_vec_2d` | 2 | 2 | 1 | `scvtf v7.2d, v7.2d` |
| `FABS_64` | 2 | 1 | 1 | `fabs d0, d0` |
| `RORV_x` | 1 | 1 | 1 | `ror x0, x0, x2` |
| `SCVTF_64_32` | 1 | 1 | 1 | `scvtf d1, w1` |
| `LDR_d_post` | 1 | 1 | 1 | `ldr d1, [x0], #8` |
| `STR_d_post` | 1 | 1 | 1 | `str d0, [x1], #8` |
| `FCVT_64_16` | 1 | 1 | 1 | `fcvt d0, h0` |
| `LDP_q_post` | 1 | 1 | 1 | `ldp q0, q1, [x0], #32` |
| `FMUL_2d` | 1 | 1 | 1 | `fmul v2.2d, v2.2d, v1.2d` |
| `LDR_q_uimm` | 1 | 1 | 1 | `ldr q5, [x1, #32]` |
| `ADDP_4s` | 1 | 1 | 1 | `addp v6.4s, v5.4s, v5.4s` |
| `SSHLL_2d` | 1 | 1 | 1 | `sxtl v7.2d, v6.2s` |
| `SSHLL2_2d` | 1 | 1 | 1 | `sxtl2 v16.2d, v6.4s` |
| `STR_q_post` | 1 | 1 | 1 | `str q7, [x7], #16` |
| `LD2_2d_post` | 1 | 1 | 1 | `ld2 {v17.2d, v18.2d}, [x1], #32` |
| `TRN1_2d` | 1 | 1 | 1 | `trn1 v19.2d, v17.2d, v18.2d` |
| `FDIV_2d` | 1 | 1 | 1 | `fdiv v20.2d, v20.2d, v3.2d` |
| `TRN2_2d` | 1 | 1 | 1 | `trn2 v21.2d, v20.2d, v20.2d` |
