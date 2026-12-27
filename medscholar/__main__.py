"""Run the research workspace or import a rights-cleared local source."""
import argparse
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from wsgiref.simple_server import WSGIRequestHandler, make_server

from .demo import build_demo
from .ingest import LICENSES, import_file
from .store import Store
from .web import create_app


class QuietHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        pass


def serve(args, db_path):
    with closing(Store(db_path)) as store:
        if not args.empty:
            build_demo(store)
    with make_server(args.host, args.port, create_app(db_path, public=args.public_demo),
                     handler_class=QuietHandler) as http:
        print(f"MedScholar AI running at http://{args.host}:{http.server_port}", flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("var/medscholar.sqlite3"))
    actions = parser.add_subparsers(dest="action", required=True)
    server = actions.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8000)
    group = server.add_mutually_exclusive_group()
    group.add_argument("--empty", action="store_true")
    group.add_argument("--public-demo", action="store_true")
    ingest = actions.add_parser("import-file")
    ingest.add_argument("path", type=Path)
    ingest.add_argument("--title", required=True)
    ingest.add_argument("--source", required=True)
    ingest.add_argument("--rights", required=True, choices=[*LICENSES, "author-permission"])
    ingest.add_argument("--doi")
    ingest.add_argument("--pmid")
    ingest.add_argument("--attribution", help="Author or publisher credit required by the source license.")
    args = parser.parse_args()

    if args.action == "serve" and args.public_demo:
        with TemporaryDirectory(prefix="medscholar-demo-") as folder:
            serve(args, Path(folder) / "demo.sqlite3")
        return
    args.db.parent.mkdir(parents=True, exist_ok=True)
    if args.action == "serve":
        serve(args, args.db)
        return
    try:
        with closing(Store(args.db)) as store:
            doc = import_file(store, args.path, title=args.title, url=args.source, rights=args.rights,
                              doi=args.doi, pmid=args.pmid, attribution=args.attribution)
            print(f"Indexed {doc.title} ({doc.id})")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
