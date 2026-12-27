"use strict";

// The Pages bundle contains only the synthetic corpus and its precomputed FTS5 postings.
globalThis.medScholarDemoRequest = (() => {
  let dataset;

  function termsFor(query, stopWords) {
    const words = query.toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
    return [...new Set(words.filter(word => !stopWords.has(word)))].slice(0, 32);
  }

  function reduced(word) {
    return word.length > 4 ? word.replace(/(?:eed|ing|ed|es|s)$/, "") : word;
  }

  function posting(word, postings) {
    if (postings.has(word)) return postings.get(word);
    const stem = reduced(word);
    for (const [term, matches] of postings) {
      if (reduced(term) === stem) return matches;
    }
    return {};
  }

  async function load() {
    const response = await fetch(new URL("./demo-data.json", location.href));
    if (!response.ok) throw new Error("The synthetic corpus could not be loaded.");
    const corpus = await response.json();
    return {
      ...corpus,
      documentsById: new Map(corpus.documents.map(doc => [doc.id, doc])),
      passagesById: new Map(corpus.passages.map(passage => [passage.id, passage])),
      postings: new Map(Object.entries(corpus.postings)),
      stopWords: new Set(corpus.stopWords),
    };
  }

  function sourcesFor(corpus, terms, scope, limit) {
    const candidates = new Map();
    for (const term of terms) {
      for (const [id, score] of Object.entries(posting(term, corpus.postings))) {
        const passage = corpus.passagesById.get(id);
        if (scope && !scope.includes(passage.doc_id)) continue;
        const candidate = candidates.get(id) || {passage, score: 0, matched: 0};
        candidate.score += score;
        candidate.matched++;
        candidates.set(id, candidate);
      }
    }
    return [...candidates.values()]
      .filter(candidate => candidate.matched >= Math.min(2, terms.length))
      .sort((a, b) => b.score - a.score || a.passage.id.localeCompare(b.passage.id, "en"))
      .slice(0, limit)
      .map(({passage, score}) => ({
        passage, score,
        document: corpus.documentsById.get(passage.doc_id),
        href: "?" + new URLSearchParams({passage: passage.id}),
      }));
  }

  return async (path, data) => {
    dataset ||= load().catch(error => {
      dataset = undefined;
      throw error;
    });
    const corpus = await dataset;
    if (path === "/api/documents") {
      return {documents: corpus.documents, pubmed_enabled: false, retrieval: "static"};
    }
    if (path.startsWith("/api/passages?")) {
      const id = new URLSearchParams(path.split("?")[1]).get("id");
      const passage = corpus.passagesById.get(id);
      if (!passage) throw new Error("Passage not found.");
      return {passage, document: corpus.documentsById.get(passage.doc_id)};
    }
    if (path !== "/api/answer") throw new Error("Route unavailable in the public demo.");

    if (typeof data.query !== "string" || !data.query.trim() || data.query.length > 600) {
      throw new Error("Provide a research question of up to 600 characters.");
    }
    const ids = data.document_ids ? [...new Set(data.document_ids)] : null;
    if (ids?.some(id => !corpus.documentsById.has(id))) throw new Error("A selected document does not exist.");
    if (data.compare && (!ids || ids.length < 2)) throw new Error("Select at least two publications to compare.");
    const terms = termsFor(data.query, corpus.stopWords);
    const scopes = data.compare ? ids.map(id => [id]) : [ids];
    const groups = scopes.map(scope => ({
      document_id: data.compare ? scope[0] : null,
      sources: sourcesFor(corpus, terms, scope, data.compare ? 1 : 3),
    }));
    const covered = groups.filter(group => group.sources.length).length;
    return {
      status: !covered ? "insufficient_evidence" : covered < groups.length ? "partial_evidence" : "evidence_found",
      message: !covered ? corpus.abstain : covered < groups.length
        ? "Some selected publications had no matching passages." : "Candidate evidence from the synthetic corpus.",
      mode: "extractive",
      groups,
    };
  };
})();
