#!/usr/bin/env python3
"""Say which statements of the sources the tests come to.

    cover.py --source <dir> [--archive <name.a>=<dir>]... [--only <dir>]...
             [--binary <dir>]... [--min <percent>] -o <out dir>
             <file.cover|file.hits|dir>...

A program made by `shiton cc --flag coverage` writes OUT.cover, which says what
its statements are and which of them are in what is made; and each run of it
with SK_COVERAGE=<dir> puts its hits after those of the runs before, in
<dir>/NAME.hits (bin/shiton/cover.sk, lib/sk/cover.sk). This reads all there
are of both, in the files and directories it is given, and says of each
statement of the sources, by its file, line and column, that it is

    covered  a run came to it, or the compiler did, making a value it is to
             know;
    missed   no run came to it: it is in a program none of whose runs did, or
             it is of a library and in no program at all, so no test is of it;
    dead     it is of a program's own sources, those under --binary, and in no
             program: nothing there leads to it, and it is to be taken away.

A file is named as the program was given it. One of an archive is
ARCHIVE/NAME, and --archive says where the sources of an archive are, under
--source; what is not under --source is left out, and so is what is under none
of --only, when there are any. A source that is in no program at all is said
too.

It writes, in the directory of -o:

    summary.txt    a line of counts for each file, and one for all;
    missed.txt     path:line:column: the function, of what is missed; a
                   function that is in no program is one line;
    dead.txt       the same of what is dead;
    coverage.json  all of it, for other programs;
    lcov.info      the lines, as lcov and those that read its files have them.

--min makes less than so many percent covered an error, and so anything dead
and any source in no program.
"""
import argparse
import json
import os
import sys
from pathlib import Path


class Map:
    """What one OUT.cover says: the statements of a program, by their numbers."""

    def __init__(self, path):
        self.path = path
        self.name = None
        self.count = 0
        self.files = []
        self.at = {}  # number -> (file, line, column, the function's line, its name, made: 2 by the compiler itself)
        lines = Path(path).read_text().split("\n")

        if lines[0] != "shiton coverage 1":
            raise SystemExit(f"{path}: not a file of shiton's coverage")

        file = fn = None

        for line in lines[1:]:
            word, _, rest = line.partition(" ")

            if word == "name":
                self.name = rest
            elif word == "count":
                self.count = int(rest)
            elif word == "file":
                file = rest
                self.files.append(rest)
            elif word == "fn":
                at, _, name = rest.partition(" ")
                fn = int(at), name
            elif word == "at":
                number, at, column, made = map(int, rest.split())
                self.at[number] = file, at, column, *fn, made
            elif line:
                raise SystemExit(f"{path}: {line!r}?")

        if self.name is None or len(self.at) != self.count:
            raise SystemExit(f"{path}: it says {self.count} statements and has {len(self.at)}")


def hits(path, count):
    """The numbers the runs of a program came to: its file is so many bytes for each run."""
    data, size = Path(path).read_bytes(), (max(count, 1) + 7) // 8

    if len(data) % size:
        raise SystemExit(f"{path}: {len(data)} bytes are no runs of {size} bytes each")

    any_ = 0

    for at in range(0, len(data), size):
        any_ |= int.from_bytes(data[at:at + size], "little")

    all_ = any_.to_bytes(size, "little")

    return {n for n in range(count) if all_[n >> 3] >> (n & 7) & 1}, len(data) // size


def found(paths):
    """The .cover and .hits files there are, in what is given and under it."""
    for path in paths:
        if os.path.isdir(path):
            for where, dirs, names in os.walk(path):
                dirs.sort()

                for name in sorted(names):
                    if name.endswith((".cover", ".hits")):
                        yield os.path.join(where, name)
        else:
            yield path


class Sources:
    """Where a file a program was given is in the sources, if it is there."""

    def __init__(self, root, archives, only):
        self.root = Path(root).resolve()
        self.archives = dict(archives)
        self.only = [Path(of).as_posix().rstrip("/") + "/" for of in only]
        self.known = {}

    def of(self, said):
        if said not in self.known:
            self.known[said] = self.find(said)

        return self.known[said]

    def find(self, said):
        path = Path(said)

        if path.parent.name in self.archives:
            path = self.root / self.archives[path.parent.name] / path.name
        elif not path.is_absolute():
            return None

        try:
            rel = path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return None

        if not (self.root / rel).is_file() or self.only and not rel.startswith(tuple(self.only)):
            return None

        return rel

    def all(self):
        """The sources there are to be covered: those of --only, or of the archives."""
        dirs = self.only or sorted({of.rstrip("/") + "/" for of in self.archives.values()})

        return sorted(path.relative_to(self.root).as_posix() for of in dirs for path in (self.root / of).glob("*.sk"))


def line_of(path, one, said):
    return "%s:%d:%d: %s%s" % (path, one["line"], one["column"], one["fn"], said)


def main():
    parser = argparse.ArgumentParser(usage=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--archive", action="append", default=[])
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--binary", action="append", default=[])
    parser.add_argument("--min", type=float)
    parser.add_argument("-o", dest="out", required=True)
    parser.add_argument("paths", nargs="+")
    args = parser.parse_args()
    sources = Sources(args.source, (of.split("=", 1) for of in args.archive), args.only)
    binaries = tuple(Path(of).as_posix().rstrip("/") + "/" for of in args.binary)
    files = sorted(set(found(args.paths)))
    maps = [Map(path) for path in files if path.endswith(".cover")]
    by_name, ran = {}, {}

    for of in maps:
        if by_name.setdefault(of.name, of).at != of.at:
            raise SystemExit(f"{of.path} and {by_name[of.name].path}: two programs are {of.name}")

    for path in files:
        if path.endswith(".hits"):
            name = os.path.basename(path)[:-len(".hits")]

            if name not in by_name:
                raise SystemExit(f"{path}: the runs of a program that no .cover here is of")

            got, runs = hits(path, by_name[name].count)
            was = ran.setdefault(name, [set(), 0])
            was[0] |= got
            was[1] += runs

    # A statement of the sources: [in a program, come to, the function's line, its name].
    all_, programs = {}, []

    for of in by_name.values():
        got, runs = ran.get(of.name, (set(), 0))
        programs.append({"name": of.name, "map": of.path, "runs": runs, "statements": of.count, "hit": len(got)})

        for number, (file, line, column, fn_line, fn_name, made) in of.at.items():
            if number in got and not made:
                raise SystemExit(f"{of.path}: a run came to {file}:{line}:{column}, which it says is not in the program")

            path = sources.of(file)

            if path is not None:
                one = all_.setdefault((path, line, column), [False, False, fn_line, fn_name])
                one[0] = one[0] or made != 0
                one[1] = one[1] or number in got or made == 2

    by_file = {}

    for (path, line, column), (made, hit, fn_line, fn_name) in sorted(all_.items()):
        state = "covered" if hit else "missed" if made or not path.startswith(binaries) or not binaries else "dead"
        by_file.setdefault(path, []).append({"line": line, "column": column, "fn": fn_name, "fn_line": fn_line, "state": state, "built": made})

    somewhere = {sources.of(file) for of in by_name.values() for file in of.files}
    nowhere = [path for path in sources.all() if path not in somewhere]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    total, rows = {"covered": 0, "missed": 0, "dead": 0}, []

    for path, of in sorted(by_file.items()):
        counts = {state: sum(one["state"] == state for one in of) for state in total}
        rows.append((path, counts))

        for state in total:
            total[state] += counts[state]

    def percent(counts):
        alive = counts["covered"] + counts["missed"]

        return 100.0 * counts["covered"] / alive if alive else 100.0

    width = max([len(path) for path, _ in rows] + [5])
    lines = ["%-*s %8s %8s %8s %8s" % (width, "file", "covered", "missed", "dead", "percent")]
    lines += ["%-*s %8d %8d %8d %7.1f%%" % (width, path, counts["covered"], counts["missed"], counts["dead"], percent(counts)) for path, counts in rows]
    lines += ["%-*s %8d %8d %8d %7.1f%%" % (width, "all", total["covered"], total["missed"], total["dead"], percent(total))]
    lines += ["", "in no program: " + " ".join(nowhere)] * bool(nowhere)
    lines += ["", "programs: %d, of which %d ran, %d runs in all" % (len(programs), sum(of["runs"] > 0 for of in programs), sum(of["runs"] for of in programs))]
    (out / "summary.txt").write_text("\n".join(lines) + "\n")
    missed, dead = [], []

    for path, of in sorted(by_file.items()):
        fns = {}

        for one in of:
            fns.setdefault((one["fn_line"], one["fn"]), []).append(one)

        for (fn_line, fn_name), ones in sorted(fns.items()):
            # A function no program has is said once, not by each of its statements.
            if not any(one["built"] for one in ones):
                to = dead if ones[0]["state"] == "dead" else missed
                to.append("%s:%d: %s: in no program, all %d statements" % (path, fn_line, fn_name, len(ones)))
                continue

            for one in ones:
                if one["state"] == "missed":
                    missed.append(line_of(path, one, "" if one["built"] else ": in no program"))
                elif one["state"] == "dead":
                    dead.append(line_of(path, one, ""))

    (out / "missed.txt").write_text("".join(line + "\n" for line in missed))
    (out / "dead.txt").write_text("".join(line + "\n" for line in dead))
    (out / "coverage.json").write_text(json.dumps({"total": total, "percent": percent(total), "files": by_file, "in_no_program": nowhere, "programs": sorted(programs, key=lambda of: of["name"])}, indent=1, sort_keys=True) + "\n")
    info = []

    for path, of in sorted(by_file.items()):
        by_line = {}

        for one in of:
            if one["state"] != "dead":
                by_line[one["line"]] = by_line.get(one["line"], True) and one["state"] == "covered"

        info += ["SF:" + path, *("DA:%d,%d" % (line, hit) for line, hit in sorted(by_line.items())), "LF:%d" % len(by_line), "LH:%d" % sum(by_line.values()), "end_of_record"]

    (out / "lcov.info").write_text("".join(line + "\n" for line in info))
    print("coverage: %.1f%% of %d statements, %d missed, %d dead%s" % (percent(total), total["covered"] + total["missed"], total["missed"], total["dead"], ", %d sources in no program" % len(nowhere) if nowhere else ""))

    if args.min is not None and (percent(total) < args.min or total["dead"] or nowhere):
        sys.exit("coverage: less than %g%%, or something is dead: see %s" % (args.min, out / "summary.txt"))


if __name__ == "__main__":
    main()
