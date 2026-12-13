// Render the public fixture at a fixed frame rate. Never open a private report.
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {spawn} = require("node:child_process");
const {once} = require("node:events");
const {chromium} = require("playwright");

async function render(browser, input, output, portrait) {
  const page = await browser.newPage({offline:true,colorScheme:"dark",reducedMotion:"reduce",
    viewport:portrait?{width:432,height:768}:{width:1280,height:720},
    deviceScaleFactor:portrait?5/3:1});
  const url = name => pathToFileURL(path.resolve(input,name+".html")).href;
  const fps = 24;
  const processVideo = spawn("ffmpeg",["-nostdin","-hide_banner","-loglevel","error","-n",
    "-f","image2pipe","-framerate",String(fps),"-vcodec","mjpeg","-i","pipe:0",
    "-map_metadata","-1","-an","-c:v","libx264","-crf","16","-threads","3","-pix_fmt","yuv420p",
    "-fflags","+bitexact","-flags:v","+bitexact","-bsf:v","filter_units=remove_types=6","-movflags","+faststart",path.resolve(output,portrait?"portrait.mp4":"landscape.mp4")],
    {stdio:["pipe","inherit","inherit"]});
  const done = once(processVideo,"exit");
  const frames = async (duration, action) => {
    for (let i=0; i<fps*duration;i++) {
      const t=i/(fps*duration-1);
      await action(t);
      const frame=await page.screenshot({type:"jpeg",quality:96});
      if (!processVideo.stdin.write(frame)) await once(processVideo.stdin,"drain");
    }
  };
  try {
    await page.goto(url("index")+"#patch=B&step=basic");
    await page.addStyleTag({content:`
      body {overflow:hidden}
      .github,.install,#theme,.trace,.trace-note,.inspection,.try,details,footer,#share,#discovery,article a {display:none}
      nav {justify-content:center}
      .intro {padding-top:30px}
      .intro h1 {font-size:clamp(1.85rem,5vw,4.1rem)}
      .intro p {margin:16px auto;font-size:clamp(.95rem,1.6vw,1.3rem)}
      .note {margin-top:32px}
      #observation {font-size:clamp(.95rem,1.6vw,1.21rem)}
      .progress button {font-size:.92rem}
      article:has(h2) {display:block}
      article h2 {width:100%}
      @media(max-width:600px){.experiment h1 br{display:block}.intro h1 {font-size:1.9rem}.note{margin-top:23px}.intro p{max-width:36ch}}
    `});
    await page.evaluate(()=>document.fonts.ready);
    const captions=[
      ["Two smaller patches.","Both passed."],
      ["One missing check.","Would you ship it?"],
      ["Test a negative quantity.","Only A caught it."]
    ];
    for (let i=0; i<3; i++) {
      await page.evaluate(({caption,i})=>{
        const [a,b]=caption, h=document.querySelector("h1"), line=document.createElement("span");
        line.textContent=b;
        h.replaceChildren(a+" ",document.createElement("br"),line);
        document.querySelectorAll(".progress button")[i].click();
        document.querySelector(".intro p").textContent=[
          "Both cut pricing.py from 8 lines to 4. We tested 3 and 0 items.",
          "Flag the untested case. Diff Diet blocks patch B.",
          "A fresh check reveals the regression in patch B."
        ][i];
      },{caption:captions[i],i});
      await frames(3,t=>page.evaluate(t=>{
        const ease=1-Math.pow(1-Math.min(1,t*5),3);
        const title=document.querySelector("h1");
        title.style.transform="translateY("+(1-ease)*12+"px)";
        title.style.opacity=.25+.75*ease;
        document.querySelector("#terrain").style.transform="translateX("+(-12+24*t)+"px)";
        document.querySelector(".branches").style.transform="rotateY("+(t-.5)*3+"deg)";
        for (const signal of document.querySelectorAll(".signal")) signal.style.strokeDashoffset=26-380*Math.min(1,t*2);
        document.querySelector("#zero mark").style.boxShadow="0 0 "+Math.sin(t*Math.PI)*22+"px color-mix(in srgb,var(--tone) 45%,transparent)";
      },t));
    }
    await page.goto(url("report")+"#mode=orbit&theme=dark");
    await page.locator("#space[open]").waitFor();
    await page.evaluate(()=>document.fonts.ready);
    const box=await page.locator("#sky").boundingBox();
    await page.mouse.move(box.x+15,box.y+6);
    await page.mouse.down();
    await frames(3,t=>page.mouse.move(box.x+15+box.width*.58*(1-Math.cos(Math.PI*t))/2,box.y+6));
    await page.mouse.up();
    await page.goto(url("index"));
    await page.evaluate(()=>{
      const brand=document.querySelector(".brand");
      document.body.replaceChildren(brand);
      const h=document.createElement("h1");
      h.textContent="Keep the changes that pass your checks.";
      const link=document.createElement("p");
      link.textContent="github.com/NicolasYusim/better-codebase";
      document.body.append(h,link);
    });
    await page.addStyleTag({content:`
      body{margin:0;text-align:center;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2rem;height:100vh;background:var(--dots) center/22px 22px,radial-gradient(ellipse at center,var(--selection),transparent 70%)}
      h1{max-width:15ch;font-size:clamp(2.5rem,6.4vw,6rem)}
      .brand{font-size:clamp(1.5rem,3vw,3rem)}
      p{color:var(--accent);font:500 clamp(.9rem,2vw,1.6rem) var(--mono)}
    `});
    await frames(2,t=>page.evaluate(t=>{
      document.body.style.opacity=Math.min(1,.2+t*6);
      document.querySelector("h1").style.transform="scale("+(.965+.035*(1-(1-t)**4))+")";
    },t));
  } finally {
    processVideo.stdin.end();
    await page.close();
    const [code]=await done;
    if(code!==0) throw new Error("Encoder failed");
  }
}

async function main(){
  const [input,output]=process.argv.slice(2);
  if (!fs.readFileSync(path.resolve(input,"report.html")).equals(
    fs.readFileSync(path.resolve(__dirname,"../examples/review/report.html")))) throw new Error("Expected public example");
  fs.mkdirSync(output,{recursive:true});
  const browser=await chromium.launch();
  try {
    for (const portrait of (process.argv.includes("--portrait-only") ? [true] : [false,true])) await render(browser,input,output,portrait);
  } finally { await browser.close(); }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
