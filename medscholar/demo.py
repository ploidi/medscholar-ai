"""Original fictional research records used by the offline demo."""
import json
from pathlib import Path

from .store import Document, Passage

DATA = Path(__file__).resolve().parent.parent / "data"


def build_demo(store):
    for record in json.loads((DATA / "corpus.json").read_text(encoding="utf-8")):
        doc_id = "demo:" + record["id"]
        doc = Document(doc_id, record["title"], "", "Original synthetic fixture", "synthetic")
        passages = [Passage(f"{doc_id}:{index}", doc_id, index, section, quote)
                    for index, (section, quote) in enumerate(record["sections"], 1)]
        store.replace(doc, passages)
