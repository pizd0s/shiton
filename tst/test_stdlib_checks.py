#!/usr/bin/env python3
"""Group E checks: part()/rest() OOB traps consistently across Wasm, Go, and
Python (Bug #36a/b) and Ring.last constness (Bug #36c).
"""
import sys
import tempfile
from pathlib import Path

import run


def check_traps_all_targets(args, name: str, body: str):
    code = f"""@entry
fn main(args: []Str) -> i32:
    _ = args

{body}

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        src = td_path / f"{name}.sk"
        src.write_text(code)
        fmt = run.run_cmd([args.shiton, "fmt", str(src)])
        assert fmt.returncode == 0, f"fmt {name} failed: {fmt.stderr.decode()}"

        wasm_out = td_path / f"{name}.wasm"
        py_out = td_path / f"{name}.py"
        go_src = td_path / f"{name}.go"
        go_bin = td_path / f"{name}_go"

        for out in (wasm_out, py_out, go_src):
            cc = run.run_cmd([args.shiton, "cc", "-o", str(out), args.libsk, str(src)])
            assert cc.returncode == 0, f"cc {out.name} failed: {cc.stderr.decode()}"

        run.build_go(args.go_tool, go_src, go_bin, td_path / "gowork")

        for label, cmd in (
            ("wasm", [args.skrun, str(wasm_out)]),
            ("go", [str(go_bin)]),
            ("python", [sys.executable, "-B", str(py_out)]),
        ):
            ran = run.run_cmd(cmd)
            assert ran.returncode != 0, f"Bug #36 ({name}): OOB did not trap on {label}!"


def test_span_rest_oob_traps(args):
    check_traps_all_targets(
        args,
        "rest_oob",
        '    s = "abc".all()\n    _ = s.rest(usize(10))',
    )


def test_span_part_oob_traps(args):
    check_traps_all_targets(
        args,
        "part_oob",
        '    s = "abc".all()\n    _ = s.part(usize(2), usize(5))',
    )


def test_vec_part_oob_traps(args):
    check_traps_all_targets(
        args,
        "vec_part_oob",
        '    v = Vec<u32>()\n    v.pushBack(u32(1))\n    v.pushBack(u32(2))\n    v.pushBack(u32(3))\n    _ = v.part(usize(2), usize(5))',
    )


def test_ring_last_const_cannot_mutate(args):
    """Bug #36c: Ring.last on const *Ring<T> must return ?*T, not ?*mut T."""
    code = """fn bad(r: *Ring<u32>):
    if p = r.last():
        *p = u32(5)


@entry
fn main(args: []Str) -> i32:
    _ = args
    r = Ring<u32>(usize(4))

    bad(&r)

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "ring_const.sk"
        src.write_text(code)
        res = run.run_cmd([args.shiton, "check", args.libsk, str(src)])
        assert res.returncode != 0, (
            "Bug #36c: Ring.last on const *Ring<T> allowed mutating element!"
        )


def main():
    args = run.parse_args()
    failed = []
    for fn in (
        test_span_rest_oob_traps,
        test_span_part_oob_traps,
        test_vec_part_oob_traps,
        test_ring_last_const_cannot_mutate,
    ):
        try:
            fn(args)
        except Exception as exc:
            failed.append(f"{fn.__name__}: {exc}")
    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    main()
