const assert = require("node:assert/strict");

async function appearance(page, drilldown = false) {
  return page.evaluate(measureDetails => {
    const style = sel => getComputedStyle(document.querySelector(sel));
    // Let Chromium resolve CSS/system colors before calculating relative luminance.
    const pixel = document.createElement("canvas").getContext("2d");
    function luminance(color, ground, opacity = 1) {
      pixel.clearRect(0, 0, 1, 1);
      if (ground) {
        pixel.fillStyle = ground;
        pixel.fillRect(0, 0, 1, 1);
      }
      pixel.fillStyle = color;
      pixel.globalAlpha = opacity;
      pixel.fillRect(0, 0, 1, 1);
      pixel.globalAlpha = 1;
      const rgb = [...pixel.getImageData(0, 0, 1, 1).data].slice(0, 3).map(n => n / 255)
        .map(n => n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4);
      return rgb[0] * 0.2126 + rgb[1] * 0.7152 + rgb[2] * 0.0722;
    }
    function ratio(fg, bg, opacity = 1) {
      const a = luminance(fg, bg, opacity), b = luminance(bg);
      return (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    }
    const pageBg = style("html").backgroundColor, graphBg = style(".rg-viewport").backgroundColor;
    const nodeContrast = selector => Math.min(...Array.from(document.querySelectorAll(selector), text => {
      const tile = text.closest(".rg-node").querySelector(".rg-core");
      return ratio(getComputedStyle(text).fill, getComputedStyle(tile).fill);
    }));
    const result = {
      page: luminance(pageBg), graph: luminance(graphBg),
      heading: ratio(style("h1").color, pageBg),
      label: nodeContrast(".rg-label"),
      subtitle: nodeContrast(".rg-subtitle"),
      fieldBorder: style("#search").borderColor, rule: style(".content").borderColor,
      edge: style(".rg-edge").stroke, opacity: style(".rg-edge").strokeOpacity,
    };
    if (measureDetails) {
      const active = document.querySelector('.rg-node[data-active="true"]');
      const fill = getComputedStyle(active.querySelector(".rg-core")).fill;
      const glyph = getComputedStyle(active.querySelector(".rg-function-mark"));
      const tiles = [...document.querySelectorAll('.rg-node[data-active="false"] .rg-core')];
      const edges = [...document.querySelectorAll(".rg-edge")];
      const edge = outgoing => getComputedStyle(edges.find(e =>
        (outgoing ? e.dataset.source : e.dataset.target) === active.dataset.nodeId));
      const normal = edge(false), selected = edge(true);
      const wireOpacity = s => Number(s.opacity) * Number(s.strokeOpacity);
      const edgeContrast = s => ratio(s.stroke, graphBg, wireOpacity(s));
      const label = getComputedStyle(active.querySelector(".rg-label"));
      result.details = {
        node: active.dataset.nodeId, glyph: ratio(glyph.fill, fill, Number(glyph.fillOpacity)),
        glyphLuminance: luminance(glyph.fill, fill, Number(glyph.fillOpacity)), selectedTile: luminance(fill),
        labelLuminance: luminance(label.fill, fill, Number(label.fillOpacity)),
        selectedEdgeLuminance: luminance(selected.stroke, graphBg, wireOpacity(selected)),
        tile: Math.min(...tiles.map(tile => luminance(getComputedStyle(tile).fill, graphBg))),
        normalEdge: edgeContrast(normal), selectedEdge: edgeContrast(selected),
        sourceText: ratio(style("#detail .source-title").color, style(".detail").backgroundColor),
        sourceCode: ratio(style("#detail .source-excerpt").color, style("#detail .source-excerpt").backgroundColor),
      };
    }
    return result;
  }, drilldown);
}

async function checkAppearance(page, url, checkAccessibility, screenshot) {
  const results = {};
  for (const colorScheme of ["light", "dark"]) {
    for (const contrast of ["no-preference", "more"]) {
      await page.emulateMedia({ colorScheme, contrast, forcedColors: "none", reducedMotion: "reduce" });
      await page.goto(url);
      const result = await appearance(page);
      results[colorScheme + contrast] = result;
      for (const key of ["heading", "label", "subtitle"]) {
        assert.ok(result[key] >= 4.5, colorScheme + "/" + contrast + " " + key + " contrast: " + result[key]);
      }
      await checkAccessibility(page);
      await screenshot(page, colorScheme + (contrast === "more" ? "-increased-contrast" : "") + "-overview");
      if (colorScheme === "dark" && contrast === "no-preference") {
        await page.locator('.rg-node[data-node-id="pricing"] .rg-core').click();
        await page.locator('.rg-node[data-node-id="pricing_total"] .rg-core').click();
        await page.mouse.move(0, 0);
        await page.locator("#viewTitle").focus();
        const detail = await appearance(page, true);
        const d = detail.details;
        assert.equal(d.node, "pricing_total");
        assert.ok(detail.label >= 4.5 && detail.subtitle >= 4.5 && d.glyph >= 3,
          "unreadable selected node: " + JSON.stringify(detail));
        assert.ok(d.glyphLuminance > d.selectedTile && d.labelLuminance > d.selectedTile && d.selectedEdgeLuminance > d.selectedTile,
          "the selected dark tile must be quieter than its label, glyph and route: " + JSON.stringify(d));
        assert.ok(Number.isFinite(d.tile) && d.tile > detail.graph, "inactive tiles must lift off the dark canvas");
        assert.ok(d.normalEdge >= 3 && d.selectedEdge > d.normalEdge, "selected and normal edge contrast: " + JSON.stringify(d));
        assert.ok(d.sourceText >= 4.5 && d.sourceCode >= 4.5, "unreadable source index or excerpt");
      }
    }
    assert.notDeepEqual(results[colorScheme + "more"], results[colorScheme + "no-preference"],
      "increased contrast must change the rendered appearance");
  }
  assert.ok(results["lightno-preference"].page > results["darkno-preference"].page);
  assert.ok(results["lightno-preference"].graph > results["darkno-preference"].graph);
  for (const colorScheme of ["light", "dark"]) {
    await page.emulateMedia({ colorScheme, contrast: "no-preference", forcedColors: "active" });
    await page.goto(url);
    await page.locator(".rg-viewport").focus();
    await page.keyboard.press("Tab");
    const forced = await page.evaluate(() => {
      const focus = document.querySelector(".rg-node:focus .rg-focus-ring");
      const edge = document.querySelector(".rg-edge");
      return { active: matchMedia("(forced-colors: active)").matches, focusStroke: getComputedStyle(focus).stroke,
        focusOpacity: Number(getComputedStyle(focus).opacity), edgeStroke: getComputedStyle(edge).stroke,
        bg: getComputedStyle(document.querySelector(".rg-viewport")).backgroundColor };
    });
    assert.ok(forced.active && forced.focusOpacity > 0, JSON.stringify({ colorScheme, ...forced }));
    assert.notEqual(forced.focusStroke, forced.bg);
    assert.notEqual(forced.edgeStroke, "none");
    assert.notEqual(forced.edgeStroke, forced.bg);
    await screenshot(page, colorScheme + "-forced-colors");
  }
  await page.emulateMedia({ colorScheme: "dark", contrast: "no-preference", forcedColors: "none", reducedMotion: "no-preference" });
}

async function checkLimitations(page) {
  const summary = page.locator("#limitsLabel");
  assert.ok(await page.locator("#limits li").count() > 0);
  for (const open of [true, false]) {
    const samples = await summary.evaluate(async (toggle, opening) => {
      const details = toggle.closest("details");
      const opacity = () => Number(getComputedStyle(details, "::details-content").opacity);
      const frames = [opacity()];
      toggle.click();
      while (frames.length < 90) {
        await new Promise(requestAnimationFrame);
        frames.push(opacity());
        if (frames.at(-1) === Number(opening)) break;
      }
      return frames;
    }, open);
    assert.equal(await summary.evaluate(el => el.closest("details").open), open);
    assert.ok(samples.some(n => n > 0 && n < 1), "limitations must fade " + (open ? "in" : "out"));
    assert.equal(samples.at(-1), Number(open));
  }
  await page.emulateMedia({ reducedMotion: "reduce" });
  await summary.press("Enter");
  assert.equal(await summary.evaluate(el => el.closest("details").open), true);
  await summary.press("Escape");
  assert.deepEqual(await summary.evaluate(el => {
    const details = el.closest("details");
    return [details.open, el === document.activeElement, details.getAnimations({subtree:true}).length];
  }), [false, true, 0]);
  await page.emulateMedia({ reducedMotion: "no-preference" });
}

async function checkReportTabs(page, url, reducedMotion) {
  await page.emulateMedia({ reducedMotion });
  await page.goto(url);
  const tabs = page.getByRole("tablist").getByRole("tab");
  assert.equal(await tabs.count(), 4);
  const first = tabs.first(), last = tabs.last();
  await first.focus();
  await first.press("ArrowLeft");
  assert.equal(await last.getAttribute("aria-selected"), "true");
  assert.equal(await last.evaluate(el => document.activeElement === el), true);
  await last.press("Home");
  assert.equal(await first.getAttribute("aria-selected"), "true");
  await first.press("ArrowRight");
  assert.equal(await tabs.nth(1).getAttribute("aria-selected"), "true");

  const samples = await last.evaluate(async tab => {
    const opacity = () => Number(getComputedStyle(tab, "::after").opacity);
    await Promise.all(tab.getAnimations({ subtree: true }).map(animation => animation.finished.catch(() => {})));
    const initial = opacity();
    tab.click();
    const frames = [opacity()];
    for (let i = 0; i < 90 && frames.at(-1) < 1; i++) {
      await new Promise(requestAnimationFrame);
      frames.push(opacity());
    }
    return {initial, frames};
  });
  assert.equal(samples.initial, 0);
  assert.equal(samples.frames.at(-1), 1);
  if (reducedMotion === "reduce") assert.deepEqual(samples.frames, [1]);
  else assert.ok(samples.frames.some(value => value > 0 && value < 1), "selected view marker fades into place");
  assert.equal(await tabs.evaluateAll(nodes => nodes.filter(tab => tab.tabIndex === 0).length), 1);
  assert.equal(await last.getAttribute("aria-selected"), "true");
  assert.equal(await page.getByRole("tabpanel").getAttribute("aria-labelledby"), await last.getAttribute("id"));
  assert.equal(await page.getByRole("tabpanel").getAttribute("id"), await last.getAttribute("aria-controls"));
}

async function checkEvidenceList(page, evidence, screenshot) {
  const index = page.getByRole("region", {name:"Source citations", exact:true});
  const records = index.locator(".source-record");
  assert.equal(await records.count(), evidence.length);
  assert.equal(await records.first().evaluate(row => row.open), true);
  for (let i = 0; i < evidence.length; i++) {
    const row = records.nth(i);
    const summary = row.locator(":scope > summary");
    assert.ok((await summary.innerText()).includes(evidence[i].path));
    if (i > 0) {
      await summary.hover();
      await summary.focus();
      assert.equal(await row.evaluate(details => details.open), false);
      await summary.press("Enter");
    }
    assert.equal(await row.locator("pre").textContent(), evidence[i].snippet);
    const provenance = row.locator(".source-provenance");
    await provenance.locator("summary").press("Space");
    await provenance.getByText(evidence[i].fingerprint, {exact:true}).waitFor({state:"visible"});
    await provenance.locator("summary").press("Space");
    assert.equal(await provenance.evaluate(details => details.open), false);
  }
  const intervals = await records.evaluateAll(rows => rows.map(row => {
    const {top,bottom} = row.getBoundingClientRect();
    return [top,bottom];
  }));
  for (let i = 1; i < intervals.length; i++) assert.ok(intervals[i][0] >= intervals[i - 1][1]);
  await screenshot(page, "desktop-source-citations");
  await records.first().locator(":scope > summary").press("Enter");
  assert.equal(await records.first().evaluate(row => row.open), false);

  // Exercise overflow with more records than the small bundled fixture contains.
  await page.evaluate(() => {
    const data = Array.from({length:7}, (_,i) => ({
      kind:"source", title:"line " + i, evidence:{path:"long.py",line:i+1,snippet:"value = " + i}
    }));
    renderEvidenceList(document.querySelector("#detail"), {label:"Long citation list",records:data});
  });
  const longList = page.getByRole("region", {name:"Long citation list"});
  const more = longList.locator(".source-more");
  assert.equal(await longList.locator(".source-record").count(), 5);
  await more.locator(":scope > summary").press("Enter");
  const last = more.locator(".source-record").filter({hasText:"long.py:7"});
  await last.locator("summary").press("Enter");
  assert.equal(await last.locator("pre").innerText(), "value = 6");
  await more.locator(":scope > summary").press("Space");
  assert.equal(await last.isVisible(), false);
  await longList.evaluate(section => section.remove());
}

module.exports = { checkAppearance, checkLimitations, checkReportTabs, checkEvidenceList };
