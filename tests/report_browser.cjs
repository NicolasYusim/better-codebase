// Exercise the shipped, self-contained HTML in a new Chromium profile.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { fileURLToPath, pathToFileURL } = require("node:url");
const { chromium } = require("playwright");
const axe = require("axe-core");
const { checkAppearance, checkLimitations, checkReportTabs, checkEvidenceList } = require("./report_appearance.cjs");
const { checkReportExport, saveArchive } = require("./report_export.cjs");
const { pickFilter, checkFilterControls, checkLongFilterMenu } = require("./report_dropdown.cjs");
const { checkMapGeometry, checkGraphDisplay } = require("./report_map.cjs");
const { checkVariantHistory } = require("./report_variants.cjs");

const root = path.resolve(__dirname, "..");
const samplePath = path.resolve(process.argv[2] || path.join(root, "examples/review/report.json"));
const sample = JSON.parse(fs.readFileSync(samplePath, "utf8"));
const directory = fs.mkdtempSync(path.join(os.tmpdir(), "better-codebase-browser-"));
const canary = 'Café «path» "a&b" </script><bc-inert-marker>text</bc-inert-marker>';
const errors = [], remote = [], dialogs = [];
let browser;

function render(name, data) {
  const input = path.join(directory, name + ".json");
  const output = path.join(directory, name + ".html");
  fs.writeFileSync(input, JSON.stringify(data), "utf8");
  const program = [
    "import json,sys",
    "from pathlib import Path",
    "sys.path.insert(0,sys.argv[1])",
    "from bc_render import render_html",
    "Path(sys.argv[3]).write_text(render_html(json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))),encoding='utf-8')",
  ].join("\n");
  execFileSync(process.env.BETTER_CODEBASE_PYTHON || "python3", [
    "-B", "-c", program, path.join(root, "skills/better-codebase/runtime"), input, output,
  ]);
  return pathToFileURL(output).href;
}

async function checkImpactWarning(page) {
  const repo = path.join(directory, "impact-fixture");
  const out = path.join(directory, "impact-report");
  fs.mkdirSync(repo);
  const git = (...args) => execFileSync("git",
    ["-c", "user.name=Fixture", "-c", "user.email=fixture@invalid", "-c", "commit.gpgSign=false",
      "-c", "core.hooksPath=" + os.devNull, ...args], {cwd:repo});
  git("init", "-q");
  fs.writeFileSync(path.join(repo, "module.py"), "def entry(): pass\n");
  fs.writeFileSync(path.join(repo, "consumer.py"), "from module import entry\ndef use(): entry()\n");
  fs.writeFileSync(path.join(repo, "outer.py"), "from consumer import use\ndef run(): use()\n");
  fs.writeFileSync(path.join(repo, "deleted.py"), "retired = True\n");
  git("add", ".");
  git("commit", "-qm", "base");
  fs.unlinkSync(path.join(repo, "deleted.py"));
  fs.appendFileSync(path.join(repo, "module.py"),
    Array.from({length:48}, (_, i) => "def f" + i + "(): pass\n").join(""));
  execFileSync(process.env.BETTER_CODEBASE_PYTHON || "python3",
    ["-I","-B",path.join(root, "skills/better-codebase/runtime/bc.py"),"review","--repo",repo,
      "--graph","build","--diff","--out",out]);
  await page.goto(pathToFileURL(path.join(out,"report.html")).href);
  const verify = async () => {
    await clickView(page, "Diff impact");
    const coverage = page.getByRole("list", {name:"Diff impact coverage"});
    assert.ok(await coverage.isVisible());
    const text = await coverage.innerText();
    assert.match(text, /truncated at 3[0-9] of 50 starting nodes/);
    assert.match(text, /1 of 1 indexed changed paths and 1 other potential consumer/);
    assert.match(text, /Direct consumer paths 1/);
    await page.locator("#expandImpact").click();
    assert.match(await page.locator("#caption").innerText(), /Expanded/);
    await page.locator("#expandImpact").click();
    assert.match(text, /No current node for deleted\.py/);
  };
  await verify();
  const exported = await saveArchive(page, directory, "impact-export");
  assert.ok(exported.json.impact.truncated);
  assert.equal(exported.json.impact.traversal, "partial");
  await page.goto(pathToFileURL(exported.file).href);
  await verify();
}

async function clickView(page, name) {
  const tab = page.getByRole("tab", { name, exact: true });
  await tab.click();
  assert.equal(await tab.getAttribute("aria-selected"), "true");
  assert.equal(await page.getByRole("tabpanel").getAttribute("aria-labelledby"), await tab.getAttribute("id"));
  assert.ok((await page.locator("#viewTitle").innerText()).trim());
}

async function checkAccessibility(page) {
  await page.waitForFunction(() => !document.getAnimations().some(animation =>
    animation.playState === "running" && animation.effect?.target?.closest(".filter-menu, #viewTabs")));
  await page.evaluate(axe.source);
  const violations = await page.evaluate(async () => {
    const result = await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] });
    return result.violations.filter(v => ["serious", "critical"].includes(v.impact))
      .map(v => ({ id: v.id, targets: v.nodes.map(n => n.target) }));
  });
  assert.deepEqual(violations, []);
}

const graph = page => page.locator("#canvas .rg-svg");
const graphNode = (page, id) => graph(page).locator('[role="button"][data-node-id="' + id + '"]');
const trail = page => page.locator("#graphNavigation");
const graphMode = page => graph(page).getAttribute("data-mode");

async function takeScreenshot(page, name) {
  const folder = process.env.BETTER_CODEBASE_QA_SCREENSHOTS;
  if (folder) {
    fs.mkdirSync(folder, { recursive: true });
    await page.evaluate(async () => {
      const positions = () => Array.from(document.querySelectorAll(".rg-node"),
        node => node.getAttribute("transform")).join("|");
      if (!positions()) return;
      let previous = positions(), stableFrames = 0;
      for (let frame = 0; stableFrames < 3 && frame < 120; frame++) {
        await new Promise(requestAnimationFrame);
        const next = positions();
        stableFrames = next === previous ? stableFrames + 1 : 0;
        previous = next;
      }
    });
    await page.screenshot({ path: path.join(folder, name + ".png"), fullPage: true });
  }
}

async function checkDrillMotion(page, url, reducedMotion) {
  await page.emulateMedia({ reducedMotion });
  await page.goto(url);
  const positions = await graphNode(page, "pricing").evaluate(async node => {
    // Sample the rendered SVG in its first frame and during the next repaint cycles.
    const capture = () => Array.from(document.querySelectorAll("#canvas [data-node-id]"),
      g => g.getAttribute("transform")).join("|");
    node.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    const samples = [capture()];
    for (let i = 0; i < 12; i++) {
      await new Promise(requestAnimationFrame);
      samples.push(capture());
    }
    return [...new Set(samples)];
  });
  assert.equal(await graphMode(page), "module");
  if (reducedMotion === "reduce") assert.equal(positions.length, 1, "a reduced-motion drill must settle immediately");
  else assert.ok(positions.length > 1, "the focused graph must visibly transition between layouts");
}

async function checkScrolledNavigation(page, url) {
  await page.setViewportSize({ width: 1100, height: 570 });
  for (const input of ["pointer", "keyboard"]) {
    await page.goto(url);
    await graphNode(page, "checkout").locator(".rg-core").click();
    assert.equal(await page.locator("#viewTitle").innerText(), "checkout.py");
    const overview = trail(page).getByRole("button", { name: "Overview" });
    const start = await overview.evaluate(control => {
      const r = control.getBoundingClientRect();
      scrollBy(0, r.top + r.height / 2 - 112);
      return scrollY;
    });
    assert.ok(start > 50, "test must start with a scrolled report");
    for (const [control, mode, focus] of [["Overview", "overview", "#viewTitle"], ["Back", "module", ".graph-back"]]) {
      const button = trail(page).getByRole("button", { name: control });
      if (input === "keyboard") await button.press("Enter");
      else await button.click();
      assert.equal(await graphMode(page), mode);
      assert.ok(await page.locator(focus).evaluate(el => el === document.activeElement));
      const frames = await page.evaluate(async () => {
        const readings = [];
        for (let i = 0; i < 3; i++) {
          await new Promise(requestAnimationFrame);
          readings.push({ scroll: scrollY, max: document.scrollingElement.scrollHeight - innerHeight });
        }
        return readings;
      });
      for (const { scroll, max } of frames) {
        assert.ok(Math.abs(scroll - Math.min(start, max)) <= 1, input + " " + control + " shifted the report from " + start + " to " + scroll);
      }
    }
  }
}

async function main() {
  browser = await chromium.launch({ executablePath: process.env.BETTER_CODEBASE_CHROMIUM || undefined });
  console.log("Chromium", browser.version());
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "dark", locale: "en" });
  const page = await context.newPage();
  page.setDefaultTimeout(5000);
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  page.on("request", req => { if (/^https?:/.test(req.url())) remote.push(req.url()); });
  page.on("dialog", async d => { dialogs.push(d.message()); await d.dismiss(); });
  await context.route(/^https?:/, route => route.abort());

  let original = render("captured-run", sample);
  if (samplePath === path.join(root, "examples/review/report.json")) {
    const shipped = path.join(root, "examples/review/report.html");
    const readHtml = file => fs.readFileSync(file, "utf8").replaceAll("\r\n", "\n");
    assert.ok(readHtml(shipped) === readHtml(fileURLToPath(original)), "Regenerate the shipped example from its captured report");
    original = pathToFileURL(shipped).href;
  }
  await page.goto(original);
  assert.equal(await page.locator(".brand").innerText(), "Better Codebase");
  assert.equal(await page.locator('.brand svg[aria-hidden="true"]').count(), 1);
  assert.ok((await page.locator("#snapshot").innerText()).includes(sample.snapshot.id.slice(0, 16)));
  assert.ok((await page.locator("#freshness").innerText()).includes(sample.graph.status));
  await page.keyboard.press("Tab");
  assert.equal(await page.locator(":focus").innerText(), "Skip to results");
  await page.keyboard.press("Enter");
  await page.locator("#workspace:focus").waitFor();
  await checkLimitations(page);

  await clickView(page, "Structure");
  assert.equal(await graphMode(page), "overview");
  assert.equal(await trail(page).locator("[aria-current]").innerText(), "Overview");
  assert.ok(await trail(page).getByRole("button", { name: "Back" }).isDisabled());
  assert.ok(await graphNode(page, "pricing").isVisible());
  // This consumer is outside the changed file and remains reachable from the overview.
  assert.ok(await graphNode(page, "checkout_charge").isVisible());
  const connections = await graph(page).locator(".rg-edge").evaluateAll(paths =>
    paths.map(p => [p.dataset.source, p.dataset.target, p.dataset.relation]));
  const realEdges = new Set(sample.graph.edges.map(e => JSON.stringify([e.source, e.target, e.relation])));
  assert.ok(connections.length && connections.every(e => realEdges.has(JSON.stringify(e))));
  await checkAccessibility(page);
  await takeScreenshot(page, "desktop-overview");
  await page.getByRole("button", { name: "Group by module" }).click();
  assert.match(await page.locator("#detail").innerText(), /checkout\.py → pricing\.py/);
  assert.ok(await graphNode(page, "module:pricing.py").isVisible());
  await page.getByRole("button", { name: "Group by module" }).click();

  const zoom = page.getByRole("group", { name: "Graph zoom" });
  await zoom.getByRole("button", { name: "Zoom in" }).click();
  assert.ok(Number(await graph(page).getAttribute("data-zoom")) > 1);
  await zoom.getByRole("button", { name: "Zoom out" }).click();
  assert.equal(await graph(page).getAttribute("data-zoom"), "1");
  await zoom.getByRole("button", { name: "Zoom out" }).click();
  await zoom.getByRole("button", { name: "Reset zoom" }).click();
  assert.equal(await graph(page).getAttribute("data-zoom"), "1");

  await graphNode(page, "pricing").focus();
  await page.keyboard.press("Enter");
  assert.equal(await graphMode(page), "module");
  assert.equal(await trail(page).locator("[aria-current]").innerText(), "pricing.py");
  assert.equal(await page.locator(":focus").getAttribute("data-node-id"), "pricing");
  assert.equal(await graphNode(page, "checkout_charge").count(), 0);
  await takeScreenshot(page, "desktop-module");
  await graphNode(page, "pricing_total").focus();
  await page.keyboard.press("Space");
  assert.equal(await graphMode(page), "neighborhood");
  assert.equal(await trail(page).locator("[aria-current]").innerText(), "total()");
  assert.equal(await page.locator(":focus").getAttribute("data-node-id"), "pricing_total");
  assert.ok((await page.locator("#detail").innerText()).includes("pricing.py"));
  await checkAccessibility(page);
  await takeScreenshot(page, "desktop-neighborhood");
  await trail(page).getByRole("button", { name: "Back" }).click();
  assert.equal(await graphMode(page), "module");
  await trail(page).getByRole("button", { name: "Back" }).click();
  assert.equal(await graphMode(page), "overview");
  const search = page.getByLabel("Search this view");
  await search.fill("pricing_total");
  await page.locator("#items button").first().click();
  const controls = page.locator("#controls");
  const destination = controls.getByRole("textbox", { name: "Destination", exact: true });
  const feedback = controls.locator("#pathFeedback");
  assert.match(await controls.locator("#pathOriginId").innerText(), /pricing_total/);
  await destination.press("Enter");
  assert.equal(await destination.getAttribute("aria-invalid"), "true");
  assert.match(await feedback.innerText(), /Enter a destination/);
  await destination.fill("pricing_validated_total");
  assert.equal(await destination.getAttribute("aria-invalid"), null);
  assert.equal(await feedback.innerText(), "");
  const beforeExpansion = await graph(page).locator("[data-node-id]").count();
  await page.getByRole("button", { name: "Show more neighbors" }).click();
  assert.ok(await graph(page).locator("[data-node-id]").count() > beforeExpansion);
  assert.equal(await destination.inputValue(), "pricing_validated_total");
  await destination.press("Enter");
  assert.equal(await graphMode(page), "path");
  assert.deepEqual(await graph(page).locator(".rg-edge").evaluateAll(paths =>
    paths.map(p => [p.dataset.source, p.dataset.target])), [["pricing_total", "pricing_validated_total"]]);
  assert.match(await feedback.innerText(), /1 hop/);
  await destination.fill("charge()");
  assert.match(await feedback.innerText(), /Previous path to pricing_validated_total/);
  assert.match(await page.locator("#caption").innerText(), /Previous path/);
  assert.equal(await graphMode(page), "path");
  await destination.fill("pricing_validated_total");
  assert.match(await feedback.innerText(), /1 hop/);
  assert.equal(await page.locator("#caption").innerText(), "Directed path");
  await destination.fill("charge()");
  await destination.press("Enter");
  assert.match(await feedback.innerText(), /No path found/);
  await destination.fill("_validated_total()");
  assert.equal(await feedback.innerText(), "");
  await destination.press("Enter");
  assert.match(await feedback.innerText(), /1 hop/);
  await pickFilter(page, "Relation", "calls");
  assert.equal(await graphMode(page), "neighborhood");
  assert.deepEqual(await graph(page).locator(".rg-edge").evaluateAll(paths =>
    [...new Set(paths.map(p => p.dataset.relation))]), ["calls"]);
  assert.doesNotMatch(await page.locator("#detail").innerText(), /contains ·/);
  const otherNode = page.locator("#canvas g[role=button]").filter({ hasText: "_validated_total()" });
  await otherNode.focus();
  await page.keyboard.press("Enter");
  assert.match(await controls.locator("#pathOriginId").innerText(), /pricing_validated_total/);
  await destination.fill("pricing_total");
  await page.getByRole("button", { name: "Find path" }).click();
  assert.match(await feedback.innerText(), /No path found/);
  await trail(page).getByRole("button", { name: "Overview" }).click();
  assert.equal(await graphMode(page), "overview");
  await checkAccessibility(page);

  await clickView(page, "Diff impact");
  assert.match(await page.locator("#caption").innerText(), /1 changed path · 7 potentially affected nodes/);
  await pickFilter(page, "Module", "tests");
  assert.match(await page.locator("#items").innerText(), /tests\/test_pricing.py/);
  await checkAccessibility(page);
  await search.fill("nothing-matches-this");
  assert.match(await page.locator("#count").innerText(), /^0 results/);

  await clickView(page, "Evidence");
  const finding = sample.findings[0];
  await pickFilter(page, "Owner", finding.owner);
  await page.locator("#items button").first().click();
  assert.ok((await page.locator("#canvas").innerText()).includes(finding.verification));
  assert.ok((await page.locator("#detail pre").first().textContent()).includes(finding.evidence[0].snippet));
  await checkEvidenceList(page, finding.evidence, takeScreenshot);
  await checkAccessibility(page);

  await clickView(page, "Variants");
  assert.match(await page.locator("#canvas").innerText(), /Structural changes/);
  assert.match(await page.locator("#canvas li").allTextContents().then(items => items.join("\n")), /_validated_total/);
  const patch = page.locator(".patch-switch button[aria-pressed=true]");
  const attempt = page.locator("#items .item[aria-pressed=true]");
  const preview = page.locator(".patch-lines");
  const raw = page.locator("#canvas details").first();
  assert.match(await page.locator(".patch-bar").innerText(), /Kept from attempt 3/);
  assert.match(await page.locator(".journal-source").innerText(), /Revision 4 · Session checked at export/);
  assert.equal(await page.locator(".flag-label").count(), 1);
  assert.match(await page.locator(".reviewer-flag").innerText(), /charge\(−2\)/);
  assert.match(await page.locator(".reviewer-flag").innerText(), /Apply blocked/);
  await checkAccessibility(page);
  assert.match(await preview.locator(".patch-add").first().innerText(), /quantity < 1/);
  assert.ok(!(await page.locator("#canvas").innerText()).includes(sample.diet.selected_snapshot));
  const retained = await preview.innerText();
  await attempt.press("ArrowRight");
  assert.equal(await attempt.evaluate(b => b === document.activeElement), true);
  assert.match(await attempt.innerText(), /candidate-2/);
  assert.match(await page.locator(".attempt-title").innerText(), /Remove the guard/);
  assert.equal(await page.locator("[data-decision]").getAttribute("data-decision"), "rejected");
  assert.match(await page.locator("#detail").innerText(), /2 of 3 checks failed/);
  assert.match(await page.locator("#detail").innerText(), /patch from attempt 1 stayed in place/);
  assert.equal(await preview.innerText(), retained);
  await patch.press("ArrowLeft");
  assert.equal(await patch.evaluate(b => b === document.activeElement), true);
  assert.equal(await patch.innerText(), "Original patch");
  assert.match(await attempt.innerText(), /candidate-2/);
  await raw.locator("summary").press("Enter");
  assert.equal(await raw.locator("pre").innerText(), sample.diet.original_patch);
  await page.locator("#items .item").first().press("Enter");
  assert.equal(await attempt.evaluate(b => b === document.activeElement), true);
  assert.ok(await raw.locator("pre").isVisible());
  assert.equal(await patch.innerText(), "Original patch");
  for (const [label, key] of [["Original patch", "original_patch"], ["Changes to apply", "application_patch"],
                             ["Final patch", "reduced_patch"]]) {
    await page.getByRole("button", { name: label, exact: true }).press("Enter");
    assert.equal(await patch.evaluate(b => b === document.activeElement), true);
    assert.equal(await page.locator("#canvas pre").textContent(), sample.diet[key]);
    if (key === "application_patch") {
      assert.ok((await raw.textContent()).includes(sample.diet.approval_sha256));
      assert.match(await preview.innerText(), /-.*_validated_total/);
    }
  }
  await page.locator("#historyFilters").press("Enter");
  for (const record of sample.diet.decisions) {
    await pickFilter(page, "Decision", record.status);
    await page.locator("#items .item").filter({hasText: record.id}).click();
    await page.locator("#detail details summary").first().click();
    assert.ok((await page.locator("#detail").innerText()).includes(record.reason));
    assert.equal(await page.locator("[data-decision]").getAttribute("data-decision"), record.status);
  }
  await checkAccessibility(page);

  await search.fill("nothing-matches-this");
  assert.match(await page.locator("#detail").innerText(), /No attempts match/);
  assert.equal(await preview.innerText(), retained);
  const confirmed = structuredClone(sample);
  const last = confirmed.diet.decisions[2];
  last.status = "unverified";
  confirmed.diet.resolutions = [{ candidate:last.id, resolution:{...last.resolution, journal_revision:4} }];
  confirmed.diet.journal_revision = 5;
  delete last.resolution;
  await page.goto(render("late-review", confirmed) + "#view=variants&attempt=3");
  assert.match(await page.locator(".patch-bar").innerText(), /Kept from attempt 3/);
  assert.match(await page.locator("#detail").innerText(), /Selected after independent review at revision 5/);
  assert.match(await page.locator(".resolved-flag").innerText(), /charge\(−2\)/);
  assert.equal(await page.locator("[data-decision]").getAttribute("data-decision"), "unverified");
  const cycle = structuredClone(sample);
  const [first, second, third] = cycle.diet.decisions;
  first.status = "rejected";
  second.status = "accepted";
  second.parent_snapshot = cycle.diet.original_snapshot;
  third.parent_snapshot = second.snapshot;
  third.snapshot = cycle.diet.selected_snapshot = cycle.diet.original_snapshot;
  cycle.diet.flags = [];
  cycle.diet.check_conflicts = { [first.snapshot]: ["range"] };
  await page.goto(render("cycle", cycle) + "#view=variants&attempt=1");
  assert.match(await page.locator("#detail").innerText(), /The original patch stayed in place/);
  assert.match(await page.locator("#detail").innerText(), /range passed and failed/);
  assert.doesNotMatch(await page.locator("#detail").innerText(), /attempt 3 stayed/);

  const unchanged = structuredClone(sample);
  unchanged.diet.selected_snapshot = unchanged.diet.original_snapshot;
  unchanged.diet.reduced_patch = unchanged.diet.original_patch;
  unchanged.diet.decisions[0].status = "unverified";
  unchanged.diet.decisions[0].snapshot = unchanged.diet.selected_snapshot;
  unchanged.diet.decisions[0].checks = [];
  await page.goto(render("unchanged", unchanged));
  await clickView(page, "Variants");
  assert.match(await page.locator(".patch-bar").innerText(), /Original retained/);
  assert.doesNotMatch(await page.locator(".patch-bar").innerText(), /Kept from/);
  assert.equal(await page.locator("[data-decision]").getAttribute("data-decision"), "unverified");
  assert.match(await page.locator("#detail").innerText(), /No checks recorded/);

  const mixed = structuredClone(sample);
  mixed.diet.structure.reduced_files = ["logo.png", "app.py"];
  mixed.diet.reduced_patch = [
    "diff --git a/logo.png b/logo.png", "GIT binary patch", "literal 2", "binary payload",
    "diff --git a/app.py b/app.py", "index abc..def 100644", "--- a/app.py", "+++ b/app.py",
    "@@ -1 +1 @@", "-old", "+new", ""
  ].join("\n");
  await page.goto(render("mixed-diff", mixed));
  await clickView(page, "Variants");
  assert.equal(await preview.locator(".patch-remove").innerText(), "-old");
  assert.equal(await preview.locator(".patch-add").innerText(), "+new");
  assert.doesNotMatch(await preview.innerText(), /binary payload|abc\.\.def/);
  assert.equal(await raw.locator("pre").textContent(), mixed.diet.reduced_patch);
  await checkVariantHistory(page, original, render, sample);

  // Inert marker: verify the parser treats repository strings as text in each surface.
  const hostile = structuredClone(sample);
  const node = hostile.graph.nodes.find(n => n.id === "pricing_total");
  node.label = canary;
  hostile.findings[0].mechanism = canary;
  Object.assign(hostile.findings[0].evidence[0], {
    snippet: canary, path: canary, side: "base", revision: hostile.snapshot.base,
  });
  hostile.diet.reduced_patch = canary;
  const hostileUrl = render("repository-text", hostile);
  await checkReportExport(browser, directory, hostileUrl, hostile);
  await page.goto(hostileUrl);
  await search.fill("Café");
  assert.ok((await page.locator("#items").innerText()).includes(canary));
  assert.equal(await graphNode(page, "pricing_total").getAttribute("aria-label"), canary + " · pricing.py · changed");
  await clickView(page, "Evidence");
  assert.equal(await page.locator("#canvas h3").first().textContent(), canary);
  assert.equal(await page.locator("#detail pre").first().textContent(), canary);
  assert.ok((await page.locator("#detail").innerText()).includes("Base " + hostile.snapshot.base.slice(0, 12) + " · " + canary + ":"));
  await clickView(page, "Variants");
  assert.equal(await page.locator("#canvas pre").textContent(), canary);
  assert.equal(await preview.textContent(), canary);
  assert.equal(await page.locator("bc-inert-marker").count(), 0);
  assert.equal(await page.locator("script").count(), 2);

  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto(original);
  const mobileLimits = page.locator("#limitsLabel");
  const closedBounds = await mobileLimits.boundingBox();
  await mobileLimits.click();
  const openBounds = await mobileLimits.boundingBox();
  assert.deepEqual([openBounds.x, openBounds.y], [closedBounds.x, closedBounds.y],
    "opening limitations must keep its trigger in place on a narrow screen");
  await mobileLimits.press("Escape");
  for (const name of ["Structure", "Diff impact", "Evidence", "Variants"]) {
    await clickView(page, name);
    assert.ok(await page.locator("#items button").first().isVisible());
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), name + " overflows mobile");
    if (name === "Structure") {
      const scale = await page.locator("#canvas svg.rg-svg").evaluate(svg => svg.getScreenCTM().a);
      assert.ok(scale >= 0.95, "SVG text shrinks below its designed font sizes on mobile");
    }
    await takeScreenshot(page, "mobile-" + name);
  }
  await clickView(page, "Structure");
  await graphNode(page, "pricing").click();
  await graphNode(page, "pricing_total").click();
  assert.equal(await graphMode(page), "neighborhood");
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  const covered = await graph(page).locator(".rg-card, .rg-label").evaluateAll(elements => {
    const zoom = document.querySelector(".rg-zoom").getBoundingClientRect();
    return elements.filter(element => {
      const r = element.getBoundingClientRect();
      return r.left < zoom.right && r.right > zoom.left && r.top < zoom.bottom && r.bottom > zoom.top;
    }).map(element => element.closest("[data-node-id]").dataset.nodeId);
  });
  assert.deepEqual(covered, [], "zoom controls must leave mobile neighbor labels readable");
  await takeScreenshot(page, "mobile-neighborhood");
  await trail(page).getByRole("button", { name: "Overview" }).click();
  assert.equal(await graphMode(page), "overview");

  await checkScrolledNavigation(page, original);
  await page.setViewportSize({ width: 1440, height: 900 });
  await checkDrillMotion(page, original, "no-preference");
  await checkDrillMotion(page, original, "reduce");
  await checkReportTabs(page, original, "no-preference");
  await checkReportTabs(page, original, "reduce");
  await checkGraphDisplay(page, original, checkAccessibility);
  await page.goto(original+"#mode=orbit");
  await page.locator("#space[open]").waitFor();
  assert.match(await page.locator("#spaceEvidence").innerText(), /total/);
  for (const width of [390,1280]) {
    await page.setViewportSize({width,height:800});
    await checkAccessibility(page);
    assert.ok(await page.locator("#space").evaluate(n=>n.scrollWidth<=n.clientWidth+1));
  }
  assert.ok(await page.locator("#spacePaths select option").count()>4);
  await page.locator("#spacePaths select").selectOption("checkout_charge");
  const hub = await page.locator("#sky .primary").innerText();
  await page.reload();
  await page.locator("#space[open]").waitFor();
  assert.equal(await page.locator("#sky .primary").innerText(),hub);
  await page.locator("#spaceNext").click();
  await page.keyboard.press("Escape");
  await page.goto(original);
  await page.locator("#spaceTrace").click();
  assert.match(await page.locator("#spaceStatus").innerText(),/Step 1 of 3/);
  await page.keyboard.press("ArrowRight");
  assert.match(await page.locator("#spaceEvidence").innerText(),/checkout.py:5/);
  assert.match(page.url(), /step=2/);
  await page.reload();
  await page.locator("#space[open]").waitFor();
  assert.match(await page.locator("#spaceStatus").innerText(),/Step 2 of 3/);
  await page.locator("#spaceNext").click();
  assert.match(await page.locator("#spaceEvidence").innerText(),/_validated_total/);
  await page.locator("#spaceInspect").click();
  assert.equal(await page.locator(".rg-node[data-active=true]").first().getAttribute("data-node-id"),"pricing_validated_total");
  await page.setViewportSize({width:1440,height:900});
  await checkAppearance(page, original, checkAccessibility, takeScreenshot);
  await checkFilterControls(page, original, checkAccessibility, takeScreenshot);

  // A dense directory can be opened explicitly, including its unconnected files.
  const larger = structuredClone(sample);
  larger.graph.nodes = Array.from({ length: 60 }, (_, i) => {
    const module = i < 58 ? "core" : i === 58 ? "consumer" : "isolated";
    const label = "unit_" + i + ".py";
    return { id: "unit-" + i, kind: "file", label, path: module + "/" + label, line: 1 };
  });
  larger.graph.edges = [{ ...sample.graph.edges[0], source: "unit-58", target: "unit-0", relation: "imports" }];
  Object.assign(larger.snapshot, { diff: false, scope: ["."], selected: larger.graph.nodes.map(n => n.path) });
  await page.goto(render("directory-overview", larger));
  assert.equal(await graphMode(page), "overview");
  assert.equal(await graph(page).locator("[data-node-id]").count(), 3);
  assert.equal(await graph(page).locator(".rg-edge").count(), 1);
  const directoryEdge = graph(page).locator(".rg-edge");
  assert.equal(await directoryEdge.getAttribute("data-source"), "module:consumer");
  assert.equal(await directoryEdge.getAttribute("data-target"), "module:core");
  await graphNode(page, "module:core").click();
  assert.equal(await graphMode(page), "module");
  assert.equal(await trail(page).locator("[aria-current]").innerText(), "core");
  assert.equal(await graph(page).locator(".rg-edge").count(), 0);
  await page.getByRole("button", { name: "Show more results" }).click();
  assert.equal(await page.locator("#items .item").count(), 58);
  await search.fill("unit_55.py");
  await page.locator("#items .item").click();
  assert.ok(await graphNode(page, "unit-55").isVisible());
  assert.equal(await graph(page).locator(".rg-edge").count(), 0);
  const directories = structuredClone(larger);
  directories.graph.nodes.forEach((node, i) => { node.path = "directory-" + String(i).padStart(2,"0") + "/" + node.label; });
  directories.snapshot.selected = directories.graph.nodes.map(node => node.path);
  await checkLongFilterMenu(page, render("long-module-list", directories));

  const absent = structuredClone(sample);
  Object.assign(absent.graph, { status: "unavailable", nodes: [], edges: [] });
  Object.assign(absent.impact, { nodes: [], edges: [] });
  absent.findings = [];
  absent.diet = null;
  await page.goto(render("missing-backend", absent));
  assert.match(await page.locator("#freshness").innerText(), /graph unavailable/);
  assert.match(await page.locator("#canvas").innerText(), /File inventory/);
  assert.equal(await graph(page).count(), 0);
  assert.equal(await trail(page).getByRole("button").count(), 0);
  await clickView(page, "Evidence");
  assert.match(await page.locator("#canvas").innerText(), /No matching finding/);
  await clickView(page, "Variants");
  assert.match(await page.locator("#canvas").innerText(), /No Diff Diet session/);
  await checkMapGeometry(page, original);
  await checkImpactWarning(page);
  assert.deepEqual(errors, []);
  assert.deepEqual(remote, []);
  assert.deepEqual(dialogs, []);
  console.log("4 views, graph geometry and navigation, view navigation, filters, source disclosures, ZIP export, themes, keyboard, mobile, axe and offline safety passed.");
}

main().catch(err => { console.error(err); process.exitCode = 1; }).finally(async () => {
  try { if (browser) await browser.close(); }
  finally { fs.rmSync(directory, { recursive: true, force: true }); }
});
