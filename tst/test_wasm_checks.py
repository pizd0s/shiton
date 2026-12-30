#!/usr/bin/env python3
"""Wasm-specific backend tests: tail C-call defer order (Bug #15) and --ir on
TAILS_BY (Bug #16).
"""
import re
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
        _     = c.fd_write(1, &iov, 1, &wrote)


fn runTailC() -> u16:
    tailMsg = "tail\\n"
    iov     = c.wasi_ciovec:
        buf     = tailMsg.all().items()
        buf_len = u32(tailMsg.all().size())

    wrote = u32(0)

    defer writeFd("defer\\n")

    unsafe tail c.fd_write(1, &iov, 1, &wrote)


@entry
fn main(args: []Str) -> i32:
    _ = args
    _ = runTailC()

    return 0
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
    acc = u64(s1(1)) + u64(s2(2)) + u64(s3(3, 4)) + s4(5) + u64(s5(1))
    acc += u64(s6(2)) + u64(s7(3)) + u64(s8(4)) + s9(1, 2) + u64(s10(1, 2, 3))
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

    filled(bytes.all(), 3)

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


def main():
    args = run.parse_args()
    failed = []
    for fn in (test_ir_tails_by, test_ir_said):
        try:
            fn(args)
        except Exception as exc:
            failed.append(f"{fn.__name__}: {exc}")
    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    main()
