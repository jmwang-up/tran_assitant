"""Offline British and American IPA, keyed by stable exam headwords."""
import csv
from functools import cache
from importlib.resources import files


@cache
def _pronunciations() -> dict[str, tuple[str, str]]:
    data = files("translation_assistant").joinpath("data", "exam-pronunciations.tsv")
    with data.open(encoding="utf-8", newline="") as stream:
        return {row["word"]: (row["uk"], row["us"]) for row in csv.DictReader(stream, delimiter="\t")}


def get_exam_ipa(headword: str) -> tuple[str, str]:
    return _pronunciations().get(headword.strip().casefold(), ("", ""))
