#!/usr/bin/env python3
"""Driver for tst/literals.sk:
1. Runs tst/literals across Wasm, Wasm -chaos, LLVM, Go, and Python.
2. Verifies compile-time pool compaction (CompactConstArrays) on __sk_ints and
   __sk_strs in emitted .wasm, .go, and .py outputs:
   - Pure compile-time sentinels (0x54d07777, 0x55e09999, "CT_ONLY_STR_SENTINEL")
     must be completely stripped from the emitted artifacts.
   - Address-taken literals (&0x53c0_8888, &"LIVE_LITERAL_ADDR_SENTINEL") must
     survive in the emitted artifacts.
"""
import struct
import tempfile
from pathlib import Path

import run

DEAD_INT_WORDS = (
    0x54D07777,
    0x55E09999,
    0xAAAABBBB,
)
DEAD_STR = b"CT_ONLY_STR_SENTINEL"
LIVE_INT_WORD = 0x53C08888
LIVE_STR = b"LIVE_LITERAL_ADDR_SENTINEL"


def check_compaction(args, wrong):
    if args.wasm:
        wasm_bytes = Path(args.wasm).read_bytes()
        for word in DEAD_INT_WORDS:
            if struct.pack("<I", word) in wasm_bytes:
                wrong.append(f"[wasm] folded Int pool word 0x{word:08x} survived in .wasm!")
        if DEAD_STR in wasm_bytes:
            wrong.append("[wasm] folded Str pool literal CT_ONLY_STR_SENTINEL survived in .wasm!")
        if not str(args.wasm).endswith(".llvm.wasm"):
            if struct.pack("<I", LIVE_INT_WORD) not in wasm_bytes:
                wrong.append(f"[wasm] address-taken &0x{LIVE_INT_WORD:08x} missing from .wasm!")
            if LIVE_STR not in wasm_bytes:
                wrong.append("[wasm] address-taken LIVE_LITERAL_ADDR_SENTINEL missing from .wasm!")

    if args.py:
        py_text = Path(args.py).read_text(encoding="utf-8")
        for word in DEAD_INT_WORDS:
            if str(word) in py_text or f"{word:x}" in py_text.lower():
                wrong.append(f"[python] folded Int pool word 0x{word:08x} survived in .py!")
        if "CT_ONLY_STR_SENTINEL" in py_text:
            wrong.append("[python] folded Str pool literal CT_ONLY_STR_SENTINEL survived in .py!")
        if "LIVE_LITERAL_ADDR_SENTINEL" not in py_text:
            wrong.append("[python] address-taken LIVE_LITERAL_ADDR_SENTINEL missing from .py!")

    if args.shiton and args.libsk and args.source:
        with tempfile.TemporaryDirectory() as td:
            go_src = Path(td) / "literals_check.go"
            res = run.run_cmd([args.shiton, "cc", "-o", str(go_src), args.libsk, args.source])
            if res.returncode != 0:
                wrong.append(f"[go-src] cc failed: {res.stderr.decode(errors='replace')}")
            else:
                go_text = go_src.read_text(encoding="utf-8")
                for word in DEAD_INT_WORDS:
                    if str(word) in go_text or f"{word:x}" in go_text.lower():
                        wrong.append(f"[go] folded Int pool word 0x{word:08x} survived in .go!")
                if "CT_ONLY_STR_SENTINEL" in go_text:
                    wrong.append("[go] folded Str pool literal CT_ONLY_STR_SENTINEL survived in .go!")
                if "LIVE_LITERAL_ADDR_SENTINEL" not in go_text:
                    wrong.append("[go] address-taken LIVE_LITERAL_ADDR_SENTINEL missing from .go!")


def main():
    args = run.parse_args()
    wrong = []

    for label, cmd in run.target_commands(args):
        res = run.run_cmd(cmd)
        if res.returncode != 0 or res.stdout or res.stderr:
            wrong.append(
                f"[{label}] exited {res.returncode}: "
                f"out={res.stdout!r} err={res.stderr!r}"
            )

    check_compaction(args, wrong)

    if wrong:
        raise SystemExit("\n\n".join(wrong))


if __name__ == "__main__":
    main()
