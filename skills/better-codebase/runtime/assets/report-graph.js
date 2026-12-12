"use strict";

// A single graph scene is retained per canvas so a selected symbol can move between depths.
const drawReportGraph = (() => {
  const namespace = "http://www.w3.org/2000/svg";
  const scenes = new WeakMap();
  const tones = new Set(["file","symbol","changed","external"]);
  const maxPoints = 48;
  const maxEdges = 220;
  const bottomMargin = 26;
  let sequence = 0;

  function svgElement(tag, attributes, parent, text) {
    const item = document.createElementNS(namespace, tag);
    for (const [name, value] of Object.entries(attributes)) item.setAttribute(name, String(value));
    if (text !== undefined) item.textContent = text;
    parent.append(item);
    return item;
  }

  function nodeTone(p) {
    if (tones.has(p.tone)) return p.tone;
    if (p.kind === "unresolved" || p.kind === "external") return "external";
    if (p.changed) return "changed";
    if (/^(file|module|directory|inventory)$/.test(p.kind)) {
      return "file";
    }
    return "symbol";
  }

  function edgeDash({relation,resolution}) {
    if (resolution === "unresolved") return "2 5";
    if (resolution === "possible") return "12 4";
    if (/import|export/.test(relation)) return "6 3";
    if (relation === "contains") return "2 4";
    return "none";
  }

  function network(points, edges, anchor, mode) {
    const all = new Map(points.map(p => [p.id, p]));
    const adjacent = new Map([...all.keys()].map(id => [id, new Set()]));
    const byRelation = new Map();
    let records = 0;
    for (const edge of edges) {
      if (!all.has(edge.source) || !all.has(edge.target)) continue;
      const count = Math.max(1, Number(edge.count) || 1);
      const key = JSON.stringify([edge.source, edge.target, edge.relation]);
      let group = byRelation.get(key);
      if (!group) {
        group = {...edge, count:0};
        byRelation.set(key, group);
      }
      records += count;
      group.count += count;
      if (edge.target !== edge.source) {
        adjacent.get(edge.source).add(edge.target);
        adjacent.get(edge.target).add(edge.source);
      }
    }
    const degree = id => adjacent.get(id).size;
    const ranked = [...all.keys()].sort((a,b) => degree(b) - degree(a) || a.localeCompare(b));
    const hub = all.has(anchor) ? anchor : ranked[0];
    const chosen = [];
    if (mode === "path") {
      chosen.push(...[...all.keys()].slice(0, maxPoints));
    } else {
      // Walk connected components before moving to another one. Isolated nodes have no links.
      const visited = new Set();
      for (const start of [hub, ...ranked]) {
        if (start === undefined || visited.has(start) || chosen.length >= maxPoints) continue;
        const queue = [start];
        visited.add(start);
        for (let i = 0; i < queue.length && chosen.length < maxPoints; i++) {
          const id = queue[i];
          chosen.push(id);
          const neighbors = [...adjacent.get(id)].sort((a,b) => degree(b) - degree(a) || a.localeCompare(b));
          for (const next of neighbors) if (!visited.has(next)) { visited.add(next); queue.push(next); }
        }
      }
    }
    const kept = new Set(chosen);
    const links = [...byRelation.values()].filter(e => kept.has(e.source) && kept.has(e.target))
      .sort((a,b) => Number(b.source === hub || b.target === hub) - Number(a.source === hub || a.target === hub)
                       || b.count - a.count).slice(0, maxEdges);
    const pairs = new Map();
    for (const edge of links) {
      const key = JSON.stringify([edge.source, edge.target].sort());
      if (!pairs.has(key)) pairs.set(key, []);
      pairs.get(key).push(edge);
    }
    for (const group of pairs.values()) {
      group.sort((a,b) => a.source.localeCompare(b.source) || a.relation.localeCompare(b.relation));
      group.forEach((e,i) => { e.lane = i - (group.length - 1) / 2; e.slot = i; });
    }
    return {points:chosen.map(id => all.get(id)), links, hub, degree, total:all.size,
            hiddenEdges:records - links.reduce((sum,e) => sum + e.count, 0)};
  }

  function shortLabel(value, limit, measure) {
    const text = String(value);
    if (text.length < 160 && measure(text) <= limit) return text;
    const chars = Array.from(text.slice(0,160));
    let low = 0, high = chars.length;
    while (low < high) {
      const mid = Math.ceil((low+high)/2);
      if (measure(chars.slice(0,mid).join("")+"…") <= limit) low = mid;
      else high = mid-1;
    }
    return chars.slice(0,low).join("")+"…";
  }

  function kindOf(node) {
    if (node.test && node.kind === "function") return "test";
    if (["directory","module"].includes(node.kind)) return "folder";
    if (["file","inventory"].includes(node.kind)) return "document";
    if (["external","unresolved"].includes(node.kind)) return "external";
    if (node.kind === "class") return "class";
    return "function";
  }

  function addGlyph(parent,kind) {
    const g = svgElement("g",{class:"rg-glyph","data-glyph":kind,"aria-hidden":"true"},parent);
    // Draw at the native 24px icon scale. File folds, folder tabs, and the function
    // sign have distinct silhouettes even when all system colors are identical.
    const path = (d,body=false) => svgElement("path",{d,class:body ? "rg-icon-body" : "rg-icon-line"},g);
    if (kind === "test") {
      path("M8 3h8m-6 0v7L4 19q-1 2 1.5 2h13q2.5 0 1.5-2l-6-9V3M8 14h8");
    } else if (kind === "document") {
      path("M5.5 1.5h8.2L20 8v12.5a2 2 0 0 1-2 2h-12a2 2 0 0 1-2-2v-17a2 2 0 0 1 1.5-2z",true);
      svgElement("path",{class:"rg-icon-fold",d:"M13.7 1.5V6.8c0 .7.5 1.2 1.2 1.2H20z"},g);
      svgElement("path",{class:"rg-icon-ink",d:"M7.6 12.1h8.3m-8.3 3.4h6.1"},g);
    } else if (kind === "folder") {
      path("M1 7V4.5a2 2 0 0 1 2-2h6.2l2.5 2.8H20a2.5 2.5 0 0 1 2.5 2.5v10.7A2 2 0 0 1 20.5 21h-17A2.5 2.5 0 0 1 1 18.5z",true);
      svgElement("path",{class:"rg-folder-face",d:"M1.5 9c0-1 .7-1.7 1.7-1.7h17A1.8 1.8 0 0 1 22 9v9.5a2 2 0 0 1-2 2H4a2.5 2.5 0 0 1-2.5-2.5z"},g);
    } else if (kind === "external") {
      path("M13.5 4.5H6a2 2 0 0 0-2 2V18a2 2 0 0 0 2 2h11.5a2 2 0 0 0 2-2v-7M12 12 21 3m-6 0h6v6");
    } else if (kind === "class") {
      path("m12 2 8.5 4.7v10L12 22l-8.5-5.3v-10z",true);
      path("m3.8 7 8.2 4.8L20 7m-8 5v9");
    } else {
      svgElement("path",{class:"rg-function-mark",d:"M16 3.4c-1.7-1.6-4.7-1.7-6.3.1-1.1 1.2-1.5 3.1-1.8 4.9H5.3l-.4 2.1h2.6l-1.4 7.2c-.3 1.5-.8 2.4-1.7 2.4-.6 0-1-.2-1.4-.5l-1 1.8c.8.6 1.7.9 2.7.9 2.4 0 3.9-1.7 4.5-4.7l1.4-7.1H14l.4-2.1H11c.2-1.1.4-2.5 1-3.2.5-.7 1.6-1 2.8-.1z M14.7 12h2.4l1.3 2.7 2.2-2.7h2.6l-3.7 4.3 2 4.2h-2.4l-1.2-2.7-2.2 2.7h-2.6l3.7-4.3z"},g);
    }
    return g;
  }

  function measureBox(pane,hero,mode,count) {
    const compact = pane < 480;
    const width = compact ? Math.max(114,Math.min(152,(pane-42)/2)) : Math.min(212,Math.max(150,(pane-148)/3));
    const inspector=hero && (mode==="neighborhood" || mode==="module");
    if (inspector && compact) return {w:Math.min(pane-28,222),h:78,art:"wide"};
    if (inspector) return {w:Math.round(width+(count<=4 ? 50 : 27)),h:count<=4 ? 128 : 112,art:"portrait"};
    return {w:Math.round(width+(hero && !compact ? 12 : 0)),h:hero ? 67 : 52,art:"row"};
  }

  function layout(data,mode,pane,stageHeight,boxes) {
    const positions = new Map();
    const points = data.points;
    const pad = pane < 480 ? 11 : 25;
    const width = Math.max(pane,2*pad + Math.max(0,...[...boxes.values()].map(b=>b.w)));
    const maxW = Math.max(1,...[...boxes.values()].filter(b=>b.art==="row").map(b=>b.w));
    const compact = pane < 480;
    const gap = compact ? 14 : 40;
    const cols = Math.max(1,Math.min(4,Math.floor((width - 2*pad + gap)/(maxW + gap))));
    const maxH = Math.max(0,...[...boxes.values()].map(b=>b.h));
    const rowStep = Math.max(compact ? 81 : Math.min(115,stageHeight/4.65),(maxH+52)/2+24);
    const headroom = Math.max(compact ? 42 : 91,maxH/2+19);
    let extent = headroom;
    const put = (id,x,y) => {
      positions.set(id,{x,y});
      extent = Math.max(extent,y+boxes.get(id).h/2+bottomMargin);
    };
    const evenly = (col,total) => pad+(width-2*pad)*(col+.5)/total;

    if (mode === "path") {
      const across = Math.min(points.length,compact ? 1 : cols);
      points.forEach((p,i)=>{
        const row = Math.floor(i/across), column = i%across;
        put(p.id,evenly(row%2 ? across-1-column : column,across),headroom+row*rowStep);
      });
    } else if (mode === "neighborhood" && points.length > 1) {
      const outgoing = new Set(data.links.filter(e=>e.source===data.hub).map(e=>e.target));
      const before = points.slice(1).filter(p=>!outgoing.has(p.id));
      const after = points.slice(1).filter(p=>outgoing.has(p.id));
      const columns = 1+Number(Boolean(before.length))+Number(Boolean(after.length));
      if (!compact && width >= maxW*(columns-1)+boxes.get(data.hub).w+(columns-1)*26+2*pad) {
        const centre = headroom+(Math.max(before.length,after.length)-1)*rowStep/2;
        put(data.hub,evenly(before.length ? 1 : 0,columns),centre);
        for (const [column,band] of [[0,before],[columns-1,after]]) {
          band.forEach((p,i)=>put(p.id,evenly(column,columns),centre+(i-(band.length-1)/2)*rowStep));
        }
      } else {
        // The same direction reads from top to bottom on narrower surfaces.
        let row = 0;
        for (const band of [before,[points[0]],after]) {
          const across = Math.min(band.length,cols);
          band.forEach((p,i)=>put(p.id,evenly(i%across,across),headroom+(row+Math.floor(i/across))*rowStep));
          if (across) row += Math.ceil(band.length/across);
        }
      }
    } else {
      // Keep definitions in the same file column. A target outside the checkout
      // is placed with its local caller, while disconnected nodes stand alone.
      const fileFor = new Map(points.filter(p=>p.path).map(p=>[p.id,p.path]));
      for (const edge of data.links) {
        const a = fileFor.get(edge.source), b = fileFor.get(edge.target);
        if (a && !b) fileFor.set(edge.target,a);
        if (b && !a) fileFor.set(edge.source,b);
      }
      const files = new Map();
      for (const p of points) {
        const key = p.kind === "module" ? p.id : fileFor.get(p.id) || p.id;
        if (!files.has(key)) files.set(key,[]);
        files.get(key).push(p);
      }
      const priority = p => ["document","folder"].includes(kindOf(p)) ? 0 : kindOf(p)==="external" ? 2 : 1;
      const lanes = [...files.entries()].sort(([a],[b])=>a.localeCompare(b)).map(([,members])=>
        members.sort((a,b)=>priority(a)-priority(b) || (a.line||0)-(b.line||0) || a.id.localeCompare(b.id)));
      // A single owning file with numerous declarations fans into rows below its file.
      if (lanes.length === 1 && lanes[0].length>1 && cols>1) {
        const [root,...rest] = lanes[0];
        put(root.id,width/2,headroom);
        rest.forEach((p,i)=>{
          const members = Math.min(cols,rest.length);
          put(p.id,evenly(i%members,members),headroom+(1+Math.floor(i/members))*rowStep);
        });
      } else {
        const across = Math.min(cols,lanes.length);
        const nextRow = Array(across).fill(0);
        for (const lane of lanes) {
          const column = nextRow.indexOf(Math.min(...nextRow));
          lane.forEach((p,i)=>put(p.id,evenly(column,across),headroom+(nextRow[column]+i)*rowStep));
          nextRow[column] += lane.length+.24;
        }
      }
    }
    const height = Math.max(stageHeight,extent);
    // Leave an equal margin above and below short diagrams.
    const shift = Math.max(0,(stageHeight-extent)/2);
    for (const pos of positions.values()) pos.y += shift;
    return {width,height,positions};
  }

  const directions = [{x:1,y:0},{x:-1,y:0},{x:0,y:1},{x:0,y:-1}];
  const length = (p,q) => Math.abs(p.x-q.x)+Math.abs(p.y-q.y);

  function simplify(points) {
    const result=[];
    for (const p of points) {
      if (result.length && length(p,result.at(-1))<.01) continue;
      if (result.length>=2) {
        const a=result.at(-2), b=result.at(-1);
        if ((b.x===a.x && b.x===p.x && (b.y-a.y)*(p.y-b.y)>=0) ||
            (b.y===a.y && b.y===p.y && (b.x-a.x)*(p.x-b.x)>=0)) result.pop();
      }
      result.push(p);
    }
    return result;
  }

  function route(edge,shape,boxes,obstacles,pins) {
    const {positions,width,height}=shape;
    const a=positions.get(edge.source), b=positions.get(edge.target);
    const sizeA=boxes.get(edge.source), sizeB=boxes.get(edge.target);
    const lane=Math.max(-11,Math.min(11,edge.lane*5));
    const port=(p,size,d,extra,offset) => ({x:p.x+d.x*(size.w/2+extra)+(d.y ? offset : 0),
                                           y:p.y+d.y*(size.h/2+extra)+(d.x ? offset : 0)});
    const startOffset=pins?.source.offset ?? lane, endOffset=pins?.target.offset ?? lane;
    if (edge.source===edge.target) {
      const horizontal=a.x<width/2 ? directions[0] : directions[1];
      const vertical=a.y<height/2 ? directions[2] : directions[3];
      const side=port(a,sizeA,horizontal,0,startOffset), other=port(a,sizeA,vertical,2,endOffset);
      const k=13+Math.sqrt(edge.slot)*6;
      return [side,{x:side.x+k*horizontal.x,y:side.y},{x:side.x+k*horizontal.x,y:other.y+k*vertical.y},
        {x:other.x,y:other.y+k*vertical.y},other];
    }
    let best=null, bestScore=Infinity, fallback=null, fallbackScore=Infinity;
    function consider(pts,u,v) {
      const start=pts[0], end=pts.at(-1);
      // The first and last segments must meet their ports from outside.
      if (pts.length<2 || (pts[1].x-start.x)*u.x+(pts[1].y-start.y)*u.y<=0 ||
          (pts.at(-2).x-end.x)*v.x+(pts.at(-2).y-end.y)*v.y<=0) return;
      let score=pts.length*6;
      let blocked=false;
      for (let i=1;i<pts.length;i++) {
        const p=pts[i-1], q=pts[i];
        score+=length(p,q);
        if (score>=bestScore) return;
        for (const [id,box] of obstacles) {
          if ((i===1 && id===edge.source) || (i===pts.length-1 && id===edge.target)) continue;
          if (Math.max(p.x,q.x)>box.left && Math.min(p.x,q.x)<box.right &&
              Math.max(p.y,q.y)>box.top && Math.min(p.y,q.y)<box.bottom) {
            if (best || pins) return;
            blocked=true;
            score+=width+height;
          }
        }
      }
      if (!blocked) { bestScore=score; best=pts; }
      else if (score<fallbackScore) { fallbackScore=score; fallback=pts; }
    }
    for (const u of pins ? [pins.source.direction] : directions) for (const v of pins ? [pins.target.direction] : directions) {
      const start=port(a,sizeA,u,0,startOffset), end=port(b,sizeB,v,2,endOffset);
      const facing=(u.x && v.x===-u.x) || (u.y && v.y===-u.y);
      const span=(end.x-start.x)*u.x+(end.y-start.y)*u.y;
      const lead=facing && span>0 ? Math.min(12+Math.abs(lane),span*.37) : 12+Math.abs(lane);
      const inside=(p,d)=>({x:Math.max(4,Math.min(width-4,p.x+d.x*lead)),y:Math.max(4,Math.min(height-4,p.y+d.y*lead))});
      const s=inside(start,u), t=inside(end,v);
      let turns;
      if (u.x && v.x) {
        const mx = u.x===v.x ? (u.x>0 ? Math.max(s.x,t.x)+6 : Math.min(s.x,t.x)-6) : (s.x+t.x)/2+lane+(startOffset+endOffset)*.3;
        const x=Math.max(3,Math.min(width-3,mx));
        turns=[{x,y:s.y},{x,y:t.y}];
      } else if (u.y && v.y) {
        const my = u.y===v.y ? (u.y>0 ? Math.max(s.y,t.y)+6 : Math.min(s.y,t.y)-6) : (s.y+t.y)/2+lane+(startOffset+endOffset)*.3;
        const y=Math.max(3,Math.min(height-3,my));
        turns=[{x:s.x,y},{x:t.x,y}];
      } else turns=[u.x ? {x:t.x,y:s.y} : {x:s.x,y:t.y}];
      consider(simplify([start,s,...turns,t,end]),u,v);
    }
    if (best) return best;

    // A direct elbow can be blocked by a third column. Route along the gaps
    // beside the endpoint cards and cross between rows, or transpose for columns.
    for (const horizontal of [true,false]) {
      const sides=horizontal ? directions.slice(0,2) : directions.slice(2);
      const channels=new Set();
      for (const box of obstacles.values()) {
        channels.add((horizontal ? box.top : box.left)-5);
        channels.add((horizontal ? box.bottom : box.right)+5);
      }
      for (const u of sides) for (const v of sides) {
        const start=port(a,sizeA,u,0,Math.max(-15,Math.min(15,startOffset)));
        const end=port(b,sizeB,v,2,Math.max(-15,Math.min(15,endOffset)));
        const s={x:start.x+u.x*8,y:start.y+u.y*8}, t={x:end.x+v.x*6,y:end.y+v.y*6};
        for (const c of channels) {
          if (c<3 || c>(horizontal ? height : width)-3) continue;
          const turns=horizontal ? [{x:s.x,y:c},{x:t.x,y:c}] : [{x:c,y:s.y},{x:c,y:t.y}];
          consider(simplify([start,s,...turns,t,end]),u,v);
        }
      }
    }
    // Keep the relationship visible even in a layout without a free channel.
    return best || fallback;
  }

  function distributePorts(routes,shape,boxes,obstacles) {
    const sides=new Map(), pins=new Map();
    for (const [edge,line] of routes) {
      const ends={};
      pins.set(edge,ends);
      for (const [name,opposite,point] of [["source","target",line[0]],["target","source",line.at(-1)]]) {
        const id=edge[name], centre=shape.positions.get(id), box=boxes.get(id);
        const dx=point.x-centre.x,dy=point.y-centre.y;
        const horizontal=Math.abs(Math.abs(dx)-box.w/2)<Math.abs(Math.abs(dy)-box.h/2);
        const direction=horizontal ? directions[dx>0?0:1] : directions[dy>0?2:3];
        const other=shape.positions.get(edge[opposite]);
        const pin={direction,offset:horizontal?dy:dx,order:horizontal?other.y:other.x};
        ends[name]=pin;
        const key=JSON.stringify([id,direction.x,direction.y]);
        if (!sides.has(key)) sides.set(key,{span:(horizontal?box.h:box.w)-20,pins:[]});
        sides.get(key).pins.push(pin);
      }
    }
    for (const side of sides.values()) {
      if (side.pins.length<2) continue;
      side.pins.sort((a,b)=>a.order-b.order);
      const gap=Math.min(8,side.span/(side.pins.length-1));
      side.pins.forEach((p,i)=>{ p.offset=(i-(side.pins.length-1)/2)*gap; });
    }
    for (const [edge,ends] of pins) {
      const adjusted=route(edge,shape,boxes,obstacles,ends);
      if (adjusted) routes.set(edge,adjusted);
    }
  }

  function roundedPath(points) {
    let path="M"+points[0].x+" "+points[0].y;
    for (let i=1;i<points.length-1;i++) {
      const a=points[i-1], b=points[i], c=points[i+1];
      const l1=Math.hypot(a.x-b.x,a.y-b.y),l2=Math.hypot(c.x-b.x,c.y-b.y);
      if (!l1 || !l2) continue;
      const r=Math.min(7,l1/2,l2/2);
      path+=" L"+(b.x+(a.x-b.x)*r/l1)+" "+(b.y+(a.y-b.y)*r/l1)+" Q"+b.x+" "+b.y+" "+
        (b.x+(c.x-b.x)*r/l2)+" "+(b.y+(c.y-b.y)*r/l2);
    }
    const tail=points.at(-1);
    return path+" L"+tail.x+" "+tail.y;
  }

  // The native viewport remains scrollable by keyboard. The minimap adds
  // direct pointer navigation for diagrams larger than the visible area.
  function createMiniMap(shell, viewport, scene, boxes) {
    const map=svgElement("svg",{class:"rg-map","aria-hidden":"true"},shell);
    const tiles=svgElement("g",{fill:"var(--muted)"},map);
    const lens=svgElement("rect",{fill:"var(--selection)","fill-opacity":.45,
      stroke:"var(--accent)","stroke-width":1.5,"vector-effect":"non-scaling-stroke"},map);
    function position() {
      if (map.hasAttribute("hidden")) return;
      const z=scene.zoom;
      lens.setAttribute("x",viewport.scrollLeft/z);
      lens.setAttribute("y",viewport.scrollTop/z);
      lens.setAttribute("width",Math.min(scene.shape.width,viewport.clientWidth/z));
      lens.setAttribute("height",Math.min(scene.shape.height,viewport.clientHeight/z));
    }
    viewport.addEventListener("scroll",position,{passive:true});
    map.addEventListener("click",e=>{
      const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(map.getScreenCTM().inverse());
      viewport.scrollLeft=p.x*scene.zoom-viewport.clientWidth/2;
      viewport.scrollTop=p.y*scene.zoom-viewport.clientHeight/2;
    });
    return ()=>{
      const {width,height,positions}=scene.shape;
      const show=viewport.scrollHeight>viewport.clientHeight+1 || viewport.scrollWidth>viewport.clientWidth+1;
      map.toggleAttribute("hidden",!show);
      if (!show) return;
      map.setAttribute("viewBox","0 0 "+width+" "+height);
      tiles.replaceChildren();
      for (const [key,{x,y}] of positions) {
        const {w,h}=boxes.get(key);
        svgElement("rect",{x:x-w/2,y:y-h/2,width:w,height:h,rx:6},tiles);
      }
      position();
    };
  }

  function draw(canvas,{points=[],edges=[],anchor,mode="overview",onSelect,focusId,previousNeighbors}={}) {
    const previous = scenes.get(canvas);
    if (previous) { cancelAnimationFrame(previous.frame); previous.detach?.(); previous.observer?.disconnect(); previous.shell.remove(); }
    const data = network(points,edges,anchor && typeof anchor==="object" ? anchor.id : anchor,mode);
    const added = previousNeighbors ? data.points.filter(p => !previousNeighbors.has(p.id)) : [];
    if (added.length) focusId = added[0].id;
    const shell = document.createElement("div");
    shell.className = "rg-shell";
    const viewport = document.createElement("div");
    viewport.className = "rg-viewport";
    viewport.setAttribute("role","region");
    viewport.setAttribute("aria-label","Dependency graph viewport");
    viewport.tabIndex=0;
    shell.append(viewport);
    canvas.append(shell);
    const svg=svgElement("svg",{class:"rg-svg","data-mode":mode,"data-total":data.total,role:"group",
      "aria-label":mode==="path" ? "Directed source path" : "Directed source relationships"},viewport);
    const defs=svgElement("defs",{},svg), uid="rg-"+(++sequence)+"-";
    const colors={normal:"var(--graph-edge)",selected:"var(--accent)",impact:"var(--warning)",dimmed:"var(--graph-edge-dim)"};
    for (const [name,color] of Object.entries(colors)) {
      const marker=svgElement("marker",{id:uid+name,viewBox:"0 0 8 8",refX:7,refY:4,markerWidth:7,
        markerHeight:7,orient:"auto",markerUnits:"userSpaceOnUse"},defs);
      svgElement("path",{d:"M1 1L7 4L1 7",fill:"none",stroke:color,"stroke-width":1.4,
        "stroke-linejoin":"round","stroke-linecap":"round"},marker);
    }
    const clusterLayer=svgElement("g",{class:"rg-clusters"},svg);
    const edgeLayer=svgElement("g",{class:"rg-edges"},svg),tiles=svgElement("g",{class:"rg-nodes"},svg);
    const tools=document.createElement("div");
    tools.className="rg-zoom";
    tools.setAttribute("role","group");
    tools.setAttribute("aria-label","Graph zoom");
    shell.append(tools);
    const nodes=new Map(), paths=new Map(), boxes=new Map(), routes=new Map();
    const scene={shell,frame:0,observer:null,positions:new Map(),shape:null,lastSelection:null,pendingFocus:null,
                 zoom:previous?.zoom||1};
    scenes.set(canvas,scene);
    const byNode = new Map(data.points.map(point=>[point.id,point]));
    const dense = mode==="overview" && (data.points.length>12 || data.links.length>16);
    let pinned = null;
    function syncPin() {
      const presenting = document.body.classList.contains("presenting");
      if (!presenting) pinned = null;
      const status = document.getElementById("pinStatus");
      status.textContent = pinned ? "Pinned · "+byNode.get(pinned).label : "Select a node to pin its connections";
      for (const [key, tile] of nodes) {
        tile.group.toggleAttribute("data-pinned",key===pinned);
        if (presenting) tile.group.setAttribute("aria-pressed",String(key===pinned));
        else tile.group.removeAttribute("aria-pressed");
      }
      accent(null);
    }
    function accent(id) {
      id = pinned || id;
      const neighbors = new Set([id]);
      const impact = document.body.dataset.view === "impact";
      for (const [edge,path] of paths) {
        const near=id && (edge.source===id || edge.target===id);
        if (near) { neighbors.add(edge.source); neighbors.add(edge.target); }
        const changedEnd = byNode.get(edge.target).changed || byNode.get(edge.source).changed;
        const main = edge.relation==="calls" && edge.resolution!=="unresolved";
        const primary = dense ? edge.source===data.hub || edge.target===data.hub : main;
        const selected = mode==="path" || near || (!id && (mode==="neighborhood" ?
          edge.source===data.hub : primary));
        const tone = selected ? (impact && changedEnd && !id ? "impact" : "selected") : id ? "dimmed" : "normal";
        path.setAttribute("stroke",colors[tone]);
        path.setAttribute("stroke-width",selected ? 2 : 1.25);
        path.toggleAttribute("data-lit",Boolean(selected));
        path.setAttribute("marker-end","url(#"+uid+tone+")");
      }
      for (const [key, tile] of nodes) {
        tile.group.toggleAttribute("data-fade",Boolean(id && !neighbors.has(key)));
        tile.group.toggleAttribute("data-near",key===id);
      }
      for (const record of document.querySelectorAll("#detail .source-record")) {
        record.toggleAttribute("data-highlight",Boolean(id &&
          (record.dataset.source===id || record.dataset.target===id)));
      }
    }
    for (const edge of data.links) {
      const path=svgElement("path",{class:"rg-edge","data-source":edge.source,"data-target":edge.target,
        "data-relation":edge.relation,"data-count":edge.count,fill:"none","stroke-dasharray":edgeDash(edge)},edgeLayer);
      svgElement("title",{},path,edge.source+" → "+edge.target+" · "+edge.relation+" ("+edge.count+")"+(edge.resolution?" · "+edge.resolution:""));
      paths.set(edge,path);
    }
    for (const point of data.points) {
      const title=(point.path ? point.label+" · "+point.path : point.label)+(point.changed?" · changed":"");
      const group=svgElement("g",{class:"rg-node",role:"button",tabindex:0,"data-node-id":point.id,
        "data-active":String(point.id===data.hub),"data-tone":nodeTone(point),"aria-label":title},tiles);
      svgElement("title",{},group,title);
      group.toggleAttribute("data-test", Boolean(point.test));
      const core=svgElement("rect",{class:"rg-core rg-card",rx:point.test ? 22 : point.kind==="file" ? 6 : 11},group);
      const ring=svgElement("rect",{class:"rg-focus-ring",rx:14,fill:"none","pointer-events":"none"},group);
      const glyph=addGlyph(group,kindOf(point));
      const label=svgElement("text",{class:"rg-label"},group);
      const subtitle=svgElement("text",{class:"rg-subtitle"},group);
      function select(keyboard) {
        if (document.body.classList.contains("presenting")) {
          pinned = pinned===point.id ? null : point.id;
          syncPin();
          return;
        }
        scene.lastSelection=point.id;
        scene.pendingFocus=keyboard ? point.id : null;
        if (onSelect) onSelect(point.id);
      }
      group.addEventListener("click",e=>select(e.detail===0));
      group.addEventListener("keydown",e=>{
        if (e.key==="Enter"||e.key===" ") { e.preventDefault(); if (!e.repeat) select(true); }
      });
      group.addEventListener("pointerenter",()=>accent(point.id));
      group.addEventListener("pointerleave",()=>accent(pinned || document.activeElement.closest?.(".rg-node")?.dataset.nodeId));
      group.addEventListener("focus",()=>accent(point.id));
      group.addEventListener("blur",()=>accent(null));
      nodes.set(point.id,{group,core,ring,glyph,label,subtitle});
    }
    shell.addEventListener("presentationchange",syncPin);
    syncPin();
    const zoomButtons={};
    const overview = createMiniMap(shell,viewport,scene,boxes);

    function sizeSvg() {
      const {width,height}=scene.shape;
      svg.setAttribute("viewBox","0 0 "+width+" "+height);
      svg.setAttribute("data-zoom",String(scene.zoom));
      svg.style.width=svg.style.minWidth=width*scene.zoom+"px";
      svg.style.height=height*scene.zoom+"px";
      overview();
      zoomButtons["Reset zoom"].textContent=Math.round(scene.zoom*100)+"%";
      zoomButtons["Zoom in"].disabled=scene.zoom>=2;
      zoomButtons["Zoom out"].disabled=scene.zoom<=.75;
    }
    for (const [name,caption,step] of [["Zoom out","−",-.25],["Reset zoom","100%",0],["Zoom in","+",.25]]) {
      const b=document.createElement("button");
      b.type="button"; b.textContent=caption; b.title=name; b.setAttribute("aria-label",name);
      b.addEventListener("click",()=>{
        const x=(viewport.scrollLeft+viewport.clientWidth/2)/scene.zoom;
        const y=(viewport.scrollTop+viewport.clientHeight/2)/scene.zoom;
        scene.zoom=step ? Math.max(.75,Math.min(2,scene.zoom+step)) : 1;
        sizeSvg();
        viewport.scrollLeft=x*scene.zoom-viewport.clientWidth/2;
        viewport.scrollTop=y*scene.zoom-viewport.clientHeight/2;
      });
      tools.append(b);
      zoomButtons[name]=b;
    }
    let drag=null;
    viewport.addEventListener("pointerdown",e=>{
      if (e.pointerType!=="mouse" || e.button!==0 || e.target.closest(".rg-node") ||
          (viewport.scrollWidth<=viewport.clientWidth && viewport.scrollHeight<=viewport.clientHeight)) return;
      drag={id:e.pointerId,x:e.clientX,y:e.clientY,left:viewport.scrollLeft,top:viewport.scrollTop};
      viewport.setPointerCapture(e.pointerId);
      viewport.dataset.panning="true";
      e.preventDefault();
    });
    viewport.addEventListener("pointermove",e=>{
      if (!drag || drag.id!==e.pointerId) return;
      viewport.scrollLeft=drag.left+drag.x-e.clientX;
      viewport.scrollTop=drag.top+drag.y-e.clientY;
    });
    viewport.addEventListener("lostpointercapture",()=>{ drag=null; delete viewport.dataset.panning; });
    const context=document.createElement("canvas").getContext("2d");
    function prepareTiles(pane) {
      for (const p of data.points) {
        const view=nodes.get(p.id),hero=p.id===data.hub, box=measureBox(pane,hero,mode,data.points.length);
        boxes.set(p.id,box);
        view.group.dataset.art=box.art;
        for (const [rect,outset] of [[view.core,0],[view.ring,3]]) {
          rect.setAttribute("x",-box.w/2-outset); rect.setAttribute("y",-box.h/2-outset);
          rect.setAttribute("width",box.w+2*outset); rect.setAttribute("height",box.h+2*outset);
        }
        const inset=box.art==="portrait" ? 18 : box.art==="wide" ? 15 : pane<480 ? 9 : 13;
        const scale=box.art==="portrait" ? 1.5 : box.art==="wide" ? 1.4 : hero ? 1.2 : .99;
        const iconLeft=-box.w/2+inset;
        const iconTop=box.art==="portrait" ? -box.h/2+14 : -12*scale;
        view.glyph.setAttribute("transform","translate("+iconLeft+" "+iconTop+") scale("+scale+")");
        const left=box.art==="portrait" ? iconLeft : iconLeft+24*scale+(pane<480?6:9);
        const available=box.w/2-inset-left;
        let desc=p.count!==undefined ? p.count+(p.count===1 ? " node" : " nodes") : p.kind || "";
        if (mode==="overview" && hero && data.degree(p.id)>0) {
          desc=data.degree(p.id)+(data.degree(p.id)===1 ? " neighbor" : " neighbors");
          if (p.changed) desc=pane<480 ? "Changed" : "Changed · "+desc;
        } else if (p.changed) desc="Changed"+(desc?" "+desc:"");
        else if (p.test) desc=p.kind==="file"?"Test file":"Test function";
        else if (p.line && p.path && p.kind!=="file") desc=p.path.split("/").at(-1)+":"+p.line;
        else if (desc) desc=desc[0].toUpperCase()+desc.slice(1);
        const labelY=box.art==="portrait" ? box.h/2-36 : -2;
        let continuation="";
        for (const [line,value,y] of [[view.label,p.label||p.id,labelY],[view.subtitle,desc,labelY+(box.art==="row"?17:20)]]) {
          if (line===view.subtitle) line.classList.toggle("rg-continuation",Boolean(continuation));
          const style=getComputedStyle(line);
          context.font=style.fontWeight+" "+style.fontSize+" "+style.fontFamily;
          context.letterSpacing=style.letterSpacing==="normal" ? "0px" : style.letterSpacing;
          const measure=str=>context.measureText(str).width;
          const text=shortLabel(continuation||value,available,measure);
          // A narrow card may also occur inside a wide, multi-column map.
          if (line===view.label && text!==value && text.length>1) {
            const prefix=text.slice(0,-1);
            const split=Math.max(prefix.lastIndexOf("_"),prefix.lastIndexOf("."));
            line.textContent=split>0 && value.length<160 && measure(value.slice(split+1))<=available ? prefix.slice(0,split+1) : prefix;
            continuation=value.slice(line.textContent.length);
          } else if (line===view.subtitle && !continuation && p.changed && text!==value) {
            line.textContent="Changed";
          } else line.textContent=text;
          line.setAttribute("x",left); line.setAttribute("y",y);
        }
      }
    }
    function paint(positions,settled) {
      scene.positions=positions;
      for (const [id,pos] of positions) nodes.get(id).group.setAttribute("transform","translate("+pos.x+" "+pos.y+")");
      for (const [edge,path] of paths) {
        const pts=routes.get(edge);
        if (settled) { path.setAttribute("d",roundedPath(pts)); continue; }
        const a=positions.get(edge.source),b=positions.get(edge.target);
        const destA=scene.shape.positions.get(edge.source),destB=scene.shape.positions.get(edge.target);
        const warped=pts.map((p,i)=>{
          const t=i/(pts.length-1);
          return {x:p.x+(a.x-destA.x)*(1-t)+(b.x-destB.x)*t,
                  y:p.y+(a.y-destA.y)*(1-t)+(b.y-destB.y)*t};
        });
        path.setAttribute("d",roundedPath(warped));
      }
    }
    let lastWidth=0, lastHeight=0;
    function fit(first) {
      const pane=Math.max(160,viewport.clientWidth || 500);
      const stageHeight=Math.round(Math.max(360, innerHeight -
        (document.body.classList.contains("presenting") ? 245 : pane<480 ? 390 : 310)));
      if (!first && pane===lastWidth && stageHeight===lastHeight) return;
      lastHeight=stageHeight;
      lastWidth=pane;
      cancelAnimationFrame(scene.frame);

      prepareTiles(pane);
      const shape=layout(data,mode,pane,stageHeight,boxes);
      scene.shape=shape;
      clusterLayer.replaceChildren();
      if (mode==="overview" && pane>=480) {
        // Enclose only a contiguous lane of declarations belonging to one file.
        const lanes=new Map();
        for (const p of data.points) if (p.path) {
          if (!lanes.has(p.path)) lanes.set(p.path,[]);
          lanes.get(p.path).push(p.id);
        }
        for (const ids of lanes.values()) {
          const positions=ids.map(id=>shape.positions.get(id));
          if (ids.length<2 || !positions.every(p=>p.x===positions[0].x)) continue;
          const top=Math.min(...positions.map((p,i)=>p.y-boxes.get(ids[i]).h/2))-10;
          const bottom=Math.max(...positions.map((p,i)=>p.y+boxes.get(ids[i]).h/2))+10;
          const width=Math.max(...ids.map(id=>boxes.get(id).w))+20;
          svgElement("rect",{x:positions[0].x-width/2,y:top,width,height:bottom-top,rx:16,class:"rg-cluster"},clusterLayer);
        }
      }
      const obstacles=new Map([...shape.positions].map(([id,p])=>{
        const box=boxes.get(id);
        return [id,{left:p.x-box.w/2-3,right:p.x+box.w/2+3,top:p.y-box.h/2-3,bottom:p.y+box.h/2+3}];
      }));
      // Avoid adding a scrollbar and minimap for just the diagram's bottom margin.
      const height = pane<480 && data.points.length<=10 ? Math.min(480,shape.height)
        : shape.height-stageHeight<=bottomMargin ? shape.height : stageHeight;
      viewport.style.height=height+"px";
      for (const edge of data.links) routes.set(edge,route(edge,shape,boxes,obstacles));
      distributePorts(routes,shape,boxes,obstacles);
      sizeSvg();
      const hub=shape.positions.get(data.hub);
      const target=shape.positions.get(focusId || (mode==="overview" ? "" : data.hub));
      // Use settled positions even during motion. Keep the origin in frame
      // whenever it fits alongside the newly revealed neighbor at this zoom.
      function offset(axis, size, extent) {
        if (!target) return 0;
        const center = target[axis] * scene.zoom;
        if (added.length) {
          const origin = hub[axis] * scene.zoom;
          const radius = boxes.get(focusId)[size]*scene.zoom/2;
          const originRadius = boxes.get(data.hub)[size]*scene.zoom/2;
          const start = Math.min(center-radius, origin-originRadius);
          const end = Math.max(center+radius, origin+originRadius);
          if (end-start + 16 <= extent) return (start+end-extent)/2;
        }
        return center - extent / 2;
      }
      viewport.scrollLeft=offset("x","w",viewport.clientWidth);
      viewport.scrollTop=offset("y","h",viewport.clientHeight);
      const prior=first && previous?.positions.size ? previous : null;
      if (!prior || matchMedia("(prefers-reduced-motion: reduce)").matches) { paint(shape.positions,true); return; }
      const origin=prior.positions.get(prior.lastSelection)||prior.positions.get(data.hub)||
        {x:prior.shape.width/2,y:prior.shape.height/2};
      const from=new Map();
      let distance=0;
      for (const [id,end] of shape.positions) {
        const old=prior.positions.get(id)||origin;
        const start={x:old.x+(shape.width-prior.shape.width)/2,y:old.y+(shape.height-prior.shape.height)/2};
        from.set(id,start); distance=Math.max(distance,Math.hypot(end.x-start.x,end.y-start.y));
      }
      if (distance<1) { paint(shape.positions,true); return; }
      paint(from,false);
      const started=performance.now();
      function move(now) {
        if (!shell.isConnected) return;
        const elapsed=Math.min(1,Math.max(0,(now-started)/240)), t=1-(1-elapsed)**3;
        if (elapsed===1) { paint(shape.positions,true); return; }
        const frame=new Map();
        for (const [id,end] of shape.positions) {
          const start=from.get(id);
          frame.set(id,{x:start.x+(end.x-start.x)*t,y:start.y+(end.y-start.y)*t});
        }
        paint(frame,false); scene.frame=requestAnimationFrame(move);
      }
      scene.frame=requestAnimationFrame(move);
    }
    fit(true);
    document.fonts.ready.then(()=>{ if (shell.isConnected) prepareTiles(lastWidth); });
    const restore=focusId || previous?.pendingFocus;
    if (restore) (nodes.get(restore)||nodes.get(data.hub))?.group.focus({preventScroll:true});
    if (typeof ResizeObserver==="function") {
      scene.observer=new ResizeObserver(()=>{
        if (!shell.isConnected) return scene.observer.disconnect();
        // The diagram changes its own height. Reflow only after a width change.
        if (viewport.clientWidth!==lastWidth) requestAnimationFrame(()=>{ if (shell.isConnected) fit(false); });
      });
      scene.observer.observe(shell);
      function resize() {
        if (shell.isConnected) fit(false);
        else scene.detach();
      }
      scene.detach=()=>window.removeEventListener("resize",resize);
      window.addEventListener("resize",resize);
    }
    return {added,shown:data.points.length,total:data.total,hidden:data.total-data.points.length,edges:data.links.length,hiddenEdges:data.hiddenEdges};
  }
  return draw;
})();
