"""Extractive retrieval-augmented answers with resolvable passage citations."""
from dataclasses import asdict
from urllib.parse import urlencode

from .retrieval import retrieve

ABSTAIN = "The indexed passages did not provide enough support to answer this question."


def answer(store, question, *, doc_ids=None, compare=False, embedder=None, selector=None):
    if compare and (doc_ids is None or len(set(doc_ids)) < 2):
        raise ValueError("Select at least two publications to compare.")
    scopes = [[key] for key in dict.fromkeys(doc_ids)] if compare else [doc_ids]
    groups = []
    for scope in scopes:
        hits = retrieve(store, question, doc_ids=scope, embedder=embedder, limit=1 if compare else 3)
        sources = []
        for hit in hits:
            p = hit.passage
            doc = store.document(p.doc_id)
            if doc is not None:
                sources.append({
                    "passage": asdict(p), "document": asdict(doc), "score": hit.score,
                    "href": "?" + urlencode({"passage": p.id}),
                })
        if selector and sources:
            selected = set(selector(question, sources))
            sources = [source for source in sources if source["passage"]["id"] in selected]
        groups.append({"document_id": scope[0] if compare else None, "sources": sources})
    covered = sum(bool(group["sources"]) for group in groups)
    return {
        "status": "insufficient_evidence" if not covered else "partial_evidence" if covered < len(groups) else "evidence_found",
        "message": ABSTAIN if not covered else (
            "Some selected publications had no matching passages." if covered < len(groups) else
            "Evidence selected by the local model." if selector else "Candidate evidence from the indexed corpus."
        ),
        "mode": "model-assisted extractive" if selector else "extractive",
        "groups": groups,
    }
