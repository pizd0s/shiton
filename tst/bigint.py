#!/usr/bin/env python3
"""Driver for tst/bigint.sk: verifies arbitrary-precision Int arithmetic,
Knuth Algorithm D division, two's-complement bitwise ops, shifts, formatting,
parsing, Map/HashMap/Set/HashSet keys, and trap hooks across Wasm, Wasm-chaos,
LLVM, Go, and Python.
"""
import run

TRAPS = (
    ("neg-to-u64", "sk: a number does not fit"),
    ("big-to-u64", "sk: a number does not fit"),
    ("big-to-i64-hi", "sk: a number does not fit"),
    ("big-to-i64-lo", "sk: a number does not fit"),
    ("big-to-u8", "sk: a number does not fit"),
    ("div-zero", "sk: a division by 0"),
    ("rem-zero", "sk: a division by 0"),
    ("shl-neg", "sk: a shift by more than there is"),
    ("shr-neg", "sk: a shift by more than there is"),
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

    for trap, expect in TRAPS:
        for label, cmd in run.target_commands(args, [trap]):
            if label == "wasm-chaos" and trap != "div-zero":
                continue
            res = run.run_cmd(cmd)
            said = res.stderr.decode(errors="replace")
            if res.returncode == 0 or expect not in said:
                wrong.append(
                    f"[{label}] {trap}: exited {res.returncode}, stderr={said!r}"
                )

    if wrong:
        raise SystemExit("\n\n".join(wrong))


if __name__ == "__main__":
    main()
