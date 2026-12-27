from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from medscholar.ingest import import_file
from medscholar.pubmed import NCBI, UpstreamError
from medscholar.store import Store

PUBMED = b"""
<!DOCTYPE PubmedArticleSet PUBLIC "-//NLM//DTD PubMedArticle" "https://dtd.nlm.nih.gov/sample.dtd">
<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>12345</PMID><Article>
<ArticleTitle>Mixed <i>title</i> text</ArticleTitle><Journal><Title>Fixture journal</Title></Journal>
</Article></MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="doi">10.9999/fixture</ArticleId>
<ArticleId IdType="pmc">PMC12345</ArticleId></ArticleIdList></PubmedData></PubmedArticle></PubmedArticleSet>"""
PMC = b"""
<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/" xmlns:xlink="http://www.w3.org/1999/xlink">
<GetRecord><record><metadata><article><front><article-meta>
<article-id pub-id-type="pmc">12345</article-id>
<article-id pub-id-type="pmid">12345</article-id>
<title-group><article-title>Fixture report</article-title></title-group>
<contrib-group><contrib contrib-type="author"><name><surname>Example</surname>
<given-names>Rae</given-names></name></contrib></contrib-group>
<permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"/></permissions>
</article-meta></front><body><sec><title>Methods</title><p>We simulated twenty archive records.</p>
<sec><title>Results</title><p>All simulated records were restored.</p></sec>
</sec></body></article></metadata></record></GetRecord></OAI-PMH>
"""


class IngestionTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)

    def test_pubmed_topic_pmid_and_exact_doi(self):
        calls = []

        def fetch(url, params):
            calls.append((url, params))
            return b'{"esearchresult":{"idlist":["12345"]}}' if "esearch" in url else PUBMED

        client = NCBI(fetch=fetch)
        self.assertEqual(client.search("PMID: 12345")[0]["title"], "Mixed title text")
        self.assertEqual(len(calls), 1)
        self.assertEqual(client.search("https://doi.org/10.9999/FIXTURE")[0]["pmcid"], "PMC12345")
        self.assertEqual(calls[1][1]["term"], '"10.9999/fixture"[AID]')
        self.assertEqual(client.search("10.9999/different"), [])
        self.assertEqual(client.search("archive records")[0]["pmid"], "12345")

    def test_pubmed_rejects_unexpected_entities(self):
        with self.assertRaises(UpstreamError):
            NCBI.xml(b'<!DOCTYPE a [<!ENTITY x "data">]><a>&x;</a>')

    def test_pmc_license_gate_and_section_provenance(self):
        client = NCBI(fetch=lambda *_: PMC)
        doc = client.import_pmc(self.store, "PMC12345")
        passages = self.store.passages([doc.id])
        self.assertEqual([p.section for p in passages], ["Methods", "Results"])
        self.assertEqual(doc.rights, "https://creativecommons.org/licenses/by/4.0/")
        self.assertEqual(doc.attribution, "Rae Example")
        self.assertEqual(client.import_pmc(self.store, "PMC12345").id, doc.id)
        restricted = NCBI(fetch=lambda *_: PMC.replace(b"/by/4.0", b"/by-nc/4.0"))
        with self.assertRaisesRegex(ValueError, "redistribution license"):
            restricted.import_pmc(self.store, "PMC12345")
        modern = PMC.replace(b'pub-id-type="pmc">12345', b'pub-id-type="pmcid">PMC12345').replace(
            b'<license xlink:href="https://creativecommons.org/licenses/by/4.0/"/>',
            b'<license><license_ref>https://creativecommons.org/licenses/by/4.0/</license_ref></license>',
        )
        self.assertEqual(NCBI(fetch=lambda *_: modern).import_pmc(self.store, "PMC12345").id, doc.id)
        with self.assertRaises(UpstreamError):
            client.import_pmc(self.store, "PMC98765")

    def test_text_import_preserves_previous_passage_links(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "data.md"
            source.write_text("# Methods\nSource text.\n\nResults\nOriginal result.", encoding="utf-8")
            options = {"title": "Test", "url": "https://example.org/test", "rights": "cc-by"}
            previous = import_file(self.store, source, **options)
            source.write_text("Results\nRevised result.", encoding="utf-8")
            current = import_file(self.store, source, **options)
            self.assertNotEqual(previous.id, current.id)
            self.assertEqual(self.store.passage(previous.id + ":2").text, "Original result.")
            self.assertEqual(self.store.passage(current.id + ":1").section, "Results")

    def test_pdf_keeps_page_coordinates_and_ignores_empty_pages(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "data.pdf"
            source.write_bytes(b"synthetic placeholder")
            with patch("medscholar.ingest.pdf_pages", return_value=["", "Results\nExample PDF passage."]):
                doc = import_file(self.store, source, title="Fixture", url="https://example.org/paper",
                                  rights="cc-by")
            passage = self.store.passage(doc.id + ":1")
            self.assertEqual((passage.page, passage.section), (2, "Results"))
            with self.assertRaisesRegex(ValueError, "supported license"):
                import_file(self.store, source, title="Fixture", url="https://example.org/paper", rights="unknown")
