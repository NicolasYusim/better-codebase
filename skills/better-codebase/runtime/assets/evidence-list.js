"use strict";

const renderEvidenceList = (() => {
  const previewCount = 5;
  let sequence = 0;

  function add(parent, tag, css, text) {
    const element = document.createElement(tag);
    if (css) element.className = css;
    if (text !== undefined) element.textContent = text;
    parent.append(element);
    return element;
  }

  function location(evidence) {
    if (!evidence) return "";
    const base = evidence.side === "base" ? "Base " + String(evidence.revision || "").slice(0,12) + " · " : "";
    const range = evidence.end_line && evidence.end_line !== evidence.line ? "–" + evidence.end_line : "";
    return base + evidence.path + ":" + (evidence.line || evidence.location || "?") + range;
  }

  // The browser owns the disclosure state. Materialize long excerpts only when requested.
  function populateOnOpen(disclosure, render, initiallyOpen = false) {
    if (initiallyOpen) {
      render();
      disclosure.open = true;
      return;
    }
    function populate() {
      if (!disclosure.open) return;
      disclosure.removeEventListener("toggle", populate);
      render();
    }
    disclosure.addEventListener("toggle", populate);
  }

  function displayRecord(list, record, initiallyOpen) {
    const item = add(list, "li");
    const details = add(item, "details", "source-record");
    if (record.source) details.dataset.source = record.source;
    if (record.target) details.dataset.target = record.target;
    const summary = add(details, "summary", "source-summary");
    const address = location(record.evidence);
    const citation = record.kind === "source" && address;
    add(summary, "span", "source-title", citation || record.title);
    const context = citation ? "" : [record.meta, address].filter(Boolean).join(" · ");
    if (context) add(summary, "span", "source-context", context);

    populateOnOpen(details, () => {
      const body = add(details, "div", "source-body");
      if (record.detail) add(body, "p", "source-description", record.detail);
      if (record.related) {
        if (record.actions?.length) {
          const actions = add(body, "div", "source-actions");
          for (const action of record.actions) {
            const button = add(actions, "button", "", action.label);
            button.type = "button";
            button.addEventListener("click", action.run);
          }
        }
        appendList(body, record.related(), "relationships", true);
        return;
      }
      if (record.evidence?.snippet) {
        const excerpt = add(body, "pre", "source-excerpt");
        excerpt.tabIndex = 0;
        excerpt.setAttribute("role", "group");
        excerpt.setAttribute("aria-label", "Source excerpt at " + address);
        add(excerpt, "code", "", record.evidence.snippet);
      }
      const fields = (record.provenance || []).filter(([,value]) => value);
      if (record.evidence?.side === "base" && record.evidence.revision) fields.push(["Base revision",record.evidence.revision]);
      if (record.evidence?.fingerprint) fields.push(["File SHA-256",record.evidence.fingerprint]);
      if (fields.length) {
        const provenance = add(body, "details", "source-provenance");
        add(provenance, "summary", "", "Provenance");
        populateOnOpen(provenance, () => {
          const facts = add(provenance, "dl", "source-facts");
          for (const [key,value] of fields) {
            add(facts, "dt", "", key);
            add(facts, "dd", "", value);
          }
        });
      }
    }, initiallyOpen);
  }

  function appendList(parent, records, noun, openFirst) {
    const list = add(parent, "ol", "source-rows");
    for (const [index,record] of records.slice(0,previewCount).entries()) {
      displayRecord(list, record, index === 0 && openFirst);
    }
    if (records.length <= previewCount) return;
    const more = add(parent, "details", "source-more");
    const count = records.length - previewCount;
    add(more, "summary", "", count + " more " + (count === 1 ? noun.replace(/s$/, "") : noun));
    populateOnOpen(more, () => {
      const remainder = add(more, "ol", "source-rows");
      remainder.start = previewCount + 1;
      for (const record of records.slice(previewCount)) displayRecord(remainder, record, false);
    });
  }

  return (parent, {label, records, empty = "No source records in this selection."}) => {
    const section = add(parent, "section", "source-index");
    const heading = add(section, "div", "source-heading");
    const title = add(heading, "h3", "", label);
    title.id = "source-index-" + ++sequence;
    section.setAttribute("aria-labelledby", title.id);
    add(heading, "span", "source-count", String(records.length));
    if (!records.length) add(section, "p", "source-empty", empty);
    else {
      const noun = records[0].related ? "module pairs" : records[0].kind === "source" ? "citations" : "relationships";
      appendList(section, records, noun, !records[0].related);
    }
    return section;
  };
})();

function relationshipEvidence(edge, nodeIndex) {
  return {kind:edge.relation,source:edge.source,target:edge.target, meta:edge.relation.replaceAll("_"," "),
    title:(nodeIndex.get(edge.source)?.label || edge.source) + " → " + (nodeIndex.get(edge.target)?.label || edge.target),
    detail:[edge.origin,edge.resolution].filter(Boolean).join(" · ").replaceAll("_"," "), evidence:edge.evidence,
    provenance:[["Relationship",edge.relation],["Source node",edge.source],["Target node",edge.target],
      ["Origin",edge.origin],["Resolution",edge.resolution],["Extractor",[edge.producer,edge.extractor_version].filter(Boolean).join(" ")],
      ["Snapshot",edge.snapshot]].filter(([,value]) => value)};
}
