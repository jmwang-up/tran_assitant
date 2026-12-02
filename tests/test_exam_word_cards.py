"""The offline card corpus must be usable for both recall and reading practice."""
import re


def test_each_card_is_readable_and_illustrates_its_headword():
    from translation_assistant.exam_word_cards import CARDS

    assert CARDS
    for lemma, card in CARDS.items():
        assert card.lemma == lemma == lemma.strip().lower()
        assert re.fullmatch(r"[a-z]+(?:[- ][a-z]+)*", lemma), lemma
        for text in (card.part_of_speech, card.meaning, card.translation):
            assert re.search(r"[\u4e00-\u9fff]", text), lemma
        assert re.search(rf"\b{re.escape(lemma)}\b", card.example, re.I), lemma
        assert len(card.example.split()) >= 4, lemma
        assert card.example.endswith((".", "!", "?")), lemma
    assert len({card.example for card in CARDS.values()}) == len(CARDS)


def test_each_exam_introductory_word_has_a_bilingual_example():
    from translation_assistant.exam_word_cards import CARDS
    from translation_assistant.exam_wordlists import EXAM_WORDS

    for exam, words in EXAM_WORDS.items():
        assert set(words) <= CARDS.keys(), exam
