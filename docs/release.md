# Development and release record

## Project direction

The project brief established local-first development, a zero paid-API budget, citation traceability, scientific caution and a public demo after security review. The blueprint supplied the six-text and ten-question benchmark, suggested Streamlit, and described a source-first workspace. The implementation uses a dependency-free HTML and WSGI application for the default setup. This preserves the offline workflow and provides direct source links plus a documented JSON API.

The AI-assisted implementation drafted the first corpus and evaluation questions, created the application and documentation, and ran checks. The project owner supplied the scope, budget and release conditions. The checked-in experiments cover lexical retrieval, local hybrid retrieval, and local model-assisted selection on the same synthetic corpus. Scientific validation requires separately annotated studies and independent claim-level review.

## Public demo checklist

- [x] Build the demo with original synthetic records and fictional measurements.
- [x] Isolate the demo database and disable ingestion and model routes in public mode.
- [x] Check repository content for credentials, local databases and private source files.
- [x] Verify safe string rendering, origin checks, local host checks, rights rejection and invalid passage links.
- [x] Verify the source inspection, comparison, abstention and mobile layout in a real browser.
- [x] Verify the Docker build and GitHub Actions on the published repository.
- [x] Deploy only the generated synthetic demo to GitHub Pages over HTTPS.
- [x] Run external smoke checks and attach the public commit, CI run and demo URLs.

The code includes local HTTP and container entry points. The release should expose only the synthetic demo. Keep source documents, contact email, credentials and databases outside the build context and repository.


## Release procedure

The public repository runs standard Ubuntu GitHub-hosted jobs for Python 3.11 and 3.13, a non-root Docker smoke test, and verification of the allowlisted Pages artifact. The container job blocks on fixable high or critical vulnerabilities and high-severity secrets detected by Trivy. The repository history is checked with Gitleaks before its initial publication. No service credentials are needed by the published demo.

GitHub Pages serves a generated artifact containing the HTML, styles, interface, demo adapter, and original synthetic data. The app searches the exported FTS5 postings in the browser. Its normalization and ranking can differ from the local SQLite workspace on new queries. The published bundle contains no local database, PubMed integration, model service, ingestion routes, or source-file uploads.

A manual run of **Verify and publish demo** with **publish** enabled verifies the same commit before deploying. The deployment job depends on the Python, Docker, image scan and static demo checks. The workflow requires GitHub Actions as the repository's Pages publishing source.


## First public deployment

- [Live synthetic demo](https://ploidi.github.io/medscholar-ai/)
- [Deployed commit](https://github.com/ploidi/medscholar-ai/commit/6ea76d1)
- [Deployment workflow with Python, Docker, Trivy and artifact checks](https://github.com/ploidi/medscholar-ai/actions/runs/52116963625)

Gitleaks found no secrets in the Git history or generated demo files. Trivy reported zero fixable high or critical advisories for the final Debian runtime image. Chrome verified the published HTTPS site, including search, comparison, abstention, citation reloads, invalid links, mobile layout and requests scoped to the static demo.
