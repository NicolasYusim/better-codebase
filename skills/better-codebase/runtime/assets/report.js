"use strict";
initReportExport();
const byId = id => document.getElementById(id);
const report = JSON.parse(byId("data").textContent);
const snap = report.snapshot;
const graph = report.graph;
const nodes = new Map(graph.nodes.map(n => [n.id, n]));
const changed = new Set(snap.changed);
const impacted = new Set((report.impact.nodes || []).map(n => n.id));
const titles = ["Structure", "Diff impact", "Evidence", "Variants"];
let view = 0;
let selected = "";
let neighborLimit = 4;
let variant = "reduced";
let pathResult = null;
let graphPage = "overview";
let activeModule = "";
let groupModules = null;
let listLimit = 50;
let trail = [];

function el(tag, text, parent) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (parent) parent.append(node);
  return node;
}
function entryIcon(parent, kind) {
  const shape = {
    overview: "M7 2h4v4H7z M2 12h4v4H2z M12 12h4v4h-4z M9 6v3 M4 12V9h10v3",
    file: "M4 2.5h6.2L14 6.3v9.2H4z M10 2.8v3.8h3.7",
    folder: "M2 5h5.1l1.4 1.5H16v8H2z M2 5V3.6h5.2l1.4 1.5H15",
    symbol: "M6.6 3.7H6c-1.2 0-1.8.7-1.8 1.9v1.2C4.2 8.1 3.6 9 2.5 9c1.1 0 1.7.9 1.7 2.2v1.2c0 1.2.6 1.9 1.8 1.9h.6 M11.4 3.7h.6c1.2 0 1.8.7 1.8 1.9v1.2c0 1.3.6 2.2 1.7 2.2-1.1 0-1.7.9-1.7 2.2v1.2c0 1.2-.6 1.9-1.8 1.9h-.6",
    external: "M4 5v9h9v-4 M8 4h6v6 M14 4 7.5 10.5",
    list: "M5 4h9v11H4V4z M6.8 7h4.8 M6.8 10h3.1",
  };
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 18 18");
  svg.setAttribute("class", "entry-icon");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  const type = kind === "overview" ? "overview" : ["file","inventory"].includes(kind) ? "file" : ["directory","module"].includes(kind) ? "folder"
    : ["external","unresolved"].includes(kind) ? "external" : view < 2 ? "symbol" : "list";
  path.setAttribute("d", shape[type]);
  svg.append(path);
  parent.append(svg);
}
function button(parent, label, action, pressed) {
  const b = el("button", label, parent);
  b.type = "button";
  if (pressed !== undefined) b.setAttribute("aria-pressed", String(pressed));
  b.onclick = action;
  return b;
}
function options(element, values, all, display = value => value) {
  element.replaceChildren(new Option(all, ""));
  for (const value of [...new Set(values)].sort()) element.add(new Option(display(value), value));
}
function facts(parent, entries) {
  const list = el("dl", undefined, parent);
  for (const [label, value] of entries) {
    el("dt", label, list);
    el("dd", value, list);
  }
}
function section(parent, name, text) {
  el("h3", name, parent);
  if (text) el("p", text, parent);
}
function checks(parent, entries) {
  for (const check of entries || []) {
    const heading = el("h3", (check.id || check.command) + " · ", parent);
    const status = el("span", check.status, heading);
    status.className = "check-status";
    status.dataset.status = check.status;
    const result = check.result || (check.covers || []).join(", ");
    if (result) el("p", result, parent);
    if (check.output) el("pre", check.output, parent);
  }
}
function moduleOf(path) { return path ? path.split("/")[0] : "(external)"; }

function remember() {
  trail.push({graphPage, activeModule, selected, groupModules, neighborLimit, pathResult,
    search: byId("search").value, group: byId("group").value, relation: byId("filter").value});
  if (trail.length > 32) trail.shift();
}

function renderGraphPage() {
  // The graph measures its new canvas while the other panels are still empty.
  // Keep the document tall enough for the browser to retain the reader's scroll.
  const workspace = byId("workspace");
  workspace.style.minHeight = workspace.getBoundingClientRect().height + "px";
  try {
    render();
  } finally {
    workspace.style.removeProperty("min-height");
  }
}

function openGraph(page, module = "", id = "") {
  if (graphPage === page && activeModule === module && selected === id) return;
  remember();
  graphPage = page;
  activeModule = module;
  selected = id;
  pathResult = null;
  neighborLimit = 4;
  listLimit = 50;
  byId("search").value = "";
  byId("group").value = "";
  renderGraphPage();
}

function previousGraph() {
  const last = trail.pop();
  if (!last) return;
  graphPage = last.graphPage;
  activeModule = last.activeModule;
  selected = last.selected;
  groupModules = last.groupModules;
  neighborLimit = last.neighborLimit;
  pathResult = last.pathResult;
  byId("search").value = last.search;
  byId("group").value = last.group;
  byId("filter").value = last.relation;
  renderGraphPage();
  const back = byId("graphNavigation").querySelector("button:not([disabled])");
  (back || byId("viewTitle")).focus({preventScroll:true});
}

function inspectNode(node) {
  if (!node) return;
  openGraph("neighborhood", moduleOf(node.path), node.id);
}

function openPoint(node) {
  if (graphPage === "overview" && node.kind === "file" && node.path === moduleOf(node.path)) {
    openGraph("module", node.path);
  } else {
    inspectNode(node);
  }
}

function entries() {
  if (view === 2) return report.findings.map(f => ({
    id:f.id, label:f.mechanism, path:f.evidence[0].path, kind:f.owner, value:f
  }));
  if (view === 3) return (report.diet?.decisions || []).map(d => ({
    id:d.id, label:d.id, kind:d.status, path:(d.changed || [])[0] || "", value:d
  }));
  let rows = graph.nodes;
  if (view === 1) rows = rows.filter(n => changed.has(n.path) || impacted.has(n.id));
  else if (snap.scope[0] !== "." || snap.diff) {
    const scope = new Set(snap.selected);
    rows = rows.filter(n => scope.has(n.path));
  }
  const indexed = new Set(rows.map(n => n.path));
  const inventory = (view === 1 ? snap.changed : snap.selected).filter(p => !indexed.has(p));
  return [...rows, ...inventory.map(p => ({id:"file:" + p, label:p, path:p, kind:"inventory"}))];
}

function graphScope(rows, edges) {
  const ids = new Set(rows.map(node => node.id));
  const points = new Map(rows.map(node => [node.id, node]));
  const links = edges.filter(edge => ids.has(edge.source) || ids.has(edge.target));
  for (const edge of links) {
    for (const id of [edge.source, edge.target]) {
      if (!points.has(id) && nodes.has(id)) points.set(id, nodes.get(id));
    }
  }
  return {points: [...points.values()], links, context: points.size - rows.length};
}

function moduleGraph(points, links) {
  const groups = new Map();
  const index = new Map();
  for (const node of points) {
    const name = moduleOf(node.path);
    if (!groups.has(name)) groups.set(name, {id: "module:" + name, label: name, kind: "module", count: 0});
    const group = groups.get(name);
    group.count++;
    if (changed.has(node.path)) group.changed = true;
    index.set(node.id, group);
  }
  const connections = new Map();
  for (const edge of links) {
    const from = index.get(edge.source), to = index.get(edge.target);
    if (!from || !to || from === to) continue;
    const key = JSON.stringify([from.id, to.id, edge.relation]);
    if (!connections.has(key)) connections.set(key, {
      source: from.id, target: to.id, relation: edge.relation, count: 0,
      from: from.label, to: to.label, first: edge
    });
    connections.get(key).count++;
  }
  return {points: [...groups.values()], links: [...connections.values()].sort((a,b) => b.count - a.count)};
}

function pointTone(node) {
  if (node.kind === "unresolved" || node.kind === "external") return "external";
  if (node.changed || changed.has(node.path)) return "changed";
  if (["module","file","inventory"].includes(node.kind)) return "file";
  return "symbol";
}

function drawScene(canvas, points, links, mode, anchor, onSelect) {
  const display = points.map(n => ({...n, changed: n.changed || changed.has(n.path), tone: pointTone(n)}));
  const drawn = drawReportGraph(canvas, {points: display, edges: links, mode, anchor, onSelect});
  if (drawn.hidden) {
    el("p", drawn.shown + " of " + drawn.total + " nodes drawn. Narrow the map with search or module filters.", canvas).className = "meta";
  }
  const legend = byId("graphLegend");
  if (drawn.hiddenEdges) {
    el("p", drawn.hiddenEdges + " relationship records outside the displayed graph.", canvas).className = "meta";
  }
  const labels = {file: "File / module", symbol: "Symbol", changed: "Changed", external: "External / unresolved"};
  for (const tone of new Set(display.map(n => n.tone))) {
    const item = el("span", labels[tone], legend);
    item.dataset.tone = tone;
  }
  return drawn;
}

function showOverview(rows, edges, canvas, detail) {
  const scene = graphScope(rows, edges);
  const groups = moduleGraph(scene.points, scene.links);
  const grouped = groupModules ?? scene.points.length > 20;
  const data = grouped ? groups : scene;
  const byPoint = new Map(data.points.map(n => [n.id,n]));
  drawScene(canvas, data.points, data.links, "overview", "", id => {
    const node = byPoint.get(id);
    if (grouped) openGraph("module", node.label);
    else openPoint(node);
  });
  const grouping = button(byId("graphTools"), "Group by module", () => {
    groupModules = !grouped;
    render();
    byId("groupMap").focus({preventScroll:true});
  }, grouped);
  grouping.id = "groupMap";
  const label = grouped ? groups.points.length + " modules" : scene.points.length + " nodes";
  if (view === 0) byId("viewTitle").textContent = "Repository map";
  byId("caption").textContent = (view === 1 ? impactCaption() + " · " : "") +
    label + " · " + scene.links.length + " source relationships" +
    (scene.context ? " · " + scene.context + " directly connected nodes outside the selection" : "");
  byId("detailTitle").textContent = "Module connections";
  const pairs = new Map();
  for (const link of groups.links) {
    const key = JSON.stringify([link.from, link.to]);
    if (!pairs.has(key)) pairs.set(key, []);
    pairs.get(key).push(link);
  }
  const originals = new Map();
  for (const edge of scene.links) {
    const key = JSON.stringify([moduleOf(nodes.get(edge.source)?.path),moduleOf(nodes.get(edge.target)?.path)]);
    if (!pairs.has(key)) continue;
    if (!originals.has(key)) originals.set(key,[]);
    originals.get(key).push(edge);
  }
  const records = [...pairs].map(([key,links]) => {
    const count = links.reduce((total,link) => total + link.count, 0);
    return {kind:"module",title:links[0].from + " → " + links[0].to,
      meta:count + (count === 1 ? " relationship" : " relationships"),
      detail:links.map(link => link.relation.replaceAll("_"," ") + (link.count > 1 ? " ×" + link.count : "")).join(" · "),
      actions:links.map(link => ({label:link.relation + " · " + link.count,
        run:() => inspectNode(nodes.get(link.first.source))})),
      related:() => originals.get(key).map(edge => relationshipEvidence(edge,nodes))};
  });
  renderEvidenceList(detail,{label:"Module pairs",records,empty:"No cross-module links in this selection."});
  if (graph.coverage) facts(detail, [["Analyzed files", graph.coverage.extracted_inputs.length],
    ["Inventory only", graph.coverage.inventory_only?.length || 0], ["Unparsed files", graph.coverage.unparsed?.length || 0]]);
}

function showModule(rows, edges, canvas, detail) {
  const ids = new Set(rows.map(n => n.id));
  const links = edges.filter(e => ids.has(e.source) && ids.has(e.target));
  const file = rows.find(n => n.kind === "file" && n.path === activeModule);
  const byPoint = new Map(rows.map(n => [n.id,n]));
  drawScene(canvas, rows, links, "module", file?.id, id => inspectNode(byPoint.get(id)));
  byId("viewTitle").textContent = activeModule;
  byId("caption").textContent = rows.length + (rows.length === 1 ? " node · " : " nodes · ") +
    links.length + (links.length === 1 ? " internal relationship" : " internal relationships");
  byId("detailTitle").textContent = "Module details";
  facts(detail, [["Module",activeModule], ["Files",new Set(rows.map(n => n.path).filter(Boolean)).size],
    ["Indexed nodes",rows.filter(n => n.kind !== "inventory").length]]);
}

function graphView(anchor, edges, canvas, detail) {
  if (!nodes.has(anchor.id)) {
    el("p", "File inventory · no extracted node for this path.", canvas);
    facts(detail, [["Path", anchor.path], ["Working bytes", snap.files[anchor.path] || "Absent"]]);
    return;
  }
  const incoming = edges.filter(e => e.target === anchor.id);
  const outgoing = edges.filter(e => e.source === anchor.id);
  const left = [...new Set(incoming.map(e => e.source))];
  const right = [...new Set(outgoing.map(e => e.target))];
  const visible = new Set(pathResult?.ids || [anchor.id,...left.slice(0,neighborLimit),...right.slice(0,neighborLimit)]);
  const links = pathResult?.edges || edges.filter(e =>
    (e.source === anchor.id || e.target === anchor.id) && visible.has(e.source) && visible.has(e.target));
  const points = [...visible].map(id => nodes.get(id)).filter(Boolean);
  const drawn = drawScene(canvas, points, links, pathResult?.ids ? "path" : "neighborhood", anchor.id, id => inspectNode(nodes.get(id)));
  const truncated = left.length > neighborLimit || right.length > neighborLimit;
  const summary = left.length + " incoming · " + right.length + " outgoing";
  const relation = byId("filter").value;
  byId("viewTitle").textContent = anchor.label;
  byId("caption").textContent = (relation ? relation + " · " : "") + summary;
  const tools = byId("graphTools");
  if (truncated && !pathResult?.ids) {
    const neighboring = new Set([...left, ...right]);
    neighboring.delete(anchor.id);
    const row = el("div", undefined, tools);
    row.className = "neighbor-tools";
    el("p", (drawn.shown - 1) + " of " + neighboring.size + " neighbors shown", row);
    if (neighborLimit < 32) {
      const expand = button(row, "Show more neighbors", () => {
        const draft = byId("pathTarget").value;
        neighborLimit *= 2;
        render();
        byId("pathTarget").value = draft;
        (byId("moreNeighbors") || byId("pathTarget")).focus({preventScroll:true});
      });
      expand.id = "moreNeighbors";
      const plus = el("span", "+");
      plus.setAttribute("aria-hidden", "true");
      expand.prepend(plus);
    }
  }
  const selectedNode = el("div", undefined, detail);
  selectedNode.className = "inspected-node";
  entryIcon(selectedNode, anchor.kind);
  el("p", anchor.kind, selectedNode).className = "inspected-kind";
  el("h3", anchor.label, selectedNode);
  el("p", (anchor.path || anchor.id) + ":" + (anchor.line || "?"), selectedNode).className = "inspected-location";
  const sourceEdges = pathResult?.ids ? pathResult.edges : edges.filter(e => e.source === anchor.id || e.target === anchor.id);
  renderEvidenceList(detail,{label:"Source relationships",
    records:sourceEdges.map(edge => relationshipEvidence(edge,nodes)),
    empty:"No source relationships match this selection."});
  renderPathForm(tools, anchor, edges);
}

function renderPathForm(tools, anchor, edges) {
  const form = el("form", undefined, tools);
  form.className = "path-form";
  form.setAttribute("aria-labelledby", "pathTitle");
  const heading = el("h3", "Directed path", form);
  heading.id = "pathTitle";
  const origin = el("div", undefined, form);
  origin.className = "path-origin";
  el("span", "Origin", origin);
  el("strong", anchor.label, origin);
  const identifier = el("code", "Node ID · " + anchor.id, origin);
  identifier.id = "pathOriginId";

  const row = el("div", undefined, form);
  row.className = "path-destination";
  const label = el("label", "Destination", row);
  label.htmlFor = "pathTarget";
  const input = el("input", undefined, row);
  input.id = "pathTarget";
  input.placeholder = "Node ID or exact label";
  input.autocomplete = "off";
  input.spellcheck = false;
  input.setAttribute("autocapitalize", "none");
  input.setAttribute("aria-required", "true");
  input.setAttribute("aria-describedby", "pathFeedback");
  input.value = pathResult?.term || "";
  if (pathResult?.invalid) input.setAttribute("aria-invalid", "true");
  const submit = el("button", "Find path", row);
  submit.type = "submit";
  submit.id = "findPath";

  const feedback = byId("pathFeedback");
  feedback.textContent = pathResult?.message || "";
  input.addEventListener("input", () => {
    if (pathResult?.invalid) {
      pathResult = null;
      feedback.textContent = "";
      input.removeAttribute("aria-invalid");
    }
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    const term = input.value.trim();
    const matches = nodes.has(term) ? [nodes.get(term)] : [...nodes.values()].filter(n => n.label === term);
    if (term && matches.length === 1) {
      pathResult = {...findPath(anchor.id, matches[0].id, edges), term};
    } else {
      const message = !term ? "Enter a destination node ID or exact label."
        : matches.length ? "Several nodes share this label. Enter the destination node ID."
        : "No matching node. Check the exact label or enter a node ID.";
      pathResult = {term, message, invalid:true};
    }
    const editing = document.activeElement === input || pathResult.invalid;
    render();
    byId(editing ? "pathTarget" : "findPath").focus({preventScroll:true});
  });
}
function findPath(start,end,edges) {
  const queue=[[start,[]]], seen=new Set([start]), bySource=new Map();
  for (const edge of edges) {
    if (!bySource.has(edge.source)) bySource.set(edge.source,[]);
    bySource.get(edge.source).push(edge);
  }
  for(let i=0;i<queue.length && i<400;i++) {
    const [id,steps]=queue[i];
    if(id===end) return {ids:[start,...steps.map(e=>e.target)],edges:steps,
      message:steps.length ? "Directed path · " + steps.length + (steps.length === 1 ? " hop to " : " hops to ") + nodes.get(end).label
        : "The origin and destination are the same node (0 hops)."};
    if(steps.length===4) continue;
    for(const e of bySource.get(id)||[]) if(!seen.has(e.target)) {
      if (queue.length >= 400) break;
      seen.add(e.target); queue.push([e.target,[...steps,e]]);
    }
  }
  return {message:"No path found within 4 hops and 400 nodes under this relation filter."};
}
function evidenceView(item, canvas, detail) {
  if(item) {
    const f=item.value;
    section(canvas,f.mechanism,f.consequence);
    facts(canvas,[["Finding",f.id],["Evidence",f.strength+" · "+f.status],["Impact / reach",f.impact+" / "+f.reach],
      ["Confidence / change risk",f.confidence+" / "+f.change_risk],["Smallest change",f.smallest_change],
      ["Challenge",f.challenge],["Verify",f.verification]]);
    renderEvidenceList(detail,{label:"Source citations",records:f.evidence.map(ev => ({
      kind:"source",meta:ev.side === "base" ? "Base source" : "Source",
      title:ev.snippet?.trim().split("\n",1)[0] || ev.path,evidence:ev,provenance:[["Finding",f.id],["Snapshot",snap.id]]
    })),empty:"No source citations recorded for this finding."});
  } else el("p","No matching finding in this scope.",canvas);
  section(canvas,"Coverage");
  for(const [owner,c] of Object.entries(report.coverage)) {
    const state = c.status === "reviewed" && !report.findings.some(f=>f.owner===owner && ["open","revised"].includes(f.status)) ? "Clear" : c.status;
    el("p",owner+" · "+state+" — "+c.reason,canvas);
  }
  for(const field of ["needs_verification","rejected"]) {
    for(const n of report[field]) section(detail,field.replace("_"," ")+" · "+n.item,n.reason);
  }
  section(detail,"Baseline and verification");
  checks(detail,[...report.baseline,...report.checks]);
  if(!report.baseline.length && !report.checks.length) el("p","No checks recorded.",detail);
}
function variantsView(item,canvas,detail) {
  const diet=report.diet;
  if(!diet) {el("p","No Diff Diet session attached.",canvas);return;}
  section(canvas,diet.contract.task,diet.contract.intended_behavior);
  for(const v of ["original","reduced"]) button(canvas,v==="original"?"Original patch":"Reduced patch",()=>{
    variant=v;render();
  },v===variant);
  el("p",variant+" snapshot · "+(variant==="original"?diet.original_snapshot:diet.selected_snapshot),canvas).className="meta";
  el("p","Changed files · "+(diet.structure[variant+"_files"]||[]).join(", "),canvas);
  el("pre",diet[variant+"_patch"] || "Empty patch",canvas);
  const structural = diet.structural_comparison;
  if (structural) {
    section(canvas,"Structural changes", "Original → reduced · "+structural.status);
    for (const action of ["removed", "added"]) {
      const changes = structural[action];
      if (!changes) continue;
      el("p",changes.node_count+" nodes and "+changes.edge_count+" relations "+action+
        (changes.truncated?" · first 40 shown":""),canvas);
      const list = el("ul",undefined,canvas);
      changes.nodes.forEach(n=>el("li",n.kind+" · "+n.label+" · "+(n.path||"external"),list));
      changes.edges.forEach(e=>el("li",e.source+" → "+e.target+" · "+e.relation+
        " · "+e.evidence.path+":"+(e.evidence.line||"?"),list));
    }
    if (structural.status !== "ready") structural.limitations.forEach(l=>el("p",l,canvas));
  }
  if(item) {
    const d=item.value;
    section(detail,d.id+" · "+d.status,d.reason);
    facts(detail,[["Purpose",d.proposal.purpose],["Proposed reduction",d.proposal.reduction],["Challenge",d.proposal.challenger],
      ["Candidate snapshot",d.snapshot || "Not materialized"]]);
    checks(detail,d.checks);
  }
  section(detail,"Original checks"); checks(detail,diet.baseline);
  for(const limit of diet.limitations || []) el("p",limit,detail);
}
function impactCaption() {
  return snap.changed.length + " changed paths · " + impacted.size + " potentially affected nodes";
}

function drawNavigation(item) {
  const nav = byId("graphNavigation");
  const back = button(nav, "", previousGraph);
  back.className = "graph-back";
  back.title = "Back";
  back.setAttribute("aria-label","Back");
  back.disabled = !trail.length;
  const path = el("ol",undefined,nav);
  path.className = "graph-crumbs";
  const crumb = (label, action, title = label) => {
    const step = el("li",undefined,path);
    const control = action ? button(step,"",() => {
      action();
      byId("viewTitle").focus({preventScroll:true});
    }) : el("span",undefined,step);
    control.className = "graph-crumb";
    control.title = title;
    if (!action) control.setAttribute("aria-current","page");
    el("span",label,control).className = "graph-crumb-name";
    return control;
  };
  const overview = crumb("Overview", graphPage !== "overview" ? () => openGraph("overview") : null);
  entryIcon(overview, "overview");
  if (activeModule) {
    // The file and its containing module share a name for a file at the repository root.
    const sameFile = graphPage === "neighborhood" && item?.kind === "file" && item.label === activeModule;
    crumb(sameFile ? "Module" : activeModule,
      graphPage !== "module" ? () => openGraph("module",activeModule) : null,
      sameFile ? "Open " + activeModule + " module" : activeModule);
  }
  if (graphPage === "neighborhood" && item) crumb(item.label);
}

function render() {
  for (const dropdown of filterDropdowns) dropdown.sync();
  const canvas=byId("canvas"), detail=byId("detail"), list=byId("items");
  [canvas,detail,list,byId("graphTools"),byId("graphNavigation"),byId("graphLegend")].forEach(node=>node.replaceChildren());
  const search=byId("search").value.toLowerCase(), module=byId("group").value, filter=byId("filter").value;
  const graphTab = view < 2;
  const edges = graphTab && filter ? graph.edges.filter(e => e.relation === filter) : graph.edges;
  let candidates = entries();
  if (graphTab && graphPage === "module") {
    // A module reached through an incoming edge can live outside a diff's changed files.
    candidates = graphScope(candidates, graph.edges).points.filter(n => moduleOf(n.path) === activeModule);
  }
  const rows=candidates.filter(n=>(!module||moduleOf(n.path)===module) && (graphTab || !filter || filter===n.kind)
    && [n.label,n.path,n.id,n.kind].some(value=>String(value).toLowerCase().includes(search)));
  let item=rows.find(r=>r.id===selected);
  if (!item && graphTab && graphPage === "neighborhood" && !search && !module) item=nodes.get(selected);
  if (!graphTab || !graph.nodes.length) item = item || rows[0];
  if (!graphTab) selected=item?.id || "";
  byId("count").textContent=rows.length+" results"+(rows.length>listLimit?" · first "+listLimit+" shown":"");
  for(const n of rows.slice(0,listLimit)) {
    const b=button(list,"",()=>{
      if (!graphTab) {selected=n.id; render(); return;}
      openPoint(n);
    },n.id===selected);
    b.className="item";
    b.dataset.kind=n.kind;
    if (graphTab) b.dataset.tone=pointTone(n);
    entryIcon(b, n.kind);
    const name = el("span", n.label, b);
    name.className = "entry-name";
    el("small",n.kind+(n.path && n.path !== n.label ? " · "+n.path : ""),b);
  }
  if (rows.length > listLimit) button(list, "Show more results", () => {listLimit += 50; render();});
  byId("viewTitle").textContent=titles[view];
  byId("caption").textContent=["", impactCaption(), report.recommendation,
    report.diet ? report.diet.decisions.length+" recorded decisions" : "No candidate comparison"][view];
  byId("detailTitle").textContent=["Relationship evidence","Consumer evidence","Source evidence","Decision record"][view];
  if(view===2) evidenceView(item,canvas,detail);
  else if(view===3) variantsView(item,canvas,detail);
  else {
    if (graph.nodes.length) drawNavigation(item);
    if (item && (graphPage === "neighborhood" || !graph.nodes.length)) graphView(item,edges,canvas,detail);
    else if (!rows.length) el("p","No matching entries. Graph status · "+graph.status,canvas);
    else if (graphPage === "module") showModule(rows,edges,canvas,detail);
    else showOverview(rows,edges,canvas,detail);
  }
  if (!byId("pathTarget")) byId("pathFeedback").textContent = "";
}
function switchView(index) {
  view=index; selected=""; pathResult=null; neighborLimit=4;
  listLimit=50; graphPage="overview"; activeModule=""; groupModules=null; trail=[];
  document.body.dataset.view=["structure","impact","evidence","variants"][view];
  byId("search").value="";
  viewTabs.select(index);
  const rows=entries();
  options(byId("group"),rows.map(r=>moduleOf(r.path)),"All modules");
  byId("filterLabel").textContent=["Relation","Relation","Owner","Decision"][view];
  if (view < 2) options(byId("filter"),graph.edges.map(e=>e.relation),"All",relation=>relation.replaceAll("_"," "));
  else options(byId("filter"),rows.map(r=>r.kind),"All");
  render();
}
const repoName = snap.root.split(/[\\/]/).filter(Boolean).pop();
byId("title").textContent=(repoName && repoName !== "repo" ? repoName : "Repository")+" review";
byId("snapshot").textContent="Snapshot "+snap.id.slice(0,16)+" · "+snap.overlay;
const captured = new Date(report.conditions.created);
const captureTime = Number.isNaN(captured.getTime()) ? report.conditions.created :
  new Intl.DateTimeFormat("en", {dateStyle:"medium", timeStyle:"short", timeZone:"UTC"}).format(captured) + " UTC";
const scopeLabel = report.scope.length === 1 && report.scope[0] === "." ? "repository" : report.scope.join(", ");
const freshness = byId("freshness");
for (const text of [captureTime, report.depth+" "+report.action, scopeLabel+" scope", "graph "+graph.status]) {
  el("span", text, freshness);
}
byId("snapshot").title="Offline snapshot. Recheck the source before editing.";
const limitsLabel = byId("limitsLabel");
const limitsDisclosure = limitsLabel.closest("details");
limitsLabel.textContent = report.limitations.length + " run limitations";
report.limitations.forEach(s=>el("li",s,byId("limits")));
limitsDisclosure.addEventListener("keydown", event => {
  if (event.key === "Escape" && limitsDisclosure.open) {
    event.preventDefault();
    limitsDisclosure.open = false;
    limitsLabel.focus();
  }
});
const filterDropdowns = ["group", "filter"].map(id => createReportDropdown(byId(id)));
const viewTabs = createReportTabs(byId("viewTabs"), byId("workspace"), titles, switchView);
for (const [title,count] of [["Graph node",graph.nodes.length],["Relationship",graph.edges.length],["Changed file",snap.changed.length]]) {
  const metric = el("div", undefined, byId("runMetrics"));
  el("dt", title + (count === 1 ? "" : "s"), metric);
  el("dd", String(count), metric);
}
byId("viewTitle").tabIndex = -1;
for (const id of ["search","group","filter"]) byId(id).addEventListener("input",()=>{
  pathResult=null; listLimit=50;
  if (view >= 2 || id !== "filter") {
    selected=""; graphPage="overview"; activeModule=""; trail=[];
  }
  render();
});
switchView(0);
