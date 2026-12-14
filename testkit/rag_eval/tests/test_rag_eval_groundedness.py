from __future__ import annotations

from rag_eval import check_answer, check_sentence

SOURCES = {
    1: "You can ask for a full refund within 30 days of the first payment for a new subscription.",
    2: "Refunds go back to the original payment method within 5 to 10 business days.",
}


def test_rag_eval_a_cited_supported_sentence_is_grounded() -> None:
    check = check_sentence("You can get a full refund within 30 days [1].", SOURCES)
    assert (check.cited, check.grounded) == ((1,), True)


def test_rag_eval_a_wrong_number_is_not_grounded_even_with_matching_words() -> None:
    assert not check_sentence("You can get a full refund within 14 days [1].", SOURCES).grounded


def test_rag_eval_citing_the_wrong_source_is_not_grounded() -> None:
    assert not check_sentence("You can get a full refund within 30 days [2].", SOURCES).grounded


def test_rag_eval_an_uncited_sentence_is_not_grounded() -> None:
    assert not check_sentence("You can get a full refund within 30 days.", SOURCES).grounded


def test_rag_eval_answer_score_is_the_share_of_grounded_sentences() -> None:
    answer = "A full refund is possible within 30 days [1]. The money arrives within 3 days [2]."
    result = check_answer(answer, SOURCES)
    assert [s.grounded for s in result.sentences] == [True, False]
    assert result.score == 0.5


def test_rag_eval_a_refusal_has_nothing_to_ground() -> None:
    assert check_answer("", SOURCES).score == 1.0


def test_rag_eval_restating_the_question_is_not_a_claim() -> None:
    question = "Business uptime was 99.2%. What credit can we claim?"
    sources = {1: "| Below 99.5% but at least 99.0% | 10% | 25% |"}
    sentence = "Business uptime of 99.2% is below 99.5% but at least 99.0%, so the credit is 25% [1]."
    assert not check_sentence(sentence, sources).grounded
    assert check_sentence(sentence, sources, question).grounded
