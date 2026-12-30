#!/usr/bin/env python3
"""`shiton bind` on what a header of C may say and a tar of headers may be,
besides what tst/sk/c/include/odd.h says (tst/test_shiton.py has that): the
kinds of numbers, texts and macros, what is refused, whose a header is, and
the ways a tar names and sizes what is in it.
"""
import json
import shutil
import tempfile
from pathlib import Path

import run

KINDS = """#pragma once

enum Wide { WNeg = -1, WBig = 0x80000000 };
enum Huge { HBig = 1ull << 40 };

struct Seen;
struct Hidden;

struct Odd {
    int a;
    _Complex double z;
};

typedef _Complex double Turn;

extern _Complex double turned;
extern int first;
extern int second;

static const __auto_type n_size = sizeof(int);
static const __auto_type n_diff = (char*)8 - (char*)4;

signed char narrow(unsigned short, enum Wide, enum Huge);
void star(int n, int (*p)[*], int (*q)[n + 1]);
void two(int (*)(int, int));
int twice(int);
int twice(int);
struct Seen* seen(struct Hidden*);
int \U00020000(void);

#define ESCAPES "\\t\\r\\a\\b\\f\\v"
#define EXP 1E5
#define THREE 3.0
#define HALF (1.0 / 2)
#define KEYWORD struct
#define TURNED 1.0i
#define STEPS do { first = 1; } while (0)
#define ITEM (&first)[0]
#define BRACES {0}
"""

KINDS_ARE = {
    "consts": {
        "ESCAPES": [["*", "char"], "\t\r\a\b\f\v"],
        "EXP": ["f64", 1.0e5],
        "HBig": ["u64", 1 << 40],
        "THREE": ["f64", 3.0],
        "WBig": ["i64", 1 << 31],
        "WNeg": ["i64", -1],
    },
    "values": {},
    "functions": {
        "narrow": {"params": [["", "u16"], ["", "i64"], ["", "u64"]], "result": "i8"},
        "seen": {"params": [["", ["*mut", ["struct", "Hidden"]]]], "result": ["*mut", ["struct", "Seen"]]},
        "star": {
            "params": [["n", "i32"], ["p", ["*mut", ["[]", None, "i32"]]], ["q", ["*mut", ["[]", 0, "i32"]]]],
            "result": "void",
        },
        "twice": {"params": [["", "i32"]], "result": "i32"},
        "two": {"params": [["", ["*mut", ["fn", ["i32", "i32"], "i32"]]]], "result": "void"},
        "\U00020000": {"params": [], "result": "i32"},
    },
    "vars": {"first": "i32", "n_diff": "i32", "n_size": "u32", "second": "i32"},
    "structs": {},
    "opaque": ["Hidden", "Odd", "Seen"],
    "types": {},
    "absent": {
        "BRACES": "a macro, and no value",
        "HALF": "a number that is computed",
        "ITEM": "a macro of what is there as it runs",
        "KEYWORD": "a macro, and no value",
        "Odd": "its type is of _Complex double",
        "STEPS": "a macro, and no value",
        "TURNED": "its type is of _Complex double",
        "Turn": "its type is of _Complex double",
        "turned": "its type is of _Complex double",
    },
}


def bound(args, td, *argv, clang=None, out="out.json"):
    """shiton bind with <libc-include> an empty directory of td, and what it wrote, when it ended well."""
    (td / "sys").mkdir(exist_ok=True)
    res = run.run_cmd([args.shiton, "bind", clang or args.clang, f"{td}/{out}", str(td / "sys"), *argv])

    return res, (json.loads((td / out).read_text()) if res.returncode == 0 else None)


def test_kinds(args):
    """Enums wider than an int, numbers of every width, arrays of a count that is not a number, names beyond
    the first plane of Unicode, texts with every letter after a backslash, and macros that are no value."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "of" / "include").mkdir(parents=True)
        (td / "of" / "include" / "kinds.h").write_text(KINDS)

        res, got = bound(args, td, "--of", str(td / "of"), "kinds.h")
        assert res.returncode == 0, res.stderr.decode()

        for part, want in KINDS_ARE.items():
            assert got[part] == want, f"{part}: {got[part]!r}, and {want!r} is right"

        # The name beyond the first plane is written as the two halves JSON has for it.
        assert '"\\ud840\\udc00"' in (td / "out.json").read_text()


def test_refused(args):
    """What bind does not take, and what it says of each."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        inc = td / "of" / "include"
        inc.mkdir(parents=True)
        (inc / "proto.h").write_text("void proto(struct InProto { int a; } *p);\n")
        (inc / "wrong.h").write_text("int f(;\n")
        (inc / "right.h").write_text("int f(void);\n")
        of = ["--of", str(td / "of")]

        for name, argv, clang, want in (
            # clang lays out a struct of a prototype, and does not say it where the prototype is.
            ("proto", [*of, "proto.h"], None, "shiton bind: the layouts clang says are not of the structs it says"),
            ("wrong", [*of, "wrong.h"], None, "shiton bind: clang does not take the headers"),
            ("no clang", [*of, "right.h"], shutil.which("true"), "shiton bind: clang AST is not valid JSON"),
        ):
            res, _ = bound(args, td, *argv, clang=clang)
            said = res.stderr.decode()
            assert res.returncode == 1 and want in said, f"{name}: {res.returncode}: {said}"

        res = run.run_cmd([args.shiton, "bind", args.clang, str(td / "out.json")])
        said = res.stderr.decode()
        assert res.returncode == 1 and "usage: shiton bind <clang> <out.json>" in said, f"usage: {res.returncode}: {said}"

        # What is to be written is named as a directory is: it is not written, and that is said.
        res, _ = bound(args, td, *of, "right.h", out="made/out.json/")
        said = res.stderr.decode()
        assert res.returncode == 1 and "out.json/: Is a directory" in said, f"a directory: {res.returncode}: {said}"
        assert (td / "made").is_dir() and not (td / "made" / "out.json").exists()


def test_own(args):
    """Whose a header is: with no --of what is in <libc-include> is the caller's own, and with --of / all is."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "sys").mkdir()
        (td / "sys" / "own.h").write_text("#define OWN 7\nint own(void);\n")

        for name, argv in (("no --of", []), ("--of /", ["--of", "/"])):
            res, got = bound(args, td, *argv, "own.h")
            assert res.returncode == 0, f"{name}: {res.stderr.decode()}"
            assert got["consts"] == {"OWN": ["u32", 7]} or got["consts"] == {"OWN": ["i32", 7]}, f"{name}: {got}"
            assert list(got["functions"]) == ["own"], f"{name}: {got}"


def entry(name, data=b"", kind=b"0", prefix=b"", size=None):
    """One thing of a tar as ustar has it: 512 bytes that say it, and what is in it up to the next 512."""
    said = bytearray(512)
    said[0:len(name)] = name
    said[100:108] = b"0000644\0"
    said[108:116] = b"0000000\0"
    said[116:124] = b"0000000\0"
    said[124:136] = (b"%011o\0" % len(data)) if size is None else size
    said[136:148] = b"00000000000\0"
    said[148:156] = b" " * 8
    said[156:157] = kind
    said[257:265] = b"ustar\x0000"
    said[345:345 + len(prefix)] = prefix
    said[148:156] = b"%06o\0 " % sum(said)

    return bytes(said) + data + b"\0" * (-len(data) % 512)


def pax(records):
    """What pax says before a thing: each record with its own length in front."""
    out = b""

    for key, value in records:
        body = b" %s=%s\n" % (key, value)
        n = len(body) + 1

        while len(b"%d" % n) + len(body) != n:
            n = len(b"%d" % n) + len(body)

        out += b"%d" % n + body

    return out


def header(name):
    return b"int %s(void);\n" % name


def test_tars(args):
    """A tar of headers, each named or sized in one of the ways a tar has."""
    long_dir = b"d" * 88
    exact = b"include/" + long_dir + b"/x.h"
    assert len(exact) == 100
    longer = b"include/" + b"g" * 120 + b"/long.h"
    paxed = b"include/" + b"p" * 120 + b"/paxed.h"
    sized = header(b"sized")
    parts = [
        # A directory, and a file in it.
        entry(b"include/", kind=b"5"),
        entry(b"include/sub/", kind=b"5"),
        entry(b"include/sub/plain.h", header(b"plain")),
        # A name of all the hundred bytes there are for one, with no zero after it.
        entry(exact, header(b"exact")),
        # A name in two: what is before the last / is in another place of the 512.
        entry(b"split.h", header(b"split"), prefix=b"include/pre"),
        # GNU: a longer name is what a thing of kind L has in it, before the thing it names.
        entry(b"././@LongLink", longer + b"\0", kind=b"L"),
        entry(longer[:100], header(b"longer")),
        # pax: what is said of all that is after (g), and of the next thing (x): its path, its size.
        entry(b"pax_global_header", pax([(b"comment", b"of all")]), kind=b"g"),
        entry(b"PaxHeaders/paxed.h", pax([(b"path", paxed), (b"mtime", b"1")]), kind=b"x"),
        entry(b"short.h", header(b"paxed")),
        entry(b"PaxHeaders/sized.h", pax([(b"size", b"%d" % len(sized))]), kind=b"x"),
        entry(b"include/sized.h", sized, size=b"00000000000\0"),
        # A size said as GNU says one that is too much for eleven digits of eight.
        entry(b"include/wide.h", header(b"wide"), size=b"\x80" + len(header(b"wide")).to_bytes(11, "big")),
        # A path from the root is one from where the tar is unpacked.
        entry(b"/include/rooted.h", header(b"rooted")),
        # Records of pax that are not right say nothing: no length, a length too long, a length of none.
        entry(b"PaxHeaders/a", b"path=include/wrong.h\n", kind=b"x"),
        entry(b"include/kept1.h", header(b"kept1")),
        entry(b"PaxHeaders/b", b"99999999999999999999999 path=include/wrong.h\n", kind=b"x"),
        entry(b"include/kept2.h", header(b"kept2")),
        entry(b"PaxHeaders/c", b"0 path=include/wrong.h\n", kind=b"x"),
        entry(b"include/kept3.h", header(b"kept3")),
        # What is neither a file nor a directory is left out.
        entry(b"include/link.h", kind=b"2"),
        b"\0" * 1024,
    ]
    headers = [
        "sub/plain.h", (long_dir + b"/x.h").decode(), "pre/split.h", "g" * 120 + "/long.h", "p" * 120 + "/paxed.h",
        "sized.h", "wide.h", "rooted.h", "kept1.h", "kept2.h", "kept3.h",
    ]
    names = ["exact", "kept1", "kept2", "kept3", "longer", "paxed", "plain", "rooted", "sized", "split", "wide"]

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "all.tar").write_bytes(b"".join(parts))

        res, got = bound(args, td, "--of", str(td / "all.tar"), *headers)
        assert res.returncode == 0, res.stderr.decode()
        assert sorted(got["functions"]) == names, sorted(got["functions"])

        # A path that goes up is not unpacked, and a tar that ends before what it says is in it is not read.
        (td / "up.tar").write_bytes(entry(b"include/../../up.h", header(b"up")) + b"\0" * 1024)
        (td / "cut.tar").write_bytes(entry(b"include/cut.h", header(b"cut"))[:520])

        for tar, header_, want in (
            ("up.tar", "up.h", "shiton bind: unsafe path in tar: include/../../up.h"),
            ("cut.tar", "cut.h", "shiton bind: truncated tar: "),
        ):
            res, _ = bound(args, td, "--of", str(td / tar), header_)
            said = res.stderr.decode()
            assert res.returncode == 1 and want in said, f"{tar}: {res.returncode}: {said}"


def main():
    args = run.parse_args()
    failed = []

    for fn in (test_kinds, test_refused, test_own, test_tars):
        try:
            fn(args)
        except Exception as exc:
            failed.append(f"{fn.__name__}: {exc}")

    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    main()
