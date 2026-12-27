"use strict";

const byId = (id) => document.getElementById(id);
const library = byId("library-list");
const results = byId("results");
const dialog = byId("passage-dialog");
const documents = new Map();

function element(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content != null) node.textContent = content;
  return node;
}

function link(label, href, external = false) {
  const node = element("a", "", label);
  if (external) {
    const target = new URL(href);
    if (!["https:", "http:"].includes(target.protocol)) return element("span", "", label);
    node.target = "_blank";
    node.rel = "noopener noreferrer";
  }
  node.href = href;
  return node;
}

function notice(target, message) {
  target.replaceChildren(element("div", "notice", message));
}

async function api(path, data) {
  if (globalThis.medScholarDemoRequest) return globalThis.medScholarDemoRequest(path, data);
  const options = data === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data),
  };
  const response = await fetch(path, options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "The workspace request failed.");
  return payload;
}

function selectedIds() {
  return Array.from(library.querySelectorAll("input:checked"), (input) => input.value);
}

async function loadLibrary() {
  const checked = new Set(selectedIds());
  const payload = await api("/api/documents");
  documents.clear();
  library.replaceChildren();
  const engines = {hybrid: "Local hybrid retrieval", lexical: "Local lexical retrieval", static: "Public synthetic demo"};
  byId("engine").textContent = engines[payload.retrieval] || "Research workspace";
  byId("pubmed-tab").hidden = !payload.pubmed_enabled;
  byId("document-count").textContent = payload.documents.length;
  for (const doc of payload.documents) {
    documents.set(doc.id, doc);
    const label = element("label", "source-option");
    const checkbox = element("input");
    checkbox.type = "checkbox";
    checkbox.value = doc.id;
    checkbox.checked = checked.has(doc.id);
    const meta = element("span");
    meta.append(element("strong", "", doc.title), element("small", "",
      doc.kind === "synthetic" ? "Synthetic research record" :
        [doc.kind.toUpperCase(), doc.pmid ? "PMID " + doc.pmid : doc.doi].filter(Boolean).join(" · ")));
    label.append(checkbox, meta);
    library.append(label);
  }
  if (!documents.size) library.append(element("p", "", "No sources indexed yet."));
}

function locator(passage) {
  return [passage.section, "Passage " + passage.position, passage.page ? "Page " + passage.page : null]
    .filter(Boolean).join(" · ");
}

function resultsView(payload, compare) {
  if (payload.status === "insufficient_evidence") {
    results.replaceChildren(element("h2", "", "Insufficient evidence"), element("div", "notice", payload.message));
    return;
  }
  const heading = element("div", "result-heading");
  heading.append(element("h2", "", compare ? "Publication comparison" : "Supporting passages"),
    element("small", "", payload.mode));
  const grid = element("div", "evidence-grid" + (compare ? " comparison" : ""));
  for (const group of payload.groups) {
    if (!group.sources.length) {
      const card = element("div", "missing");
      card.append(element("h3", "", documents.get(group.document_id)?.title || group.document_id),
        element("p", "", "No supporting passage found."));
      grid.append(card);
    }
    for (const source of group.sources) {
      const {passage, document: doc, href} = source;
      const card = element("article", "evidence-card");
      const citation = link("Inspect source passage ↗", href);
      citation.addEventListener("click", (event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        const url = new URL(location.href);
        url.searchParams.set("passage", passage.id);
        history.pushState({}, "", url);
        openPassage(passage.id);
      });
      card.append(element("h3", "", doc.title), element("div", "locator", locator(passage)),
        element("blockquote", "", passage.text), citation);
      grid.append(card);
    }
  }
  results.replaceChildren(heading, element("p", "", payload.message), grid);
}

let passageRequest = 0;

async function openPassage(id) {
  const request = ++passageRequest;
  const target = byId("passage-content");
  const heading = element("h2", "", "Loading source…");
  heading.id = "passage-title";
  target.replaceChildren(heading);
  if (!dialog.open) dialog.showModal();
  try {
    const {passage, document: doc} = await api("/api/passages?id=" + encodeURIComponent(id));
    if (request !== passageRequest) return;
    heading.textContent = doc.title;
    const links = element("div", "dialog-links");
    if (doc.url) links.append(link("Open original source ↗", doc.url, true));
    if (doc.doi) links.append(link("DOI ↗", "https://doi.org/" + doc.doi.split("/").map(encodeURIComponent).join("/"), true));
    const copy = element("button", "primary", "Copy passage link");
    copy.type = "button";
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(location.href);
        copy.textContent = "Link copied";
      } catch {
        copy.textContent = "Copy from the address bar";
      }
    });
    links.append(copy);
    target.append(element("div", "locator", locator(passage)), element("blockquote", "", passage.text));
    if (doc.attribution) target.append(element("p", "", "Authors / credit: " + doc.attribution));
    target.append(element("p", "", "Rights: " + doc.rights), links);
  } catch (error) {
    if (request !== passageRequest) return;
    heading.textContent = "Source unavailable";
    target.append(element("div", "notice", error.message));
  }
}

function syncPassage() {
  const id = new URLSearchParams(location.search).get("passage");
  if (id) openPassage(id);
  else if (dialog.open) dialog.close();
}

byId("close-passage").addEventListener("click", () => dialog.close());
dialog.addEventListener("close", () => {
  passageRequest++;
  const url = new URL(location.href);
  if (!url.searchParams.has("passage")) return;
  url.searchParams.delete("passage");
  history.replaceState({}, "", url);
});
window.addEventListener("popstate", syncPassage);

byId("question-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector("button[type=submit]");
  if (button.disabled) return;
  const compare = byId("compare").checked;
  const ids = selectedIds();
  if (compare && ids.length < 2) {
    notice(results, "Select at least two publications in the Source library.");
    return;
  }
  button.disabled = true;
  results.replaceChildren(element("p", "", "Searching the indexed corpus…"));
  try {
    const payload = await api("/api/answer", {query: byId("query").value, compare, document_ids: ids.length ? ids : null});
    resultsView(payload, compare);
  } catch (error) {
    notice(results, error.message);
  } finally {
    button.disabled = false;
  }
});

document.querySelectorAll("[data-example]").forEach((button) => {
  button.addEventListener("click", () => {
    byId("query").value = button.dataset.example;
    byId("question-form").requestSubmit();
  });
});

function tab(pubmed) {
  byId("library-tab").setAttribute("aria-pressed", String(!pubmed));
  byId("pubmed-tab").setAttribute("aria-pressed", String(pubmed));
  byId("pubmed-panel").hidden = !pubmed;
  library.hidden = pubmed;
}
byId("library-tab").addEventListener("click", () => tab(false));
byId("pubmed-tab").addEventListener("click", () => tab(true));

byId("pubmed-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const target = byId("pubmed-results");
  const submit = event.currentTarget.querySelector("button");
  if (submit.disabled) return;
  submit.disabled = true;
  target.replaceChildren(element("p", "", "Connecting to PubMed…"));
  try {
    const payload = await api("/api/pubmed", {query: byId("pubmed-query").value});
    target.replaceChildren();
    if (!payload.records.length) target.append(element("p", "", "No PubMed records found."));
    for (const record of payload.records) {
      const item = element("article", "pubmed-record");
      item.append(element("h3", "", record.title),
        element("p", "", [record.journal, record.year, "PMID " + record.pmid, record.doi].filter(Boolean).join(" · ")),
        link("Open PubMed record ↗", record.url, true));
      if (record.status.some((type) => /Retract|Concern|Preprint/i.test(type))) {
        item.append(element("p", "", "Publication type: " + record.status.join(", ")));
      }
      if (record.pmcid) {
        const blocked = record.status.some((type) => /Retract|Concern/i.test(type));
        const button = element("button", "primary", blocked ? "Import blocked by record status" : "Check rights & index full text");
        button.type = "button";
        button.disabled = blocked;
        button.addEventListener("click", async () => {
          button.disabled = true;
          try {
            await api("/api/pmc/import", {pmcid: record.pmcid});
            await loadLibrary();
            button.textContent = "Indexed";
          } catch (error) {
            item.append(element("p", "notice", error.message));
            button.disabled = false;
          }
        });
        item.append(button);
      }
      target.append(item);
    }
  } catch (error) {
    notice(target, error.message);
  } finally {
    submit.disabled = false;
  }
});

loadLibrary().catch((error) => notice(library, error.message));
syncPassage();
