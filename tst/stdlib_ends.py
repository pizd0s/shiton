#!/usr/bin/env python3
"""The driver of stdlib_ends.sk: each way a program is over that is no return of its main.

A case is a name the program takes, the words it is to say before it is over,
and the targets it is over that way on: where a target has a vector, a number or
a memory of its own, its end is its own too, or there is none.
"""
import sys

import run

ALL = ("wasm", "wasm-chaos", "go", "python")
BOUND = ("wasm", "wasm-chaos", "go")
WASM = ("wasm", "wasm-chaos")
NATIVE = ("go", "python")

# name, the words, and where.
CASES = [
    ("fatal", "the end", ALL),
    ("fatal-number", "the end at 7", ALL),
    ("fatal-minus", "the end at -7", ALL),
    ("range-step", "sk: range step is 0", ALL),
    ("cut-none", "sk: 1 of 0", BOUND),
    ("cut-more", "sk: 3 of 2", BOUND),
    ("commit-none", "sk: 1 of 0", BOUND),
    ("commit-more", "sk: 100001 of ", BOUND),
    ("part", "sk: 7 of 3", BOUND),
    ("part-mut", "sk: 7 of 4", BOUND),
    ("part-array", "sk: 7 of 4", BOUND),
    ("rest", "sk: 4 of 3", BOUND),
    ("rest-mut", "sk: 5 of 4", BOUND),
    ("times", "sk: a number does not fit", BOUND),
    ("times-signed", "sk: a number does not fit", BOUND),
    ("result", "result has no error", ALL),
    ("error", "error has no why", ALL),
    ("fmt", "sk: fmtStr failed on Buffer", ALL),
    ("json-key", "parse: missing JSON object key", ALL),
    ("json-array", "parse: unbalanced JSON array", ALL),
    ("json-object", "parse: unbalanced JSON object", ALL),
    ("or-fatal", "nothing where something is sure to be", ALL),
    ("fam-other", "fam: empty", NATIVE),
    ("fam-other-read", "fam: empty", NATIVE),
    ("copy-more", "sk: 4 of 2", BOUND),
    ("memory-resize", "sk: out of memory", WASM),
]


def main():
    args = run.parse_args()
    wrong = []

    for name, words, where in CASES:
        for label, cmd in run.target_commands(args, [name]):
            if label not in where:
                continue

            res = run.run_cmd(cmd)
            said = res.stderr.decode(errors="replace")

            if res.returncode == 0 or words not in said:
                wrong.append(f"[{label}] {name}: is over with {res.returncode}, and is to say {words!r}:\n{said}")

    for label, cmd in run.target_commands(args):
        res = run.run_cmd(cmd)

        if res.returncode != 1 or b"stdlib_ends NAME" not in res.stderr:
            wrong.append(f"[{label}] with no name: is over with {res.returncode}")

    if wrong:
        raise SystemExit("\n\n".join(wrong))


if __name__ == "__main__":
    main()
