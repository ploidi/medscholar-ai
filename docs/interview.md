# Technical learning and interview guide

## Practice sequence

| Topic | Hands-on exercise | Evidence to show |
| --- | --- | --- |
| PubMed interfaces | Look up a publication by PMID and DOI. Trace the ESearch and EFetch requests and explain exact DOI verification. | Two input forms resolving to the same bibliographic identifier |
| Rights and provenance | Import a rights-cleared text, then try a record with an unsupported license. | Accepted source metadata and the rejected import |
| Indexing and storage | Inspect an indexed paragraph in SQLite and follow its identifier through the API and UI. | Section, position, original source URL and citation deep link |
| Retrieval and embeddings | Compare lexical and hybrid retrieval on a versioned evaluation set. Include paraphrased queries and hard negatives. | Hit@3, MRR, false-answer rate and latency broken down by case |
| RAG and evaluation | Compare candidate retrieval with model-assisted ID selection. Inspect failures and annotate claim support separately. | Source integrity, gold citation precision and an example answer error |
| Reproducibility | Serve the synthetic-only app from a clean checkout and run the same benchmark in CI. | Test output, committed report and container health check |

## One-minute answer in English

> I measure retrieval and answer quality separately. For retrieval, I label supporting passages and report hit rate at three, recall and mean reciprocal rank. I also include unanswerable questions so I can measure false answers. For the response itself, I check whether each citation resolves to the right document and stored text. Then I measure whether the cited evidence supports the answer. In the synthetic benchmark, the lexical baseline found a gold passage for all seven answerable questions and abstained on all three out-of-scope questions. All citations resolved, but only seven of thirteen matched the gold IDs. This tells me the system can bring useful evidence into the top three while still surfacing extra passages. On real literature, I would use held-out publications, multiple valid spans and independent claim-level review.

## Follow-up prompts

- **How do you protect against model-invented citations?** The model receives a bounded set of passage IDs and can select among them. The server resolves those IDs and displays the stored text. I still measure whether the selected text supports the research question.
- **Why combine lexical and dense retrieval?** Lexical retrieval handles exact terminology and IDs. Dense retrieval can help with paraphrased questions. Reciprocal rank fusion combines ordinal ranks. I would choose the cutoff and report both systems on the same held-out set.
- **How do you compare studies?** I retrieve evidence within each selected publication and show missing evidence per source. I review study design, population, outcome definitions and uncertainty before drawing conclusions.
- **How do you handle a correction or retraction?** I keep source IDs and version-specific passage links. The prototype applies an import-time marker check. A deployed workflow would refresh publication status, suppress affected evidence and preserve an audit trail.
- **How would you scale it?** I would measure ingestion latency and query throughput first, persist model-versioned vectors, replace linear scanning when it becomes a bottleneck and keep source versioning and citation resolution independent of the vector store.
