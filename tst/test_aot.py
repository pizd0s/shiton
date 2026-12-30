#!/usr/bin/env python3
"""A program as the code the kernel's compiler makes of its module (bin/aot of
pizd0s/kernel, by dev/aot.py), which skrun runs by itself: it does what wazero
does of the module, whatever the collector is told, and the collector counts
the same of both (-gc-stats); the compiler of Shiton run so makes of itself
the module it was made of; and what ends a program of WebAssembly by itself
ends this one, with the same word of it. A module made with where its code is
from (cc -g) is the same but for that, which is of every function and of no
place outside one; and the code of such a program, ended where it is not to
be, is told which functions ran then, and at which lines, those that the
compiler put into others as any. The code does not look whether an address is
in the memory (aot --guarded): it goes to the last byte and is ended at the one
after it. Code that does look (dev/aot.py --checked) does the same, but for
what is just past the end. The code of a module that has the collector's marks
in its first 64 KB has the rest of the memory at its own addresses: it does the
same there, goes to the marks where it is known to, and is ended by whatever
else goes to the first 64 KB, and by what goes before them. What skrun writes of where a program makes
what it makes and of where it spends its time (-alloc-profile, -cpu-profile)
is of the functions that do, from the first.

    test_aot.py <skrun> <aot> <shiton> <libsk.a> <shiton.wasm> <shiton.aot> <tst/sk/run.wasm> <its .aot> <language.wasm> <its .aot> <tst/parse/run.wasm> <its .aot>
"""
import gzip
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


# What code does at the end of its memory: the instructions of a function that
# is all of a module, and whether they go out of the memory; and whether code
# that looks at addresses says the same: it lets an access be some bytes past
# the end. EDGE is where the memory ends: its pages, 65536 times. FROM is the
# address of bytes that are in it and are 0, and LAST is 3 before its end, as
# a number in the code: these are by how many pages the module has (LAID).
EDGE = "3f 00 41 10 74"
MORE = "41 01 40 00 1a"
FAR = "ff ff ff ff 0f"
EDGES = {
    "the last bytes": (EDGE + "41 08 6b 42 01 37 00 00", False, True),
    "a byte past the last": (EDGE + "41 07 6b 42 01 37 00 00", True, False),
    "all of them past the last": (EDGE + "42 01 37 00 00", True, False),
    "read past the last": ("41 80 10" + EDGE + "41 03 6b 28 00 00 36 02 00", True, False),
    "at a known place past the last": ("41 80 10 LAST 28 00 00 36 02 00", True, False),
    "the last bytes of more": (MORE + EDGE + "41 08 6b 42 01 37 00 00", False, True),
    "a byte past the last of more": (MORE + EDGE + "41 07 6b 42 01 37 00 00", True, False),
    "as far as it goes": ("41 7f 41 01 36 00 " + FAR, True, True),
    "read as far as it goes": ("41 80 10 41 7f 29 00 " + FAR + "a7 36 02 00", True, True),
    "far from the start": ("41 00 41 01 36 00 80 80 80 80 08", True, True),
    "a copy to the last": (EDGE + "41 08 6b FROM 41 08 fc 0a 00 00", False, True),
    "a copy past the last": ("FROM" + EDGE + "41 08 6b 41 09 fc 0a 00 00", True, False),
    "a copy from past the last": ("FROM" + EDGE + "41 08 6b 41 09 fc 0a 00 00", True, False),
    "a fill to the last": (EDGE + "41 08 6b 41 01 41 08 fc 0b 00", False, True),
    "a fill past the last": (EDGE + "41 08 6b 41 01 41 09 fc 0b 00", True, False),
}

# The same of a module that has the collector's marks (it takes something of
# shiton_gc), in its first 64 KB: whether the module is ended, whether its code
# is, and whether code that looks at addresses is: that lets an access be some
# bytes before the first, as past the last. NONE is a 0 that is read from the
# memory, so that nobody knows it when the code is made, and SOME is a 2 that
# is known as little: how many pages there are. SAME ends the program if the
# byte at the address before it is not 7.
NONE = "FROM 28 02 00"
SOME = "3f 00"
SAME = "2d 00 00 41 07 47 04 40 00 0b"
MARKS = {
    "a mark at a known place": ("41 10 41 07 3a 00 00 41 10" + SAME, False, False, False),
    "a mark by a number that is one's": (SOME + "41 ff ff 03 71 41 07 3a 00 00" + SOME + "41 ff ff 03 71" + SAME, False, False, False),
    "the first byte, not known to be": (NONE + "41 07 3a 00 00", False, True, False),
    "read at null": ("41 80 10" + NONE + "28 02 00 36 02 00", False, True, False),
    "a copy to the first bytes": (NONE + "FROM" + SOME + "fc 0a 00 00", False, True, False),
    "a copy from the first bytes": ("FROM 41 00" + SOME + "fc 0a 00 00", False, True, False),
    "a copy of nothing to the first": ("41 00 FROM" + NONE + "fc 0a 00 00", False, False, False),
    "a fill of the first bytes": ("41 00 41 01" + SOME + "fc 0b 00", False, True, False),
    "a fill of none of them": ("41 00 41 01" + NONE + "fc 0b 00", False, False, False),
    "before the first byte": (NONE + "41 7c 6a 41 07 3a 00 00", True, True, False),
}

# How a module of these is laid: its pages, what stands for FROM and for LAST
# in its code, and what it has before its own function: its types and what it
# takes of the host.
LAID = {
    False: (1, "41 00", "41 fd ff 03", {1: b"\1\x60\0\0"}),
    True: (2, "41 80 80 04", "41 fd ff 07", {1: b"\2\x60\0\0\x60\1\x7f\0", 2: b"\1\x09shiton_gc\x09gc_manual\0\1"}),
}


# Programs made with where their code is from, which end where they are not
# to: what each says first, its status, and the functions that run then with
# their lines in the program's own file, the last called first. A function put
# into another (main, and poke) is told as any. The first walks a list of 201,
# of which the ends are told and 108 between them are not.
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
        [("depth", 10)] + [("depth", 8)] * 92 + [("main", 24)],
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
        [("poke", 4), ("deeper", 13)] + [("deeper", 11)] * 3 + [("main", 20)],
        0,
    ),
}


# A program that spends its time in one function and makes nearly all it makes
# in another, each by a name of its own, and what each of its profiles is to
# have most of: what is counted (the function last called, or the type of what
# is made), one that is among those that called it, and the line of main (which
# is put into the first function) that all of it is called at.
PROFILED = """
fn fib(n: u64) -> u64:
    if n < 2:
        return n

    return wrapAdd(fib(n - 1), fib(n - 2))


@entry
fn main(args: []Str) -> i32:
    sum = fib(u64(args.size()) + 36)

    for round in range(usize(64)):
        v = Vec<u64>()

        for i in range(usize(100_000)):
            v.pushBack(u64(i))

        sum = wrapAdd(sum, v[round])

    return i32(sum & 1)
"""
PROFILES = {"-cpu-profile": ("fib", "fib", 10), "-alloc-profile": ("new Fam<VecHead, u64>", "growTo(*mut Vec<u64>, u32, u32)", 16)}


def fields(message):
    """The fields of a message of protocol buffers: the number of each and its value, a number or bytes."""
    at = 0

    while at < len(message):
        key, at = leb(message, at)

        if key & 7 == 0:
            value, at = leb(message, at)
        elif key & 7 == 2:
            size, at = leb(message, at)
            value, at = message[at : at + size], at + size
        else:
            raise AssertionError("a field of kind %d in a profile" % (key & 7))

        yield key >> 3, value


def numbers(packed):
    """Numbers one after another."""
    at, all_ = 0, []

    while at < len(packed):
        value, at = leb(packed, at)
        all_.append(value)

    return all_


def profile(path):
    """A profile as pprof reads it: what its samples count, and each sample as its functions (name, file, line), the last called first and those put into others as any, with its counts."""
    kinds, samples, places, functions, strings = [], [], {}, {}, []

    for number, value in fields(gzip.decompress(Path(path).read_bytes())):
        of = dict(fields(value)) if number in (1, 4, 5) else {}

        if number == 1:
            kinds.append(of[1])
        elif number == 2:
            samples.append([numbers(part) for _, part in fields(value)])
        elif number == 4:
            places[of[1]] = [dict(fields(line)) for field, line in fields(value) if field == 4]
        elif number == 5:
            functions[of[1]] = (of[2], of.get(4, 0))
        elif number == 6:
            strings.append(value.decode())

    def function(line):
        name, file = functions[line[1]]

        return strings[name], strings[file], line.get(2, 0)

    return [strings[kind] for kind in kinds], [([function(line) for place in stack for line in places[place]], counts) for stack, counts in samples]


def profiled(skrun, aot, shiton, libsk, work):
    """Says that a profile of a program is not of its functions, or not as much as the program did."""
    source, module, code = (work / ("profiled" + kind) for kind in (".sk", ".wasm", ".aot"))
    source.write_text(PROFILED.lstrip("\n"))
    subprocess.run([shiton, "cc", "-g", "-o", str(module), libsk, str(source)], check=True)
    subprocess.run([sys.executable, str(ROOT / "dev" / "aot.py"), aot, str(module), str(code)], check=True)
    plain = does(skrun, "-gc-stats", str(code))
    made = float(re.search(r"made ([0-9.]+) MiB", plain[2].decode())[1]) * (1 << 20)

    for option, (last, among, line) in PROFILES.items():
        written = work / ("profiled" + option)
        ran = does(skrun, "-gc-stats", option, str(written), str(code))

        # Linux may let no one count: then there is nothing to read.
        if option == "-cpu-profile" and ran[0] == 1 and b"perf events" in ran[2]:
            continue

        if (ran[0], ran[1], re.sub(rb"time [0-9.]+ s", b"", ran[2])) != (plain[0], plain[1], re.sub(rb"time [0-9.]+ s", b"", plain[2])):
            return "%s: status %d and %r, with none %d and %r" % (option, ran[0], ran[2], plain[0], plain[2])

        kinds, samples = profile(written)
        all_ = sum(counts[-1] for _, counts in samples)
        right = sum(counts[-1] for stack, counts in samples if stack[0][0] == last and stack[-1][0] == "_start" and among in (name for name, _, _ in stack) and ("main", str(source), line) in stack)
        lined = all(line for stack, _ in samples for _, file, line in stack if file.endswith(".sk"))

        if len(kinds) != 2 or not lined or right < all_ * 7 // 10 or option == "-alloc-profile" and not 0.8 * made < all_ < 1.2 * made:
            return "%s: %r, %d of %d as they are to be, and %d made" % (option, kinds, right, all_, made)

    return ""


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
    """The rows of a .debug_line of version 4, one unit: the files, and for each sequence its (address, file, line, column)s and where it ends."""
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
    at, all_, row, address, file, line, column = 10 + head, [], [], 0, 1, 1, 0

    while at < len(lines):
        code = lines[at]
        at += 1

        if code >= first:
            address, line = address + (code - first) // span * by, line + base + (code - first) % span
            row.append((address, file, line, column))
        elif code == 0:
            length, at = leb(lines, at)

            if lines[at] == 1:
                all_.append((row, address))
                row, address, file, line, column = [], 0, 1, 1, 0
            elif lines[at] == 2:
                address = int.from_bytes(lines[at + 1 : at + length], "little")

            at += length
        elif code == 1:
            row.append((address, file, line, column))
        elif code == 2:
            step, at = leb(lines, at)
            address += step * by
        elif code == 3:
            step, at = leb(lines, at, True)
            line += step
        elif code == 4:
            file, at = leb(lines, at)
        elif code == 5:
            column, at = leb(lines, at)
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
    cut = [(at, len(made) if k + 1 == len(parts) else parts[k + 1][2]) for k, (_, name, at, _) in enumerate(parts) if name in (".debug_line", "sk.inlined")]

    if len(cut) != 2 or cut[0][1] != cut[1][0] or made[: cut[0][0]] + made[cut[1][1] :] != plain:
        return "the compiler made with -g is not the same with .debug_line and sk.inlined, and nothing more"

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

    # The functions put into others: names, then each by the number of its
    # name, the file and line it was called at and the site of that call,
    # which is before it. A line's column is the site it came with.
    inlined = next(inside for _, name, _, inside in parts if name == "sk.inlined")
    names, at = leb(inlined, 0)

    for _ in range(names):
        size, at = leb(inlined, at)
        at += size

    count, at = leb(inlined, at)
    sites = numbers(inlined[at:])
    sites = [sites[k : k + 4] for k in range(0, len(sites), 4)]

    if len(sites) != count or any(len(site) != 4 or site[0] >= names or site[1] >= len(files) or site[3] > k for k, site in enumerate(sites)):
        return "-g: the sites of sk.inlined"

    # The library's files are by their names alone, and some of them are made
    # when it is built: their lines are not counted here.
    for name in files[1:]:
        found = [path for path in (Path(name), ROOT / "lib" / "sk" / name) if path.is_file()]
        most[name] = len(found[0].read_text().splitlines()) if found else 1 << 20

    if not {str(ROOT / "bin" / "shiton" / name) for name in ("main.sk", "wasm.sk")} <= set(files):
        return "-g: files %r" % files

    for row, end in all_:
        inside = [body for body in bodies if body[0] <= row[0][0] < body[1]] if row else []

        if not inside or end != inside[0][1] or [place for place, _, _, _ in row] != sorted(place for place, _, _, _ in row):
            return "-g: lines that are not of one function, in its order: from %r to %d" % (row[:1], end)

        for _, file, line, site in row:
            if not 0 < file < len(files) or not 0 < line <= most[files[file]] or site > len(sites):
                return "-g: no line %d of file %d, or no site %d" % (line, file, site)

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
    told = [re.fullmatch(r"    (?:at (.+?)(?: \((.+):(\d+)\))?|\.\.\. (\d+) more)", line) for line in said[1:]]

    if of_code[0] != status or of_module[0] != status or said[:1] != [why] or not all(told):
        return "%s with lines: status %d and %r; of the module, %d and %r" % (name, of_code[0], said, of_module[0], of_module[2])

    own = [(one[1], int(one[3])) for one in told if one[2] == str(source)]
    more = sum(int(one[4]) for one in told if one[4])

    if own != frames or more != skipped or any(not one[2].endswith(".sk") for one in told if one[2]) or said[-1] != "    at _start":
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


def coded(aot, module, name, work):
    """A module as code that does not look at addresses, and as code that does."""
    codes = [str(work / (name + kind)) for kind in (".aot", ".checked.aot")]

    for code, options in zip(codes, ([], ["--checked"])):
        subprocess.run([sys.executable, str(ROOT / "dev" / "aot.py"), aot, module, code, *options], check=True)

    return codes


def made(aot, shiton, libsk, name, text, work):
    """A program of this text as a module and as code of both kinds."""
    source, module = (work / (name + kind) for kind in (".sk", ".wasm"))
    source.write_text(text.lstrip("\n"))
    subprocess.run([shiton, "cc", "-o", str(module), libsk, str(source)], check=True)

    return str(module), *coded(aot, str(module), name, work)


def copies(skrun, aot, shiton, libsk, work):
    """Says that bytes are not copied or filled right, as a module or as code."""
    did = [does(skrun, program) for program in made(aot, shiton, libsk, "copies", COPIES, work)]

    return "" if did == [(0, b"", b"")] * 3 else "copies: as a module, as code and as code that is checked, %r" % did


def ended(skrun, why, module, codes):
    """Says that what the machine ends is not ended alike as a module and as code."""
    of_module = does(skrun, module)

    for code in codes:
        status, _, err = does(skrun, code)

        if not of_module[0] == status == 1 or err.decode() != "skrun: %s\n" % why or why not in of_module[2].decode().splitlines()[0]:
            return "%s: status %d and %r; of the module, %d and %r" % (why, status, err, of_module[0], of_module[2])

    return ""


def ends(skrun, aot, shiton, libsk, why, text, work):
    """Says that a program the machine ends is not ended alike as a module and as code."""
    module, *codes = made(aot, shiton, libsk, why.replace(" ", "_"), text, work)

    return ended(skrun, why, module, codes)


def edge(skrun, aot, name, marked, work):
    """Says that code does another thing at an edge of its memory than it is to, of a module with the collector's marks or with none."""
    code, *ends_ = EDGES[name] if name in EDGES else MARKS[name]
    pages, from_, last, before = LAID[marked]
    body = b"\0" + bytes.fromhex(code.replace("FROM", from_).replace("LAST", last)) + b"\x0b"
    module = work / ("edge_%d_%s.wasm" % (marked, name.replace(" ", "_").replace(",", "").replace("'", "")))

    # What is before, a function of the first type, the memory (and a page
    # more at the most), what is exported (memory, and _start) and the
    # function's body.
    parts = {
        **before,
        3: b"\1\0",
        5: bytes([1, 1, pages, pages + 1]),
        7: b"\2\6memory\2\0\6_start\0" + bytes([len(before) - 1]),
        10: b"\1" + bytes([len(body)]) + body,
    }
    module.write_bytes(b"\0asm\1\0\0\0" + b"".join(bytes([kind, len(part)]) + part for kind, part in sorted(parts.items())))
    codes = coded(aot, str(module), module.stem, work)

    # At the end of the memory all are ended alike, or not at all: code that
    # looks at addresses is asked only where it says the same.
    if name in EDGES:
        outside, both = ends_
        ends_ = [outside] * (2 + both)

    for program, ended_ in zip((str(module), *codes), ends_):
        status, out, err = does(skrun, program)
        why = err.decode().splitlines()[:1]

        if ended_ and not (status == 1 and why and "out of bounds memory access" in why[0]) or not ended_ and (status, out, err) != (0, b"", b""):
            return "%s%s: %s: status %d, %r, %r" % (name, " (with marks)" if marked else "", Path(program).name, status, out, err)

    return ""


def main():
    if len(sys.argv) != 13:
        raise SystemExit(__doc__)

    skrun, aot, shiton, libsk, compiler, compiler_code, run, run_code, language, language_code, parse, parse_code = map(os.path.abspath, sys.argv[1:])
    wrong = str(ROOT / "bin" / "shiton" / "flags.sk")

    with tempfile.TemporaryDirectory(prefix="test_aot-") as tmp, ThreadPoolExecutor(max_workers=test_sk.PARTS) as pool:
        work = Path(tmp)
        parts = [pool.submit(itself, skrun, compiler, compiler_code, libsk, work)]
        parts += [pool.submit(ends, skrun, aot, shiton, libsk, why, text, work) for why, text in ENDS.items()]
        parts += [pool.submit(edge, skrun, aot, name, marked, work) for marked in (False, True) for name in EDGES]
        parts += [pool.submit(edge, skrun, aot, name, True, work) for name in MARKS]
        parts.append(pool.submit(copies, skrun, aot, shiton, libsk, work))
        parts.append(pool.submit(lined, skrun, aot, shiton, libsk, compiler, work))
        parts += [pool.submit(traced, skrun, aot, shiton, libsk, name, work) for name in TRACED]
        parts.append(pool.submit(profiled, skrun, aot, shiton, libsk, work))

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
    print("the code of %d programs, %d runs: %s" % (7 + len(ENDS) + len(EDGES) + len(TRACED), len(parts), "%d failed" % len(failed) if failed else "OK"))
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
