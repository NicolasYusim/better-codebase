// Capture the real offline pages. Keep the captions outside the application's viewport.
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {spawn} = require("node:child_process");
const {once} = require("node:events");
const {chromium} = require("playwright");

async function record(browser, input, output) {
  const page = await browser.newPage({offline:true,colorScheme:"dark",viewport:{width:1440,height:900}});
  page.setDefaultTimeout(7000);
  const url = name => pathToFileURL(path.resolve(input,name+".html")).href;
  const fps = 30;
  const video = spawn("ffmpeg",["-nostdin","-hide_banner","-loglevel","error","-n",
    "-f","image2pipe","-framerate",String(fps),"-vcodec","mjpeg","-i","pipe:0",
    "-map_metadata","-1","-an","-c:v","libx264","-crf","16","-threads","3","-pix_fmt","yuv420p",
    "-fflags","+bitexact","-flags:v","+bitexact","-bsf:v","filter_units=remove_types=6","-movflags","+faststart",
    path.resolve(output,"walkthrough.mp4")],{stdio:["pipe","inherit","inherit"]});
  const done = once(video,"exit");
  try {
    await page.goto(url("index"));
    await page.evaluate(async ()=>{
      await document.fonts.ready;
      const view=document.createElement("iframe"), caption=document.createElement("div");
      view.style.cssText="width:1440px;height:810px;display:block;border:0";
      caption.id="caption";
      caption.style.cssText="display:flex;align-items:center;height:90px;padding:0 50px;gap:36px;background:#061323;color:#f0f8ff;border-top:1px solid #375369;font:600 32px var(--sans)";
      document.body.replaceChildren(view,caption);
      document.body.style.cssText="width:1440px;max-width:none;margin:0;padding:0;overflow:hidden";
    });
    const view = page.frames()[1];
    async function visit(location) {
      await view.goto(location);
      await view.evaluate(()=>document.fonts.ready);
      await page.waitForTimeout(170);
    }
    let seconds=0, step=0;
    async function take(duration, text, action) {
      await page.evaluate(([i,text])=>{
        const number=document.createElement("span");
        number.style.cssText="color:#83ecff;font:500 21px var(--mono)";
        number.textContent="DIFF DIET   /   "+String(i).padStart(2,"0");
        document.getElementById("caption").replaceChildren(number,text);
      },[++step,text]);
      for(let i=0;i<duration*fps;i++){
        if(action) await action(i/(duration*fps-1));
        const frame=await page.screenshot({type:"jpeg",quality:96});
        if(!video.stdin.write(frame)) await once(video.stdin,"drain");
      }
      seconds+=duration;
    }
    const click=selector=>view.locator(selector).click();
    await visit(url("index"));
    await take(2.5,"Can we safely remove the helper and simplify its guard?");
    await click(".launchers .primary");
    await view.locator("#experiment").evaluate(el=>el.scrollIntoView({behavior:"instant"}));
    await take(3,"Both versions handle three items and reject zero.");
    await click('button[data-step="gap"]');
    await take(3,"Flag the missing negative case. B is now unverified.");
    await click('button[data-step="extended"]');
    await take(3,"Test −1. B returns −2 instead of raising ValueError.");
    await click("#zero a");
    await take(3,"The equality check lets negative quantities through.");
    await view.locator(".case-story").evaluate(el=>el.scrollIntoView({block:"center",behavior:"instant"}));
    await take(3,"A different patch handles −1 and zero.");
    await click("#caseNext");
    await take(2.5,"A later failure on −2 blocks the selected patch.");
    await click("#caseNext");
    await take(3,"The active test changed back. Recheck still tries −2.");
    await click("#caseNext");
    await take(2.5,"Restore the original guard. Both negative cases pass.");
    await visit(url("report")+"#mode=orbit");
    const box=await view.locator("#sky").boundingBox();
    await page.mouse.move(box.x+15,box.y+6);
    await page.mouse.down();
    await take(3,"Orbit shows the dependencies around total().",t=>
      page.mouse.move(box.x+15+box.width*.52*(1-Math.cos(Math.PI*t))/2,box.y+6));
    await page.mouse.up();
    await click("#traceMode");
    await click("#spaceNext");
    await take(2.5,"Trace a call back to the line that connects it.");
    await visit(url("index")+"#install");
    await take(4,"Try it on your diff.   github.com/NicolasYusim/better-codebase");
    if(seconds!==35)throw Error("Check film duration");
  } finally {
    video.stdin.end();
    const [code]=await done;
    if(code!==0)throw new Error("Encoder failed");
  }
}
async function main(){
  const [input,output]=process.argv.slice(2);
  if(!fs.readFileSync(path.resolve(input,"report.html")).equals(
    fs.readFileSync(path.resolve(__dirname,"../examples/review/report.html")))) throw Error("Expected public example");
  fs.mkdirSync(output,{recursive:true});
  const browser=await chromium.launch({args:["--disable-gpu"]});
  try { await record(browser,input,output); } finally { await browser.close(); }
}
main().catch(e=>{console.error(e);process.exitCode=1});
