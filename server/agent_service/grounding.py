"""Hallucination check: every sentence of an answer must be supported by the retrieved passages.

A sentence is kept only if (1) every number in it also appears in the passages and (2) most of its
content words appear there too. Unsupported sentences are removed; if nothing is left, the agent says
it does not know instead of guessing."""
from __future__ import annotations

import re

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from .retrieval import _stem, sentences, words

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
STOP = {
    # English
    "a", "an", "the", "is", "are", "was", "be", "it", "its", "to", "of", "in", "on", "at", "for", "and", "or", "with", "by",
    "you", "your", "we", "our", "can", "will", "this", "that", "as", "from", "if", "do", "does", "have", "has", "there",
    "they", "them", "i", "my", "me", "so", "about", "within", "after", "also", "yes", "please",
    # Urdu
    "کا", "کی", "کے", "میں", "ہے", "ہیں", "اور", "سے", "پر", "کو", "یہ", "وہ", "تک", "لیے", "ہو", "ہوتا", "ہوتی", "جاتا",
    "جاتے", "جاتی", "آپ", "ہم", "ہمارے", "ہمارا", "ہماری", "اس", "ان", "جو", "بھی", "کر", "کرتے", "دیتے", "ہوں", "ہوتے",
    "کیا", "کون", "کیسے", "کیسا", "کیسی", "کتنا", "کتنے", "کتنی", "کب", "کہاں", "کیوں", "کس", "کسی", "میرا", "میری",
    "میرے", "مجھے", "تھا", "تھی", "تھے", "سکتا", "سکتی", "سکتے", "رہا", "رہی", "رہے", "گا", "گی", "گے", "جی", "ہاں",
} | set(ENGLISH_STOP_WORDS) | {"what", "how", "who", "which", "does", "did", "doing", "much", "many", "s", "t", "ll", "ve", "d", "m"}


# Words a stopword list drops but a claim depends on ("free on ALL orders", "NEVER expire"): the grounding check keeps them.
CLAIM_WORDS = frozenset({"all", "always", "never", "not", "no", "none", "nothing", "only", "every", "everything", "everyone",
                         "cannot", "without", "any", "anything", "more", "less", "least", "most", "few", "many", "several",
                         "نہیں", "کبھی", "ہمیشہ", "تمام", "صرف", "کوئی", "ہر"})


def content_words(text: str, keep: frozenset = frozenset()) -> set[str]:
    """Stemmed words that carry meaning: stopwords (checked before stemming, except those in keep) and numbers removed."""
    return {_stem(w) for w in words(text) if (w not in STOP or w in keep) and not NUMBER.fullmatch(w)}


def support(sentence: str, passages: list[str]) -> tuple[bool, float]:
    src = " ".join(passages)
    src_numbers = set(NUMBER.findall(src))
    if any(n not in src_numbers for n in NUMBER.findall(sentence)):
        return False, 0.0
    claim = content_words(sentence, CLAIM_WORDS)
    if not claim:
        return True, 1.0
    coverage = len(claim & content_words(src, CLAIM_WORDS)) / len(claim)
    return coverage >= 0.75, round(coverage, 3)


def check(answer: str, passages: list[str]) -> dict:
    """Returns the kept answer, the removed sentences and whether anything was removed."""
    kept, removed = [], []
    for s in sentences(answer):
        core = re.sub(r"\s*\[\d+\]", "", s)           # citations like [1] are not claims
        ok, _ = support(core, passages)
        (kept if ok else removed).append(s)
    return {"answer": " ".join(kept), "removed": removed, "grounded": not removed and bool(kept)}
