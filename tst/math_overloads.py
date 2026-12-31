#!/usr/bin/env python3
"""Driver for tst/math_overloads.sk: verifies operator desugaring (+ - * / %
& | ^ << >> - ~ and op=) on @comptime Int, runtime BigInt, user structs,
custom indexGet/indexPut, single evaluation of side-effecting places, and
compile-time + runtime overflow/shift traps across Wasm, Wasm-chaos, LLVM,
Go, and Python.
"""
import tempfile
from pathlib import Path

import run

TRAPS = (
    ("shift-big", "sk: a shift by more than there is", False),
    ("shift-huge", "sk: a shift by more than there is", True),
    ("shift-neg", "sk: a shift by more than there is", True),
    ("narrow-add-overflow", "sk: a number does not fit", False),
)

COMPTIME_TRAPS = (
    ("fn f(x: u32) -> u32 return x << 40\n", "a shift by 40 of a u32"),
    ("fn f(x: u32) -> u32 return x << (1 << 100)\n", "a shift by more than there is"),
    ("fn f(x: u32) -> u32 return x >> -1\n", "a shift by more than there is"),
    ("fn f(x: u8) -> u8 return x + 300\n", "300 is no u8"),
    ("fn f() -> u8 return u8(200) + 100\n", "300 is no u8"),
)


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

    for trap, expect, check_py in TRAPS:
        for label, cmd in run.target_commands(args, [trap]):
            if label == "wasm-chaos" or (label == "python" and not check_py):
                continue
            res = run.run_cmd(cmd)
            said = res.stderr.decode(errors="replace")
            if res.returncode == 0 or expect not in said:
                wrong.append(
                    f"[{label}] {trap}: exited {res.returncode}, stderr={said!r}"
                )

    if args.shiton and args.libsk:
        with tempfile.TemporaryDirectory() as td:
            for idx, (code, expect) in enumerate(COMPTIME_TRAPS):
                src = Path(td) / f"bad_{idx}.sk"
                src.write_text(code, encoding="utf-8")
                res = run.run_cmd([args.shiton, "check", args.libsk, str(src)])
                said = res.stderr.decode(errors="replace")
                if res.returncode == 0 or expect not in said:
                    wrong.append(
                        f"[comptime-trap #{idx}] rc={res.returncode}, stderr={said!r}"
                    )

    if wrong:
        raise SystemExit("\n\n".join(wrong))


if __name__ == "__main__":
    main()
