#!/usr/bin/env python3
"""Driver for tst/bigint.sk: verifies @comptime Int arbitrary-precision
arithmetic (backed internally by bin/shiton/bigint.sk), Knuth Algorithm D
division, two's-complement bitwise ops, shifts, formatting, hashing, and
compile-time trap diagnostics across Wasm, Wasm-chaos, LLVM, Go, and Python.
"""
import tempfile
from pathlib import Path

import run

COMPTIME_TRAPS = (
    ("const X = u64(-1)\nfn f() -> u64 return X\n", "-1 is no u64"),
    ("const X = u64(1 << 64)\nfn f() -> u64 return X\n", "is no u64"),
    ("const X = i64(1 << 63)\nfn f() -> i64 return X\n", "is no i64"),
    ("const X = i64(-(1 << 63) - 1)\nfn f() -> i64 return X\n", "is no i64"),
    ("const X = u8(256)\nfn f() -> u8 return X\n", "256 is no u8"),
    ("const X = 1 / 0\nfn f() -> u32 return u32(X)\n", "a division by 0"),
    ("const X = 1 % 0\nfn f() -> u32 return u32(X)\n", "a division by 0"),
    ("const X = 1 << -1\nfn f() -> u32 return u32(X)\n", "a shift by more than there is"),
    ("const X = 1 >> -1\nfn f() -> u32 return u32(X)\n", "a shift by more than there is"),
    ("const X = 1 << (1 << 80)\nfn f() -> u32 return u32(X)\n", "a shift by more than there is"),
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

    if args.shiton and args.libsk:
        with tempfile.TemporaryDirectory() as td:
            for idx, (code, expect) in enumerate(COMPTIME_TRAPS):
                src = Path(td) / f"bad_{idx}.sk"
                src.write_text(code, encoding="utf-8")
                res = run.run_cmd([args.shiton, "check", args.libsk, str(src)])
                said = res.stderr.decode(errors="replace")
                if res.returncode == 0 or expect not in said:
                    wrong.append(
                        f"[comptime bad_{idx}] exited {res.returncode}, "
                        f"expected {expect!r} in {said!r}"
                    )

    if wrong:
        raise SystemExit("\n\n".join(wrong))


if __name__ == "__main__":
    main()
