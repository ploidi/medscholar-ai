"""BM25 baseline and optional local dense retrieval combined with rank fusion."""
from dataclasses import dataclass
import math
import re

from .store import Passage

STOP = set("""a an and are as at be by did do does for from had has have how i in into is it
of on or s than that the their then there these this to under up use was were what when where
which who will with would many much far about please tell me can you""".split())
WORD = re.compile(r"[^\W_]+", re.UNICODE)


@dataclass(frozen=True)
class Hit:
    passage: Passage
    score: float
    matched_terms: int
    similarity: float | None


def terms_for(query):
    return list(dict.fromkeys(word for word in WORD.findall(query.lower()) if word not in STOP))[:32]


def retrieve(store, query, *, doc_ids=None, limit=3, embedder=None):
    terms = terms_for(query)
    if not terms or doc_ids == []:
        return []
    lexical = store.lexical(terms, doc_ids)
    minimum = min(2, len(terms))
    matches = {p.id: store.matching_terms(p.id, terms) for p, _ in lexical}
    lexical = [(p, score) for p, score in lexical if matches[p.id] >= minimum]
    if embedder is None:
        return [Hit(p, score, matches[p.id], None) for p, score in lexical[:limit]]

    passages = store.passages(doc_ids)
    similarities = embedder.similarities(query, passages)
    dense = sorted(
        ((p, similarities.get(p.id, -1.0)) for p in passages),
        key=lambda item: (-item[1], item[0].id),
    )
    dense = [(p, score) for p, score in dense if math.isfinite(score) and score >= embedder.threshold][:60]
    scores = {}
    candidates = {}
    for ranking in (lexical, dense):
        for rank, (p, _) in enumerate(ranking, 1):
            candidates[p.id] = p
            scores[p.id] = scores.get(p.id, 0.0) + 1 / (60 + rank)
    return [
        Hit(candidates[key], scores[key], matches.get(key, 0), similarities.get(key))
        for key in sorted(scores, key=lambda key: (-scores[key], key))[:limit]
    ]
