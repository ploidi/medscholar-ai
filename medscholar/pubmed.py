"""NCBI metadata lookup and rights-gated PMC full-text acquisition."""
import gzip
from io import BytesIO
import json
import os
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from .ingest import normalize_doi, save_full_text

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
PMC = "https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/"
LIMIT = 12_000_000
ATTR_HREF = "{http://www.w3.org/1999/xlink}href"
LICENSE = re.compile(r"https?://creativecommons\.org/(?:publicdomain/zero/1\.0|licenses/by(?:-sa)?/(?:2\.0|2\.5|3\.0|4\.0))/?")
PMID = re.compile(r"[1-9][0-9]{0,8}")
PMCID = re.compile(r"PMC[1-9][0-9]{0,11}")


class UpstreamError(RuntimeError):
    pass


class NCBI:
    def __init__(self, email=None, fetch=None):
        self.email = email or os.getenv("NCBI_EMAIL")
        self.fetch = fetch or self._fetch
        self.lock = threading.Lock()
        self.next_request = 0.0

    def _fetch(self, url, params):
        if not self.email:
            raise ValueError("Set NCBI_EMAIL before using live PubMed or PMC.")
        query = dict(params)
        if url.startswith(EUTILS):
            query.update(tool="medscholar_ai", email=self.email)
        request = Request(url + "?" + urlencode(query), headers={
            "Accept-Encoding": "gzip", "User-Agent": "MedScholarAI/0.1 (" + self.email + ")",
        })
        with self.lock:
            time.sleep(max(0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + 0.36
        try:
            with urlopen(request, timeout=10) as response:
                payload = response.read(LIMIT + 1)
                if response.headers.get("Content-Encoding") == "gzip":
                    with gzip.GzipFile(fileobj=BytesIO(payload)) as compressed:
                        payload = compressed.read(LIMIT + 1)
            if len(payload) > LIMIT:
                raise UpstreamError("NCBI response exceeded the size limit.")
            return payload
        except HTTPError as exc:
            detail = "Rate limit reached. Retry shortly." if exc.code == 429 else "NCBI returned an HTTP error."
            raise UpstreamError(detail) from exc
        except (URLError, OSError, EOFError, ValueError) as exc:
            raise UpstreamError("Could not reach NCBI. The local corpus remains available.") from exc

    @staticmethod
    def xml(payload):
        if re.search(rb"<!ENTITY|<!DOCTYPE[^>]*\[", payload, re.I):
            raise UpstreamError("Unexpected XML entity declaration.")
        try:
            root = ET.fromstring(payload)
        except ET.ParseError as exc:
            raise UpstreamError("NCBI returned invalid XML.") from exc
        for node in root.iter():
            node.tag = node.tag.rsplit("}", 1)[-1]
        if root.find("ERROR") is not None:
            raise UpstreamError("NCBI could not process this lookup.")
        return root

    def search(self, query, limit=8):
        query = query.strip()
        if not query or len(query) > 300:
            raise ValueError("Enter a topic, PMID or DOI of up to 300 characters.")
        doi = normalize_doi(query)
        pmid = re.sub(r"^pmid\s*:\s*", "", query, flags=re.I)
        if PMID.fullmatch(pmid):
            ids = [pmid]
        else:
            payload = self.fetch(EUTILS + "/esearch.fcgi", {
                "db": "pubmed", "retmode": "json", "retmax": limit,
                "term": f'"{doi}"[AID]' if doi else query,
            })
            try:
                result = json.loads(payload)
                ids = result["esearchresult"]["idlist"]
                if not isinstance(ids, list) or not all(isinstance(item, str) and PMID.fullmatch(item) for item in ids):
                    raise ValueError("Unexpected identifier list.")
            except (KeyError, TypeError, ValueError) as exc:
                raise UpstreamError("PubMed returned an invalid search response.") from exc
        if not ids:
            return []
        root = self.xml(self.fetch(EUTILS + "/efetch.fcgi", {
            "db": "pubmed", "retmode": "xml", "id": ",".join(ids[:limit]),
        }))
        records = []
        requested = set(ids)
        for node in root.findall("./PubmedArticle"):
            identifier = node.findtext("./MedlineCitation/PMID", "")
            if identifier not in requested:
                continue
            article = node.find("./MedlineCitation/Article")
            if article is None:
                continue
            identifiers = {el.get("IdType"): clean(el) for el in node.findall("./PubmedData/ArticleIdList/ArticleId")}
            record_doi = normalize_doi(identifiers.get("doi", "")) or next((
                candidate for el in article.findall("./ELocationID[@EIdType='doi']")
                if (candidate := normalize_doi(clean(el)))
            ), None)
            if doi and record_doi != doi:
                continue
            pmc = identifiers.get("pmc", "")
            types = [clean(el) for el in article.findall("./PublicationTypeList/PublicationType")]
            records.append({
                "pmid": identifier, "doi": record_doi, "pmcid": pmc if PMCID.fullmatch(pmc) else None,
                "title": clean(article.find("ArticleTitle")) or "Untitled publication",
                "journal": article.findtext("./Journal/Title", ""),
                "year": article.findtext("./Journal/JournalIssue/PubDate/Year", ""),
                "status": types,
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{identifier}/",
            })
        return records

    def import_pmc(self, store, pmcid):
        if not PMCID.fullmatch(pmcid):
            raise ValueError("Enter a valid PMCID, such as PMC1234567.")
        root = self.xml(self.fetch(PMC, {
            "verb": "GetRecord", "metadataPrefix": "pmc",
            "identifier": "oai:pubmedcentral.nih.gov:" + pmcid[3:],
        }))
        article = root.find("./GetRecord/record/metadata/article")
        if article is None:
            raise ValueError("PMC did not provide reusable full-text XML for this record.")
        meta = article.find("./front/article-meta")
        if meta is None:
            raise ValueError("PMC record is missing source metadata.")
        identifiers = {el.get("pub-id-type"): clean(el) for el in meta.findall("./article-id")}
        known_ids = {value for key, value in identifiers.items() if key in {"pmc", "pmcid"}}
        header = root.findtext("./GetRecord/record/header/identifier")
        if not known_ids.intersection({pmcid, pmcid[3:]}) or (header and header.rsplit(":", 1)[-1] != pmcid[3:]):
            raise UpstreamError("PMC returned a different article identifier.")
        if "retract" in article.get("article-type", "").lower() or any(
            "retract" in node.get("related-article-type", "").lower()
            for node in meta.findall("./related-article")
        ):
            raise ValueError("Records with a retraction marker cannot be indexed.")
        rights = article_license(meta)
        body = article.find("./body")
        if body is None:
            raise ValueError("This PMC record has no full-text body.")
        sections = list(jats_sections(body))
        return save_full_text(
            store, title=clean(meta.find("./title-group/article-title")) or pmcid,
            url=f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/", rights=rights,
            kind="pmc", sections=sections, doi=normalize_doi(identifiers.get("doi", "")),
            pmid=identifiers.get("pmid"), attribution=article_authors(meta),
        )


def clean(node):
    return " ".join("".join(node.itertext()).split()) if node is not None else ""


def jats_sections(node, heading="Body"):
    section = clean(node.find("./title")) or heading
    if section.casefold() in {"references", "bibliography"}:
        return
    for child in node:
        if child.tag == "sec":
            yield from jats_sections(child, section)
        elif child.tag == "p":
            yield section, clean(child), None


def article_license(meta):
    licenses = set()
    for element in meta.findall("./permissions/license"):
        values = [element.get(ATTR_HREF, "")] + [clean(ref) for ref in element.findall("./license_ref")]
        values = [value.strip() for value in values if value.strip()]
        if not values or not all(LICENSE.fullmatch(value) for value in values):
            raise ValueError("The record lacks a supported machine-readable redistribution license.")
        licenses.update(value.replace("http:", "https:").rstrip("/") + "/" for value in values)
    if len(licenses) != 1:
        raise ValueError("The record lacks a supported machine-readable redistribution license.")
    return licenses.pop()


def article_authors(meta):
    names = []
    for contributor in meta.findall("./contrib-group/contrib[@contrib-type='author']"):
        collective = clean(contributor.find("./collab"))
        name = contributor.find("./name")
        if name is None:
            name = contributor.find("./name-alternatives/name")
        given = clean(name.find("./given-names")) if name is not None else ""
        surname = clean(name.find("./surname")) if name is not None else ""
        credit = collective or " ".join(filter(None, (given, surname)))
        if credit:
            names.append(credit)
    return ", ".join(names) or None
