#!/usr/bin/env python3
"""Backend-specific checks: Python copy OOB trap (Bug #20c), rt.py _buf_pending_
cleanup (Bug #25d), and Go/Python procRun signal exit code 128+sig (Bug #26e).
"""
import sys
import tempfile
from pathlib import Path

import run


def test_copy_oob_traps_all_targets(args):
    """Bug #20c: copy(dst, src) with len(src) > len(dst) must trap on Wasm, Go, and Python."""
    code = """@entry
fn main(args: []Str) -> i32:
    _ = args

    dst = [2]u8()
    src = [u8(1), u8(2), u8(3), u8(4)]

    dst.all().copy(src.all())

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        src = td_path / "copy_oob.sk"
        src.write_text(code)
        run.run_cmd([args.shiton, "fmt", str(src)])

        wasm_out = td_path / "copy_oob.wasm"
        py_out = td_path / "copy_oob.py"
        go_src = td_path / "copy_oob.go"
        go_bin = td_path / "copy_oob_go"

        for out in (wasm_out, py_out, go_src):
            res = run.run_cmd([args.shiton, "cc", "-o", str(out), args.libsk, str(src)])
            assert res.returncode == 0, f"compile {out.name} failed: {res.stderr.decode()}"

        run.build_go(args.go_tool, go_src, go_bin, td_path / "gowork")

        for label, cmd in (
            ("wasm", [args.skrun, str(wasm_out)]),
            ("go", [str(go_bin)]),
            ("python", [sys.executable, "-B", str(py_out)]),
        ):
            ran = run.run_cmd(cmd)
            assert ran.returncode != 0, f"Bug #20c: copy OOB did not trap on {label}!"


def test_buf_pending_no_leak(args):
    """Bug #25d: rt.py _buf_pending_ must not accumulate buffers after readAll/EOF."""
    code = """// sk:build python


@entry
fn main(args: []Str) -> i32:
    _ = args

    for _ in range(u32(50)):
        r   = BytesReader("hello world".all())
        got = readAll(Reader(&r)) else:
            return i32(1)

        if got.all() != "hello world":
            return i32(2)

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        src = td_path / "buf_leak.sk"
        py_out = td_path / "buf_leak.py"
        src.write_text(code)
        run.run_cmd([args.shiton, "fmt", str(src)])
        res = run.run_cmd([args.shiton, "cc", "-o", str(py_out), args.libsk, str(src)])
        assert res.returncode == 0, f"compile failed: {res.stderr.decode()}"

        # Run generated module and inspect _buf_pending_ size after main() completes.
        probe = td_path / "probe.py"
        probe.write_text(
            "import importlib.util, sys\n"
            f"spec = importlib.util.spec_from_file_location('mod', {str(py_out)!r})\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            "rc = mod.main([b'buf_leak'])\n"
            "assert rc == 0, f'main rc={rc}'\n"
            "pending = getattr(mod, '_buf_pending_', {})\n"
            "assert len(pending) == 0, f'Bug #25d: _buf_pending_ leaked {len(pending)} entries!'\n"
        )
        ran = run.run_cmd([sys.executable, "-B", str(probe)])
        assert ran.returncode == 0, (
            f"Bug #25d failed:\n{ran.stdout.decode()}\n{ran.stderr.decode()}"
        )


def test_proc_run_signal_exit_code(args):
    """Bug #26e: procRun on signal-killed child must return 128 + sig (e.g. 137 for SIGKILL) on Go & Python."""
    code = """// sk:build go or python


@entry
fn main(args: []Str) -> i32:
    _ = args

    argv = ["/bin/sh", "-c", "kill -9 $$"]
    res  = runProcess(argv.all(), "".all()) else:
        return i32(1)

    if res.status != 137:
        return res.status

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        src = td_path / "sig.sk"
        src.write_text(code)
        run.run_cmd([args.shiton, "fmt", str(src)])

        py_out = td_path / "sig.py"
        go_src = td_path / "sig.go"
        go_bin = td_path / "sig_go"

        for out in (py_out, go_src):
            res = run.run_cmd([args.shiton, "cc", "-o", str(out), args.libsk, str(src)])
            assert res.returncode == 0, f"compile {out.name} failed: {res.stderr.decode()}"

        run.build_go(args.go_tool, go_src, go_bin, td_path / "gowork")

        for label, cmd in (
            ("go", [str(go_bin)]),
            ("python", [sys.executable, "-B", str(py_out)]),
        ):
            ran = run.run_cmd(cmd)
            assert ran.returncode == 0, (
                f"Bug #26e: procRun signal code wrong on {label} (got exit {ran.returncode}): "
                f"{ran.stderr.decode()}"
            )


def test_intrinsic_that_makes_is_a_construct(args):
    """What the compiler makes for a construct is given what is made apart from
    the rest: a construct is one of those, and one of those is a construct."""
    main = "\n\n\n@entry\nfn main(args: []Str) -> i32 return i32(args.size()) - 1\n"
    cases = (
        (
            '@intrinsic("str.fromBytes")\nfn made(s: *mut Str, bytes: []u8)',
            'text.sk:2:4: @intrinsic("str.fromBytes") does not match made(s: *mut Str, bytes: []u8)\n',
        ),
        (
            '@intrinsic("vec.pushBack")\nfn construct(v: *mut Vec<T>, x: T)',
            'text.sk:2:4: @intrinsic("vec.pushBack") does not match construct(v: *mut Vec<T>, x: T)\n',
        ),
    )

    with tempfile.TemporaryDirectory() as td:
        for text, want in cases:
            Path(td, "text.sk").write_text(text + main)

            for out in ("text.py", "text.go"):
                res = run.run_cmd([args.shiton, "cc", "-o", out, args.libsk, "text.sk"], cwd=td)
                said = (res.stdout + res.stderr).decode()

                assert (res.returncode, said) == (1, want), f"{out}: {res.returncode}, {said}"


def test_strlen_in_python(args):
    """C's strlen, which no host has for Python, counts to the 0 from where it
    is given: the first of an array, and one further in."""
    code = """const WORD = [u8('a'), u8('b'), u8('c'), u8(0), u8('d')]


@entry
fn main(args: []Str) -> i32:
    n = u32(args.size())

    unsafe:
        if c.strlen(&WORD[0]) != n + 2 or c.strlen(&WORD[n + 1]) != 1:
            return i32(1)

        if c.strlen(&WORD[3]) != 0:
            return i32(2)

    return i32(0)
"""
    names = """{
"functions": {
"strlen": {"params": [["text", ["*", "char"]]], "result": "u32", "module": "env"}
}
}
"""
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        src = td_path / "counted.sk"
        src.write_text(code)
        (td_path / "strlen.json").write_text(names)
        run.run_cmd([args.shiton, "fmt", str(src)])

        py_out = td_path / "counted.py"
        res = run.run_cmd([
            args.shiton, "cc", "-o", str(py_out), "--flag", "wasi", "--c", args.wasi,
            "--c", str(td_path / "strlen.json"), args.libsk, str(src),
        ])
        assert res.returncode == 0, f"compile counted.py failed: {res.stderr.decode()}"

        ran = run.run_cmd([sys.executable, "-B", str(py_out)])
        assert ran.returncode == 0, f"strlen in Python: {ran.returncode} {ran.stderr.decode()}"


def test_c_struct_parts_in_python(args):
    """A struct of C's that Python has, said with what Python has none of: some
    bits are refused, and an array of as many as only its owner knows is where
    its first is."""
    names = Path(args.wasi).read_text()
    plain = '"wasi_iovec": {"size": 8, "align": 4, "fields": [["buf", ["*mut", "u8"], 0], ["buf_len", "u32", 4]]},'
    assert plain in names, "wasi.json says wasi_iovec in another way"
    names = names.replace(
        plain,
        '"wasi_iovec": {"size": 12, "align": 4, "fields": [["buf", ["*mut", "u8"], 0], ["buf_len", "u32", 4], '
        '["low", "u32", 64, 4], ["rest", ["[]", null, "char"], 12]]},',
    )
    cases = (
        (
            "bits",
            "@entry\nfn main(args: []Str) -> i32:\n    _ = args\n\n    v = c.wasi_iovec()\n\n    return i32(v.low)\n",
            "the Python has no low, which is some bits",
        ),
        (
            "items",
            "@entry\nfn main(args: []Str) -> i32:\n    _ = args\n\n    v = c.wasi_iovec()\n\n"
            "    unsafe:\n        s = Span<u8>(v.rest, usize(0))\n\n        return i32(s.size())\n",
            None,
        ),
    )
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        (td_path / "names.json").write_text(names)

        for name, code, want in cases:
            src = td_path / f"{name}.sk"
            src.write_text(code)
            run.run_cmd([args.shiton, "fmt", str(src)])

            res = run.run_cmd([
                args.shiton, "cc", "-o", str(td_path / f"{name}.py"), "--flag", "wasi",
                "--c", str(td_path / "names.json"), args.libsk, str(src),
            ])
            said = res.stderr.decode()

            if want is None:
                assert res.returncode == 0, f"{name}: {said}"
            else:
                assert res.returncode != 0 and want in said, f"{name}: {res.returncode} {said}"


def main():
    args = run.parse_args()
    failed = []

    for name in ("shiton", "libsk", "wasi"):
        setattr(args, name, str(Path(getattr(args, name)).resolve()))

    for fn in (
        test_copy_oob_traps_all_targets,
        test_buf_pending_no_leak,
        test_proc_run_signal_exit_code,
        test_intrinsic_that_makes_is_a_construct,
        test_strlen_in_python,
        test_c_struct_parts_in_python,
    ):
        try:
            fn(args)
        except Exception as exc:
            failed.append(f"{fn.__name__}: {exc}")
    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    main()
