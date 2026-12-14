// Frame-accurate film and print layouts. Inputs are the public checkout example only.
function studio(canvas) {
  const ctx=canvas.getContext("2d",{willReadFrequently:true}), glass=document.createElement("canvas");
  const render=opticalBench(glass);
  const ink="#f5f9ff",blue="#8edcff",mint="#67ffce",red="#ff8877",gold="#ffcb7a";
  const {PI,sin,cos,min,max}=Math, clip=x=>min(1,max(0,x)), smooth=x=>clip(x)**2*(3-2*clip(x));
  let wide, W,H;
  function type(s,x,y,size,color=ink,mono=false,align="left",weight=670) {
    ctx.save();ctx.fillStyle=color;ctx.textAlign=align;
    ctx.font=(mono?500:weight)+" "+size+"px "+(mono?'"IBM Plex Mono"':'"Space Grotesk"');
    ctx.letterSpacing=(mono?0:-size*.054)+"px";
    ctx.fillText(s,x,y);ctx.restore();
  }
  function brand(x,y,scale=1) {
    ctx.save();ctx.translate(x,y);ctx.scale(scale,scale);
    ctx.strokeStyle=blue;ctx.lineWidth=3.7;ctx.lineCap="square";ctx.stroke(new Path2D("M0 -17H9L23 -1H30M0 -1H9L14 -7M19 -13L23 -17H30"));
    ctx.strokeStyle=mint;ctx.stroke(new Path2D("M26 -21V-13"));type("Better Codebase",44,0,27);
    ctx.restore();
  }
  function start() {
    wide=canvas.width>=canvas.height;
    const scale=min(canvas.width,canvas.height)/720;
    W=canvas.width/scale;H=canvas.height/scale;
    if(glass.width!==canvas.width||glass.height!==canvas.height){
      glass.width=canvas.width;glass.height=canvas.height;
    }
    ctx.setTransform(scale,0,0,scale,0,0);
    ctx.fillStyle="#03060c";ctx.fillRect(0,0,W,H);
    const g=ctx.createRadialGradient(W*.64,H*.47,0,W*.64,H*.47,W*.72);
    g.addColorStop(0,"#112038");g.addColorStop(1,"#03060c");
    ctx.fillStyle=g;ctx.fillRect(0,0,W,H);
  }
  function rig(options) {
    render(options);ctx.drawImage(glass,0,0,W,H);
    if(wide && options.cx>.6) {
      const shade=ctx.createLinearGradient(0,0,W*.58,0);
      shade.addColorStop(0,"#03060ce6");shade.addColorStop(.47,"#03060cae");shade.addColorStop(1,"#03060c00");
      ctx.fillStyle=shade;ctx.fillRect(0,0,W,H);
    }
  }
  function header() {
    brand(52,59,.87);
    type("DIFF DIET   /   0.3.3",W-52,56,15,blue,true,"right");
  }
  function art(lines,sub,style="extended",tag="",slide=0) {
    start();
    const x=wide?W*.062:44;
    const setup={t:3.35,stage:style,spread:1.34,z:wide?1.15:1.03,yaw:-.56,roll:-.08,pitch:.67,cx:wide?.753:.51,cy:wide?.51:.61};
    if(slide===2 || slide===6){
      ctx.save();
      ctx.globalAlpha=.27;
      network(slide);
      ctx.restore();
      const source=slide===2?[
        ["A   if quantity < 1:",mint],["B   if quantity == 0:",blue],
        ["charge(3)  →  6",ink]
      ]:[
        ["INPUT        charge(−1)",blue],["FAIL         returns −2",red],
        ["FIX          use < 1",mint]
      ];
      source.forEach(([line,color],i)=>{
        const y=384+105*i;
        ctx.fillStyle="#05101be3";ctx.fillRect(44,y-60,W-88,88);
        ctx.fillStyle=color;ctx.fillRect(44,y-60,4,88);
        type(line,76,y,36,color,true);
      });
    }else if(slide===3){
      rig({...setup,spread:.95,yaw:.46,pitch:.82,roll:.2,z:.97,cy:.59});
    }else if(slide===4 || slide===5){
      rig({...setup,only:1,cy:.57,z:1.27,yaw:slide===4?.4:-.38,roll:slide===4?.06:-.13,pitch:.98,pulse:.7});
    }else if(slide===7){
      rig({...setup,only:-1,cy:.737,z:1.25,yaw:-.38,roll:.05,pitch:.8});
    }else rig(setup);
    if(wide){
      const g=ctx.createLinearGradient(0,0,W*.64,0);
      g.addColorStop(0,"#04080fff");g.addColorStop(.54,"#04080fe6");g.addColorStop(1,"#04080f00");
      ctx.fillStyle=g;ctx.fillRect(0,0,W,H);
    }
    brand(x,wide?103:82,wide?1.05:.97);
    const size=min(wide?W*.073:80,(wide?W*.92:1130)/Math.max(...lines.map(x=>x.length))*1.03);
    lines.forEach((line,i)=>type(line,x,(wide?296:200)+i*size*1.04,size,i?blue:ink));
    if(sub) type(sub,x,wide?525:H-129,wide?24:21,"#bbcdda",false,"left",480);
    type(tag||"DIFF DIET   /   0.3.3",x,wide?H-70:H-68,17,blue,true);
  }
  function network(t) {
    // Source dependencies as a receding flight path, with luminous moving probes.
    ctx.save();ctx.translate(W/2,H/2);
    for(let k=0;k<24;k++){
      const z=((k+144-t*5)%24)+.25,r=1300/z;
      const a=k*.17-t*.29,x=r*.65*sin(a*2),y=r*.72*cos(a);
      ctx.strokeStyle="rgba(91,183,255,"+(1-z/25)*.56+")";ctx.lineWidth=1;
      ctx.beginPath();ctx.ellipse(x,y,2.3*r,1.08*r,a,0,PI*2);ctx.stroke();
      for(let i=0;i<26;i++){
        const q=i/26*2*PI;
        ctx.fillStyle=i%4?"#689ed5":"#ceffff";
        ctx.beginPath();ctx.arc(x+2.3*r*cos(q)*cos(a)-1.08*r*sin(q)*sin(a),
          y+2.3*r*cos(q)*sin(a)+1.08*r*sin(q)*cos(a),min(4,r/68),0,PI*2);ctx.fill();
      }
    }ctx.restore();
  }
  // A travelling focus plane. The filaments meet at the position of the active check.
  function field(t,center,color,energy=1){
    ctx.save();ctx.globalCompositeOperation="lighter";
    const x0=W*center,y0=H*.51;
    for(let i=0;i<90;i++){
      const q=(i-45)/45,a=1+cos(i*2.4+t*.7);
      ctx.beginPath();
      ctx.moveTo(-40,y0+H*(.28*q+.21*sin(.9*t+q*2)));
      ctx.bezierCurveTo(x0*.62,y0-H*.55*q,x0*.77,y0+q*36,x0,y0+q*6);
      ctx.bezierCurveTo(x0+(W-x0)*.47,y0+q*11,W*.86,y0+q*H*.35,W+40,y0+q*H*.58-H*.21*cos(t+q*3));
      ctx.lineWidth=i%13?.65:1.4;ctx.globalAlpha=energy*(.026+.095*a);ctx.strokeStyle=color;ctx.stroke();
    }
    const flare=ctx.createRadialGradient(x0,y0,0,x0,y0,W*.27);
    flare.addColorStop(0,"#ffffff");flare.addColorStop(.025,color);flare.addColorStop(.21,color+"39");flare.addColorStop(1,color+"00");
    ctx.translate(x0,y0);ctx.scale(1,.13);ctx.translate(-x0,-y0);ctx.globalAlpha=.88*energy;ctx.fillStyle=flare;ctx.fillRect(0,0,W,H);
    ctx.restore();
  }
  function frameImage(key,x,y,w,progress,scale=1){
    const image=window.shots[key],h=w*image.height/image.width;
    ctx.save();ctx.translate(x,y);ctx.scale(scale,scale);
    ctx.shadowColor="#000b";ctx.shadowBlur=44;
    ctx.beginPath();ctx.roundRect(-w/2,-h/2,w,h,20);ctx.fillStyle="#091420";ctx.fill();ctx.clip();
    ctx.shadowBlur=0;ctx.globalAlpha*=smooth(progress);
    ctx.drawImage(image,-w/2,-h/2,w,h);
    ctx.restore();
  }
  function caption(a,b,c,sub,progress){
    ctx.save();
    const x=wide?66:50,y=wide?290:218,s=wide?65:68;
    ctx.translate(0,(1-smooth(progress))*30);
    ctx.globalAlpha=smooth(progress);
    type(a,x,y,s);type(b,x,y+s*1.09,s,c);
    type(sub,x,wide?y+154:1034,wide?24:31,ink,true);
    ctx.restore();
  }
  function signature(t,label){
    field(t,.5,blue,.31);
    const f=smooth(t*1.6);
    ctx.save();ctx.translate(W/2,H*.41+14*(1-f));ctx.scale(.92+.08*f,.92+.08*f);
    brand(-236,-25,1.95);
    type(label,0,73,wide?58:56,blue,false,"center");
    if(wide){
      type("Skills for Codex, Claude Code, Mistral Vibe and Antigravity.",0,143,33,ink,false,"center",550);
    }else{
      type("Skills for Codex, Claude Code,",0,157,38,ink,false,"center",550);
      type("Mistral Vibe and Antigravity.",0,202,38,ink,false,"center",550);
    }
    type("github.com/NicolasYusim/better-codebase",0,wide?219:296,wide?24:23,blue,true,"center");
    ctx.restore();
  }
  // Keep the inputs fixed while the guard and result change underneath.
  function replay(t,elapsed,repairAt){
    const fixed=elapsed>=repairAt;
    const accent=fixed?mint:gold;
    const cx=W/2,cy=H*.48;
    field(t,.5,accent,.45);
    const show=(delay,draw)=>{
      const p=smooth((elapsed-delay)*3.5);
      ctx.save();ctx.globalAlpha=p;ctx.translate(0,(1-p)*22);
      draw();ctx.restore();
    };
    const input=(x,y,label,value,color)=>{
      const w=wide?382:544,h=wide?138:150;
      const panel=ctx.createLinearGradient(x-w/2,y-h/2,x+w/2,y+h/2);
      panel.addColorStop(0,color+"32");panel.addColorStop(.5,"#0c1927");panel.addColorStop(1,"#060d17");
      ctx.beginPath();ctx.roundRect(x-w/2,y-h/2,w,h,23);ctx.fillStyle=panel;ctx.fill();
      ctx.strokeStyle=color+"ac";ctx.lineWidth=1.7;ctx.stroke();
      type(label,x-w/2+35,y+15,wide?43:55,ink);
      type(value,x+w/2-30,y+28,wide?84:89,color,true,"right");
    };
    show(0,()=>input(wide?cx-211:cx,wide?cy-60:cy-156,"Active","−1",blue));
    show(.24,()=>input(wide?cx+211:cx,wide?cy-60:cy+26,"Retained","−2",gold));
    const progress=smooth((elapsed-repairAt)*3.5);
    show(.6,()=>{
      const guard=fixed?"if quantity < 1:":"if quantity in (−1, 0):";
      type(guard,cx,wide?cy-187:cy-304,wide?37:38,fixed?mint:ink,true,"center");
      const y=wide?cy+172:cy+262;
      ctx.translate(cx,y);ctx.scale(1+.055*sin(PI*progress),1+.055*sin(PI*progress));
      type(fixed?"Accepted":"Apply blocked",0,0,wide?100:80,accent,false,"center");
      if(fixed)type("charge(−2) → ValueError",0,wide?65:82,wide?36:34,ink,true,"center");
    });
  }
  function portrait(t){
    if(t>=12.5){signature(t-12.5,"Try Diff Diet");return}
    if(t<6)field(t,.48,t<3?red:blue,.65);
    if(t<3){
      const f=smooth(t/2.9);
      rig({t,range:true,only:1,stage:"extended",z:1.98-.69*f,cy:.43,roll:-.21+.36*f,yaw:.52-f,pitch:1.08,feed:false,pulse:f});
      caption("Negative","price?",red,"charge(−2) → −4",t*5+.55);
    }else if(t<6){
      const f=smooth((t-3)/3);
      rig({t,range:true,stage:"basic",spread:1.42,cy:.54,yaw:-.65+.6*f,z:1.12,roll:-.14,pitch:.74,pulse:f});
      caption("Two guards.","One blind spot.",blue,"Both handle −1 and 0.",(t-3)*4);
    }else{
      replay(t,t-6,3.6);
    }
    header();
  }
  function film(t){
    start();if(!wide){portrait(t);return}
    if(t>=27){signature(t-27,"Try Diff Diet");return}
    const base={t:t*.86,range:true,stage:"basic",cx:.73,cy:.5,spread:1.3,pitch:.79,yaw:-.46,roll:-.08};
    if(t<3){
      const p=smooth(t/3);
      field(t,.5,red,.32+.63*p);
      ctx.save();ctx.translate(W/2,H*.48);ctx.scale(1.5-.53*p,1.5-.53*p);
      type("−4",0,28,196,red,true,"center");ctx.restore();
      type("charge(−2)   /   expected ValueError",W/2,H*.77,28,ink,true,"center");
    }else if(t<10){
      const p=smooth((t-3)/3),b=smooth((t-6)/4);
      rig({...base,cx:.52+.21*p,cy:.29+.21*p,z:3.46-2.38*p+.09*b,yaw:1.08-1.82*p+.45*b,
        pitch:.32+.36*p+.03*b,roll:.35-.49*p,spread:.76+.59*p,pulse:b,feed:p>.52});
      caption("Two guards.","Both passed.",blue,"charge(−1)    charge(0)",(t-4.8)*1.4);
    }else if(t<17){
      const p=smooth((t-10)/2),bad=t>=13.1,k=smooth((t-13.1)/3.9);
      field(t,.72,bad?red:gold,.5);
      rig({...base,stage:bad?"extended":"gap",only:1,cy:.5-.18*p,cx:.72,z:1.17+.31*p+.09*k,
        pitch:.71+.34*p,yaw:-.29+.73*p-.83*k,pulse:bad?k:p,roll:-.14+.24*p-.14*k});
      if(!bad)caption("A later edit.","A new test.",gold,"Try charge(−2)",(t-10)*2.4);
      else caption("A negative","price.",red,"Expected ValueError",(t-13.1)*3);
    }else{
      replay(t,t-17,5);
    }
    header();
  }
  function architecture(t){
    start();
    if(t>=12.5){signature(t-12.5,"Explore the graph");return}
    const i=Math.floor(t/3.125),p=t/3.125-i;
    const [key,label,sub]=[
      ["atlas","Imports","Across modules"],
      ["orbit","Orbit","Around total()"],
      ["trace","Trace","checkout.py:5"],
      ["variants","Variants","Inspect each attempt"]
    ][i];
    ctx.save();ctx.globalAlpha=.46;network(t*.85);ctx.restore();
    const f=smooth(p*4);
    frameImage(key,W*.66+110*(1-f),H*.51,812,f,.95+.08*smooth(p));
    type("0"+(i+1)+"   /   04",55,266,21,blue,true);
    type(label,53,348,62,ink);
    type(sub,55,405,22,mint,true);
    type("Static evidence   /   Repository Review",55,655,20,blue,true);
    header();
  }
  function loop(t){
    start();const a=t*PI/3;
    rig({t:3+sin(a)*1.6,stage:"extended",z:1.12+.05*sin(a),spread:1.31,cx:.74,
      yaw:-.55+.32*sin(a),pitch:.72+.09*cos(a),roll:-.1+.08*cos(a),pulse:.5-.5*cos(a)});
    brand(72,101,1.1);type("Both passed.",68,302,88);type("One was wrong.",68,394,83,blue);
    type("Test 03   /   charge(−1)",73,552,25,mint,true);
  }
  return {art,film,loop,architecture};
}
