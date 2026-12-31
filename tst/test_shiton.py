#!/usr/bin/env python3
"""The compiler of Shiton, bin/shiton, which is written in it: as Python and as
Go it says the same of the same files, and makes the same of them; it makes the
same Go of itself once more; it is a program with less of it, by its flags, and
the seed there would be now makes the first of these; and what the Go, the
Python and the wasm have nothing for is an error, that says where. What the
errors and the style are to be is test_sk.py's.

    test_shiton.py <shiton.py> <seed's shiton.py> <shiton> <shiton.go> <shiton.go again> <wasi.json> <mock_c.json> <names.json of tst/sk/c> <json_scan.sk> <toml_scan.sk> <libsk.a>
    test_shiton.py alike <shiton.py> <shiton> <libsk.a>
    test_shiton.py runs <tst/sk/run.sk by way of Go>

The library of a program here is libsk.a, and not its files: only the archives
are made of the files, which is what they are about.

The second and the third are parts of it by themselves, which the build has as
nodes of their own. The wasm of tst/sk/run.sk as the Python makes it is one
program of Python's for more than a minute, and waits for nothing but the
Python; the runs wait for a program of Go's that nothing else here does.
"""
import difflib
import itertools
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent

import test_sk  # noqa: E402

PARTS = os.cpu_count() or 1
# What a line is of: strings, which stay as they are, and a comment after it.
WORDS = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|//.*|[ ]|[^ "\'/]+|/')
WORD = re.compile(r"[A-Za-z_]\w*|\d+|->|[-+*/%&|^<>=!]=?|[^\s\w]")


def spoiled(text, seed):
    """A text of the same program, or nearly, whose layout is another."""
    of, out = random.Random(seed), []

    for line in text.split("\n"):
        depth, words = len(line) - len(line.lstrip(" ")), WORDS.findall(line.strip())

        if not words:
            out += [""] * of.choice((0, 1, 1, 1, 2, 3))
            continue

        if not words[0].startswith("//"):
            words = [word + " " * of.choice((0, 0, 0, 0, 0, 0, 1, 4)) if word == " " else word for word in words]
            words = [word + "\n" + " " * of.randrange(9) if word[-1:] in "([," and of.random() < 0.06 else word for word in words]

        # A line deeper than it is, or less, or a word lost, is an error, mostly.
        if of.random() < 0.001:
            depth += of.choice((-2, 1, 4))

        if of.random() < 0.001:
            words.pop(of.randrange(len(words)))

        out.append(" " * depth + "".join(words))

    return "\n".join(out)


# Programs that are right, and that the Go has nothing for, or that are not in the
# style, which is an error of one that is to be made.
WRONG_GO = {
    "fn f():\n    n = node(u64(1))\n\n    n.next = n": None,
    "fn f() unsafe c.fork()": "text:1:15: the Go has no c.fork: bin/shiton/rt.go is where it would be",
    "fn f() unsafe:\n    how = c.fork\n\n    need(how() == 0)": "text:2:11: the Go has no c.fork: bin/shiton/rt.go is where it would be",
    "fn f():\n    n = node(u64(1))\n\n    need(sizeof(Vec<u8>) > n.number)": "text:4:10: the Go has no size of a Vec<u8>",
    "fn f():\n    x = u8(1)\n\n    unsafe need(cast<usize>(&x) > 0)": "text:4:17: the Go has no cast of a *mut u8 so",
    "fn f():\n    s = c.stat()\n\n    need(s.st_size == 0)": "text:2:5: the Go has no c.stat, a struct of C's",
    "fn f() need(embed(\"told.bin\").size() == 8)": None,
    "fn f() need(1  == 1)": "text:1:1: not in the style, which has here\n    fn f() need(1 == 1)\nshiton fmt writes it",
    "fn f() need(true)\nfn g() return": None,
    "fn f() need(true)\n\n": "text:2:1: not in the style, which has here\n    nothing\nshiton fmt writes it",
    # What a wasm alone has by name the Go has not, and what the Go has is as the compiler knows it.
    "@intrinsic(\"str\")\nstruct Text:\n    p: ?*u8\n    n: usize\n\n\nfn f() return": "text:2:8: no struct intrinsic \"str\"",
    "@intrinsic(\"span\")\nstruct Sp<T>:\n    ptr: ?*T\n    len: usize\n\n\nfn f() return": "text:2:8: no struct intrinsic \"span\"",
    "@intrinsic(\"vec.append\")\nfn appended(v: *mut Vec<T>, s: []T) throws\n\n\nfn f() return": "text:2:4: @intrinsic(\"vec.append\") does not match appended(v: *mut Vec<T>, s: []T) throws",
    "@intrinsic(\"vec.append\")\nfn appended(a: u32, b: u32)\n\n\nfn f() return": "text:2:4: @intrinsic(\"vec.append\") does not match appended(a: u32, b: u32)",
    "@intrinsic(\"span.new\")\nfn construct(a: *mut u32, b: u32)\n\n\nfn f() return": "text:2:4: @intrinsic(\"span.new\") does not match construct(a: *mut u32, b: u32)",
    # A file that is of another program is to be in it too.
    "// sk:build wasm or python\n\n\nfn f() return": "common:45:5: no function is named f",
    "// sk:build wasm\n\nfn f() return": "text:3:1: not in the style, which has here\n    an empty line\nshiton fmt writes it",
    # What it is made as, it may ask.
    "fn f():\n    when sk.go and not sk.wasm unsafe c.fork()": "text:2:39: the Go has no c.fork: bin/shiton/rt.go is where it would be",
    "fn f():\n    when not sk.go or sk.python or sk.wasm unsafe c.fork()": None,
    "struct CustomKey:\n    n: u32\n\n\nfn hash(k: CustomKey) -> u32 return hash(k.n)\nfn same(a: CustomKey, b: CustomKey) -> bool return a.n == b.n\n\n\nfn f():\n    m = HashMap<CustomKey, u32>()\n\n    m.put(CustomKey(u32(1)), u32(2))": "text:10:5: the Go has no HashMap of CustomKey, which Go cannot compare as a key: use Map",
    "struct CustomKey:\n    n: u32\n\n\nfn hash(k: CustomKey) -> u32 return hash(k.n)\nfn same(a: CustomKey, b: CustomKey) -> bool return a.n == b.n\n\n\nfn f():\n    s = HashSet<CustomKey>()\n\n    s.add(CustomKey(u32(1)))": "text:10:5: the Go has no HashSet of CustomKey, which Go cannot compare as a key: use Set",
    # A list is made longer with zeros, of what has some or makes itself; and what the compiler makes is there once.
    "fn f():\n    v = Vec<*u32>()\n\n    v.resize(u32(3))": "text:4:7: resize makes zeros: there is no *u32 of zeros, *u32 is one",
    "fn f():\n    v = Vec<Never>()\n\n    v.resize(u32(3))": "text:2:9: nothing is a Never",
    "fn f():\n    v = Vec<fn() -> u32>()\n\n    v.resize(u32(3))": "text:4:7: resize makes zeros: there is no fn() -> u32 of zeros, fn() -> u32 is one",
    "struct Held:\n    at: *u32\n\n\nfn f():\n    v = Vec<Held>()\n\n    v.resize(u32(3))": "text:8:7: resize makes zeros: there is no Held of zeros, Held.at is *u32",
    "var ONE = u32(1)\n\n\nstruct Held:\n    at: *u32\n\n\nfn construct(h: *mut Held) h.at = &ONE\n\n\nfn f():\n    v = Vec<Held>()\n\n    v.resize(u32(3))": None,
    "@intrinsic(\"str\")\nstruct Text\n\n\nfn f() return": "text:2:8: @intrinsic(\"str\") is already defined",
    "@intrinsic(\"span\")\nstruct Sp<T>\n\n\nfn f() return": "text:2:8: @intrinsic(\"span\") is already defined",
    "@intrinsic(\"mutSpan\")\nstruct Sp<T>\n\n\nfn f() return": "text:2:8: @intrinsic(\"mutSpan\") is already defined",
    # What is C's and somewhere, keys the Go does not compare by itself, and a map asked by what is not its key.
    "fn f() unsafe need(c.Opaque == 0)": "text:1:20: the Go has no c.Opaque",
    "fn at(n: u32) -> u32 return n\nfn f() unsafe need(c.words[at(u32(1))] == null)": "text:2:20: the Go has no c.words",
    "struct Key:\n    a: u32\n    b: Vec<u8>\n\n\nfn hash(k: Key) -> u32 return k.a\n\n\nfn f():\n    m = HashSet<Key>()\n\n    need(m.size() == 0)": "text:10:5: the Go has no HashSet of Key, which Go cannot compare as a key: use Set",
    "struct Key:\n    a: u32\n\n\nfn hash(k: Key) -> u32 return k.a\nfn same(a: *Key, b: *Key) -> bool return a.a == b.a\n\n\nfn f():\n    m = HashSet<Key>()\n\n    need(m.size() == 0)": "text:10:5: the Go has no HashSet of Key, which Go cannot compare as a key: use Set",
    "fn f():\n    m = HashSet<Vec<u8>>()\n\n    need(m.size() == 0)": "text:2:5: the Go has no HashSet of Vec<u8>, which Go cannot compare as a key: use Set",
    "fn f():\n    m = HashSet<fn() -> u32>()\n\n    need(m.size() == 0)": "text:2:5: the Go has no HashSet of fn() -> u32, which Go cannot compare as a key: use Set",
    "var HELD = HashMap<(u32, []u8), u32>()\n\nfn f() need(HELD.size() == 0)": "text:3:8: the Go has no HashMap of (u32, []u8), which Go cannot compare as a key: use Map",
    "var HELD = HashSet<(u32, []u8)>()\n\nfn f() need(true)": None,
    "struct Held:\n    of: c.Both\n\n\nvar HELD = Vec<Held>()\n\nfn f() need(HELD.size() == 0)": "text:7:8: the Go has no c.Both, a struct of C's",
    "struct Held:\n    of: HashSet<[]u8>\n\n\nvar HELD = Vec<Held>()\n\nfn f() need(HELD.size() == 0)": "text:7:8: the Go has no HashSet of []u8, which Go cannot compare as a key: use Set",
    "fn f():\n    m = HashMap<u64, u32>()\n\n    m[u64(1)] = u32(2)\n\n    need(m.has(u32(1)))": "text:6:12: the Go has no HashMap lookup of u64 with u32",
    "fn f():\n    m = HashSet<Str>()\n\n    m.add(\"ab\")\n    need(m.has(\"ab\".all()))\n    need(not m.has(Buffer()))": "text:6:16: the Go has no HashSet lookup of Str with Vec<u8>",
    "fn f():\n    m = HashMap<Str, u32>()\n\n    m[\"ab\"] = u32(1)\n\n    need(m.has(\"ab\".all()))\n    m.remove(\"ab\".all())\n    need(m[\"ab\".all()] == null)": None,
}
WRONG_PYTHON = {
    "fn f():\n    n = node(u64(1))\n\n    n.next = n": None,
    "@intrinsic(\"vec.only\")\nfn onlyOf(a: u32, b: u32)\n\n\nfn f() return": "text:2:4: @intrinsic(\"vec.only\") does not match onlyOf(a: u32, b: u32)",
    "@intrinsic(\"map.each\")\nfn eachOf(a: u32)\n\n\nfn f() return": "text:2:4: @intrinsic(\"map.each\") does not match eachOf(a: u32)",
    "fn f() unsafe c.fork()": "text:1:15: the Python has no c.fork: bin/shiton/rt.py is where it would be",
    "fn f():\n    when sk.python and not sk.wasm unsafe c.fork()": "text:2:43: the Python has no c.fork: bin/shiton/rt.py is where it would be",
    "fn f() unsafe:\n    how = c.fork\n\n    need(how() == 0)": "text:2:11: the Python has no c.fork: bin/shiton/rt.py is where it would be",
    "fn f() unsafe need(c.words[0] != null)": "text:1:20: the Python has no c.words: bin/shiton/rt.py is where it would be",
    "fn f():\n    each = fn(put: fn(x: u32) -> bool):\n        _ = put(u32(1))\n\n    each fn(x: u32) -> bool return x > 0": "text:2:12: the Python goes through what yields, and x for x in y: not through a function that is given put",
    "fn f():\n    when not sk.python or sk.go or sk.wasm unsafe c.fork()": None,
    "fn f():\n    n = node(u64(1))\n\n    need(sizeof(Vec<u8>) > n.number)": "text:4:10: the Python does not know how large a Vec<u8> is",
    "fn f():\n    x = u8(1)\n\n    unsafe need(cast<usize>(&x) > 0)": "text:4:17: the Python has no cast of a *mut u8 to a u32",
    "fn f():\n    s = c.stat()\n\n    need(s.st_size == 0)": "text:2:5: the Python has no c.stat, a struct of C's",
    "struct Two:\n    a: u32\n\n\nfn f():\n    row = [2]Two()\n\n    need(row.all().items() != null)": "text:8:20: the Python has no pointer to several Two",
    (
        "fn f():\n"
        "    m = Map<u32, u32>()\n\n"
        "    m.put(u32(1), u32(42))\n"
        "    m.put(u32(2), u32(99))\n\n"
        "    if p = m.find(u32(1)):\n"
        "        *p += 8\n\n"
        "    v1 = m.get(u32(1)) else abort()\n\n"
        "    v2 = m.get(u32(2)) else abort()\n\n"
        "    need(v1 == 50 and v2 == 99 and m.find(u32(3)) == null)\n\n"
        "    v = Vec<u32>()\n\n"
        "    v.fill(u32(4), u32(7))\n"
        "    need(v.size() == 4 and v.room() >= 4 and v[3] == 7)\n\n"
        "    sv1 = Vec<u32>()\n"
        "    sv2 = sv1\n\n"
        "    sv2.pushBack(u32(11))\n"
        "    need(sv1.size() == 0 and sv2.size() == 1 and sv2[0] == 11)\n\n"
        "    sm1 = Map<u32, u32>()\n\n"
        "    sm1.put(u32(0), u32(1))\n\n"
        "    sm2 = sm1\n\n"
        "    sm2.put(u32(1), u32(5))\n\n"
        "    smv1 = sm1.get(u32(1)) else abort()\n\n"
        "    need(sm1.size() == 2 and smv1 == 5)\n"
        "    sm2.clear()\n"
        "    sm2.put(u32(2), u32(6))\n\n"
        "    smv2 = sm1.get(u32(2)) else abort()\n\n"
        "    need(sm1.size() == 1 and smv2 == 6)\n\n"
        "    ev = Vec<u32>()\n"
        "    ov = ?Vec<u32>(ev)\n\n"
        "    if gv = ov:\n"
        "        need(gv.size() == 0)\n"
        "    else abort()\n\n"
        "    it    = Iter<u32>(irange(2, 5))\n"
        "    itSum = u32(0)\n\n"
        "    for x in it:\n"
        "        itSum += x\n\n"
        "    need(itSum == 9)\n\n"
        "    direct = u32(0)\n\n"
        "    it fn(x):\n"
        "        direct += x\n\n"
        "        return x == 3\n\n"
        "    need(direct == 5)\n\n"
        "    empty = Str()\n\n"
        "    need(empty.size() == 0 and empty == \"\")\n\n"
        "    buf = Buffer()\n\n"
        "    buf.append(\"hello\")\n\n"
        "    s1 = Str(buf.all())\n\n"
        "    buf[0] = u8('X')\n\n"
        "    need(s1 == \"hello\" and s1 != \"Xello\" and s1.size() == 5)\n"
        "    need(s1 == \"hello\".all() and \"hello\".all() == s1)\n"
        "    need(s1 != buf.all() and s1.hash() == \"hello\".hash())\n\n"
        "    opt = ?Str()\n\n"
        "    need(opt == null and not opt)\n\n"
        "    opt = \"\"\n\n"
        "    need(opt != null and opt)\n\n"
        "    if g = opt:\n"
        "        need(g.size() == 0 and g == \"\")\n"
        "    else abort()\n\n"
        "    sm = Map<Str, u32>()\n\n"
        "    sm.put(s1, u32(7))\n\n"
        "    sv = sm.get(\"hello\".all()) else abort()\n\n"
        "    need(sm.has(\"hello\".all()) and sv == 7)\n\n"
        "    out = Buffer()\n\n"
        "    out.append(s1)\n"
        "    out.append(\"!\")\n"
        "    need(out.all() == \"hello!\")\n\n"
        "    hm = HashMap<Str, u32>()\n\n"
        "    hm.put(\"a\", u32(1))\n"
        "    hm.put(\"b\", u32(2))\n"
        "    need(hm.size() == 2 and hm.has(\"a\".all()) and not hm.has(\"c\".all()))\n\n"
        "    hv = hm.get(\"a\".all()) else abort()\n\n"
        "    need(hv == 1 and hm.remove(\"a\".all()) and not hm.remove(\"a\".all()))\n"
        "    need(hm.size() == 1 and hm.get(\"a\".all()) == null)\n"
        "    hm.clear()\n"
        "    need(hm.size() == 0)\n\n"
        "    optHm = HashMap<u32, ?u32>()\n\n"
        "    optHm.put(u32(1), null)\n"
        "    optHm.put(u32(2), u32(9))\n"
        "    need(optHm.remove(u32(1)) and not optHm.has(u32(1)) and optHm.size() == 1)\n\n"
        "    nums = [u32(4), u32(1), u32(3), u32(2)]\n"
        "    ord_ = sorted(nums.all())\n\n"
        "    need(all(x > 0 for x in nums) and any(x == 3 for x in nums))\n"
        "    need(sum(nums.all()) == 10 and min(nums.all()).orElse(u32(0)) == 1)\n"
        "    need(max(nums.all()).orElse(u32(0)) == 4)\n"
        "    need(\", \".join(toStr(x) for x in ord_) == \"1, 2, 3, 4\")\n"
        "    need(\"  hi \".strip().replace(\"i\", \"ey\") == \"hey\")"
    ): None,
    # A list is made longer with zeros, of what has some or makes itself; and what the compiler makes is there once.
    "fn f():\n    v = Vec<*u32>()\n\n    v.resize(u32(3))": "text:4:7: resize makes zeros: there is no *u32 of zeros, *u32 is one",
    "fn f():\n    v = Vec<Never>()\n\n    v.resize(u32(3))": "text:2:9: nothing is a Never",
    "fn f():\n    v = Vec<fn() -> u32>()\n\n    v.resize(u32(3))": "text:4:7: resize makes zeros: there is no fn() -> u32 of zeros, fn() -> u32 is one",
    "struct Held:\n    at: *u32\n\n\nfn f():\n    v = Vec<Held>()\n\n    v.resize(u32(3))": "text:8:7: resize makes zeros: there is no Held of zeros, Held.at is *u32",
    "var ONE = u32(1)\n\n\nstruct Held:\n    at: *u32\n\n\nfn construct(h: *mut Held) h.at = &ONE\n\n\nfn f():\n    v = Vec<Held>()\n\n    v.resize(u32(3))": None,
    "@intrinsic(\"str\")\nstruct Text\n\n\nfn f() return": "text:2:8: @intrinsic(\"str\") is already defined",
    "@intrinsic(\"span\")\nstruct Sp<T>\n\n\nfn f() return": "text:2:8: @intrinsic(\"span\") is already defined",
    "@intrinsic(\"mutSpan\")\nstruct Sp<T>\n\n\nfn f() return": "text:2:8: @intrinsic(\"mutSpan\") is already defined",
}
WRONG_WASM = {
    "@entry\nfn start() -> i32 return i32()": "text:2:4: @entry is fn(args: []Str) -> i32",
    "fn main(args: []Str) -> i32 return i32()": "it:1:1: no way in: a program has an @entry fn(args: []Str) -> i32",
    "fn f() return": "it:1:1: no way in: a program has an @entry fn(args: []Str) -> i32",
    "@entry\nfn start(args: []Str) -> i32 return i32()": "<none>:1:1: a wasm is made with @intrinsic(\"gc.new\"), which is of lib/sk",
    "@entry\nfn start(args: []Str) -> i32:\n    when sk.wasm and not sk.go and not sk.python:\n        nobody()\n\n    return i32(args.size())": "text:4:9: no function is named nobody",
}
WRONG_WASM_IN = {
    "fn f():\n    when sk.wasi and sk.wasm and not sk.go unsafe c.getpid()": None,
    "fn f():\n    when not sk.wasm or sk.go or sk.python:\n        nobody()": None,
    "fn f() unsafe c.fork()": None,
    "@intrinsic(\"vec.append\")\nfn appended(a: u32, b: u32)\n\n\nfn f() return": "text:2:4: the compiler makes no @intrinsic(\"vec.append\")",
    "fn f():\n    a = c.in_addr()\n\n    unsafe c.inet_ntoa(a)": "text:4:12: the wasm gives C no c.in_addr itself, only where it is",
}
MAIN = """
fn need(right: bool):
    if not right:
        abort()


@entry
fn startApp(args: []Str) -> i32:
    f()

    return i32(0)
"""


# ---- the style ----


def styles(shiton, compiled):
    """How the two make another of a text, or one does of what it made; and the
    files there are which are not in the style."""
    files = {str(path): path.read_text() for path in sorted(ROOT.glob("*/**/*.sk")) if ".build" not in path.parts}
    texts = [*files.values(), *(spoiled(text, seed) for seed, text in enumerate(files.values())), *(text for text, *_ in test_sk.styles()), *test_sk.WRONG]
    parts = [range(i, len(texts), PARTS) for i in range(PARTS)]

    def every(program, of):
        got = [None] * len(of)

        with ThreadPoolExecutor(PARTS) as pool:
            for part, ends in zip(parts, pool.map(lambda part: test_sk.styled(program, [of[i] for i in part]), parts)):
                for i, end in zip(part, ends):
                    got[i] = end

        return got

    got, python = every([compiled], texts), every(shiton, texts)
    again = every([compiled], [text for text, _ in got])
    failed = ["%s: not in the style" % path for path, end in zip(files, got) if end != (files[path], "")]

    for text, one, other, last in zip(texts, got, python, again):
        failed += differ(one[0], other[0], "as Go: %s" % one[1], "as Python: %s" % other[1]) if one != other else []
        failed += differ(one[0], last[0], "of %r" % text[:60], "of that") if last != one else []

    return len(texts), failed


# ---- the types of a program ----


native = shiton = None
CAN = "to_go", "to_python", "to_wasm", "style", "bind"
FLAGS = [arg for flag in CAN for arg in ("--flag", flag)]


# What some of the programs have in them, which is by the files of these.
EMBEDDED = [
    ROOT / "bin" / "shiton" / "rt.go",
    ROOT / "bin" / "shiton" / "rt.py",
    ROOT / "bin" / "shiton" / "wasi.json",
    ROOT / "tst" / "sk" / "told.bin",
]


def begin(program, compiled, paths):
    """A process that has read the compiler once: each run is a fork of it."""
    global native, shiton
    native, shiton = compiled, {"__name__": "shiton", "paths": paths}
    exec(compile(Path(program).read_text(), program, "exec"), shiton)


def written(texts, where):
    """The files of a program, there: each a text, or a name and a text, or the
    path of a library, which stays where it is."""
    files = [str(of) if isinstance(of, Path) else of[0] if isinstance(of, tuple) else "text %d" % i for i, of in enumerate(texts)]

    for path in EMBEDDED:
        shutil.copyfile(path, Path(where, path.name))

    for path, of in zip(files, texts):
        if not isinstance(of, Path):
            Path(where, path).write_text(of[1] if isinstance(of, tuple) else of)

    return files


def options(flags, paths):
    """What the compiler is told: extra flags and C name manifests."""
    return [*(arg for flag in flags for arg in ("--flag", flag)), *(arg for path in paths for arg in ("--c", path))]


def says(flags, paths, files, where):
    """What the compiler says of it as Python, and its status."""
    pid = os.fork()

    if not pid:
        os.chdir(where)
        said = os.open("said", os.O_CREAT | os.O_WRONLY)
        os.dup2(said, 1)
        os.dup2(said, 2)
        sys.argv = ["shiton", "check", *options(flags, paths), *files]
        shiton["run_"](shiton["main"])
        os._exit(99)

    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), Path(where, "said").read_text()


def differs(program):
    """How the two are not of one mind about a program, or not of right's."""
    flags, with_wasi, texts, name, right = program
    paths = shiton["paths"] if with_wasi else shiton["paths"][1:]

    with tempfile.TemporaryDirectory() as where:
        files = written(texts, where)
        of_python = says(flags, paths, files, where)
        ran = subprocess.run([native, "check", *options(flags, paths), *files], cwd=where, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        of_go = ran.returncode, ran.stdout + ran.stderr

    good = of_go == (0, "") if right or not of_go[1] else of_go[0] == 1 and re.match(r"[\w. ]+:\d+:\d+: ", of_go[1])
    return "" if good and of_go == of_python else "---\n%s\n  as Go, with status %d: %s\n  as Python, with status %d: %s" % (name, *of_go, *of_python)


def another(texts, at, of):
    """A program with one word of a file another one, or gone, or with none of
    one line: wrong, mostly."""
    lines = texts[at].split("\n")
    i = of.choice([i for i, line in enumerate(lines) if WORD.search(line) and not line.lstrip().startswith("//")])
    near = [word[0] for word in WORD.finditer("\n".join(lines[max(0, i - 25):i + 25]))]
    word, how = of.choice(list(WORD.finditer(lines[i]))), of.random()
    alike = [x for x in near if x[0].isalpha() == word[0][0].isalpha() and x != word[0]]
    by = "" if how < 0.15 else of.choice(alike if how < 0.7 and alike else near)
    line = lines[i][:word.start()] + by + lines[i][word.end():] if how < 0.85 else ""

    lines[i] = line
    return [*texts[:at], "\n".join(lines), *texts[at + 1:]], "%s: line %d: %s" % (at, i + 1, line)


def ours():
    """The programs there are here, and the files of each that are its own: the
    library is the rest of it."""
    tests = ROOT / "tst" / "sk"

    yield "run.sk", ("wasi",), [tests / "common.sk", tests / "run.sk", tests / "shapes.sk"]
    yield "ragel", ("wasi",), sorted((ROOT / "bin" / "ragel").glob("*.sk"))
    yield "shiton", (*CAN, "wasi"), sorted((ROOT / "bin" / "shiton").glob("*.sk"))


def our(name, library):
    """One of them: the library, and the texts of its own files."""
    ((_, _, paths),) = [of for of in ours() if of[0] == name]
    return [library, *(path.read_text() for path in paths)]


def programs(library):
    of = random.Random(1)

    for name, flags, paths in ours():
        texts, own = [library, *(path.read_text() for path in paths)], range(1, len(paths) + 1)
        yield flags, True, texts, name, True

        for _ in range(3):
            wrong, what = another(texts, of.choice(own), of)
            yield flags, True, wrong, "%s, %s" % (name, what), False

    for wrong, flags, with_wasi, library, common in (
        (test_sk.WRONG, ("wasi",), True, [library], test_sk.COMMON),
        (test_sk.ALONE, (), False, [], test_sk.MAIN),
    ):
        others = [*library, ("common", common)]

        for text in wrong:
            yield flags, with_wasi, [*others, ("text", text + "\n")], text, False


# ---- what it makes ----


def of_c():
    """How what a runtime has of WASI is not what wasi.json says of it."""
    wasi = json.loads((ROOT / "bin" / "shiton" / "wasi.json").read_text())
    said_fn = {
        name for name, spec in wasi["functions"].items()
        if spec.get("module") == "wasi_snapshot_preview1" and not name.startswith(("args_", "environ_"))
    }
    said_st = set(wasi["structs"])
    failed = []
    for path in ("shiton/rt.go", "shiton/rt.py"):
        text = (ROOT / "bin" / path).read_text()
        has_fn = set(re.findall(r"^(?:func|def) c__(\w+)\(", text, re.M))
        has_st = set(re.findall(r"^(?:type|class) c__(\w+)[ (]", text, re.M))
        if has_fn != said_fn:
            failed.append("%s and wasi.json functions: not in both are %s" % (path, ", ".join(sorted(said_fn ^ has_fn))))
        if has_st != said_st:
            failed.append("%s and wasi.json structs: not in both are %s" % (path, ", ".join(sorted(said_st ^ has_st))))
    return failed


def made(program, paths, library):
    """How what the Go, the Python and the wasm have not is not what they are to
    have not. A f() is called by the main of these, or a wasm is of its own."""
    common = test_sk.COMMON[:test_sk.COMMON.index("@entry")]
    ((common, _),) = test_sk.styled([program], [common + MAIN])
    others = [library, ("common", common)]
    ((wasm_str, _),) = test_sk.styled(
        [program],
        [test_sk.MAIN + "\n@intrinsic(\"span\")\nstruct Span<T>:\n    ptr: ?*T\n    len: usize\n"],
    )
    cases = [
        (flags, c_paths, first, output, text, want)
        for of, flags, c_paths, first, output in (
            (WRONG_GO, ("wasi",), paths, others, "it.go"),
            (WRONG_PYTHON, ("wasi",), paths, others, "it.py"),
            (WRONG_WASM, (), paths[1:], [("common", wasm_str)], "it.wasm"),
            (WRONG_WASM_IN, ("wasi",), paths, others, "it.wasm"),
        )
        for text, want in of.items()
    ]

    def wrong(case):
        flags, c_paths, first, output, text, want = case

        with tempfile.TemporaryDirectory() as where:
            files = written([*first, ("text", text + "\n")], where)
            got = subprocess.run([program, "cc", "--name", "it", *options(flags, c_paths), "-o", output, *files], cwd=where, stdin=subprocess.DEVNULL, capture_output=True, text=True)

            if (got.returncode, got.stderr) != (bool(want), want + "\n" if want else "") or got.stdout or Path(where, output).exists() == bool(want):
                return "---\n%s\n  as %s, want: %s\n  says, with status %d: %s" % (text, output, want, got.returncode, got.stderr)

            if not want and output == "it.py":
                ran = subprocess.run([sys.executable, "-B", "it.py"], cwd=where, stdin=subprocess.DEVNULL, capture_output=True, text=True)

                if ran.returncode or ran.stdout or ran.stderr:
                    return "---\n%s\n  running it.py: status %d: %s%s" % (text, ran.returncode, ran.stdout, ran.stderr)

        return ""

    # Each is a program of its own, in a place of its own: they go side by side.
    with ThreadPoolExecutor(PARTS) as pool:
        return [said for said in pool.map(wrong, cases) if said]


def fewer(compiled, seed, library):
    """How the compiler is no program when it is to do less; and how the seed,
    which looks at no style and has no wasm, does not make of it what the compiler
    does."""
    failed = []

    def run(where, *args):
        got = subprocess.run(args, cwd=where, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        return got.returncode, got.stdout + got.stderr

    with tempfile.TemporaryDirectory() as where:
        files = written(our("shiton", library), where)

        def check(some):
            return some, run(where, compiled, "check", *(arg for flag in some for arg in ("--flag", flag)), *files)

        def make(output, *program):
            return run(where, *program, "cc", "--name", "shiton", "--flag", "to_go", "-o", output, *files)

        with ThreadPoolExecutor(PARTS) as pool:
            slow, fast = pool.submit(make, "seed.go", sys.executable, "-B", seed), pool.submit(make, "it.go", compiled)
            failed += ["--flag %s: status %d: %s" % (" --flag ".join(some), *got) for some, got in pool.map(check, (some for n in range(len(CAN) + 1) for some in itertools.combinations(CAN, n))) if got != (0, "")]
            ends = slow.result(), fast.result()

        failed += ["a shiton.go, status %d: %s" % end for end in ends if end != (0, "")] or differ(Path(where, "seed.go").read_text(), Path(where, "it.go").read_text(), "by the seed", "by the compiler")
        Path(where, "str_host").write_text("// sk:build go or python\n@intrinsic(\"str\")\n@zero\nstruct Str\n@intrinsic(\"span\")\n@zero\nstruct Span<T>\n")
        Path(where, "str_wasm").write_text("// sk:build not go and not python\n@intrinsic(\"fam\")\n@zero\nstruct Fam<S, T>\nstruct StrHead:\n    count: usize\n@intrinsic(\"str\")\nstruct Str:\n    data: Fam<StrHead, u8>\n@intrinsic(\"span\")\nstruct Span<T>:\n    ptr: ?*T\n    len: usize\n")
        Path(where, "loose").write_text("@entry\nfn startApp(args:[]Str)->i32 return i32()\n")
        want = {
            "it.go": (0, ""),
            "it.py": (1, "it.py: this compiler has no such output\n"),
            "it.wasm": (1, "it.wasm: this compiler has no such output\n"),
        }
        failed += ["the seed, -o %s: %d, %s" % (output, *got) for output, end in want.items() if (got := run(where, sys.executable, "-B", seed, "cc", "--name", "it", "-o", output, "str_host", "str_wasm", "loose")) != end]

    return failed


def alike(of_python, compiled, library):
    """How the wasm the Python makes of a program is not that the Go does."""
    with tempfile.TemporaryDirectory() as where:
        files = written(our("run.sk", library), where)

        def make(output, *program):
            got = subprocess.run([*program, "cc", "--name", "it", "-o", output, *files], cwd=where, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            return ["%s of run.sk: status %d: %s" % (output, got.returncode, got.stdout + got.stderr)] if got.returncode or got.stdout + got.stderr else []

        with ThreadPoolExecutor(PARTS) as pool:
            ends = pool.submit(make, "python.wasm", sys.executable, "-B", of_python), pool.submit(make, "go.wasm", compiled)
            wrong = [said for end in ends for said in end.result()]

        return wrong or ["the wasm of run.sk as Python and as Go are two"] * (Path(where, "python.wasm").read_bytes() != Path(where, "go.wasm").read_bytes())


def itself(before, after):
    """How the Go of the compiler is another when it is made by itself."""
    return differ(Path(before).read_text(), Path(after).read_text(), before, after)


def differ(of, again, name, another_):
    return ["\n".join([*difflib.unified_diff(of.split("\n"), again.split("\n"), name, another_, lineterm="", n=0)][:40])] if of != again else []


def archives(compiled, of_python, seed, paths, parse_scans):
    """shiton ar and shiton cc with .a libraries: deterministic archives across
    Go and Python, style checks at ar time (not re-checked in cc), embedded
    assets inside .a, bundled C names (--c in ar), deduplication, default
    output stem --name, and corrupt/invalid archive errors."""
    failed = []
    core = [*sorted((ROOT / "lib" / "sk").glob("*.sk")), *(Path(p) for p in parse_scans)]

    def run(where, *args):
        got = subprocess.run(args, cwd=where, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        return got.returncode, got.stdout, got.stderr

    with tempfile.TemporaryDirectory() as where:
        w = Path(where)
        # 1. ar in Go and Python produces byte-identical libsk.a; ar -t lists entries.
        r1 = run(where, compiled, "ar", "-o", "libsk_go.a", *(str(p) for p in core))
        r2 = run(where, sys.executable, "-B", of_python, "ar", "-o", "libsk_py.a", *(str(p) for p in reversed(core)))

        if r1 != (0, "", "") or r2 != (0, "", ""):
            return ["ar libsk.a failed: go=%r py=%r" % (r1, r2)]

        if (w / "libsk_go.a").read_bytes() != (w / "libsk_py.a").read_bytes():
            failed.append("libsk.a differs between Go and Python (or input order)")

        listed = run(where, compiled, "ar", "-t", "libsk_go.a")

        if listed[0] or listed[2] or "src\tio.sk\n" not in listed[1]:
            failed.append("ar -t libsk.a unexpected: %r" % (listed,))

        # 2. Default WASI cc with libsk.a matches raw sources; bundled --c in .a matches explicit --c.
        app = w / "app.sk"
        app.write_text("@entry\nfn main(args: []Str) -> i32:\n    _ = args\n\n    return i32(0)\n")
        c_ar = run(where, compiled, "cc", "-o", "app.wasm", "libsk_go.a", "libsk_go.a", "app.sk")
        c_raw = run(where, compiled, "cc", "-o", "raw.wasm", "--name", "app", *(str(p) for p in core), "app.sk")

        if c_ar != (0, "", "") or c_raw != (0, "", ""):
            failed.append("cc with .a failed: ar=%r raw=%r" % (c_ar, c_raw))
        elif (w / "app.wasm").read_bytes() != (w / "raw.wasm").read_bytes():
            failed.append("cc wasm with libsk.a differs from raw sources")

        rk = run(where, compiled, "ar", "-o", "libmock.a", "--c", paths[1])

        if rk != (0, "", ""):
            return ["ar libmock.a failed: %r" % (rk,)]

        app_c = w / "app_c.sk"
        app_c.write_text("@entry\nfn main(args: []Str) -> i32:\n    _ = args\n\n    unsafe:\n        return c.abs(i32(-3)) - 3\n")
        cc_ar = run(where, compiled, "cc", "-o", "app_c.wasm", "--flag", "wasi", "--c", paths[0], "libmock.a", "libsk_go.a", "app_c.sk")
        cc_raw = run(where, compiled, "cc", "-o", "raw_c.wasm", "--name", "app_c", "--flag", "wasi", "--c", paths[0], "--c", paths[1], *(str(p) for p in core), "app_c.sk")

        if cc_ar != (0, "", "") or cc_raw != (0, "", ""):
            failed.append("cc with --c .a failed: ar=%r raw=%r" % (cc_ar, cc_raw))
        elif (w / "app_c.wasm").read_bytes() != (w / "raw_c.wasm").read_bytes():
            failed.append("cc wasm with libmock.a differs from explicit --c")

        # 3. Embedded asset inside .a works even after original files are deleted.
        sub = w / "sub"
        sub.mkdir()
        (sub / "blob.bin").write_bytes(b"hello-ar")
        (sub / "mod.sk").write_text("const BLOB = embed(\"blob.bin\")\n\nfn blobSize() -> usize return BLOB.size()\n")
        ra = run(where, compiled, "ar", "-o", "libmod.a", "sub/mod.sk", "sub/blob.bin")

        if ra != (0, "", ""):
            failed.append("ar libmod.a failed: %r" % (ra,))

        shutil.rmtree(sub)
        use_mod = w / "use_mod.sk"
        use_mod.write_text("@entry\nfn main(args: []Str) -> i32:\n    _ = args\n\n    return i32(blobSize() - 8)\n")
        cm = run(where, compiled, "cc", "-o", "use_mod.py", "libsk_go.a", "libmod.a", "use_mod.sk")

        if cm != (0, "", ""):
            failed.append("cc with asset .a failed: %r" % (cm,))
        else:
            rm = run(where, sys.executable, "-B", "use_mod.py")

            if rm != (0, "", ""):
                failed.append("running use_mod.py failed: %r" % (rm,))

        # 4. ar enforces style on .sk files; cc does not re-check style inside .a.
        bad = w / "bad.sk"
        bad.write_text("fn looseHelper() -> u32 return u32(1)  + 2\n")
        rb = run(where, compiled, "ar", "-o", "bad.a", "bad.sk")

        if rb[0] != 1 or "shiton fmt writes it" not in rb[2] or (w / "bad.a").exists():
            failed.append("ar should reject unstyled .sk: %r" % (rb,))

        # Seed (built without style) can pack bad.sk; full compiler cc accepts it in .a.
        rs = run(where, sys.executable, "-B", seed, "ar", "-o", "loose.a", "bad.sk")
        caller = w / "caller.sk"
        caller.write_text("@entry\nfn main(args: []Str) -> i32:\n    _ = args\n\n    return i32(looseHelper() - 3)\n")
        cc_loose = run(where, compiled, "cc", "-o", "caller.py", "libsk_go.a", "loose.a", "caller.sk")

        if rs != (0, "", "") or cc_loose != (0, "", ""):
            failed.append("cc should not re-check style inside .a: seed=%r cc=%r" % (rs, cc_loose))

        # 5. Error handling: bad magic, missing -o in cc, duplicate entry in ar.
        (w / "corrupt.a").write_bytes(b"NOPE12345678")
        rc = run(where, compiled, "cc", "-o", "x.py", "corrupt.a")

        if rc[0] != 1 or "not a shiton archive" not in rc[2]:
            failed.append("cc corrupt.a unexpected: %r" % (rc,))

        rno = run(where, compiled, "cc", "app.sk")

        if rno[0] != 1 or "missing -o OUT" not in rno[2]:
            failed.append("cc without -o unexpected: %r" % (rno,))

        rdup = run(where, compiled, "ar", "-o", "dup.a", "app.sk", "./app.sk")

        if rdup[0] != 1 or "duplicate archive entry" not in rdup[2]:
            failed.append("ar duplicate entry unexpected: %r" % (rdup,))

    return failed


def binds(compiled, of_python):
    """shiton bind produces the same names.json as Go and as Python, both from
    a directory and from an uncompressed PAX include.tar archive."""
    clang = shutil.which("clang")

    if not clang:
        return ["clang is not on PATH"]

    want = (ROOT / "tst" / "sk" / "c" / "names.json").read_text()
    sys_dir = str(ROOT / "tst" / "sk" / "sys")
    c_dir = ROOT / "tst" / "sk" / "c"
    failed = []

    with tempfile.TemporaryDirectory() as where:
        w = Path(where)
        tar_path = w / "include.tar"

        with tarfile.open(tar_path, "w", format=tarfile.PAX_FORMAT) as tf:
            for p in sorted((c_dir / "include").rglob("*")):
                tf.add(p, arcname=str(p.relative_to(c_dir)))

        for label, cmd, of_arg in (
            ("go/dir", [compiled], str(c_dir)),
            ("go/tar", [compiled], str(tar_path)),
            ("py/dir", [sys.executable, "-B", of_python], str(c_dir)),
            ("py/tar", [sys.executable, "-B", of_python], str(tar_path)),
        ):
            out = w / (label.replace("/", "_") + ".json")
            got = subprocess.run(
                [*cmd, "bind", clang, str(out), sys_dir, "--of", of_arg, "odd.h"],
                stdin=subprocess.DEVNULL, capture_output=True, text=True,
            )

            if got.returncode != 0:
                failed.append("bind %s failed (%d): %s" % (label, got.returncode, got.stdout + got.stderr))
            elif (got_text := out.read_text()) != want:
                failed += differ(want, got_text, "tst/sk/c/names.json", "bind " + label)

    return failed


def host_ops(compiled, library):
    """Host OS intrinsics (getEnv, exists, readDir, readFile, writeFile,
    tempDir, mkdirAll, fsIsDir, removeAll) match on Go and Python."""
    prog = """@entry
fn main(args: []Str) -> i32:
    _ = args

    v1 = getEnv("SHITON_TEST_ENV") else:
        return i32(1)

    if v1 != "hello":
        return i32(2)

    v2 = getEnv("SHITON_TEST_EMPTY") else:
        return i32(3)

    if v2 != "":
        return i32(4)

    if getEnv("SHITON_TEST_ABSENT") != null:
        return i32(5)

    dir = tempDir("sk_host_") else:
        return i32(6)

    defer:
        removeAll(dir) else:
            _ = 0

    if not exists(dir) or not fsIsDir(dir):
        return i32(7)

    sub = pathJoin(dir, "sub")

    mkdirAll(sub) else:
        return i32(8)

    f1 = pathJoin(dir, "b.txt")
    f2 = pathJoin(dir, "a.txt")

    writeFile(f1, "beta".all()) else:
        return i32(9)

    writeFile(f2, "alpha".all()) else:
        return i32(10)

    if not exists(f1) or fsIsDir(f1) or exists(pathJoin(dir, "nope")):
        return i32(11)

    got = readFile(f2) else:
        return i32(12)

    if got.all() != "alpha":
        return i32(13)

    names = readDir(dir) else:
        return i32(14)

    if (
        names.size() != 3
        or names[0] != "a.txt"
        or names[1] != "b.txt"
        or names[2] != "sub"
    ):
        return i32(15)

    return i32(0)
"""
    lib = [str(library)]
    failed = []
    env = dict(os.environ, SHITON_TEST_ENV="hello", SHITON_TEST_EMPTY="")
    env.pop("SHITON_TEST_ABSENT", None)

    with tempfile.TemporaryDirectory() as where:
        w = Path(where)
        src = w / "host_ops.sk"
        src.write_text(prog)

        for out_name in ("host_ops.py", "host_ops.go"):
            rc = subprocess.run(
                [compiled, "cc", "-o", out_name, *lib, str(src)],
                cwd=where, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            )

            if rc.returncode != 0:
                return ["host_ops %s compile (%d): %s" % (out_name, rc.returncode, rc.stdout + rc.stderr)]

        go_bin = w / "host_ops_go"
        gb = subprocess.run(["go", "build", "-o", str(go_bin), "host_ops.go"], cwd=where, capture_output=True, text=True)

        if gb.returncode != 0:
            return ["host_ops go build: %s" % gb.stderr]

        for label, cmd in (("py", [sys.executable, "-B", str(w / "host_ops.py")]), ("go", [str(go_bin)])):
            res = subprocess.run(cmd, cwd=where, env=env, capture_output=True, text=True)

            if res.returncode != 0:
                failed.append("host_ops %s failed (%d): %s" % (label, res.returncode, res.stdout + res.stderr))

    return failed


def main():
    if sys.argv[1:2] == ["alike"] and len(sys.argv) == 5:
        of_python, compiled, library = map(os.path.abspath, sys.argv[2:])
        failed = alike(of_python, compiled, Path(library))
        print("\n".join(failed), end="\n" * bool(failed))
        print("the wasm of tst/sk/run.sk, the same as Python and as Go: %s" % ("failed" if failed else "OK"))
        sys.exit(bool(failed))

    if sys.argv[1:2] == ["runs"] and len(sys.argv) == 3:
        ends = test_sk.here(test_sk.RUNS, os.path.abspath(sys.argv[2]))
        failed = [said for case, end in zip(test_sk.RUNS.values(), ends) if (said := test_sk.unlike(*case, *end))]
        print("\n".join(failed), end="\n" * bool(failed))
        print("%d runs of tst/sk/run.sk by way of Go: %s" % (len(test_sk.RUNS), "%d failed" % len(failed) if failed else "OK"))
        sys.exit(bool(failed))

    if len(sys.argv) != 12:
        raise SystemExit(__doc__)

    of_python, seed, compiled, before, after, wasi, mock_c, names_c, json_scan, toml_scan, library = map(os.path.abspath, sys.argv[1:])
    paths = [wasi, mock_c, names_c]
    parse_scans = (json_scan, toml_scan)
    library = Path(library)
    all_ = list(programs(library))

    # Each part waits for programs of its own, so they go side by side: fewer is one program of Python's for more than half a minute.
    with ProcessPoolExecutor(PARTS, initializer=begin, initargs=(of_python, compiled, paths)) as pool, ThreadPoolExecutor(PARTS) as side:
        ends = pool.map(differs, all_)
        parts = [side.submit(*part) for part in ((itself, before, after), (of_c,), (made, compiled, paths, library), (fewer, compiled, seed, library), (archives, compiled, of_python, seed, paths, parse_scans), (binds, compiled, of_python), (host_ops, compiled, library))]
        styled = side.submit(styles, [sys.executable, "-B", of_python], compiled)
        failed = [said for part in parts for said in part.result()]
        texts, wrong = styled.result()
        failed += [*wrong, *(text for text in ends if text)]

    print("\n".join(failed[:400]), end="\n" * bool(failed))
    print("%d texts and %d programs, the same as Python and as Go: %s" % (texts, len(all_), "%d failed" % len(failed) if failed else "OK"))
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
