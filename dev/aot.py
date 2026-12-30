#!/usr/bin/env python3
"""Make a module of WebAssembly an object of x86-64 that skrun runs.

    aot.py <aot> <module.wasm> <object> [--checked | an option of aot...]

The object is for skrun alone (aot --guarded): its code does not look whether
an address is in the memory, as skrun keeps closed all that is past its end;
and the code of a module with the collector of shiton_gc has the memory at its
own addresses, where skrun has it (bin/aot/README.md). With --checked it does
look, as the kernel's vm has it, which skrun runs too.

aot is the compiler of pizd0s/kernel (bin/aot/aot.sk), built here as a
program of this machine. It makes an object in three runs, a pass each, and
knows what it reads and writes by the number of the descriptor alone:

    aot 1    the module, 0, to what the next passes need of it first, 1
    aot 2    the module, 0, and that, 3, to the code, 1, and where it is, 4
    aot 3    the code, 0, with both of those, 3 and 4, and the module, 5,
             to the object, 1
"""
import fcntl
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def one(compiler, options, files):
    """A run of the compiler with a file at each descriptor: a path, and whether it is written."""
    opened = {
        at: os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC if written else os.O_RDONLY, 0o644)
        for at, (path, written) in files.items()
    }

    def placed():
        # First all of them out of the way, so that none is put over one
        # that is yet to be.
        above = [(fcntl.fcntl(fd, fcntl.F_DUPFD, 64), at) for at, fd in opened.items()]

        for fd, at in above:
            os.dup2(fd, at)

    try:
        status = subprocess.run([compiler, *options], preexec_fn=placed, pass_fds=[at for at in files if at > 2]).returncode
    finally:
        for fd in opened.values():
            os.close(fd)

    # What is wrong with the module the compiler said itself.
    if status:
        raise SystemExit(f"aot {options[0]}: status {status}")


def main():
    compiler, module, output, *options = sys.argv[1:]
    options = [] if options == ["--checked"] else options or ["--guarded"]
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    # No half of an object where one is looked for.
    made = output + ".part"

    with tempfile.TemporaryDirectory(prefix="aot-") as work:
        first, code, places = (os.path.join(work, name) for name in ("first", "code", "places"))

        one(compiler, ["1", *options], {0: (module, False), 1: (first, True)})
        one(compiler, ["2", *options], {0: (module, False), 1: (code, True), 3: (first, False), 4: (places, True)})
        one(compiler, ["3", *options], {0: (code, False), 1: (made, True), 3: (first, False), 4: (places, False), 5: (module, False)})

    os.replace(made, output)


if __name__ == "__main__":
    main()
