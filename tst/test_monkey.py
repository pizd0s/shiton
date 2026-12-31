#!/usr/bin/env python3
"""The compiler with the monkey in it (--flag monkey, lib/sk/monkey.sk): with
SK_MONKEY=N the N-th call of the system that it makes fails, and it is run once
for each call there is, of each thing it does.

A call that fails is no reason to make what is not right, or to fall: the
compiler says what failed and ends with 1, or it could do without the call and
makes the same bytes it makes with no monkey.
"""
import io
import os
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path

import run

SAID = b"sk: the monkey fails call "
FELL = (b"panic:", b"goroutine ", b"Traceback", b"unreachable", b"fatal error")

PROGRAM = """struct Point:
    x: i32
    y: i32


fn sum(of: []Point) -> i32:
    total = i32(0)

    for p in of:
        total += p.x + p.y

    return total


@entry
fn main(args: []Str) -> i32:
    points = Vec<Point>()

    for i in range(args.size() + 3):
        points.pushBack(Point(i32(i), i32(1)))

    if sum(points.all()) != 6:
        return i32(1)

    return i32(0)
"""

# The same, as nobody writes it: fmt has it to write.
UNFORMATTED = PROGRAM.replace("    total = i32(0)\n", "    total=i32(0)\n")

PART = """fn twice(x: i32) -> i32 return x + x
"""

# What bind reads: a struct, a function and a macro, in a tar.
HEADER = b"""struct Pair { int a, b; };
int sum(struct Pair*);
#define LIMIT 10
"""


def monkeyed(args, argv, n, cwd):
    # What it makes for a while is made in cwd: what a failed call leaves there goes with cwd.
    env = dict(os.environ, TMPDIR=str(cwd), SHITON_CLANG=args.clang)

    if n:
        env["SK_MONKEY"] = str(n)
    else:
        env.pop("SK_MONKEY", None)

    return run.run_cmd([args.shiton_monkey, *argv], cwd=cwd, env=env)


def swept(args, name, argv, made, *, ends=(0, 1), before=None):
    """Runs the compiler on argv with no monkey, and then once for each call it
    makes, that call failing. `made` are the files it is to make; `before`
    puts what it reads back as it was."""
    with tempfile.TemporaryDirectory() as td:
        cwd = Path(td)
        before(cwd)

        first = monkeyed(args, argv, 0, cwd)
        assert first.returncode == ends[0], f"{name}: {first.returncode} with no monkey: {first.stderr.decode()}"
        right = [(cwd / f).read_bytes() for f in made]
        calls = 0

        for n in range(1, 2000):
            for f in made:
                (cwd / f).unlink(missing_ok=True)

            before(cwd)

            ran = monkeyed(args, argv, n, cwd)
            err = ran.stderr

            if SAID not in err:
                break

            calls = n
            said = [line for line in err.splitlines() if not line.startswith(SAID)]

            assert ran.returncode in ends, f"{name}: call {n}: ends with {ran.returncode}: {err.decode()}"
            assert not any(word in err for word in FELL), f"{name}: call {n}: fell: {err.decode()}"

            if ran.returncode == ends[0]:
                for f, was in zip(made, right):
                    got = (cwd / f).read_bytes() if (cwd / f).exists() else None
                    assert got == was, f"{name}: call {n}: ends well, and {f} is not what it is with no monkey"
            else:
                assert said, f"{name}: call {n}: ends with {ran.returncode} and says nothing of it"
        else:
            raise AssertionError(f"{name}: no end to its calls")

        assert calls >= 3, f"{name}: {calls} calls only"

        return calls


def sources(cwd):
    (cwd / "program.sk").write_text(PROGRAM)
    (cwd / "part.sk").write_text(PART)
    (cwd / "written.sk").write_text(UNFORMATTED)
    (cwd / "sys").mkdir(exist_ok=True)

    with tarfile.open(cwd / "headers.tar", "w", format=tarfile.USTAR_FORMAT) as tar:
        said = tarfile.TarInfo("include/names.h")
        said.size = len(HEADER)
        tar.addfile(said, io.BytesIO(HEADER))


def main():
    args = run.parse_args()
    failed = []
    total = 0

    cases = [
        ("cc wasm", ["cc", "-o", "program.wasm", args.libsk, "program.sk"], ["program.wasm"], (0, 1)),
        ("cc go", ["cc", "-o", "program.go", args.libsk, "program.sk"], ["program.go"], (0, 1)),
        ("cc python", ["cc", "-o", "program.py", args.libsk, "program.sk"], ["program.py"], (0, 1)),
        (
            "cc counted",
            ["cc", "--flag", "coverage", "-o", "program.wasm", args.libsk, "program.sk"],
            ["program.wasm", "program.wasm.cover"],
            (0, 1),
        ),
        ("check", ["check", args.libsk, "program.sk"], [], (0, 1)),
        ("ar", ["ar", "-o", "parts.a", "part.sk", "program.sk"], ["parts.a"], (0, 1)),
        ("fmt", ["fmt", "written.sk"], ["written.sk"], (0, 1)),
        (
            "bind",
            ["bind", args.clang, "names.json", "sys", "--of", "headers.tar", "names.h"],
            ["names.json"],
            (0, 1),
        ),
        # What it says of how it is called goes where what failed is said.
        ("usage", [], [], (2,)),
    ]

    # Through LLVM, where there is a wasm-ld to link with (build.py makes nothing that way where there is none).
    beside = Path(args.clang).parent / "wasm-ld"

    if shutil.which("wasm-ld") or beside.is_file():
        cases.append(
            ("cc llvm", ["cc", "--llvm", "-o", "linked.wasm", args.libsk, "program.sk"], ["linked.wasm"], (0, 1)),
        )

    for name, argv, made, ends in cases:
        try:
            total += swept(args, name, argv, made, ends=ends, before=sources)
        except AssertionError as exc:
            failed.append(str(exc))

    if failed:
        raise SystemExit("\n\n".join(failed))

    print(f"{len(cases)} things the compiler does, {total} calls failed: OK")


if __name__ == "__main__":
    main()
