#!/usr/bin/env python3
"""`shiton cc --llvm` as it is called: the text it makes with no clang and with
one, where it looks for wasm-ld, and what it says when clang or wasm-ld is not
there or does not take what it is given.

All of it needs a wasm-ld, on PATH or beside clang; where there is none
nothing is tried, as build.py makes nothing through LLVM there.
"""
import os
import shutil
import tempfile
from pathlib import Path

import run

PROGRAM = """@entry
fn main(args: []Str) -> i32 return i32(args.size()) - 1
"""


def the_wasm_ld(clang):
    beside = Path(clang).parent / "wasm-ld"

    return shutil.which("wasm-ld") or (str(beside) if beside.is_file() else None)


def script(path, text):
    path.write_text("#!/bin/sh\n" + text)
    path.chmod(0o755)

    return str(path)


def made(args, td, out, *, llvm=True, **env):
    """cc of the program to out, with what of the environment is given (None takes a name away)."""
    full = dict(os.environ)

    for name, value in {"SHITON_CLANG": None, "SHITON_WASM_LD": None, **env}.items():
        if value is None:
            full.pop(name, None)
        else:
            full[name] = value

    return run.run_cmd(
        [args.shiton, "cc", *(["--llvm"] if llvm else []), "-o", str(td / out), args.libsk, str(td / "program.sk")],
        env=full,
    )


def test_texts(args, td, clang, wasm_ld):
    """A .ll is the text: as the compiler writes it, with no clang asked, and as clang and the compiler leave it."""
    res = made(args, td, "raw.ll", llvm=False, SHITON_CLANG="/there/is/no/clang")
    assert res.returncode == 0, res.stderr.decode()

    res = made(args, td, "ready.ll", SHITON_CLANG=clang, SHITON_WASM_LD=wasm_ld)
    assert res.returncode == 0, res.stderr.decode()

    raw = (td / "raw.ll").read_text()
    ready = (td / "ready.ll").read_text()
    assert "define " in raw and "define " in ready and raw != ready
    assert raw.count("\ndefine ") > ready.count("\ndefine "), "clang took no function away"

    res = made(args, td, "program.go", SHITON_CLANG=clang, SHITON_WASM_LD=wasm_ld)
    assert res.returncode == 1 and b"--llvm makes a .wasm or .ll" in res.stderr, res.stderr.decode()


def test_tools(args, td, clang, wasm_ld):
    """Where the tools are looked for: clang is `clang` or what SHITON_CLANG says; wasm-ld is what SHITON_WASM_LD
    says, or the one beside a clang that is said with its directory, or `wasm-ld`."""
    tools = td / "tools"
    tools.mkdir()
    wrapped = script(tools / "clang", f'exec "{clang}" "$@"\n')
    path = os.pathsep.join([str(Path(wasm_ld).parent), os.environ.get("PATH", "")])

    # No wasm-ld is beside this clang: the one of PATH links.
    res = made(args, td, "by_path.wasm", SHITON_CLANG=wrapped, PATH=path)
    assert res.returncode == 0, res.stderr.decode()

    # One is beside it now, and it is the one that links.
    script(tools / "wasm-ld", f'touch "{td}/linked"\nexec "{wasm_ld}" "$@"\n')
    res = made(args, td, "by_clang.wasm", SHITON_CLANG=wrapped, PATH=path)
    assert res.returncode == 0, res.stderr.decode()
    assert (td / "linked").exists(), "the wasm-ld beside clang did not link"
    assert (td / "by_path.wasm").read_bytes() == (td / "by_clang.wasm").read_bytes()

    for extra in ([], ["-chaos"]):
        ran = run.run_cmd([args.skrun, *extra, str(td / "by_clang.wasm")])
        assert ran.returncode == 0, f"{extra}: {ran.returncode}: {ran.stderr.decode()}"


def test_failing(args, td, clang, wasm_ld):
    """A tool that is not there, and one that ends badly: what it said is said, of the step it was."""
    quiet = shutil.which("false")
    loud = script(td / "loud", 'echo "no such luck"\nexit 1\n')
    told = script(td / "told", 'echo "nor this" >&2\nexit 1\n')

    for name, env, want in (
        ("no clang", {"SHITON_CLANG": "/there/is/no/clang"}, b"/there/is/no/clang: failed to execute clang (phase 1)"),
        ("clang says nothing", {"SHITON_CLANG": quiet}, b"clang (phase 1): \n"),
        ("clang says it to who reads", {"SHITON_CLANG": loud}, b"clang (phase 1): no such luck\n"),
        ("clang says it as an error", {"SHITON_CLANG": told}, b"clang (phase 1): nor this\n"),
        ("no wasm-ld", {"SHITON_CLANG": clang, "SHITON_WASM_LD": loud}, b"wasm-ld: no such luck\n"),
    ):
        res = made(args, td, "failed.wasm", **env)
        assert res.returncode == 1 and want in res.stderr, f"{name}: {res.returncode}: {res.stderr.decode()}"
        assert not (td / "failed.wasm").exists(), f"{name}: a wasm is made all the same"


def main():
    args = run.parse_args()
    clang = args.clang or shutil.which("clang")
    wasm_ld = the_wasm_ld(clang) if clang else None

    if not wasm_ld:
        print("no wasm-ld: nothing of --llvm is tried")

        return

    failed = []

    for fn in (test_texts, test_tools, test_failing):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "program.sk").write_text(PROGRAM)

            try:
                fn(args, td, clang, wasm_ld)
            except Exception as exc:
                failed.append(f"{fn.__name__}: {exc}")

    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    main()
