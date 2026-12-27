"""Evaluation of retrieval, citation integrity and extractive answer relevance."""
import argparse
import json
from pathlib import Path

from .answer import answer
from .demo import DATA, build_demo
from .local_models import Ollama
from .retrieval import retrieve
from .store import Store


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def evaluate(store, cases, *, embedder=None, selector=None):
    rows = []
    for case in cases:
        question = case["question"]
        gold = set(case["expected"])
        if any(store.passage(key) is None for key in gold):
            raise ValueError(f"Unknown gold passage in {case['id']}.")
        retrieved = [hit.passage.id for hit in retrieve(store, question, embedder=embedder)]
        response = answer(store, question, embedder=embedder, selector=selector)
        sources = [s for g in response["groups"] for s in g["sources"]]
        rank = next((i for i, key in enumerate(retrieved, 1) if key in gold), None)
        valid = 0
        for source in sources:
            p = store.passage(source["passage"]["id"])
            doc = store.document(p.doc_id) if p else None
            valid += bool(doc and p.text == source["passage"]["text"] and doc.id == source["document"]["id"])
        cited = [source["passage"]["id"] for source in sources]
        rows.append({
            "id": case["id"], "answerable": bool(gold), "retrieved": retrieved, "cited": cited,
            "gold_rank": rank, "recall": ratio(len(gold & set(retrieved)), len(gold)),
            "status": response["status"], "valid_citations": valid,
            "relevant_citations": sum(key in gold for key in cited),
            "answered_with_gold": bool(gold & set(cited)),
        })
    positive = [row for row in rows if row["answerable"]]
    negative = [row for row in rows if not row["answerable"]]
    total_citations = sum(len(row["cited"]) for row in rows)
    return {
        "mode": "hybrid" if embedder else "lexical",
        "answer_mode": "model-assisted extractive" if selector else "extractive",
        "counts": {"answerable": len(positive), "unanswerable": len(negative), "citations": total_citations},
        "metrics": {
            "hit_at_3": ratio(sum(row["gold_rank"] is not None for row in positive), len(positive)),
            "recall_at_3": ratio(sum(row["recall"] for row in positive), len(positive)),
            "mrr_at_3": ratio(sum(1 / row["gold_rank"] for row in positive if row["gold_rank"]), len(positive)),
            "false_answer_rate": ratio(sum(bool(row["cited"]) for row in negative), len(negative)),
            "citation_integrity": ratio(sum(row["valid_citations"] for row in rows), total_citations),
            "gold_citation_precision": ratio(sum(row["relevant_citations"] for row in rows), total_citations),
            "answer_gold_coverage": ratio(sum(row["answered_with_gold"] for row in positive), len(positive)),
        },
        "cases": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", type=Path, default=DATA / "questions.json")
    parser.add_argument("--db", default=":memory:")
    parser.add_argument("--hybrid", action="store_true")
    parser.add_argument("--model-answer", action="store_true")
    args = parser.parse_args()
    model = Ollama.configured()
    if args.hybrid and not model.embedding:
        parser.error("--hybrid requires MEDSCHOLAR_EMBED_MODEL")
    if args.model_answer and not model.generator:
        parser.error("--model-answer requires MEDSCHOLAR_ANSWER_MODEL")
    store = Store(args.db)
    try:
        if args.questions == DATA / "questions.json":
            build_demo(store)
        cases = json.loads(args.questions.read_text(encoding="utf-8"))
        report = evaluate(store, cases, embedder=model if args.hybrid else None,
                          selector=model.select if args.model_answer else None)
        if args.hybrid or args.model_answer:
            report["configuration"] = {
                "embedding_model": model.embedding if args.hybrid else None,
                "dense_threshold": model.threshold if args.hybrid else None,
                "answer_model": model.generator if args.model_answer else None,
            }
        print(json.dumps(report, indent=2))
    finally:
        store.close()


if __name__ == "__main__":
    main()
