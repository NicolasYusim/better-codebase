"use strict";

function initGraphDisplay() {
  const id = key => document.getElementById(key);
  const run = id("runDetails");
  run.onclick = () => run.setAttribute("aria-expanded",String(run.getAttribute("aria-expanded")!=="true"));
  for (const [control, width] of [["leftRail",740], ["rightRail",1099]]) {
    const button = id(control);
    const panel = id(button.getAttribute("aria-controls"));
    const narrow = matchMedia("(max-width:"+width+"px)");
    function expand(open) {
      panel.hidden = !open;
      button.setAttribute("aria-expanded", String(open));
    }
    button.onclick = () => expand(panel.hidden);
    narrow.addEventListener("change", () => expand(true));
    const tabs = id("viewTabs");
    new MutationObserver(()=>expand(true)).observe(tabs,{subtree:true,attributes:true,attributeFilter:["aria-selected"]});
  }

  const present = id("present"), full = id("fullscreen");
  let before = 0;
  function presentation(active) {
    if (active) before = scrollY;
    document.body.classList.toggle("presenting",active);
    present.setAttribute("aria-pressed",String(active));
    present.querySelector("span").textContent = active ? "Exit presentation" : "Present";
    if (!active && document.fullscreenElement) document.exitFullscreen();
    window.scrollTo(0,active ? 0 : before);
    document.querySelector(".rg-shell")?.dispatchEvent(new Event("presentationchange"));
    window.dispatchEvent(new Event("resize"));
  }
  present.onclick = () => presentation(!document.body.classList.contains("presenting"));
  // Browser Back can leave the graph for a view that has no presentation controls.
  window.addEventListener("hashchange", () => {
    if (document.body.classList.contains("presenting")) presentation(false);
  });
  if (!document.fullscreenEnabled) full.hidden = true;
  full.onclick = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch { full.hidden = true; } // Keep the in-page presentation usable.
  };
  document.addEventListener("fullscreenchange",()=>{
    full.title = document.fullscreenElement ? "Exit full screen" : "Full screen";
    full.setAttribute("aria-label",full.title);
  });
  document.addEventListener("keydown", event => {
    if (event.key==="Escape" && !document.fullscreenElement && !id("imageDialog").open &&
        document.body.classList.contains("presenting")) {
      presentation(false);
      present.focus({preventScroll:true});
    }
  });

  // Export only the drawing. Never copy a DOM subtree containing titles, data
  // attributes, source records, snapshot metadata or embedded report JSON.
  const dialog = id("imageDialog"), labels = id("includeLabels"), caption = id("imageCaption");
  const status = id("imageStatus"), png = id("savePNG"), svg = id("saveSVG");
  const preview = new Image();
  preview.alt = "Graph export preview";
  id("preview").append(preview);
  let url;
  function release() {
    if (url) URL.revokeObjectURL(url);
    url = null;
  }
  function refresh() {
    release();
    png.disabled = true;
    status.textContent = "";
    const blob = graphImage(document.querySelector(".rg-svg"),labels.checked,caption.value.trim());
    url = URL.createObjectURL(blob);
    preview.src = url;
  }
  preview.onload = () => { png.disabled = false; };
  preview.onerror = () => { status.textContent = "Preview unavailable. Save SVG to inspect the drawing locally."; };
  id("imageExport").onclick = () => {
    caption.value = "";
    labels.checked = false;
    refresh();
    dialog.showModal();
  };
  labels.onchange = refresh;
  caption.oninput = refresh;
  dialog.addEventListener("close",release);
  id("closeImage").onclick = () => dialog.close();
  function save(href, extension) {
    const link = document.createElement("a");
    link.download = "better-codebase-graph." + extension;
    link.href = href;
    link.click();
  }
  svg.onclick = () => save(url,"svg");
  png.onclick = async () => {
    const source = url;
    try {
      await preview.decode();
      if (source !== url) return;
      const canvas = document.createElement("canvas");
      const scale = Math.min(2,4096/Math.max(preview.naturalWidth,preview.naturalHeight));
      canvas.width = Math.round(preview.naturalWidth * scale);
      canvas.height = Math.round(preview.naturalHeight * scale);
      canvas.getContext("2d").drawImage(preview,0,0,canvas.width,canvas.height);
      const image = await new Promise(resolve=>canvas.toBlob(resolve));
      if (source !== url) return;
      if (!image) throw new Error();
      const link = URL.createObjectURL(image);
      save(link,"png");
      setTimeout(()=>URL.revokeObjectURL(link),30000);
    } catch {
      status.textContent = "Could not create PNG. Save the SVG instead.";
    }
  };
}

function graphImage(graph, includeLabels, caption) {
  const ns = "http://www.w3.org/2000/svg";
  function add(parent, name, attrs, text) {
    const node = document.createElementNS(ns,name);
    for (const [key,value] of Object.entries(attrs)) node.setAttribute(key,value);
    if (text !== undefined) node.textContent = text;
    parent?.append(node);
    return node;
  }
  const {width,height} = graph.viewBox.baseVal;
  const w = Math.max(760,width+64), offset = caption ? 32 : 0, h = height+172+offset;
  const result = add(null,"svg",{width:w,height:h,viewBox:"0 0 "+w+" "+h});
  const ink = getComputedStyle(graph).color;
  const ground = getComputedStyle(graph.parentNode).backgroundColor;
  const accent = getComputedStyle(document.querySelector(".brand svg")).color;
  const mode = {overview:"Overview",module:"Module",neighborhood:"Neighborhood",path:"Directed path"}[graph.dataset.mode];
  const view = document.body.dataset.view==="impact" ? "Diff impact" : "Structure";
  const nodes = [...graph.querySelectorAll(".rg-node")];
  const edges = graph.querySelectorAll(".rg-edge");
  add(result,"style",{},document.getElementById("typefaces").textContent);
  add(result,"rect",{width:w,height:h,fill:ground});
  const text = (x,y,size,color,value) => add(result,"text",{x,y,fill:color,
    "font-family":"Space Grotesk, sans-serif","font-size":size,"font-weight":600},value);
  text(78,47,23,ink,"Better Codebase");
  const neighbors = Number(graph.dataset.neighbors);
  const total = Number(graph.dataset.total);
  const count = neighbors > nodes.length - 1 ? (nodes.length-1)+" of "+neighbors+" neighbors shown" :
    (total > nodes.length ? nodes.length+" of "+total : nodes.length)+(total===1 ? " node" : " nodes");
  text(32,78,15,accent,view+"   /   "+mode+"   ·   "+count+"   ·   "+edges.length+(edges.length===1 ? " link shown" : " links shown"));
  if (caption) {
    const measure = document.createElement("canvas").getContext("2d");
    measure.font = '600 19px "Space Grotesk", sans-serif';
    const size = 19*Math.min(1,(w-72)/Math.max(1,measure.measureText(caption).width));
    text(32,109,size,ink,caption);
  }
  const pinned = nodes.findIndex(node=>node.hasAttribute("data-pinned"));
  const summary = pinned>=0 ? "Pinned "+(includeLabels ?
    [...nodes[pinned].querySelectorAll(".rg-label,.rg-continuation")].map(line=>line.textContent).join("") : "N"+(pinned+1))
    : view==="Diff impact" ? "Potential impact" : "Static dependencies";
  text(32,h-49,15,ink,summary+"   ·   Dashed calls are possible   ·   Dotted calls are unresolved");
  text(32,h-24,14,accent,"Selected view only. Verify behavior separately."+(includeLabels ? "" : "   /   Names hidden"));
  const layer = add(result,"g",{transform:"translate("+((w-width)/2)+" "+(90+offset)+")"});
  const geometry = ["x","y","width","height","rx","d","transform","viewBox","refX","refY","orient",
    "markerWidth","markerHeight","markerUnits","pathLength"];
  const paint = ["fill","stroke","stroke-width","stroke-linecap","stroke-linejoin","stroke-dasharray",
    "font-family","font-size","font-weight","letter-spacing"];
  const allowed = new Set(["defs","marker","path","rect","g","text"]);
  function copy(parent,source) {
    if (!allowed.has(source.localName) || source.classList.contains("rg-focus-ring")) return;
    const props = {};
    for (const key of geometry) if (source.hasAttribute(key)) props[key] = source.getAttribute(key);
    if (source.localName==="marker") props.id=source.id;
    if (source.hasAttribute("marker-end")) props["marker-end"]=source.getAttribute("marker-end");
    const style = getComputedStyle(source);
    for (const key of paint) props[key]=style.getPropertyValue(key);
    if (source.hasAttribute("data-fade")) props.opacity=.54;
    const node = add(parent,source.localName,props);
    if (source.localName==="text") {
      const index=nodes.indexOf(source.closest(".rg-node"));
      if (includeLabels) node.textContent=source.textContent;
      else if (source.classList.contains("rg-label")) node.textContent="N"+(index+1);
      else node.textContent=nodes[index].dataset.tone;
    }
    for (const child of source.children) copy(node,child);
  }
  const mark = add(result,"g",{transform:"translate(32 23)"});
  for (const item of document.querySelectorAll(".brand svg path")) copy(mark,item);
  for (const item of graph.children) copy(layer,item);
  return new Blob([new XMLSerializer().serializeToString(result)],{type:"image/svg+xml;charset=utf-8"});
}
