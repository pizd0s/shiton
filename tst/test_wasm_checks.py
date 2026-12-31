#!/usr/bin/env python3
"""Wasm-specific backend tests: tail C-call defer order (Bug #15) and --ir on
TAILS_BY (Bug #16).
"""
import os
import re
import shutil
import tempfile
from pathlib import Path

import run


def test_tail_c_call_defers(args):
    """Bug #15: do_(DoTail) defer fallback must run pending defers BEFORE vCallOfC."""
    code = """fn writeFd(msg: Str):
    unsafe:
        iov = c.wasi_ciovec:
            buf     = msg.all().items()
            buf_len = u32(msg.all().size())

        wrote = u32(0)
        _     = c.fd_write(i32(1), &iov, u32(1), &wrote)


fn runTailC() -> u16:
    tailMsg = "tail\\n"
    iov     = c.wasi_ciovec:
        buf     = tailMsg.all().items()
        buf_len = u32(tailMsg.all().size())

    wrote = u32(0)

    defer writeFd("defer\\n")

    unsafe tail c.fd_write(i32(1), &iov, u32(1), &wrote)


@entry
fn main(args: []Str) -> i32:
    _ = args
    _ = runTailC()

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "tail_c.sk"
        out = Path(td) / "tail_c.wasm"
        src.write_text(code)
        run.run_cmd([args.shiton, "fmt", str(src)])
        res = run.run_cmd([args.shiton, "cc", "-o", str(out), args.libsk, str(src)])
        assert res.returncode == 0, f"Bug #15 compile failed: {res.stderr.decode()}"
        ran = run.run_cmd([args.skrun, str(out)])
        assert ran.returncode == 0, f"Bug #15 run failed: {ran.stderr.decode()}"
        got = ran.stdout.decode()
        assert got == "defer\ntail\n", f"Bug #15 defer ran after C tail call! stdout={got!r}"


def test_ir_tails_by(args):
    """Bug #16: shiton cc -o out.ir must print TAILS_BY without indexing f.named(shapeId)."""
    code = """fn s1(a: u8) -> u8 return a
fn s2(a: u16) -> u16 return a
fn s3(a: u32, b: u32) -> u32 return a + b
fn s4(a: u64) -> u64 return a
fn s5(a: i8) -> i8 return a
fn s6(a: i16) -> i16 return a
fn s7(a: i32) -> i32 return a
fn s8(a: i64) -> i64 return a
fn s9(a: u32, b: u64) -> u64 return u64(a) + b
fn s10(a: u32, b: u32, cVal: u32) -> u32 return a + b + cVal


fn target1(x: u32) -> u32 return x + 1
fn target2(x: u32) -> u32 return x + 2


@cold
fn dispatch(f: fn(x: u32) -> u32, x: u32) -> u32:
    tail f(x)


@entry
fn main(args: []Str) -> i32:
    acc = u64(s1(u8(1))) + u64(s2(u16(2))) + u64(s3(u32(3), u32(4))) + s4(u64(5)) + u64(s5(i8(1)))
    acc += u64(s6(i16(2))) + u64(s7(i32(3))) + u64(s8(i64(4))) + s9(u32(1), u64(2)) + u64(s10(u32(1), u32(2), u32(3)))
    f = block if args.size() > 1 break target1 else break target2

    return i32(dispatch(f, u32(acc)) - 31)
"""
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "tails_by.sk"
        ir_out = Path(td) / "tails_by.ir"
        src.write_text(code)
        run.run_cmd([args.shiton, "fmt", str(src)])
        res = run.run_cmd([args.shiton, "cc", "-o", str(ir_out), args.libsk, str(src)])
        assert res.returncode == 0, f"Bug #16 --ir TAILS_BY crashed ({res.returncode}): {res.stderr.decode()}"
        text = ir_out.read_text()
        assert "tail_by s" in text, f"Bug #16 expected 'tail_by s<shape>' in IR:\n{text}"


def test_ir_said(args):
    """What is said of the IR: a table of functions in what the program has from
    the start, a shift that is looked at, a call by a function, both last calls,
    and where a program stops."""
    code = """type Way = fn(n: u32) -> u32

const WAYS = [Way(twice), Way(thrice)]

fn twice(n: u32) -> u32 return n * 2
fn thrice(n: u32) -> u32 return n * 3


@cold
fn filled(to: []mut u8, n: u8):
    for i in range(to.size()):
        to[i] = n + u8(i)


@cold
fn shifted(a: u32, by: u32) -> u32 return a << by


@cold
fn last(f: Way, n: u32) -> u32 tail f(n)


@cold
fn named(n: u32) -> u32 tail twice(n)


@entry
fn main(args: []Str) -> i32:
    n     = u32(args.size())
    bytes = [64]u8()

    filled(bytes.all(), u8(3))

    f = WAYS[n - 1]

    if f(n) != 2 * n:
        fatal("no")

    return i32(shifted(u32(bytes[n]), n) + last(f, n) + named(n)) - 12
"""
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "said.sk"
        ir_out = Path(td) / "said.ir"
        src.write_text(code)
        run.run_cmd([args.shiton, "fmt", str(src)])
        res = run.run_cmd([args.shiton, "cc", "-o", str(ir_out), args.libsk, str(src)])
        assert res.returncode == 0, f"the IR is not said ({res.returncode}): {res.stderr.decode()}"
        text = ir_out.read_text()
        for line in (
            r"const d\d+ WAYS size 8 align 4 = \S+ 0: twice \+ 0 4: thrice \+ 0",
            r"    sure v\d+, trap\.pastShift // \d+",
            r"    v\d+ = through v\d+, v\d+ of form \d+ // \d+",
            r"    tail_by s\d+\(v1, v2\)",
            r"    tail f\d+\(v1\)",
            r"    stop",
        ):
            assert re.search("^%s$" % line, text, re.M), f"the IR has no {line!r}"


def test_br_table_unroll_bce_and_llvm(args):
    """Verify Wasm optimizer IR/binary emission (br_table 0x0e, zero bound checks
    in bsearch & masked probe, 4x unrolling) and two-phase --llvm compilation.
    """
    code = """var SIDE = u32(0)


@cold
fn sideEffect(v: u32) -> u32:
    SIDE ^= v

    return v ^ 0x1234_5678


@cold
fn switchDense(x: u32) -> u32:
    if x == 10:
        return sideEffect(u32(1))
    else if x == 11:
        return sideEffect(u32(2))
    else if x == 12:
        return sideEffect(u32(3))
    else if x == 13:
        return sideEffect(u32(4))
    else if x == 14:
        return sideEffect(u32(5))

    return u32(0)


@cold
fn bsearchZeroBound(s: []u32, target: u32) -> usize:
    lo = usize(0)
    hi = s.size()

    while lo < hi:
        mid = lo + (hi - lo) / 2

        if s[mid] < target:
            lo = mid + 1
        else:
            hi = mid

    return lo


fn sumBytesUnrolled(bs: []u8) -> u32:
    h = u32(0)

    for b in bs:
        h = wrapAdd(wrapMul(h, u32(33)), u32(b))

    return h


fn sumBytesAlt(bs: []u8) -> u32 return u32(bs.size())


@entry
fn main(args: []Str) -> i32:
    v = [u32(2), u32(4), u32(6), u32(8), u32(10)]
    got = switchDense(u32(args.size()) + 10)
    pos = bsearchZeroBound(v.all(), u32(6))
    fnPtr = block if args.size() > 99 break sumBytesAlt else break sumBytesUnrolled
    sm = fnPtr("abcdefgh12345".all())

    if got == 0 or pos != 2 or sm == 0:
        return i32(1)

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "opt_chk.sk"
        ir_out = Path(td) / "opt_chk.ir"
        wasm_out = Path(td) / "opt_chk.wasm"
        src.write_text(code)
        run.run_cmd([args.shiton, "fmt", str(src)])

        res_ir = run.run_cmd([args.shiton, "cc", "-o", str(ir_out), args.libsk, str(src)])
        assert res_ir.returncode == 0, f"IR compile failed: {res_ir.stderr.decode()}"
        ir_text = ir_out.read_text()

        # Extract bsearchZeroBound and sumBytesUnrolled bodies from IR.
        fns = {}
        cur = None
        for ln in ir_text.splitlines():
            if ln.startswith("fn "):
                cur = ln.split("(", 1)[0][3:]
                fns[cur] = []
            elif cur is not None:
                if not ln:
                    cur = None
                else:
                    fns[cur].append(ln)

        bs_ir = "\n".join(fns.get("bsearchZeroBound", []))
        assert bs_ir, f"missing bsearchZeroBound in IR: {list(fns)}"
        assert "bound " not in bs_ir, f"bsearchZeroBound still has bound check:\n{bs_ir}"

        unroll_ir = "\n".join(fns.get("sumBytesUnrolled", []))
        assert unroll_ir, f"missing sumBytesUnrolled in IR: {list(fns)}"
        assert "+ 3" in unroll_ir, f"sumBytesUnrolled was not 4x unrolled with offset folding:\n{unroll_ir}"

        res_w = run.run_cmd([args.shiton, "cc", "-o", str(wasm_out), args.libsk, str(src)])
        assert res_w.returncode == 0, f"Wasm compile failed: {res_w.stderr.decode()}"
        wasm_bytes = wasm_out.read_bytes()
        assert b"\x0e\x05" in wasm_bytes, "expected WASM_BR_TABLE (0x0e) with 5-entry span in opt_chk.wasm"

        for extra in ([], ["-chaos"]):
            ran = run.run_cmd([args.skrun, *extra, str(wasm_out)])
            assert ran.returncode == 0, f"opt_chk.wasm {extra} failed: {ran.stderr.decode()}"

        # Two-phase LLVM backend test when clang + wasm-ld are present.
        clang_bin = args.clang or shutil.which("clang")
        wasm_ld = shutil.which("wasm-ld")
        if not wasm_ld and clang_bin:
            cand = Path(clang_bin).parent / "wasm-ld"
            if cand.is_file():
                wasm_ld = str(cand)
        if clang_bin and wasm_ld:
            llvm_wasm = Path(td) / "opt_llvm.wasm"
            env = dict(os.environ, SHITON_CLANG=str(clang_bin), SHITON_WASM_LD=str(wasm_ld))
            res_ll = run.run_cmd([args.shiton, "cc", "--llvm", "-o", str(llvm_wasm), args.libsk, str(src)], env=env)
            assert res_ll.returncode == 0, f"--llvm compile failed: {res_ll.stderr.decode()}"
            for extra in ([], ["-chaos"], ["-chaos-inplace"]):
                ran_ll = run.run_cmd([args.skrun, *extra, str(llvm_wasm)])
                assert ran_ll.returncode == 0, f"opt_llvm.wasm {extra} failed: {ran_ll.stderr.decode()}"


def test_llvm_gc_coalescing_fastmem_and_div(args):
    """Exercise two-phase --llvm optimizations under moving/inplace chaos GC:
    inlined tagged-union Error<T> slot coalescing, sret structs with heap refs,
    dynamic 0..160B fast move/zero (including overlapping slice copies),
    unaligned SWAR memSame/isValidUtf8, and u32/u64 constant division.
    """
    clang_bin = args.clang or shutil.which("clang")
    wasm_ld = shutil.which("wasm-ld")
    if not wasm_ld and clang_bin:
        cand = Path(clang_bin).parent / "wasm-ld"
        if cand.is_file():
            wasm_ld = str(cand)
    if not (clang_bin and wasm_ld):
        return

    code = """struct PairBox:
    left:  Str
    right: Vec<Str>
    num:   u64


fn makeStep(tag: u32) throws -> Str:
    if tag == 999999:
        throw Err("unreachable")

    return fmtStr(fn(f) _ = f.out("item-").out(tag).outChar(u8('-')).out(u64(tag) * u64(1000003)))


fn buildBox(base: u32) throws -> PairBox:
    a = makeStep(base + 1)
    b = makeStep(base + 2)
    d = makeStep(base + 3)
    v = Vec<Str>()

    for k in range(u32(0), u32(10)):
        v.pushBack(makeStep(base + k))

    return PairBox(a, v, u64(b.size() + d.size()))


@entry
fn main(args: []Str) -> i32:
    _ = args
    boxes = Vec<PairBox>()

    for i in range(u32(0), u32(12)):
        bx = buildBox(i * 7) else:
            return i32(1)

        boxes.pushBack(bx)

    // Dynamic overlapping and non-overlapping byte moves across 1..150B tiers.
    for sz in [usize(1), usize(2), usize(3), usize(5), usize(7), usize(8), usize(13), usize(16), usize(29), usize(32), usize(47), usize(64), usize(95), usize(128), usize(150)]:
        buf = Vec<u8>()
        buf.resize(sz + 8)

        for j in range(buf.size()):
            buf[j] = u8((j * 17 + 3) & 0xff)

        copy(buf.all().part(usize(3), sz), buf.all().part(usize(0), sz))

        for j in range(sz):
            want = u8((j * 17 + 3) & 0xff)

            if buf[j + 3] != want:
                return i32(2)

    // Unaligned SWAR slice equality & UTF-8 checks.
    s1 = "0123456789abcdefABCDEF_utf8_check_string"
    s2 = fmtStr(fn(f) _ = f.out("X").out(s1))

    if s1.all().rest(usize(1)) != s2.all().rest(usize(2)):
        return i32(3)

    if not isValidUtf8(s2.all().rest(usize(1))):
        return i32(4)

    // Constant u32 dividers & u64 / 10 boundary checks.
    u = u32(4294967295)

    if u / 10 != 429496729 or u % 10 != 5 or u / 7 != 613566756:
        return i32(5)

    big = u64(18446744073709551615)

    if fmtStr(fn(f) _ = f.out(big)) != "18446744073709551615":
        return i32(6)

    if boxes.size() != 12 or boxes[11].right[9] != "item-86-86000258":
        return i32(7)

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "llvm_full.sk"
        llvm_wasm = Path(td) / "llvm_full.wasm"
        src.write_text(code)
        run.run_cmd([args.shiton, "fmt", str(src)])
        env = dict(os.environ, SHITON_CLANG=str(clang_bin), SHITON_WASM_LD=str(wasm_ld))
        res = run.run_cmd([args.shiton, "cc", "--llvm", "-o", str(llvm_wasm), args.libsk, str(src)], env=env)
        assert res.returncode == 0, f"llvm_full.sk --llvm compile failed: {res.stderr.decode()}"
        for extra in ([], ["-chaos"], ["-chaos-inplace"]):
            ran = run.run_cmd([args.skrun, *extra, str(llvm_wasm)])
            assert ran.returncode == 0, f"llvm_full.wasm {extra} failed ({ran.returncode}): {ran.stderr.decode()}"


def main():
    args = run.parse_args()
    failed = []
    for fn in (
        test_ir_tails_by,
        test_ir_said,
        test_br_table_unroll_bce_and_llvm,
        test_llvm_gc_coalescing_fastmem_and_div,
    ):
        try:
            fn(args)
        except Exception as exc:
            failed.append(f"{fn.__name__}: {exc}")
    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    main()
