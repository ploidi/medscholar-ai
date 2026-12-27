"""Export the first-party synthetic corpus as a static GitHub Pages demo."""
from contextlib import closing
from dataclasses import asdict
import argparse
import json
from pathlib import Path
import shutil

from medscholar.answer import ABSTAIN
from medscholar.demo import build_demo
from medscholar.retrieval import STOP, WORD
from medscholar.store import Store

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "medscholar" / "static"


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    html = (ASSETS / "index.html").read_text(encoding="utf-8")
    html = html.replace('href="/"', 'href="./"').replace('href="/app.css"', 'href="./app.css"')
    html = html.replace('<script src="/app.js" defer></script>',
                        '<script src="./demo.js" defer></script>\n  <script src="./app.js" defer></script>')
    html = html.replace('<meta name="viewport"',
                        '<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; '
                        'object-src \'none\'; base-uri \'none\'; form-action \'none\'">\n  <meta name="viewport"')
    (output / "index.html").write_text(html, encoding="utf-8")
    for source in (ASSETS / "app.css", ASSETS / "app.js", Path(__file__).with_name("demo.js")):
        shutil.copyfile(source, output / source.name)

    with closing(Store(":memory:")) as store:
        build_demo(store)
        docs = store.documents()
        passages = store.passages()
        if not docs or any(doc.kind != "synthetic" or doc.url for doc in docs):
            raise ValueError("Only original synthetic records are eligible for the public demo.")
        # Export per-term FTS5 BM25 contributions. Combined FTS5 BM25 is additive.
        words = sorted({word for p in passages for word in WORD.findall(p.text.lower())} - STOP)
        postings = {word: {p.id: score for p, score in store.lexical([word])} for word in words}
        fixture = {
            "documents": [asdict(doc) for doc in docs],
            "passages": [asdict(p) for p in passages],
            "postings": postings,
            "stopWords": sorted(STOP),
            "abstain": ABSTAIN,
        }
    (output / "demo-data.json").write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
    (output / ".nojekyll").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
