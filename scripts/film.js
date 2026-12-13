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
    type("DIFF DIET   /   0.3.1",W-52,56,15,blue,true,"right");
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
        ["CURRENT      charge(−1)",blue],["REPLAY       charge(−2)",gold],
        ["if quantity < 1:",mint]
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
    type(tag||"DIFF DIET   /   0.3.1",x,wide?H-70:H-68,17,blue,true);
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
  function film(t,duration){
    start();
    const time=t*24/duration;
    const x=wide?73:43,y=wide?305:200;
    const title=(a,b,c=blue)=>{
      const s=wide?75:66;
      type(a,x,y,s);type(b,x,y+s*1.04,s,c);
    };
    const line=(a,c=ink)=>type(a,x,wide?522:H-211,wide?25:27,c,true);
    const fade=(v)=>{ctx.fillStyle="rgba(3,6,12,"+clip(v)+")";ctx.fillRect(0,0,W,H);};
    const base={cx:wide?.732:.5,cy:wide?.51:.55,yaw:-.55+.10*sin(time*.75),pitch:.7+.04*cos(time),
      roll:-.15+.08*sin(time*.9),spread:1.33,t:time,z:wide?1.05:1.12,stage:"basic"};
    if(time<4){
      network(time);
      const p=smooth(time/3.5);
      fade(.32+.5*p);
      rig({...base,cx:.5,cy:.55,z:3.9-3.04*p,spread:.15+1.3*p,yaw:1.26-p*1.87,
         pitch:.19+p*.55,opacity:smooth(time/1.6),feed:false});
      type("Which patch would you ship?",W/2,H*.92,wide?42:37,ink,false,"center");
    }else if(time<9){
      const p=(time-4)/5;
      rig({...base,yaw:-.9+.85*p,z:1+p*.11,spread:1.5-.17*p,pulse:(p*2)%1});
      title("Two patches.","Both passed.");
      line("charge(3)   charge(0)",mint);
    }else if(time<13){
      const p=(time-9)/4;
      rig({...base,only:1,cx:wide?.715:.5,cy:wide?.24:.38,z:1.42-.18*p,yaw:.32-p*.86,pitch:.98-.18*p,
        stage:"gap",pulse:p});
      title("One missing","check.",gold);line("What about −1?",gold);
    }else if(time<17){
      const p=(time-13)/4;
      rig({...base,only:1,cy:wide?.22:.38,z:1.30+.19*p,yaw:-.52+.78*p,pitch:.86+.24*p,
        stage:"extended",pulse:clip(p*1.9)});
      title("Expected", "ValueError.",mint);line("charge(−1) → −2",red);
    }else if(time<20){
      const p=(time-17)/3;
      network(time);fade(.78);
      const labels=["checkout.py  /  charge()","pricing.py  /  total()","if quantity == 0:"];
      labels.forEach((v,i)=>{const m=clip(p*4-i);type(v,W/2+(1-m)*45,H/2+92*(i-1),wide?48:33,i===2?red:i?blue:ink,true,"center")});
      type("Patch B · follow the caller",W/2,H*.79,25,ink,false,"center");
    }else if(time<22){
      const p=(time-20)/2;
      rig({...base,stage:"extended",repair:true,pulse:p,z:1.1-p*.18,yaw:-.26-p*.54});
      title("Keep the","guard.",mint);line("charge(−1) → ValueError",mint);
    }else{
      const p=(time-22)/2;
      ctx.save();ctx.translate(W/2,H/2);ctx.scale(1+p*.04,1+p*.04);
      brand(-231,0,1.84);type("Try Diff Diet",0,84,40,blue,false,"center");ctx.restore();
      type("github.com/NicolasYusim/better-codebase",W/2,H*.79,wide?24:22,ink,true,"center");
    }
    if(time<22)header();
    for(const at of [4,9,13,17,20,22])fade(.78*(1-smooth(Math.abs(time-at)/.17)));
  }
  function loop(t){
    start();const a=t*PI/4;rig({t:3+sin(a)*1.4,stage:"extended",z:1.14,spread:1.38,cx:.74,
      yaw:-.57+.37*sin(a),pitch:.76+.12*cos(a),roll:-.1+.08*cos(a),pulse:.5-.5*cos(a)});
    brand(72,101,1.1);type("Both passed.",68,302,88);type("One was wrong.",68,394,83,blue);
    type("Test 03   /   charge(−1)",73,552,25,mint,true);
  }
  return {art,film,loop};
}
