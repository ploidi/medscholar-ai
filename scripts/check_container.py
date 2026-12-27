"""Smoke-test the loopback demo running in Docker."""
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = "http://127.0.0.1:8000"


def request(route, data=None):
    headers = {"Content-Type": "application/json"}
    payload = json.dumps(data).encode() if data is not None else None
    try:
        with urlopen(Request(ROOT + route, data=payload, headers=headers), timeout=5) as body:
            return body.status, json.load(body)
    except HTTPError as exc:
        with exc:
            return exc.code, json.load(exc)


assert request("/api/health") == (200, {"status": "ok", "public_demo": True})
status, corpus = request("/api/documents")
assert status == 200 and len(corpus["documents"]) == 6
assert all(doc["kind"] == "synthetic" for doc in corpus["documents"])
assert not corpus["pubmed_enabled"]
status, result = request("/api/answer", {"query": "Which scanning interval flagged duplicate barcodes?"})
assert status == 200 and result["groups"][0]["sources"][0]["passage"]["id"] == "demo:atlas:2"
assert request("/api/passages?id=demo%3Aatlas%3A2")[0] == 200
assert request("/api/passages?id=unknown")[0] == 404
assert request("/api/pubmed", {"query": "31452104"})[0] == 404
assert request("/api/pmc/import", {"pmcid": "PMC12345"})[0] == 404
print("Docker smoke checks passed.")
