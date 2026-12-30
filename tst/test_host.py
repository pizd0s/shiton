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
"LIMIT": ["i32", 100]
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
"nowhere": {"params": [], "result": "i32"},
"told": {"params": [["to", ["*mut", "u8"]]], "result": "i32", "import": [[0, 16]]}
},
"vars": {
"tally": "i32",
"texts": ["[]", 4, ["*", "char"]]
},
"structs": {
"Head": {"size": 16, "align": 8, "fields": [["id", "u32", 0, 16], ["flag", "u32", 16, 1], ["level", "i32", 17, 5], ["wide", "u64", 64, 40], ["far", "i64", 104, 20]]}
},
"opaque": [
],
"types": {
},
"absent": {
}
}
"""

PROGRAM = """
var PAUSE = block unsafe break c.pause


@unsafe
fn bits(h: *mut c.Head) -> u64:
    h.id    = 513
    h.flag  = 1
    h.level = -3
    h.wide  = 0x12_3456_789a
    h.far   = -70_000

    return u64(h.id) + u64(h.flag) + u64(h.level + 3) + h.wide + u64(h.far + 70_000)


@unsafe
fn say(text: Str) -> u32:
    iov = c.wasi_ciovec:
        buf     = text.all().items()
        buf_len = u32(text.all().size())

    wrote = u32(0)

    if c.put(1, &iov, &wrote):
        return 0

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
fn known(i: u32) -> i32:
    const WAYS = [c.pause, c.pause]

    f = WAYS[i]

    return f()


@entry
fn main(args: []Str) -> i32:
    unsafe:
        h = c.Head()

        if bits(&h) != 513 + 1 + 0x12_3456_789a:
            return 1

        made = c.Head:
            flag  = 1
            level = -16
            far   = 5

        if made.flag != 1 or made.level != -16 or made.far != 5 or made.id:
            return 2

        fresh = &c.Head:
            id   = 0xffff
            wide = 0xff_ffff_ffff

        if fresh.id != 0xffff or fresh.wide != 0xff_ffff_ffff or fresh.flag:
            return 3

        if say("put\\n") != 4:
            return 4

        iov = c.wasi_ciovec:
            buf     = "out\\n".all().items()
            buf_len = 4

        if c.out(1, &iov, 1, u32(0)) or c.out(1, &iov, 1, u8(0), u64(0), args.size()):
            return 5

        if c.out(99, &iov, 1) == 0 or c.res(0, u64(0)) or c.res(99) == 0:
            return 6

        f    = c.pause
        done = u32(0)

        if f() or PAUSE() or later() or laterStill(&done) or known(1) or done != 1:
            return 7

        c.tally += 1

        if c.tally != 1 or c.tally > c.LIMIT or c.texts[1] != null:
            return 8

        bytes = [8]u8()

        if c.fill(&bytes[0]):
            return 9

        c.quit(0)
"""

# What is not made wasm, and why.
WRONG = {
    "@entry\nfn main(args: []Str) -> i32 unsafe return c.halved(i32(args.size())).level": (
        "text.sk:2:43: the wasm takes no c.Head of C, only where one is"
    ),
    "@entry\nfn main(args: []Str) -> i32 unsafe return c.nowhere() + i32(args.size())": (
        "text.sk:2:43: the wasm has no c.nowhere"
    ),
}

# One that is of no module the program says is of "env": such a program is made,
# and there is nobody here to run it.
ENV = """
@entry
fn main(args: []Str) -> i32:
    bytes = [16]u8()

    unsafe return c.told(&bytes[0]) + i32(args.size())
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

    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    main()
