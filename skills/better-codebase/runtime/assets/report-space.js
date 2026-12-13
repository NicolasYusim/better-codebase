"use strict";

// Project a bounded neighborhood onto an inclined ring. Keep navigation and
// citations in HTML, including on devices without WebGL or pointer input.
function exploreSpace(mode, seed, edges) {
  const dialog = byId("space"), sky = byId("sky"), status = byId("spaceStatus");
  const available = edges.filter(e => nodes.has(e.source) && nodes.has(e.target));
  const incoming = new Map(), outgoing = new Map();
  function add(map, key, edge) {
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(edge);
  }
  for (const edge of available) {
    add(outgoing, edge.source, edge);
    add(incoming, edge.target, edge);
  }
  function rank(e) {
    return (e.resolution === "unresolved" ? 8 : 0) +
      (e.relation === "calls" ? 0 : e.relation.startsWith("import") ? 1 : 2);
  }
  function best(list, seen, key) {
    return (list || []).filter(e => !seen.has(e[key])).sort((a,b)=>rank(a)-rank(b))[0];
  }
  const degree = id => (incoming.get(id)?.length||0) + (outgoing.get(id)?.length||0);
  let hub = available[0]?.source;
  for (const id of incoming.keys()) if (degree(id)>degree(hub)) hub=id;
  const first = mode==="orbit" ? hub : available.find(e=>e.relation==="calls")?.source;
  const initial = nodes.has(seed) ? seed : first || hub || graph.nodes[0].id;
  let focus = initial, angle = 0, index = 0, drag, frame;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const route = [], routeIds = [];
  function traceFrom(start) {
    route.length = routeIds.length = 0;
    routeIds.push(start);
    index = 0;
    const seen = new Set(routeIds);
    // Follow a single directed path. Never bridge unrelated edges or turn a
    // possible static call into an assertion about runtime execution.
    for (let i=0; i<8; i++) {
      const next = best(outgoing.get(routeIds.at(-1)),seen,"target");
      if (!next || (route.length && next.resolution === "unresolved")) break;
      route.push(next);
      routeIds.push(next.target);
      seen.add(next.target);
    }
    if (!route.length) {
      const prev = best(incoming.get(start), seen, "source");
      if (prev) { route.unshift(prev); routeIds.unshift(prev.source); }
    }
  }
  traceFrom(initial);
  const graphic = document.createElementNS("http://www.w3.org/2000/svg","svg");
  graphic.setAttribute("aria-hidden","true");
  let tiles = [], links = [], orbitIds = [], compact;
  function draw() {
    const width = sky.clientWidth, height = sky.clientHeight;
    const narrow = width < 600;
    const positions = new Map();
    tiles.forEach(({id, tile}, i) => {
      const anchor = id === focus;
      const t = angle + (i-1) * Math.PI * 2 / Math.max(tiles.length-1,1);
      const delta = i - index;
      let z = Math.cos(t), x = Math.sin(t) * width * .355;
      let y = height * (.337 * z - .08 * Math.sin(t));
      if (mode === "trace") {
        x = narrow ? 0 : delta * width * .32;
        y = delta * height * (narrow ? .31 : .18);
        z = 0;
        tile.hidden = Math.abs(delta)>1;
      }
      if (anchor) { x=0; y=0; z=1; }
      const scale = anchor ? 1 : (narrow ? .9 : .86) + .11*z;
      const left = width/2+x, top = height/2+y;
      positions.set(id,[left,top]);
      tile.style.transform = 'translate('+left+'px,'+top+'px) translate(-50%,-50%) scale('+scale+')';
      tile.style.zIndex = anchor ? 20 : Math.round(5+4*z);
    });
    for (const {line,edge} of links) {
      const [x,y] = positions.get(edge.source), [u,v] = positions.get(edge.target);
      const mid = (x+u)/2;
      line.setAttribute("d", "M"+x+" "+y+" C"+mid+" "+y+" "+mid+" "+v+" "+u+" "+v);
    }
  }

  function renderSpace() {
    const trace = mode === "trace";
    sky.dataset.mode = mode;
    byId("orbitMode").setAttribute("aria-pressed",String(!trace));
    byId("traceMode").setAttribute("aria-pressed",String(trace));
    focus = trace ? routeIds[index] : focus;
    const adjacent = [...(incoming.get(focus)||[]), ...(outgoing.get(focus)||[])].sort((a,b)=>rank(a)-rank(b));
    const neighbors = new Map();
    for (const edge of adjacent) {
      const id = edge.source === focus ? edge.target : edge.source;
      if (id !== focus && !neighbors.has(id)) neighbors.set(id,edge);
    }
    compact = sky.clientWidth < 600;
    const limit = compact ? 4 : 8;
    orbitIds = [focus,...Array.from(neighbors.keys()).slice(0,limit)];
    const ids = trace ? routeIds : orbitIds;
    const shown = trace ? route : orbitIds.slice(1).map(id=>neighbors.get(id));
    sky.replaceChildren(graphic);
    graphic.replaceChildren();
    links = shown.map(edge=>{
      const line = document.createElementNS(graphic.namespaceURI,"path");
      line.setAttribute("class",edge.resolution);
      graphic.append(line);
      return {line,edge};
    });
    tiles = ids.map((id,i)=>{
      const node = nodes.get(id), anchor = id === focus;
      const tile = button(sky, "", () => {
        if (anchor) return inspect();
        if (trace) index = i;
        else focus = id;
        renderSpace();
        sky.querySelector(".primary").focus({preventScroll:true});
      });
      tile.className = "space-node" + (anchor ? " primary" : "");
      const label = node.label || node.id;
      const link = trace ? route[i-1] : neighbors.get(id);
      const role = !link ? node.kind : (link.target === focus && !trace ? "← " : "→ ") + link.relation;
      el("small",role,tile);
      el("span",label,tile);
      tile.title = label;
      return {tile,id};
    });
    const point = nodes.get(focus);
    const edge = trace ? route[index-1] : adjacent[0];
    byId("spaceTitle").textContent = trace ? "Trace a dependency" : "Orbit dependencies";
    byId("spacePrev").disabled = trace ? index === 0 : orbitIds.length<2;
    byId("spaceNext").disabled = trace ? index === routeIds.length-1 : orbitIds.length<2;
    byId("spacePrev").textContent = trace ? "← Previous" : "↶ Rotate";
    byId("spaceNext").textContent = trace ? "Next →" : "Rotate ↷";
    status.textContent = trace ? "Step "+(index+1)+" of "+routeIds.length+" · One static path" :
      (orbitIds.length-1)+" of "+neighbors.size+" neighbors · Select to focus";
    const source = byId("spaceEvidence");
    source.replaceChildren();
    el("strong",point.label || point.id,source);
    if (edge) {
      const ev = edge.evidence;
      el("span",nodes.get(edge.source).label+" → "+nodes.get(edge.target).label+" · "+
         edge.relation+" · "+edge.resolution, source);
      el("code",ev.path+":"+ev.line+"  "+(ev.snippet || "").trim(),source);
    } else {
      el("code",point.path ? point.path+":"+(point.line||1) : "No indexed source",source);
    }
    draw();
    if (!reduce.matches) {
      sky.querySelector(".primary").animate([{opacity:.4,scale:".96"},{opacity:1,scale:"1"}],
        {duration:320,easing:"cubic-bezier(.2,.7,.2,1)"});
    }
  }
  function inspect() {
    dialog.close();
    inspectNode(nodes.get(focus));
  }
  function move(direction) {
    cancelAnimationFrame(frame);
    if (mode === "trace") {
      index = Math.max(0, Math.min(index+direction,routeIds.length-1));
      renderSpace();
      return;
    }
    const start = performance.now(), from = angle;
    const turn = direction * Math.PI*2 / Math.max(orbitIds.length-1,3);
    function tick(now) {
      const t = reduce.matches ? 1 : Math.min(1,(now-start)/420);
      angle = from + turn * (1-(1-t)**3);
      draw();
      if (t<1) frame=requestAnimationFrame(tick);
    }
    frame=requestAnimationFrame(tick);
  }
  byId("orbitMode").onclick = () => {mode="orbit";renderSpace();};
  byId("traceMode").onclick = () => {
    if (!routeIds.includes(focus)) {
      traceFrom(focus);
    }
    index=routeIds.indexOf(focus);
    mode="trace";
    renderSpace();
  };
  byId("spacePrev").onclick = () => move(-1);
  byId("spaceNext").onclick = () => move(1);
  byId("spaceInspect").onclick = inspect;
  byId("spaceClose").onclick = () => dialog.close();
  dialog.onkeydown = e => {
    if (["ArrowLeft","ArrowRight"].includes(e.key)) {
      e.preventDefault();
      e.stopPropagation();
      move(e.key==="ArrowLeft"?-1:1);
    }
  };
  sky.onpointerdown = e => {
    if (mode!=="orbit" || e.target.closest("button")) return;
    cancelAnimationFrame(frame);
    drag={x:e.clientX,angle};
    sky.setPointerCapture(e.pointerId);
  };
  sky.onpointermove = e => {
    if (drag) { angle=drag.angle+(e.clientX-drag.x)/140; draw(); }
  };
  sky.onlostpointercapture = () => {drag=null;};
  const resize = new ResizeObserver(()=> {
    if (mode === "orbit" && compact !== (sky.clientWidth < 600)) renderSpace();
    else draw();
  });
  dialog.showModal();
  resize.observe(sky);
  renderSpace();
  dialog.onclose = () => {
    cancelAnimationFrame(frame);
    resize.disconnect();
    if (new URLSearchParams(location.hash.slice(1)).has("mode")) saveLocation(null);
    sky.replaceChildren();
  };
}
