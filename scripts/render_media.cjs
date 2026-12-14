// node scripts/render_media.cjs OUTPUT [art|stills|launch|vertical|loop]
const {chromium}=require("playwright");
const fs=require("node:fs"),path=require("node:path"),{spawn}=require("node:child_process"),{once}=require("node:events");
const root=path.resolve(__dirname,"..");
const output=path.resolve(process.argv[2]),job=process.argv[3]||"art";
const jobs={launch:[1920,1080,30],vertical:[1080,1920,15],architecture:[1920,1080,15],loop:[1280,720,6]};
async function main(){
  fs.mkdirSync(output,{recursive:true});
  const b=await chromium.launch({args:["--disable-gpu"]});
  try {
    const p=await b.newPage({offline:true});
    const font=(family,file,weight)=>'@font-face{font-family:"'+family+'";font-weight:'+weight+';src:url(data:font/woff2;base64,'+
      fs.readFileSync(path.join(root,"skills/better-codebase/runtime/assets/fonts",file+".woff2")).toString("base64")+')}';
    await p.setContent('<style>'+font("Space Grotesk","space","300 700")+font("IBM Plex Mono","plex","500")+'</style><canvas></canvas>');
    await p.addScriptTag({path:path.join(root,"demo/optics.js")});
    await p.addScriptTag({path:path.join(__dirname,"film.js")});
    await p.evaluate(async ()=>{
      await Promise.all([document.fonts.load('670 55px "Space Grotesk"'),document.fonts.load('500 22px "IBM Plex Mono"')]);
      window.scene=studio(document.querySelector("canvas"));
    });
    if(["stills","launch","architecture","vertical"].includes(job)){
      const shots=path.resolve(output,"../caps");
      const files=["case2","case3","map","orbit","trace","variants","atlas"];
      await p.evaluate(async entries=>{
        window.shots={};
        for(const [name,data] of entries){
          const img=new Image();img.src="data:image/png;base64,"+data;
          await img.decode();window.shots[name]=img;
        }
      },files.map(name=>[name,fs.readFileSync(path.join(shots,name+".png")).toString("base64")]));
    }
    const frame=async (width,height,fn,args,fmt="jpeg")=>Buffer.from(await p.evaluate(([width,height,fn,args,fmt])=>{
      const c=document.querySelector("canvas");
      if(c.width!==width||c.height!==height){c.width=width;c.height=height}
      scene[fn](...args);
      if (c.getContext("2d").getImageData(0,0,1,1).data[3]!==255) throw Error("Blank frame");
      return c.toDataURL("image/"+fmt,.97).split(",")[1];
    },[width,height,fn,args,fmt]),"base64");
    const png=async (name,w,h,fn,...args)=>fs.writeFileSync(path.join(output,name+".png"),await frame(w,h,fn,args,"png"));
    if(job==="art"){
      const headline=["Both passed.","One was wrong."];
      for(const [name,w,h] of [["github",1280,640],["linkedin",1200,630],["x",1600,900],["story",1080,1920],["hero",1920,1080]])
        await png(name,w,h,"art",headline,"Two patches. One missing test.");
      const slides=[
        [headline,"Which patch would you ship?","basic"],
        [["8 lines cut","down to 4."],"Both kept the positive checkout total.","basic"],
        [["Zero raised","ValueError."],"Both passed the second check.","basic"],
        [["One gap","remained."],"A reviewer flagged negative quantities.","gap"],
        [["Test −1.","B returns −2."],"Only A raised the expected error.","extended"],
        [["Keep the","failing input."],"Check −1 again after the repair.","gap"],
        [["Try Diff Diet.","See the proof."],"github.com/NicolasYusim/better-codebase","extended"]];
      for(const [i,slide] of slides.entries())await png("slide-"+(i+1),1080,1350,"art",...slide,"DIFF DIET   /   0"+(i+1)+"   —   07",i+1);
    }else if(job==="stills"){
      for(const t of [1,4,8,12,15,19,24,28]){
        await png("wide"+t,960,540,"film",t,30);
        await png("tall"+t,450,800,"film",t/2,15);
      }
      await png("cover",1280,720,"loop",0);
    }else{
      const [w,h,seconds]=jobs[job],fps=30;
      const proc=spawn("ffmpeg",["-nostdin","-loglevel","error","-y","-f","image2pipe","-framerate",String(fps),"-vcodec","mjpeg","-i","pipe:0",
        "-map_metadata","-1","-an","-c:v","libx264","-preset","fast","-threads","3","-crf","17","-pix_fmt","yuv420p","-fflags","+bitexact","-flags:v","+bitexact",
        "-bsf:v","filter_units=remove_types=6","-movflags","+faststart",path.join(output,job+".mp4")],{stdio:["pipe","inherit","inherit"]});
      const done=once(proc,"exit");
      for(let i=0;i<seconds*fps;i++){
        const buf=await frame(w,h,job==="loop"?"loop":job==="architecture"?"architecture":"film",[i/fps,seconds]);
        if(!proc.stdin.write(buf))await once(proc.stdin,"drain");
        if(!(i%150))console.log(job,i);
      }
      proc.stdin.end();
      if((await done)[0]!==0)throw Error("encoding failed");
    }
  } finally {await b.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
