# Architecture and evaluation

## Source lifecycle

1. **Discover.** PubMed accepts free-text terms, PMIDs, and exact DOIs. ESearch finds records and EFetch returns bibliographic XML. The application checks PMIDs against the request and compares the normalized DOI with the metadata on DOI lookups.
2. **Authorize reuse.** PMC full-text imports require an article-level license URL on the supported list. Local text and PDF imports require an explicit rights declaration, source URL and title. Bibliographic metadata alone grants no permission to reuse a publication's text.
3. **Segment.** JATS section titles, Markdown headings and recognizable text headings identify sections. PDF extraction retains the page. Whitespace is normalized. Long blocks split into 160-word windows with a 24-word overlap.
4. **Index.** SQLite stores documents and passages with foreign keys. An FTS5 index updates in the same transaction. Processing changes create new content-addressed import IDs so links for older material continue to resolve. Passage IDs append the one-based position.
5. **Retrieve and compare.** BM25 ranks keyword candidates after a small token-coverage guard. The optional Ollama adapter batches passage embeddings and caches normalized vectors in memory. Hybrid retrieval fuses the rankings after applying a minimum dense similarity. In comparison mode, retrieval runs within each selected document and reports missing evidence per publication.
6. **Render evidence.** The default answer consists of indexed text and provenance. The optional local model returns IDs drawn from these candidates or an empty list. The server validates IDs and reads the actual text from storage. Each citation opens the exact stored passage with its source, section, position and optional PDF page.

## Runtime boundaries

| Module | Responsibility |
| --- | --- |
| `store` | Document and passage schema, transactional indexing, lookups |
| `ingest`, `pubmed` | Source parsing, license checks, document provenance |
| `retrieval`, `local_models` | BM25, optional dense ranking, local evidence selection |
| `answer` | Extractive response and per-document evidence coverage |
| `web`, `static` | JSON routes, English interface and source dialog |
| `evaluate` | Repeatable benchmark and per-question results |

| Method and route | Contract |
| --- | --- |
| `POST /search` | `{"query":"duplicate barcodes"}` returns up to three ranked passages with stable IDs and scores. |
| `POST /api/answer` | Accepts `query`, optional `document_ids`, and optional `compare`. Returns status and cited passages by group. Comparison requires two or more document IDs. |
| `GET /api/passages?id=...` | Resolves a citation with its provenance, or returns HTTP 404. |
| `POST /api/pubmed` | Accepts `query` and returns PubMed metadata. |
| `POST /api/pmc/import` | Accepts `pmcid` and indexes eligible full text. |
| `GET /api/documents` | Lists visible source records and the retrieval mode. |
| `GET /api/health` | Returns liveness and demo mode. |

Request payloads, publication text and model outputs are untrusted. SQL values use parameters. XML declarations that define entities are rejected. UI strings use text nodes. The local model has no tools and cannot emit published prose. In public demo mode, the CLI seeds a fresh temporary synthetic-only database and disables upstream fetches, imports and local models.

## Evaluation

The versioned benchmark consists of six deliberately similar synthetic records and ten questions. Seven have reviewed expected passage IDs and three require abstention. The fixtures contain fictional measurements and are safe to use in the demo.

| Metric | Offline baseline | Meaning |
| --- | ---: | --- |
| Hit@3 | 7/7 | Answerable questions with a gold passage in the first three results |
| Recall@3 | 100% | Mean share of each question's gold passages retrieved |
| MRR@3 | 0.929 | Mean reciprocal rank of the first gold passage among answerable questions |
| False-answer rate | 0/3 | Unanswerable questions with a returned citation |
| Citation integrity | 13/13 | Citations resolve to the recorded passage text and document |
| Gold citation precision | 7/13 | Exact gold passage IDs among returned citations |
| Answer gold coverage | 7/7 | Answerable questions with a gold ID among response citations |

Use `--hybrid` and `--model-answer` independently for ablations. To evaluate a research corpus, pass `--db var/research.sqlite3 --questions FILE` and label cases as `{"id":"Q11","question":"…","expected":["passage-id"]}`. Empty expected lists mark unanswerable questions. The three reports use the same cases. Hybrid uses `all-minilm` at a cosine threshold of 0.55 and the model-assisted run adds `smollm2:135m-instruct-q4_K_M` via Ollama 0.40.26. On these fixtures, hybrid retrieval moved every gold passage to rank one (MRR@3 of 1.000) and both hybrid runs had the baseline's 7/13 gold citation precision. Compare the [baseline](evaluation.json), [hybrid](evaluation-hybrid.json) and [model-assisted](evaluation-model.json) reports. A small synthetic benchmark measures regression behavior only. It contains one gold passage per answerable question and few hard negatives.

For a scientific validation study, use a split that keeps articles and near-duplicate questions together, annotate multiple valid evidence spans, and include related but unsupported questions. Evaluate article identity, retraction and version status, evidence relevance, and entailment separately. Report citation precision and answerable coverage as you vary the abstention threshold, with latency and per-domain errors. Have independent annotators assess claim-level support, disagreements, study design and scope before reporting scientific answer quality.

## Known limitations

- Rule-based abstention can accept a passage with matching vocabulary that fails to answer the question. The dense cutoff is an experimental default.
- Publication comparison shows passages per study. A researcher interprets differences in population, outcome or design.
- The in-memory vector scan scales linearly. Larger corpora need a persistent vector index, model and corpus versioning, and resource limits.
- Direct PDF extraction can disrupt multi-column reading order. There is no OCR or structured table extraction.
- The workflow does not track later rights changes, corrections or retractions automatically. Check the original record before citing it.
- The local HTTP server is for development and demos. It is single-process and intended for small workloads.
