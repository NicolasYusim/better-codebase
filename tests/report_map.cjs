const assert = require("node:assert/strict");

// Inspect the rendered SVG in its own coordinates, independent of zoom and screen density.
async function geometry(page) {
  return page.locator("#canvas .rg-svg").evaluate(svg => {
    const tiles = new Map();
    for (const node of svg.querySelectorAll(".rg-node")) {
      const origin = node.transform.baseVal.consolidate().matrix;
      const shape = node.querySelector("rect.rg-core").getBBox();
      tiles.set(node.dataset.nodeId, {
        left: origin.e + shape.x, top: origin.f + shape.y,
        right: origin.e + shape.x + shape.width, bottom: origin.f + shape.y + shape.height,
      });
    }
    const issues = [];
    const entries = [...tiles];
    for (let i = 0; i < entries.length; i++) {
      const [id, a] = entries[i];
      for (const [other, b] of entries.slice(i + 1)) {
        if (a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top) {
          issues.push("overlapping tiles " + id + " and " + other);
        }
      }
    }
    function onBorder(point, rect) {
      return point.x >= rect.left - 3 && point.x <= rect.right + 3 &&
        point.y >= rect.top - 3 && point.y <= rect.bottom + 3 &&
        Math.min(Math.abs(point.x - rect.left), Math.abs(point.x - rect.right),
                 Math.abs(point.y - rect.top), Math.abs(point.y - rect.bottom)) <= 3;
    }
    for (const edge of svg.querySelectorAll(".rg-edge")) {
      const { source, target } = edge.dataset;
      const length = edge.getTotalLength();
      if (!length || !onBorder(edge.getPointAtLength(0), tiles.get(source)) ||
          !onBorder(edge.getPointAtLength(length), tiles.get(target)) || !edge.getAttribute("marker-end")) {
        issues.push("missing or disconnected directed ports " + source + " → " + target);
      }
      for (let d = 0; d < length; d += 4) {
        const point = edge.getPointAtLength(d);
        if (point.x < 0 || point.y < 0 || point.x > svg.viewBox.baseVal.width || point.y > svg.viewBox.baseVal.height) {
          issues.push("link exits the SVG " + source + " → " + target);
          break;
        }
        const obstacle = entries.find(([id, b]) => id !== source && id !== target &&
          point.x > b.left + 1 && point.x < b.right - 1 && point.y > b.top + 1 && point.y < b.bottom - 1);
        if (obstacle) {
          issues.push("link crosses unrelated tile " + obstacle[0] + " on " + source + " → " + target);
          break;
        }
      }
    }
    return { issues, mode: svg.dataset.mode, glyphs: [...svg.querySelectorAll(".rg-glyph")].map(g => g.dataset.glyph),
             tiles: tiles.size, rings: svg.querySelectorAll(".rg-halo,.rg-guides,.rg-guide").length };
  });
}

async function checkMapGeometry(page, url) {
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const width of [1440, 701, 375]) {
    await page.setViewportSize({ width, height: width === 701 ? 718 : 900 });
    await page.goto(url);
    const overview = await geometry(page);
    assert.equal(overview.mode, "overview");
    assert.equal(overview.rings, 0);
    assert.equal(overview.glyphs.length, overview.tiles);
    assert.ok(overview.glyphs.includes("document") && overview.glyphs.includes("function"));
    assert.deepEqual(overview.issues, []);

    await page.locator('#canvas [data-node-id="pricing_total"] .rg-core').click();
    const focused = await geometry(page);
    assert.equal(focused.mode, "neighborhood");
    assert.deepEqual(focused.issues, []);
    assert.match(await page.locator("#caption").innerText(), /5 incoming · 1 outgoing · 5 of 6 neighbors shown/);
    await page.locator("#present").click();
    assert.match(await page.locator("#caption:visible").innerText(), /5 of 6 neighbors shown/);
    await page.locator("#present").click();
    await page.locator("#moreNeighbors").click();
    assert.equal(await page.locator("#caption").innerText(), "5 incoming · 1 outgoing");
    assert.equal((await geometry(page)).tiles, 7);
    assert.equal(await page.locator("#neighborStatus").innerText(), "Added test_price() · 6 of 6 neighbors");
    assert.equal(await page.locator(":focus").getAttribute("data-node-id"), "tests_test_pricing_test_price");
    for (const id of ["pricing_total", "tests_test_pricing_test_price"]) {
      const visible = await page.locator('[data-node-id="' + id + '"] .rg-core').evaluate(rect => {
        const box = rect.getBoundingClientRect();
        const pane = rect.closest(".rg-viewport").getBoundingClientRect();
        return box.top >= Math.max(pane.top, 0) && box.bottom <= Math.min(pane.bottom, innerHeight)
          && box.left >= Math.max(pane.left, 0) && box.right <= Math.min(pane.right, innerWidth);
      });
      assert.ok(visible, id + " should be in view after expanding at " + width);
    }
    await page.locator("#pathTarget").fill("pricing_validated_total");
    await page.getByRole("button", { name: "Find path", exact: true }).click();
    const path = await geometry(page);
    assert.equal(path.mode, "path");
    assert.deepEqual(path.issues, []);
    assert.equal(await page.locator("#caption").innerText(), "Directed path");
    assert.equal(await page.locator("#neighborStatus").innerText(), "");

    // Measure the default emphasis without hovering a tile in the replacement graph.
    await page.mouse.move(0, 0);
    await page.locator("#canvas").evaluate(canvas => {
      const points = Array.from({length:36}, (_,i)=>({
        id:"p"+i, kind:"function", path:"file"+Math.floor(i/4)+".py", line:i, label:"function_"+i+"()"
      }));
      const edges = points.slice(1).map((p,i)=>({
        source:p.id, target:points[Math.floor(i/3)].id, relation:"calls", resolution:"possible"
      }));
      canvas.replaceChildren();
      drawReportGraph(canvas,{mode:"overview",points,edges});
    });
    const dense = await geometry(page);
    assert.equal(dense.tiles, 36);
    assert.equal(await page.locator(".rg-edge").count(), 35);
    assert.equal(await page.locator(".rg-edge[data-lit]").count(), 4);
    await page.locator('[data-node-id="p20"] .rg-core').hover();
    assert.equal(await page.locator(".rg-edge[data-lit]").count(), 1);
    await page.mouse.move(0, 0);
    assert.deepEqual(dense.issues, []);
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url);
  await page.getByRole("button", { name: "Zoom in", exact: true }).click();
  const viewport = page.locator(".rg-viewport");
  await viewport.scrollIntoViewIfNeeded();
  const area = await viewport.boundingBox();
  await viewport.evaluate(el => { el.scrollLeft = 0; el.scrollTop = 0; });
  await page.mouse.move(area.x + 140, area.y + 8);
  await page.mouse.down();
  await page.mouse.move(area.x + 85, area.y + 8, { steps: 3 });
  await page.mouse.up();
  assert.ok(await viewport.evaluate(el => el.scrollLeft >= 45), "dragging the zoomed canvas pans the map");
}

module.exports = { checkMapGeometry };

async function checkGraphDisplay(page, url, checkAccessibility) {
  await page.setViewportSize({width:1280, height:720});
  await page.emulateMedia({colorScheme:"dark", reducedMotion:"reduce"});
  await page.goto(url);
  const viewport = page.locator(".rg-viewport");
  assert.ok((await viewport.boundingBox()).y < 300, "make room for the map above the fold");
  const original = (await viewport.boundingBox()).width;
  await page.locator("#leftRail").click();
  await page.locator("#rightRail").click();
  assert.ok((await viewport.boundingBox()).width > original);
  assert.equal(await page.locator(".sidebar").isVisible(), false);
  assert.equal(await page.locator(".detail").isVisible(), false);
  await page.getByRole("button",{name:"Zoom in", exact:true}).click();
  const map = page.locator(".rg-map");
  await map.waitFor({state:"visible"});
  const area = await map.boundingBox();
  await page.mouse.click(area.x + area.width - 8, area.y + area.height/2);
  assert.ok(await viewport.evaluate(el=>el.scrollLeft>0));
  await page.getByRole("button",{name:"Reset zoom"}).click();
  await page.locator("#present").click();
  assert.equal(await page.locator("#exportReport").isVisible(), false);
  const total = page.locator('.rg-node[data-node-id="pricing_total"]');
  const position = await total.getAttribute("transform");
  await total.press("Enter");
  assert.equal(await total.getAttribute("transform"), position);
  assert.equal(await page.locator(".rg-node[data-pinned]").count(), 1);
  assert.equal(await total.getAttribute("aria-pressed"), "true");
  assert.equal(await page.locator("#pinStatus").innerText(), "Pinned · total()");
  await total.press("Space");
  assert.equal(await total.getAttribute("aria-pressed"), "false");
  assert.match(await page.locator("#pinStatus").innerText(), /Select a node/);
  await total.press("Enter");
  await page.locator("#imageExport").click();
  await page.locator("#savePNG:enabled").waitFor();
  await checkAccessibility(page);

  async function download(id, extension) {
    const [file] = await Promise.all([page.waitForEvent("download"),page.locator(id).click()]);
    assert.equal(file.suggestedFilename(),"better-codebase-graph."+extension);
    return require("node:fs").readFileSync(await file.path());
  }
  const filtered = (await download("#saveSVG","svg")).toString();
  assert.match(filtered,/Names hidden/);
  assert.doesNotMatch(filtered,/\.py|pricing_total|checkout|total\(|data-node|<script|aria-label|<title|foreignObject|Snapshot /);
  const png = await download("#savePNG","png");
  assert.equal(png.toString("hex",0,8),"89504e470d0a1a0a");
  assert.ok(png.readUInt32BE(16)>=1200);
  await page.locator("#imageCaption").fill("Verify <quantity> & zero");
  await page.locator("#includeLabels").check();
  const labeled = (await download("#saveSVG","svg")).toString();
  assert.match(labeled,/Verify &lt;quantity&gt; &amp; zero/);
  assert.match(labeled,/pricing\.py/);
  assert.doesNotMatch(labeled,/pricing_total|<script|data-source|<title|Snapshot /);
  await page.keyboard.press("Escape");
  await page.locator("#imageExport").click();
  assert.equal(await page.locator("#includeLabels").isChecked(), false);
  assert.equal(await page.locator("#imageCaption").inputValue(), "");
  await page.locator("#closeImage").click();
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("#exportReport").isVisible(), true);
  assert.equal(await total.getAttribute("aria-pressed"), null);
  await total.click();
  await page.locator("#imageExport").click();
  assert.match((await download("#saveSVG","svg")).toString(), /5 of 6 neighbors shown/);
  await page.locator("#closeImage").click();
  await page.locator("#theme").click();
  assert.equal(await page.locator("#theme").getAttribute("aria-pressed"),"false");
  // The inspector and navigator can make the diagram narrow even on desktop.
  for (const width of [505,580,701,741,1100]) {
    await page.setViewportSize({width,height:718});
    await page.goto(url);
    await page.evaluate(()=>document.fonts.ready);
    const helper = page.locator('.rg-node[data-node-id="pricing_validated_total"]');
    assert.equal((await helper.locator(".rg-label,.rg-continuation").allTextContents()).join(""), "_validated_total()");
    assert.ok(await helper.evaluate(el=>{
      const box=el.querySelector(".rg-core").getBoundingClientRect();
      return [...el.querySelectorAll("text")].every(line=>{
        const r=line.getBoundingClientRect();
        return r.left>=box.left && r.right<=box.right && r.top>=box.top && r.bottom<=box.bottom;
      });
    }), "wrapped name must fit its card");
    assert.equal(await map.isVisible(), false, "the example fits without a minimap at "+width);
    await page.getByRole("button",{name:"Zoom in", exact:true}).click();
    await map.waitFor({state:"visible"});
    assert.ok(await map.evaluate(el=>{
      const bounds=el.getBoundingClientRect();
      return bounds.top>=document.querySelector(".rg-viewport").getBoundingClientRect().bottom;
    }), "the zoomed minimap must leave the entire diagram visible at "+width);
  }
  await page.setViewportSize({width:390,height:844});
  await page.goto(url + "#node=pricing_total&theme=dark");
  const inspector = page.locator('.panel-shortcuts a[data-panel="detailTitle"]');
  await inspector.click();
  await page.locator("#detailTitle:focus").waitFor();
  assert.match(new URL(page.url()).hash, /^#view=structure&theme=dark&point=\d+&panel=detailTitle$/);
  await page.reload();
  await page.locator("#detailTitle:focus").waitFor();
  assert.equal(await page.locator("#viewTitle").textContent(), "total()");
  await page.locator('[data-node-id="checkout_charge"] .rg-core').click();
  await page.reload();
  assert.equal(await page.locator("#viewTitle").textContent(), "charge()");
  await page.getByRole("button", {name:"Overview", exact:true}).click();
  assert.ok(!new URL(page.url()).hash.includes("point="));
  await page.goto(url);
  assert.ok((await viewport.boundingBox()).y<340);
  await page.locator("#runDetails").click();
  assert.ok(await page.locator("#snapshot").isVisible());
  await page.getByRole("button",{name:"Zoom out", exact:true}).click();
  for (const zoom of [75,100,125,150,175,200]) {
    if (zoom>75) await page.getByRole("button",{name:"Zoom in", exact:true}).click();
    assert.equal(await page.getByRole("button",{name:"Reset zoom"}).textContent(),zoom+"%");
    if (zoom<=100 && !await map.isVisible()) continue;
    await map.scrollIntoViewIfNeeded();
    assert.ok(await map.evaluate(el => {
      const m = el.getBoundingClientRect(), z = document.querySelector(".rg-zoom").getBoundingClientRect();
      return (m.right <= z.left || z.right <= m.left || m.bottom <= z.top || z.bottom <= m.top) &&
        el.contains(document.elementFromPoint(m.x+m.width/2,m.bottom-5));
    }), "zoom buttons must leave the minimap usable at "+zoom+"%");
  }
  await page.evaluate(()=>document.documentElement.style.fontSize="200%");
  for (const width of [320,390,768,1280]) {
    await page.setViewportSize({width,height:844});
    for (const tab of await page.getByRole("tab").all()) {
      await tab.click();
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
  }
  await page.evaluate(()=>document.documentElement.style.fontSize="");
  await page.setViewportSize({width:1440,height:900});
}
module.exports.checkGraphDisplay = checkGraphDisplay;
