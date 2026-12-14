const assert = require("node:assert/strict");
const {execFileSync} = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");

async function saveArchive(page, directory, name, shared=false) {
  const button = page.getByRole("button",{name:"Export ZIP",exact:true});
  await button.click();
  const [download] = await Promise.all([page.waitForEvent("download"),page.locator(shared ? "#shareZip" : "#fullZip").click()]);
  assert.equal(download.suggestedFilename(),shared ? "better-codebase-summary.zip" : "better-codebase-report.zip");
  const filename = path.join(directory,name + ".zip");
  await download.saveAs(filename);
  const folder = path.join(directory,name);
  fs.mkdirSync(folder);
  const verify = [
    "import json, sys, zipfile",
    "from pathlib import Path",
    "with zipfile.ZipFile(sys.argv[1]) as archive:",
    "    assert archive.namelist() == ['report.html', 'report.json']",
    "    assert archive.testzip() is None",
    "    for entry in archive.infolist():",
    "        (Path(sys.argv[2]) / entry.filename).write_bytes(archive.read(entry))",
    "    print(json.dumps([entry.compress_type for entry in archive.infolist()]))",
  ].join("\n");
  const methods = JSON.parse(execFileSync(process.env.BETTER_CODEBASE_PYTHON || "python3",
    ["-I","-B","-c",verify,filename,folder],{encoding:"utf8"}));
  return {file:path.join(folder,"report.html"), json:JSON.parse(fs.readFileSync(path.join(folder,"report.json"),"utf8")), methods};
}

async function checkReportExport(browser,directory,url,report) {
  const context = await browser.newContext({acceptDownloads:true,reducedMotion:"no-preference"});
  try {
    const page = await context.newPage();
    const violations = [], requests = [];
    await page.exposeFunction("recordPolicyViolation", d => violations.push(d));
    await page.addInitScript(() => document.addEventListener("securitypolicyviolation",
      e => window.recordPolicyViolation(e.violatedDirective)));
    page.on("request",request => { if (/^https?:/.test(request.url())) requests.push(request.url()); });
    await page.goto(url);
    const compressed = await page.evaluate(() => {
      try { return Boolean(new CompressionStream("deflate-raw")); } catch { return false; }
    });
    await page.getByRole("tab",{name:"Evidence",exact:true}).click();
    await page.locator("#search").fill("an unexported search");
    const button = page.getByRole("button", {name:"Export ZIP",exact:true});
    await button.focus();
    await page.keyboard.press("Enter");
    assert.equal(await page.evaluate(() => document.activeElement.id),"shareZip");
    assert.match(await page.locator("#zipWarning").innerText(),/Local paths/);
    await page.keyboard.press("Escape");
    assert.equal(await page.evaluate(() => document.activeElement.id),"exportReport");
    await page.evaluate(() => {
      const createURL = URL.createObjectURL;
      URL.createObjectURL = () => {
        URL.createObjectURL = createURL;
        throw new Error("Test download unavailable");
      };
    });
    await button.click();
    await page.locator("#fullZip").click();
    await page.waitForFunction(() => document.getElementById("exportReport").dataset.state === "error");
    assert.equal(await button.getAttribute("aria-busy"), null);
    assert.match(await page.locator("#exportStatus").innerText(), /Could not export/);
    const historyCounts = await page.evaluate(()=>{
      const data = JSON.parse(document.getElementById("data").textContent);
      const probe = {id:"case",case_sha256:"a",status:"passed"};
      data.diet.baseline = [probe];
      data.diet.decisions = [];
      data.diet.rechecks = [{after_attempt:0,checks:[
        {...probe,case_sha256:"b"}, {...probe,replay_of:"a"},
        {...probe,case_sha256:"c",status:"failed"}, {...probe,case_sha256:"c",replay_of:"c"},
        {...probe,case_sha256:"d",status:"timeout"}
      ]}];
      return shareableReport(data).counts;
    });
    assert.equal(historyCounts["Baseline checks replayed"],1);
    assert.equal(historyCounts["Counterexamples replayed"],1);
    assert.equal(historyCounts["Additional verified cases"],2);
    assert.equal(historyCounts["Pending checks"],1);
    const summary = await saveArchive(page,directory,"export-summary",true);
    assert.deepEqual(summary.json, {kind:"shareable-summary",counts:{
      "Changed paths":report.snapshot.changed.length, "Indexed nodes":report.graph.nodes.length,
      "Recorded findings":report.findings.length, "Review checks":report.checks.length, "Review baseline":3,
      "Domains reviewed":2, "Domains blocked":0, "Review checks failed":0, "Review checks incomplete":0,
      "Snapshots with conflicting results":0, "Counterexamples replayed":0,
      "Baseline checks replayed":0, "Additional verified cases":0, "Pending checks":0,
      "Independent checks":3, "Diet baseline":3, "Diet checks used":12,
      "Patch attempts":3, "Accepted attempts":2, "Rejected attempts":1, "Unverified attempts":0,
      "Reviewer flags":1, "Declared gaps":0, "Reviewed replacements":1, "Late confirmations":0
    }});
    const preview = await page.locator("#zipCounts div").evaluateAll(rows =>
      Object.fromEntries(rows.map(row => [row.querySelector("dt").textContent, Number(row.querySelector("dd").textContent)])));
    assert.deepEqual(preview, summary.json.counts);
    const html = fs.readFileSync(summary.file,"utf8");
    assert.match(html,/Shared review summary/);
    assert.doesNotMatch(html,/bc-inert-marker|<script|pricing\.py|charge\(|patch_sha256/);
    const original = await saveArchive(page,directory,"export-first");
    assert.deepEqual(original.json,report);
    assert.deepEqual(original.methods,compressed ? [8,8] : [0,0]);
    assert.match(await page.getByRole("status").filter({hasText:"Download started."}).innerText(), /report\.json/);
    assert.equal(await button.getAttribute("aria-busy"), null);
    await page.emulateMedia({reducedMotion:"reduce"});
    const repeated = await saveArchive(page,directory,"export-repeat");
    assert.equal(await button.getAttribute("data-state"), "sent");
    assert.equal(await button.locator(".export-check").evaluate(el => getComputedStyle(el).strokeDashoffset), "0px");
    assert.deepEqual(fs.readFileSync(repeated.file),fs.readFileSync(original.file));
    await page.addInitScript(() => Object.defineProperty(window,"CompressionStream",{value:undefined,configurable:true}));
    await page.goto(pathToFileURL(original.file).href);
    assert.equal(await page.getByRole("tab",{name:"Structure",exact:true}).getAttribute("aria-selected"),"true");
    assert.equal(await page.locator("#search").inputValue(),"");
    assert.equal(await button.locator(".export-symbol").count(), 1);
    assert.equal(await button.getAttribute("data-state"), null);
    assert.equal(await page.locator("#canvas .rg-svg").count(),1);
    assert.equal(await page.locator("bc-inert-marker").count(),0);
    const unpacked = await saveArchive(page,directory,"export-reopened");
    assert.deepEqual(unpacked.methods,[0,0]);
    assert.deepEqual(unpacked.json,report);
    assert.deepEqual(fs.readFileSync(unpacked.file),fs.readFileSync(original.file));
    assert.deepEqual(violations,[]);
    assert.deepEqual(requests,[]);
  } finally { await context.close(); }
}

module.exports = {checkReportExport, saveArchive};
