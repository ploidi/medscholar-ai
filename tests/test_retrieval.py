import unittest

from medscholar.demo import build_demo
from medscholar.retrieval import retrieve
from medscholar.store import Store


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        build_demo(self.store)

    def test_expected_passage_is_ranked_and_resolves(self):
        hits = retrieve(self.store, "Which scanning interval flagged duplicate barcodes?")
        self.assertIn("demo:atlas:2", [hit.passage.id for hit in hits[:3]])
        self.assertEqual(self.store.passage("demo:atlas:2").section, "Results")

    def test_unrelated_question_and_invalid_link(self):
        self.assertEqual(retrieve(self.store, "How far is Jupiter from Europa?"), [])
        self.assertIsNone(self.store.passage("demo:atlas:999"))
