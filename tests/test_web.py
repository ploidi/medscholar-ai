from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from wsgiref.util import setup_testing_defaults

from medscholar.demo import build_demo, DATA
from medscholar.evaluate import evaluate
from medscholar.local_models import Ollama
from medscholar.store import Store
from medscholar.web import create_app


class WebTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db_path = Path(folder.name) / "test.sqlite3"
        with closing(Store(self.db_path)) as store:
            build_demo(store)
        self.app = create_app(self.db_path, model=Ollama())

    def request(self, path, data=None, *, origin=None, host="localhost", query=""):
        payload = b"" if data is None else json.dumps(data).encode()
        env = {}
        setup_testing_defaults(env)
        env.update({"PATH_INFO": path, "QUERY_STRING": query, "HTTP_HOST": host,
                    "REQUEST_METHOD": "GET" if data is None else "POST",
                    "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(payload)),
                    "wsgi.input": BytesIO(payload)})
        if origin:
            env["HTTP_ORIGIN"] = origin
        response = []
        body = b"".join(self.app(env, lambda status, headers: response.append((status, headers))))
        status, headers = response[0]
        return int(status.split()[0]), dict(headers), body

    def test_search_response_and_citation_link(self):
        status, _, body = self.request("/search", {"query": "Which scanning interval flagged duplicate barcodes?"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["hits"][0]["passage"]["id"], "demo:atlas:2")
        status, headers, body = self.request("/api/passages", query="id=demo%3Aatlas%3A2")
        self.assertEqual(status, 200)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(json.loads(body)["passage"]["position"], 2)
        self.assertEqual(self.request("/api/passages", query="id=unknown")[0], 404)

    def test_public_demo_has_no_network_imports(self):
        self.app = create_app(self.db_path, public=True, model=Ollama())
        self.assertEqual(self.request("/api/pubmed", {"query": "12345"})[0], 404)
        self.assertEqual(self.request("/api/pmc/import", {"pmcid": "PMC12345"})[0], 404)

    def test_scope_validation_and_origin_guard(self):
        self.assertEqual(self.request("/search", {"query": "duplicate barcodes", "document_ids": ["missing"]})[0], 400)
        self.assertEqual(self.request("/search", {"query": "duplicate barcodes"}, origin="https://other.example")[0], 403)
        self.assertEqual(self.request("/api/documents", host="other.example")[0], 403)
        self.assertEqual(self.request("/api/answer", {"query": "duplicate barcodes", "compare": True})[0], 400)

    def test_compare_returns_partial_evidence_if_one_source_lacks_support(self):
        status, _, body = self.request("/api/answer", {
            "query": "What scanning interval flagged duplicate barcodes?",
            "document_ids": ["demo:atlas", "demo:fjord"], "compare": True,
        })
        answer = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(answer["status"], "partial_evidence")
        self.assertEqual(len(answer["groups"]), 2)
        self.assertFalse(answer["groups"][1]["sources"])

    def test_offline_benchmark_matches_release_gates(self):
        cases = json.loads((DATA / "questions.json").read_text())
        with closing(Store(self.db_path)) as store:
            metrics = evaluate(store, cases)["metrics"]
        self.assertEqual(metrics["hit_at_3"], 1)
        self.assertEqual(metrics["false_answer_rate"], 0)
        self.assertEqual(metrics["citation_integrity"], 1)
