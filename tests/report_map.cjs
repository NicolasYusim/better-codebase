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
  for (const width of [1440, 375]) {
    await page.setViewportSize({ width, height: 900 });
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
    await page.locator("#pathTarget").fill("pricing_validated_total");
    await page.getByRole("button", { name: "Find path", exact: true }).click();
    const path = await geometry(page);
    assert.equal(path.mode, "path");
    assert.deepEqual(path.issues, []);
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
