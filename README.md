# shiton

The compiler and standard library of Shiton, written in Shiton. The language
specification is in `LANGUAGE.md`, whose code blocks form an executable program
verified by `tst/test_language.py`; `./build language` renders it as HTML via
`dev/page.py`.

    shiton cc -o OUT.wasm|OUT.go|OUT.py|OUT.ir [--name NAME] [-g]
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
  with `bin/skrun` (Go + generational/compacting GC): either by `wazero`, or,
  on linux/amd64, as the x86-64 code that the kernel's ahead-of-time compiler
  (`bin/aot/aot.sk`, that of `pizd0s/kernel`, built as `./build aot`) makes of
  them with `dev/aot.py`, which takes about a quarter of the cycles (the
  compiler compiling itself: 6.4G as such code, 28.5G by `wazero`, 14G as a Go
  program);
- **Go (`.go`)**: standalone Go source built with `go build OUT.go`;
- **Python (`.py`)**: standalone Python source for bootstrapping.

`-o OUT.ir` emits the Wasm IR as text for inspection. `--flag` raises a build
flag queried by `when sk.NAME` and `// sk:build NAME`. `-g` writes with a
`.wasm` where its code is from, and nothing else of the module changes: the
file and line of each place in each function, as DWARF's `.debug_line`
(version 4), and, for the code of a function that the compiler put into
another (inlined), which function it is and where it was called, in a part
named `sk.inlined` that a line's column is a number of. The kernel's compiler
keeps both in the object it makes (which then takes about 1% more cycles), and
`skrun` tells of such a program that ends where it is not to be, by a stop of
the language or by a trap, which functions ran then, the last called first,
those put into others as any:

    sk: 7 of 1
        at abort (os_wasi.sk:98)
        at outside (os_wasi.sk:152)
        at indexAt(*Vec<u32>, u32) (vec_generic.sk:269)
        at depth (walk.sk:10)
        at depth (walk.sk:8)
        at main (walk.sk:24)
        at _start

## Self-Hosting Bootstrap

Shiton compiles itself starting from only Python and Go:

    bin/sk/shiton.py (Python) -> seed/ragel.py   -> seed/{json,toml}_scan.sk
    bin/sk/shiton.py (Python) -> first/shiton.go -> first/shiton (Go)
    first/shiton              -> go/shiton.go    -> shiton (Go)
    shiton -> ragel.py -> {json,toml}_scan.sk (byte-identical fixpoint) -> libsk.a
    shiton + libsk.a -> ragel (Go/Wasm), again/shiton.go (byte-identical fixpoint)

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
  `wasm.sk`, `go.sk`, `python.sk`, `main.sk`), embedded WASI runtimes (`rt.go`,
  `rt.py`), and embedded WASI ABI manifest (`wasi.json`).
- `bin/ragel/` — Ragel-to-Shiton state machine compiler (depends only on
  `lib/sk`), supporting scanners (`|* ... *|`) and general FSMs with NFA→DFA
  subset construction, dead-state pruning, Hopcroft DFA minimization, scanner
  leaf-state folding, byte equivalence classes, row deduplication, and
  Tarjan-Yao comb table compression.
- `bin/sk/shiton.py` — checked-in Python bootstrap seed.
- `bin/aot/aot.sk` — the ahead-of-time compiler of Wasm to x86-64 of
  `pizd0s/kernel`, kept here for now with what is changed in it
  (`bin/aot/README.md`).
- `bin/skrun/` — WASI + `shiton_gc` runner of Wasm modules and of their
  ahead-of-time compiled objects (supports `-interpreter`, `-chaos`,
  `-chaos-inplace`, `-memory SIZE`, `-gc-stats`, `-perf`, `-perf-lines`,
  `-cpu-profile FILE` and `-alloc-profile FILE`): `gc.go` is the
  collector, which `-gc-stats` has say what it did when the program ends,
  `wazero.go` runs a `.wasm` by `wazero`, and `object.go`,
  `native_linux_amd64.{go,s}` and `wasi_linux_amd64.go` load and run a `.aot`
  object (format `PZO4`) on a stack of its own under the stock Go runtime. The
  code of an object does not look whether an address is in its memory: all it
  may reach is reserved, what is past the end is closed, and the processor
  stops it there. `-perf` writes `/tmp/perf-PID.map` so `perf` names the
  program's functions, and `-perf-lines` names there each line of each function
  by itself, if the object says where its code is from (`cc -g`), so `perf`
  counts by lines. `-cpu-profile` and `-alloc-profile` write where the code of
  an object spends its cycles and where it makes what it makes, as `go tool
  pprof FILE` reads them (`pprof.go`, `sampler_linux_amd64.go`): each count
  with all the functions that ran then, of the program and of the host alike,
  read off the stack by what the object says of it, with their lines if it was
  made with `-g`. The cycles are sampled by Linux's perf events, one sample in
  2M cycles; of what is made, one byte in about 64K is counted, with the thing
  it is of, and the collector does what it does with nothing counted. With `-g`
  what is made is counted to its type, `new Fam<VecHead, u32>`, which is told
  as a function that was put into the one that makes it.
- `dev/` — build helpers: `go.py` (hermetic `go build`), `fetch.py` (pinned
  downloads), `aot.py` (the three passes of the kernel's `aot` over a module).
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
  `test_parse.py`), and `test_aot.py`, which holds the compiled objects to
  what `wazero` does of their modules.

## Building and Testing

    ./build shiton        # bootstrap compiler
    ./build libsk         # build unified libsk.a (stdlib + JSON/TOML parsers)
    ./build ragel         # build Ragel-to-Shiton compiler
    ./build skrun         # build WASI+GC runner (wazero and native objects), linked past the first 8 GB
    ./build aot           # build the kernel's aot.sk (bin/aot)
    ./build shiton_aot    # the compiler as a Wasm module, compiled to x86-64
    ./build language      # render LANGUAGE.md to HTML
    ./build test          # run test_sk, test_shiton, test_language, test_parse, and test_aot

The compiler itself runs as such an object:

    .build/bin/skrun/skrun .build/bin/shiton/shiton.aot cc -o OUT.wasm .build/lib/sk/libsk.a FILES.sk

## Debugging and Profiling

A program is made with where its code is from, and run as an object:

    shiton cc -g -o PROGRAM.wasm .build/lib/sk/libsk.a FILES.sk
    python3 dev/aot.py .build/bin/aot/aot PROGRAM.wasm PROGRAM.aot
    skrun PROGRAM.aot ARGS                    # where it ended, if where it was not to
    skrun -gc-stats PROGRAM.aot ARGS          # what the collector did
    skrun -cpu-profile CPU.pb -alloc-profile MADE.pb PROGRAM.aot ARGS
    go tool pprof -top CPU.pb                 # or -lines, -traces, -peek NAME, -http :8080
    perf record skrun -perf-lines PROGRAM.aot ARGS && perf report

`go tool pprof -top MADE.pb` is what was made by types, and `-peek 'new NAME'`
is who made one of them. Without `-g` all of these tell of functions alone:
with no lines and no types, and of one put into another as the other.
