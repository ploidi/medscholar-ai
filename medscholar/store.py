"""Transactional document and passage storage with an FTS5 index."""
from dataclasses import dataclass
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS document (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL,
    rights TEXT NOT NULL, kind TEXT NOT NULL, doi TEXT, pmid TEXT, attribution TEXT
);
CREATE TABLE IF NOT EXISTS passage (
    id TEXT PRIMARY KEY, doc_id TEXT NOT NULL REFERENCES document(id) ON DELETE CASCADE,
    position INTEGER NOT NULL, section TEXT NOT NULL, text TEXT NOT NULL, page INTEGER,
    UNIQUE(doc_id, position)
);
CREATE VIRTUAL TABLE IF NOT EXISTS passage_fts USING fts5(
    text, content='passage', content_rowid='rowid', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS passage_insert AFTER INSERT ON passage BEGIN
    INSERT INTO passage_fts(rowid, text) VALUES (new.rowid, new.text);
END;
CREATE TRIGGER IF NOT EXISTS passage_delete AFTER DELETE ON passage BEGIN
    INSERT INTO passage_fts(passage_fts, rowid, text) VALUES ('delete', old.rowid, old.text);
END;
"""


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    url: str
    rights: str
    kind: str
    doi: str | None = None
    pmid: str | None = None
    attribution: str | None = None


@dataclass(frozen=True)
class Passage:
    id: str
    doc_id: str
    position: int
    section: str
    text: str
    page: int | None = None


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        if not self._has_attribution():
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                if not self._has_attribution():
                    self.db.execute("ALTER TABLE document ADD COLUMN attribution TEXT")

    def _has_attribution(self):
        return any(column["name"] == "attribution" for column in self.db.execute("PRAGMA table_info(document)"))

    def close(self):
        self.db.close()

    def replace(self, doc, passages):
        passages = list(passages)
        if any(p.doc_id != doc.id for p in passages):
            raise ValueError("Passages must belong to the imported document.")
        with self.db:
            self.db.execute(
                """INSERT OR IGNORE INTO document (id, title, url, rights, kind, doi, pmid, attribution)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (doc.id, doc.title, doc.url, doc.rights, doc.kind, doc.doi, doc.pmid, doc.attribution),
            )
            self.db.execute("DELETE FROM passage WHERE doc_id = ?", (doc.id,))
            self.db.execute(
                """UPDATE document SET title=?, url=?, rights=?, kind=?, doi=?, pmid=?, attribution=?
                   WHERE id=?""",
                (doc.title, doc.url, doc.rights, doc.kind, doc.doi, doc.pmid, doc.attribution, doc.id),
            )
            self.db.executemany(
                "INSERT INTO passage VALUES (?, ?, ?, ?, ?, ?)",
                [(p.id, p.doc_id, p.position, p.section, p.text, p.page) for p in passages],
            )

    def documents(self):
        return [Document(**r) for r in self.db.execute("SELECT * FROM document ORDER BY title, id")]

    def document(self, doc_id):
        row = self.db.execute("SELECT * FROM document WHERE id=?", (doc_id,)).fetchone()
        return Document(**row) if row else None

    def passage(self, passage_id):
        row = self.db.execute("SELECT * FROM passage WHERE id=?", (passage_id,)).fetchone()
        return Passage(**row) if row else None

    def passages(self, doc_ids=None):
        clause, params = self._scope(doc_ids)
        rows = self.db.execute(f"SELECT p.* FROM passage p WHERE 1=1{clause} ORDER BY p.id", params)
        return [Passage(**row) for row in rows]

    @staticmethod
    def _scope(doc_ids):
        if doc_ids is None:
            return "", ()
        if not doc_ids:
            return " AND 0", ()
        placeholders = ",".join("?" for _ in doc_ids)
        return f" AND p.doc_id IN ({placeholders})", tuple(doc_ids)

    def lexical(self, terms, doc_ids=None, limit=60):
        if not terms:
            return []
        clause, params = self._scope(doc_ids)
        expression = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)
        rows = self.db.execute(
            f"""SELECT p.*, -bm25(passage_fts) AS score FROM passage_fts
                JOIN passage p ON p.rowid = passage_fts.rowid
                WHERE passage_fts MATCH ?{clause} ORDER BY score DESC, p.id LIMIT ?""",
            (expression, *params, limit),
        )
        return [(Passage(**{key: row[key] for key in Passage.__dataclass_fields__}), row["score"])
                for row in rows]

    def matching_terms(self, passage_id, terms):
        return sum(bool(self.db.execute(
            """SELECT 1 FROM passage_fts JOIN passage p ON p.rowid=passage_fts.rowid
               WHERE passage_fts MATCH ? AND p.id=?""",
            ('"' + term.replace('"', '""') + '"', passage_id),
        ).fetchone()) for term in terms)
