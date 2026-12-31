#!/usr/bin/env python3
"""A program that is all there is, as wasm: no library, and what a wasm is made
with is in the program. With one of those away it is not made, and the compiler
says which.
"""
import tempfile
from pathlib import Path

import run

# What a wasm is made with, by the name of each: a program is all of them, and
# a main after.
PARTS = {
    "types": """
@intrinsic("span")
struct Span<T>:
    ptr: ?*T
    len: usize


@intrinsic("mutSpan")
struct MutSpan<T>:
    ptr: ?*mut T
    len: usize


@intrinsic("fam")
@zero
struct Fam<S, T>


struct StrHead:
    count: usize


@intrinsic("str")
struct Str:
    data: Fam<StrHead, u8>


@intrinsic("cmp")
fn compare(a: u32, b: u32) -> i32


@intrinsic("eq")
fn same(a: u32, b: u32) -> bool


struct Kept:
    map:  usize
    size: usize


struct KeptMap:
    each:  usize
    count: usize


struct KeptFrame:
    map:  usize
    last: usize
""",
    "gc.heap": """
struct Heap:
    top:   usize
    end:   usize
    stack: usize
    limit: usize
    roots: usize
    items: usize
    count: usize
    errno: i32


@intrinsic("gc.heap")
var KEPT_HEAP = Heap()
""",
    "gc.new": """
@intrinsic("gc.new")
@unsafe
fn newKept(size: usize, map: ?*u8) -> *mut Kept:
    made = c.gc_new(size, map) else:
        c.proc_exit(70)

    return cast<*mut Kept>(made)
""",
    "gc.more": """
@intrinsic("gc.more")
@unsafe
fn moreKept(size: usize, map: ?*u8) -> *mut Kept:
    made = c.gc_new(size, map) else:
        c.proc_exit(70)

    return cast<*mut Kept>(made)
""",
    "gc.pushed": """
@intrinsic("gc.pushed")
@unsafe
fn pushed(map: *KeptMap) -> *mut u8:
    last = KEPT_HEAP.stack

    if KEPT_HEAP.limit + map.each > last:
        c.gc_room(cast<*mut u8>(&KEPT_HEAP), map.each)

    at = KEPT_HEAP.stack - map.each

    *cast<*mut KeptFrame>(at) = KeptFrame(cast<usize>(map), last)
    KEPT_HEAP.stack           = at

    return cast<*mut u8>(at)
""",
    "gc.marked": """
@intrinsic("gc.marked")
@unsafe
fn marked(to: *u8, size: usize):
    if size:
        *cast<*mut u8>(cast<usize>(to) >> 12 & 0xffff) = 1
""",
    "gc.room": """
@intrinsic("gc.room")
@unsafe
fn moreRoom(size: usize) c.gc_room(cast<*mut u8>(&KEPT_HEAP), size)
""",
    "trap.notFits": """
@intrinsic("trap.notFits")
fn notFits() -> Never unsafe c.proc_exit(71)
""",
    "rt.started": """
@intrinsic("rt.started")
fn started() -> []Str:
    unsafe c.gc_room(cast<*mut u8>(&KEPT_HEAP), 0)

    return Span<Str>(null, 0)
""",
    "rt.ended": """
@intrinsic("rt.ended")
fn ended_(status: i32) unsafe c.proc_exit(status)
""",
}

MAIN = """
@entry
fn main(args: []Str) -> i32:
    return i32(args.len)
"""

# What new made is a pointer of a kind of its own, and is as any other where it
# is asked for as a number; and a pointer of a number that is known is known.
# A place in what new made is there when that is: it is not asked for again.
KEPT = """
fn sizeOf(k: ?*Kept) -> usize:
    if x = k:
        q = ?*usize(&x.size)

        if y = q:
            return *y

    return 0


@entry
fn main(args: []Str) -> i32:
    unsafe:
        made = newKept(8, null)
        at   = cast<*mut u8>(cast<usize>(made))

        *at = 1

        if cast<?*u8>(usize(0)) or cast<?*u8>(?*Kept()):
            return 1

        made.size = 5

        if sizeOf(made) != 5 or sizeOf(null) != 0:
            return 2

        return i32(args.len) + i32(*at) - 1
"""

# Whether two are the same letters, said by the program as the library says it:
# with @intrinsic, which is that it is so of their bytes.
SAME = """
var TEXT = "abcde"


@intrinsic("trap.outside")
fn outside(i: u32, n: u32) -> Never:
    unsafe c.proc_exit(72 + i32(i & n & 0))


@intrinsic("fam.head")
fn head(f: *Fam<S, T>) -> ?*S


@intrinsic("fam.items")
@unsafe
fn items(f: *Fam<S, T>, h: *S, count: usize) -> []T


fn all(s: Str) -> []u8:
    if h = s.data.head() unsafe:
        return s.data.items(h, h.count)

    return Span<u8>(null, 0)


@intrinsic("span.same")
fn same(a: []u8, b: []u8) -> bool:
    if a.len != b.len:
        return false

    i = usize(0)

    while i < a.len:
        if u32(a[i]) != u32(b[i]):
            return false

        i += 1

    return true


@intrinsic("str.same")
fn same(a: Str, b: Str) -> bool return same(all(a), all(b))


@entry
fn main(args: []Str) -> i32:
    if not same(TEXT, "abcde") or same(TEXT, "abcdf") or same(TEXT, "abcd"):
        return 3

    if not same(all(TEXT), all("abcde")) or same(all(TEXT), all("abcdx")):
        return 4

    return i32(args.len)
"""

# What ends a program may be where something is collected, and makes nothing.
MAKES = """
@intrinsic("trap.notFits")
fn notFits() -> Never:
    held = &Kept(0, 71)

    unsafe c.proc_exit(i32(held.size))
"""

# What a program of the parts is made with, when it does more than that.
MORE = {
    "trap.byZero": """
@entry
fn main(args: []Str) -> i32:
    return i32(7 / (args.len + 1)) - 7
""",
    "math.mulU64": """
@entry
fn main(args: []Str) -> i32:
    n = u64(args.len) + 3

    return i32(n * n) - 9
""",
    "math.mulI64": """
@entry
fn main(args: []Str) -> i32:
    n = i64(args.len) - 3

    return i32(n * n) - 9
""",
    "trap.insidePart": """
@intrinsic("copy")
fn copy(to: []mut T, from: []T)


@entry
fn main(args: []Str) -> i32:
    a = [u8(1), 2]
    b = [2]u8()

    copy(MutSpan(&b[0], 2), Span(&a[0], 2))

    return i32(b[1]) - 2 + i32(args.len)
""",
}

# What is pushed, by one that looks at no field of the heap.
PUSHED = """
@intrinsic("gc.pushed")
@unsafe
fn pushed(map: *KeptMap) -> *mut u8 return cast<*mut u8>(cast<usize>(map))
"""


# A program that says something else of what a text is, or nothing: what the compiler says of each.
FAM = """
@intrinsic("fam")
@zero
struct Fam<S, T>


struct StrHead:
    count: %s
"""
TEXT = """

@intrinsic("str")
struct Str:
    data: %s


fn text() -> Str return "x"
"""
ONE_FIELD = 'text.sk:%d:8: @intrinsic("str") has one field of Fam<H, u8> with H = usize\n'
LONE = (
    ("an entry with no text at all", "@entry\nfn main() -> i32 return 0\n", "text.sk:2:4: @entry is fn(args: []Str) -> i32\n"),
    ("a text of two fields", FAM % "usize" + TEXT % "Fam<StrHead, u8>\n    more: u32", ONE_FIELD % 11),
    ("a text of a number", FAM % "usize" + TEXT % "u32", ONE_FIELD % 11),
    ("a text of wider letters", FAM % "usize" + TEXT % "Fam<StrHead, u16>", ONE_FIELD % 11),
    ("a text with a number before it", FAM % "usize" + TEXT % "Fam<u32, u8>", ONE_FIELD % 11),
    ("a text with two fields before it", FAM % "usize\n    more: u32" + TEXT % "Fam<StrHead, u8>", ONE_FIELD % 12),
    ("a text with a wider count", FAM % "u64" + TEXT % "Fam<StrHead, u8>", ONE_FIELD % 11),
)


def made(args, where, text):
    """A program of the text as wasm, made there: its status, what was said, and the wasm."""
    wasm = Path(where, "text.wasm")

    Path(where, "text.sk").write_text(text.lstrip("\n"))
    run.run_cmd([args.shiton, "fmt", "text.sk"], cwd=where)

    got = run.run_cmd([args.shiton, "cc", "--c", args.wasi, "-o", wasm, "text.sk"], cwd=where)

    return got.returncode, (got.stdout + got.stderr).decode(), wasm


def program(without=(), main=MAIN, **other):
    """The parts, some of them away or another, and a main."""
    parts = [other.get(name, text) for name, text in PARTS.items() if name not in without]

    return "\n".join(part.strip("\n") + "\n\n" for part in [*parts, main]).rstrip("\n") + "\n"


def none_of(name):
    return '<none>:1:1: a wasm is made with @intrinsic("%s"), which is of lib/sk\n' % name


def main():
    args = run.parse_args()
    failed = []

    for name in ("shiton", "wasi", "skrun"):
        setattr(args, name, str(Path(getattr(args, name)).resolve()))

    def wrong(what, text, want):
        status, said, _ = made(args, where, text)

        if (status, said) != (1, want):
            failed.append("%s\n  want: %s  says, with status %d: %s" % (what, want, status, said))

    with tempfile.TemporaryDirectory() as where:
        for main_ in (MAIN, KEPT, SAME):
            status, said, wasm = made(args, where, program(main=main_))

            if status or said:
                failed.append("the program that is all there is, is not made: %s" % said)
            else:
                for how in ([], ["-chaos"]):
                    ran = run.run_cmd([args.skrun, *how, wasm])

                    if ran.returncode or ran.stdout or ran.stderr:
                        failed.append("the program that is all there is, %s: %d, %r, %r" % (how, ran.returncode, ran.stdout, ran.stderr))

        heap = PARTS["gc.heap"]

        for name in PARTS:
            if name == "gc.heap":
                wrong("with no gc.heap", program(**{name: heap.replace('@intrinsic("gc.heap")\n', "")}), none_of(name))
            elif name != "types":
                wrong("with no %s" % name, program(without=[name]), none_of(name))

        for name, main_ in MORE.items():
            wrong("with no %s" % name, program(main=main_), none_of(name))

        wrong(
            "an end that makes something",
            program(**{"trap.notFits": MAKES}),
            "<none>:1:1: the end of a program makes nothing\n",
        )

        for what, text, want in LONE:
            wrong(what, text, want)

        for field in ("stack", "limit", "roots"):
            other = {"gc.heap": heap.replace("    %s: usize\n" % field, "    %s_: usize\n" % field), "gc.pushed": PUSHED}

            wrong("a heap of no %s" % field, program(**other), none_of(field))

    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    main()
