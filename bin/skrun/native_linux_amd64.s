// Between Go and the code of an object (native.go): the code runs on a stack
// of its own with R14 at its control block, where it finds what it reads of
// Go's g, and Go's own g, stack and registers wait in the block until the
// code calls the host or its first function returns. No frame of the code is
// ever on a goroutine's stack, so Go moves and scans that as it likes.

#include "go_asm.h"
#include "textflag.h"

// func enter(c *control)
//
// Leaves Go for the code: by the registers the block has for it, on its
// stack, to the address that is on top of that. Returns when the code comes
// to called.
TEXT ·enter(SB), NOSPLIT|NOFRAME, $0-8
	MOVQ	c+0(FP), R13
	MOVQ	SP, control_goSP(R13)
	MOVQ	BP, control_goBP(R13)
	MOVQ	R14, control_goG(R13)
	MOVQ	(control_ints+0)(R13), AX
	MOVQ	(control_ints+8)(R13), BX
	MOVQ	(control_ints+16)(R13), CX
	MOVQ	(control_ints+24)(R13), DI
	MOVQ	(control_ints+32)(R13), SI
	MOVQ	(control_ints+40)(R13), R8
	MOVQ	(control_ints+48)(R13), R9
	MOVQ	(control_ints+56)(R13), R10
	MOVQ	(control_ints+64)(R13), R11
	MOVQ	(control_floats+0)(R13), X0
	MOVQ	(control_floats+8)(R13), X1
	MOVQ	(control_floats+16)(R13), X2
	MOVQ	(control_floats+24)(R13), X3
	MOVQ	(control_floats+32)(R13), X4
	MOVQ	(control_floats+40)(R13), X5
	MOVQ	(control_floats+48)(R13), X6
	MOVQ	(control_floats+56)(R13), X7
	MOVQ	(control_floats+64)(R13), X8
	MOVQ	(control_floats+72)(R13), X9
	MOVQ	(control_floats+80)(R13), X10
	MOVQ	(control_floats+88)(R13), X11
	MOVQ	(control_floats+96)(R13), X12
	MOVQ	(control_floats+104)(R13), X13
	MOVQ	(control_floats+112)(R13), X14
	PXOR	X15, X15
	MOVQ	control_bp(R13), BP
	MOVQ	control_sp(R13), SP
	MOVQ	R13, R14
	RET

// Where the code comes when it calls the host, by a thunk of its GOT that
// says in R12 which of the host's functions (native.go's thunks): what Go's
// convention has the arguments in is kept in the block, the code's stack is
// left as it is, and Go goes on after its enter.
TEXT ·called(SB), NOSPLIT|NOFRAME, $0-0
	MOVQ	R12, control_call(R14)
	MOVQ	AX, (control_ints+0)(R14)
	MOVQ	BX, (control_ints+8)(R14)
	MOVQ	CX, (control_ints+16)(R14)
	MOVQ	DI, (control_ints+24)(R14)
	MOVQ	SI, (control_ints+32)(R14)
	MOVQ	R8, (control_ints+40)(R14)
	MOVQ	R9, (control_ints+48)(R14)
	MOVQ	R10, (control_ints+56)(R14)
	MOVQ	R11, (control_ints+64)(R14)
	MOVQ	X0, (control_floats+0)(R14)
	MOVQ	X1, (control_floats+8)(R14)
	MOVQ	X2, (control_floats+16)(R14)
	MOVQ	X3, (control_floats+24)(R14)
	MOVQ	X4, (control_floats+32)(R14)
	MOVQ	X5, (control_floats+40)(R14)
	MOVQ	X6, (control_floats+48)(R14)
	MOVQ	X7, (control_floats+56)(R14)
	MOVQ	X8, (control_floats+64)(R14)
	MOVQ	X9, (control_floats+72)(R14)
	MOVQ	X10, (control_floats+80)(R14)
	MOVQ	X11, (control_floats+88)(R14)
	MOVQ	X12, (control_floats+96)(R14)
	MOVQ	X13, (control_floats+104)(R14)
	MOVQ	X14, (control_floats+112)(R14)
	MOVQ	SP, control_sp(R14)
	MOVQ	BP, control_bp(R14)
	MOVQ	control_goSP(R14), SP
	MOVQ	control_goBP(R14), BP
	MOVQ	control_goG(R14), R14
	RET

// Where the code's first function returns to: a call of the host that is
// none of its functions.
TEXT ·finished(SB), NOSPLIT|NOFRAME, $0-0
	MOVQ	$-1, R12
	JMP	·called(SB)

// Where Linux comes, on Go's stack for signals, when the processor could not
// do what an instruction asks of memory: with the number of the signal in DI,
// at SI what is known of it, the address after 16 bytes, and at DX what the
// registers were (ucontext_t), which they are again when this returns. The
// code of an object that went out of its memory goes on as if it had called,
// where it was, the thunk for that. So it does when that was in moves or in
// fills, which it calls and which leave the stack as it was: it is as if it
// had called the thunk and not them. Any other is for the function that was
// here before, with all as it came: one that is not of memory that is not
// there or not to be touched (SEGV_MAPERR, SEGV_ACCERR), or is elsewhere.
TEXT ·faulted(SB), NOSPLIT|NOFRAME, $0-0
	MOVL	8(SI), AX
	DECL	AX
	CMPL	AX, $1
	JHI	other
	MOVQ	168(DX), AX
	MOVQ	160(DX), CX
	MOVQ	AX, R8
	SUBQ	·guard+guards_text(SB), R8
	CMPQ	R8, ·guard+guards_textSize(SB)
	JCS	code
	MOVQ	AX, R8
	SUBQ	·guard+guards_host(SB), R8
	CMPQ	R8, ·guard+guards_hostSize(SB)
	JCC	other
	MOVQ	(CX), AX
	JMP	where

code:
	SUBQ	$8, CX
	INCQ	AX

where:
	MOVQ	16(SI), R8
	MOVQ	R8, R9
	SUBQ	·guard+guards_memory(SB), R8
	CMPQ	R8, ·guard+guards_reach(SB)
	JCS	out
	SUBQ	·guard+guards_marks(SB), R9
	CMPQ	R9, ·guard+guards_past(SB)
	JCC	other

out:
	MOVQ	AX, (CX)
	MOVQ	CX, 160(DX)
	MOVQ	·guard+guards_thunk(SB), AX
	MOVQ	AX, 168(DX)
	RET

other:
	MOVQ	·guard+guards_other(SB), AX
	JMP	AX

// What the code copies and fills its memory by, in its own convention and
// not Go's: the address in AX, the other address or the byte in CX and how
// many bytes in DX. AX, CX, DX, SI, DI, R8 and X0 to X14 are theirs to
// change, and nothing else.
//
// Most of what a program copies or fills is a few bytes, and REP MOVSB and
// REP STOSB take tens of cycles to begin on a processor that has no fast short
// ones (FSRM), so these are for many bytes only: fewer are done by two moves
// that may be over one another, or by 16 at a time and the last 16.

// Bytes that may be over one another: all of them are read before any that is
// read later is written over, from their end when where they go begins among
// them.
TEXT ·moves(SB), NOSPLIT|NOFRAME, $0-0
	CMPQ	DX, $16
	JHI	more
	CMPQ	DX, $8
	JCC	eight
	CMPQ	DX, $4
	JCC	four
	CMPQ	DX, $2
	JCC	two
	TESTQ	DX, DX
	JEQ	none
	MOVB	(CX), SI
	MOVB	SI, (AX)

none:
	RET

two:
	MOVW	(CX), SI
	MOVW	-2(CX)(DX*1), DI
	MOVW	SI, (AX)
	MOVW	DI, -2(AX)(DX*1)
	RET

four:
	MOVL	(CX), SI
	MOVL	-4(CX)(DX*1), DI
	MOVL	SI, (AX)
	MOVL	DI, -4(AX)(DX*1)
	RET

eight:
	MOVQ	(CX), SI
	MOVQ	-8(CX)(DX*1), DI
	MOVQ	SI, (AX)
	MOVQ	DI, -8(AX)(DX*1)
	RET

more:
	CMPQ	DX, $32
	JHI	many
	MOVOU	(CX), X0
	MOVOU	-16(CX)(DX*1), X1
	MOVOU	X0, (AX)
	MOVOU	X1, -16(AX)(DX*1)
	RET

many:
	MOVQ	AX, SI
	SUBQ	CX, SI
	CMPQ	SI, DX
	JCS	back
	CMPQ	DX, $512
	JCC	long
	MOVOU	-16(CX)(DX*1), X1
	LEAQ	-16(DX), R8
	XORL	SI, SI

next:
	MOVOU	(CX)(SI*1), X0
	MOVOU	X0, (AX)(SI*1)
	ADDQ	$16, SI
	CMPQ	SI, R8
	JCS	next
	MOVOU	X1, -16(AX)(DX*1)
	RET

long:
	MOVQ	AX, DI
	MOVQ	CX, SI
	MOVQ	DX, CX
	REP; MOVSB
	RET

back:
	MOVOU	(CX), X1
	LEAQ	-16(DX), SI

before:
	MOVOU	(CX)(SI*1), X0
	MOVOU	X0, (AX)(SI*1)
	SUBQ	$16, SI
	JHI	before
	MOVOU	X1, (AX)
	RET

TEXT ·fills(SB), NOSPLIT|NOFRAME, $0-0
	MOVBQZX	CX, CX
	MOVQ	$0x0101010101010101, SI
	IMULQ	SI, CX
	CMPQ	DX, $16
	JHI	more
	CMPQ	DX, $8
	JCC	eight
	CMPQ	DX, $4
	JCC	four
	CMPQ	DX, $2
	JCC	two
	TESTQ	DX, DX
	JEQ	none
	MOVB	CX, (AX)

none:
	RET

two:
	MOVW	CX, (AX)
	MOVW	CX, -2(AX)(DX*1)
	RET

four:
	MOVL	CX, (AX)
	MOVL	CX, -4(AX)(DX*1)
	RET

eight:
	MOVQ	CX, (AX)
	MOVQ	CX, -8(AX)(DX*1)
	RET

more:
	CMPQ	DX, $512
	JCC	long
	MOVQ	CX, X0
	PUNPCKLQDQ	X0, X0
	LEAQ	-16(DX), R8
	XORL	SI, SI

next:
	MOVOU	X0, (AX)(SI*1)
	ADDQ	$16, SI
	CMPQ	SI, R8
	JCS	next
	MOVOU	X0, -16(AX)(DX*1)
	RET

long:
	MOVQ	AX, DI
	MOVQ	CX, AX
	MOVQ	DX, CX
	REP; STOSB
	RET

// Where the code of moves and of fills ends.
TEXT ·filled(SB), NOSPLIT|NOFRAME, $0-0
	RET

// Where these are, for the GOT and the thunks: the address of a function
// that is declared in Go is of its wrapper, which is of Go's convention.

// func calledAt() uintptr
TEXT ·calledAt(SB), NOSPLIT, $0-8
	LEAQ	·called(SB), AX
	MOVQ	AX, ret+0(FP)
	RET

// func faultedAt() uintptr
TEXT ·faultedAt(SB), NOSPLIT, $0-8
	LEAQ	·faulted(SB), AX
	MOVQ	AX, ret+0(FP)
	RET

// func finishedAt() uintptr
TEXT ·finishedAt(SB), NOSPLIT, $0-8
	LEAQ	·finished(SB), AX
	MOVQ	AX, ret+0(FP)
	RET

// func filledAt() uintptr
TEXT ·filledAt(SB), NOSPLIT, $0-8
	LEAQ	·filled(SB), AX
	MOVQ	AX, ret+0(FP)
	RET

// func movesAt() uintptr
TEXT ·movesAt(SB), NOSPLIT, $0-8
	LEAQ	·moves(SB), AX
	MOVQ	AX, ret+0(FP)
	RET

// func fillsAt() uintptr
TEXT ·fillsAt(SB), NOSPLIT, $0-8
	LEAQ	·fills(SB), AX
	MOVQ	AX, ret+0(FP)
	RET
