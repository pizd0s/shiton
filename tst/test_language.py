#!/usr/bin/env python3
"""The text on the language, LANGUAGE.md, is a program: what its pieces of code
say to be so is so; what it says not to compile does not, in the words it gives;
and each function there is called. The page made of it has an end for each tag.

    test_language.py <skrun> <language.wasm> <shiton>
"""
import re
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dev"))

import page  # noqa: E402


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.open = []

    def handle_starttag(self, tag, _):
        if tag != "meta":
            self.open.append(tag)

    def handle_endtag(self, tag):
        assert self.open and self.open.pop() == tag, (tag, self.open, self.getpos())


def rejected(shiton, codes):
    """What of the wrong is right, or is wrong for another reason."""
    library = [str(path) for path in sorted((ROOT / "lib" / "sk").glob("*.sk"))]
    wasi = str(ROOT / "bin" / "shiton" / "wasi.json")

    with tempfile.TemporaryDirectory() as where:
        right, wrong = Path(where, "right.sk"), Path(where, "wrong.sk")
        right.write_text("\n\n".join(code for word, code in codes if word == ""))

        for word, code in codes:
            if word != "wrong":
                continue

            wrong.write_text(code)
            got = subprocess.run(
                [shiton, "check", "--flag", "wasi", "--c", wasi, *library, str(right), str(wrong)],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
            )
            said, want = got.stdout + got.stderr, code.splitlines()[0].removeprefix("// ")

            if not got.returncode or "wrong.sk:" not in said or want not in said:
                yield "---\n%s  says, with status %d: %s" % (code, got.returncode, said)


def uncalled(code):
    """The functions that nobody names but where they are."""
    entries = set(re.findall(r"(?m)^@entry\n(?:@\w+(?:\([^)]*\))?\n)*fn (\w+)", code))
    for name in dict.fromkeys(re.findall(r"(?m)^fn (\w+)", code)):
        if name not in entries and len(re.findall(r"\b%s\b" % name, code)) == len(re.findall(r"(?m)^fn %s\b" % name, code)):
            yield "nobody calls " + name


def main():
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)

    skrun, program, shiton = sys.argv[1:]
    text = (ROOT / "LANGUAGE.md").read_text()
    codes = [(word, code) for language, word, code in page.codes(text) if language == "sk"]
    failed = [*rejected(shiton, codes), *uncalled("".join(code for word, code in codes if word not in ("wrong", "library")))]

    ran = subprocess.run([skrun, program], stdin=subprocess.DEVNULL, capture_output=True)
    if ran.returncode or ran.stdout or ran.stderr:
        failed.append("language: status %d: %s" % (ran.returncode, (ran.stdout + ran.stderr).decode(errors="replace")))

    tags = Tags()
    tags.feed(page.page(text))
    failed += ["no end of " + tag for tag in tags.open]
    print("\n".join(failed), end="\n" * bool(failed))
    print("the text on the language: %d pieces of code: %s" % (len(codes), "%d failed" % len(failed) if failed else "OK"))
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
