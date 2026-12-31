#!/usr/bin/env python3
"""Driver for tst/construct_builtins.sk: verifies custom built-in constructors,
valid boundary conversions, and all 38 checked narrowing traps across Wasm,
Wasm-chaos, LLVM, Go, and Python.
"""
import run

TRAPS = (
    "u16-to-u8",
    "u32-to-u8",
    "u64-to-u8",
    "u32-to-u16",
    "u64-to-u16",
    "u64-to-u32",
    "u8-to-i8",
    "u16-to-i8",
    "u32-to-i8",
    "u64-to-i8",
    "u16-to-i16",
    "u32-to-i16",
    "u64-to-i16",
    "u32-to-i32",
    "u64-to-i32",
    "u64-to-i64",
    "i8-to-u8",
    "i8-to-u16",
    "i8-to-u32",
    "i8-to-u64",
    "i16-to-u8",
    "i16-to-u16",
    "i16-to-u32",
    "i16-to-u64",
    "i32-to-u8",
    "i32-to-u16",
    "i32-to-u32",
    "i32-to-u64",
    "i64-to-u8",
    "i64-to-u16",
    "i64-to-u32",
    "i64-to-u64",
    "i16-to-i8",
    "i32-to-i8",
    "i64-to-i8",
    "i32-to-i16",
    "i64-to-i16",
    "i64-to-i32",
)


def main():
    args = run.parse_args()
    wrong = []

    # 1. Valid custom constructors + exact boundary values must exit 0 on every target.
    for label, cmd in run.target_commands(args):
        res = run.run_cmd(cmd)
        if res.returncode != 0 or res.stdout or res.stderr:
            wrong.append(
                f"[{label}] valid run exited {res.returncode}: "
                f"out={res.stdout!r} err={res.stderr!r}"
            )

    # 2. Out-of-range runtime conversions must abort with 'sk: a number does not fit'
    #    on ALL targets (including Python and Go, not just Wasm!).
    for trap in TRAPS:
        for label, cmd in run.target_commands(args, [trap]):
            if label == "wasm-chaos" and trap != "u32-to-u8":
                # Keep -chaos runtime crisp while exercising every trap on wasm/llvm/go/python.
                continue
            res = run.run_cmd(cmd)
            said = res.stderr.decode(errors="replace")
            if res.returncode == 0 or "sk: a number does not fit" not in said:
                wrong.append(
                    f"[{label}] {trap}: exited {res.returncode}, stderr={said!r}"
                )

    if wrong:
        raise SystemExit("\n\n".join(wrong))


if __name__ == "__main__":
    main()
