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
- [ ] Verify the Docker build and GitHub Actions on the published repository.
- [ ] Approve repository visibility and confirm ownership and licensing terms for the code.
- [ ] Deploy only the synthetic demo, behind a reviewed HTTP server or gateway with request limits and TLS.
- [ ] Run external smoke checks and attach the public commit, CI run and demo URLs.

The code includes local HTTP and container entry points. The release should expose only the synthetic demo. Keep source documents, contact email, credentials and databases outside the build context and repository.
