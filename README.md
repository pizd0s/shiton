# shiton

The compiler and standard library of Shiton, written in Shiton. The language
specification is in `LANGUAGE.md`, whose code blocks form an executable program
verified by `tst/test_language.py`; `./build language` renders it as HTML via
`dev/page.py`.

    shiton cc -o OUT.wasm|OUT.go|OUT.py|OUT.ir [--name NAME]
        [--flag NAME]... [--c NAMES.json]... FILE.sk|LIB.a...
    shiton ar -o OUT.a [--c NAMES.json]... FILE...
    shiton ar -t LIB.a
    shiton check [--flag NAME]... [--c NAMES.json]... FILE.sk|LIB.a...
    shiton fmt FILE.sk...

`fmt` writes files in canonical style; `check` validates a program without
emitting code; `ar` packs `.sk` sources (checking their style), embedded assets,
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
flag queried by `when sk.NAME` and `// sk:build NAME`.

## Self-Hosting Bootstrap

Shiton compiles itself starting from only Python and Go:

    bin/sk/shiton.py (Python) -> shiton.go -> first shiton (Go)
    first shiton              -> shiton.go -> shiton (Go)
    shiton                    -> shiton.go (byte-identical fixpoint)

Compiler capabilities are controlled by build flags (`to_go`, `to_python`,
`to_wasm`, `style`):
- `bin/sk/shiton.py` (the checked-in bootstrap seed) has `to_go` and
  `to_python` without `style`.
- `shiton_first` has `to_go` and `style`.
- `shiton` has all four.

To refresh the bootstrap seed after language or compiler changes:

    ./build shiton_seed && cp .build/bin/shiton/seed/shiton.py bin/sk/shiton.py

## Repository Layout

- `bin/shiton/` — the compiler (`archive.sk`, `source.sk`, `flags.sk`,
  `tree.sk`, `parse.sk`, `walk.sk`, `style.sk`, `types.sk`, `numbers.sk`,
  `names.sk`, `typed.sk`, `intrinsics.sk`, `program.sk`, `check.sk`, `calls.sk`,
  `steps.sk`, `errors.sk`, `out.sk`, `escape.sk`, `wasm.sk`, `go.sk`,
  `python.sk`, `main.sk`), embedded runtimes (`rt.go`, `rt.py`), embedded ABI
  manifests (`host.json`, `wasi.json`), and `c.py` (Clang header extractor).
- `bin/sk/shiton.py` — checked-in Python bootstrap seed.
- `bin/skrun/` — WASI + `shiton_gc` Wasm runner built on `wazero` (supports
  `-interpreter`, `-chaos`, `-chaos-inplace`, and `-memory SIZE`).
- `lib/sk/` — layered standard library packed into `libsk.a`, covering core
  types, slices, `Vec`/`Map`/`HashMap`/`Ring`/`Str`, `io.sk` streaming
  interfaces, Wasm bulk memory & GC (`mem_wasm.sk`, `gc_wasm.sk`), WASI OS/I/O
  (`os_wasi.sk`, `file_wasi.sk`, `time_wasi.sk` under `// sk:build wasi`), and
  host OS/I/O (`os_host.sk`, `file_host.sk` under `// sk:build host`).
- `tst/` — language, runtime, GC stress, self-host fixpoint, and specification
  tests (`test_sk.py`, `test_shiton.py`, `test_language.py`).

## Building and Testing

    ./build shiton        # bootstrap compiler
    ./build libsk         # build libsk.a
    ./build skrun         # build wazero WASI+GC runner
    ./build language      # render LANGUAGE.md to HTML
    ./build test          # run test_sk, test_shiton, and test_language
