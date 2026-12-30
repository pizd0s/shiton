#!/usr/bin/env python3
"""The driver of stdlib_monkey.sk: the program once for each call of the system it makes, with that call failing.

SK_MONKEY=N has the N-th call fail (lib/sk/monkey.sk), and the monkey says so;
a run in which it says nothing had fewer calls than N, and that is where the
walk through them stops. Whatever fails, the program is to go on or to say why
it is over: 0, 1 from fatal, 134 from a check that stops it, and nothing that
is the fall of what runs it.
"""
import os

import run

FELL = ("panic:", "Traceback", "wasm error", "goroutine ", "unreachable")


def main():
    args = run.parse_args()
    args.no_chaos = True
    run.require_exit0(args)
    wrong = []

    for label, cmd in run.target_commands(args):
        failed = 0

        for call in range(1, 10_000):
            res = run.run_cmd(cmd, env=dict(os.environ, SK_MONKEY=str(call)))
            said = res.stderr.decode(errors="replace")

            if f"sk: the monkey fails call {call}\n" not in said:
                break

            failed += 1

            if res.returncode not in (0, 1, 134) or any(word in said for word in FELL):
                wrong.append(f"[{label}] with call {call} failing: is over with {res.returncode}:\n{said}")

        if failed < 5:
            wrong.append(f"[{label}] the monkey failed {failed} calls, and there are more")

    if wrong:
        raise SystemExit("\n\n".join(wrong))


if __name__ == "__main__":
    main()
