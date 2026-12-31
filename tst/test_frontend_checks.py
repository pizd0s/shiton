#!/usr/bin/env python3
"""Frontend negative checks, rollback, formatter, C-struct new & CLI tests
(Group A Bugs #2, #3, #8, #9, #10).
"""
import tempfile
from pathlib import Path

import run


def check_program(args, code, *, extra_args=(), with_libsk=True, timeout=15):
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "case.sk"
        src.write_text(code)
        cmd = [args.shiton, "check", *extra_args]
        if with_libsk:
            cmd.append(args.libsk)
        cmd.append(str(src))
        return run.run_cmd(cmd, timeout=timeout)


def compile_wasm(args, code, *, extra_args=(), with_libsk=True, timeout=15):
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "case.sk"
        out = Path(td) / "case.wasm"
        src.write_text(code)
        run.run_cmd([args.shiton, "fmt", str(src)], timeout=timeout)
        cmd = [args.shiton, "cc", *extra_args, "-o", str(out)]
        if with_libsk:
            cmd.append(args.libsk)
        cmd.append(str(src))
        return run.run_cmd(cmd, timeout=timeout)


def fmt_text(args, code):
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "case.sk"
        src.write_text(code)
        res = run.run_cmd([args.shiton, "fmt", str(src)])
        return res, src.read_text()


def test_sound_cycle(args):
    """Bug #3: indirect value-type cycle CycA<T> -> *CycC<T>; CycB<T> -> CycA<T> must fail sound()."""
    code = """struct CycA<T>:
    x: *CycC<T>
    b: CycB<T>


struct CycC<T>:
    b: CycB<T>


struct CycB<T>:
    a: CycA<T>


fn f(a: CycA<u32>):
    _ = a
"""
    res = check_program(args, code, timeout=10)
    err = (res.stdout + res.stderr).decode(errors="replace")
    assert res.returncode != 0, f"Bug #3: cyclic value structs accepted!\n{err}"
    assert "no end" in err, f"Bug #3: unexpected diagnostic:\n{err}"


def test_compiles_rollback(args):
    """Bug #2: failed compiles(expr) must roll back pre-existing ensured instances, ensure(), aliased(), fieldsOf(), lacks()."""
    # 2a: pre-existing inferred fn ensured inside rolled-back probe must not hold dangling refs.
    code_dangling = """fn aaaProbe():
    when compiles(zzzInferred(u32(1)) + true):
        _ = 1


fn zzzInferred(x: u32) return zzzInner(x)
fn zzzInner<T>(x: T) -> T return x


@entry
fn main(args: []Str) -> i32:
    _ = args

    aaaProbe()

    return i32(zzzInferred(u32(0)))
"""
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "probe.sk"
        out = Path(td) / "probe.wasm"
        src.write_text(code_dangling)
        run.run_cmd([args.shiton, "fmt", str(src)])
        res = run.run_cmd([args.shiton, "cc", "-o", str(out), args.libsk, str(src)])
        assert res.returncode == 0, f"Bug #2a dangling ref compile failed ({res.returncode}): {res.stderr.decode()}"
        ran = run.run_cmd([args.skrun, str(out)])
        assert ran.returncode == 0, f"Bug #2a run failed: {ran.stderr.decode()}"

    # 2b: aliased() throwing inside compiles() must reset of.open = false so later valid use succeeds.
    code_alias_open = """type BadAlias<T> = T


fn checkOpen():
    when compiles(BadAlias<NoSuchType>(1)):
        _ = 1

    x = BadAlias<u32>(5)

    _ = x


@entry
fn main(args: []Str) -> i32:
    _ = args

    checkOpen()

    return i32(0)
"""
    res = compile_wasm(args, code_alias_open)
    assert res.returncode == 0, f"Bug #2b aliased open stuck: {res.stderr.decode()}"

    # 2c: ensure() throwing mid-body during probe must clear vars/body on retry.
    code_retry = """struct GoodBox:
    v: u32


fn failOnce<T>(x: T) -> u32:
    return x.v


fn aaaRetry():
    when compiles(failOnce(u32(1))):
        _ = 1


@entry
fn main(args: []Str) -> i32:
    _ = args

    aaaRetry()

    if failOnce(GoodBox(u32(7))) != 7:
        return i32(1)

    return i32(0)
"""
    res = compile_wasm(args, code_retry)
    assert res.returncode == 0, f"Bug #2c ensure retry failed: {res.stderr.decode()}"

    # 2d: fieldsOf / lacks failing inside compiles() must not poison caches.
    code_cache = """struct Wrap<T>:
    item: T


fn aaaCache():
    when compiles(Wrap<NoSuchType>()):
        _ = 1

    when compiles(Wrap<*u32>()):
        _ = 1


@entry
fn main(args: []Str) -> i32:
    _ = args

    aaaCache()

    w = Wrap<u32>(u32(9))

    if w.item != 9:
        return i32(1)

    return i32(0)
"""
    res = compile_wasm(args, code_cache)
    assert res.returncode == 0, f"Bug #2d cache poison failed: {res.stderr.decode()}"


def test_fits_deferred_revalidation(args):
    """Bug #8c: fits() binding T on arg 2 must re-validate deferred null arg 1 so valid overload wins."""
    code = """fn pair<T>(a: T, b: T) -> u32 return u32(1)
fn pair(a: ?u32, b: u8) -> u32 return u32(2)


@entry
fn main(args: []Str) -> i32:
    _ = args

    if pair(null, u8(1)) != 2:
        return i32(1)

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "fits.sk"
        out = Path(td) / "fits.wasm"
        src.write_text(code)
        run.run_cmd([args.shiton, "fmt", str(src)])
        res = run.run_cmd([args.shiton, "cc", "-o", str(out), args.libsk, str(src)])
        assert res.returncode == 0, f"Bug #8c overload rejected: {res.stderr.decode()}"
        ran = run.run_cmd([args.skrun, str(out)])
        assert ran.returncode == 0, f"Bug #8c wrong overload selected: {ran.stderr.decode()}"


def test_fmt_interfaces_and_zero(args):
    """Bug #9: shiton fmt on interface comments, methods before embeds, and @zero/@nozero spacing."""
    # 9a: comment inside interface body.
    src_comment = """interface Foo:
    // leading comment
    fn bar(f: *Foo) -> u32
"""
    res, out = fmt_text(args, src_comment)
    assert res.returncode == 0, f"Bug #9a interface comment fmt failed: {res.stderr.decode()}"
    assert "// leading comment" in out, f"Bug #9a lost comment:\n{out}"

    # 9b: method declared before embedded interface.
    src_order = """interface Base:
    fn base(b: *Base) -> u32


interface Sub:
    fn extra(s: *Sub) -> u32
    Base
"""
    res, out = fmt_text(args, src_order)
    assert res.returncode == 0, f"Bug #9b method-before-embed fmt failed: {res.stderr.decode()}"

    # 9c: empty @nozero / @zero struct should be treated as isLarge (2 blank lines between items).
    src_zero = """@nozero
struct Tok
@intrinsic("zk")
@zero
struct Zok
struct Plain
"""
    res, out = fmt_text(args, src_zero)
    assert res.returncode == 0, f"Bug #9c @nozero/@zero fmt failed: {res.stderr.decode()}"
    assert "\n\n\n@intrinsic(\"zk\")\n" in out, f"Bug #9c missing 2 blank lines after @nozero struct:\n{out!r}"
    assert "\n\n\nstruct Plain\n" in out, f"Bug #9c missing 2 blank lines after @zero struct:\n{out!r}"


def test_new_c_struct(args):
    """Bug #10a: &c.stat() should allocate a zeroed C struct."""
    code = """@entry
fn main(args: []Str) -> i32:
    _ = args
    p = &c.stat()

    if p.st_size != 0:
        return i32(1)

    return i32(0)
"""
    res = check_program(args, code, extra_args=["--flag", "wasi", "--c", args.wasi, "--c", args.mock_c])
    assert res.returncode == 0, f"Bug #10a &c.stat() failed: {res.stderr.decode()}"


def test_yielding_comparison_rejected(args):
    """Bug #10c: yielding same() or compare() must be rejected cleanly."""
    code = """struct YieldCmp:
    v: u32


fn same(a: YieldCmp, b: YieldCmp) -> bool:
    yield a.v == b.v


fn f():
    x = YieldCmp(u32(1)) == YieldCmp(u32(1))
    _ = x
"""
    res = check_program(args, code)
    err = (res.stdout + res.stderr).decode(errors="replace")
    assert res.returncode != 0, f"Bug #10c yielding same() was accepted!\n{err}"


def test_check_runs_unthrown(args):
    """Bug #10d: shiton check must validate error hooks (p.unthrown) just like cc."""
    code = """fn boom() throws -> u32:
    throw i32()


fn f() throws -> u32 return boom()
"""
    res = check_program(args, code, with_libsk=False)
    err = (res.stdout + res.stderr).decode(errors="replace")
    assert res.returncode != 0, f"Bug #10d shiton check skipped unthrown()!\n{err}"


def test_apart_after_synthesize_err(args):
    """Bug #10e: method colliding with synthesized Err variant name must be caught by p.apart()."""
    code = """@error("dup")
struct DupErr:
    n: u32


fn what(d: *DupErr) -> Str return "dup"


fn dup(e: *Err) -> u32 return u32(1)


@entry
fn main(args: []Str) -> i32:
    _ = args

    return i32(0)
"""
    res = check_program(args, code)
    err = (res.stdout + res.stderr).decode(errors="replace")
    assert res.returncode != 0, f"Bug #10e method colliding with @error variant accepted!\n{err}"
    assert "field of Err" in err, f"Bug #10e unexpected error:\n{err}"


def test_cli_trailing_flags(args):
    """Bug #10f: trailing -o / --flag / --c / --name without value must report missing argument, not open as file."""
    for sub, tail in (
        ("cc", ["-o"]),
        ("cc", ["--flag"]),
        ("cc", ["--c"]),
        ("cc", ["--name"]),
        ("check", ["--flag"]),
        ("check", ["--c"]),
        ("ar", ["-o"]),
        ("ar", ["-t"]),
        ("ar", ["--c"]),
    ):
        res = run.run_cmd([args.shiton, sub, *tail])
        err = (res.stdout + res.stderr).decode(errors="replace")
        assert res.returncode != 0, f"Bug #10f: shiton {sub} {tail} succeeded!"
        assert "no such file" not in err.lower() and "cannot open" not in err.lower(), (
            f"Bug #10f: shiton {sub} {tail} treated flag as input file:\n{err}"
        )


def test_no_pending_leak(args):
    """Bug #8b: recursive inferred fn in lambda tail or inlineIntCall must not leak internal 'pending' type."""
    code_tail = """fn recTail(n: u32):
    if n == 0:
        return u32(42)

    f = fn() tail recTail(n - 1)

    return f()
"""
    res = check_program(args, code_tail)
    err = (res.stdout + res.stderr).decode(errors="replace")
    assert res.returncode != 0, "Bug #8b lambda tail unexpectedly compiled"
    assert "pending" not in err and "calls itself" in err, f"Bug #8b leaked pending:\n{err}"

    code_inline = """fn inlineRet(n: Int, k: u32):
    return recInlined(k) + u32(n)


fn recInlined(k: u32):
    if k == 0:
        return u32(1)

    return inlineRet(2, k - 1)
"""
    res = check_program(args, code_inline)
    err = (res.stdout + res.stderr).decode(errors="replace")
    assert res.returncode != 0, "Bug #8b inlineIntCall unexpectedly compiled"
    assert "pending" not in err and "calls itself" in err, f"Bug #8b leaked pending:\n{err}"


def test_union_v_visit(args):
    """Bug #7a: union named V must not collide with synthetic visitor letter V."""
    code = """@intrinsic("span")
@zero
struct Span<T>


@intrinsic("str")
@zero
struct Str


@intrinsic("eq")
fn same(a: u32, b: u32) -> bool


@intrinsic("widen")
fn construct(dst: *mut u32, x: bool)


@intrinsic("widen")
fn construct(dst: *mut i32, x: bool)


@inline
fn construct(dst: *mut u32, x: u64) *dst = wrap<u32>(x)


union V:
    a: u32
    b: u64


struct Vis:
    out: u32


fn visitValue(v: *mut Vis, _: Str, x: u32) -> u32:
    v.out = x

    return x


fn visitValue(v: *mut Vis, _: Str, x: u64) -> u32:
    v.out = u32(x)

    return v.out


@entry
fn main(args: []Str) -> i32:
    _ = args
    one = u32(true)

    uv = V:
        a = one

    vis = Vis(u32())

    if visit(&uv, &vis) != one or vis.out != one:
        return i32(true)

    return i32()
"""
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "union_v.sk"
        py_out = Path(td) / "union_v.py"
        src.write_text(code)
        run.run_cmd([args.shiton, "fmt", str(src)])
        res = run.run_cmd([args.shiton, "cc", "-o", str(py_out), str(src)])
        assert res.returncode == 0, f"Bug #7a union V compile failed: {res.stderr.decode()}"
        ran = run.run_cmd(["python3", "-B", str(py_out)])
        assert ran.returncode == 0, f"Bug #7a union V run failed: {ran.stderr.decode()}"


def main():
    args = run.parse_args()
    tests = [
        test_sound_cycle,
        test_compiles_rollback,
        test_fits_deferred_revalidation,
        test_no_pending_leak,
        test_union_v_visit,
        test_fmt_interfaces_and_zero,
        test_new_c_struct,
        test_yielding_comparison_rejected,
        test_check_runs_unthrown,
        test_apart_after_synthesize_err,
        test_cli_trailing_flags,
    ]
    failed = []
    for fn in tests:
        try:
            fn(args)
        except Exception as exc:
            failed.append(f"{fn.__name__}: {exc}")
    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    main()
