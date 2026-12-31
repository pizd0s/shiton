#!/usr/bin/env python3
"""The compiler as it is called, where what it is given is not right: a file of
C's names that says what none says, an archive that is cut or is not of this
kind, `ar` with too little, and a compiler that was made to make less.
"""
import struct
import tempfile
from pathlib import Path

import run

PROGRAM = """@entry
fn main(args: []Str) -> i32 return i32(args.size()) - 1
"""

# A file of names as `shiton bind` writes one, a name a line, with what bind writes of no name.
NAMES = """{
"functions": {
"f": {"params": 5, "result": "i32"},
"g"
"h": {oops
"any": {"params": [], "result": "i32", "variadic": true}
},
"consts": {
"N": ["i32", "x"],
"M": ["i128", 1],
"YES": ["bool", true],
"ONE": ["bool", 1],
"NO": ["bool", 0]
},
"values": {
"V": {}
},
"vars": {
"W": ["struct", 5]
},
"structs": {
"S": {"size": 4, "align": 4},
"T": {"size": -1, "align": 4, "fields": []},
"B": {"size": 1, "align": 1, "fields": [["b", "bool", 0]]},
"O": {"size": 4, "align": 4, "fields": [["o", ["struct", "Gone"], 0]]},
"A": {"size": 8, "align": 4, "fields": [["a", ["[]", 2, ["struct", "Gone"]], 0]]}
},
"other": {
"Z": 1
},
"absent": {
"Q": 5
}
}
"""

# What the Go's runtime has of C by other names than its own: a file that says its functions are of floats, and
# its struct of some bits and of an array with no end. A program of that alone, which has no same().
ODD = """{
"functions": {
"clock_time_get": {"params": [], "result": "f64", "module": "wasi_snapshot_preview1"},
"fd_close": {"params": [["fd", "f64"]], "result": "f64", "module": "wasi_snapshot_preview1"}
},
"structs": {
"wasi_prestat": {"size": 8, "align": 4, "fields": [["tag", "u8", 0, 3], ["name_len", "u32", 4], ["name", ["[]", 0, "u8"], 8]]}
}
}
"""

ALONE = """@intrinsic(\"str\")
struct Str


@intrinsic(\"span\")
struct Span<T>


@intrinsic(\"mutSpan\")
struct MutSpan<T>


@intrinsic(\"hashset\")
@zero
struct HashSet<T>


@intrinsic(\"set.size\")
fn size(s: *HashSet<T>) -> usize


@intrinsic(\"eq\")
fn eq(a: u32, b: u32) -> bool


@intrinsic(\"eq\")
fn eq(a: u8, b: u8) -> bool


@intrinsic(\"widen\")
fn construct(dst: *mut i32, x: bool)


fn construct(dst: *mut bool, x: u32) *dst = not eq(x, u32())
fn construct(dst: *mut bool, x: u8) *dst = not eq(x, u8())


"""

ODD_GO = """@entry
fn start(_: []Str) -> i32 unsafe:
    held = HashSet<*u32>()

    time = block if held.size():
        break c.clock_time_get()
    else:
        break c.fd_close(c.clock_time_get())

    stat = c.wasi_prestat()
    name = stat.name
    _    = name
    _    = time

    if held.size() or stat.name_len:
        return i32(true)

    return i32()
"""

ODD_BITS = """@entry
fn start(_: []Str) -> i32 unsafe:
    stat = c.wasi_prestat()

    if stat.tag:
        return i32(true)

    return i32()
"""

# What a program does with a name of those, and what the compiler says of it: None where it takes it.
USES = (
    ("    unsafe:\n        _ = c.f(1)", "shiton: expected JSON array"),
    # Nothing is said of g: it is as if 0 were, which has no params.
    ("    unsafe:\n        _ = c.g()", "params"),
    ("    unsafe:\n        _ = c.h()", "shiton: a file of names that is no JSON"),
    ("    took = fn(g: fn(n: i32) -> i32) _ = g\n\n    unsafe took(c.any)", "this is a c.fn(...) -> i32, and a fn(i32) -> i32 is needed"),
    ("    _ = c.N", "shiton: expected JSON number"),
    ("    _ = c.M", "shiton: a type of C's nobody knows"),
    # A bool of C's is true or false, or a number that is 1 or is not.
    ("    if not c.YES or not c.ONE or c.NO:\n        return i32(1)", None),
    ("    unsafe:\n        _ = c.V", "shiton: empty JSON object"),
    ("    unsafe:\n        _ = c.W", "shiton: expected JSON string"),
    ("    _ = c.S()", "fields"),
    ("    _ = c.T()", "shiton: a size that is no number"),
    ("    v = c.B()\n\n    _ = v.b", None),
    ("    v = c.O()\n\n    _ = sizeof(v)", "C does not say what is in a c.O: it is only behind a pointer"),
    ("    v = c.A()\n\n    _ = sizeof(v)", "C does not say what is in a c.A: it is only behind a pointer"),
    # A group nobody knows is no group, and what is in it is nowhere.
    ("    _ = c.Z", "C has no c.Z"),
    ("    _ = c.Q", "shiton: expected JSON string"),
)


def compiled(args, td, *argv, shiton=None):
    res = run.run_cmd([shiton or args.shiton, *argv], cwd=td)

    return res.returncode, res.stderr.decode()


def refused(args, td, name, argv, want, *, shiton=None):
    code, said = compiled(args, td, *argv, shiton=shiton)
    assert code == 1 and want in said, f"{name}: {code}: {said}"


def test_names(args, td):
    """A file of C's names that says of a name what cannot be said of it."""
    (td / "names.json").write_text(NAMES)
    cc = ["cc", "-o", "uses.wasm", "--flag", "wasi", "--c", args.wasi, "--c", "names.json", args.libsk, "uses.sk"]

    for use, want in USES:
        (td / "uses.sk").write_text(f"@entry\nfn main(args: []Str) -> i32:\n    _ = args\n\n{use}\n\n    return i32(0)\n")
        code, said = compiled(args, td, "fmt", "uses.sk")
        assert code == 0, said
        code, said = compiled(args, td, *cc)

        if want is None:
            assert code == 0, f"{use!r}: {code}: {said}"
        else:
            assert code != 0 and want in said, f"{use!r}: {code}: {said}"

    # The same name in two files, and not the same said of it in each.
    (td / "one.json").write_text('{\n"consts": {\n"TWICE": ["i32", 1]\n}\n}\n')
    (td / "two.json").write_text('{\n"consts": {\n"TWICE": ["i32", 2]\n}\n}\n')
    (td / "uses.sk").write_text("@entry\nfn main(args: []Str) -> i32:\n    _ = args\n\n    return c.TWICE\n")
    cc = ["cc", "-o", "uses.wasm", "--flag", "wasi", "--c", args.wasi, "--c", "one.json", "--c", "two.json"]
    refused(args, td, "twice", [*cc, args.libsk, "uses.sk"], "two libraries have a c.TWICE, and each its own")
    refused(args, td, "--c", ["cc", "-o", "x.wasm", "--c", "none.json", args.libsk, "program.sk"], "none.json: No such file")
    refused(
        args, td, "an output of no kind", ["cc", "-o", "x.zzz", args.libsk, "program.sk"],
        "x.zzz: what is made is a .go, .py or .wasm, as its name ends",
    )

    # A file as the style has it, but for the end of its last line.
    (td / "open.sk").write_text(PROGRAM.rstrip("\n"))
    refused(
        args, td, "a last line with no end", ["cc", "-o", "open.wasm", "--flag", "wasi", "--c", args.wasi, args.libsk, "open.sk"],
        "open.sk:3:1: a file ends with the end of a line, and no empty one",
    )


def test_go_of_other_names(args, td):
    """What the Go is made of where C's names are not as its runtime has them."""
    (td / "odd.json").write_text(ODD)
    (td / "lone.sk").write_text(ALONE + ODD_GO)
    code, said = compiled(args, td, "cc", "-o", "lone.go", "--c", "odd.json", "lone.sk")
    assert code == 0, said
    made = (td / "lone.go").read_text()

    for want in ("map[*uint32]struct{}", "var gives__1 float64", "name := &stat.name[0]"):
        assert want in made, f"the Go has no {want}"

    (td / "bits.sk").write_text(ALONE + ODD_BITS)
    refused(
        args, td, "bits in Go", ["cc", "-o", "bits.go", "--c", "odd.json", "bits.sk"],
        "bits.sk:42:13: the Go has no tag, which is some bits",
    )


def archive(entries, *, version=1, count=None, cut=None, name_len=None, data_len=None):
    """An archive as bin/shiton/archive.sk says one is, or one that is wrong in one way."""
    index = b""
    data = b""
    at = 12 + sum(16 + len(name) for _, name, _ in entries)

    for kind, name, of in entries:
        index += struct.pack(
            "<IIII", kind, len(name) if name_len is None else name_len, at, len(of) if data_len is None else data_len,
        ) + name
        data += of
        at += len(of)

    whole = b"SKAR" + struct.pack("<II", version, len(entries) if count is None else count) + index + data

    return whole if cut is None else whole[:cut]


def test_archives(args, td):
    """An archive that is not one, and one with a file in it that is no program."""
    source = (0, b"part.sk", b"fn twice(x: i32) -> i32 return x + x\n")

    for name, of, want in (
        ("version", archive([source], version=2), "unsupported shiton archive version"),
        ("cut", archive([source], cut=20), "truncated shiton archive index"),
        ("kind", archive([(7, b"part.sk", b"")]), "corrupt shiton archive index"),
        ("name", archive([source], name_len=1 << 20), "corrupt shiton archive index"),
        ("data", archive([source], data_len=1 << 20), "corrupt shiton archive data range"),
        ("wrong", archive([(0, b"part.sk", b"fn twice(x: i32) -> i32 return x +\n")]), "part.sk:1:35: "),
    ):
        (td / f"{name}.a").write_bytes(of)
        refused(args, td, name, ["cc", "-o", "x.wasm", args.libsk, f"{name}.a", "program.sk"], want)

    # One that is right, given twice, is read once.
    (td / "right.a").write_bytes(archive([source]))
    code, said = compiled(args, td, "cc", "-o", "x.wasm", args.libsk, "right.a", "right.a", "program.sk")
    assert code == 0, said


def test_ar(args, td):
    """`shiton ar`: what it needs, what it lists, and how it names what is in an archive."""
    (td / "data.bin").write_bytes(b"data")
    (td / "names.json").write_text('{\n"consts": {\n"N": ["i32", 1]\n}\n}\n')

    for name, argv, want in (
        ("no -o", ["ar", "program.sk"], "shiton ar: missing -o OUT.a"),
        ("no files", ["ar", "-o", "x.a"], "shiton ar: no input files"),
        ("-o alone", ["ar", "-o"], "shiton ar: -o needs a value"),
        ("-t alone", ["ar", "-t"], "shiton ar: -t needs a value"),
        ("--c alone", ["ar", "--c"], "shiton ar: --c needs a value"),
        ("-t of none", ["ar", "-t", "none.a"], "none.a: No such file"),
    ):
        refused(args, td, name, argv, want)

    def listed(*files):
        code, said = compiled(args, td, "ar", "-o", "made.a", *files)
        assert code == 0, said
        res = run.run_cmd([args.shiton, "ar", "-t", "made.a"], cwd=td)
        assert res.returncode == 0, res.stderr.decode()

        return res.stdout.decode().splitlines()

    assert listed("program.sk", "data.bin", "--c", "names.json") == [
        "asset\tdata.bin", "c\tnames.json", "src\tprogram.sk",
    ]

    # Files of one name: by what of their paths is not the same, when each is said from the root.
    deep = "5/4/3/2/1"

    for where in ("a", "b", f"p/{deep}", f"q/{deep}"):
        (td / where).mkdir(parents=True)
        (td / where / "same.sk").write_text("fn here() -> i32 return 1\n")

    (td / "same.sk").write_text("fn here() -> i32 return 1\n")
    assert listed(f"{td}/a/same.sk", f"{td}/b/same.sk") == ["src\ta/same.sk", "src\tb/same.sk"]

    # And by as much of the end of a path as is its own, when some are said from here: the one of here is
    # as it is said, and one from the root has no more of its path than tells it from the others.
    assert listed("same.sk", f"{td}/p/{deep}/same.sk", f"{td}/q/{deep}/same.sk", f"{td}/b/same.sk") == [
        "src\tb/same.sk", f"src\tp/{deep}/same.sk", f"src\tq/{deep}/same.sk", "src\tsame.sk",
    ]

    # One whose path ends as all of another's does is told from it by one part more than the other has, and
    # the other by all of its path.
    inner = f"in{td}/b"

    (td / inner).mkdir(parents=True)
    (td / inner / "same.sk").write_text("fn here() -> i32 return 1\n")
    assert listed("same.sk", f"{td}/{inner}/same.sk", f"{td}/b/same.sk") == sorted(
        [f"src\t{inner}/same.sk", "src\tsame.sk", f"src\t{str(td)[1:]}/b/same.sk"],
    )


def test_made_to_make_less(args, td):
    """What is counted with no library, and a compiler that makes Go only."""
    # A file asks for the flag, and none says where what is counted is kept.
    (td / "asks.sk").write_text("fn asked() -> i32:\n    when sk.coverage:\n        return i32()\n\n    return i32()\n")
    refused(
        args, td, "counted with no library", ["cc", "--flag", "coverage", "-o", "x.wasm", "asks.sk"],
        'no file says what @intrinsic("cover.hits") is: lib/sk does',
    )

    # The file that says where what is counted is kept, alone: there is a byte for no statement at all,
    # and no library to say what the text of a name is.
    (td / "hits.sk").write_text(
        '// sk:build coverage\n\n\n@intrinsic("cover.hits")\nvar COVER_HITS = [COVER_COUNT]u8()\n'
    )
    refused(
        args, td, "counted alone", ["check", "--flag", "coverage", "hits.sk"],
        'coverage:1:20: a string needs @intrinsic("str")',
    )

    # Looked at and not made: there is no name for what is counted to be told by.
    code, said = compiled(args, td, "check", "--flag", "coverage", args.libsk, "program.sk")
    assert code == 0, said

    if not args.shiton_bare:
        return

    refused(
        args, td, "no such output", ["cc", "-o", "x.py", args.libsk, "program.sk"],
        "x.py: this compiler has no such output", shiton=args.shiton_bare,
    )

    # A file of another target is not read by a compiler that has no style to hold it to; one that has reads it.
    (td / "other.sk").write_text("// sk:build wasm\n\n\nfn elsewhere() -> i32 return 1 +\n")
    code, said = compiled(args, td, "cc", "-o", "x.go", args.libsk, "program.sk", "other.sk", shiton=args.shiton_bare)
    assert code == 0, said
    refused(args, td, "read all the same", ["cc", "-o", "x.go", args.libsk, "program.sk", "other.sk"], "other.sk:4:33: ")


def main():
    args = run.parse_args()
    failed = []

    # Each is run where its files are: what it is given is said from the root.
    for name in ("shiton", "shiton_bare", "libsk", "wasi"):
        if getattr(args, name):
            setattr(args, name, str(Path(getattr(args, name)).resolve()))

    for fn in (test_names, test_go_of_other_names, test_archives, test_ar, test_made_to_make_less):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "program.sk").write_text(PROGRAM)

            try:
                fn(args, td)
            except Exception as exc:
                failed.append(f"{fn.__name__}: {exc}")

    if failed:
        raise SystemExit("\n\n".join(failed))


if __name__ == "__main__":
    main()
