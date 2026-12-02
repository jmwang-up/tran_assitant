"""Build the offline dictionary subset from pinned ECDICT and checked CET headword lists."""
import argparse
import csv
from pathlib import Path
import re


TRACKS = ("cet4", "cet6", "ky", "ielts", "toefl")
HEADWORD = re.compile(r"[^\W\d_]+(?:[-' ][^\W\d_]+)*")
CJK = re.compile(r"[\u3400-\u9fff]")
POS = {"a.": "形容词", "adj.": "形容词", "ad.": "副词", "adv.": "副词", "aux.": "助动词",
       "conj.": "连词", "interj.": "感叹词", "int.": "感叹词", "n.": "名词", "num.": "数词",
       "prep.": "介词", "pron.": "代词", "v.": "动词", "vi.": "不及物动词", "vt.": "及物动词",
       "art.": "冠词", "det.": "限定词", "pl.": "复数"}


def headwords(path):
    return {line.strip().lower() for line in path.read_text("utf-8").splitlines() if line.strip()}


def gloss(raw):
    lines = [s.strip() for s in raw.replace(r"\r", "").split(r"\n") if CJK.search(s)]
    ordinary = [s for s in lines if not s.startswith("[")]
    parts = []
    for line in (ordinary or lines)[:3]:
        prefix, _, tail = line.partition(" ")
        tag = POS.get(prefix)
        if tag:
            parts.append((tag, tail.strip()))
        else:
            parts.append(("", line))
    if len(parts) == 1:
        return parts[0]
    return "", "；".join(" ".join(x for x in part if x) for part in parts)


def build(source, cet4, cet6, output, fixes_path, cet_display):
    entries = {}
    with fixes_path.open(encoding="utf-8", newline="") as stream:
        fixes = {row["word"]: row for row in csv.DictReader(stream, delimiter="\t")}

    with source.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            display = row["word"].strip()
            word = display.lower()
            if not HEADWORD.fullmatch(word):
                continue
            tags = set(row["tag"].split()) & {"ky", "ielts", "toefl"}
            if word in cet4:
                tags.add("cet4")
            if word in cet6:
                tags.add("cet6")
            if not tags or word in entries:
                continue
            pos, meaning = gloss(row["translation"])
            if meaning:
                freq = int(row["frq"] or 0) or int(row["bnc"] or 0) or 10**9
                entries[word] = (freq, tags, cet_display.get(word, word) if word in cet6 else display, pos, meaning)

    # Some multiword or accented CET entries lack a matching dictionary row.
    for word, fix in fixes.items():
        fallback_tags = {tag for tag, deck in (("cet4", cet4), ("cet6", cet6)) if word in deck}
        freq, tags, *_ = entries.get(word, (10**9, fallback_tags))
        if tags:
            entries[word] = (freq, tags, fix["display"], fix["pos"], fix["meaning"])

    with output.open("w", encoding="utf-8", newline="") as dest:
        writer = csv.writer(dest, delimiter="\t", lineterminator="\n")
        writer.writerow(("word", "tracks", "display", "pos", "meaning"))
        for word in sorted(entries, key=lambda w: (entries[w][0], w)):
            _, tags, display, pos, meaning = entries[word]
            writer.writerow((word, " ".join(k for k in TRACKS if k in tags), display, pos, meaning))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ecdict_csv", "cet4_headwords", "cet6_headwords", "output_tsv"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--cet-display", type=Path, required=True, help="case forms from extract_cet_headwords.py")
    args = parser.parse_args()
    with args.cet_display.open(encoding="utf-8", newline="") as stream:
        cet_display = dict(csv.reader(stream, delimiter="\t"))
    build(args.ecdict_csv, headwords(args.cet4_headwords), headwords(args.cet6_headwords),
          args.output_tsv, Path(__file__).with_name("vocabulary_gloss_fixes.tsv"), cet_display)
