# shiton

The compiler and standard library of Shiton, written in Shiton. The language
specification is in `LANGUAGE.md`, whose code blocks form an executable program
verified by `tst/test_language.py`; `./build language` renders it as HTML via
`dev/page.py`.

    shiton cc -o OUT.wasm|OUT.go|OUT.py|OUT.ir [--name NAME]
        [--flag NAME]... [--c NAMES.json]... FILE.sk|LIB.a...
    shiton ar -o OUT.a [--c NAMES.json]... FILE...
    shiton ar -t LIB.a
    shiton bind CLANG OUT.json LIBC-INCLUDE [--of DIR|TAR] [--with DIR|TAR]... HEADER...
    shiton check [--flag NAME]... [--c NAMES.json]... FILE.sk|LIB.a...
    shiton fmt FILE.sk...

`fmt` writes files in canonical style; `check` validates a program without
emitting code; `bind` extracts a C library's headers into a `NAMES.json`
manifest using clang (supporting both directories and uncompressed tar archives
for `--of`/`--with`); `ar` packs `.sk` sources (checking their style), embedded assets,
and optional `--c` ABI manifests into a `.a` archive (`SKAR` format: header +
index + raw bytes, with no preprocessing, so one `.a` works across all
`// sk:build` targets); `cc` compiles `.sk` sources and `.a` libraries into one
standalone output file (defaulting `--name` to the output basename):

- **WebAssembly (`.wasm`)**: standalone Wasm module targeting WASI preview1 +
  the `shiton_gc` host module by default (bundled `bin/shiton/wasi.json`, with
  the `wasi` build flag raised), or a custom platform overlay supplied via
  `--c` / `.a` manifests (e.g. a kernel ABI). Modules can be executed locally
  with `bin/skrun` (Go + `wazero` + generational/compacting GC);
- **Go (`.go`)**: standalone Go source built with `go build OUT.go`;
- **Python (`.py`)**: standalone Python source for bootstrapping.

`-o OUT.ir` emits the Wasm IR as text for inspection. `--flag` raises a build
flag queried by `when sk.NAME` and `// sk:build NAME`; `--flag coverage` counts
the statements a run comes to (see Coverage).

## Self-Hosting Bootstrap

Shiton compiles itself starting from only Python and Go:

    bin/sk/shiton.py (Python) -> seed/ragel.go   -> seed/{json,toml}_scan.sk
    bin/sk/shiton.py (Python) -> first/shiton.go -> first/shiton (Go)
    first/shiton              -> libsk.a
    first/shiton + libsk.a    -> go/shiton.go    -> shiton (Go)
    shiton + libsk.a -> ragel.py -> {json,toml}_scan.sk (byte-identical fixpoint)
    shiton + libsk.a -> ragel (Go/Wasm), again/shiton.go (byte-identical fixpoint)

The library is put together once, by `shiton ar`, as soon as there is a compiler
to do it, and everything after is made of `libsk.a` and not of the library's
files: so are the programs the tests make. A file in the archive was seen to be
in the style when it was put there, and looking at the library's files once more
is more than half of what a small program takes to make of them (0.70 s, and
0.31 s of the archive).

Compiler capabilities are controlled by build flags (`to_go`, `to_python`,
`to_wasm`, `style`, `bind`):
- `bin/sk/shiton.py` (the checked-in bootstrap seed) has `to_go` and
  `to_python` without `style` or `bind`.
- `shiton_first` has `to_go` and `style`.
- `shiton` has all five.

To refresh the bootstrap seed after language or compiler changes:

    ./build shiton_seed && cp .build/bin/shiton/seed/shiton.py bin/sk/shiton.py

## Repository Layout

- `bin/shiton/` — the compiler (`archive.sk`, `bind.sk`, `source.sk`,
  `flags.sk`, `tree.sk`, `parse.sk`, `walk.sk`, `style.sk`, `types.sk`,
  `numbers.sk`, `names.sk`, `typed.sk`, `intrinsics.sk`, `program.sk`,
  `check.sk`, `calls.sk`, `steps.sk`, `errors.sk`, `out.sk`, `escape.sk`,
  `wasm.sk`, `go.sk`, `python.sk`, `cover.sk`, `main.sk`), embedded WASI runtimes (`rt.go`,
  `rt.py`), and embedded WASI ABI manifest (`wasi.json`).
- `bin/ragel/` — Ragel-to-Shiton state machine compiler (depends only on
  `lib/sk`), supporting scanners (`|* ... *|`) and general FSMs with NFA→DFA
  subset construction, dead-state pruning, Hopcroft DFA minimization, scanner
  leaf-state folding, byte equivalence classes, row deduplication, and
  Tarjan-Yao comb table compression.
- `bin/sk/shiton.py` — checked-in Python bootstrap seed.
- `bin/skrun/` — WASI + `shiton_gc` Wasm runner built on `wazero` (supports
  `-interpreter`, `-chaos`, `-chaos-inplace`, and `-memory SIZE`).
- `lib/sk/` — layered standard library packed into `libsk.a`, covering core
  types, slices, `Vec`/`Map`/`HashMap`/`Ring`/`Str`, `io.sk` streaming
  interfaces, RFC 8259 JSON and TOML 1.0 SAX/DOM parsers (`parse.sk`,
  `json_common.sk`/`toml_common.sk`, Ragel scanners `json.rl`/`json.sk` and
  `toml.rl`/`toml.sk` on wasm/Go, native `json`/`tomllib` intrinsics in
  `json_python.sk`/`toml_python.sk` on Python), host OS intrinsics (`host.sk`
  for Go/Python process execution and filesystem helpers), Wasm bulk memory & GC
  (`mem_wasm.sk`, `gc_wasm.sk`), and the unified WASI OS/I/O layer
  (`os_wasi.sk`, `file_wasi.sk`, `time_wasi.sk` under `// sk:build wasi`,
  shared across wasm, Go, and Python).
- `tst/` — language, runtime, GC stress, self-host fixpoint, parser/ragel, and
  specification tests (`test_sk.py`, `test_shiton.py`, `test_language.py`,
  `test_parse.py`).

## Building and Testing

    ./build shiton        # bootstrap compiler
    ./build libsk         # build unified libsk.a (stdlib + JSON/TOML parsers)
    ./build ragel         # build Ragel-to-Shiton compiler
    ./build skrun         # build wazero WASI+GC runner
    ./build language      # render LANGUAGE.md to HTML
    ./build test          # run test_sk, test_shiton, test_language, test_parse, and tst/*
    ./build coverage      # the tests, and what of the compiler and lib/sk they come to

## Coverage

`shiton cc --flag coverage` makes a program that counts the statements it comes
to (`bin/shiton/cover.sk`, `lib/sk/cover.sk`): beside `OUT` the compiler writes
`OUT.cover`, which says what the statements are and which of them are in what is
made, and a run with `SK_COVERAGE=DIR` adds its hits to `DIR/NAME.hits` when it
is over: by its return, by `fatal`, or by a check that stops it. Runs may be
many at once.

`dev/cover.py` reads the maps and the hits of any number of programs and says of
every statement of the sources that it is covered, missed, or dead: of the
compiler's own sources and in no program, so that nothing leads to it.

The tests run the compiler made so (`shiton_cover`), and every test node keeps
the hits of its runs. A test program asks for flags of its own build in the
comments before its first line of code:

    // sk:flags coverage

With that the program itself is counted, and the library in it. `./build
coverage` runs all the tests and writes `.build/coverage/summary.txt` (counts by
file), `missed.txt` and `dead.txt` (`path:line:column`), `coverage.json` and
`lcov.info`.
