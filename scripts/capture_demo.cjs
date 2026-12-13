// Run after build_pages.py. Only capture the project's public checkout fixture.
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright");

async function main() {
  const [site, destination] = process.argv.slice(2);
  const output = path.resolve(destination);
  fs.mkdirSync(output,{recursive:true});
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({colorScheme:"dark", reducedMotion:"reduce", offline:true});
    const source = file => pathToFileURL(path.resolve(site,file)).href;
    const shoot = async (name,width,height) => {
      await page.setViewportSize({width,height});
      await page.evaluate(()=>document.fonts.ready);
      await page.mouse.move(0,0);
      await page.screenshot({path:path.join(output,name+".png"),animations:"disabled"});
    };
    await page.goto(source("index.html"));
    await page.locator("#zero.fail").first().waitFor();
    await shoot("diff-diet",1280,720);
    // Compose a legible preview from the same guards and recorded outcomes.
    // The promotional layout is never included in the interactive demo.
    await page.addStyleTag({path:path.resolve(__dirname,"../demo/social.css")});
    await page.evaluate(()=>{
      const test=document.querySelector(".switch");
      test.replaceChildren("Test 3 ·",test.querySelector("code"));
      for (const panel of document.querySelectorAll("article")) {
        panel.replaceChildren(panel.querySelector("code"),panel.querySelector(".result div"));
      }
      document.querySelector("#question").replaceChildren("Both passed two checks.",document.createElement("br"));
      const line = document.createElement("span");
      line.textContent="Which patch would you ship?";
      document.querySelector("#question").append(line);
    });
    await shoot("github",1280,640);
    await shoot("linkedin",1200,630);
    // Keep the pre-refactoring call path separate from both candidate patches.
    await page.evaluate(()=>{
      const flow=document.querySelector(".flow");
      const original=JSON.parse(document.getElementById("results").textContent).variants.inline.patch
        .split("\n").slice(3).filter(line=>line && !line.startsWith("+")).map(line=>line.slice(1));
      const source=document.createElement("pre");
      const guard=document.createElement("mark");
      guard.textContent=original.find(line=>line.includes("if quantity")).trim();
      const exception=original.find(line=>line.includes("raise ValueError")).trim();
      source.append(guard,"\n    "+exception);
      const title=document.getElementById("question");
      title.textContent="Original code";
      document.querySelector("main").replaceChildren(title,flow,source);
      document.body.classList.add("original");
    });
    await shoot("original-code",1200,630);
    // The checked-in report contains only the portable checkout example.
    const report = path.resolve(__dirname,"../examples/review/report.html");
    if (!fs.readFileSync(report).equals(fs.readFileSync(path.resolve(site,"report.html")))) {
      throw new Error("Expected the published checkout graph");
    }
    await page.goto(source("report.html"));
    await page.locator("#present").click();
    await shoot("dependency-map",1440,900);
  } finally {
    await browser.close();
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
