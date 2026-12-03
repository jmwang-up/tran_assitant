"""Rebuild the shipped study-card IPA from pinned files (see docs/exam-vocabulary.md)."""
import argparse
import csv
import hashlib
from pathlib import Path
import subprocess

from translation_assistant.exam_vocabulary import get_word_card, vocabulary_words
from translation_assistant.exam_wordlists import EXAM_WORDS


DIGESTS = {
    "uk": "221394caef0cf723b4f2df81a98ac33191293257b88aed5b1fb89466d3a0dc77",
    "us": "2af6f154a5c363275f052d1f85acedef38ed185ca9745aa4314be77f6b70de67",
}


def read_dialect(path, dialect, words):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != DIGESTS[dialect]:
            raise ValueError(f"Unexpected ipa-dict {dialect} source: {path}")
    dialect_ipa = {}
    with path.open(encoding="utf-8") as stream:
        for word, raw in csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE):
            key = word.casefold()
            if key in words:
                variants = [f"/{value.strip(' /')}/" for value in raw.split(",")]
                dialect_ipa[key] = "、".join(dict.fromkeys(variants))
    return dialect_ipa


def rule_pronunciations(words, voice, executable, data_root):
    if not words:
        return {}
    command = [executable, "-q", "--ipa", "-v", voice, "--stdin"]
    if data_root:
        command.append(f"--path={data_root}")
    # A blank line makes each flashcard an independent utterance.
    entries = "\n\n".join(get_word_card(word).lemma for word in words) + "\n"
    result = subprocess.run(command, input=entries, text=True, encoding="utf-8",
                            check=True, capture_output=True)
    values = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if len(words) != len(values):
        raise ValueError(f"{voice} returned {len(values)} transcriptions for {len(words)} headwords")
    return {word: f"/{value}/" for word, value in zip(words, values, strict=True)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("uk", type=Path)
    parser.add_argument("us", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--espeak", default="espeak-ng")
    parser.add_argument("--espeak-data-root", type=Path)
    args = parser.parse_args()
    words = {word for exam in EXAM_WORDS for word in vocabulary_words(exam)}
    overrides_file = Path(__file__).with_name("exam_ipa_overrides.tsv")
    with overrides_file.open(encoding="utf-8") as stream:
        overrides = {row["word"]: row for row in csv.DictReader(stream, delimiter="\t")}
    if extra := overrides.keys() - words:
        raise ValueError(f"Unknown override keys: {sorted(extra)}")

    data = {}
    for dialect, voice in (("uk", "en-gb"), ("us", "en-us")):
        entries = read_dialect(getattr(args, dialect), dialect, words)
        curated = {w: row[dialect] for w, row in overrides.items() if row[dialect]}
        generated = rule_pronunciations(sorted(words - entries.keys() - curated.keys()),
                                        voice, args.espeak, args.espeak_data_root)
        entries.update(generated)
        entries.update(curated)
        print(f"{dialect}: {len(words) - len(generated) - len(curated)} dictionary,"
              f" {len(generated)} eSpeak NG, {len(curated)} editorial")
        data[dialect] = entries

    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(("word", "uk", "us"))
        for word in sorted(words):
            writer.writerow((word, data["uk"][word], data["us"][word]))


if __name__ == "__main__":
    main()
