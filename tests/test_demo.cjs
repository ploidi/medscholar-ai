"use strict";

const assert = require("node:assert/strict");
const { readFile, readdir } = require("node:fs/promises");
const path = require("node:path");
const vm = require("node:vm");

async function verify(output) {
  const files = await readdir(output);
  assert.deepEqual(files.sort(), [".nojekyll", "app.css", "app.js", "demo-data.json", "demo.js", "index.html"]);
  const html = await readFile(path.join(output, "index.html"), "utf8");
  assert.match(html, /Content-Security-Policy/);
  assert.match(html, /src="\.\/app.js"/);
  assert.doesNotMatch(html, /(?:src|href)="\//);

  const corpus = JSON.parse(await readFile(path.join(output, "demo-data.json"), "utf8"));
  assert.equal(corpus.documents.length, 6);
  assert.ok(corpus.documents.every(doc => doc.kind === "synthetic" && !doc.url && !doc.pmid && !doc.doi));
  const context = vm.createContext({
    location: {href: "https://example.com/medscholar-ai/"},
    URL, URLSearchParams,
    fetch: async url => {
      assert.equal(url.href, "https://example.com/medscholar-ai/demo-data.json");
      return {ok: true, json: () => corpus};
    },
  });
  vm.runInContext(await readFile(path.join(output, "demo.js"), "utf8"), context);
  const api = context.medScholarDemoRequest;
  assert.equal((await api("/api/documents")).pubmed_enabled, false);
  const questions = JSON.parse(await readFile(path.join(__dirname, "../data/questions.json"), "utf8"));
  for (const item of questions) {
    const result = await api("/api/answer", {query: item.question});
    const found = new Set(result.groups.flatMap(group => group.sources.map(source => source.passage.id)));
    if (item.expected.length) {
      assert.ok(item.expected.some(id => found.has(id)), item.id);
    } else {
      assert.equal(result.status, "insufficient_evidence", item.id);
    }
    for (const source of result.groups.flatMap(group => group.sources)) {
      const id = new URLSearchParams(source.href).get("passage");
      const citation = await api("/api/passages?id=" + encodeURIComponent(id));
      assert.equal(citation.passage.text, source.passage.text);
      assert.equal(citation.document.id, source.document.id);
    }
  }
  const comparison = await api("/api/answer", {
    query: "What happened at the 15-minute interval in the simulations?",
    document_ids: ["demo:atlas", "demo:beacon"],
    compare: true,
  });
  assert.equal(comparison.status, "evidence_found");
  assert.equal(comparison.groups.length, 2);
  assert.ok(comparison.groups.every(group => group.sources.length === 1));
  await assert.rejects(api("/api/passages?id=invalid"), /Passage not found/);
  await assert.rejects(api("/api/pubmed", {query: "31452104"}), /Route unavailable/);
  await assert.rejects(api("/api/pmc/import", {pmcid: "PMC12345"}), /Route unavailable/);
  console.log("Static demo passed synthetic-data isolation, corpus coverage, abstention, comparison and citation checks.");
}

verify(process.argv[2]).catch(error => {
  console.error(error);
  process.exitCode = 1;
});
