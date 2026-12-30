#!/usr/bin/env python3
"""The driver of stdlib_host.sk: once as it is, and once where there is no directory any more."""
import os
import subprocess
import tempfile

import run


def main():
    args = run.parse_args()
    run.require_exit0(args)
    wrong = []

    for label, cmd in run.target_commands(args, ["nowhere"]):
        gone = tempfile.mkdtemp(prefix="stdlib_host.")
        # The directory is taken away after the program is there, and before it begins.
        res = subprocess.run(
            [str(part) for part in cmd], cwd=gone, preexec_fn=lambda: os.rmdir(gone),
            stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
        )

        if res.returncode != 0:
            wrong.append(f"[{label}] nowhere: is over with {res.returncode}:\n{res.stderr.decode(errors='replace')}")

    if wrong:
        raise SystemExit("\n\n".join(wrong))


if __name__ == "__main__":
    main()
