import csv
from importlib.resources import files

from translation_assistant.exam_content import EXAMS
from translation_assistant.exam_vocabulary import get_word_card, vocabulary_words
from translation_assistant.exam_wordlists import EXAM_WORDS, EXAM_WORD_SOURCES


def test_all_seven_static_decks_have_real_recall_cards():
    assert EXAM_WORD_SOURCES.keys() == EXAMS.keys()
    decks = {exam: vocabulary_words(exam) for exam in EXAMS}
    assert set(decks["cet4"]).issubset(decks["cet6"])
    for exam, words in decks.items():
        assert len(words) >= 4000
        assert len(words) == len(set(words))
        assert words[:len(EXAM_WORDS[exam])] == EXAM_WORDS[exam]
        for word in words:
            card = get_word_card(word)
            assert card.lemma.lower() == word and card.meaning.strip()
            assert any("\u3400" <= c <= "\u9fff" for c in card.meaning), word
    assert decks["ielts"][:10] != decks["ielts_general"][:10]
    assert decks["kaoyan1"][:10] != decks["kaoyan2"][:10]


def test_bundle_honors_common_senses_and_contains_source_notice():
    assert "冠词" in get_word_card("the").part_of_speech
    assert get_word_card("i").lemma == "I"
    assert "根据" in get_word_card("according to").meaning
    assert get_word_card("affordable").meaning and "[计]" not in get_word_card("affordable").meaning
    resource = files("translation_assistant").joinpath("data")
    assert "MIT License" in resource.joinpath("ECDICT-LICENSE.txt").read_text(encoding="utf-8")
    with resource.joinpath("exam-vocabulary.tsv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    ids = {row["word"] for row in rows}
    assert len(ids) == len(rows)
    assert all(row["tracks"].split() and not set(row["tracks"].split()) -
               {"cet4", "cet6", "ielts", "ky", "toefl"} for row in rows)
    assert not {"accordingto", "oughtto", "celcius"} & ids
