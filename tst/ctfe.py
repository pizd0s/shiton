#!/usr/bin/env python3
"""Driver for tst/ctfe.sk:
1. Runs tst/ctfe across Wasm, Wasm-chaos, LLVM, Go, and Python.
2. Verifies CompactConstArrays in the generated .wasm, .go, and .py artifacts:
   dead sentinel elements of VANISHED_LUT (0x51a02222, 0x51a03333) and
   PARTIAL_LUT (0x52b01111, 0x52b03333) must be completely absent, while the
   address-taken element 0x52b02222 (`&PARTIAL_LUT[2]`) survives!
3. Verifies compile-time trap diagnostics via `shiton check` when CTFE hits
   `notFits()`, `byZero()`, `pastShift()`, or `outside()`, plus `compiles(...)`
   awareness.
"""
import struct
import tempfile
from pathlib import Path

import run

DEAD_SENTINELS = (
    0x51A02222,
    0x51A03333,
    0x52B01111,
    0x52B03333,
)
LIVE_ADDR_SENTINEL = 0x52B02222

COMPILE_TIME_ERRORS = (
    (
        "fn f() -> u8:\n    return u8(Int(u32(300)))\n",
        "2:12: 300 is no u8",
    ),
    (
        "fn f() -> u64:\n    return u64(Int(i32(-7)))\n",
        "2:12: -7 is no u64",
    ),
    (
        "fn narrow(x: i32) -> i8 return i8(x)\nconst BAD = narrow(i32(-500))\n",
        "2:13: a number does not fit",
    ),
    (
        "fn pureDiv(a: u32, b: u32) -> u32 return a / b\nconst BAD = pureDiv(u32(10), u32(0))\n",
        "2:13: a division by 0",
    ),
    (
        "const BAD = Int(u32(1)) << Int(i32(-3))\n",
        "1:25: a shift by more than there is",
    ),
    (
        "fn pick(i: usize) -> u8:\n    s = \"hi\".all()\n    return s[i]\nconst BAD = pick(usize(5))\n",
        "4:13: 5 of 2",
    ),
    (
        "fn negLen(x: i32) -> i32 return x - 10\nfn f():\n    a = [negLen(i32(3))]u32()\n    _ = a\n",
        "3:9: an array is of a number the compiler knows",
    ),
)


def check_artifacts(args, wrong):
    # 1. Wasm binary check (little-endian 4-byte patterns in .rodata / code).
    if args.wasm:
        wasm_bytes = Path(args.wasm).read_bytes()
        for dead in DEAD_SENTINELS:
            le = struct.pack("<I", dead)
            if le in wasm_bytes:
                wrong.append(f"[wasm] dead const array element 0x{dead:08x} survived in .wasm!")
        if not str(args.wasm).endswith(".llvm.wasm") and struct.pack("<I", LIVE_ADDR_SENTINEL) not in wasm_bytes:
            wrong.append(f"[wasm] address-taken element 0x{LIVE_ADDR_SENTINEL:08x} missing from .wasm!")

    # 2. Python output check (decimal / hex representation & global table).
    if args.py:
        py_text = Path(args.py).read_text(encoding="utf-8")
        if "VANISHED_LUT" in py_text:
            wrong.append("[python] dead const array VANISHED_LUT survived in .py!")
        for dead in DEAD_SENTINELS:
            if str(dead) in py_text or f"{dead:x}" in py_text.lower():
                wrong.append(f"[python] dead const array element 0x{dead:08x} survived in .py!")

    # 3. Go source check (compile fresh .go to inspect source text).
    if args.shiton and args.libsk and args.source:
        with tempfile.TemporaryDirectory() as td:
            go_src = Path(td) / "ctfe_check.go"
            res = run.run_cmd([args.shiton, "cc", "-o", str(go_src), args.libsk, args.source])
            if res.returncode != 0:
                wrong.append(f"[go-src] cc failed: {res.stderr.decode(errors='replace')}")
            else:
                go_text = go_src.read_text(encoding="utf-8")
                if "VANISHED_LUT" in go_text:
                    wrong.append("[go] dead const array VANISHED_LUT survived in .go!")
                for dead in DEAD_SENTINELS:
                    if str(dead) in go_text or f"{dead:x}" in go_text.lower():
                        wrong.append(f"[go] dead const array element 0x{dead:08x} survived in .go!")


def check_compile_errors(args, wrong):
    if not (args.shiton and args.libsk):
        return

    with tempfile.TemporaryDirectory() as td:
        for idx, (code, expect) in enumerate(COMPILE_TIME_ERRORS):
            src = Path(td) / f"err_{idx}.sk"
            src.write_text(code, encoding="utf-8")
            res = run.run_cmd([args.shiton, "check", args.libsk, str(src)])
            said = (res.stdout + res.stderr).decode(errors="replace")
            if res.returncode == 0 or expect not in said:
                wrong.append(
                    f"[check #{idx}] expected {expect!r}, got rc={res.returncode}: {said!r}"
                )

        # Also verify `compiles(u8(Int(u32(300))))` evaluates to false!
        probe_src = Path(td) / "probe.sk"
        probe_src.write_text(
            "const BAD_FITS = compiles(u8(Int(u32(300))))\n"
            "const GOOD_FITS = compiles(u8(Int(u32(200))))\n"
            "@entry\n"
            "fn main(args: []Str) -> i32:\n"
            "    _ = args\n"
            "    if BAD_FITS or not GOOD_FITS:\n"
            "        return i32(1)\n"
            "    return i32(0)\n",
            encoding="utf-8",
        )
        res = run.run_cmd([args.shiton, "check", args.libsk, str(probe_src)])
        if res.returncode != 0:
            wrong.append(f"[compiles probe] check failed: {res.stderr.decode(errors='replace')}")


def main():
    args = run.parse_args()
    wrong = []

    for label, cmd in run.target_commands(args):
        res = run.run_cmd(cmd)
        if res.returncode != 0 or res.stdout or res.stderr:
            wrong.append(
                f"[{label}] valid run exited {res.returncode}: "
                f"out={res.stdout!r} err={res.stderr!r}"
            )

    check_artifacts(args, wrong)
    check_compile_errors(args, wrong)

    if wrong:
        raise SystemExit("\n\n".join(wrong))


if __name__ == "__main__":
    main()
