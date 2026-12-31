#!/usr/bin/env python3
"""Driver for tst/math_overloads.sk: verifies operator desugaring (+ - * / %
& | ^ << >> - ~ and op=) on Int, user structs, custom indexGet/indexPut,
and single evaluation of side-effecting places across Wasm, Wasm-chaos, LLVM,
Go, and Python.
"""
import run

TRAPS = (
    ("shift-big", "sk: a shift by more than there is", False),
    ("shift-64", "sk: a shift by more than there is", True),
    ("shift-huge", "sk: a shift by more than there is", True),
    ("shift-neg", "sk: a shift by more than there is", True),
    ("narrow-arg-overflow", "sk: a number does not fit", True),
    ("narrow-add-overflow", "sk: a number does not fit", False),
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

    if wrong:
        raise SystemExit("\n\n".join(wrong))


if __name__ == "__main__":
    main()
