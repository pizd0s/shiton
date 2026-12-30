#!/usr/bin/env python3
"""Drive tst/wasm_opt.sk across all targets, chaos GC, and verify SSA IR patterns."""
import argparse
import os
import re
import subprocess
import sys
import tempfile


def run(cmd, label):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(f"FAIL [{label}]: rc={r.returncode}\n{r.stdout}{r.stderr}\n")
        sys.exit(1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--skrun")
    p.add_argument("--wasm")
    p.add_argument("--go")
    p.add_argument("--py")
    p.add_argument("--shiton", required=True)
    p.add_argument("--libsk", required=True)
    p.add_argument("--ragel")
    p.add_argument("--source", required=True)
    args = p.parse_args()

    if args.wasm and args.skrun:
        run([args.skrun, args.wasm], "wasm normal")
        run([args.skrun, "-chaos", args.wasm], "wasm chaos")
        run([args.skrun, "-chaos", "-chaos-inplace", args.wasm], "wasm chaos-inplace")
    if args.go:
        run([args.go], "go")
    if args.py:
        run([sys.executable, "-B", args.py], "python")

    # Verify SSA optimizer IR patterns (OP_ROTL & OP_COPY SROA).
    with tempfile.TemporaryDirectory(prefix="shiton-wasm-opt-") as tmp:
        ir_path = os.path.join(tmp, "wasm_opt.ir")
        run([args.shiton, "cc", "-o", ir_path, args.libsk, args.source], "emit IR")
        ir = open(ir_path, "r", encoding="utf-8").read()

        funcs = {}
        cur = None
        for line in ir.splitlines():
            if line.startswith("fn "):
                cur = line.split()[1].split("(")[0]
                funcs[cur] = []
            elif cur is not None:
                funcs[cur].append(line)

        for fn_name in ("rotl32Const", "rotl32Xor", "rotl32Chain", "rotl64Const"):
            body = "\n".join(funcs.get(fn_name, []))
            if "rotl " not in body:
                sys.stderr.write(f"FAIL: expected 'rotl' in {fn_name} IR:\n{body}\n")
                sys.exit(1)

        sroa_body = "\n".join(funcs.get("copySroaTest", []))
        if not sroa_body or re.search(r"\b(copy|fill|slot)\b", sroa_body):
            sys.stderr.write(f"FAIL: expected OP_COPY SROA to eliminate copy/fill/slot in copySroaTest:\n{sroa_body}\n")
            sys.exit(1)


if __name__ == "__main__":
    main()
