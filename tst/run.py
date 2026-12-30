#!/usr/bin/env python3
"""Generic driver for Shiton .sk test programs that must exit with status 0.

    run.py [--skrun SKRUN] [--wasm PROG.wasm] [--go PROG_GO] [--py PROG.py]

Custom per-test <name>.py drivers and standalone test_<suite>.py drivers can
also import this module to share argument parsing and execution helpers.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True


def parse_args(argv=None):
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--skrun")
    parser.add_argument("--wasm")
    parser.add_argument("--go")
    parser.add_argument("--py")
    parser.add_argument("--shiton")
    parser.add_argument("--shiton-py")
    parser.add_argument("--shiton-monkey")
    parser.add_argument("--shiton-bare")
    parser.add_argument("--libsk")
    parser.add_argument("--ragel")
    parser.add_argument("--ragel-wasm")
    parser.add_argument("--clang")
    parser.add_argument("--go-tool")
    parser.add_argument("--source")
    parser.add_argument("--wasi")
    parser.add_argument("--mock-c")
    parser.add_argument("--no-chaos", action="store_true")
    return parser.parse_args(argv)


def run_cmd(cmd, *, cwd=None, env=None, stdin=b"", timeout=60):
    return subprocess.run(
        [str(c) for c in cmd],
        cwd=cwd,
        env=env,
        input=stdin,
        capture_output=True,
        timeout=timeout,
    )


def target_commands(args, extra_args=()):
    cmds = []
    if args.wasm:
        if not args.skrun:
            raise SystemExit("run.py: --wasm requires --skrun")
        cmds.append(("wasm", [args.skrun, args.wasm, *extra_args]))
        if not args.no_chaos:
            cmds.append(("wasm-chaos", [args.skrun, "-chaos", args.wasm, *extra_args]))
    if args.go:
        cmds.append(("go", [args.go, *extra_args]))
    if args.py:
        cmds.append(("python", [sys.executable, "-B", args.py, *extra_args]))
    return cmds


def run_targets(args, extra_args=(), *, env=None, stdin=b"", timeout=60):
    results = []
    for label, cmd in target_commands(args, extra_args):
        res = run_cmd(cmd, env=env, stdin=stdin, timeout=timeout)
        results.append((label, res))
    return results


def require_exit0(args, extra_args=(), *, env=None, stdin=b"", timeout=60):
    results = run_targets(args, extra_args, env=env, stdin=stdin, timeout=timeout)
    if not results:
        raise SystemExit("run.py: no target binaries provided")
    failed = []
    for label, res in results:
        if res.returncode != 0:
            out = res.stdout.decode(errors="replace")
            err = res.stderr.decode(errors="replace")
            failed.append(
                f"[{label}] exit {res.returncode}\nstdout:\n{out}\nstderr:\n{err}".rstrip()
            )
    if failed:
        raise SystemExit("\n\n".join(failed))
    return results


def build_go(go_tool, go_src, go_bin, work_dir):
    go_py = Path(__file__).resolve().parent.parent / "dev" / "go.py"
    env = dict(os.environ, TMPDIR=str(work_dir))
    res = run_cmd([sys.executable, "-B", str(go_py), "build", go_tool, str(go_src), str(go_bin)], env=env)
    if res.returncode != 0:
        raise AssertionError(
            f"go build failed ({res.returncode}):\n"
            + res.stdout.decode(errors="replace")
            + res.stderr.decode(errors="replace")
        )
    return go_bin


def main():
    args = parse_args()
    require_exit0(args)


if __name__ == "__main__":
    main()
