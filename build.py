import build
import shutil


def tool(name):
    path = shutil.which(name)

    if path is None:
        raise RuntimeError(f"{name} is not on PATH")

    return path


def touch(path):
    return [
        "python3",
        "-c",
        f"from pathlib import Path; p=Path(r'{path}'); p.parent.mkdir(parents=True, exist_ok=True); p.touch()",
    ]


CLANG = tool("clang")
GO = tool("go")

# The standard library, packed into libsk.a by `shiton ar`: each file says
# which targets build it (`// sk:build`), so one .a serves all targets.
SK_CORE = build.glob("$(S)/lib/sk/*.sk")

# Self-hosting bootstrap of the compiler:
#   bin/sk/shiton.py (Python) -> first/shiton.go -> first/shiton (Go)
#   first/shiton              -> go/shiton.go    -> shiton (Go)
#   shiton                    -> again/shiton.go (fixpoint), shiton.py, seed/shiton.py
SHITON_SEED = "$(S)/bin/sk/shiton.py"
SHITON_EMBEDDED = [
    "$(S)/bin/shiton/wasi.json",
    "$(S)/bin/shiton/rt.go",
    "$(S)/bin/shiton/rt.py",
]
SHITON_ALL = ["to_go", "to_python", "to_wasm", "style"]
SHITON_FIRST = ["to_go", "style"]
SHITON_SEEDS = ["to_go", "to_python"]
SHITON_SRCS = build.glob("$(S)/bin/shiton/*.sk")
SHITON = [*SK_CORE, *SHITON_SRCS]


def shiton_by(name, compiler, output, *made, inputs=(), flags=SHITON_ALL, libs=()):
    srcs = SHITON_SRCS if libs else SHITON
    return command(
        name=name,
        inputs=[*srcs, *SHITON_EMBEDDED, *inputs],
        outputs=[output],
        deps=[*made, *libs],
        cmd=[
            *compiler, "cc", "--name", "shiton",
            *(arg for flag in flags for arg in ("--flag", flag)),
            "-o", output,
            *(lib.outputs[0] for lib in libs),
            *srcs,
        ],
        descr="SK",
        color="cyan",
    )


def go_program(name, source, output):
    return command(
        name=name,
        inputs=["$(S)/dev/go.py"],
        outputs=[output],
        deps=[source],
        cmd=["python3", "$(S)/dev/go.py", "build", GO, source.outputs[0], output],
        descr="GO",
        color="light-blue",
    )


shiton_first_go = shiton_by(
    "shiton_first_go", ["python3", SHITON_SEED], "$(B)/bin/shiton/first/shiton.go",
    inputs=[SHITON_SEED], flags=SHITON_FIRST,
)
shiton_first = go_program("shiton_first", shiton_first_go, "$(B)/bin/shiton/first/shiton")
shiton_go = shiton_by("shiton_go", [shiton_first.outputs[0]], "$(B)/bin/shiton/go/shiton.go", shiton_first)
shiton = go_program("shiton", shiton_go, "$(B)/bin/shiton/shiton")

libsk = command(
    name="libsk",
    inputs=[*SK_CORE],
    outputs=["$(B)/lib/sk/libsk.a"],
    deps=[shiton],
    cmd=[shiton.outputs[0], "ar", "-o", "$(B)/lib/sk/libsk.a", *SK_CORE],
    descr="AR",
    color="cyan",
)

# Ragel-to-Shiton state machine compiler (depends only on lib/sk).
RAGEL_SRCS = build.glob("$(S)/bin/ragel/*.sk")
ragel_go = command(
    name="ragel_go",
    inputs=[*RAGEL_SRCS],
    outputs=["$(B)/bin/ragel/ragel.go"],
    deps=[shiton, libsk],
    cmd=[shiton.outputs[0], "cc", "-o", "$(B)/bin/ragel/ragel.go", libsk.outputs[0], *RAGEL_SRCS],
    descr="SK",
    color="cyan",
)
ragel = go_program("ragel", ragel_go, "$(B)/bin/ragel/ragel")
ragel_wasm = command(
    name="ragel_wasm",
    inputs=[*RAGEL_SRCS],
    outputs=["$(B)/bin/ragel/ragel.wasm"],
    deps=[shiton, libsk],
    cmd=[shiton.outputs[0], "cc", "-o", "$(B)/bin/ragel/ragel.wasm", libsk.outputs[0], *RAGEL_SRCS],
    descr="SK",
    color="cyan",
)

# JSON and TOML parser library (lib/parse -> libparse.a).
PARSE_SRCS = build.glob("$(S)/lib/parse/*.sk")
parse_json_scan = command(
    name="parse_json_scan",
    inputs=["$(S)/lib/parse/json.rl"],
    outputs=["$(B)/lib/parse/json_scan.sk"],
    deps=[ragel],
    cmd=[ragel.outputs[0], "-o", "$(B)/lib/parse/json_scan.sk", "$(S)/lib/parse/json.rl"],
    descr="RL",
    color="magenta",
)
parse_toml_scan = command(
    name="parse_toml_scan",
    inputs=["$(S)/lib/parse/toml.rl"],
    outputs=["$(B)/lib/parse/toml_scan.sk"],
    deps=[ragel],
    cmd=[ragel.outputs[0], "-o", "$(B)/lib/parse/toml_scan.sk", "$(S)/lib/parse/toml.rl"],
    descr="RL",
    color="magenta",
)
libparse = command(
    name="libparse",
    inputs=[*PARSE_SRCS],
    outputs=["$(B)/lib/parse/libparse.a"],
    deps=[shiton, parse_json_scan, parse_toml_scan],
    cmd=[
        shiton.outputs[0], "ar", "-o", "$(B)/lib/parse/libparse.a",
        *PARSE_SRCS, parse_json_scan.outputs[0], parse_toml_scan.outputs[0],
    ],
    descr="AR",
    color="cyan",
)

shiton_again = shiton_by("shiton_again", [shiton.outputs[0]], "$(B)/bin/shiton/again/shiton.go", shiton, libs=[libsk])
shiton_python = shiton_by("shiton_python", [shiton.outputs[0]], "$(B)/bin/shiton/shiton.py", shiton, libs=[libsk])
shiton_seed = shiton_by("shiton_seed", [shiton.outputs[0]], "$(B)/bin/shiton/seed/shiton.py", shiton, flags=SHITON_SEEDS, libs=[libsk])

# WASI + shiton_gc runner built on wazero.
skrun_modules = command(
    name="skrun_modules",
    local=True,
    inputs=["$(S)/dev/go.py", "$(S)/bin/skrun/go.mod", "$(S)/bin/skrun/go.sum"],
    outputs=["$(B)/bin/skrun/modules.tar"],
    cmd=["python3", "$(S)/dev/go.py", "download", GO, "$(S)/bin/skrun", "$(B)/bin/skrun/modules.tar"],
    descr="FE",
    color="blue",
)

skrun = command(
    name="skrun",
    inputs=[*build.glob("$(S)/bin/skrun/*.go"), "$(S)/bin/skrun/go.mod", "$(S)/bin/skrun/go.sum", "$(S)/dev/go.py"],
    outputs=["$(B)/bin/skrun/skrun"],
    deps=[skrun_modules],
    cmd=["python3", "$(S)/dev/go.py", "build", GO, "$(S)/bin/skrun", "$(B)/bin/skrun/skrun", "--modules", skrun_modules.outputs[0]],
    descr="GO",
    color="light-blue",
)

# Runtime test program (WASI wasm + host Go).
SK_EMBEDDED = "$(S)/tst/sk/told.bin"
SK_RUN_SRCS = ["$(S)/tst/sk/common.sk", "$(S)/tst/sk/run.sk", "$(S)/tst/sk/shapes.sk"]
sk_run = command(
    name="sk_run",
    inputs=[*SK_RUN_SRCS, SK_EMBEDDED],
    outputs=["$(B)/tst/sk/run.wasm"],
    deps=[shiton, libsk],
    cmd=[shiton.outputs[0], "cc", "-o", "$(B)/tst/sk/run.wasm", libsk.outputs[0], *SK_RUN_SRCS],
    descr="SK",
    color="cyan",
)
sk_run_go = go_program("sk_run_go", command(
    name="run_go",
    inputs=[*SK_RUN_SRCS, SK_EMBEDDED],
    outputs=["$(B)/tst/sk/run.go"],
    deps=[shiton, libsk],
    cmd=[shiton.outputs[0], "cc", "-o", "$(B)/tst/sk/run.go", libsk.outputs[0], *SK_RUN_SRCS],
    descr="SK",
    color="cyan",
), "$(B)/tst/sk/run_go")

# C header extraction fixture (tst/sk/c/include/odd.h).
sk_names = command(
    name="sk_names",
    inputs=[*build.glob("$(S)/tst/sk/sys/*.h"), "$(S)/tst/sk/c/include/odd.h", "$(S)/bin/shiton/c.py"],
    outputs=["$(B)/tst/sk/names.json"],
    cmd=["python3", "$(S)/bin/shiton/c.py", CLANG, "$(B)/tst/sk/names.json", "$(S)/tst/sk/sys", "--of", "$(S)/tst/sk/c", "odd.h"],
    descr="HD",
    color="green",
)

# Language specification as HTML page and runnable WASI wasm program.
LANGUAGE = "$(S)/LANGUAGE.md"
language_page = command(
    name="language",
    inputs=[LANGUAGE, "$(S)/dev/page.py"],
    outputs=["$(B)/doc/language.html"],
    cmd=["python3", "$(S)/dev/page.py", LANGUAGE, "-o", "$(B)/doc/language.html"],
    descr="MD",
    color="cyan",
)
language_code = command(
    name="language_code",
    inputs=[LANGUAGE, "$(S)/dev/page.py"],
    outputs=["$(B)/tst/language/language.sk"],
    cmd=["python3", "$(S)/dev/page.py", LANGUAGE, "--code", "-o", "$(B)/tst/language/language.sk"],
    descr="MD",
    color="cyan",
)
language_wasm = command(
    name="language_wasm",
    inputs=[],
    outputs=["$(B)/tst/language/language.wasm"],
    deps=[shiton, libsk, language_code],
    cmd=[shiton.outputs[0], "cc", "-o", "$(B)/tst/language/language.wasm", libsk.outputs[0], language_code.outputs[0]],
    descr="SK",
    color="cyan",
)

# Test suites.
test_sk = command(
    name="test_sk",
    inputs=[
        "$(S)/tst/test_sk.py",
        "$(S)/bin/shiton/wasi.json",
        "$(S)/tst/sk/c/mock_c.json",
        "$(S)/tst/sk/c/names.json",
        *SK_CORE,
    ],
    outputs=["$(B)/tst/sk.stamp"],
    deps=[skrun, sk_run, shiton, sk_names],
    cmd=[
        [
            "python3", "$(S)/tst/test_sk.py",
            skrun.outputs[0], sk_run.outputs[0], shiton.outputs[0],
            "$(S)/bin/shiton/wasi.json", "$(S)/tst/sk/c/mock_c.json", sk_names.outputs[0],
        ],
        touch("$(B)/tst/sk.stamp"),
    ],
    env={"PYTHONDONTWRITEBYTECODE": "1"},
    descr="TS",
    color="green",
)

test_shiton = command(
    name="test_shiton",
    inputs=[
        "$(S)/tst/test_shiton.py",
        "$(S)/tst/test_sk.py",
        "$(S)/tst/sk/c/mock_c.json",
        *SHITON_EMBEDDED,
        SK_EMBEDDED,
        *build.glob("$(S)/bin/**/*.sk"),
        *build.glob("$(S)/lib/**/*.sk"),
        *build.glob("$(S)/tst/**/*.sk"),
    ],
    outputs=["$(B)/tst/shiton.stamp"],
    deps=[shiton_python, shiton_seed, shiton, shiton_go, shiton_again, sk_run_go, sk_names],
    cmd=[
        [
            "python3", "$(S)/tst/test_shiton.py",
            shiton_python.outputs[0], shiton_seed.outputs[0], shiton.outputs[0],
            shiton_go.outputs[0], shiton_again.outputs[0], sk_run_go.outputs[0],
            "$(S)/bin/shiton/wasi.json", "$(S)/tst/sk/c/mock_c.json", sk_names.outputs[0],
        ],
        touch("$(B)/tst/shiton.stamp"),
    ],
    env={"PYTHONDONTWRITEBYTECODE": "1"},
    descr="TS",
    color="green",
)

test_language = command(
    name="test_language",
    inputs=["$(S)/tst/test_language.py", LANGUAGE, "$(S)/dev/page.py", "$(S)/bin/shiton/wasi.json", *SK_CORE],
    outputs=["$(B)/tst/language.stamp"],
    deps=[skrun, language_wasm, shiton],
    cmd=[
        ["python3", "$(S)/tst/test_language.py", skrun.outputs[0], language_wasm.outputs[0], shiton.outputs[0]],
        touch("$(B)/tst/language.stamp"),
    ],
    env={"PYTHONDONTWRITEBYTECODE": "1"},
    descr="TS",
    color="green",
)

# Parser test program (WASI wasm + host Go).
PARSE_RUN_SRCS = ["$(S)/tst/parse/run.sk"]
parse_run = command(
    name="parse_run",
    inputs=[*PARSE_RUN_SRCS],
    outputs=["$(B)/tst/parse/run.wasm"],
    deps=[shiton, libsk, libparse],
    cmd=[shiton.outputs[0], "cc", "-o", "$(B)/tst/parse/run.wasm", libsk.outputs[0], libparse.outputs[0], *PARSE_RUN_SRCS],
    descr="SK",
    color="cyan",
)
parse_run_go = go_program("parse_run_go", command(
    name="parse_run_go_src",
    inputs=[*PARSE_RUN_SRCS],
    outputs=["$(B)/tst/parse/run.go"],
    deps=[shiton, libsk, libparse],
    cmd=[shiton.outputs[0], "cc", "-o", "$(B)/tst/parse/run.go", libsk.outputs[0], libparse.outputs[0], *PARSE_RUN_SRCS],
    descr="SK",
    color="cyan",
), "$(B)/tst/parse/run_go")

test_parse = command(
    name="test_parse",
    inputs=[
        "$(S)/tst/test_parse.py",
        "$(S)/lib/parse/json.rl",
        "$(S)/lib/parse/toml.rl",
        "$(S)/bin/shiton/wasi.json",
        "$(S)/tst/sk/c/mock_c.json",
        "$(S)/tst/sk/c/names.json",
        *PARSE_SRCS,
        *PARSE_RUN_SRCS,
    ],
    outputs=["$(B)/tst/parse.stamp"],
    deps=[skrun, parse_run, parse_run_go, shiton, libsk, libparse, ragel, ragel_wasm],
    cmd=[
        [
            "python3", "$(S)/tst/test_parse.py",
            skrun.outputs[0], parse_run.outputs[0], parse_run_go.outputs[0],
            shiton.outputs[0], libsk.outputs[0], libparse.outputs[0],
            ragel.outputs[0], ragel_wasm.outputs[0],
        ],
        touch("$(B)/tst/parse.stamp"),
    ],
    env={"PYTHONDONTWRITEBYTECODE": "1"},
    descr="TS",
    color="green",
)

group("test", test_sk, test_shiton, test_language, test_parse)
group("all", shiton, libsk, ragel, libparse, skrun, language_page)
