"""Local HTTP application and JSON API."""
from contextlib import closing
from dataclasses import asdict
from http import HTTPStatus
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .answer import answer
from .local_models import ModelError, Ollama
from .pubmed import NCBI, UpstreamError
from .retrieval import retrieve
from .store import Store

STATIC = Path(__file__).with_name("static")
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.css": ("app.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}


def send(start, status, body, content_type="application/json"):
    if content_type == "application/json":
        body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
    start(f"{status} {HTTPStatus(status).phrase}", [
        ("Content-Type", content_type + "; charset=utf-8"), ("Content-Length", str(len(body))),
        ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
        ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"),
        ("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"),
    ])
    return [body]


def parse_input(env):
    if env.get("CONTENT_TYPE", "").split(";")[0].strip().lower() != "application/json":
        raise ValueError("Use application/json.")
    size = int(env.get("CONTENT_LENGTH") or 0)
    if not 0 < size <= 8192:
        raise ValueError("Provide a JSON request body of at most 8 KB.")
    data = json.loads(env["wsgi.input"].read(size))
    if not isinstance(data, dict):
        raise ValueError("The JSON request must be an object.")
    return data


def string(data, key, max_chars=600):
    value = data.get(key, "")
    if not isinstance(value, str) or not value.strip() or len(value) > max_chars:
        raise ValueError(f"Provide {key} of up to {max_chars} characters.")
    return value.strip()


def create_app(db_path, *, public=False, ncbi=None, model=None):
    ncbi = ncbi or NCBI()
    model = model or (Ollama() if public else Ollama.configured())
    embedder = model if model.embedding and not public else None
    selector = model.select if model.generator and not public else None

    def dispatch(env, path, method):
        if method == "GET" and path == "/api/health":
            return 200, {"status": "ok", "public_demo": public}
        if method == "GET" and path == "/api/documents":
            with closing(Store(db_path)) as store:
                return 200, {"documents": [asdict(d) for d in store.documents()],
                             "pubmed_enabled": not public,
                             "retrieval": "hybrid" if embedder else "lexical"}
        if method == "GET" and path == "/api/passages":
            params = parse_qs(env.get("QUERY_STRING", ""), max_num_fields=4)
            with closing(Store(db_path)) as store:
                passage = store.passage(string({"id": params.get("id", [""])[0]}, "id", 180))
                if passage is None:
                    return 404, {"error": "Passage not found."}
                document = store.document(passage.doc_id)
                return 200, {"passage": asdict(passage), "document": asdict(document)}
        if method == "POST" and path == "/api/pubmed" and not public:
            return 200, {"records": ncbi.search(string(parse_input(env), "query", 300))}
        if method == "POST" and path == "/api/pmc/import" and not public:
            pmcid = string(parse_input(env), "pmcid", 20)
            with closing(Store(db_path)) as store:
                return 201, {"document": asdict(ncbi.import_pmc(store, pmcid))}
        if method == "POST" and path in {"/search", "/api/answer"}:
            data = parse_input(env)
            query = string(data, "query")
            scope = data.get("document_ids")
            compare = data.get("compare", False)
            if scope is not None and (
                not isinstance(scope, list) or len(scope) > 12 or
                any(not isinstance(key, str) or len(key) > 120 for key in scope)
            ):
                raise ValueError("Select up to twelve valid document IDs.")
            if not isinstance(compare, bool):
                raise ValueError("compare must be true or false.")
            with closing(Store(db_path)) as store:
                if scope and any(store.document(key) is None for key in scope):
                    raise ValueError("A selected document does not exist.")
                if path == "/search":
                    return 200, {"hits": [asdict(hit) for hit in retrieve(store, query, doc_ids=scope, embedder=embedder)]}
                return 200, answer(store, query, doc_ids=scope, compare=compare, embedder=embedder, selector=selector)
        return 404, {"error": "Route not found."}

    def app(env, start):
        path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
        try:
            host = env.get("HTTP_HOST", "localhost")
            if not public and urlsplit("//" + host).hostname not in {"localhost", "127.0.0.1", "::1"}:
                return send(start, 403, {"error": "This workspace only accepts local hosts."})
            if method == "POST":
                origin = env.get("HTTP_ORIGIN")
                if origin and urlsplit(origin).netloc != host:
                    return send(start, 403, {"error": "Cross-origin writes are disabled."})
            if method == "GET" and path in ASSETS:
                filename, mime = ASSETS[path]
                return send(start, 200, (STATIC / filename).read_bytes(), mime)
            status, body = dispatch(env, path, method)
        except (ValueError, UnicodeError) as exc:
            status, body = 400, {"error": str(exc)}
        except (UpstreamError, ModelError) as exc:
            status, body = 502, {"error": str(exc)}
        return send(start, status, body)

    return app
