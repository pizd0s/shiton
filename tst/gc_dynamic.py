#!/usr/bin/env python3
"""Drive tst/gc_dynamic.sk under normal, --chaos, and --chaos-inplace GC modes."""
import argparse
import subprocess
import sys


def run(cmd, label):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(f"FAIL [{label}]: rc={r.returncode}\n{r.stdout}{r.stderr}\n")
        sys.exit(1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--skrun", required=True)
    p.add_argument("--wasm", required=True)
    p.add_argument("--shiton")
    p.add_argument("--libsk")
    p.add_argument("--ragel")
    p.add_argument("--source")
    args = p.parse_args()

    run([args.skrun, args.wasm], "skrun normal")
    run([args.skrun, "-chaos", args.wasm], "skrun chaos")
    run([args.skrun, "-chaos", "-chaos-inplace", args.wasm], "skrun chaos-inplace")


if __name__ == "__main__":
    main()
