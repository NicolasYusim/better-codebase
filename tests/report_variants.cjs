const assert = require("node:assert/strict");
const { pickFilter } = require("./report_dropdown.cjs");

async function checkVariantHistory(page, url, render, sample) {
  const viewport = page.viewportSize();
  const attempts = page.locator("#items .item");
  const chosen = page.locator("#items .item[aria-pressed=true]");
  const history = page.locator('.panel-shortcuts a[data-panel="browse"]');
  const variants = "#view=variants&theme=dark";
  for (const [width, height] of [[701, 718], [390, 844]]) {
    await page.setViewportSize({width, height});
    await page.goto(url + variants);
    await page.evaluate(() => document.fonts.ready);
    await history.click();
    await page.locator("#browse:focus").waitFor();
    const start = (await attempts.nth(1).boundingBox()).y;
    await attempts.nth(1).click();
    const verdict = await page.locator('[data-decision="rejected"]').boundingBox();
    assert.ok(verdict.y >= 0 && verdict.y + verdict.height <= height, "Verdict out of view");
    assert.ok(Math.abs((await attempts.nth(1).boundingBox()).y - start) <= 1, "History moved on click");
    await chosen.press("ArrowLeft");
    assert.match(await chosen.innerText(), /candidate-1/);
    assert.ok(Math.abs((await attempts.nth(1).boundingBox()).y - start) <= 1, "History moved on keypress");

    await attempts.nth(2).click();
    assert.match(await page.locator(".resolved-flag").innerText(), /Replacement reviewed · Flag 1/);
    assert.ok(Math.abs((await attempts.nth(1).boundingBox()).y - start) <= 1, "Replacement moved history");
    await attempts.nth(0).click();
    await page.locator("#theme").click();
    assert.equal(new URL(page.url()).hash, "#view=variants&theme=light&panel=browse");
    await page.reload();
    await page.locator("#browse:focus").waitFor();
    const title = await page.locator("#browse").boundingBox();
    assert.ok(title.y >= 0 && title.y + title.height <= height);
    assert.equal(await page.locator("body").getAttribute("data-view"), "variants");
    assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
    await attempts.nth(1).click();
    await page.locator('.panel-shortcuts a[data-panel="detailTitle"]').click();
    await page.locator("#detailTitle:focus").waitFor();
    await page.reload();
    await page.locator("#detailTitle:focus").waitFor();
    assert.match(await chosen.innerText(), /candidate-2/);
    assert.equal(await page.locator("[data-decision]").getAttribute("data-decision"), "rejected");
    await page.locator(".detail-heading .back-to-view").click();
    await page.locator("#viewTitle:focus").waitFor();

    // Browser navigation can leave the graph without using Exit presentation.
    await page.locator("#view-tab-0").click();
    await page.locator("#present").click();
    await page.goBack();
    await page.locator('body[data-view="variants"] #viewTabs').waitFor();
    assert.equal(await page.locator("#present").getAttribute("aria-pressed"), "false");
    assert.ok(await page.locator("#historyFilters").isVisible());
    assert.match(await chosen.innerText(), /candidate-2/);
  }

  await page.setViewportSize(viewport);
  const data = structuredClone(sample);
  data.diet.decisions[0].changed = ["cart/lines.py", "pricing/totals.py", "pricing/tax.py"];
  data.diet.decisions[1].changed = ["cart/lines.py"];
  data.diet.decisions[2].changed = ["stock/items.py"];
  data.diet.reduced_patch += "+    # example rule\n".repeat(120);
  await page.goto(render("history", data) + variants);
  await page.locator("#historyFilters").click();
  await attempts.nth(1).click();
  const statuses = page.locator("#detail > .check-row .check-status");
  const checks = data.diet.decisions[1].checks;
  assert.deepEqual(await statuses.allTextContents(), checks.map(c => c.status));
  const edges = await statuses.evaluateAll(labels => labels.map(el => el.getBoundingClientRect().right));
  assert.ok(Math.max(...edges) - Math.min(...edges) <= 1);
  for (const check of checks) {
    if (check.output) assert.ok((await page.locator("#detail").textContent()).includes(check.output));
  }
  const search = page.locator("#search");
  const raw = page.locator("#canvas details").first();
  const preview = page.locator(".patch-lines");
  await raw.locator("summary").click();
  await preview.evaluate(el => { el.scrollTop = 800; });
  const offset = await preview.evaluate(el => el.scrollTop);
  assert.ok(offset > 0);
  await search.fill("cart/lines.py");
  assert.equal(await attempts.count(), 2);
  assert.match(await chosen.innerText(), /candidate-2/);
  assert.equal(new URL(page.url()).hash, variants + "&attempt=2");
  await search.fill("pricing/totals.py");
  assert.equal(await attempts.count(), 1);
  assert.match(await chosen.innerText(), /candidate-1/);
  assert.equal(new URL(page.url()).hash, variants);
  await search.fill("");
  await pickFilter(page, "Module", "pricing");
  assert.equal(await attempts.count(), 1);
  assert.match(await chosen.innerText(), /candidate-1/);
  assert.equal(await raw.evaluate(el => el.open), true);
  assert.equal(await preview.evaluate(el => el.scrollTop), offset);
}

module.exports = { checkVariantHistory };
