#!/usr/bin/env python3
"""Group D regressions: Ragel emitter/FSM/parser (Bugs #27-#30),
shiton bind prefix boundary & C99 array qualifiers, and shiton ar mixed paths (Bug #31).
"""
import json
import subprocess
import tempfile
from pathlib import Path

import run


def compile_and_run_ragel(args, td_path: Path, name: str, rl_src: str) -> subprocess.CompletedProcess:
    rl_file = td_path / f"{name}.rl"
    sk_file = td_path / f"{name}.sk"
    wasm_file = td_path / f"{name}.wasm"
    rl_file.write_text(rl_src)

    gen = run.run_cmd([args.ragel, "-o", str(sk_file), str(rl_file)])
    assert gen.returncode == 0, f"ragel failed on {name}:\n{gen.stderr.decode()}"

    fmt = run.run_cmd([args.shiton, "fmt", str(sk_file)])
    assert fmt.returncode == 0, f"shiton fmt failed on {name}:\n{fmt.stderr.decode()}"

    cc = run.run_cmd([args.shiton, "cc", "-o", str(wasm_file), args.libsk, str(sk_file)])
    assert cc.returncode == 0, f"shiton cc failed on {name}:\n{cc.stderr.decode()}"

    return run.run_cmd([args.skrun, str(wasm_file)])


def test_ragel_err_eof_control_flow(args):
    """Bug #27: fgoto/fnext/fcall/fret/fbreak inside ERR and EOF actions."""
    rl = """%%{
    machine ctrl;

    action on_b {
        gotB += 1
    }

    action on_err_recover {
        errs += 1
        fgoto recover;
    }

    action on_eof_break {
        eofHit += 1
        fbreak;
    }

    action on_eof_goto {
        eofGoto += 1
        fgoto final_st;
    }

    recover := ('b' @on_b) $eof(on_eof_break);
    final_st := 'z';
    main := ('a' 'b' @on_b) $err(on_err_recover) $eof(on_eof_break);
}%%

%% write data;

fn runCtrl(data: []u8) -> (u32, u32, u32):
    cs     = u32(0)
    p      = usize(0)
    pe     = data.size()
    eof    = data.size()
    gotB   = u32(0)
    errs   = u32(0)
    eofHit = u32(0)

    %% write init;
    %% write exec;

    return (gotB, errs, eofHit)

@entry
fn main(args: []Str) -> i32:
    _ = args

    // 'a' transitions, '!' triggers $err -> fgoto recover -> skips '!' or re-reads?
    // With fgoto recover (advancing past '!'), next byte 'b' matches recover and fires on_b,
    // then EOF hits $eof(on_eof_break).
    b1, e1, f1 = runCtrl("a!b".all())

    if e1 != 1 or b1 != 1 or f1 != 1:
        return i32(1)

    // Normal match "ab": no error, 1 b, 1 eof.
    b2, e2, f2 = runCtrl("ab".all())

    if e2 != 0 or b2 != 1 or f2 != 1:
        return i32(2)

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        ran = compile_and_run_ragel(args, Path(td), "ctrl", rl)
        assert ran.returncode == 0, (
            f"Bug #27 failed (rc={ran.returncode}):\n{ran.stdout.decode()}\n{ran.stderr.decode()}"
        )


def test_ragel_eof_goto_and_fcall(args):
    """Bug #27b: fgoto and fcall/fret inside EOF and ERR actions."""
    rl = """%%{
    machine eofcall;

    action call_sub {
        fcall sub;
    }

    action sub_done {
        subRan += 1
        fret;
    }

    action eof_goto {
        eofRan += 1
        fgoto done_st;
    }

    sub := 'x' @sub_done;
    done_st := 'y';
    main := ('a' 'b') $err(call_sub) %eof(eof_goto);
}%%

%% write data;

@entry
fn main(args: []Str) -> i32:
    _ = args

    data   = "ab".all()
    cs     = u32(0)
    p      = usize(0)
    pe     = data.size()
    eof    = data.size()
    stack  = [4]u32()
    top    = usize(0)
    subRan = u32(0)
    eofRan = u32(0)

    %% write init;
    %% write exec;

    if eofRan != 1 or cs != EOFCALL_EN_DONE_ST or subRan != 0:
        return i32(1)

    // Now trigger $err(call_sub) on '!' -> calls sub -> consumes 'x' -> fret!
    data   = "a!x".all()
    p      = usize(0)
    pe     = data.size()
    eof    = data.size()
    top    = usize(0)
    subRan = u32(0)
    eofRan = u32(0)

    %% write init;
    %% write exec;

    if subRan != 1:
        return i32(2)

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        ran = compile_and_run_ragel(args, Path(td), "eofcall", rl)
        assert ran.returncode == 0, (
            f"Bug #27b failed (rc={ran.returncode}):\n{ran.stdout.decode()}\n{ran.stderr.decode()}"
        )


def test_ragel_streaming_scanner_and_fc(args):
    """Bug #28: streaming scanner chunking (pe < eof) and fc in leaf scanner action."""
    rl = """%%{
    machine scan;

    main := |*
        'ab' => { tokAb += 1 };
        'a'  => { tokA += 1 };
        'x'  => { lastFc = fc; tokX += 1 };
        'y'  => { tokY += 1 };
    *|;
}%%

%% write data;

@entry
fn main(args: []Str) -> i32:
    _ = args

    // Part A: streaming "ab" split across two 1-byte chunks (pe=1 < eof=2, then pe=2 == eof=2).
    data   = "ab".all()
    cs     = u32(0)
    act    = u32(0)
    ts     = usize(0)
    te     = usize(0)
    p      = usize(0)
    pe     = usize(1)
    eof    = data.size()
    tokAb  = u32(0)
    tokA   = u32(0)
    tokX   = u32(0)
    tokY   = u32(0)
    lastFc = u8(0)

    %% write init;
    %% write exec;

    if tokA != 0 or tokAb != 0:
        return i32(1)

    pe = data.size()

    %% write exec;

    if tokAb != 1 or tokA != 0:
        return i32(2)

    _ = ts

    // Part B: leaf rule using fc on "xy" and on 1-byte "x" (must not read next byte or OOB!).
    data   = "xy".all()
    p      = usize(0)
    pe     = data.size()
    eof    = data.size()
    tokX   = u32(0)
    tokY   = u32(0)
    lastFc = u8(0)

    %% write init;
    %% write exec;

    if tokX != 1 or tokY != 1 or lastFc != 'x':
        return i32(3)

    data   = "x".all()
    p      = usize(0)
    pe     = data.size()
    eof    = data.size()
    tokX   = u32(0)
    lastFc = u8(0)

    %% write init;
    %% write exec;

    if tokX != 1 or lastFc != 'x':
        return i32(4)

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        ran = compile_and_run_ragel(args, Path(td), "scan", rl)
        assert ran.returncode == 0, (
            f"Bug #28 failed (rc={ran.returncode}):\n{ran.stdout.decode()}\n{ran.stderr.decode()}"
        )


def test_ragel_eps_closure_requeue(args):
    """Bug #29: epsClosure must re-enqueue states that gain new actions/priority."""
    rl = """%%{
    machine eps;

    action mark {
        marked += 1
    }

    main := ('' | ('' >mark '')) ('' 'a');
}%%

%% write data;

@entry
fn main(args: []Str) -> i32:
    _ = args

    data   = "a".all()
    cs     = u32(0)
    p      = usize(0)
    pe     = data.size()
    marked = u32(0)

    %% write init;
    %% write exec;

    if marked == 0:
        return i32(1)

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        ran = compile_and_run_ragel(args, Path(td), "eps", rl)
        assert ran.returncode == 0, (
            f"Bug #29 failed (rc={ran.returncode}):\n{ran.stdout.decode()}\n{ran.stderr.decode()}"
        )


def test_ragel_regex_and_include(args):
    """Bug #30: /[]a]/ & /[^]a]/ classes, unmatched ')', single-line %% include dedup/cycles."""
    # Part A: /[]a]/ and /[^]a]/
    rl_cc = """%%{
    machine cc;

    action hit1 { m1 += 1 }
    action hit2 { m2 += 1 }

    main := (/[]/a]/ @hit1) (/[^]/a]/ @hit2);
}%%

%% write data;

fn matchPair(data: []u8) -> bool:
    cs = u32(0)
    p  = usize(0)
    pe = data.size()
    m1 = u32(0)
    m2 = u32(0)

    %% write init;
    %% write exec;

    return CC_FINAL[cs] != 0 and m1 == 1 and m2 == 1

@entry
fn main(args: []Str) -> i32:
    _ = args

    if not matchPair("]b".all()):
        return i32(1)

    if not matchPair("ab".all()):
        return i32(2)

    if matchPair("bb".all()):
        return i32(3)

    if matchPair("]]".all()):
        return i32(4)

    if matchPair("aa".all()):
        return i32(5)

    return i32(0)
"""
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        ran = compile_and_run_ragel(args, td_path, "cc", rl_cc)
        assert ran.returncode == 0, (
            f"Bug #30a (/[]a]/) failed (rc={ran.returncode}):\n{ran.stdout.decode()}\n{ran.stderr.decode()}"
        )

        # Part B: unmatched ')' in /regex/ must fail to parse
        bad_re = td_path / "bad_re.rl"
        bad_re.write_text("%%{\n  machine bad;\n  main := /a)/;\n}%%\n")
        gen_bad = run.run_cmd([args.ragel, "-o", str(td_path / "bad_re.sk"), str(bad_re)])
        assert gen_bad.returncode != 0, "Bug #30b: unmatched ')' in /a)/ was accepted!"

        # Part C: cyclic single-line %% include must terminate cleanly without infinite recursion
        inc_a = td_path / "inc_a.rl"
        inc_b = td_path / "inc_b.rl"
        inc_a.write_text(
            '%% machine cyc;\n'
            '%% include "inc_b.rl";\n'
            '%% main := "ok";\n'
            '%% write data;\n'
        )
        inc_b.write_text('%% include "inc_a.rl";\n')
        try:
            gen_cyc = subprocess.run(
                [args.ragel, "-I", str(td_path), "-o", str(td_path / "cyc.sk"), str(inc_a)],
                capture_output=True,
                timeout=5,
            )
        except subprocess.TimeoutExpired:
            raise AssertionError("Bug #30c: single-line %% include cycle hung!")
        assert gen_cyc.returncode == 0, (
            f"Bug #30c: single-line %% include cycle failed (rc={gen_cyc.returncode}):\n"
            f"{gen_cyc.stderr.decode()}"
        )


def test_bind_prefix_and_c99_arrays(args):
    """Bug #31a/b: shiton bind --of prefix boundary (inc vs inc2) & C99 [static N]/[const N] params."""
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        sys_inc = td_path / "sys"
        inc = td_path / "inc"
        inc2 = td_path / "inc2"
        sys_inc.mkdir()
        (inc / "include").mkdir(parents=True)
        (inc2 / "include").mkdir(parents=True)

        (inc2 / "include" / "other.h").write_text(
            "#define FROM_INC2 999\n"
            "int from_inc2(void);\n"
        )
        (inc / "include" / "api.h").write_text(
            '#include "other.h"\n'
            "#define FROM_INC 123\n"
            "int from_inc(void);\n"
            "void take_static(int a[static 4]);\n"
            "void take_const(const char b[const 8]);\n"
            "void take_cs(int c[const static 4]);\n"
        )

        out_json = td_path / "names.json"
        res = run.run_cmd([
            args.shiton, "bind", args.clang, str(out_json), str(sys_inc),
            "--of", str(inc), "--with", str(inc2), "api.h",
        ])
        assert res.returncode == 0, f"Bug #31 bind failed:\n{res.stderr.decode()}"

        data = json.loads(out_json.read_text())
        consts = data.get("consts", {})
        funcs = data.get("functions", {})
        assert "FROM_INC" in consts, f"missing FROM_INC in {list(consts)}"
        assert "from_inc" in funcs, f"missing from_inc in {list(funcs)}"
        assert "FROM_INC2" not in consts, "Bug #31a: FROM_INC2 leaked across inc vs inc2 prefix!"
        assert "from_inc2" not in funcs, "Bug #31a: from_inc2 leaked across inc vs inc2 prefix!"
        for fn_name in ("take_static", "take_const", "take_cs"):
            assert fn_name in funcs, f"Bug #31b: {fn_name} missing from bound output!"
            params = funcs[fn_name]["params"]
            assert len(params) == 1, f"Bug #31b: {fn_name} params mangled: {funcs[fn_name]}"
            ptype = params[0][1]
            assert isinstance(ptype, list) and ptype[0] in ("*", "*mut"), (
                f"Bug #31b: {fn_name} param type mangled: {ptype}"
            )


def test_ar_mixed_abs_rel_paths(args):
    """Bug #31c: shiton ar with mixed abs + rel paths sharing a basename must not collide."""
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        other = td_path / "other"
        other.mkdir()
        f_rel = td_path / "dup.sk"
        f_abs = other / "dup.sk"
        f_rel.write_text("fn fromRel() -> u32 return u32(10)\n")
        f_abs.write_text("fn fromAbs() -> u32 return u32(20)\n")

        ar_out = td_path / "mixed.a"
        res = run.run_cmd(
            [args.shiton, "ar", "-o", str(ar_out), str(f_abs.resolve()), "dup.sk"],
            cwd=td_path,
        )
        assert res.returncode == 0, f"shiton ar failed: {res.stderr.decode()}"

        listed = run.run_cmd([args.shiton, "ar", "-t", str(ar_out)])
        assert listed.returncode == 0
        names = [line.strip() for line in listed.stdout.decode().splitlines() if line.strip()]
        assert len(names) == 2 and len(set(names)) == 2, (
            f"Bug #31c: mixed abs+rel paths collided in archive: {names}"
        )

        # Also compile and run a caller using both functions from the archive.
        caller = td_path / "use.sk"
        caller.write_text(
            "@entry\n"
            "fn main(args: []Str) -> i32:\n"
            "    _ = args\n\n"
            "    if fromRel() + fromAbs() != 30:\n"
            "        return i32(1)\n\n"
            "    return i32(0)\n"
        )
        wasm_out = td_path / "use.wasm"
        cc = run.run_cmd([args.shiton, "cc", "-o", str(wasm_out), args.libsk, str(ar_out), str(caller)])
        assert cc.returncode == 0, f"Bug #31c: compile against mixed.a failed:\n{cc.stderr.decode()}"
        ran = run.run_cmd([args.skrun, str(wasm_out)])
        assert ran.returncode == 0


def main():
    args = run.parse_args()
    failed = []
    for fn in (
        test_ragel_err_eof_control_flow,
        test_ragel_eof_goto_and_fcall,
        test_ragel_streaming_scanner_and_fc,
        test_ragel_eps_closure_requeue,
        test_ragel_regex_and_include,
        test_bind_prefix_and_c99_arrays,
        test_ar_mixed_abs_rel_paths,
    ):
        try:
            fn(args)
        except Exception as exc:
            failed.append(f"{fn.__name__}: {exc}")
    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    main()
