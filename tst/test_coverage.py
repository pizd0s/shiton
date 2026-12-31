#!/usr/bin/env python3
"""Coverage: what `shiton cc --flag coverage` makes says which of its statements
a run came to, and dev/cover.py reads it right.

One program is made as Go, as Python and as wasm. Each is run so as to end by
its return, by another return, by fatal and by an index that is nowhere; the
runs of each are then read with its map, and every statement must be said to be
what it is: covered, missed, or dead when nothing leads to it.
"""
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import run

COVER = Path(__file__).resolve().parent.parent / "dev" / "cover.py"

PROGRAM = """fn twice(x: u32) -> u32 return x * 2


fn pick(x: u32) -> u32:
    if x > 30:
        return u32(1)

    return u32(2)


fn never() -> u32 return u32(7)
fn nowhere(all: []u32, n: u32) -> u32 return all[n]


@entry
fn main(args: []Str) -> i32:
    n = u32(args.size())

    if n > 5:
        return i32(9)

    if n > 4:
        return i32(nowhere([n, n], n))

    if n > 3:
        fatal("many")

    if n > 2:
        return i32(pick(n * 10))

    return i32(twice(n)) - 2
"""

# The line of each statement, by what is written on it, and whether a run comes
# to it after: no arguments; then two; then three, which is fatal; then four,
# which is an index nowhere.
STEPS = (
    ("return x * 2", (True, True, True, True)),
    ("if x > 30:", (False, True, True, True)),
    ("return u32(1)", (False, False, False, False)),
    ("return u32(2)", (False, True, True, True)),
    ("return all[n]", (False, False, False, True)),
    ("n = u32(args.size())", (True, True, True, True)),
    ("if n > 5:", (True, True, True, True)),
    ("return i32(9)", (False, False, False, False)),
    ("if n > 4:", (True, True, True, True)),
    ("return i32(nowhere([n, n], n))", (False, False, False, True)),
    ("if n > 3:", (True, True, True, True)),
    ('fatal("many")', (False, False, True, True)),
    ("if n > 2:", (True, True, True, True)),
    ("return i32(pick(n * 10))", (False, True, True, True)),
    ("return i32(twice(n)) - 2", (True, True, True, True)),
)
RUNS = ((), ("a", "b"), ("a", "b", "c"), ("a", "b", "c", "d"))
ENDS = (0, 2, None, None)


def said(where, name):
    """What dev/cover.py says of the program's own file, by line: its report's coverage.json."""
    out = where / ("report_" + name)
    got = run.run_cmd([sys.executable, "-B", COVER, "--source", where, "--binary", "src", "--archive", "libsk.a=lib", "-o", out, where / ("prog." + name + ".cover"), where / ("hits_" + name)])
    assert got.returncode == 0, f"{name}: cover.py: {got.stdout.decode()}{got.stderr.decode()}"
    report = json.loads((out / "coverage.json").read_text())
    assert list(report["files"]) == ["src/prog.sk"], f"{name}: files said: {list(report['files'])}"

    return report, {one["line"]: one for one in report["files"]["src/prog.sk"]}


def check(where, name, cmd, lines):
    """Run the program each way and see that the report follows."""
    hits = where / ("hits_" + name)
    hits.mkdir()
    env = dict(os.environ, SK_COVERAGE=str(hits))
    quiet = {key: value for key, value in os.environ.items() if key != "SK_COVERAGE"}
    cover = where / ("prog." + name + ".cover")
    head = cover.read_text().split("\n")[:3]
    assert head[0] == "shiton coverage 1" and head[1].startswith("name prog-") and head[2].startswith("count "), f"{name}: the map begins {head}"
    of = hits / (head[1][len("name "):] + ".hits")
    size = (int(head[2][len("count "):]) + 7) // 8

    # Nobody asks: nothing is written.
    got = run.run_cmd(cmd, env=quiet)
    assert got.returncode == 0 and not list(hits.iterdir()), f"{name}: without SK_COVERAGE: {got.returncode}, {list(hits.iterdir())}"

    for at, (args, end) in enumerate(zip(RUNS, ENDS)):
        got = run.run_cmd([*cmd, *args], env=env)
        assert got.returncode == end if end is not None else got.returncode != 0, f"{name}: run {at} ended with {got.returncode}: {got.stderr.decode()}"
        assert of.stat().st_size == size * (at + 1), f"{name}: after run {at} the hits are {of.stat().st_size} bytes, not {at + 1} of {size}"
        report, by_line = said(where, name)

        for text, came in STEPS:
            one = by_line[lines[text]]
            want = "covered" if came[at] else "missed"
            assert one["state"] == want and one["built"], f"{name}: after run {at}, {text!r} is {one['state']}, not {want}"

        dead = by_line[lines["return u32(7)"]]
        assert dead["state"] == "dead" and not dead["built"] and dead["fn"] == "never", f"{name}: never is {dead}"
        assert len(by_line) == len(STEPS) + 1, f"{name}: {len(by_line)} statements, not {len(STEPS) + 1}"
        assert report["programs"][0]["runs"] == at + 1, f"{name}: {report['programs'][0]['runs']} runs said after {at + 1}"

    # Runs at once do not write into each other.
    with ThreadPoolExecutor(8) as pool:
        ends = list(pool.map(lambda _: run.run_cmd(cmd, env=env).returncode, range(16)))

    assert ends == [0] * 16 and of.stat().st_size == size * (len(RUNS) + 16), f"{name}: 16 at once: {ends}, {of.stat().st_size} bytes"
    said(where, name)


def main():
    args = run.parse_args()
    failed = []

    with tempfile.TemporaryDirectory() as td:
        where = Path(td)
        src = where / "src" / "prog.sk"
        src.parent.mkdir()
        src.write_text(PROGRAM)
        got = run.run_cmd([args.shiton, "fmt", src])
        assert got.returncode == 0 and src.read_text() == PROGRAM, f"the program is not as fmt has it: {got.stderr.decode()}"
        text = PROGRAM.split("\n")
        lines = {text_: 1 + next(at for at, line in enumerate(text) if line.strip() == text_ or line.endswith(" " + text_)) for text_ in [*(text_ for text_, _ in STEPS), "return u32(7)"]}

        for name in ("go", "py", "wasm"):
            out = where / ("prog." + name)
            got = run.run_cmd([args.shiton, "cc", "--flag", "coverage", "-o", out, args.libsk, src])
            assert got.returncode == 0, f"cc --flag coverage -o prog.{name}: {got.stderr.decode()}"

            # Without the flag there is no map, and nothing of the counting in what is made.
            plain = where / ("plain." + name)
            got = run.run_cmd([args.shiton, "cc", "-o", plain, args.libsk, src])
            assert got.returncode == 0 and not Path(str(plain) + ".cover").exists(), f"cc -o plain.{name}: {got.stderr.decode()}"
            assert b"COVER_HITS" not in plain.read_bytes(), f"plain.{name} counts"

        cmds = {
            "go": [run.build_go(args.go_tool, where / "prog.go", where / "prog_go", where)],
            "py": [sys.executable, "-B", where / "prog.py"],
            "wasm": [args.skrun, where / "prog.wasm"],
        }

        for name, cmd in cmds.items():
            try:
                check(where, name, cmd, lines)
            except AssertionError as exc:
                failed.append(str(exc))

        # With no library to keep the count, the flag is an error and not a count of nothing.
        got = run.run_cmd([args.shiton, "cc", "--flag", "coverage", "-o", where / "alone.go", src])
        assert got.returncode != 0 and b"coverage" in got.stderr and not (where / "alone.go.cover").exists(), f"cc --flag coverage with no library: {got.returncode}, {got.stderr.decode()}"

    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    try:
        main()
    except AssertionError as exc:
        raise SystemExit(str(exc))
