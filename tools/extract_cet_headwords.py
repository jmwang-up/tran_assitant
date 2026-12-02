"""Extract study headwords from the NEEA 2016 CET syllabus PDF using MuPDF."""
from __future__ import annotations

import argparse
from hashlib import file_digest
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from unicodedata import normalize
from xml.etree import ElementTree


# Page coordinates and text corrections below are specific to this published edition.
PDF_SHA256 = "9166d3c03b7bc43abd9d9df91bd2ef8085b4419286f1e5ca100dea68f3cfd1f1"
TEXT_CORRECTIONS = {
    "accordingto": "according to", "babyboom": "baby boom", "oughtto": "ought to",
    "fulfil(": "fulfil(l)", "mo(u)": "mo(u)ld",
    "coup(d'état)": "coup", "Celsius/-cius": "Celsius", "sober/-re": "sober",
    "homosexual/homo": "homosexual",
}
REPLACED_SUFFIX_LENGTH = {"ise": 3, "yse": 3, "sy": 2, "tre": 3, "bre": 3, "ce": 2, "ice": 3}


def spellings(text: str):
    """Expand alternate spellings printed with slashes and optional letters in brackets."""
    previous = ""
    for variant in text.split("/"):
        if variant.startswith("-"):
            suffix = variant[1:]
            variant = previous[:-REPLACED_SUFFIX_LENGTH[suffix]] + suffix
        previous = variant
        yield re.sub(r"\([^)]*\)", "", variant).rstrip(".")
        yield variant.replace("(", "").replace(")", "").rstrip(".")


def extract(xml: Path) -> tuple[set[str], set[str], dict[str, str]]:
    basic, advanced = set(), set()
    capitalized = {}
    pages = ElementTree.parse(xml).getroot().findall("page")
    if len(pages) != 129:
        raise ValueError("The expected headword pages run from PDF page 21 through 149.")
    for page in pages:
        rows = 0
        for line in page.iter("line"):
            chars = list(line.iter("char"))
            first = chars[0]
            x, y = float(first.attrib["x"]), float(first.attrib["y"])
            # Main column and star start at the left margin. The next column contains derivations.
            if not (65 < x < 89 and 78 <= y <= 670):
                continue
            text = normalize("NFKC", "".join(ch.attrib["c"] for ch in chars)).strip()
            if not text or text.isdigit():
                continue
            rows += 1
            bucket = advanced if text.startswith("★") else basic
            # Some XML lines merge with the derivation column after a space.
            heading = text.lstrip("★ ").split()[0].replace("G", "-").replace(chr(0x1001B3), "'")
            heading = TEXT_CORRECTIONS.get(heading, heading)
            if page.attrib["id"] == "page41" and heading == "check":
                bucket.add("cheque")  # The superscripted second sense splits off the British spelling.
            for form in spellings(heading):
                key = form.lower()
                if not re.fullmatch(r"[a-zé]+(?:[- '][a-zé]+)*", key):
                    raise ValueError(f"Review unexpected entry {form!r} on {page.attrib['id']}.")
                bucket.add(key)
                if form != key:
                    capitalized[key] = form
        expected = 1 if page.attrib["id"] == "page149" else 42
        if rows != expected:
            raise ValueError(f"Found {rows} main-column entries on {page.attrib['id']}, expected {expected}.")
    return basic, basic | advanced, capitalized


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help="original NEEA 2016 syllabus PDF")
    parser.add_argument("output", type=Path, help="directory for the build-time text lists")
    args = parser.parse_args()
    with args.pdf.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != PDF_SHA256:
            parser.error("This PDF differs from the reviewed edition. Check its table layout before extracting.")
    with TemporaryDirectory() as folder:
        xml = Path(folder) / "cet.xml"
        subprocess.run(["mutool", "draw", "-q", "-F", "stext", "-o", xml, args.pdf, "21-149"], check=True)
        basic, inclusive, capitalized = extract(xml)
    args.output.mkdir(exist_ok=True, parents=True)
    for level, words in [(4, basic), (6, inclusive)]:
        (args.output / f"cet-{level}-allowed.txt").write_text(
            "".join(f"{word}\n" for word in sorted(words)), encoding="utf-8")
    (args.output / "cet-display.tsv").write_text(
        "".join(f"{key}\t{capitalized[key]}\n" for key in sorted(capitalized)), encoding="utf-8")


if __name__ == "__main__":
    main()
