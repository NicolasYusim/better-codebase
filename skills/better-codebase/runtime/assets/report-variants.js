"use strict";

// Keep the recorded verdict intact when a separate review later selects a candidate.
function confirmation(diet, row) {
  return diet.resolutions?.find(event => event.candidate === row.id)?.resolution;
}

function selectedByReview(diet, row) {
  return row.status === "accepted" || Boolean(confirmation(diet, row));
}

// Reconstruct the selection just before a proposal. A later confirmation
// can select an earlier attempt, even after more rejections or flags.
function keptAttempt(diet, before = diet.decisions.length + 1) {
  const attempts = new Map();
  const flags = diet.flags || [];
  const confirmations = diet.resolutions || [];
  let selected = 0, revision = 0, flag = 0, event = 0, retry = 0;
  for (let i = 0; i < before; i++) {
    while (true) {
      if (diet.rechecks?.[retry]?.journal_revision === revision) {
        retry++;
      } else if (confirmations[event]?.resolution.journal_revision === revision) {
        selected = attempts.get(confirmations[event++].candidate) || 0;
      } else if (flags[flag]?.after_attempt === i) {
        flag++;
      } else break;
      revision++;
    }
    if (i + 1 === before) break;
    const row = diet.decisions[i];
    attempts.set(row.id, i + 1);
    if (row.status === "accepted") selected = i + 1;
    revision++;
  }
  const expected = diet.decisions[before - 1]?.parent_snapshot ?? diet.selected_snapshot;
  return selected && diet.decisions[selected - 1].snapshot === expected ? selected : 0;
}

function patchPreview(parent, patch, files) {
  if (!patch) { el("p", "Empty patch", parent); return; }
  const editor = el("div", undefined, parent);
  editor.className = "patch-preview";
  const header = el("div", undefined, editor);
  header.className = "patch-header";
  el("code", files.join(", ") || "Patch", header);
  const lines = el("div", undefined, editor);
  lines.className = "patch-lines";
  lines.tabIndex = 0;
  lines.setAttribute("role", "region");
  lines.setAttribute("aria-label", "Patch preview");

  // Only classify signs inside a unified hunk. Keep non-text changes and
  // multi-file boundaries legible, and bound the number of DOM rows.
  const limit = 800;
  const rows = patch.split("\n", limit + 2);
  const partial = rows.length > limit + 1 || (rows.length > limit && rows[limit] !== "");
  let hunk = false, binary = false, added = 0, removed = 0;
  for (const line of rows.slice(0, limit)) {
    if (line.startsWith("diff --git ")) { hunk = false; binary = false; }
    if (binary) continue;
    if (line.startsWith("@@ ")) hunk = true;
    if (!hunk && (/^index [0-9a-f]+\.\.[0-9a-f]+/.test(line) ||
        (files.length === 1 && /^(diff --git |--- a\/|\+\+\+ b\/)/.test(line)))) continue;
    if (line === "") continue;
    if (line === "GIT binary patch") {
      el("div", "Binary patch · Open the raw diff to inspect it.", lines);
      binary = true;
      continue;
    }
    const row = el("div", line, lines);
    if (hunk && line[0] === "+") { row.className = "patch-add"; added++; }
    else if (hunk && line[0] === "-") { row.className = "patch-remove"; removed++; }
    else if (!hunk || line.startsWith("@@ ")) row.className = "patch-meta";
  }
  if (partial) el("p", "Preview truncated. Open the raw diff for the full patch.", editor);
  else {
    if (added) el("span", "+" + added, header).className = "patch-add";
    if (removed) el("span", "−" + removed, header).className = "patch-remove";
  }
}

function patchView(canvas, diet) {
  const bar = el("div", undefined, canvas);
  bar.className = "patch-bar";
  const choices = el("div", undefined, bar);
  choices.className = "patch-switch";
  choices.setAttribute("role", "group");
  choices.setAttribute("aria-label", "Compare patches");
  const label = el("span", undefined, bar);
  label.setAttribute("role", "status");
  const body = el("div", undefined, canvas);
  const kept = keptAttempt(diet);
  function show(key) {
    variant = key;
    for (const b of choices.children) b.setAttribute("aria-pressed", String(b.dataset.patch === key));
    const original = key === "original";
    const snapshot = original ? diet.original_snapshot : diet.selected_snapshot;
    label.textContent = key === "application" ? "Original → final · Working tree only" :
      original ? "Before any attempts" : kept ? "✓ Kept from attempt " + kept :
      snapshot && snapshot === diet.original_snapshot ? "Original retained" : "Final snapshot";
    label.classList.toggle("kept", Boolean(key === "reduced" && kept));
    body.replaceChildren();
    const patch = diet[key + "_patch"] || "";
    if (key === "application" && diet.application_lossy)
      el("p", "Text preview only. Inspect the exact bytes in application.patch before approving.", body);
    patchPreview(body, patch, diet.structure[key + "_files"] || []);
    const raw = el("details", undefined, body);
    el("summary", "Raw diff and snapshot", raw);
    el("p", "Snapshot · " + snapshot, raw).className = "meta";
    if (key === "application") {
      el("p", "Original · " + diet.original_snapshot, raw).className = "meta";
      el("p", "Patch SHA-256 · " + diet.application_patch_sha256, raw).className = "meta";
      el("p", "Approval SHA-256 · " + diet.approval_sha256, raw).className = "meta";
    }
    el("pre", patch || "Empty patch", raw);
  }
  const labels = {original:"Original patch", reduced:"Final patch"};
  if (typeof diet.application_patch === "string") labels.application = "Changes to apply";
  for (const [key, name] of Object.entries(labels)) {
    const b = button(choices, name, () => {
      if (key !== variant) show(key);
    });
    b.dataset.patch = key;
  }
  show(variant);
}

function attemptFlags(diet, row) {
  return (diet.flags || []).filter(f => f.snapshot === row.snapshot &&
    (f.candidate ? f.candidate === row.id : selectedByReview(diet, row)));
}

function reviewerNotes(parent, flags) {
  for (const flag of flags) {
    const note = el("div", undefined, parent);
    note.className = "reviewer-flag";
    el("strong", "Reviewer flag", note);
    el("small", flag.after_attempt ? "After attempt " + flag.after_attempt : "Before the first attempt", note);
    if (flag.requirement) el("small", "Requirement · " + flag.requirement, note);
    el("p", flag.reason, note);
    el("span", "Unverified · Apply blocked for this snapshot", note);
  }
}

function decisionView(item, detail) {
  const diet = report.diet;
  // Reading layout for the scroll reset while the panel is empty can clamp
  // the page scroll and move both attempt buttons on narrow screens.
  detail.scrollTop = 0;
  detail.replaceChildren();
  byId("detailTitle").textContent = item ? item.label + " outcome" : "Attempt outcome";
  if (item) {
    const d = item.value;
    const title = el("div", undefined, detail);
    title.className = "attempt-title";
    el("h3", d.proposal.reduction, title);
    const status = el("strong", d.status, title);
    status.dataset.decision = d.status;
    const late = confirmation(diet, d);
    const previous = keptAttempt(diet, item.attempt);
    const outcome = late ? "Initially unverified. Selected after independent review at revision " +
      (late.journal_revision + 1) + " without rerunning checks." : d.status === "accepted" ?
      (item.attempt === keptAttempt(diet) ? "This attempt produced the final patch." : "This attempt was accepted.") :
      previous ? "The patch from attempt " + previous + " stayed in place." : "The original patch stayed in place.";
    const failed = (d.checks || []).filter(check => check.status === "failed").length;
    el("p", (failed ? failed + " of " + d.checks.length + " checks failed. " : "") + outcome, detail);
    if (!late && !failed && d.reason && d.reason !== d.proposal.reduction) el("p", d.reason, detail).className = "note";
    checks(detail, d.checks);
    if (!d.checks?.length) el("p", "No checks recorded for this attempt.", detail);
    reviewerNotes(detail, attemptFlags(diet, d));
    const conflict = diet.check_conflicts?.[d.snapshot];
    if (conflict?.length) {
      const message = el("div", undefined, detail);
      message.className = "reviewer-flag";
      el("strong", "Conflicting check results", message);
      el("p", conflict.join(", ") + " passed and failed on this snapshot. Capture again with stable inputs.", message);
    }
    for (const reason of d.proposal.limitations || []) el("p", "Declared gap · " + reason, detail);
    const resolution = late || d.resolution;
    if (resolution && selectedByReview(diet, d)) {
      for (const [id, evidence] of Object.entries(resolution.evidence)) {
        const gaps = diet.review_gaps || diet.flags || [];
        const index = diet.review_gaps ? gaps.findIndex(gap => gap.id === id) : Number(id) - 1;
        const review = el("div", undefined, detail);
        review.className = "reviewer-flag resolved-flag";
        el("strong", "Replacement reviewed · Gap " + (index + 1), review);
        el("small", gaps[index]?.reason || "See the original journal", review);
        el("p", evidence, review);
      }
    }
    const record = el("details", undefined, detail);
    el("summary", "Attempt details", record);
    facts(record, [["Candidate",d.id],["Changed files", d.changed?.join(", ") || "None recorded"],
      ["Recorded reason",d.reason],
      ["Purpose",d.proposal.purpose],["Challenge",d.proposal.challenger],
      ["Candidate snapshot",d.snapshot || "Not materialized"]]);
  } else el("p", diet.decisions.length ? "No attempts match these filters." : "No attempts recorded.", detail);
  for (const event of diet.rechecks || []) {
    if (event.snapshot !== item?.value.snapshot) continue;
    const group=el("details",undefined,detail);
    el("summary","Selection recheck · revision "+(event.journal_revision+1),group);
    checks(group,event.checks);
  }
  const baseline = el("details", undefined, detail);
  el("summary", "Original checks", baseline);
  checks(baseline, diet.baseline);
  reviewerNotes(baseline, (diet.flags || []).filter(f => f.snapshot === diet.original_snapshot));
  for (const limit of diet.limitations || []) el("p", limit, detail);
}

function variantsView(item, canvas, detail) {
  const diet = report.diet;
  if (!diet) { el("p", "No Diff Diet session attached.", canvas); return; }
  section(canvas, diet.contract.task, diet.contract.intended_behavior);
  const source = report.conditions.diet_source === "session" ? "Session checked at export" : "Export only · Session not checked";
  const revision = diet.journal_revision == null ? "" : "Revision " + diet.journal_revision + " · ";
  el("p", revision + source + ". Recheck the session before applying.", canvas).className = "meta journal-source";
  patchView(canvas, diet);
  decisionView(item, detail);
  const structural = diet.structural_comparison;
  if (structural) {
    section(canvas,"Structural changes", "Original → final · "+structural.status);
    for (const action of ["removed", "added"]) {
      const changes = structural[action];
      if (!changes) continue;
      const counts = [];
      if (changes.node_count) counts.push(changes.node_count + (changes.node_count === 1 ? " node" : " nodes"));
      if (changes.edge_count) counts.push(changes.edge_count + (changes.edge_count === 1 ? " relation" : " relations"));
      const summary = (counts.join(" and ") || "Nothing") + " " + action;
      if (!changes.nodes.length && !changes.edges.length) { el("p", summary, canvas); continue; }
      const group = el("details", undefined, canvas);
      el("summary", summary + (changes.truncated ? " · first 40 shown" : ""), group);
      const list = el("ul",undefined,group);
      changes.nodes.forEach(n=>el("li",n.kind+" · "+n.label+" · "+(n.path||"external"),list));
      changes.edges.forEach(e=>el("li",e.source+" → "+e.target+" · "+e.relation+
        " · "+e.evidence.path+":"+(e.evidence.line||"?"),list));
    }
    if (structural.status !== "ready") structural.limitations.forEach(l=>el("p",l,canvas));
  }
}
