// Check the release build without a server or a network connection.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const http = require("node:http");
const { chromium } = require("playwright");
const axe = require("axe-core");

async function checkResponsiveLayout(page) {
  await page.evaluate(() => document.fonts.ready);
  for (const width of [320, 390, 701]) {
    await page.setViewportSize({width, height:844});
    const bounds = await page.locator("fieldset label span").evaluateAll(letters =>
      letters.map(letter => letter.getBoundingClientRect().top));
    assert.ok(Math.max(...bounds) - Math.min(...bounds) < 1, "Align patch letters at " + width);
    assert.ok(await page.locator(".flow a").evaluateAll(links =>
      links.length === 3 && links.every(a => a.getBoundingClientRect().height >= 44)));
    assert.ok(await page.locator("#patch code").first().evaluate(code =>
      parseFloat(getComputedStyle(code).fontSize) >= 12.8));
  }
  for (const width of [876, 1024, 1280]) {
    await page.setViewportSize({width, height:850});
    for (const size of ["125%", "150%", "200%"]) {
      await page.evaluate(value => document.documentElement.style.fontSize = value, size);
      assert.ok(await page.locator("article").evaluateAll(cards => cards.every(card => {
        const count = card.querySelector("small").getBoundingClientRect();
        const link = card.querySelector("a").getBoundingClientRect();
        return count.right <= link.left || count.bottom <= link.top;
      })), "Line count overlaps Inspect diff at " + width + " with text at " + size);
    }
  }
  await page.evaluate(() => document.documentElement.style.fontSize = "");
}

async function checkInteractions(page) {
  await page.setViewportSize({width:701, height:718});
  await page.locator("#extended").press("Space");
  await page.locator("#zero a").press("Enter");
  await page.locator("fieldset input:checked:focus").waitFor();
  const checksTop = () => page.locator("#suite").evaluate(el=>el.getBoundingClientRect().top + scrollY);
  const original = await checksTop();
  await page.keyboard.press("ArrowLeft");
  assert.ok(await page.locator('input[value="inline"]').isChecked());
  assert.ok(Math.abs(await checksTop() - original) < 1);
  assert.equal(await page.locator("#summary span").textContent(), "charge(−1) → ValueError");

  const summary = page.locator("summary");
  await summary.press("Enter");
  assert.equal(await page.locator("details").evaluate(el=>el.open), true);
  assert.equal(await page.evaluate(()=>document.getAnimations().length), 0, "respect reduced motion");
  for (const width of [320,390]) {
    await page.setViewportSize({width,height:844});
    assert.ok(await page.locator("pre").evaluate(el=>el.scrollWidth <= el.clientWidth));
    const violations = await page.evaluate(async () => (await axe.run(document)).violations.map(v=>v.id));
    assert.deepEqual(violations, []);
  }
  await summary.press("Space");
  await page.emulateMedia({reducedMotion:"no-preference"});
  await page.locator("fieldset input:checked").focus();
  await page.keyboard.press("ArrowRight");
  assert.equal(await page.locator("#summary span").textContent(), "charge(−1) → −2");
  const selector = page.locator("fieldset");
  await selector.evaluate(el=>Promise.all(el.getAnimations({subtree:true}).map(a=>a.finished)));
  assert.ok(await selector.evaluate(el=>{
    const segment = el.querySelector("label:has(:checked)").getBoundingClientRect();
    const style = getComputedStyle(el,"::before");
    const offset = new DOMMatrixReadOnly(style.transform).e;
    return Math.abs(el.getBoundingClientRect().left + parseFloat(style.left) + offset - segment.left)<1;
  }));
  // Reverse at a known point in the opening animation without relying on machine speed.
  const reversed = await summary.evaluate(async el=>{
    el.click();
    const panel = el.parentElement.querySelector(".repro");
    const animation = panel.getAnimations()[0];
    animation.currentTime = animation.effect.getTiming().duration / 2;
    el.click();
    await animation.ready;
    return panel.getAnimations()[0] === animation && animation.playbackRate < 0;
  });
  assert.ok(reversed);
  await page.locator("details:not([open])").waitFor();
  await summary.press("Enter");
  await page.emulateMedia({reducedMotion:"reduce"});
  await page.waitForFunction(()=>document.querySelector("details").open && !document.getAnimations().length);
  await summary.press("Space");
}

async function main() {
  const directory = path.resolve(process.argv[2]);
  const data = JSON.parse(fs.readFileSync(path.join(directory, "results.json")));
  const browser = await chromium.launch();
  const server = http.createServer((req, res) => {
    const prefix = "/better-codebase/";
    const name = req.url.slice(prefix.length);
    const types = new Map([["index.html", "text/html"], ["report.html", "text/html"],
                           ["results.json", "application/json"], ["replay.zip", "application/zip"], ["preview.png", "image/png"]]);
    if (["media.html","universe.html"].includes(name)) types.set(name,"text/html");
    if (/^media\/[a-z]+\.mp4$/.test(name)) types.set(name,"video/mp4");
    if (/^media\/[a-z]+\.vtt$/.test(name)) types.set(name,"text/vtt");
    if (/^media\/[a-z0-9]+\.jpg$/.test(name)) types.set(name,"image/jpeg");
    if (/^gallery\/[a-z]+\.jpg$/.test(name)) types.set(name,"image/jpeg");
    if (!req.url.startsWith(prefix) || !types.has(name)) return res.writeHead(404).end();
    res.writeHead(200, {"Content-Type": types.get(name)});
    res.end(fs.readFileSync(path.join(directory, name)));
  });
  try {
    await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
    const page = await browser.newPage({ reducedMotion: "reduce" });
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    const base = "http://127.0.0.1:" + server.address().port + "/better-codebase/";
    await page.route("**/*", route => {
      const url = route.request().url();
      if (url.startsWith(base)) return route.continue();
      errors.push(url);
      return route.abort();
    });
    await page.goto(base + "index.html");
    await page.addScriptTag({ content: axe.source });
    assert.equal(await page.locator("#extended").isChecked(),false);
    for (const expected of data.retained.selections) {
      assert.equal(await page.locator("#caseStatus").innerText(), "Selection "+expected);
      await page.locator("#caseNext").click();
    }
    for (const label of ["Trace", "Variants", "Module atlas", "Map", "Orbit"]) {
      await page.locator("#nextView").click();
      assert.ok((await page.locator("#openView").innerText()).includes(label));
    }
    await page.locator("#caseNext").click();
    await page.reload();
    await page.waitForFunction(()=>document.querySelector("#caseIndex").textContent.startsWith("02"));
    await page.locator("#nextView").click();
    await page.reload();
    await page.waitForFunction(()=>document.querySelector("#openView").textContent.includes("Trace"));
    await page.locator("#theme").click();
    assert.match(await page.locator("#openView").getAttribute("href"),/theme=light/);
    assert.match(await page.locator(".layers a").nth(2).getAttribute("href"),/mode=trace&step=2/);
    assert.match(await page.locator(".layers a").nth(3).getAttribute("href"),/view=variants&attempt=3/);
    await page.locator(".film").click();
    assert.ok(await page.locator("#cinema[open]").isVisible());
    await page.keyboard.press("Escape");
    await page.waitForFunction(()=>!document.querySelector("#cinema").open && document.querySelector("#cinema video").paused);
    for (const target of ["experiment","install"]) {
      await page.locator(".film").click();
      await page.locator(`.film-next a[href="#${target}"]`).click();
      await page.waitForURL(base+"index.html#"+target);
      await page.waitForFunction(()=>!document.querySelector("#cinema").open && document.querySelector("#cinema video").paused);
    }
    await page.goto(base + "universe.html");
    await page.locator("#selected").selectOption("bc_core.py");
    assert.ok(await page.locator("#rows a").count() > 0);
    assert.match(await page.locator("#rows a").first().getAttribute("href"), /runtime\/bc.*py#L[0-9]+/);
    await page.goto(base + "media.html");
    assert.equal(await page.locator("#deck a").count(),7);
    assert.deepEqual(await page.locator("#cinema .next a").evaluateAll(
      links=>links.map(a=>a.getAttribute("href"))), ["index.html#experiment","index.html#install"]);
    assert.equal(await page.locator('#cinema a[href*="better-codebase-media-"]').count(),0);
    assert.equal(await page.locator('#press a[href*="better-codebase-media-"]').count(),1);
    for (const film of ["launch","vertical","walkthrough","architecture","loop"]) {
      await page.locator('nav a[href="#'+film+'"]').click();
      await page.waitForFunction(key=>document.querySelector("video").dataset.kind===key,film);
      const video = await page.locator("video").getAttribute("src");
      assert.equal(video,"media/"+film+".mp4");
      assert.equal(await page.locator("#save").getAttribute("href"),video);
      assert.ok(fs.statSync(path.join(directory,video)).size>0);
      await page.setViewportSize({width:320,height:844});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    await page.goto(base + "index.html");
    await page.addScriptTag({content:axe.source});
    await checkResponsiveLayout(page);
    await checkInteractions(page);
    await page.goto(base + "index.html");
    await page.addScriptTag({ content: axe.source });
    const incoming = await browser.newPage({reducedMotion:"reduce"});
    await incoming.goto(base+"index.html#patch=B&step=gap");
    assert.equal(await incoming.locator("#decision").innerText(),"Unverified");
    const url = await incoming.locator("#inline a").getAttribute("href");
    assert.match(url,/patch=A&step=gap&inspect=1/);
    await incoming.goto(base+"index.html"+url);
    await incoming.waitForSelector('input[value="inline"]:checked',{state:"attached"});
    await incoming.close();
    const toggle = page.getByRole("switch");
    await page.setViewportSize({width:390,height:844});
    assert.deepEqual(await page.locator("article mark").allTextContents(), ["< 1","== 0"]);
    assert.deepEqual(await page.locator(".result strong").allTextContents(), ["2 / 2","2 / 2"]);
    await toggle.press("Space");
    assert.deepEqual(await page.locator(".result strong").allTextContents(), ["ValueError","−2"]);
    assert.ok(await page.locator(".branches").evaluate(el=>el.getBoundingClientRect().bottom<innerHeight));
    const discovery = page.locator("#discovery");
    await page.setViewportSize({width:1280,height:720});
    await discovery.click();
    assert.deepEqual(await page.locator(".result b").allTextContents(), ["Accepted", "Accepted"]);
    await discovery.press("Space");
    assert.deepEqual(await page.locator(".result b").allTextContents(), ["Accepted", "Unverified"]);
    assert.equal(await page.locator("#summary strong").textContent(), "Unverified");
    assert.equal(await page.locator("#decision").textContent(), "Unverified");
    assert.match(await page.locator("#why").textContent(), /negative quantities/);
    assert.equal(await page.locator("#checks .passed").count(), 2);
    for (const width of [320, 701, 1280]) {
      await page.setViewportSize({width,height:800});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      for (let i=0;i<2;i++) {
        const violations = await page.evaluate(async ()=>(await axe.run(document)).violations.map(v=>v.id));
        assert.deepEqual(violations, []);
        await page.locator("#theme").click();
      }
    }
    await page.locator(".flow a").first().click();
    await page.locator(".rg-node").first().waitFor();
    await page.goBack();
    await page.locator("#zero.gap").waitFor();
    await discovery.press("Enter");
    assert.equal(await page.locator("#decision").textContent(), "Rejected");
    await page.setViewportSize({width:390,height:844});
    if (!await page.evaluate(()=>!!window.axe)) await page.addScriptTag({ content: axe.source });
    await page.locator("#zero a").click();
    assert.ok(await page.locator("#patch .plus").first().evaluate(el=>el.getBoundingClientRect().bottom <= innerHeight));
    assert.deepEqual(await page.locator("fieldset span:visible").allTextContents(), ["A","B","C"]);
    assert.match(await page.locator("#summary").innerText(), /== 0:[\s\S]*Rejected/);
    await page.locator("#inline a").click();
    assert.ok(await page.locator('input[value="inline"]').isChecked());
    await page.locator("#suite").click();
    assert.ok(!await toggle.isChecked());
    assert.deepEqual(await page.locator(".result b").allTextContents(), ["Accepted","Accepted"]);
    await page.locator("#theme").click();
    assert.equal(await page.locator("#theme").getAttribute("aria-pressed"),"false");
    await page.locator("#theme").click();
    for (const width of [1280, 390, 320, 701, 920]) {
      await page.setViewportSize({ width, height: 850 });
      for (const [name, variant] of Object.entries(data.variants)) {
        await page.locator('label:has(input[value="' + name + '"])').click();
        for (const suite of ["basic", "extended"]) {
          if (await toggle.isChecked() !== (suite === "extended")) {
            await toggle.focus();
            await page.keyboard.press("Space");
          }
          const decision = variant[suite];
          assert.equal((await page.locator("#decision").innerText()).toLowerCase(), decision.status);
          assert.equal(await page.locator("#checks .failed").count(),
            Object.values(decision.checks).filter(c => c.status === "failed").length);
          assert.equal(await page.locator("#checks .skipped").count(), suite === "basic" ? 1 : 0);
          assert.deepEqual(await page.locator("#patch code").allTextContents(),
            variant.patch.trimEnd().split("\n").slice(3).map(line => line.slice(1)));
          assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
          if (width === 1280) {
            const violations = await page.evaluate(async () => (await axe.run(document)).violations.map(
              v => [v.id, v.nodes.map(n => n.target)]));
            assert.deepEqual(violations, []);
          }
        }
      }
      if (process.env.BC_SCREENSHOTS) {
        await page.locator('label:has(input[value="zero"])').click();
        if (width === 1280 && await toggle.isChecked()) await page.locator(".switch").click();
        await page.screenshot({ path: path.join(process.env.BC_SCREENSHOTS, width + ".png"), fullPage: true });
      }
    }
    await page.locator('label:has(input[value="zero"])').click();
    await page.locator("fieldset input:checked").focus();
    await page.keyboard.press("ArrowLeft");
    assert.ok(await page.locator('input[value="inline"]').isChecked());
    await page.locator("summary").click();
    assert.ok(await page.locator("pre").isVisible());
    for (const download of ["results.json", "replay.zip"]) {
      const ready = page.waitForEvent("download");
      await page.locator('a[download][href="' + download + '"]').click();
      const result = await ready;
      assert.deepEqual(fs.readFileSync(await result.path()), fs.readFileSync(path.join(directory, download)));
    }
    for (const id of ["checkout_charge","pricing_total","pricing_validated_total"]) {
      await page.locator('a[href*="node='+id+'"]').click();
      await page.locator('.rg-node[data-active="true"][data-node-id="'+id+'"]').waitFor();
      await page.goBack();
    }
    await page.setViewportSize({width:390,height:844});
    await page.locator("#theme").click();
    const readDemo = () => page.evaluate(() => ({
      theme: document.documentElement.dataset.theme,
      selected: document.querySelector("[name=variant]:checked").value,
      extended: document.querySelector("#extended").checked,
      pressed: document.querySelector("#suite").getAttribute("aria-pressed"),
      rendered: [".branches","#summary","#patch","#checks","#decision","#why"].map(
        selector => document.querySelector(selector).innerText)
    }));
    for (const name of Object.keys(data.variants)) {
      await page.locator('label:has(input[value="' + name + '"])').click();
      for (const extended of [false,true]) {
        if (await toggle.isChecked() !== extended) await page.locator(".switch").click();
        const before = await readDemo();
        assert.equal(before.theme, "light");
        await page.locator(".flow a").nth(1).click();
        await page.locator('.rg-node[data-active="true"][data-node-id="pricing_total"]').waitFor();
        assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
        await page.goBack();
        await page.evaluate(() => new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
        assert.deepEqual(await readDemo(), before);
      }
    }
    const selection = await readDemo();
    await page.locator(".trace-note a").click();
    await page.locator('body[data-view="variants"]').waitFor();
    assert.equal(await page.locator("html").getAttribute("data-theme"), selection.theme);
    assert.match(await page.locator(".patch-bar").innerText(), /Kept from attempt 3/);
    assert.match(await page.locator(".reviewer-flag").innerText(), /Apply blocked/);
    await page.goBack();
    await page.waitForFunction(state => document.querySelector("[name=variant]:checked").value === state.selected, selection);
    assert.deepEqual(await readDemo(), selection);
    for (const width of [320,390,768,1280]) {
      await page.setViewportSize({width,height:844});
      await page.evaluate(()=>document.documentElement.style.fontSize="200%");
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth &&
        [...document.querySelectorAll("article")].every(node=>node.scrollWidth<=node.clientWidth+1)));
    }
    await page.evaluate(()=>document.documentElement.style.fontSize="");
    await page.locator("#theme").click();
    await page.getByRole("link", {name:/Explore the graph/}).click();
    await page.waitForURL("**/report.html#theme=dark");
    assert.equal(await page.locator("#theme").getAttribute("aria-pressed"),"true");
    assert.ok(await page.getByText("Structure", {exact:true}).first().isVisible());
    assert.deepEqual(errors, []);
    console.log("Seven demo states, responsive layout, motion, keyboard, accessibility, downloads and report passed.");
  } finally {
    server.close();
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
