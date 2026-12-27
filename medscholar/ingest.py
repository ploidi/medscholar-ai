"""Ingest explicitly reusable full text and retain section and page provenance."""
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import quote, urlsplit

from .store import Document, Passage

LICENSES = {
    "cc0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "cc-by": "https://creativecommons.org/licenses/by/4.0/",
    "cc-by-sa": "https://creativecommons.org/licenses/by-sa/4.0/",
}
MAX_BYTES = 20_000_000


def source_url(value):
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
        raise ValueError("Provide an HTTP(S) source URL with no credentials.")
    return value


def normalize_doi(value):
    value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value.strip(), flags=re.I)
    return value.lower() if re.fullmatch(r'10\.\d{4,9}/[^\s"\x00-\x1f\x7f]+', value) else None


def doi_url(doi):
    return "https://doi.org/" + quote(doi, safe="/")


def blocks(text, default):
    section = default
    for block in re.split(r"\n\s*\n", text):
        lines = block.strip().splitlines()
        if not lines:
            continue
        heading = re.fullmatch(
            r"(?:#{1,6}\s+(.+)|\s*(abstract|introduction|background|methods|materials and methods|results|discussion|conclusion|limitations|references)\s*:?)",
            lines[0].strip(), re.I,
        )
        if heading:
            section = (heading[1] or heading[2]).strip()
            lines = lines[1:]
        if lines:
            yield section, " ".join(" ".join(lines).split())


def chunk(text, size=160, overlap=24):
    words = text.split()
    start = 0
    while start < len(words):
        yield " ".join(words[start:start + size])
        if start + size >= len(words):
            break
        start += size - overlap


def save_full_text(store, *, title, url, rights, kind, sections, doi=None, pmid=None, attribution=None):
    url = source_url(url)
    sections = [(section, " ".join(text.split()), page) for section, text, page in sections if text.strip()]
    if not sections:
        raise ValueError("No extractable text was found. Scanned PDFs require OCR before import.")
    identity = repr((url, kind, rights, doi, pmid, sections)).encode()
    doc_id = kind + ":" + sha256(identity).hexdigest()[:32]
    doc = Document(doc_id, title, url, rights, kind, doi, pmid, attribution)
    entries = ((section, passage, page) for section, text, page in sections for passage in chunk(text))
    store.replace(doc, [Passage(f"{doc_id}:{i}", doc_id, i, section, text, page)
                        for i, (section, text, page) in enumerate(entries, 1)])
    return doc


def pdf_pages(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        if shutil.which("pdftotext") is None:
            raise ValueError("PDF import requires pypdf or Poppler's pdftotext.")
        try:
            result = subprocess.run(
                ["pdftotext", "-layout", str(path.resolve()), "-"],
                capture_output=True, check=True, timeout=30,
            )
        except (subprocess.SubprocessError, OSError) as exc:
            raise ValueError("PDF extraction failed.") from exc
        return result.stdout.decode("utf-8").rstrip("\f").split("\f")
    try:
        reader = PdfReader(path)
        if reader.is_encrypted or len(reader.pages) > 500:
            raise ValueError("Use an unencrypted PDF with at most 500 pages.")
        return [page.extract_text() or "" for page in reader.pages]
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("PDF extraction failed.") from exc


def import_file(store, path, *, title, url, rights, doi=None, pmid=None, attribution=None):
    path = Path(path)
    if rights not in (*LICENSES, "author-permission"):
        raise ValueError("Confirm a supported license or explicit author permission.")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("The source file exceeds 20 MB.")
    if doi and not normalize_doi(doi):
        raise ValueError("Invalid DOI.")
    if pmid and not re.fullmatch(r"[1-9][0-9]{0,8}", pmid):
        raise ValueError("Invalid PMID.")
    source_url(url)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        sections = [(heading, text, index) for index, page in enumerate(pdf_pages(path), 1)
                    for heading, text in blocks(page, "PDF text")]
    elif suffix in {".md", ".txt"}:
        sections = [(heading, text, None) for heading, text in blocks(path.read_text(encoding="utf-8"), "Full text")]
    else:
        raise ValueError("Choose a text, Markdown or PDF file.")
    return save_full_text(store, title=title, url=url, rights=LICENSES.get(rights, rights),
                          kind=suffix[1:], sections=sections, doi=normalize_doi(doi) if doi else None,
                          pmid=pmid, attribution=attribution)
