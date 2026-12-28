# MedScholar AI

[![Verification](https://github.com/ploidi/medscholar-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/ploidi/medscholar-ai/actions/workflows/ci.yml)

A local-first scientific literature workspace for retrieving evidence, comparing publications, and opening the exact source passage behind a result. The default setup uses SQLite FTS5 and an extractive answer stage. It runs offline on six original synthetic records with a ten-question benchmark.

![MedScholar AI workspace showing a research question and its cited passages](docs/workspace.png)

[Live synthetic demo](https://ploidi.github.io/medscholar-ai/) · [90-second walkthrough](docs/demo.mp4) · [Technical architecture](docs/architecture.md) · [Baseline report](docs/evaluation.json) · [Hybrid report](docs/evaluation-hybrid.json) · [Learning and interview guide](docs/interview.md)

The hosted demo uses the same source-inspection interface and a browser search index exported from the synthetic corpus. It runs on GitHub Pages and sends research questions to no backend. Use the local workspace for PubMed, ingestion, SQLite retrieval, and Ollama experiments.

## Run on macOS

Use Python 3.11 or newer with SQLite FTS5. The offline workspace has zero Python package dependencies.

```bash
python3 -m medscholar serve
```

Open [the local workspace](http://127.0.0.1:8000). Try **Barcode scanning**, inspect the first source passage, and copy its deep link. Select Atlas and Beacon, turn on **Compare publications**, then ask about the 15-minute workflow in both records. The out-of-scope example demonstrates abstention.

```bash
python3 -m unittest discover -s tests -v
python3 -m medscholar.evaluate
```

Set a separate database with `python3 -m medscholar --db var/research.sqlite3 serve --empty`. The default private workspace stores sources in `var/medscholar.sqlite3`. Use `--public-demo` to start a separate disposable workspace with synthetic records and offline routes only.

## PubMed and reusable full text

Set a real contact email when enabling live requests. The application uses the free NCBI E-utilities API and sends the search terms and contact email to NCBI.

```bash
export NCBI_EMAIL='your-contact@example.org'
python3 -m medscholar serve
```

The **PubMed** tab accepts topics, PMID values, and DOI values or resolver links. DOI lookup queries PubMed and verifies the returned identifier. A DOI without a PubMed record will yield zero results. PubMed discovery returns bibliographic metadata. A linked PMCID can be checked through PMC OAI-PMH. The importer accepts article-level machine-readable CC BY, CC BY-SA and CC0 licenses and records the source URL, author credit when available, and license alongside its text. Read the source license and any third-party credits before redistributing excerpts.

- [NCBI E-utilities usage guidelines](https://www.ncbi.nlm.nih.gov/books/NBK25497/)
- [PMC OAI-PMH documentation](https://pmc.ncbi.nlm.nih.gov/tools/oai/)
- [PMC copyright terms](https://pmc.ncbi.nlm.nih.gov/about/copyright/)

## Import a rights-cleared file

Text and Markdown work with the baseline install. For a text-bearing PDF, install the free PDF parser in a virtual environment or have Poppler's `pdftotext` on your path.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-pdf.txt
.venv/bin/python -m medscholar import-file /path/to/cleared.pdf \
  --title 'Publication title' --source 'https://doi.org/10.0000/example' --rights cc-by
```

Use `--rights cc-by`, `cc-by-sa`, `cc0`, or `author-permission` after verifying your permission. The file importer records your attestation. Keep a copy of the license or permission separately. Use `--attribution` for the author or publisher credit. Optional `--doi` and `--pmid` retain additional identifiers. PDF passages carry a one-based page location. Scanned material needs OCR before ingestion. The extractor normalizes whitespace, splits long text with overlap, and does not recover tables and figures as structured data.

## Optional local model experiments

Install Ollama locally and download models that fit your machine. Review their licenses before redistributing them. The checked-in local experiment uses `all-minilm` for embeddings and `smollm2:135m-instruct-q4_K_M` for evidence selection. Disable Ollama cloud access using `OLLAMA_NO_CLOUD=1` on the server process, then configure the models for MedScholar AI.

```bash
ollama pull all-minilm
ollama pull smollm2:135m-instruct-q4_K_M
export MEDSCHOLAR_EMBED_MODEL='all-minilm'
export MEDSCHOLAR_ANSWER_MODEL='smollm2:135m-instruct-q4_K_M'
python3 -m medscholar serve
python3 -m medscholar.evaluate --hybrid --model-answer
```

The app connects to Ollama over loopback. Hybrid retrieval combines dense cosine ranking and BM25 using reciprocal rank fusion. The optional answer model selects evidence IDs from retrieved passages. The application renders the corresponding stored excerpts. Configure `MEDSCHOLAR_DENSE_THRESHOLD` to experiment with the default cosine cutoff of 0.55 and calibrate on a separate development set. See the [Ollama API](https://docs.ollama.com/api).

## Container

```bash
docker build -t medscholar-ai .
docker run --rm -p 127.0.0.1:8000:8000 medscholar-ai
```

The image starts in synthetic-only demo mode as a non-root user. The GitHub Actions workflow tests Python 3.11 and 3.13, uploads evaluation reports, and smoke-tests the container. See the [release checklist](docs/release.md) before any public deployment.

## Evaluation and research scope

The lexical baseline found a gold passage within the top three for **7/7** answerable questions and abstained for **3/3** unanswerable questions. All **13/13** returned citations resolved to their stored records, and **7/13** matched the exact gold passage IDs. Structural citation integrity verifies attribution and link resolution. Gold citation precision measures agreement with this fixture. Scientific validity requires a separate claim-level review. On the same synthetic benchmark, hybrid retrieval increased MRR@3 from **0.929** to **1.000**. The model-assisted run produced the same citation metrics as the hybrid extractive run. See the [evaluation methodology](docs/architecture.md#evaluation).

MedScholar AI is intended for literature research and source inspection. Researchers evaluate the candidate passages in the context of the original publication.
