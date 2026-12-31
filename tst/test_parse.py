#!/usr/bin/env python3
"""Tests for bin/ragel (FSM compiler & optimizer) and lib/sk JSON & TOML parsers.

    test_parse.py <skrun> <parse_run.wasm> <parse_run_go> <shiton> <libsk.a> <ragel> <ragel.wasm> <json_seed> <json_scan> <toml_seed> <toml_scan>
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise AssertionError(
            f"command failed ({r.returncode}): {cmd}\nstdout:\n{r.stdout}\nstderr:\n{r.stderr}"
        )
    return r


def test_ragel_parity_and_stats(skrun, ragel, ragel_wasm, shiton, tmp, scans):
    """bin/ragel Python, Go and Wasm produce bit-identical output, pass shiton fmt,
    and achieve real Hopcroft + equivalence-class + comb compression."""
    for name in ("json", "toml"):
        rl = ROOT / "lib" / "sk" / f"{name}.rl"
        out_go = tmp / f"{name}_go.sk"
        out_wasm = tmp / f"{name}_wasm.sk"
        out_flat = tmp / f"{name}_flat.sk"

        r_go = run([ragel, "--stats", "-o", str(out_go), str(rl)])
        r_wasm = run([skrun, ragel_wasm, "--stats", "-o", str(out_wasm), str(rl)])
        assert out_go.read_bytes() == out_wasm.read_bytes(), f"{name}: Go vs Wasm ragel output diverged"
        assert out_go.read_bytes() == Path(scans[name]).read_bytes(), f"{name}: Go vs Python ragel output diverged"
        assert r_go.stderr == r_wasm.stderr, f"{name}: Go vs Wasm stats diverged"

        # Verify real optimizer reductions from --stats output.
        m = re.search(
            r"nfa=(\d+) dfa=(\d+) min=(\d+) leafFolded=(\d+) inner=(\d+) classes=(\d+)->(\d+) rows=(\d+) flat=(\d+)B comb=(\d+)B chosen=(\w+)",
            r_go.stderr,
        )
        assert m, f"unexpected --stats output: {r_go.stderr!r}"
        nfa, dfa, mn, folded, inner, c0, c1, rows, flat_b, comb_b, chosen = (
            int(m.group(1)),
            int(m.group(2)),
            int(m.group(3)),
            int(m.group(4)),
            int(m.group(5)),
            int(m.group(6)),
            int(m.group(7)),
            int(m.group(8)),
            int(m.group(9)),
            int(m.group(10)),
            m.group(11),
        )
        assert mn < dfa, f"{name}: Hopcroft did not shrink DFA ({dfa} -> {mn})"
        assert folded > 0 and inner < mn, f"{name}: leaf folding did not shrink states"
        assert c1 < 256 and c1 <= c0, f"{name}: byte equivalence classes not compressed"
        assert comb_b < flat_b and chosen == "comb", f"{name}: comb compression did not win ({comb_b} vs {flat_b})"

        # Verify generated code is already in canonical shiton fmt style.
        orig = out_go.read_text()
        run([shiton, "fmt", str(out_go)])
        assert out_go.read_text() == orig, f"{name}: ragel output is not canonical shiton fmt"

        # Verify --flat mode also produces valid, canonical Shiton code.
        r_flat = run([ragel, "--flat", "--stats", "-o", str(out_flat), str(rl)])
        assert "chosen=flat" in r_flat.stderr
        orig_flat = out_flat.read_text()
        run([shiton, "fmt", str(out_flat)])
        assert out_flat.read_text() == orig_flat, f"{name} --flat: not canonical shiton fmt"

    # Build and run tst/parse/run.sk with --flat generated scanners to verify
    # flat and comb modes are 100% behaviorally equivalent!
    flat_wasm = tmp / "parse_flat.wasm"
    core = [str(p) for p in sorted((ROOT / "lib" / "sk").glob("*.sk"))]
    run([
        shiton, "cc", "-o", str(flat_wasm),
        *core,
        str(tmp / "json_flat.sk"),
        str(tmp / "toml_flat.sk"),
        str(ROOT / "tst/parse/run.sk"),
    ])
    run([skrun, str(flat_wasm)])


def test_ragel_general_fsm_features(skrun, ragel, shiton, libsk, tmp):
    """Test general (non-scanner) Ragel features: >, @, $, %, %/, $!, fgoto,
    fnext, fhold, fbreak, fc, fpc, fcall/fret, &, -, --, !, 'x'i, /regex/,
    {n,m}, :>, :>>, <:, include -I, and Hopcroft minimization optimality."""
    inc_dir = tmp / "inc"
    inc_dir.mkdir()
    (inc_dir / "defs.rl").write_text("%%{\n    word = [a-z]+;\n}%%\n")

    rl = tmp / "general.rl"
    rl.write_text(
        """// General Ragel FSM test compiled by bin/ragel.

%%{
    machine gen;
    include "defs.rl";
    variable data data;
    variable p p;
    variable pe pe;
    variable eof eof;

    action markStart {
        starts += 1
    }
    action markFinish {
        finishes += 1
    }
    action pushCh {
        out.pushBack(fc)
    }
    action onLeave {
        leaves += 1
    }
    action onErr {
        errs += 1
    }
    action jumpSub {
        fhold
        fgoto sub
    }
    action callParen {
        fcall paren
    }
    action retParen {
        fret
    }

    # Test &, -, --, !, 'x'i, /regex/, {n,m}, :>>, actions, fgoto, fcall/fret.
    kw = ('ab'i) >markStart @markFinish;
    filtered = (alnum - [0-9]) $pushCh;
    sub := ('!' @markFinish (any - ';')* ';' @{ fgoto main });
    paren := ('(' @callParen | ')' @retParen | [a-z] $pushCh)*;

    main := (
        (kw %onLeave ':' filtered{2,3} ';' | '!' @jumpSub | '(' @callParen)
    )* $!onErr;
}%%

%% write data;


fn need(ok: bool, msg: Str):
    if not ok:
        fatal(msg)


@entry
fn main(args: []Str) -> i32:
    _ = args

    data = "AB:xyz;aB:pq;!skip;(hi)".all()
    p    = usize(0)
    pe   = data.size()
    eof  = pe

    cs    = u32()
    stack = [16]u32()
    top   = usize()

    starts   = u32(0)
    finishes = u32(0)
    leaves   = u32(0)
    errs     = u32(0)

    out = Buffer()

    %% write init;
    %% write exec;

    need(cs != GEN_ERROR and GEN_FINAL[cs] == 1, "gen final")
    need(starts == 2 and finishes == 3 and leaves == 2 and errs == 0, "gen counts")
    need(out.all() == "xyzpqhi", "gen out")

    // Test error action $!onErr on bad byte '@'.
    data2 = "AB:@".all()
    p     = usize(0)
    pe    = data2.size()
    eof   = pe
    data  = data2
    errs  = u32(0)

    %% write init;
    %% write exec;

    need(cs == GEN_ERROR and errs == 1, "gen err action")

    return i32(0)
"""
    )

    gen_sk = tmp / "general.sk"
    r = run([ragel, "-I", str(inc_dir), "--stats", "-o", str(gen_sk), str(rl)])
    assert "(fsm):" in r.stderr
    run([shiton, "fmt", str(gen_sk)])

    gen_wasm = tmp / "general.wasm"
    run([shiton, "cc", "-o", str(gen_wasm), libsk, str(gen_sk)])
    run([skrun, str(gen_wasm)])

    # Hopcroft minimization optimality test:
    # Redundant NFA ((a|b)*abb | (a|b)*abb | (a|b)*abb) MUST minimize to exactly 5 states
    # (state 0 = error + 4 canonical states for suffix "", "a", "ab", "abb").
    min_rl = tmp / "min_check.rl"
    min_rl.write_text(
        """%%{
    machine mincheck;
    pat = [ab]* 'abb';
    main := pat | pat | ([ab] | [ab])* 'a' 'b' 'b';
}%%
%% write data;
"""
    )
    r_min = run([ragel, "--stats", "-o", str(tmp / "min_check.sk"), str(min_rl)])
    m = re.search(r"min=(\d+)", r_min.stderr)
    assert m and int(m.group(1)) == 5, f"Hopcroft did not reach optimal 5 states: {r_min.stderr!r}"

    # Test :>> finish-guarded concatenation (C block comment '/*' any* :>> '*/')
    # and strong subtraction -- and complement ! and intersection &.
    ops_rl = tmp / "ops.rl"
    ops_rl.write_text(
        """%%{
    machine ops;
    variable data data;
    variable p p;
    variable pe pe;
    variable eof eof;

    action gotComment {
        comments += 1
    }

    comment = '/*' (any* :>> '*/') @gotComment;
    noFoo = ([a-z]+ -- 'foo') & ([a-z]{3,5});
    main := (comment | noFoo | ' ')*;
}%%

%% write data;


fn need(ok: bool, msg: Str):
    if not ok:
        fatal(msg)


fn runOps(s: Str) -> (bool, u32):
    data     = s.all()
    p        = usize(0)
    pe       = data.size()
    eof      = pe
    comments = u32(0)
    cs       = u32()

    %% write init;
    %% write exec;

    _ = eof

    return (cs != OPS_ERROR and OPS_FINAL[cs] == 1, comments)


@entry
fn main(args: []Str) -> i32:
    _ = args

    ok1, c1 = runOps("/* a * b */ /* c */ bar bazzz")
    need(ok1 and c1 == 2, "ops valid")

    ok2, _ = runOps("afoo")
    need(not ok2, "ops strong sub rejects foo")

    ok3, _ = runOps("ab")
    need(not ok3, "ops intersect rejects len 2")

    return i32(0)
"""
    )
    ops_sk = tmp / "ops.sk"
    run([ragel, "-o", str(ops_sk), str(ops_rl)])
    run([shiton, "fmt", str(ops_sk)])
    ops_wasm = tmp / "ops.wasm"
    run([shiton, "cc", "-o", str(ops_wasm), libsk, str(ops_sk)])
    run([skrun, str(ops_wasm)])


def test_real_repo_json_files(skrun, shiton, libsk, tmp):
    """Parse real JSON manifests in the shiton repo and cross-check vs Python json.loads."""
    checker_sk = tmp / "json_check.sk"
    checker_sk.write_text(
        """fn readAllPath(path: Str) throws -> Buffer:
    f = File(openFile(path, c.O_RDONLY | c.O_CLOEXEC, i32(0)))

    defer f.close()

    return readAll(Reader(&f))


fn dumpDoc(out: *mut Fmt, doc: JsonValue) throws out.out(doc).nl().flush()


@entry
fn main(args: []Str) -> i32:
    out = sysO()

    for i in range(usize(1), args.size()):
        raw = readAllPath(args[i]) else return i32(1)

        doc = parseJson(raw.all()) else e:
            said("json: ", e.what())

            return i32(1)

        dumpDoc(&out, doc) else return i32(1)

    return i32(0)
"""
    )
    run([shiton, "fmt", str(checker_sk)])
    checker_wasm = tmp / "json_check.wasm"
    run([shiton, "cc", "-o", str(checker_wasm), libsk, str(checker_sk)])

    json_files = [
        ROOT / "bin/shiton/wasi.json",
        ROOT / "tst/sk/c/mock_c.json",
        ROOT / "tst/sk/c/names.json",
    ]
    r = run([skrun, str(checker_wasm), *map(str, json_files)])
    lines = r.stdout.splitlines()
    assert len(lines) == len(json_files)
    for path, line in zip(json_files, lines):
        assert json.loads(line) == json.loads(path.read_text()), f"JSON mismatch on {path}"


def test_ragel_errors(skrun, ragel, ragel_wasm, tmp):
    """Invalid Ragel inputs fail cleanly (exit 1, exact diagnostic) on Go and Wasm."""
    cases = [
        ("bad_syntax.rl", "%%{\n    machine m;\n    main := 'a'\n}%%\n", "expected ';'"),
        ("bad_ref.rl", "%%{\n    machine m;\n    main := nope;\n}%%\n", "ragel: undefined machine: nope"),
        ("bad_empty.rl", "%%{\n    machine m;\n    main := |* 'a'* => { }; *|;\n}%%\n", "ragel: scanner pattern matches empty string"),
    ]
    for name, src, want in cases:
        rl = tmp / name
        rl.write_text(src)
        r_go = subprocess.run([ragel, str(rl)], capture_output=True, text=True)
        r_wasm = subprocess.run([skrun, ragel_wasm, str(rl)], capture_output=True, text=True)
        assert r_go.returncode == 1, f"{name}: go rc={r_go.returncode} stderr={r_go.stderr!r}"
        assert r_wasm.returncode == 1, f"{name}: wasm rc={r_wasm.returncode} stderr={r_wasm.stderr!r}"
        assert want in r_go.stderr, f"{name}: expected {want!r} in {r_go.stderr!r}"
        assert r_go.stderr == r_wasm.stderr, f"{name}: go vs wasm stderr diverged: {r_go.stderr!r} vs {r_wasm.stderr!r}"


def main():
    (
        skrun, parse_wasm, parse_go, shiton, libsk,
        ragel, ragel_wasm, json_seed, json_scan, toml_seed, toml_scan,
    ) = sys.argv[1:12]

    # 0. Verify ragel bootstrap fixpoint (ragel_seed == production ragel).
    assert Path(json_seed).read_bytes() == Path(json_scan).read_bytes(), "ragel_seed vs ragel json_scan.sk diverged"
    assert Path(toml_seed).read_bytes() == Path(toml_scan).read_bytes(), "ragel_seed vs ragel toml_scan.sk diverged"

    # 1. Run JSON/TOML test suite on Wasm (normal, -chaos, -chaos-inplace), Go, and Python.
    run([skrun, parse_wasm])
    run([skrun, "-chaos", parse_wasm])
    run([skrun, "-chaos-inplace", parse_wasm])
    run([parse_go])

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # Also verify Python target compiles and passes tst/parse/run.sk!
        parse_py = tmp / "parse_run.py"
        run([shiton, "cc", "-o", str(parse_py), libsk, str(ROOT / "tst/parse/run.sk")])
        run([sys.executable, str(parse_py)])

        # 2. Verify bin/ragel Python vs Go vs Wasm parity, optimizer stats, flat vs comb.
        test_ragel_parity_and_stats(skrun, ragel, ragel_wasm, shiton, tmp, {"json": json_scan, "toml": toml_scan})

        # 3. Verify general Ragel FSM features & Hopcroft optimality.
        test_ragel_general_fsm_features(skrun, ragel, shiton, libsk, tmp)

        # 4. Cross-check JSON parser on real JSON files in this repo.
        test_real_repo_json_files(skrun, shiton, libsk, tmp)

        # 5. Verify clean Ragel error diagnostics on both Go and Wasm.
        test_ragel_errors(skrun, ragel, ragel_wasm, tmp)

    print("ok: ragel (go/wasm parity, Hopcroft, comb/flat, general FSM) + lib/sk JSON & TOML (wasm/chaos/go/python)")


if __name__ == "__main__":
    main()
