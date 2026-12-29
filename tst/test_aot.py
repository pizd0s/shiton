#!/usr/bin/env python3
"""A program as the code the kernel's compiler makes of its module (bin/aot of
pizd0s/kernel, by dev/aot.py), which skrun runs by itself: it does what wazero
does of the module, whatever the collector is told, and the collector counts
the same of both (-gc-stats); the compiler of Shiton run so makes of itself
the module it was made of; and what ends a program of WebAssembly by itself
ends this one, with the same word of it. A module made with where its code is
from (cc -g) is the same but for that, which is of every function and of no
place outside one; and the code of such a program, ended where it is not to
be, is told which functions ran then, and at which lines.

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


# Programs made with where their code is from, which end where they are not
# to: what each says first, its status, and the functions that run then with
# their lines in the program's own file, the last called first. A function put
# into another is told as the other, at its own line. The first walks a list of
# 201, of which the ends are told and 108 between them are not.
TRACED = {
    "walk": (
        """
struct Node:
    next: ?*Node
    n:    u32


fn depth(of: *Node, v: *Vec<u32>) -> u32:
    if next = of.next:
        return depth(next, v) + of.n

    return v[of.n]


@entry
fn main(args: []Str) -> i32:
    v = Vec<u32>()

    v.pushBack(u32(args.size()))

    head = &Node(null, 7)

    for i in range(200):
        head = &Node(head, u32(i))

    return i32(depth(head, &v))
""",
        "sk: 7 of 1",
        134,
        [("depth", 8)] * 92 + [("_start", 24)],
        108,
    ),
    "poke": (
        """
fn poke(at: usize) -> u32 unsafe:
    p = cast<*mut u32>(at)

    *p = 7

    return *p


fn deeper(at: usize, n: u32) -> u32:
    if n:
        return deeper(at, n - 1) + 1

    return poke(at)


@entry
fn main(args: []Str) -> i32:
    at = usize(args.size()) << 30

    return i32(deeper(at, 3))
""",
        "skrun: out of bounds memory access",
        1,
        [("deeper", 4)] + [("deeper", 11)] * 3 + [("_start", 20)],
        0,
    ),
}


def leb(data, at, signed=False):
    """A number of LEB128 and where the next thing is."""
    value = shift = 0

    while True:
        byte = data[at]
        at += 1
        value |= (byte & 127) << shift
        shift += 7

        if byte < 128:
            return (value - (1 << shift) if signed and byte & 64 else value), at


def sections(module):
    """The sections of a module: the number of each, its name if it has one, where it is from and what is in it."""
    at = 8

    while at < len(module):
        size, start = leb(module, at + 1)
        name = b""

        if module[at] == 0:
            length, named = leb(module, start)
            name, start, size = module[named : named + length], named + length, size - (named + length - start)

        yield module[at], name.decode(), at, module[start : start + size]
        at = start + size


def rows(lines):
    """The rows of a .debug_line of version 4, one unit: the files, and for each sequence its (address, file, line)s and where it ends."""
    size, version, head = (int.from_bytes(lines[a:b], "little") for a, b in ((0, 4), (4, 6), (6, 10)))
    by, base, span, first = lines[10], lines[13] - 256 * (lines[13] > 127), lines[14], lines[15]
    at = lines.index(b"\0", 16 + first - 1) + 1 if lines[16 + first - 1] else 16 + first
    files = [None]

    while lines[at]:
        end = lines.index(b"\0", at)
        files.append(lines[at:end].decode())
        at = end + 1

        for _ in range(3):
            _, at = leb(lines, at)

    assert (size, version, at + 1) == (len(lines) - 4, 4, 10 + head), "the head of .debug_line"
    at, all_, row, address, file, line = 10 + head, [], [], 0, 1, 1

    while at < len(lines):
        code = lines[at]
        at += 1

        if code >= first:
            address, line = address + (code - first) // span * by, line + base + (code - first) % span
            row.append((address, file, line))
        elif code == 0:
            length, at = leb(lines, at)

            if lines[at] == 1:
                all_.append((row, address))
                row, address, file, line = [], 0, 1, 1
            elif lines[at] == 2:
                address = int.from_bytes(lines[at + 1 : at + length], "little")

            at += length
        elif code == 1:
            row.append((address, file, line))
        elif code == 2:
            step, at = leb(lines, at)
            address += step * by
        elif code == 3:
            step, at = leb(lines, at, True)
            line += step
        elif code == 4:
            file, at = leb(lines, at)
        else:
            raise AssertionError("an opcode %d in .debug_line" % code)

    assert not row, "a sequence of .debug_line with no end"

    return files, all_


def lined(skrun, aot, shiton, libsk, compiler, work):
    """Says that the compiler made with where its code is from is another, or that this is not of its functions and of the files' lines."""
    module, code = work / "lined.wasm", work / "lined.aot"
    flags = [arg for flag in FLAGS for arg in ("--flag", flag)]
    sources = sorted(str(path) for path in (ROOT / "bin" / "shiton").glob("*.sk"))
    subprocess.run([shiton, "cc", "-g", "--name", "shiton", *flags, "-o", str(module), libsk, *sources], check=True)
    made, plain = module.read_bytes(), Path(compiler).read_bytes()
    parts = list(sections(made))
    cut = [(at, len(made) if k + 1 == len(parts) else parts[k + 1][2]) for k, (_, name, at, _) in enumerate(parts) if name == ".debug_line"]

    if len(cut) != 1 or made[: cut[0][0]] + made[cut[0][1] :] != plain:
        return "the compiler made with -g is not the same with .debug_line and nothing more"

    # The bodies of the functions, as places in what the code section has.
    bodies, at = [], 0
    codes = next(inside for number, _, _, inside in parts if number == 10)
    count, at = leb(codes, at)

    for _ in range(count):
        size, at = leb(codes, at)
        bodies.append((at, at + size))
        at += size

    files, all_ = rows(next(inside for _, name, _, inside in parts if name == ".debug_line"))
    most = {}

    # The library's files are by their names alone, and some of them are made
    # when it is built: their lines are not counted here.
    for name in files[1:]:
        found = [path for path in (Path(name), ROOT / "lib" / "sk" / name) if path.is_file()]
        most[name] = len(found[0].read_text().splitlines()) if found else 1 << 20

    if not {str(ROOT / "bin" / "shiton" / name) for name in ("main.sk", "wasm.sk")} <= set(files):
        return "-g: files %r" % files

    for row, end in all_:
        inside = [body for body in bodies if body[0] <= row[0][0] < body[1]] if row else []

        if not inside or end != inside[0][1] or [place for place, _, _ in row] != sorted(place for place, _, _ in row):
            return "-g: lines that are not of one function, in its order: from %r to %d" % (row[:1], end)

        for _, file, line in row:
            if not 0 < file < len(files) or not 0 < line <= most[files[file]]:
                return "-g: no line %d of file %d" % (line, file)

    if len(all_) < len(bodies) * 9 // 10:
        return "-g: lines of %d functions of %d" % (len(all_), len(bodies))

    subprocess.run([sys.executable, str(ROOT / "dev" / "aot.py"), aot, str(module), str(code)], check=True)

    return alike("shiton with lines", skrun, compiler, str(code))


def traced(skrun, aot, shiton, libsk, name, work):
    """Says that a program made with where its code is from is not told right where it ended."""
    text, why, status, frames, skipped = TRACED[name]
    source, module, code = (work / (name + kind) for kind in (".sk", ".wasm", ".aot"))
    source.write_text(text.lstrip("\n"))
    subprocess.run([shiton, "cc", "-g", "-o", str(module), libsk, str(source)], check=True)
    subprocess.run([sys.executable, str(ROOT / "dev" / "aot.py"), aot, str(module), str(code)], check=True)
    of_module, of_code = does(skrun, str(module)), does(skrun, str(code))
    said = of_code[2].decode().splitlines()
    told = [re.fullmatch(r"    (?:at (.+) \((.+):(\d+)\)|\.\.\. (\d+) more)", line) for line in said[1:]]

    if of_code[0] != status or of_module[0] != status or said[:1] != [why] or not all(told):
        return "%s with lines: status %d and %r; of the module, %d and %r" % (name, of_code[0], said, of_module[0], of_module[2])

    own = [(one[1], int(one[3])) for one in told if one[2] == str(source)]
    more = sum(int(one[4]) for one in told if one[4])

    if own != frames or more != skipped or any(not one[2].endswith(".sk") for one in told if one[2]):
        return "%s with lines: told %r" % (name, said)

    return ""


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
        parts.append(pool.submit(lined, skrun, aot, shiton, libsk, compiler, work))
        parts += [pool.submit(traced, skrun, aot, shiton, libsk, name, work) for name in TRACED]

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
    print("the code of %d programs, %d runs: %s" % (6 + len(ENDS) + len(TRACED), len(parts), "%d failed" % len(failed) if failed else "OK"))
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
