import re

from translation_assistant.exam_pronunciations import get_exam_ipa
from translation_assistant.exam_vocabulary import vocabulary_words
from translation_assistant.exam_wordlists import EXAM_WORDS


def test_both_dialects_for_every_exam_headword():
    ipa = re.compile(r"/[^/\t\n]+/(?:、/[^/\t\n]+/)*")
    words = {word for exam in EXAM_WORDS for word in vocabulary_words(exam)}
    for word in words:
        assert all(ipa.fullmatch(value) for value in get_exam_ipa(word)), word


def test_dialect_examples_polyphones_and_lookup():
    assert get_exam_ipa("water") == ("/ˈwɔːtə/", "/ˈwɑːtər/")
    assert get_exam_ipa("lecture") == ("/ˈlektʃə/", "/ˈlektʃər/")
    assert "/ʃ" in get_exam_ipa("schedule")[0].replace("ˈ", "")
    assert "/sk" in get_exam_ipa("schedule")[1].replace("ˈ", "")
    assert all("、" in value for value in get_exam_ipa("record"))
    assert get_exam_ipa(" America ") == get_exam_ipa("america")
    assert all(get_exam_ipa("résumé"))
    assert get_exam_ipa("unknown-word-for-testing") == ("", "")


def test_last_rule_generated_words_keep_their_final_sounds():
    assert get_exam_ipa("x-ray")[0] == "/ˈɛksɹˈeɪ/"
    assert get_exam_ipa("yoghurt")[1] == "/jˈoʊɡɚt/"
