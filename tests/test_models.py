from contextlib import closing
import unittest

from medscholar.answer import answer
from medscholar.demo import build_demo
from medscholar.local_models import Ollama
from medscholar.retrieval import retrieve
from medscholar.store import Store


class ModelTests(unittest.TestCase):
    def test_embedder_can_return_a_passage_without_lexical_overlap(self):
        class FakeEmbedder:
            threshold = 0.55

            def similarities(self, query, passages):
                return {p.id: 0.92 if p.id == "demo:cedar:2" else 0.15 for p in passages}

        with closing(Store(":memory:")) as store:
            build_demo(store)
            query = "Which recovery strategy worked best?"
            hits = retrieve(store, query, embedder=FakeEmbedder())
            self.assertEqual([hit.passage.id for hit in hits], ["demo:cedar:2"])

    def test_local_selector_cannot_create_or_substitute_quotes(self):
        with closing(Store(":memory:")) as store:
            build_demo(store)
            response = answer(store, "Which scanning interval flagged duplicate barcodes?",
                              selector=lambda *_: ["demo:atlas:2", "made-up-citation"])
            sources = response["groups"][0]["sources"]
            self.assertEqual([s["passage"]["id"] for s in sources], ["demo:atlas:2"])
            self.assertEqual(sources[0]["passage"]["text"], store.passage("demo:atlas:2").text)
            empty = answer(store, "Which scanning interval flagged duplicate barcodes?",
                           selector=lambda *_: ["made-up-citation"])
            self.assertEqual(empty["status"], "insufficient_evidence")

    def test_selector_schema_limits_ids_to_retrieved_candidates(self):
        model = Ollama(generator="fixture")
        candidates = [{"passage": {"id": "doc:1", "text": "Example passage."}}]

        def request(route, payload):
            self.assertEqual(route, "generate")
            schema = payload["format"]["properties"]["ids"]
            self.assertEqual(schema["items"]["enum"], ["doc:1"])
            self.assertEqual(schema["maxItems"], 1)
            return {"response": '{"ids":["doc:1"]}'}

        model.request = request
        self.assertEqual(model.select("What example is indexed?", candidates), ["doc:1"])

    def test_embedding_cache_reuses_passage_vectors(self):
        model = Ollama(embedding="fixture")
        calls = []

        def request(route, payload):
            calls.append((route, payload["input"]))
            return {"embeddings": [[1, 1] for _ in payload["input"]]}

        model.request = request
        with closing(Store(":memory:")) as store:
            build_demo(store)
            rows = store.passages(["demo:atlas"])
            first = model.similarities("first", rows)
            second = model.similarities("second", rows)
        self.assertEqual(len(calls), 3)
        self.assertEqual(first, second)
        self.assertAlmostEqual(first["demo:atlas:2"], 1)
