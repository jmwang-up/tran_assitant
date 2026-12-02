"""Static exam decks. Keep stable lemma keys across revisions of the bundled data."""
import csv
from functools import cache
from importlib.resources import files

from translation_assistant.exam_word_cards import CARDS, WordCard
from translation_assistant.exam_wordlists import EXAM_WORDS


@cache
def _catalog():
    tags = {"cet4": "cet4", "cet6": "cet6", "kaoyan1": "ky", "kaoyan2": "ky",
            "ielts": "ielts", "ielts_general": "ielts", "toefl": "toefl"}
    extension = {tag: [] for tag in tags.values()}
    cards = dict(CARDS)
    resource = files("translation_assistant").joinpath("data", "exam-vocabulary.tsv")
    with resource.open("r", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            word = row["word"]
            if word not in cards:
                cards[word] = WordCard(row["display"], row["pos"], row["meaning"], "", "")
            for tag in row["tracks"].split():
                extension[tag].append(word)
    decks = {exam: tuple(dict.fromkeys((*core, *extension[tags[exam]])))
             for exam, core in EXAM_WORDS.items()}
    decks["cet6"] = tuple(dict.fromkeys((*decks["cet6"], *decks["cet4"])))
    return decks, cards


def vocabulary_words(exam: str) -> tuple[str, ...]:
    return _catalog()[0][exam]


@cache
def vocabulary_index(exam: str) -> frozenset[str]:
    return frozenset(vocabulary_words(exam))


def get_word_card(word: str) -> WordCard:
    return _catalog()[1][word]
