#!/usr/bin/env python3
"""A program as the code the kernel's compiler makes of its module (bin/aot of
pizd0s/kernel, by dev/aot.py), which skrun runs by itself: it does what wazero
does of the module, whatever the collector is told, and the collector counts
the same of both (-gc-stats); the compiler of Shiton run so makes of itself
the module it was made of; and what ends a program of WebAssembly by itself
ends this one, with the same word of it.

    test_aot.py <skrun> <aot> <shiton> <libsk.a> <shiton.wasm> <shiton.aot> <tst/sk/run.wasm> <its .aot> <language.wasm> <its .aot> <tst/parse/run.wasm> <its .aot>
"""
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent

import test_sk  # noqa: E402

# The compiler as a module has all of itself but bind (build.py's SHITON_WASM).
FLAGS = ["to_go", "to_python", "to_wasm", "style"]
COLLECTED = [[], ["-chaos"], ["-chaos-inplace"]]

# Bytes copied over themselves, to before and to after, and filled, by each
# count that the runner's own code for it (native_linux_amd64.s) has a way
# for, against the same done a byte at a time.
COPIES = """
fn fresh(n: usize) -> Vec<u8>:
    v = Vec<u8>()

    for i in range(usize(1536)):
        v.pushBack(u8((i * 31 + n * 7 + (i >> 5)) & 0xff))

    return v


fn alike(a: *Vec<u8>, b: *Vec<u8>, number: i32):
    for i in range(a.size()) if a[i] != b[i]:
        fatal("wrong, at", number)


@entry
fn main(args: []Str) -> i32:
    for n in range(usize(700)):
        for d in range(usize(40)) for back in range(2):
            a    = fresh(n)
            b    = fresh(n)
            from = usize(block if back break 400 else break 400 + d)
            to   = usize(block if back break 400 + d else break 400)
            kept = Vec<u8>()

            a.all().part(to, n).copy(a.part(from, n))

            for i in range(n):
                kept.pushBack(b[from + i])

            for i in range(n):
                b[to + i] = kept[i]

            alike(&a, &b, i32(n))

        a = fresh(n)
        b = fresh(n)

        fillSlice(a.all().part(333, n), u8(n & 0xff))

        for i in range(n):
            b[333 + i] = u8(n & 0xff)

        alike(&a, &b, -i32(n) - 1)

    return 0
"""

# Programs that the machine ends, and wazero's word for why.
ENDS = {
    "stack overflow": """
fn deep(n: u64) -> u64:
    if n == 0:
        return 0

    return wrapAdd(deep(n - 1), n)


@entry
fn main(args: []Str) -> i32 return i32(deep(u64(args.size()) << 40) & 1)
""",
    "out of bounds memory access": """
@entry
fn main(args: []Str) -> i32:
    at = usize(args.size()) << 30

    unsafe:
        p = cast<*mut u32>(at)

        *p = 7

        return i32(*p)
""",
}


def does(*command):
    """What a program does: its status and what it says."""
    ran = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True)

    return ran.returncode, ran.stdout, ran.stderr


def alike(name, skrun, module, code, options=(), arguments=()):
    """Says that the code of a module does another thing than wazero does of it."""
    of_module = does(skrun, *options, module, *arguments)
    of_code = does(skrun, *options, code, *arguments)

    if of_module == of_code:
        return ""

    return "%s: status %d and %r, %r; of the module, %d and %r, %r" % (name, *of_code, *of_module)


def counted(skrun, module, code, arguments):
    """Says that the collector does not count what it did, or not the same of a module and of its code."""
    counts = []

    for program in (module, code):
        status, out, err = does(skrun, "-gc-stats", program, *arguments)
        last = err.decode().splitlines()[-1:]
        counts.append((status, out, re.sub(r"time [0-9.]+ s", "time", last[0]) if last else ""))

    form = r"skrun: gc: young \d+, whole \d+, time, made [0-9.]+ MiB, aged [0-9.]+ MiB, alive [0-9.]+ MiB, memory [0-9.]+ MiB"

    if counts[0] == counts[1] and re.fullmatch(form, counts[0][2]):
        return ""

    return "-gc-stats: %r; of the module, %r" % (counts[1], counts[0])


def itself(skrun, module, code, libsk, work):
    """Says that the compiler run as code makes another module of itself."""
    made = work / "shiton.wasm"
    flags = [arg for flag in FLAGS for arg in ("--flag", flag)]
    sources = sorted(str(path) for path in (ROOT / "bin" / "shiton").glob("*.sk"))
    status, out, err = does(skrun, code, "cc", "--name", "shiton", *flags, "-o", str(made), libsk, *sources)

    if status or out or err:
        return "the compiler as code: status %d, %r, %r" % (status, out, err)

    return "" if made.read_bytes() == Path(module).read_bytes() else "the compiler as code makes another module of itself"


def made(aot, shiton, libsk, name, text, work):
    """A program of this text as a module and as code."""
    source, module, code = (work / (name + kind) for kind in (".sk", ".wasm", ".aot"))
    source.write_text(text.lstrip("\n"))
    subprocess.run([shiton, "cc", "-o", str(module), libsk, str(source)], check=True)
    subprocess.run([sys.executable, str(ROOT / "dev" / "aot.py"), aot, str(module), str(code)], check=True)

    return str(module), str(code)


def copies(skrun, aot, shiton, libsk, work):
    """Says that bytes are not copied or filled right, as a module or as code."""
    module, code = made(aot, shiton, libsk, "copies", COPIES, work)
    of_module, of_code = does(skrun, module), does(skrun, code)

    return "" if of_module == of_code == (0, b"", b"") else "copies: %r; of the module, %r" % (of_code, of_module)


def ends(skrun, aot, shiton, libsk, why, text, work):
    """Says that a program the machine ends is not ended alike as a module and as code."""
    module, code = made(aot, shiton, libsk, why.replace(" ", "_"), text, work)
    of_module, of_code = does(skrun, module), does(skrun, code)
    said = of_code[2].decode()

    if of_module[0] == of_code[0] == 1 and said == "skrun: %s\n" % why and why in of_module[2].decode().splitlines()[0]:
        return ""

    return "%s: status %d and %r; of the module, %d and %r" % (why, of_code[0], said, of_module[0], of_module[2].decode())


def main():
    if len(sys.argv) != 13:
        raise SystemExit(__doc__)

    skrun, aot, shiton, libsk, compiler, compiler_code, run, run_code, language, language_code, parse, parse_code = map(os.path.abspath, sys.argv[1:])
    wrong = str(ROOT / "bin" / "shiton" / "flags.sk")

    with tempfile.TemporaryDirectory(prefix="test_aot-") as tmp, ThreadPoolExecutor(max_workers=test_sk.PARTS) as pool:
        work = Path(tmp)
        parts = [pool.submit(itself, skrun, compiler, compiler_code, libsk, work)]
        parts += [pool.submit(ends, skrun, aot, shiton, libsk, why, text, work) for why, text in ENDS.items()]
        parts.append(pool.submit(copies, skrun, aot, shiton, libsk, work))

        for options in COLLECTED:
            said = " ".join(["tst/sk/run", *options])
            parts += [pool.submit(alike, "%s %d" % (said, case), skrun, run, run_code, options, [str(case)]) for case in test_sk.RUNS]
            parts.append(pool.submit(alike, " ".join(["tst/parse/run", *options]), skrun, parse, parse_code, options))

        tight = ["-memory", test_sk.TIGHT]
        parts += [pool.submit(alike, "tst/sk/run in %s %d" % (test_sk.TIGHT, case), skrun, run, run_code, tight, [str(case)]) for case in test_sk.RUNS_TIGHT]
        parts.append(pool.submit(alike, "the language", skrun, language, language_code))
        parts.append(pool.submit(counted, skrun, run, run_code, ["0"]))
        # The compiler with nothing to do, and with a file that is no program alone.
        parts.append(pool.submit(alike, "shiton", skrun, compiler, compiler_code))
        parts.append(pool.submit(alike, "shiton check", skrun, compiler, compiler_code, (), ["check", wrong]))
        failed = [said for part in parts if (said := part.result())]

    print("\n".join(failed), end="\n" * bool(failed))
    print("the code of %d programs, %d runs: %s" % (5 + len(ENDS), len(parts), "%d failed" % len(failed) if failed else "OK"))
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
