// Capture only the project's portable checkout fixture and public module index.
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright");

async function main() {
  const [site, destination] = process.argv.slice(2);
  const output = path.resolve(destination);
  fs.mkdirSync(output,{recursive:true});
  const source = file => pathToFileURL(path.resolve(site,file)).href;
  const report = path.resolve(__dirname,"../examples/review/report.html");
  if (!fs.readFileSync(report).equals(fs.readFileSync(path.resolve(site,"report.html")))) {
    throw new Error("Expected the published checkout graph");
  }
  const browser = await chromium.launch({args:["--disable-gpu"]});
  try {
    const page = await browser.newPage({colorScheme:"dark", reducedMotion:"reduce", offline:true});
    page.setDefaultTimeout(5000);
    page.on("pageerror",e=>{throw e});
    const shoot = async (name,width=1440,height=810) => {
      await page.setViewportSize({width,height});
      await page.evaluate(()=>document.fonts.ready);
      await page.mouse.move(0,0);
      await page.waitForTimeout(220);
      await page.screenshot({path:path.join(output,name+".png"),animations:"disabled"});
    };
    await page.goto(source("index.html"));
    await shoot("home");
    await shoot("mobile",390,844);
    await page.locator("#theme").click();
    await shoot("light");
    await page.locator("#theme").click();
    await page.locator("#extended").press("Space");
    await page.locator("#zero.fail").first().waitFor();
    await page.locator("#experiment").evaluate(el=>el.scrollIntoView());
    await shoot("diff-diet");
    for (let step=0; step<4; step++) {
      await page.locator(".sample").screenshot({path:path.join(output,"case"+step+".png")});
      await page.locator("#caseNext").click();
    }
    await page.goto(source("report.html"));
    await page.locator("#present").click();
    await shoot("map");
    for (const mode of ["orbit","trace","variants"]){
      await page.goto(source("index.html"));
      await page.goto(source("report.html")+(mode==="variants"?"#view=":"#mode=")+mode);
      if(mode==="trace")await page.locator("#spaceNext").click();
      await shoot(mode);
    }
    await page.goto(source("universe.html"));
    await shoot("atlas");
    await page.goto(source("media.html"));
    await shoot("cinema");
    await shoot("cinema-mobile",390,844);
  } finally { await browser.close(); }
}
main().catch(error=>{console.error(error);process.exitCode=1});
