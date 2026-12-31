#!/usr/bin/env python3
"""What a host gives a program as C's, in the wasm: functions of WASI under
other names, so that the program is run, its variables, and a struct of bits.
And what the wasm has none of.
"""
import tempfile
from pathlib import Path

import run

# The functions are WASI's: one that takes any arguments is given where they
# are, last; an "import" is a number put before an argument, which the host
# takes and C does not say.
HOST = """{
"consts": {
"FAILED": [["*mut", "u8"], 4294967295],
"LIMIT": ["i32", 100],
"NOTHING": [["*mut", "u8"], 0]
},
"values": {
},
"functions": {
"out": {"params": [["fd", "i32"], ["iovs", ["*", ["struct", "wasi_ciovec"]]], ["count", "u32"]], "result": "i32", "variadic": true, "module": "wasi_snapshot_preview1", "symbol": "fd_write"},
"put": {"params": [["fd", "i32"], ["iovs", ["*", ["struct", "wasi_ciovec"]]], ["wrote", ["*mut", "u32"]]], "result": "i32", "import": [[2, 1]], "module": "wasi_snapshot_preview1", "symbol": "fd_write"},
"res": {"params": [["id", "u32"]], "result": "i32", "variadic": true, "module": "wasi_snapshot_preview1", "symbol": "clock_res_get"},
"fill": {"params": [["to", ["*mut", "u8"]]], "result": "i32", "import": [[1, 8]], "module": "wasi_snapshot_preview1", "symbol": "random_get"},
"pause": {"params": [], "result": "i32", "module": "wasi_snapshot_preview1", "symbol": "sched_yield"},
"quit": {"params": [["code", "i32"]], "result": "void", "never": true, "module": "wasi_snapshot_preview1", "symbol": "proc_exit"},
"halved": {"params": [["n", "i32"]], "result": ["struct", "Head"], "module": "host"},
"memcpy": {"params": [["to", ["*mut", "u8"]], ["from", ["*", "u8"]], ["size", "u32"]], "result": ["*mut", "u8"], "module": "env"},
"memset": {"params": [["to", ["*mut", "u8"]], ["byte", "i32"], ["size", "u32"]], "result": "void", "module": "env"},
"strlen": {"params": [["text", ["*", "char"]]], "result": "u32", "module": "env"},
"nowhere": {"params": [], "result": "i32"},
"told": {"params": [["to", ["*mut", "u8"]]], "result": "i32", "import": [[0, 16]]}
},
"vars": {
"tally": "i32",
"texts": ["[]", 4, ["*", "char"]]
},
"structs": {
"Either": {"size": 8, "align": 4, "fields": [["i", "i32", 0], ["p", ["*", "u8"], 0], ["f", "f32", 4]]},
"Named": {"size": 4, "align": 4, "fields": [["size", "u32", 0], ["name", ["[]", 0, "char"], 4]]},
"Head": {"size": 16, "align": 8, "fields": [["id", "u32", 0, 16], ["flag", "u32", 16, 1], ["level", "i32", 17, 5], ["wide", "u64", 64, 40], ["far", "i64", 104, 20]]},
"Reals": {"size": 24, "align": 8, "fields": [["x", "f64", 0], ["y", "f64", 8], ["s", "f32", 16]]}
},
"opaque": [
],
"types": {
"pauser": ["*mut", ["fn", [], "i32"]],
"real": "f64",
"small": "f32"
},
"absent": {
}
}
"""

PROGRAM = """
const NONE  = c.NOTHING
const WORDS = [u8('a'), u8('b'), u8('c'), u8(0), u8('d'), u8('e')]

var PAUSE = block unsafe break c.pause


union Mixed:
    n:      u32
    either: c.Either
    iov:    c.wasi_ciovec


// Numbers that are no whole ones are C's, and are only given on; a struct of
// C's that has two things in one place is a number to who collects.
@unsafe
fn given() -> bool:
    const FAILED = c.FAILED

    r = c.Reals()
    x = c.real()
    s = r.s

    r.y = r.x
    r.x = x
    r.s = s

    e = c.Either()

    e.i = i32(7)

    one = Mixed:
        either = e

    held = &Mixed:
        iov = c.wasi_ciovec()

    more = Vec<*Mixed>()

    for _ in range(u32(2000)):
        more.pushBack(&Mixed())

    match one:
        n:
            return false

        got = either:
            if got.i != 7:
                return false

        iov:
            return false

    match held:
        n:
            return false

        either:
            return false

        got = iov:
            return got.buf_len == 0 and NONE == null and FAILED != null and more.size() == 2000


// A function of C's said to be of another type: who calls through it gives what
// that type says, and so it is not called by its name.
@unsafe
@cold
fn other(n: u32) -> i32:
    if f = cast<c.pauser>(c.quit) if n > 100:
        return f()

    return i32(0)


// What C has for bytes is done here, with no call, and so is asked of no host:
// a copy, a fill, and how long some words are that the program has from its
// start.
@unsafe
@cold
fn copied(n: u32) -> bool:
    a = [8]u8()
    b = [8]u8()

    c.memset(&a[0], i32(7), u32(8))

    to = c.memcpy(&b[0], &a[0], n + 5)

    return c.strlen(&WORDS[0]) == 3 and b[n + 4] == 7 and b[n + 5] == 0 and to != null


// Numbers that are no whole ones, given on more than once, and none of each.
@unsafe
@cold
fn reals(r: *mut c.Reals, to: *mut c.Reals):
    x = r.x
    s = r.s

    to.x = x
    to.y = x
    to.s = s
    r.s  = s
    r.x  = c.real()
    r.s  = c.small()


// What is read is past where what the program has from its start ends: it is
// not known here.
@unsafe
@cold
fn past(n: u32) -> u32 return *cast<*u32>(&WORDS[n + 3]) & 0xffff


// An array of as many as only who has it knows is where its first is.
@unsafe
@cold
fn named(n: u32) -> bool:
    bytes = [16]u8()
    of    = cast<*mut c.Named>(&bytes[0])

    of.size = n

    name = of.name

    *name = u8('x')

    return bytes[4] == 'x' and bytes[0] == u8(n)


@unsafe
fn bits(h: *mut c.Head) -> u64:
    h.id    = u32(513)
    h.flag  = u32(1)
    h.level = i32(-3)
    h.wide  = u64(0x12_3456_789a)
    h.far   = i64(-70_000)

    return u64(h.id) + u64(h.flag) + u64(h.level + 3) + h.wide + u64(h.far + 70_000)


@unsafe
fn say(text: Str) -> u32:
    iov = c.wasi_ciovec:
        buf     = text.all().items()
        buf_len = u32(text.all().size())

    wrote = u32(0)

    if c.put(i32(1), &iov, &wrote):
        return u32(0)

    return wrote


@unsafe
fn later() -> i32:
    f = c.pause

    tail f()


@unsafe
fn laterStill(done: *mut u32) -> i32:
    f = c.pause

    defer *done += 1

    tail f()


@unsafe
@cold
fn laterBy(f: c.pauser) -> i32:
    if by = f:
        tail by()

    return i32(1)


@unsafe
fn known(i: u32) -> i32:
    const WAYS = [c.pause, c.pause]

    f = WAYS[i]

    return f()


@entry
fn main(args: []Str) -> i32:
    unsafe:
        h = c.Head()

        if bits(&h) != 513 + 1 + 0x12_3456_789a:
            return i32(1)

        made = c.Head:
            flag  = u32(1)
            level = i32(-16)
            far   = i64(5)

        if made.flag != 1 or made.level != -16 or made.far != 5 or made.id:
            return i32(2)

        fresh = &c.Head:
            id   = u32(0xffff)
            wide = u64(0xff_ffff_ffff)

        if fresh.id != 0xffff or fresh.wide != 0xff_ffff_ffff or fresh.flag:
            return i32(3)

        if say("put\\n") != 4:
            return i32(4)

        iov = c.wasi_ciovec:
            buf     = "out\\n".all().items()
            buf_len = u32(4)

        if c.out(i32(1), &iov, u32(1), u32(0)) or c.out(i32(1), &iov, u32(1), u8(0), u64(0), args.size()):
            return i32(5)

        if c.out(i32(99), &iov, u32(1)) == 0 or c.res(u32(0), u64(0)) or c.res(u32(99)) == 0:
            return i32(6)

        f    = c.pause
        done = u32(0)

        if f() or PAUSE() or later() or laterStill(&done) or laterBy(f) or known(u32(1)) or done != 1:
            return i32(7)

        c.tally += 1

        if c.tally != 1 or c.tally > c.LIMIT or c.texts[1] != null:
            return i32(8)

        bytes = [8]u8()

        if c.fill(&bytes[0]) or not given():
            return i32(9)

        n = u32(args.size())

        if not copied(n) or not named(n):
            return i32(10)

        a = c.Reals()
        b = c.Reals()

        reals(&a, &b)

        if *cast<*u32>(&WORDS[4]) & 0xffff != 0x6564 or past(n) != 0x6564:
            return i32(11)

        if other(n):
            return i32(12)

        c.quit(i32(0))
"""

# What is not made wasm, and why.
WRONG = {
    "@entry\nfn main(args: []Str) -> i32 unsafe return c.halved(i32(args.size())).level": (
        "text.sk:2:43: the wasm takes no c.Head of C, only where one is"
    ),
    "@entry\nfn main(args: []Str) -> i32 unsafe return c.nowhere() + i32(args.size())": (
        "text.sk:2:43: the wasm has no c.nowhere"
    ),
    # Who calls through a value gives what C says and no more, and the host takes more of this one:
    # it is said by the name the host has for it.
    "@entry\nfn main(args: []Str) -> i32:\n    bytes = [8]u8()\n\n    unsafe:\n        f = c.fill\n\n        return f(&bytes[0]) + i32(args.size())": (
        "text.sk:6:13: the wasm has no c.random_get as a value: its host takes more than C says"
    ),
    "var FILL = block unsafe break c.fill\n\n\n@entry\nfn main(args: []Str) -> i32:\n    bytes = [8]u8()\n\n    unsafe return FILL(&bytes[0]) + i32(args.size())": (
        "text.sk:1:31: the wasm has no c.random_get as a value: its host takes more than C says"
    ),
}

# One that is of no module the program says is of "env": such a program is made,
# and there is nobody here to run it. How long some words are is asked of who
# runs it when that is not known here: of what is not the program's from its
# start, of what has no end, and of what a pointer is after.
ENV = """
struct Tagged:
    text: [4]u8
    name: Str


const SHORT  = [u8('a'), u8('b')]
const TAGGED = Tagged([u8('a'), u8('b'), u8('c'), u8('d')], "name")


@entry
fn main(args: []Str) -> i32:
    bytes = [16]u8()

    unsafe:
        n = c.strlen(&bytes[0]) + c.strlen(&SHORT[0]) + c.strlen(&TAGGED.text[0])

        return c.told(&bytes[0]) + i32(args.size()) + i32(n)
"""


def made(args, where, name, text):
    """A program of the text as wasm, made there: its status, what was said, and the wasm."""
    source = "%s.sk" % name
    wasm = Path(where, "%s.wasm" % name)

    Path(where, source).write_text(text.lstrip("\n") + "\n")
    Path(where, "host.json").write_text(HOST)
    run.run_cmd([args.shiton, "fmt", source], cwd=where)

    got = run.run_cmd(
        [args.shiton, "cc", "--flag", "wasi", "--c", args.wasi, "--c", "host.json", "-o", wasm, args.libsk, source],
        cwd=where,
    )

    return got.returncode, (got.stdout + got.stderr).decode(), wasm


def main():
    args = run.parse_args()
    failed = []

    for name in ("shiton", "libsk", "wasi", "skrun"):
        setattr(args, name, str(Path(getattr(args, name)).resolve()))

    with tempfile.TemporaryDirectory() as where:
        status, said, wasm = made(args, where, "host", PROGRAM)

        if status or said:
            failed.append("the program of a host's is not made: %s" % said)
        else:
            for how in ([], ["-chaos"]):
                ran = run.run_cmd([args.skrun, *how, wasm])

                if (ran.returncode, ran.stdout) != (0, b"put\nout\nout\n"):
                    failed.append(
                        "the program of a host's, %s: status %d, %r, %r"
                        % (how, ran.returncode, ran.stdout, ran.stderr)
                    )

        for text, want in WRONG.items():
            status, said, _ = made(args, where, "text", text)

            if (status, said) != (1, want + "\n"):
                failed.append("---\n%s\n  want: %s\n  says, with status %d: %s" % (text, want, status, said))

        status, said, wasm = made(args, where, "env", ENV)

        if status or said:
            failed.append("the program of env's is not made: %s" % said)
        elif b"\x03env\x04told" not in wasm.read_bytes():
            failed.append("the program of env's has no told of env")
        elif b"\x03env\x06strlen" not in wasm.read_bytes():
            failed.append("the program of env's has no strlen of env")

    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    main()
